"""Changer la couverture d'un livre, ou dire que c'en est un autre. Réservé à l'admin.

Les propositions viennent des catalogues de Tomarr et des recherches de Grimmory, ensemble et au fil de l'eau ; c'est toujours Grimmory qui enregistre."""
import asyncio
import contextlib
import json
import logging
import re
import secrets
import time
from urllib.parse import urljoin

import httpx
from fastapi import APIRouter, Body, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse

from . import bibliotheque, couvertures as images_, enligne, flux, grimmory, indexeurs, lecture, livres, logos, parcourir, pose, relais, soin, sources
from .comptes import connecte
from .texte import DESSINES, cle_serie, couverture, norm

journal = logging.getLogger("tomarr")
routes = APIRouter(dependencies=[Depends(connecte)])
MAXI = 12_000_000
NOMS = {"Amazon": "Amazon", "GoodReads": "Goodreads", "Google": "Google Livres", "Hardcover": "Hardcover", "Comicvine": "Comic Vine", "OpenLibrary": "Open Library", "Audible": "Audible", "AppleBooks": "Apple Books", "Ranobedb": "RanobeDB", "Douban": "Douban", "Lubimyczytac": "Lubimyczytać"}
# ce qui désigne l'œuvre chez les autres : jamais gardé d'une identité à l'autre
TRACES = ("asin", "goodreadsId", "googleId", "hardcoverId", "hardcoverBookId", "comicvineId", "audibleId", "applebooksId", "openlibraryId", "isbn10", "amazonRating", "amazonReviewCount", "goodreadsRating", "goodreadsReviewCount",
          "hardcoverRating", "hardcoverReviewCount", "audibleRating", "audibleReviewCount", "applebooksRating", "applebooksReviewCount")
CLES = {"amazon": "Amazon", "goodReads": "GoodReads", "google": "Google", "hardcover": "Hardcover", "comicvine": "Comicvine", "openLibrary": "OpenLibrary", "audible": "Audible", "appleBooks": "AppleBooks", "ranobedb": "Ranobedb", "douban": "Douban", "lubimyczytac": "Lubimyczytac"}
_actifs = {"quand": 0, "l": []}
_propositions = {}  # numéro donné au navigateur -> (quand, traces, adresse de la couverture)


def _de_quoi(i):
    f = livres._ouvrir(lecture.fiche, i)
    serie = f["nom_serie"] if f["numero"] is not None else ""
    return {"genre": parcourir.categorie(f), "titre": f["titre"], "serie": serie, "numero": f["numero"], "auteur": (f["auteurs"] or [""])[0], "signataires": f["auteurs"] or []}


def _sse(methode, chemin, corps, poser):
    """Les réponses de Grimmory arrivent une par une ; chacune est transmise dès qu'elle est là."""
    with grimmory.Client() as c:
        jeton = c._entrer()
        with c.c.stream(methode, c.url + "/api/v1" + chemin, json=corps, timeout=httpx.Timeout(45, connect=8), headers={"Authorization": f"Bearer {jeton}", "Accept": "text/event-stream"}) as r:
            if r.status_code >= 400:
                raise grimmory.Erreur("le compte Grimmory n'a pas ce droit" if r.status_code == 403 else f"erreur {r.status_code}")
            for ligne in r.iter_lines():
                if ligne.startswith("data:") and len(ligne) < 400_000:
                    try:
                        poser(json.loads(ligne[5:]))
                    except ValueError:
                        pass


def oublier():
    _actifs["quand"] = 0


def fournisseurs():
    """Les sites où Grimmory a le droit de chercher. Seuls leurs noms sortent d'ici, jamais leurs clés."""
    if time.time() - _actifs["quand"] > 600:
        with grimmory.Client() as c:
            p = (c.appel("GET", "/settings") or {}).get("metadataProviderSettings") or {}
        _actifs.update(quand=time.time(), l=[n for k, n in CLES.items() if isinstance(p.get(k), dict) and p[k].get("enabled")])
    return _actifs["l"]


async def _ensemble(taches):
    """Fait avancer toutes les recherches ensemble. Une source en panne n'arrête pas les autres."""
    file, boucle = asyncio.Queue(), asyncio.get_running_loop()

    async def un(nom, f):
        try:
            await asyncio.wait_for(f(lambda x: boucle.call_soon_threadsafe(file.put_nowait, x)), 50)
        except Exception as e:
            journal.info("recherche %s : %s", nom, type(e).__name__)
            boucle.call_soon_threadsafe(file.put_nowait, {"panne": nom})
        finally:
            boucle.call_soon_threadsafe(file.put_nowait, None)
    l, reste = [asyncio.create_task(un(n, f)) for n, f in taches], len(taches)
    try:
        while reste:
            x = await file.get()
            if x is None:
                reste -= 1
            else:
                yield x
    finally:
        for t in l:
            t.cancel()


def _flux(g):
    async def f():
        async for x in g:
            yield json.dumps(x, ensure_ascii=False) + "\n"
        yield json.dumps({"fini": True}) + "\n"
    return StreamingResponse(f(), media_type="application/x-ndjson", headers={"X-Accel-Buffering": "no", "Cache-Control": "no-store"})


# ---------- la couverture ----------
def _grande(u):
    return re.sub(r"/\d+x\d+bb", "/1200x1800bb", u).replace("_SCLZZZZZZZ_", "_SL1500_")


@routes.get("/api/livre/{i}/couvertures")
async def couvertures(i: int, q: str = ""):
    """Des couvertures possibles : celle du même tome chez les libraires d'abord, puis ce que donne une recherche d'images."""
    d = await asyncio.to_thread(_de_quoi, i)
    q = " ".join(q.split())[:200] or " ".join(x for x in ((f"{d['serie']} tome {d['numero']:g}" if d["serie"] else d["titre"]), d["auteur"]) if x)
    audio, n = d["genre"] == "audio", re.search(r"\b(?:tome|t|vol(?:ume)?)\s*0*(\d{1,4})\b", q, re.I)
    n = int(n[1]) if n else d["numero"]
    nu = re.sub(r"(?:(?<!\s)\s++)?\b(?:tome|t|vol(?:ume)?)\s*+0*\d{1,4}\b", "", q, flags=re.I)

    vus = set()

    def dire(poser):

        def f(url, de, titre="", large=None, haut=None):
            u = re.sub(r"^http:", "https:", url or "")
            if u.startswith("https://") and len(u) < 1500 and u not in vus:
                vus.add(u)
                poser({"url": _grande(u), "mini": relais.adresse(u), "de": de, "titre": titre, "l": large, "h": haut})
        return f

    async def serie(poser):
        if d["serie"] and not audio:
            if d["genre"] in ("webtoon", "manga") and (d["genre"] == "webtoon" or n is None or "- Chapitre " in d["titre"]):  # l'affiche de la série
                for u, de in await soin.affiches(d["serie"]):
                    dire(poser)(u, de, f"Affiche, {de}")
            o, tomes = await sources.fiche(sources.oeuvre(genre=d["genre"], serie=d["serie"], titre=d["serie"], est_serie=True, auteurs=[d["auteur"]] if d["auteur"] else []))
            t, f = next((t for t in tomes if t["numero"] == n), {}), dire(poser)
            f(t.get("image"), "Catalogue", f"{d['serie']}, tome {n:g}" if n is not None else d["serie"])
            if t.get("isbn13"):
                for u in sources.images_isbn(t["isbn13"]):
                    f(u, "Édition papier", f"ISBN {t['isbn13']}")
            for langue, k, u in await enligne.habits(indexeurs.client(), [d["serie"]], d["signataires"]) if d["genre"] == "manga" and n is not None else ():
                if k == n and langue in HABITS:
                    f(u, "MangaDex", f"{HABITS[langue]}, tome {n:g}")

    async def libraires(poser):
        f, l = dire(poser), await (sources.audible(nu, 20) if audio else sources.apple(q, limite=40))
        titre = d["serie"] or d["titre"]
        for o in sorted(l, key=lambda o: (o["numero"] != n, -couverture(titre, f"{o['serie'] or ''} {o['titre']}")))[:14]:
            if d["serie"] and d["genre"] in DESSINES and n is not None and o["numero"] not in (n, None):
                continue  # l'image d'un autre tome n'a rien à faire ici
            if couverture(titre, f"{o['serie'] or ''} {o['titre']}") >= .5 or couverture(nu, f"{o['titre']} {' '.join(o['auteurs'])}") >= .6:
                f(o["image"], o["source"], o["titre"])

    async def images(poser):
        f = dire(poser)
        await asyncio.to_thread(_sse, "POST", f"/books/{i}/metadata/covers", {"title": nu, "author": "" if d["auteur"] in q else d["auteur"], "coverType": "audiobook" if audio else "ebook"},
                                lambda x: f(x.get("url"), "Recherche d'images", "", x.get("width"), x.get("height")))
    return _flux(_ensemble([("le catalogue", serie), ("les libraires", libraires), ("la recherche d'images", images)]))


# ---------- habiller toute une série dans la même édition ----------
HABITS = {"fr": "Édition française", "en": "Édition anglaise", "ja": "Édition japonaise"}
_vetues = {}  # série -> la tâche en cours


async def _habits(i):
    """Les tomes que l'on a de cette série, et pour chaque édition l'image de chacun."""
    d = await asyncio.to_thread(_de_quoi, i)
    if not d["serie"] or d["genre"] not in ("manga", "bd", "comic") or "- Chapitre " in d["titre"]:
        return d, {}, {}
    miens = {f["numero"]: f["id"] for f in bibliotheque.index()["fiches"] if f["nom_serie"] == d["serie"] and f["dessin"] and f["numero"] is not None and "- Chapitre " not in f["titre"]}
    r = {k: {} for k in HABITS}
    fiche = sources.fiche(sources.oeuvre(genre=d["genre"], serie=d["serie"], titre=d["serie"], est_serie=True, auteurs=d["signataires"]))
    l = await asyncio.gather(fiche, enligne.habits(indexeurs.client(), [d["serie"]], d["signataires"]) if d["genre"] == "manga" else asyncio.sleep(0, []), return_exceptions=True)
    for langue, n, u in l[1] if not isinstance(l[1], Exception) else ():
        if langue in r:
            r[langue].setdefault(n, u)
    for t in l[0][1] if not isinstance(l[0], Exception) else ():
        if t.get("image") and not images_.etrangere(t["image"]):  # le catalogue français d'abord, MangaDex pour ce qui lui manque
            r["fr"][t["numero"]] = images_.taille(t["image"], True)
    return d, miens, {k: v for k, t in r.items() if len(v := {n: u for n, u in t.items() if n in miens}) > 1}


@routes.get("/api/livre/{i}/habits")
async def habits(i: int):
    d, miens, l = await _habits(i)
    return [{"langue": k, "nom": HABITS[k], "n": len(v), "sur": len(miens), "image": relais.adresse(v.get(d["numero"]) or v[min(v)])} for k, v in l.items()]


@routes.put("/api/livre/{i}/habits")
async def vetir(i: int, langue: str = Body(embed=True)):
    """Chaque tome prend l'image de cette édition. Ceux qu'elle n'a pas gardent la leur."""
    d, miens, l = await _habits(i)
    if langue not in l:
        raise HTTPException(404, "Cette édition n'a pas de couvertures pour cette série.")
    if (t := _vetues.get(d["serie"])) and not t.done():
        raise HTTPException(409, "Cette série change déjà d'habit, patiente un instant.")

    async def faire():
        for n, u in sorted(l[langue].items(), key=lambda x: (x[0] != d["numero"], x[0])):  # celui que l'on regarde d'abord
            try:
                b = await _chercher(u)
            except HTTPException:
                continue
            if images_.dimensions(b)[0] >= 300:
                await asyncio.to_thread(pose.confier, miens[n], images_.propre(b))
            await asyncio.sleep(.2)
    _vetues[d["serie"]] = asyncio.create_task(faire())
    return {"n": len(l[langue])}


async def _chercher(url):
    """L'image à cette adresse, jamais prise dans le réseau de la maison. Une connexion abîme parfois un envoi : trois essais."""
    for essai in range(3):
        ou, b = url, b""
        try:
            for _ in range(5):
                if not await flux.permis(flux.AILLEURS, ou):
                    raise HTTPException(400, "Tomarr ne va pas à cette adresse.")
                async with indexeurs.client().stream("GET", ou, headers=images_.entetes(ou), timeout=httpx.Timeout(25, connect=8)) as r:
                    if r.is_redirect:
                        ou = urljoin(ou, r.headers["location"])
                        continue
                    if 400 <= r.status_code < 500 and r.status_code != 429:
                        break
                    r.raise_for_status()
                    async for x in r.aiter_bytes():
                        b += x
                        if len(b) > MAXI:
                            raise HTTPException(413, "Cette image est trop lourde.")
                break
            if im := await asyncio.to_thread(images_.lisible, b):
                return im
            break
        except httpx.HTTPError:
            await asyncio.sleep(.4 * 2 ** essai)
    raise HTTPException(502, "Ce site n'a pas donné son image.")


def _etat(i):
    return {"ok": True, "image": parcourir.image(livres._ouvrir(lecture.fiche, i)), "en_route": pose.version(i) is not None, "souci": pose.souci(i)}


def _poser(i, b=None, rendre=False):
    """Tous les écrans la montrent aussitôt ; Grimmory l'enregistre à son rythme."""
    livres._ouvrir(lecture.fiche, i)
    pose.confier(i, b, rendre)
    return _etat(i)


@routes.get("/api/livre/{i}/couverture")
def ou_en_est(i: int):
    return _etat(i)


@routes.put("/api/livre/{i}/couverture")
async def prendre(i: int, url: str = Body(embed=True)):
    if not re.fullmatch(r"https://[^\s\"'<>\\]{4,1500}", url):
        raise HTTPException(400, "Il faut l'adresse d'une image, qui commence par https://.")
    b = await _chercher(url)
    return await asyncio.to_thread(_poser, i, b)


@routes.post("/api/livre/{i}/couverture")
async def deposer(i: int, req: Request):
    """Une image de ton appareil."""
    b = b""
    async for x in req.stream():
        b += x
        if len(b) > MAXI:
            raise HTTPException(413, "Cette image est trop lourde.")
    if logos.nature(b) not in ("image/jpeg", "image/png", "image/webp"):
        raise HTTPException(400, "Choisis une image JPEG, PNG ou WebP.")
    return await asyncio.to_thread(_poser, i, b)


@routes.delete("/api/livre/{i}/couverture")
def rendre(i: int):
    """La première page du fichier, comme au premier jour."""
    f, b = livres._ouvrir(lecture.fiche, i), None
    with contextlib.suppress(Exception):  # un livre audio, un fichier qui s'ouvre mal : l'ancienne reste jusqu'à la réponse de Grimmory
        b = images_.lisible(lecture.face(lecture.chemin(f), lecture.genre(f)))
    return _poser(i, b, True)


# ---------- l'identité ----------
def _proposer(de, traces=None, image=None, **k):
    for x in [x for x, v in _propositions.items() if v[0] < time.time() - 3600]:
        _propositions.pop(x, None)
    j = secrets.token_urlsafe(9)
    image = re.sub(r"^http:", "https:", image or "")
    image = _grande(image) if image.startswith("https://") else None
    _propositions[j] = (time.time(), {c: v for c, v in (traces or {}).items() if c in TRACES and v not in (None, "", [])}, image)
    r = {"titre": "", "serie": "", "numero": None, "auteurs": [], "editeur": "", "date": "", "isbn": "", "langue": "", "genres": [], "resume": "", "pages": None}
    r.update({c: v for c, v in k.items() if v not in (None, "", [])})
    r["resume"] = sources.propre(r["resume"])[:6000]
    return {**r, "jeton": j, "de": de, "image": relais.adresse(image)}


def _de_grimmory(m):
    return _proposer(NOMS.get(m.get("provider"), m.get("provider") or "Grimmory"), m, m.get("thumbnailUrl"), titre=m.get("title"), serie=m.get("seriesName"), numero=m.get("seriesNumber"), auteurs=m.get("authors"), editeur=m.get("publisher"),
                     date=str(m.get("publishedDate") or "")[:10], isbn=m.get("isbn13"), langue=m.get("language"), genres=grimmory.genres_propres(m.get("categories")), resume=m.get("description"), pages=m.get("pageCount"))


def _accorder(o, d):
    """La série que tu as déjà garde l'écriture qu'elle a chez toi."""
    if o["serie"] and d["serie"] and cle_serie(o["serie"]) == cle_serie(d["serie"]):
        o = {**o, "serie": d["serie"], "titre": re.sub(re.escape(o["serie"]), lambda m: d["serie"], o["titre"] or "", flags=re.I)}
    return o


def _de_oeuvre(o):
    titre = f"{o['serie']} - Tome {o['numero']:g}" if o["genre"] in DESSINES and o["serie"] and o["numero"] is not None else o["titre"]
    return _proposer(o["source"], None, o["image"], titre=titre, serie=o["serie"], numero=o["numero"], auteurs=o["auteurs"], editeur=o["editeur"], date=o["date"] or (str(o["annee"]) if o["annee"] else ""), isbn=o["isbn13"],
                     langue=o["langue"], genres=grimmory.genres_propres(o["genres"]), resume=o["resume"], pages=o["pages"])


@routes.get("/api/livre/{i}/identites")
async def identites(i: int, titre: str = "", auteur: str = "", isbn: str = "", numero: str = ""):
    """Quel livre est-ce ? Les catalogues français de Tomarr et ceux réglés dans Grimmory, interrogés ensemble."""
    d = await asyncio.to_thread(_de_quoi, i)
    titre, auteur, isbn = " ".join(titre.split())[:200], " ".join(auteur.split())[:120], sources.isbn13(isbn)
    n = numero.strip().replace(",", ".")
    n = (float(n) if "." in n else int(n)) if re.fullmatch(r"\d{1,4}(\.\d{1,2})?", n) else None
    if not titre and not isbn:
        raise HTTPException(400, "Donne au moins un titre ou un ISBN.")
    audio = d["genre"] == "audio"

    async def papier(poser):
        """La BnF : l'édition française exacte."""
        if isbn:
            for l in (await sources._par_isbn(isbn))["rayons"].values():
                for o in l:
                    poser(_de_oeuvre(_accorder({**o, "genre": d["genre"]}, d)))
            return
        if audio:
            return
        l = await sources.bnf(titre, (sources.noms_famille([auteur]) or [None])[0] if auteur else None, 120)
        l = [x for x in l if x["isbn13"] and couverture(titre, f"{x['serie'] or ''} {x['titre'] or ''}") >= .7 and (n is None or x["numero"] == n)]
        a_part = lambda x: bool(re.search(r"\b(coffret|art.?book|magazine|collector|int[ée]grale|guide)", f"{x['serie'] or ''} {x['titre'] or ''} {x['mention']} {x['resume'] or ''}", re.I))
        for x in sorted(l, key=lambda x: (norm(x["serie"] or x["titre"]) != norm(titre), a_part(x), not x["pages"], -(x["annee"] or 0)))[:8]:
            poser(_de_oeuvre(_accorder(sources.oeuvre(source="BnF", genre=d["genre"], serie=x["serie"], numero=x["numero"], titre=x["titre"] or (f"{x['serie']} - Tome {x['numero']}" if x["numero"] is not None else x["serie"] or ""), langue="fr" if x["langue"] in (None, "fre") else x["langue"],
                                            auteurs=[" ".join(reversed(a.split(", "))) for a in x["auteurs"][:3]], editeur=x["editeur"], annee=x["annee"], isbn13=x["isbn13"], pages=x["pages"], resume=x["resume"], image=sources.image_isbn(x["isbn13"])), d)))

    async def libraires(poser):
        if isbn:
            return
        q = " ".join(x for x in (titre, f"tome {n:g}" if n is not None else "", auteur) if x)
        l = await (sources.audible(f"{titre} {auteur}".strip(), 12) if audio else sources.apple(q, limite=40))
        l = [o for o in l if couverture(titre, f"{o['serie'] or ''} {o['titre']}") >= .6]
        l = [o for o in l if n is None or o["numero"] in (n, None)] or l[:2]
        for o in sorted(l, key=lambda o: (n is not None and o["numero"] != n, -couverture(auteur, " ".join(o["auteurs"])) if auteur else 0))[:8]:
            poser(_de_oeuvre(_accorder(o, d)))

    async def chez_grimmory(poser):
        if not (l := await asyncio.to_thread(fournisseurs)):
            return
        corps = {"bookId": i, "providers": [x for x in l if audio or x != "Audible"], "title": f"{titre} {n:g}" if n is not None and titre else titre, "author": auteur, "isbn": isbn or ""}
        await asyncio.to_thread(_sse, "POST", f"/books/{i}/metadata/prospective", {k: v for k, v in corps.items() if v not in (None, "")}, lambda m: poser(_de_grimmory(m)) if m.get("title") else None)
    return _flux(_ensemble([("la BnF", papier), ("les libraires", libraires), ("Grimmory", chez_grimmory)]))


@routes.put("/api/livre/{i}/identite")
async def identifier(i: int, jeton: str = Body(), champs: dict = Body(), couverture_aussi: bool = Body(False)):
    """Ce livre est celui-là. Ce que l'ancienne fiche disait de l'autre s'en va avec elle."""
    if not (p := _propositions.get(jeton)):
        raise HTTPException(410, "Cette proposition a expiré, relance la recherche.")
    fiche, vides = livres.champs(champs)
    fiche.update(p[1])
    pages = champs.get("pages")
    if isinstance(pages, int) and 0 < pages < 20000:
        fiche["pageCount"] = pages
    vides = [*vides, "subtitle", *(t for t in TRACES if t not in p[1])]
    face = asyncio.create_task(_chercher(p[2])) if couverture_aussi and p[2] else None  # l'image arrive pendant que Grimmory écrit la fiche

    def f():
        with grimmory.Client() as c:
            c.corriger(i, fiche, vides)
            bibliotheque.remettre(c.livre(i))
    try:
        await asyncio.to_thread(livres._chez_grimmory, f)
    except BaseException:
        if face:
            face.cancel()
        raise
    if not face:
        return {**_etat(i), "souci": ""}
    try:
        return await asyncio.to_thread(_poser, i, await face)
    except HTTPException:  # la fiche est bonne, l'image attendra
        return {**_etat(i), "souci": "La fiche est changée, mais pas la couverture : ce site n'a pas donné son image."}
