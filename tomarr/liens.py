"""Ce que tu prends toi-même à une adresse : on la lit, tu choisis, Tomarr emporte. Et les séries dont il surveille la page pour prendre les chapitres suivants."""
import asyncio
import contextlib
import json
import logging
import random
import re
import secrets
import time

import httpx
from fastapi import APIRouter, Body, Depends, HTTPException

from . import adultes, base, comptes, demandes, flux, indexeurs, nuage, planches, relais, reseau, sources, suivi
from .comptes import connecte
from .texte import DESSINES, GENRES, cle_serie, couverture

journal = logging.getLogger("tomarr")
routes = APIRouter(dependencies=[Depends(connecte)])
MAXI, PATIENCE = 60, 85  # séries surveillées ; secondes, avant que Cloudflare ne coupe la réponse
_ensemble = asyncio.Semaphore(4)


def _admin():
    return (comptes.moi() or {}).get("role") == "admin"


def _propre(url):
    url = (url or "").strip()
    if len(url) > 2000 or re.search(r"\s", url):
        raise HTTPException(400, "Colle une seule adresse, telle quelle.")
    if url.startswith("magnet:?"):
        return url
    if "://" not in url:
        url = "https://" + url
    if not re.match(r"https?://[^/]+\.[^/]+", url):
        raise HTTPException(400, "L'adresse doit commencer par http:// ou https://.")
    return url


def _source(url, sur):
    """La source que tu as déjà ajoutée pour ce site, avec ses identifiants ; sinon une adresse d'internet comme une autre. `sur` : collée par un admin."""
    lien = suivi.LIEN if sur else suivi.LIEN_SIMPLE
    if url.startswith("magnet:"):
        return lien
    h = httpx.URL(url).host
    return next((s for s in base.lire("indexeurs") if s["type"] in flux.TYPES and not s.get("coupee") and httpx.URL(s["url"]).host == h), lien)


async def _lire(url, sur=False):
    src = _source(url, sur)
    try:
        async with _ensemble:
            r = await asyncio.wait_for(planches.lire(indexeurs.client(), src, url), PATIENCE)
    except TimeoutError:
        raise flux.Illisible("ce site met trop de temps à répondre")
    except httpx.TimeoutException:
        raise flux.Illisible("ce site ne répond pas à temps")
    except (httpx.HTTPError, httpx.InvalidURL):
        raise flux.Illisible("ce site est injoignable à cette adresse")
    if adultes.RE_JAMAIS.search(f"{r['titre']} {r['resume']}"):
        raise flux.Illisible("Tomarr ne prend pas cette série")
    return src, r


async def _reconnaitre(titre, genre):
    """Les œuvres des catalogues qui portent ce nom : mieux vaut une vraie fiche que ce que dit un site."""
    l = {}
    with contextlib.suppress(Exception):
        async with asyncio.timeout(7):
            async for r in sources.chercher(titre, "tout" if genre in DESSINES else genre):
                for g in r["rayons"].values():
                    for o in g:
                        l.setdefault((o["genre"], o["id"]), o)
    c = cle_serie(titre)

    def proche(o):
        noms = [o.get("serie") or o["titre"], *(o.get("alias") or [])]
        return 3 if c in {cle_serie(n) for n in noms} else 2 if any(couverture(titre, n) >= 0.99 and couverture(n, titre) >= 0.75 for n in noms) else 0
    famille = DESSINES if genre in DESSINES else (genre,)
    r = {}
    for o in sorted((o for o in l.values() if proche(o) and o["genre"] in famille), key=lambda o: (-proche(o), o["genre"] != genre, not o["est_serie"], not o["image"])):
        r.setdefault((o["genre"], cle_serie(o.get("serie") or o["titre"]), tuple(sorted(o["auteurs"])[:1]) if o["genre"] not in DESSINES else ()), o)
    return list(r.values())[:4]


def _numeros(pieces):
    """Les chapitres que contiennent ces pièces : par numéro, car une adresse change plus souvent qu'un numéro."""
    return {n for p in pieces for n in p.get("dedans") or [p["numero"]] if n is not None}


@routes.post("/api/lien")
async def lire(url: str = Body(), genre: str = Body(""), connue: bool = Body(False), noms: list[str] = Body([])):
    """Ouvre l'adresse et dit ce qu'on peut y prendre. `connue` : on croit savoir de quelle œuvre il s'agit, et voici ses `noms`. Si la page en porte un autre, on le dit."""
    url = _propre(url)
    try:
        src, r = await _lire(url, _admin())
    except ValueError as e:
        raise HTTPException(502, str(e) if isinstance(e, flux.Illisible) else "cette page est illisible")
    genre = genre if genre in GENRES else r.get("genre") or ("" if r["sorte"] != "chapitres" else "manga")
    formes = {p["nom"].rsplit(".", 1)[-1].lower() for p in r["pieces"]}
    if not genre:
        genre = "audio" if any(p["sorte"] == "pistes" for p in r["pieces"]) or formes & {"m4b", "mp3"} else "bd" if formes & {"cbz", "cbr"} else "livre"
    vid, noms = secrets.token_urlsafe(9), [n[:300] for n in noms[:20]]
    meme = not connue or not r["titre"] or not noms or any(cle_serie(r["titre"]) == cle_serie(n) or couverture(n, r["titre"]) >= 0.99 or couverture(r["titre"], n) >= 0.99 for n in noms)
    v = {"id": vid, "titre": r["titre"], "taille": None, "sources": None, "langue": r["langue"], "indexeur": "WEBTOON" if "webtoons.com" in url else "MangaDex" if "mangadex.org" in url else httpx.URL(url).host.removeprefix("www.") if not url.startswith("magnet:") else "Lien magnet",
         "page": r["page"], "source": src, "quand": time.time(), "collee": url, "image": sources.image_sure(r["image"]), "chapitres": r["sorte"] == "chapitres" and not r.get("seul"), "suivable": r["sorte"] == "chapitres" and not r.get("seul") and not r.get("incomplet")}
    if r["sorte"] == "torrent":
        v["lien"] = r["torrent"]
    else:
        v.update(direct=True, lien=r["page"] or url, contenu=indexeurs.en_colis(r["pieces"], r["titre"], url))
    indexeurs.VERSIONS[vid] = v
    pieces = [{"index": k, "nom": p["nom"], "numero": p["numero"], "titre": p["titre"], "tome": p["nom"].startswith("T")} for k, p in enumerate(r["pieces"])]
    return {"version": vid, "sorte": r["sorte"], "titre": r["titre"], "image": relais.adresse(r["image"]), "langue": r["langue"], "genre": genre, "resume": r["resume"][:400], "auteurs": r["auteurs"], "site": v["indexeur"], "pieces": pieces,
            "choisi": r.get("choisi"), "serie": v["chapitres"], "suivable": v["suivable"], "suivie": bool(r["page"] and base.sql("SELECT 1 FROM veilles WHERE url=?", r["page"])), "meme": meme, "oeuvres": [] if connue and meme or not r["titre"] else await _reconnaitre(r["titre"], genre)}


def _oeuvre(o, v, titre, genre, langue):
    """L'œuvre reconnue, ou celle que décrit la page. Les chapitres d'un manga ont leur propre série : le chapitre 5 n'est pas le tome 5."""
    if o:
        o = sources.nettoyer(o)
    else:
        titre = " ".join((titre or "").split())[:200]
        o = sources.oeuvre(genre=genre, titre=titre, serie=titre if v.get("chapitres") else None, est_serie=bool(v.get("chapitres")), image=v.get("image"), source="Lien", id="lien:" + secrets.token_hex(6))
    if o["genre"] not in GENRES or not o["titre"]:
        raise HTTPException(400, "Donne un titre et une catégorie.")
    if langue in ("fr", "en", "autre"):
        o["langue"] = langue
    if v.get("chapitres") and not o["est_serie"]:
        o.update(est_serie=True, serie=o["serie"] or o["titre"], titre=o["serie"] or o["titre"], numero=None, isbn13=None)
    return o


def _a_part(o, pieces):
    """Des chapitres seuls d'un manga qui se vend en tomes."""
    if o["genre"] in ("webtoon", "livre", "audio") or not o["est_serie"] or any(p["nom"].startswith("T") for p in pieces) or o["source"] == "Lien" or o["serie"].endswith("(chapitres)"):
        return o
    s = o["serie"] + " (chapitres)"
    return {**o, "serie": s, "titre": s, "alias": [], "isbn13": None, "total": None}


@routes.post("/api/lien/prendre")
async def prendre(version: str = Body(), fichiers: list[int] | None = Body(None), oeuvre: dict | None = Body(None), titre: str = Body(""), genre: str = Body(""), langue: str = Body(""), numero: float | None = Body(None), suivre: bool = Body(False)):
    v = indexeurs.VERSIONS.get(version)
    if not v or "collee" not in v:
        raise HTTPException(404, "Cette lecture a expiré, colle l'adresse à nouveau.")
    o = _oeuvre(oeuvre, v, titre, genre, langue)
    if numero is not None:
        numero = sources.nombre_vrai(numero, 0, 5000)
        numero = int(numero) if numero is not None and numero == int(numero) else numero
    v = {**v, "langue": langue or v["langue"]}
    if not v.get("direct"):
        from . import qbit
        try:
            v = {**await indexeurs.recuperer(version), "langue": v["langue"]}
            await suivi.lancer(v["contenu"])
        except (indexeurs.Erreur, qbit.Erreur) as e:
            raise HTTPException(502, str(e))
        return {"id": suivi.ajouter(v["contenu"]["hash"], o, [], numero, v, None), "pris": 1, "suivie": False}
    tout = v["contenu"]["colis"]
    choix = sorted({k for k in (range(len(tout)) if fichiers is None else fichiers) if 0 <= k < len(tout)})
    if not choix:
        raise HTTPException(400, "Choisis au moins un chapitre.")
    tomes = [k for k in choix if v["chapitres"] and tout[k]["nom"].startswith("T")]
    seuls = [k for k in choix if k not in tomes]
    d = demandes.trouver(o)
    ids = [suivi.ajouter(v["contenu"]["hash"], _a_part(o, [tout[k] for k in lot]) if v["chapitres"] else o, [], numero if len(tout) == 1 else None, v, lot, demande=d["id"] if d and lot is tomes else None) for lot in (tomes, seuls) if lot]
    if suivre and v["suivable"]:
        if base.sql("SELECT count(*) n FROM veilles")[0]["n"] >= MAXI:
            raise HTTPException(409, f"Tomarr surveille déjà {MAXI} séries. Arrête d'en suivre une avant d'en ajouter.")
        vus = json.dumps(sorted(_numeros(tout)))
        base.executer("INSERT INTO veilles(cree,url,nom,oeuvre,vus,prochain,vu,sur) VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(url) DO UPDATE SET oeuvre=excluded.oeuvre, sur=excluded.sur, vus=excluded.vus, message='', vu=excluded.vu", time.time(), v["page"], v["indexeur"], json.dumps(o, ensure_ascii=False), vus, time.time() + 12 * 3600, time.time(), _admin())
    return {"id": ids[0], "pris": len(choix), "suivie": bool(suivre and v["suivable"])}


# ---------- surveiller une page ----------
def veilles():
    return [{"id": l["id"], "url": l["url"], "nom": l["nom"], "titre": (o := json.loads(l["oeuvre"]))["serie"] or o["titre"], "genre": o["genre"], "image": o["image"], "vu": l["vu"], "message": l["message"], "nombre": len(json.loads(l["vus"]))} for l in base.sql("SELECT * FROM veilles ORDER BY nom, id")]


@routes.delete("/api/veilles/{i}")
def ne_plus_suivre(i: int):
    base.executer("DELETE FROM veilles WHERE id=?", i)
    return {"ok": True}


async def verifier(l):
    """Relit la page d'une série et prend ce qui n'y était pas."""
    i, o, vus = l["id"], json.loads(l["oeuvre"]), json.loads(l["vus"])
    k = {"prochain": time.time() + 12 * 3600 * random.uniform(0.9, 1.15), "message": ""}
    try:
        src, r = await _lire(l["url"], bool(l["sur"]))
        la = set(vus)
        neufs = [p for p in r["pieces"] if p["numero"] is not None and p["numero"] not in la and not p["nom"].startswith("T")]
        k["vu"] = time.time()
        if neufs and len(neufs) <= max(30, len(vus)):  # cent chapitres d'un coup : le site a changé sa façon de compter, ce ne sont pas des nouveautés
            v = {"titre": r["titre"], "indexeur": l["nom"], "taille": None, "langue": r["langue"], "direct": True, "source": src, "page": l["url"], "contenu": indexeurs.en_colis(neufs, r["titre"], l["url"] + "#" + neufs[-1]["nom"])}
            suivi.ajouter(v["contenu"]["hash"], _a_part(o, neufs), [], None, v, None)
        if neufs:
            k["vus"] = json.dumps(sorted(la | _numeros(neufs)))
    except ValueError as e:
        k.update(prochain=time.time() + 6 * 3600, message=str(e) if isinstance(e, flux.Illisible) else "cette page est illisible")
    base.executer(f"UPDATE veilles SET {','.join(c + '=?' for c in k)} WHERE id=?", *k.values(), i)


async def boucle():
    await asyncio.sleep(90)
    while True:
        for l in base.sql("SELECT * FROM veilles WHERE prochain<? ORDER BY prochain LIMIT 5", time.time()):
            try:
                await verifier(l)
            except Exception:
                journal.exception("veille %s", l["id"])
                base.executer("UPDATE veilles SET prochain=? WHERE id=?", time.time() + 6 * 3600, l["id"])
            await asyncio.sleep(5)
        await asyncio.sleep(300)


# ---------- FlareSolverr ----------
@routes.get("/api/flaresolverr")
async def flaresolverr(essai: bool = False):
    """Son adresse ; avec `essai`, s'il répond."""
    url = nuage.adresse()
    if not (essai and url):
        return {"url": url}
    try:
        return {"url": url, "version": await nuage.tester(indexeurs.client(), url)}
    except nuage.Panne as e:
        return {"url": url, "panne": str(e)}


@routes.put("/api/flaresolverr")
async def regler(url: str = Body(embed=True)):
    """L'adresse de FlareSolverr, vérifiée avant d'être gardée. Vide : on s'en passe."""
    url = (url or "").strip().rstrip("/").removesuffix("/v1").rstrip("/")
    if url and "://" not in url:
        url = "http://" + url
    if url and not re.match(r"https?://[^/\s]+", url):
        raise HTTPException(400, "L'adresse doit commencer par http:// ou https://.")
    version = ""
    if url:
        reseau.essayer(url)
        try:
            version = await nuage.tester(indexeurs.client(), url)
        except nuage.Panne as e:
            raise HTTPException(502, str(e))
    base.ecrire("flaresolverr", {"url": url})
    nuage._passes.clear()
    indexeurs.oublier()
    return {"url": url, "version": version}
