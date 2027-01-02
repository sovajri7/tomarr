"""Déposer ses propres livres : le navigateur envoie les fichiers par morceaux, Tomarr reconnaît chaque livre, propose sa fiche, puis le range comme les autres."""
import asyncio
import collections
import contextlib
import json
import logging
import re
import secrets
import shutil
import time
import unicodedata
import zipfile

from fastapi import APIRouter, Body, Depends, HTTPException, Request, Response
from lxml import etree
from starlette.requests import ClientDisconnect

from . import adultes, avoir, base, bornes, comptes, demandes, fichiers, regles, sources, suivi
from .comptes import connecte
from .texte import DESSINES, EXT_AUDIO, EXT_BD, EXT_IMAGE, EXT_LIVRE, GENRES, PARLEES, cle_serie, couverture, est_chapitre, mots, nettoyer, norm, noter, numero_fichier

journal = logging.getLogger("tomarr")
routes = APIRouter(dependencies=[Depends(connecte)])
MORCEAU = 8 * 1024 ** 2  # Cloudflare refuse au-delà de 100 Mo, et un téléphone perd moins à recommencer un petit bout
MAXI, NOMBRE, RESTE = 40 * 1024 ** 3, 400, 30 * 1024 ** 3  # par dépôt ; ce qui doit rester libre sur le disque
VIE = 24 * 3600  # un dépôt abandonné s'efface
ENTRE = tuple(dict.fromkeys(EXT_LIVRE + EXT_BD + EXT_AUDIO))
_xml = etree.XMLParser(resolve_entities=False, no_network=True, recover=True)
_verrous = collections.defaultdict(asyncio.Lock)
_ranges = {}  # les derniers dépôts rangés, pour qui redemande
_catalogues = asyncio.Semaphore(3)


# ---------- recevoir ----------
def _dossier(i):
    if not re.fullmatch(r"[0-9a-f]{20}", i or ""):
        raise HTTPException(404, "Ce dépôt n'existe plus, recommence.")
    return fichiers.dossier_temp() / f"apport-{i}"


def _ouvrir(i):
    d = _dossier(i)
    try:
        j = json.loads((d / "liste.json").read_text())
    except (OSError, ValueError):
        raise HTTPException(404, "Ce dépôt n'existe plus, recommence.")
    if j["qui"] != (comptes.moi() or {}).get("id"):
        raise HTTPException(404, "Ce dépôt n'existe plus, recommence.")
    return d, j


def _nom(n, k):
    """Le nom du fichier, sans dossier ni piège, lisible tel que tu l'as donné."""
    n = unicodedata.normalize("NFC", re.split(r"[\\/]", str(n))[-1])
    base_, e = (n.rsplit(".", 1) + [""])[:2] if "." in n else (n, "")
    return f"{fichiers.nom_sur(base_, 180).lstrip('.') or f'Fichier {k + 1}'}.{e.lower()}", e.lower()


@routes.post("/api/apports")
def commencer(liste: list[dict] = Body(embed=True)):
    """Annonce ce qui va arriver. Rien n'est accepté qui ne soit pas un livre, ni qui ne tienne sur le disque."""
    if not liste:
        raise HTTPException(400, "Choisis au moins un fichier.")
    if len(liste) > NOMBRE:
        raise HTTPException(400, f"{NOMBRE} fichiers à la fois au plus. Dépose le reste ensuite.")
    r, noms = [], set()
    for k, f in enumerate(liste):
        n, e = _nom(f.get("nom") or "", k)
        t = sources.nombre_vrai(f.get("taille"), 1, MAXI)
        if e not in ENTRE:
            raise HTTPException(415, f"« {n} » n'est pas un livre que Tomarr sait ranger. Il prend : epub, pdf, mobi, azw3, cbz, cbr, zip, rar, 7z, m4b, mp3.")
        if t is None:
            raise HTTPException(400, f"« {n} » est vide." if not f.get("taille") else f"« {n} » est trop lourd.")
        lieu = re.sub(r"\s+", " ", str(f.get("dossier") or ""))[:120]
        b, q = n, 2
        while b in noms:
            b, q = f"{n[:-len(e) - 1]} ({q}).{e}", q + 1
        noms.add(b)
        r.append({"nom": b, "taille": int(t), "dossier": lieu})
    total = sum(f["taille"] for f in r)
    if total > MAXI:
        raise HTTPException(413, "C'est trop pour une seule fois : 40 Go au plus.")
    if shutil.disk_usage(fichiers.dossier_temp()).free < 2 * total + RESTE:
        raise HTTPException(507, "Il n'y a plus assez de place sur le serveur pour recevoir ces fichiers.")
    qui = (comptes.moi() or {}).get("id")
    ouverts = 0
    for p in fichiers.dossier_temp().glob("apport-*/liste.json"):
        with contextlib.suppress(OSError, ValueError):
            ouverts += json.loads(p.read_text())["qui"] == qui
    if ouverts >= 5:
        raise HTTPException(429, "Tu as déjà cinq dépôts en cours. Termine ou annule-les d'abord.")
    i = secrets.token_hex(10)
    d = _dossier(i)
    d.mkdir(mode=0o700)
    (d / "liste.json").write_text(json.dumps({"qui": qui, "cree": time.time(), "fichiers": r}, ensure_ascii=False))
    return {"id": i, "morceau": MORCEAU, "fichiers": [f["nom"] for f in r]}


@routes.put("/api/apports/{i}/{k}")
async def recevoir(i: str, k: int, req: Request, debut: int = 0):
    """Un morceau. On peut le renvoyer sans risque : il se pose toujours à la même place."""
    d, j = await asyncio.to_thread(_ouvrir, i)
    if not 0 <= k < len(j["fichiers"]):
        raise HTTPException(404, "Ce fichier n'était pas annoncé.")
    f, p = j["fichiers"][k], d / f"{k}.recu"
    try:
        corps = await req.body()
    except ClientDisconnect:  # la connexion s'est coupée en route : le navigateur renverra ce morceau
        return Response(status_code=503)
    async with _verrous[i, k]:
        la = p.stat().st_size if p.exists() else 0
        if not 0 <= debut <= la:
            return {"recu": la}  # il manque quelque chose avant : le navigateur reprend de là
        if debut + len(corps) > f["taille"]:
            raise HTTPException(413, "Ce fichier est plus lourd qu'annoncé.")

        def ecrire():
            with open(p, "r+b" if la else "wb") as s:
                s.seek(debut)
                s.write(corps)
            return p.stat().st_size
        try:
            n = await asyncio.to_thread(ecrire)
        except OSError as e:
            raise HTTPException(507, f"Écriture impossible sur le serveur : {e.strerror or e}.")
    if n >= f["taille"]:
        _verrous.pop((i, k), None)
    return {"recu": n}


@routes.delete("/api/apports/{i}")
def abandonner(i: str):
    d, _ = _ouvrir(i)
    shutil.rmtree(d, ignore_errors=True)
    return {"ok": True}


def menage():
    """Les envois abandonnés, et les fichiers dont le rangement est fini ou que tu as retirés de la liste."""
    encore = {l["hash"] for l in base.sql("SELECT hash FROM telechargements WHERE hash LIKE 'depot-%' AND etat<>'termine'")}
    for p in [*fichiers.dossier_temp().glob("apport-*"), *fichiers.dossier_temp().glob("depot-*")]:
        with contextlib.suppress(OSError):
            if p.name not in encore and time.time() - max(x.stat().st_mtime for x in [p, *p.glob("*.recu")]) > (VIE if p.name.startswith("apport-") else 300):
                shutil.rmtree(p, ignore_errors=True)


# ---------- reconnaître ----------
TETES = {"epub": (b"PK",), "cbz": (b"PK", b"Rar!", b"7z\xbc\xaf"), "zip": (b"PK",), "cbr": (b"Rar!", b"PK", b"7z\xbc\xaf"), "rar": (b"Rar!",), "7z": (b"7z\xbc\xaf",), "cb7": (b"7z\xbc\xaf",)}


def verifier(p, e):
    """Le contenu est-il bien ce que dit son nom ? Un fichier renommé ou coupé se voit avant d'aller plus loin."""
    with open(p, "rb") as f:
        t = f.read(2048)
    if e in TETES and not t.startswith(TETES[e]) or e == "pdf" and b"%PDF-" not in t or e in ("mobi", "azw", "azw3") and t[60:68] not in (b"BOOKMOBI", b"TEXtREAd") or e == "fb2" and b"<" not in t:
        raise fichiers.Erreur(f"ce n'est pas un vrai fichier {e}")
    if e in ("epub", "zip") or e == "cbz" and t.startswith(b"PK"):
        try:
            with bornes.ouvrir(p):
                pass
        except zipfile.BadZipFile:
            raise fichiers.Erreur("ce fichier est incomplet ou abîmé")


def _txt(e):
    return re.sub(r"\s+", " ", "".join(e.itertext())[:4000]).strip()[:600] if e is not None else ""


def _de_epub(p):
    with bornes.ouvrir(p) as z:
        c = etree.fromstring(fichiers.petit(z, "META-INF/container.xml"), _xml)
        x = etree.fromstring(fichiers.petit(z, next(e.get("full-path") for e in c.iter() if str(e.tag).endswith("rootfile"))), _xml)
        images = sum(fichiers.ext(n) in EXT_IMAGE for n in z.namelist())
        textes = sum(i.file_size for i in z.infolist() if fichiers.ext(i.filename) in ("xhtml", "html", "htm"))
    r = {"auteurs": [], "dessin": images > 20 and textes < 1500 * images}
    for e in x.iter():
        n = str(e.tag).rsplit("}", 1)[-1]
        if n == "title" and not r.get("titre"):
            r["titre"] = _txt(e)
        elif n == "creator" and _txt(e):
            r["auteurs"].append(_txt(e))
        elif n == "language" and _txt(e):
            r["langue"] = _txt(e)[:2].lower()
        elif n == "identifier" and (i := sources.isbn13(_txt(e))):
            r.setdefault("isbn", i)
        elif n == "meta" and e.get("name") == "calibre:series":
            r["serie"] = (e.get("content") or "").strip()
        elif n == "meta" and e.get("name") == "calibre:series_index":
            r["numero"] = e.get("content")
        elif n == "meta" and e.get("property") == "belongs-to-collection":
            r["serie"] = _txt(e)
        elif n == "meta" and e.get("property") == "group-position":
            r["numero"] = _txt(e)
    return r


def _de_notice(b):
    """ComicInfo.xml, la fiche qu'on glisse dans les BD."""
    x = etree.fromstring(b, _xml)
    g = lambda n: _txt(x.find(n))
    return {"titre": g("Title"), "serie": g("Series"), "numero": g("Number"), "auteurs": [a.strip() for a in g("Writer").split(",") if a.strip()], "langue": g("LanguageISO")[:2].lower(),
            "isbn": sources.isbn13(g("GTIN")), "genre": "manga" if g("Manga").startswith("Yes") else None, "dessin": True}


def _de_archive(p):
    """Une BD, ou un carton de livres : on regarde la liste, on n'ouvre rien d'autre."""
    noms = [n for n in fichiers.sommaire(p) if fichiers.utile(n)]
    ext = [fichiers.ext(n) for n in noms]
    livres = [n for n, e in zip(noms, ext) if e in ENTRE]
    if any(e in EXT_AUDIO for e in ext):
        return {"genre": "audio", "dedans": sum(e in EXT_AUDIO for e in ext)}
    if livres:
        dessins = sum(fichiers.ext(n) in ("cbz", "cbr", "cb7") for n in livres)
        return {"dessin": dessins * 2 >= len(livres), "dedans": len(livres), "contenu": livres}
    r = {"dessin": True, "images": sum(e in EXT_IMAGE for e in ext)}
    if zipfile.is_zipfile(p):
        with bornes.ouvrir(p) as z:
            n = next((i for i in z.infolist() if i.filename.rsplit("/", 1)[-1].lower() == "comicinfo.xml" and i.file_size < 2 ** 20), None)
            if n:
                with contextlib.suppress(Exception):
                    r.update({k: v for k, v in _de_notice(bornes.lire(z, n)).items() if v})
    return r


def _de_pdf(p):
    import pikepdf
    with pikepdf.open(p) as d:
        i = d.docinfo
        t, a = (re.sub(r"\s+", " ", str(i.get(k, ""))[:4000]).strip()[:600] for k in ("/Title", "/Author"))
        n = len(d.pages)
    return {"titre": t if len(t) > 2 and not re.search(r"\.(docx?|indd|qxd|pdf|tex|xls)\b|^(microsoft|untitled|sans titre|document\b)|^(?=[\w-]*\d)[\w-]+$", t, re.I) else "", "auteurs": [a] if a and "@" not in a and len(a) < 80 else [], "pages": n}


def _de_audio(p):
    import subprocess
    r = subprocess.run(["ffprobe", *fichiers.SONS, "-v", "error", "-show_entries", "format_tags", "-of", "json", str(p)], capture_output=True, text=True, errors="replace", timeout=60)
    t = {k.lower(): str(v).strip() for k, v in (json.loads(r.stdout or "{}").get("format", {}).get("tags") or {}).items()}
    auteur = t.get("album_artist") or t.get("artist") or ""
    return {"titre": t.get("album") or (t.get("title") if fichiers.ext(p) in ("m4b", "m4a") else "") or "", "auteurs": [a.strip() for a in re.split(r"[,;/]", auteur) if a.strip()][:4], "genre": "audio"}


def lire_fiche(p, nom):
    """Ce que le fichier dit de lui-même, puis ce que dit son nom."""
    e = fichiers.ext(nom)
    verifier(p, e)
    r = {}
    try:
        if e == "epub":
            r = _de_epub(p)
        elif e == "pdf":
            r = _de_pdf(p)
        elif e in EXT_AUDIO:
            r = _de_audio(p)
        elif e in EXT_BD:
            r = _de_archive(p)
    except fichiers.Erreur:
        raise
    except Exception:  # une fiche illisible n'empêche pas de ranger le livre
        journal.info("fiche illisible dans %s", nom)
    if e in EXT_AUDIO:
        r["genre"] = "audio"
    tige = nom.rsplit(".", 1)[0]
    r["isbn"] = r.get("isbn") or sources.isbn13(next(iter(re.findall(r"97[89][\d-]{10,14}", tige)), ""))
    try:
        r["numero"] = float(str(r["numero"]).replace(",", ".")) if r.get("numero") not in (None, "") else None
    except ValueError:
        r["numero"] = None
    if r["numero"] is None:
        r["numero"] = numero_fichier(nom, r.get("serie") or "", "manga" if r.get("dessin") else "livre")
    if r["numero"] is not None and r["numero"] == int(r["numero"]):
        r["numero"] = int(r["numero"])
    r["chapitre"] = est_chapitre(nom)
    r["du_nom"] = _titre_du_nom(tige)
    return r


RE_COUPE = re.compile(r"(?:(?<!\s)\s++)?(?:[-–_#]\s*+)?\b(?:tomes?|vol(?:ume)?s?|t|v|chap(?:itre)?s?|chp?|n[°º])[\s.]*+0*\d{1,4}\b.*$|(?:(?<!\s)\s++)?[-–#]\s*+0*\d{1,4}\b.*$|(?<!\s)\s++0*\d{1,3}$", re.I)


def _titre_du_nom(tige):
    """« Auteur - Titre [EPUB] (2019) » : ce qu'on demandera aux catalogues."""
    s = re.sub(r"[\[({][^\])}]*[\])}]", " ", tige)  # les étiquettes d'abord : sans leurs crochets, on ne les distinguerait plus du titre
    s = re.sub(r"97[89][\d-]{10,14}", " ", nettoyer(s if re.search(r"\w", s) else tige))
    s = re.sub(r"\s+", " ", s).strip(" -–_.")
    return (RE_COUPE.sub("", s).strip(" -–_.") or s)[:120]


def _lots(l):
    """Réunit les tomes d'une même série et les pistes d'un même livre audio. Le reste : un livre par fichier."""
    r = {}
    for k, (f, x) in enumerate(l):
        e = fichiers.ext(f["nom"])
        if x.get("erreur"):
            cle = ("erreur", k)
        elif x.get("genre") == "audio":
            cle = ("audio", f["dossier"] or cle_serie(x.get("titre") or "") or "pistes") if e not in ("m4b",) and not x.get("dedans") else ("audio", k)
        elif x.get("dessin") or x["numero"] is not None:
            nom = cle_serie(x.get("serie") or x["du_nom"])
            cle = ("serie", nom) if nom and not x.get("dedans") else ("seul", k)
        else:
            cle = ("titre", cle_serie(x.get("titre") or x["du_nom"]))  # le même livre en epub et en pdf
        r.setdefault(cle, []).append(k)
    return list(r.items())


def _souhaite(x, genre):
    """La demande en attente que ce livre vient combler."""
    dits = [t for t in (" ".join([*x["auteurs"], x["serie"] or x["titre"], f"T{x['numeros'][0]}" if x["numeros"] and x["serie"] else ""]).strip(), x["du_nom"]) if t]
    for d in demandes.toutes():
        o = d["oeuvre"]
        if (o["genre"] == "audio") != (genre == "audio") or genre != "audio" and x["dessin"] != (o["genre"] in DESSINES):
            continue
        for t in dits:
            v = noter(t, None, None, {**o, "numero": None}, "fr")
            if v["correspond"] and v["note"] >= 40:
                return d
    return None


def _ressemble(o, x):
    noms = [o.get("serie"), o["titre"], *(o.get("alias") or [])]
    n = max((min(couverture(a, b), couverture(b, a)) for a in (x["serie"], x["titre"], x["du_nom"]) if a for b in noms if b), default=0)
    dit = " ".join([*x["auteurs"], x["du_nom"]])
    auteur = any(mots(a) and mots(a)[-1] in mots(dit) for a in o.get("auteurs") or [])
    dedans = max((couverture(b, x["du_nom"]) for b in noms if b and len(mots(b)) > 1), default=0) if auteur else 0  # « Herbert - Dune » : le nom du fichier contient l'auteur et le titre
    return max(n, dedans * 0.95) + 0.3 * auteur


async def _catalogue(x, genre, sien=None):
    """Les fiches qui ressemblent à ce livre, la plus sûre d'abord. `sien` : ce qui suffit à dire que c'est lui."""
    l = {}

    async def demander(q, g):
        with contextlib.suppress(Exception):
            async with asyncio.timeout(9):
                async for r in sources.chercher(q, g):
                    for rang in r["rayons"].values():
                        for o in rang:
                            l.setdefault((o["genre"], o["id"]), o)
    async with _catalogues:
        if x["isbn"]:
            await demander(x["isbn"], "livre")
            if l:
                return [o for o in l.values() if adultes.visible(o)][:1]
        portee = genre if genre in ("livre", "audio") else "tout"
        q = x["serie"] or x["titre"] or x["du_nom"]
        await demander(q, portee)
        if not any(_ressemble(o, x) >= 1 or sien and sien(o) for o in l.values()) and norm(q) != norm(x["du_nom"]):
            await demander(x["du_nom"], portee)
    famille = DESSINES if x["dessin"] else (genre,)
    notes = sorted(((max(_ressemble(o, x), 0.9 if sien and sien(o) else 0), o) for o in l.values() if o["genre"] in famille and adultes.visible(o)), key=lambda c: (-round(c[0], 2), c[1]["genre"] != genre, not c[1]["est_serie"] if x["numeros"] else c[1]["est_serie"], not c[1]["image"]))
    return [{**o, "_n": n} for n, o in notes if n >= 0.7][:5]


async def _reconnaitre(cle, l):
    """Un lot : ce que c'est, et ce qu'on propose d'en faire."""
    un = l[0][1]
    nums = [x["numero"] for _, x in l]
    x = {"titre": un.get("titre") or "", "serie": next((y["serie"] for _, y in l if y.get("serie")), "") or "", "auteurs": next((y["auteurs"] for _, y in l if y.get("auteurs")), []), "du_nom": un["du_nom"],
         "isbn": un.get("isbn") if len(l) == 1 else None, "dessin": bool(un.get("dessin")), "numeros": [n for n in nums if n is not None]}
    genre = un.get("genre") or ("manga" if x["dessin"] else "livre")
    d = await asyncio.to_thread(_souhaite, x, genre)
    voie = [d["oeuvre"]] if d else await _catalogue(x, genre)
    egaux = [o for o in voie[1:] if not d and o["_n"] >= voie[0]["_n"]]  # à égalité : le même livre réédité ne fait pas hésiter, un homonyme si
    plume = lambda o: {mots(a)[-1] for a in o["auteurs"] if mots(a)}
    sure = bool(d) or bool(voie) and (bool(x["isbn"]) or voie[0].get("_n", 0) >= 0.98 and (genre != "livre" or all(norm(o["titre"]) == norm(voie[0]["titre"]) and plume(o) & plume(voie[0]) for o in egaux)))
    for o in voie:
        o.pop("_n", None)
    serie = bool(x["serie"] or x["numeros"] and (x["dessin"] or len(l) > 1) or un.get("dedans", 0) > 1 and x["dessin"])
    r = {"nom": x["serie"] or x["titre"] or x["du_nom"], "auteurs": x["auteurs"], "genre": voie[0]["genre"] if voie and sure else genre, "langue": un.get("langue") if un.get("langue") in PARLEES else "autre" if un.get("langue") else regles.maison(),
         "serie": serie, "chapitres": all(y["chapitre"] for _, y in l), "oeuvres": voie, "sure": sure, "demande": d["id"] if d else None, "dedans": un.get("dedans") or 0}
    if sure:
        o = voie[0]
        if o["est_serie"]:
            eus = await asyncio.to_thread(demandes.acquis, o)
            r["deja"] = [n for n in x["numeros"] if n in eus]
        else:
            m = await asyncio.to_thread(avoir.marquer, dict(o))
            r["deja"] = [None] if m["possede"] or m["depose"] else []
    return r


@routes.post("/api/apports/{i}/lire")
async def lire(i: str):
    """Tout est arrivé : on regarde ce que c'est."""
    d, j = await asyncio.to_thread(_ouvrir, i)

    def examiner():
        l = []
        for k, f in enumerate(j["fichiers"]):
            p = d / f"{k}.recu"
            if not p.is_file() or p.stat().st_size != f["taille"]:
                raise HTTPException(409, f"« {f['nom']} » n'est pas arrivé en entier. Renvoie-le.")
            try:
                l.append((f, lire_fiche(p, f["nom"])))
            except (fichiers.Erreur, OSError) as e:
                l.append((f, {"erreur": str(e), "du_nom": f["nom"], "numero": None}))
        return l
    l = await asyncio.to_thread(examiner)
    lots = _lots(l)

    async def un(cle, ks):
        k = {"fichiers": [{"k": k, "nom": l[k][0]["nom"], "taille": l[k][0]["taille"], "numero": l[k][1]["numero"]} for k in ks]}
        if cle[0] == "erreur":
            return {**k, "erreur": l[ks[0]][1]["erreur"]}
        return {**k, **await _reconnaitre(cle, [l[x] for x in ks])}
    r = await asyncio.gather(*(un(c, ks) for c, ks in lots))
    return {"lots": r}


# ---------- ranger ----------
@routes.post("/api/apports/{i}/ranger")
def ranger(i: str, lots: list[dict] = Body(embed=True)):
    """Chaque lot part dans la même file que les téléchargements : même préparation, même suivi, même place dans Grimmory."""
    if (comptes.moi()["id"], i) in _ranges:  # la réponse s'était perdue en route : c'est déjà fait
        return {"ids": _ranges[comptes.moi()["id"], i]}
    d, j = _ouvrir(i)
    pris, prets = set(), []
    for x in lots[:NOMBRE]:
        ks = [k for k in x.get("fichiers") or [] if isinstance(k, int) and 0 <= k < len(j["fichiers"]) and k not in pris]
        if not ks:
            continue
        pris.update(ks)
        o = sources.nettoyer(x["oeuvre"]) if isinstance(x.get("oeuvre"), dict) else None
        if o is None:
            titre = " ".join(str(x.get("titre") or "").split())[:200]
            serie = bool(x.get("serie"))
            o = sources.oeuvre(genre=x.get("genre"), titre=titre, serie=titre if serie else None, est_serie=serie, auteurs=[a for a in (" ".join(str(a).split())[:80] for a in (x.get("auteurs") or [])[:6]) if a], source="Dépôt", id="depot:" + secrets.token_hex(6))
        if o["genre"] not in GENRES or not norm(o["titre"]):
            raise HTTPException(400, "Donne un titre et une catégorie à chaque livre.")
        if x.get("langue") in (*PARLEES, "autre"):
            o["langue"] = x["langue"]
        n = sources.nombre_vrai(x.get("numero"), 0, 5000)
        prets.append((o, int(n) if n is not None and n == int(n) else n, ks))
    if not prets:
        raise HTTPException(400, "Il n'y a rien à ranger.")
    ids = []
    for o, n, ks in prets:
        noms = [j["fichiers"][k]["nom"] for k in ks]
        manque = [m for k, m in zip(ks, noms) if not (d / f"{k}.recu").is_file()]
        if manque:
            raise HTTPException(409, f"« {manque[0]} » n'est pas arrivé en entier. Renvoie-le.")
        q = demandes.trouver(o)
        v = {"titre": noms[0] if len(noms) == 1 else f"{len(noms)} fichiers", "indexeur": "Déposé", "taille": sum(j["fichiers"][k]["taille"] for k in ks), "langue": o["langue"], "depot": True}
        cle = "depot-" + secrets.token_hex(8)
        la = fichiers.dossier_temp() / cle
        la.mkdir()
        for k, m in zip(ks, noms):
            sous = la / fichiers.nom_sur(j["fichiers"][k]["dossier"], 80) if j["fichiers"][k]["dossier"] else la
            sous.mkdir(exist_ok=True)
            (d / f"{k}.recu").rename(sous / m)
        ids.append(suivi.ajouter(cle, o, q["tomes"] if q else [], n if len(ks) == 1 else None, v, None, demande=q["id"] if q else None))  # noté une fois tout en place : le rangement peut commencer aussitôt
    shutil.rmtree(d, ignore_errors=True)  # ce que tu as décoché ne reste pas sur le serveur
    _ranges[comptes.moi()["id"], i] = ids
    while len(_ranges) > 50:
        _ranges.pop(next(iter(_ranges)))
    return {"ids": ids}
