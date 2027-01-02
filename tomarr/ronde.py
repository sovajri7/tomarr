"""La ronde : chaque livre rangé est ouvert une fois, puis seulement quand son fichier change. Elle cherche les pages illisibles, le volume qui est la copie d'un autre,
celui qui porte la couverture d'un autre tome, et le livre qui n'est pas le bon. L'admin ne voit que ceux-là : il remplace ou il garde, et la question ne revient pas."""
import asyncio
import collections
import contextlib
import json
import logging
import os
import re
import subprocess
import time
import zipfile
import zlib

import httpx

from . import avoir, base, bibliotheque, bornes, controle, demandes, fichiers, grimmory, lecture, parcourir, relais, soin, sources
from .texte import EXT_IMAGE, cle_serie, code_langue, couverture, norm, tome_ecrit

journal = logging.getLogger("uvicorn.error")
TRACES = 16  # les plus petites sommes de contrôle des pages : deux volumes pareils ont les mêmes
DUREE, H = 45, 3600  # secondes de travail par tour
_etat = {"v": 0, "traces": None, "repos": {}}  # repos : les séries dont le catalogue n'a pas répondu


# ---------- la mémoire ----------
def _lire(i):
    v, _, dit = soin._lire(f"ronde {i}")
    return v, json.loads(dit) if dit else {}


def _noter(i, version, r):
    soin._noter(f"ronde {i}", version, json.dumps(r, ensure_ascii=False, separators=(",", ":")))
    if _etat["traces"] is not None and r.get("s"):
        _etat["traces"][str(i)] = (r["n"], frozenset(r["s"]))
    if r.get("mal"):
        _etat["v"] += 1


def _traces():
    if _etat["traces"] is None:
        _etat["traces"] = {l["cle"][6:]: (d["n"], frozenset(d["s"])) for l in base.sql("SELECT cle, dit FROM soins WHERE cle>='ronde ' AND cle<'ronde!'") if (d := json.loads(l["dit"] or "{}")).get("s")}
    return _etat["traces"]


def version(p):
    """Ce qui change quand le fichier change."""
    s = p.stat()
    return f"{'t' if fichiers.ext(p.name) in ('epub', 'pdf') else ''}{s.st_size}-{int(s.st_mtime)}"  # t : un epub se compare à ses chapitres, un pdf à ses pages, depuis la version 38


# ---------- ouvrir un fichier ----------
def saine(b):
    """Cette image s'affiche-t-elle ? Son début et sa fin suffisent presque toujours, on ne la dessine que dans le doute."""
    debut, fin = bytes(b[:12]), bytes(b[-65536:])
    if debut[:2] == b"\xff\xd8" and b"\xff\xd9" in fin or debut[:8] == b"\x89PNG\r\n\x1a\n" and b"IEND" in fin or debut[:4] == b"GIF8" or debut[4:8] == b"ftyp":
        return True
    if debut[:4] == b"RIFF" and debut[8:] == b"WEBP" and int.from_bytes(debut[4:8], "little") + 8 <= len(b) + 1:
        return True
    try:
        i = bornes.image(b, 10 ** 12)
        if i.width * i.height <= bornes.PIXELS:  # au-delà on ne la dessine pas ici, et on ne lui reproche rien
            i.load()
        return True
    except Exception:
        return False


def _zip(f, souffler):
    """(traces des pages, combien, celles qui ne s'ouvrent pas)."""
    with bornes.ouvrir(f.name) as z:
        l = [i for i in z.infolist() if not i.is_dir() and fichiers.utile(i.filename)]
        pages = sorted((i for i in l if fichiers.ext(i.filename) in EXT_IMAGE), key=lambda i: fichiers.ordre(i.filename))
        rang, mal = {i.filename: k for k, i in enumerate(pages, 1)}, []
        for i in l:
            try:
                if i.filename in rang and i.file_size <= fichiers.PAGE:
                    b = bornes.lire(z, i)
                    ok = fichiers.ext(i.filename) in ("svg", "jxl") or saine(b)
                else:
                    bornes.parcourir(z, i)
                    ok = True
            except Exception:
                ok = False
            if not ok:
                mal.append(rang.get(i.filename, 0))
            souffler()
        return sorted({i.CRC for i in pages})[:TRACES], len(pages), sorted(mal)


def _pieces(p):
    """Un livre audio peut être un dossier."""
    return [p] if p.is_file() else sorted((x for x in p.rglob("*") if x.is_file() and x.suffix.lower() in lecture.SONS and not x.name.startswith(".")), key=lambda x: fichiers.ordre(str(x)))


def ouvrir(p, souffler=lambda: None):
    """{"s": ses traces, "n": sa longueur, "pages": celles qui ne s'ouvrent pas} ; "ferme" quand rien ne s'ouvre."""
    e = fichiers.ext(p.name)
    try:
        if zipfile.is_zipfile(p):
            with open(p, "rb") as f:
                s, n, mal = _zip(f, souffler)
                os.posix_fadvise(f.fileno(), 0, 0, os.POSIX_FADV_DONTNEED)  # ce qu'on vient de lire ne doit pas chasser le reste de la mémoire
            return {"s": s, "n": n, **({"pages": mal} if mal else {})} if e != "epub" else {**trace(p), **({"ferme": 1} if mal else {})}
        if e in fichiers.ARCHIVES:
            r = subprocess.run(["bsdtar", "-xOf", str(p)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=900)
            return {**_somme(p), **({"ferme": 1} if r.returncode else {})}
        if e == "pdf":
            import pikepdf
            with pikepdf.open(p) as d:
                return {**trace(p), **({} if len(d.pages) else {"ferme": 1})}
        l = _pieces(p)
        if l and l[0].suffix.lower() in lecture.SONS:
            for x in l:
                fichiers.sonde(x)
            return _somme(l[0])
        return {}
    except (OSError, subprocess.SubprocessError):  # le disque ou l'outil, pas le livre
        raise
    except Exception:
        return {"ferme": 1}


def _somme(p):
    with open(p, "rb") as f:
        return {"s": [zlib.crc32(f.read(4_000_000))], "n": p.stat().st_size}


def _feuilles(p):
    """Ce que montre un pdf : ses images telles quelles, et le texte de ses pages quand elles n'en portent pas toutes une. Sa fiche se réécrit, pas ses pages."""
    import pikepdf
    with open(p, "rb") as f, pikepdf.open(f) as d:
        r = {zlib.crc32(x.read_raw_bytes()) for x in d.objects if isinstance(x, pikepdf.Stream) and x.get("/Subtype") == "/Image" and int(x.get("/Length") or 0) > 3000}
        if len(r) < 0.6 * len(d.pages):
            for g in d.pages:
                c = g.obj.get("/Contents")
                r.add(zlib.crc32(b"".join(x.read_bytes() for x in c) if isinstance(c, pikepdf.Array) else c.read_bytes() if c is not None else b""))
        os.posix_fadvise(f.fileno(), 0, 0, os.POSIX_FADV_DONTNEED)
    return r


def _contenu(p):
    """Les sommes de ce qui se lit dans le fichier : les pages d'un volume, les chapitres d'un epub. Sa couverture et sa fiche changent d'un tirage à l'autre, pas son texte."""
    if fichiers.ext(p.name) == "pdf":
        return _feuilles(p)
    epub = fichiers.ext(p.name) == "epub"
    with bornes.ouvrir(p) as z:
        return {i.CRC for i in z.infolist() if (fichiers.ext(i.filename) in ("xhtml", "html", "htm") and i.file_size > 1500 if epub else fichiers.ext(i.filename) in EXT_IMAGE and fichiers.utile(i.filename))}


def trace(p):
    """La trace d'un fichier : celle de son contenu quand on sait l'ouvrir."""
    if (fichiers.ext(p.name) == "pdf" or zipfile.is_zipfile(p)) and len(l := _contenu(p)) > 3:
        return {"s": sorted(l)[:TRACES], "n": len(l)}
    return _somme(p)


def _pareils(a, b):
    """Deux archives montrent-elles les mêmes pages ?"""
    try:
        x, y = _contenu(a), _contenu(b)
        return len(x & y) >= 0.8 * max(len(x), len(y), 1)
    except Exception:  # l'un des deux ne s'ouvre pas : rien ne dit qu'ils sont pareils
        return False


def _semblables(a, b):
    """Deux traces, (longueur, pages), sont-elles celles du même contenu ?"""
    (n, s), (m, t) = a, b
    return bool(s) and abs(m - n) <= (0.1 * n if len(s) > 1 else 0) and len(s & t) >= 0.75 * max(len(s), len(t))


def _memes(p, autre):
    """Les deux fichiers tels qu'ils sont à cet instant : une trace a pu être prise pendant qu'un livre changeait de place."""
    try:
        return not autre.samefile(p) and _somme(p) == _somme(autre)
    except OSError:
        return False


def copie(f, p, r):
    """Le livre dont celui-ci est la copie, ou None."""
    s, n = frozenset(r.get("s") or ()), r.get("n") or 0
    if not s or len(s) > 1 and n < 4 or len(s) == 1 and n < 100_000:
        return None
    la = {str(x["id"]): x for x in bibliotheque._etat.get("fiches") or []}
    for i, t in _traces().items():
        if i != str(f["id"]) and i in la and _semblables((n, s), t):
            try:
                autre = lecture.chemin(la[i])
            except lecture.Erreur:
                continue
            if autre != p and (_memes(p, autre) if len(s) == 1 else _pareils(p, autre)):
                return la[i]
    return None


def _encore(i, autre):
    """L'un des deux a pu être remplacé depuis : une copie n'en est une que tant que les deux se ressemblent."""
    a, b = (_traces().get(str(x)) for x in (i, autre))
    return bool(a and b) and _semblables(a, b)


# ---------- juger un livre ----------
def suivie(f):
    """La demande de cette série : elle connaît ses autres noms et ses tomes."""
    if not f["serie"]:
        return None
    return next((d for d in demandes.partagees() if d["oeuvre"]["est_serie"] and avoir.famille(d["oeuvre"]["genre"]) == f["sorte"] and f["serie"] in {bibliotheque.cle_serie(n) for n in avoir.noms_de(d["oeuvre"])}
                 and not demandes.homonymes(d["oeuvre"], sources.oeuvre(genre=parcourir.categorie(f), serie=f["nom_serie"], titre=f["nom_serie"], est_serie=True, auteurs=f["auteurs"]))), None)


def _oeuvre(f, d):
    g = parcourir.categorie(f)
    if d:
        return d["oeuvre"]
    serie = f["nom_serie"] if f["serie"] and f["numero"] is not None and g not in ("livre", "audio") else None
    return sources.oeuvre(genre=g, serie=serie, titre=serie or f["titre"], est_serie=bool(serie), auteurs=f["auteurs"], langue=code_langue(f["langue"]) or "fr")


def juger(f, p, o, tomes):
    """Pourquoi ce fichier n'est pas le bon livre, ou None."""
    e, chapitre, m = fichiers.ext(p.name), bool(bibliotheque.RE_CHAPITRE.search(f["titre"])), {"numero": f["numero"], "titre_fiche": f["titre"], "auteurs": f["auteurs"]}
    son = lecture.genre(f) == "son"
    if dit := controle.refus(_pieces(p) if son else [p], "audio" if son else e, o, tomes, m, chapitre):
        return dit
    vu, pourquoi = controle.preuve([p], e, o, tomes, m, chapitre)
    return pourquoi if vu == "non" else None


def _meme_livre(f, x):
    """Deux fiches du même livre : la même série et le même numéro, ou le même titre."""
    if f["serie"] and x["serie"] and f["numero"] is not None and x["numero"] is not None:
        return (f["serie"], f["numero"]) == (x["serie"], x["numero"])
    a, b = sorted((f["titre"], x["titre"]), key=len)
    if bibliotheque.autre_suite(a, b):  # « Le comte de Monte-Cristo, tome 1 » et « … tome 2 » : tous les mots y sont, sauf celui qui compte
        return False
    if (x := tome_ecrit(a)) and (y := tome_ecrit(b)) and cle_serie(x[0]) == cle_serie(y[0]):  # « 1Q84, livre 2 » et « 1Q84 - Livre 2 Juillet-Septembre »
        return True
    if re.match(r"\s*[:,.(–-]", b[len(a):]) and norm(b).startswith(norm(a)) and not tome_ecrit(b):  # « Power » et « Power, les 48 lois du pouvoir » ; pas « Fondation » et « Fondation et Empire »
        return True
    return min(couverture(a, b), couverture(b, a)) >= 0.8


def _valeur(f, p, o, tomes):
    """Ce fichier est-il bien ce que dit sa fiche ? 1 : il le montre, -1 : il montre le contraire, 0 : il ne dit rien."""
    if juger(f, p, o, tomes):
        return -1
    return int(controle.preuve([p], fichiers.ext(p.name), o, tomes, {"numero": f["numero"], "titre_fiche": f["titre"], "auteurs": f["auteurs"]}, bool(bibliotheque.RE_CHAPITRE.search(f["titre"])))[0] == "oui")


def _valeur_rangee(x):
    """La même question pour un livre de la bibliothèque, avec ce que le catalogue sait de lui."""
    d = suivie(x)
    tomes = d["tomes"] if d else []
    if not d and x["sorte"] == "dessin" and x["serie"] and (boucle := soin._etat["boucle"]):
        with contextlib.suppress(Exception):  # le catalogue ne répond pas : rien n'est prouvé
            tomes = asyncio.run_coroutine_threadsafe(_tomes([x]), boucle).result(40)
    return _valeur(x, lecture.chemin(x), _oeuvre(x, d), tomes)


def _le_faux(f, p, o, tomes, x):
    """Le même fichier sous deux noms : celui des deux que les pages confirment le mieux est le bon, l'autre n'est pas le livre annoncé."""
    copie = {"mal": "copie", "autre": x["id"]}
    if _meme_livre(f, x):
        return copie
    a, b = _valeur(f, p, o, tomes), _valeur_rangee(x)
    if a == b == 1:  # les deux noms sont justes : un album rangé seul, et le tome de sa série
        return {**copie, "deux": 1}
    if a < 0 or a < b:
        return {"mal": "faux", "dit": _c_est(x) if a < b else juger(f, p, o, tomes)}
    v, r = _lire(x["id"])
    if r.get("garde"):
        return {}  # « Garder » est une réponse définitive
    if a == b:
        return copie
    _noter(x["id"], v or version(lecture.chemin(x)), {**{k: y for k, y in r.items() if k in ("s", "n", "pages")}, "mal": "faux", "dit": _c_est(f)})
    return {}


def _c_est(x):
    nom = f"{x['nom_serie']}, tome {x['numero']:g}" if x["serie"] and x["numero"] is not None else x["titre"]
    return f"c'est « {nom} », que tu as déjà"


def _attendu(o, m, x):
    """Le livre qu'on attendait, tel qu'il se compare à `x`."""
    serie = bibliotheque.cle_serie(o.get("serie") or "") if o.get("est_serie") else ""
    return {"serie": x["serie"] if serie and x["serie"] in {bibliotheque.cle_serie(n) for n in avoir.noms_de(o)} else serie, "numero": m.get("numero"), "titre": m.get("titre_fiche") or o["titre"]}


def ecarter(p, serie, numero, titre):
    """Un faux s'en va, son contenu reste connu : le même fichier, annoncé sous un autre nom, ne prendra pas la place du même livre une seconde fois."""
    try:
        t = trace(p)
    except Exception:  # il ne s'ouvre pas, ou c'est un dossier : il reste sa version, refusée elle aussi
        return
    soin._noter(f"rejet {t['s'][0]} {t['n']} {serie or norm(titre)} {numero}", "", json.dumps({**t, "serie": serie, "numero": numero, "titre": titre}, ensure_ascii=False, separators=(",", ":")))


def refuse(src, e, o, m):
    """Ce fichier qui arrive a-t-il déjà été refusé à la place de ce livre ?"""
    if e == "images" or len(src) > 1 or not (l := [json.loads(x["dit"]) for x in base.sql("SELECT dit FROM soins WHERE cle LIKE 'rejet %'")]):
        return False
    try:
        t = trace(src[0])
    except Exception:
        return False
    return any(_semblables((t["n"], frozenset(t["s"])), (x["n"], frozenset(x["s"]))) and _meme_livre(_attendu(o, m, x), x) for x in l)


def lier(x, o, m):
    """L'album rangé et celui qui arrive sont le même, sous deux noms justes : sa fiche apprend l'autre nom, et la demande est satisfaite au lieu d'en chercher un second."""
    k = {"subtitle": o["titre"]} if not o.get("est_serie") and x["serie"] and x["numero"] is not None else {"seriesName": o["serie"], "seriesNumber": m["numero"]} if o.get("est_serie") and m.get("numero") is not None and not x["serie"] else None
    if k:
        with contextlib.suppress(grimmory.Erreur), grimmory.Client() as c:
            c.corriger(x["id"], k)
            bibliotheque.remettre(c.livre(x["id"]))


def jumeau(src, e, o, m, chapitre=False, prouve=False):
    """(pourquoi, sûr) quand ce fichier qui arrive est déjà rangé sous le nom d'un autre livre : « Nausicaä » ne peut pas être aussi « Daydream Note ». None : rien de tel.
    `prouve` : il montre bien le livre voulu. Si celui de la bibliothèque aussi, c'est le même album sous deux noms."""
    if e == "images" or chapitre or e == "audio" and len(src) > 1:
        return None
    try:
        if not (x := copie({"id": 0}, src[0], trace(src[0]))) or etat(x["id"]):
            return None
        if _meme_livre(_attendu(o, m, x), x) or (v := _valeur_rangee(x)) < 0:
            return None  # le même livre une seconde fois, ou celui de la bibliothèque est le faux
        if prouve:
            if not v:  # rien ne dit que l'autre soit le bon : la ronde en parlera
                return None
            lier(x, o, m)
        return _c_est(x), v > 0
    except Exception:  # une comparaison impossible n'accuse personne
        return None


def regarder(f, p, o, tomes, souffler=lambda: None):
    """Tout ce que la ronde retient d'un livre. `mal` : ce qui ne va pas."""
    r = ouvrir(p, souffler)
    if r.pop("ferme", None):
        return {**r, "mal": "ferme"}
    if (x := copie(f, p, r)) and (dit := _le_faux(f, p, o, tomes, x)):
        return {**r, **dit}
    if dit := juger(f, p, o, tomes):
        return {**r, "mal": "faux", "dit": dit}
    return {**r, "mal": "pages"} if r.get("pages") else r


# ---------- ce qui attend une réponse ----------
def a_voir():
    """Les livres à remplacer, tant que leur fichier n'a pas changé et que personne n'a dit de les garder."""
    fiches, r, deja = {str(f["id"]): f for f in bibliotheque._etat.get("fiches") or []}, [], set()
    dits = {l["cle"][6:]: json.loads(l["dit"]) for l in base.sql("SELECT cle, dit FROM soins WHERE cle>='ronde ' AND cle<'ronde!' AND dit LIKE '%\"mal\"%' ORDER BY quand")}
    for i, d in dits.items():
        f, autre = fiches.get(i), fiches.get(str(d.get("autre")))
        if not f or d.get("garde") or d["mal"] == "copie" and not (autre and _encore(f["id"], autre["id"])):
            continue
        if d["mal"] == "copie":  # chacun est la copie de l'autre : une seule question, une seule réponse
            la = dits.get(str(autre["id"])) or {}
            if (paire := frozenset((f["id"], autre["id"]))) in deja or la.get("garde") and la.get("autre") == f["id"]:
                continue
            deja.add(paire)
        meme = d["mal"] == "copie" and (bool(d.get("deux")) or _meme_livre(f, autre))
        r.append({**_carte(f), "mal": d["mal"], "dit": d.get("dit") or "", "pages": len(d.get("pages") or ()), "autre": _carte(autre) if autre else None, "meme": meme, "meilleur": max((f, autre), key=_merite)["id"] if meme else None})
    return r


def _merite(f):
    """De deux exemplaires du même livre, celui qui reste : celui qu'on lit, puis celui qui a sa place dans une série, puis celui dont la couverture et la fiche sont les bonnes, puis le plus ancien."""
    a = relais.aspect(parcourir.image(f)) or 1.5
    return bool(base.sql("SELECT 1 FROM lectures WHERE livre=? LIMIT 1", f["id"])), bool(f["serie"]) and f["numero"] is not None, f["sorte"] == "audio" or a > 1.15, bool(f.get("isbn")), -f["id"]


def _carte(f):
    serie = f["nom_serie"] if f["serie"] and f["numero"] is not None else ""
    return {"id": f["id"], "titre": f["titre"], "serie": serie, "numero": f["numero"] if serie else None, "genre": parcourir.categorie(f), "image": parcourir.image(f), "format": f["format"], "chapitre": bool(bibliotheque.RE_CHAPITRE.search(f["titre"]))}


def etat(i):
    """Ce que la ronde reproche à ce livre."""
    return _lire(i)[1].get("mal")


def garder(i):
    """« Garder » : la question ne revient pas, sauf si le fichier change."""
    v, r = _lire(i)
    if not r.get("mal"):
        return False
    _noter(i, v, {**r, "garde": 1})
    return True


# ---------- faire la ronde ----------
def _a_faire():
    """Les livres jamais ouverts, ou dont le fichier a changé, série par série."""
    connus = {l["cle"][6:]: l["version"] for l in base.sql("SELECT cle, version FROM soins WHERE cle>='ronde ' AND cle<'ronde!'")}
    r = collections.defaultdict(list)
    for f in bibliotheque._etat.get("fiches") or []:
        try:
            p = lecture.chemin(f)
            v = version(p)
        except (lecture.Erreur, OSError):
            continue  # le fichier vient de bouger, ou le disque n'est pas là
        if connus.get(str(f["id"])) != v:
            r[(f["sorte"], f["serie"]) if f["serie"] else ("", str(f["id"]))].append((f, p, v))
    return r


async def _tomes(l):
    """Les tomes de cette série d'après le catalogue, avec leurs couvertures."""
    await sources.calme()
    qui, nom, genre = collections.Counter(a for f in l for a in f["auteurs"][:1]).most_common(1), l[0]["nom_serie"], parcourir.categorie(l[0])
    o = avoir.connue(nom, genre) or {}
    return (await sources.fiche(sources.oeuvre(genre=genre, serie=nom, titre=nom, est_serie=True, auteurs=[a for a, _ in qui], **{k: o[k] for k in ("alias", "total", "etat") if o.get(k)})))[1]


def _une_serie(l, d, tomes, fin):
    """Un fichier à la fois, en se reposant autant qu'on travaille : personne ne doit sentir passer la ronde."""
    o, t = _oeuvre(l[0][0], d), [time.time()]

    def souffler():
        if (dt := time.time() - t[0]) > 0.3:
            time.sleep(min(dt, 2))
            t[0] = time.time()
    for f, p, v in l:
        if time.time() > fin:
            return False
        vu, avant = _lire(f["id"])
        essais = (avant.get("chute") or 0) + 1  # noté avant de l'ouvrir : un fichier qui fait tomber Tomarr n'est pas rouvert sans fin
        garde = {"garde": 1} if avant.get("garde") and (avant.get("de") or vu).lstrip("t") == v.lstrip("t") else {}  # « Garder » vaut tant que le fichier ne change pas, même quand Tomarr apprend à mieux lire
        soin._noter(f"ronde {f['id']}", v if essais > 2 else "", json.dumps({"chute": essais, **garde, **({"de": v} if garde else {})}))
        try:
            r = regarder(f, p, o if d or o["est_serie"] else _oeuvre(f, None), tomes, souffler)
        except (OSError, subprocess.SubprocessError):
            soin._noter(f"ronde {f['id']}", "", json.dumps({**garde, "de": v}) if garde else "")
            continue
        if r.get("mal") and not garde:
            journal.info("ronde, %s : %s", f["titre"], r.get("dit") or r["mal"])
        _noter(f["id"], v, {**r, **garde})
        souffler()
    return True


async def un_tour():
    """Moins d'une minute de travail. Rend vrai s'il en reste."""
    fin, a_faire = time.time() + DUREE, await asyncio.to_thread(_a_faire)
    if (l := base.lire("abimes", [])) != (reste := [i for i in l if any(f["id"] == i for f in bibliotheque._etat.get("fiches") or [])]):
        base.ecrire("abimes", reste)  # l'exemplaire sain est arrivé et a pris leur place
    for k, l in a_faire.items():
        if _etat["repos"].get(k, 0) > time.time():
            continue
        l.sort(key=lambda x: x[0]["numero"] or 0)
        f, d = l[0][0], suivie(l[0][0])
        tomes = d["tomes"] if d else []
        if not d and f["sorte"] == "dessin" and f["serie"] and any(x["numero"] is not None and not bibliotheque.RE_CHAPITRE.search(x["titre"]) for x, *_ in l):
            try:
                tomes = await _tomes([x for x, *_ in l])
            except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError):
                _etat["repos"][k] = time.time() + 6 * H
                continue
        if not await asyncio.to_thread(_une_serie, l, d, tomes, fin) or time.time() > fin:
            return True
    return False


async def boucle():
    await asyncio.sleep(240)
    while True:
        attente = 1800
        try:
            if base.lire("confort").get("ronde", True) and bibliotheque._etat.get("exact") and grimmory.actif():
                attente = 15 if await un_tour() else 1800
        except Exception as e:
            journal.warning("ronde : %r", e)
        await asyncio.sleep(attente)
