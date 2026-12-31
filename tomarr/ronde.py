"""La ronde : chaque livre rangé est ouvert une fois, puis seulement quand son fichier change. Elle cherche les pages illisibles, le volume qui est la copie d'un autre,
celui qui porte la couverture d'un autre tome, et le livre qui n'est pas le bon. L'admin ne voit que ceux-là : il remplace ou il garde, et la question ne revient pas."""
import asyncio
import collections
import json
import logging
import os
import subprocess
import time
import zipfile
import zlib

import httpx

from . import avoir, base, bibliotheque, bornes, controle, demandes, fichiers, grimmory, lecture, parcourir, soin, sources
from .texte import EXT_IMAGE, code_langue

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
        _etat["traces"] = {l["cle"][6:]: (d["n"], frozenset(d["s"])) for l in base.sql("SELECT cle, dit FROM soins WHERE cle LIKE 'ronde %'") if (d := json.loads(l["dit"] or "{}")).get("s")}
    return _etat["traces"]


def version(p):
    """Ce qui change quand le fichier change."""
    s = p.stat()
    return f"{s.st_size}-{int(s.st_mtime)}"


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
            return {"s": s, "n": n, **({"pages": mal} if mal else {})} if e != "epub" else {**_somme(p), **({"ferme": 1} if mal else {})}
        if e in fichiers.ARCHIVES:
            r = subprocess.run(["bsdtar", "-xOf", str(p)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=900)
            return {**_somme(p), **({"ferme": 1} if r.returncode else {})}
        if e == "pdf":
            import pikepdf
            with pikepdf.open(p) as d:
                return {**_somme(p), **({} if len(d.pages) else {"ferme": 1})}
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


def _pareils(a, b):
    """Deux archives montrent-elles les mêmes pages ?"""
    try:
        with bornes.ouvrir(a) as x, bornes.ouvrir(b) as y:
            x, y = ({i.CRC for i in z.infolist() if fichiers.ext(i.filename) in EXT_IMAGE} for z in (x, y))
            return len(x & y) >= 0.8 * max(len(x), len(y), 1)
    except (OSError, zipfile.BadZipFile):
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


def regarder(f, p, o, tomes, souffler=lambda: None):
    """Tout ce que la ronde retient d'un livre. `mal` : ce qui ne va pas."""
    r = ouvrir(p, souffler)
    if r.pop("ferme", None):
        return {**r, "mal": "ferme"}
    if x := copie(f, p, r):
        return {**r, "mal": "copie", "autre": x["id"]}
    if dit := juger(f, p, o, tomes):
        return {**r, "mal": "faux", "dit": dit}
    return {**r, "mal": "pages"} if r.get("pages") else r


# ---------- ce qui attend une réponse ----------
def a_voir():
    """Les livres à remplacer, tant que leur fichier n'a pas changé et que personne n'a dit de les garder."""
    fiches, r = {str(f["id"]): f for f in bibliotheque._etat.get("fiches") or []}, []
    for l in base.sql("SELECT cle, dit FROM soins WHERE cle LIKE 'ronde %' AND dit LIKE '%\"mal\"%' ORDER BY quand"):
        f, d = fiches.get(l["cle"][6:]), json.loads(l["dit"])
        autre = fiches.get(str(d.get("autre")))
        if not f or d.get("garde") or d["mal"] == "copie" and not (autre and _encore(f["id"], autre["id"])):
            continue
        r.append({**_carte(f), "mal": d["mal"], "dit": d.get("dit") or "", "pages": len(d.get("pages") or ()), "autre": _carte(autre) if autre else None})
    return r


def _carte(f):
    serie = f["nom_serie"] if f["serie"] and f["numero"] is not None else ""
    return {"id": f["id"], "titre": f["titre"], "serie": serie, "numero": f["numero"] if serie else None, "genre": parcourir.categorie(f), "image": parcourir.image(f), "chapitre": bool(bibliotheque.RE_CHAPITRE.search(f["titre"]))}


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
    connus = {l["cle"][6:]: l["version"] for l in base.sql("SELECT cle, version FROM soins WHERE cle LIKE 'ronde %'")}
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
    qui = collections.Counter(a for f in l for a in f["auteurs"][:1]).most_common(1)
    return (await sources.fiche(sources.oeuvre(genre=parcourir.categorie(l[0]), serie=l[0]["nom_serie"], titre=l[0]["nom_serie"], est_serie=True, auteurs=[a for a, _ in qui])))[1]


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
        essais = (_lire(f["id"])[1].get("chute") or 0) + 1  # noté avant de l'ouvrir : un fichier qui fait tomber Tomarr n'est pas rouvert sans fin
        soin._noter(f"ronde {f['id']}", v if essais > 2 else "", json.dumps({"chute": essais}))
        try:
            r = regarder(f, p, o if d or o["est_serie"] else _oeuvre(f, None), tomes, souffler)
        except (OSError, subprocess.SubprocessError):
            soin._noter(f"ronde {f['id']}")
            continue
        if r.get("mal"):
            journal.info("ronde, %s : %s", f["titre"], r.get("dit") or r["mal"])
        _noter(f["id"], v, r)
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
