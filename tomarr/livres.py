"""Les routes de la bibliothèque : la feuilleter, lire, écouter, noter, ranger sur une étagère, corriger une fiche."""
import asyncio
import calendar
import collections
import contextlib
import gzip
import hashlib
import json
import logging
import re
import time

import anyio
from fastapi import APIRouter, BackgroundTasks, Body, Depends, HTTPException, Request, Response
from fastapi.responses import FileResponse

from . import avoir, base, bibliotheque, calendrier, classement, communaute, comptes, demandes, envies, grimmory, homonymie, lecture, lectures, parcourir, rayons, relais, ronde, souhaits, sources
from .comptes import connecte
from .reponses import repondre
from .texte import GENRES, cle_serie, code_langue, dos

routes = APIRouter(dependencies=[Depends(connecte)])
journal = logging.getLogger("uvicorn.error")
LONG = {"Cache-Control": "private, max-age=2592000, immutable"}


def _ouvrir(f, *a):
    """Une erreur de lecture se dit avec des mots, pas avec un code."""
    try:
        return f(*a)
    except lecture.Erreur as e:
        raise HTTPException(404, str(e))


def _chez_grimmory(f, *a, **k):
    try:
        return f(*a, **k)
    except grimmory.Erreur as e:
        raise HTTPException(502, str(e)[:1].upper() + str(e)[1:] + ".")


# ---------- feuilleter ----------
_tout = {"cle": None, "l": {}}


@routes.get("/api/bibliotheque")
def bibliotheque_entiere(req: Request):
    """Toute la bibliothèque d'un coup, en petit : l'écran y cherche ensuite sans attendre personne. Prête d'avance, déjà compressée."""
    u, cle = comptes.moi(), parcourir.etat_collection()
    laisses = (*(k for k in comptes.pref("ecartes") if k.startswith("serie|")), *(str((sorted(x["cles"]), x["choix"], sorted(x["numeros"]))) for x in (souhaits.promis(u["id"]) if u and not u["direct"] else ())))
    if _tout["cle"] != cle:
        _tout.update(l={}, cle=cle)
    memo = _tout["l"]
    if not (x := memo.get(laisses)):
        c = parcourir.collection()
        livres = [[f["id"], f["titre"], f["serie"] if f["numero"] is not None else "", f["numero"], ", ".join(f["auteurs"][:2]), parcourir.categorie(f), f.get("couv") or 0, f["format"], int(bool(bibliotheque.lire(f))), envies.CODES[f["sorte"]],
                   classement.ranger(f.get("genres")), *f["avis"], int(parcourir.range_le(f)), int(f["paru"][:4] or 0) if (f.get("paru") or "")[:4].isdigit() else 0, f["langue"], f.get("pages") or 0, f.get("isbn") or "", relais.aspect(parcourir.image(f)) or 0] for f in bibliotheque.index().get("fiches") or []]
        b = json.dumps({"rayons": classement.plan(), "livres": livres, "series": relais.avec_aspects(c["series"]), "pret": c["pret"]}, ensure_ascii=False, separators=(",", ":")).encode()
        x = memo[laisses] = (f'W/"{hashlib.sha1(b).hexdigest()[:20]}"', b, gzip.compress(b, 6))
    h = {"ETag": x[0], "Cache-Control": "private, no-cache", "Vary": "Accept-Encoding"}
    if req.headers.get("if-none-match") == x[0]:
        return Response(status_code=304, headers=h)
    if "gzip" in req.headers.get("accept-encoding", ""):
        return Response(x[2], media_type="application/json", headers={**h, "Content-Encoding": "gzip"})
    return Response(x[1], media_type="application/json", headers=h)


@routes.get("/api/lectures")
def mes_lectures(req: Request):
    return repondre(req, lectures.etats(comptes.moi()))


@routes.get("/api/reprendre")
def reprendre():
    return lectures.reprendre(comptes.moi())


@routes.get("/api/alire")
def a_lire():
    """Ce que tu lis en ce moment, puis ce qui vient d'arriver."""
    r = lectures.reprendre(comptes.moi())
    n, depuis = parcourir.depuis_visite(comptes.moi()["id"])
    return {"reprendre": r, "neufs": parcourir.neufs({x["id"] for x in r}, 160), "nouveaux": n, "depuis": depuis}


@routes.get("/api/livre/{i}")
def fiche(i: int):
    """Tout sur un livre : sa fiche, son fichier, et où j'en suis."""
    f, u, m = _ouvrir(lecture.fiche, i), comptes.moi(), {}
    try:
        with grimmory.Client() as c:
            d = c.livre(i)
            m = d.get("metadata") or {}
    except grimmory.Erreur:
        pass  # la fiche complète attendra, le livre se lit quand même
    g = lecture.genre(f)
    e = lectures.etats(u)
    etat = e["livres"].get(str(i)) or ["", 0, None, 0, 0]
    o = _voulue(f) if u["niveau"] >= comptes.MODERER else None
    return {"id": i, "titre": f["titre"], "serie": f["nom_serie"] if f["numero"] is not None else "", "cle": f["serie"], "numero": f["numero"], "auteurs": f["auteurs"], "genre": parcourir.categorie(f), "dessin": envies.CODES[f["sorte"]], "avis": f["avis"][0],
            "image": parcourir.image(f), "resume": dos(m.get("description")), "editeur": m.get("publisher") or "", "date": m.get("publishedDate") or "", "pages": m.get("pageCount"), "isbn": m.get("isbn13") or "",
            "langue": m.get("language") or f["langue"], "genres": m.get("categories") or [], "voix": m.get("narrator") or "", "format": (f.get("chemin") or "").rsplit(".", 1)[-1].lower()[:5], "poids": f.get("ko"), "lit": g, "statut": etat[0], "part": etat[1], "note": etat[2],
            "ici": communaute.autour(f), "discret": communaute.cachee(u, f), "etageres": [t["id"] for t in e["etageres"] if i in t["livres"]], "recu": u["niveau"] > comptes.MODERER and bool(o), "demandeurs": souhaits.nommer()(demandes.auteurs_de(o["demande"])) if o else []}


def _origine(f):
    """Le téléchargement d'où vient ce livre, s'il est arrivé par Tomarr : le dépôt, l'œuvre voulue, la demande et la version prise."""
    tome = f["numero"] if f["serie"] else None
    for l in base.sql("SELECT d.nom, t.id, t.demande, t.signature, t.oeuvre, t.hash FROM depots d JOIN telechargements t ON t.id=d.telechargement WHERE d.etat='range'" + (" AND d.numero=?" if tome is not None else "") + " ORDER BY d.maj DESC", *([tome] if tome is not None else [])):
        o = json.loads(l["oeuvre"])["oeuvre"]
        if tome is not None and o["est_serie"] and f["serie"] in {cle_serie(n) for n in avoir.noms_de(o)} and not homonymie.autres(o, {"auteurs": f.get("auteurs"), "lieu": f.get("lieu")}, [f["serie"]]) or tome is None and cle_serie(o["titre"]) in (cle_serie(f["titre"]), f["nom"]):
            return {**dict(l), "oeuvre": o}
    return None


def _voulue(f):
    """La même chose, et à défaut la demande qui attendait ce livre : les arrivées d'avant la version 38 s'oubliaient quand on vidait leur liste."""
    if t := _origine(f):
        return t
    d = ronde.suivie(f) if f["serie"] else next((d for d in demandes.partagees() if not d["oeuvre"]["est_serie"] and avoir.famille(d["oeuvre"]["genre"]) == f["sorte"] and (bibliotheque.exemplaires(d["oeuvre"], attendre=False).get(None) or {}).get("id") == f["id"]), None)
    venu = bool(d and f.get("ajout") and calendar.timegm(time.strptime(f["ajout"][:19], "%Y-%m-%dT%H:%M:%S")) >= d["cree"] - 60)  # celui que tu avais avant de demander la suite n'est pas arrivé par là
    return {"id": None, "nom": None, "hash": "", "demande": d["id"], "signature": "", "oeuvre": d["oeuvre"]} if venu else None


# ---------- lire ----------
@routes.get("/api/livre/{i}/pages")
def ouvrir(i: int):
    """De quoi ouvrir le livre : combien de pages ou de chapitres, et où reprendre."""
    f, u = _ouvrir(lecture.fiche, i), comptes.moi()
    g = lecture.genre(f)
    if not g:
        raise HTTPException(415, "Ce format ne se lit pas dans Tomarr. Tu peux le télécharger.")
    r = {"id": i, "genre": g, "titre": f["titre"], "serie": f["nom_serie"] if f["numero"] is not None else "", "numero": f["numero"], "auteur": ", ".join(f["auteurs"][:2]), "image": parcourir.image(f), "categorie": parcourir.categorie(f), "langue": code_langue(f["langue"]) or "", "v": f"{f.get('fid') or 0}-{f.get('ko') or 0}"}
    if g in ("page", "pdf"):
        r["pages"] = _ouvrir(lecture.pages, f)
        r["doubles"] = lecture.doubles(f, r["categorie"] == "manga", attendre=False)
        r["sens_dit"] = parcourir.cle_ecart("astuce", "livre", "sens") in comptes.pref("ecartes")
    elif g == "son":
        r["son"] = _ouvrir(lecture.son, f)
    else:
        r["texte"] = _ouvrir(lecture.texte, f)
    r["ici"] = lectures.position(u, i, g)
    if f["numero"] is not None and f["serie"]:
        voisins = {x["numero"]: x["id"] for x in bibliotheque.index().get("fiches") or [] if x["sorte"] == f["sorte"] and x["serie"] == f["serie"] and x["numero"] is not None and bibliotheque.lire(x)}
        r["suivant"] = next(({"id": voisins[n], "numero": n} for n in sorted(voisins) if n > f["numero"]), None)
    cle = f"serie {int(f['dessin'])} {f['serie']}" if f["serie"] else f"livre {i}"
    r["cle"], r["facon"], r["texte_pref"] = cle, u["prefs"]["lecteurs"].get(cle) or u["prefs"]["lecteurs"].get(f"toujours {r['categorie']}"), u["prefs"]["texte"]
    return r


@routes.get("/api/livre/{i}/doubles")
def les_doubles(i: int):
    """Quelles pages se font face. La première fois, il faut regarder toutes les marges : une seconde ou deux."""
    f = _ouvrir(lecture.fiche, i)
    return {"doubles": _ouvrir(lecture.doubles, f, parcourir.categorie(f) == "manga")}


_lecteurs, _tables = collections.defaultdict(lambda: asyncio.Semaphore(5)), {}


async def _au_calme(f, *a):
    """Une page demande du travail : cinq à la fois par personne, et jamais plus de seize en tout, pour que le reste de Tomarr réponde toujours."""
    if "l" not in _tables:
        _tables["l"] = anyio.CapacityLimiter(16)
    async with _lecteurs[(comptes.moi() or {}).get("id")]:
        return await anyio.to_thread.run_sync(lambda: _ouvrir(f, *a), limiter=_tables["l"])


@routes.get("/api/livre/{i}/page/{n}")
async def une_page(i: int, n: int, l: int = 0):
    t, b = await _au_calme(lambda: lecture.page(_ouvrir(lecture.fiche, i), n, l if l in (800, 1200, 1600, 2400) else 0))
    return Response(b, media_type=t, headers=LONG)


@routes.get("/api/livre/{i}/texte/{k}")
def un_chapitre(i: int, k: int):
    return _ouvrir(lecture.chapitre, _ouvrir(lecture.fiche, i), k)


@routes.get("/api/livre/{i}/piece/{nom:path}")
def une_piece(i: int, nom: str):
    t, b = _ouvrir(lecture.piece, _ouvrir(lecture.fiche, i), nom)
    return Response(b, media_type=t, headers={**LONG, "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; img-src data:; sandbox"})


@routes.get("/api/livre/{i}/son/{k}")
def une_piste(i: int, k: int):
    p, t = _ouvrir(lecture.piste, _ouvrir(lecture.fiche, i), k)
    return FileResponse(p, media_type=t, headers={"Cache-Control": "private, max-age=86400"})


@routes.get("/api/livre/{i}/fichier")
def telecharger(i: int):
    f = _ouvrir(lecture.fiche, i)
    p = _ouvrir(lecture.chemin, f)
    if p.is_dir():
        raise HTTPException(415, "Ce livre audio est fait de plusieurs fichiers, écoute-le plutôt ici.")
    return FileResponse(p, filename=p.name, media_type="application/octet-stream")


@routes.put("/api/livre/{i}/position")
def retenir(i: int, position: dict = Body(), part: float = Body(), genre: str = Body(), quand: float | None = Body(None)):
    """`quand` : une lecture faite sans réseau, rendue plus tard. Si on a lu ailleurs depuis, elle ne ramène pas en arrière."""
    if genre not in ("page", "pdf", "texte", "son"):
        raise HTTPException(400, "lecture inconnue")
    p = {k: v for k, v in position.items() if k in ("page", "k", "frac", "cfi", "href", "ms", "piste") and (v is None or isinstance(v, str) and len(v) < 600 or sources.nombre_vrai(v, 0, 1e12) is not None)}
    if sources.nombre_vrai(part, -1, 101) is None:
        raise HTTPException(400, "position incomprise")
    _ouvrir(lecture.fiche, i)
    u = comptes.moi()
    if quand is not None:
        quand = sources.nombre_vrai(quand, time.time() - 400 * 86400, time.time()) or time.time()
        if ((lectures.position(u, i, genre) or {}).get("quand") or 0) > quand + 1:
            return {"ok": True, "ignore": True}
    lectures.retenir(u, i, genre, p, part, quand)
    lectures.bientot(u)
    return {"ok": True}


# ---------- ce que j'aime, ce que je veux lire ----------
@routes.get("/api/envies")
def mes_envies():
    return {"envies": envies.liste(comptes.moi())}


@routes.put("/api/envie")
def une_envie(oeuvre: dict | None = Body(None), livre: int | None = Body(None), serie: str | None = Body(None), aime: bool | None = Body(None), liste: bool | None = Body(None)):
    """D'une œuvre du catalogue, d'un livre rangé ou d'une série de la bibliothèque : l'aimer, ou la mettre sur sa liste de lecture."""
    o = sources.nettoyer(oeuvre) if oeuvre else envies.de_la_bibliotheque(livre, serie)
    if not o or o["genre"] not in GENRES or not o["titre"] :
        raise HTTPException(404, "Tomarr ne retrouve pas ce livre.")
    k = {s: v for s, v in (("aime", aime), ("liste", liste)) if v is not None}
    if not k:
        raise HTTPException(400, "rien à changer")
    r = envies.poser(comptes.moi(), o, **k)
    rayons.rafraichir_gouts(comptes.moi()["id"])
    return r


@routes.get("/api/calendrier")
async def le_calendrier(req: Request, tout: bool = False):
    """Ce qui sort pour toi. Le reste des sorties pèse six fois plus : il ne part que si on le demande."""
    return repondre(req, await calendrier.pour(comptes.moi(), None if tout else calendrier.pour_toi))


# ---------- mes marques ----------
@routes.put("/api/livres/statut")
def marquer(livres: list[int] = Body(), statut: str = Body()):
    if statut not in lectures.STATUTS or not livres:
        raise HTTPException(400, "statut inconnu")
    _chez_grimmory(lectures.marquer, comptes.moi(), livres[:2000], statut)
    return {"ok": True}


@routes.put("/api/livre/{i}/note")
def noter(i: int, note: int = Body(embed=True)):
    _chez_grimmory(lectures.noter, comptes.moi(), i, max(0, min(10, note)))
    return {"ok": True}


def _nom_etagere(nom):
    nom = " ".join(nom.split())[:60]
    if not nom:
        raise HTTPException(400, "Donne un nom à cette étagère.")
    return nom


@routes.post("/api/etageres")
def creer_etagere(nom: str = Body(), livres: list[int] = Body([])):
    u, nom = comptes.moi(), _nom_etagere(nom)
    if any(t["nom"].lower() == nom.lower() for t in lectures.etats(u)["etageres"]):
        raise HTTPException(409, "Tu as déjà une étagère de ce nom.")
    i = _chez_grimmory(lectures.etagere, u, "creer", nom=nom)
    if livres:
        _chez_grimmory(lectures.etagere, comptes.lire(u["id"]), "ranger", i, ajouter=livres[:2000])
    return {"id": i}


@routes.put("/api/etageres/{i}")
def renommer_etagere(i: int, nom: str = Body(embed=True)):
    _chez_grimmory(lectures.etagere, comptes.moi(), "renommer", i, _nom_etagere(nom))
    return {"ok": True}


@routes.delete("/api/etageres/{i}")
def supprimer_etagere(i: int):
    _chez_grimmory(lectures.etagere, comptes.moi(), "supprimer", i)
    return {"ok": True}


@routes.put("/api/etageres/{i}/livres")
def ranger_etagere(i: int, ajouter: list[int] = Body([]), retirer: list[int] = Body([])):
    _chez_grimmory(lectures.etagere, comptes.moi(), "ranger", i, ajouter=ajouter[:2000], retirer=retirer[:2000])
    return {"ok": True}


# ---------- la fiche, pour tout le monde ----------
CHAMPS = {"titre": "title", "serie": "seriesName", "numero": "seriesNumber", "auteurs": "authors", "resume": "description", "editeur": "publisher", "date": "publishedDate", "isbn": "isbn13", "langue": "language", "genres": "categories"}


def champs(corps):
    """Ce que quelqu'un a écrit dans la fiche : ce qui change, et ce qui se vide."""
    fiche_, vides = {}, []
    for c, g in CHAMPS.items():
        if c not in corps:
            continue
        v = corps[c]
        if c in ("auteurs", "genres"):
            v = [" ".join(str(x).split())[:120] for x in (v if isinstance(v, list) else str(v or "").split(",")) if str(x).strip()][:20]
        elif c == "numero":
            try:
                v = float(str(v).replace(",", ".")) if v not in (None, "") else None
            except ValueError:
                raise HTTPException(400, "Le numéro du tome doit être un nombre.")
        else:
            v = str(v or "").strip()[:8000 if c == "resume" else 300]
        if c == "date" and v and not re.fullmatch(r"\d{4}(-\d\d-\d\d)?", v):
            raise HTTPException(400, "Écris la date comme 2024-05-31, ou juste l'année.")
        if c == "date" and len(str(v)) == 4:
            v += "-01-01"
        if c == "isbn" and v and not re.fullmatch(r"97[89]\d{10}", re.sub(r"\D", "", v)):
            raise HTTPException(400, "Un ISBN a 13 chiffres et commence par 978 ou 979.")
        if v in (None, "", []):
            if c == "titre":
                raise HTTPException(400, "Il faut un titre.")
            vides.append(g)
        else:
            fiche_[g] = re.sub(r"\D", "", v) if c == "isbn" else v
    return fiche_, vides


@routes.patch("/api/livre/{i}")
def corriger(i: int, corps: dict = Body()):
    """Corrige la fiche dans Grimmory. Le fichier, lui, ne change pas."""
    fiche_, vides = champs(corps)

    def f():
        with grimmory.Client() as c:
            c.corriger(i, fiche_, vides)
            bibliotheque.remettre(c.livre(i))
    _chez_grimmory(f)
    return {"ok": True}


@routes.delete("/api/livre/{i}")
def supprimer(i: int):
    """Retire le livre et son fichier. Réservé à l'admin."""
    f = _ouvrir(lecture.fiche, i)

    def g():
        with grimmory.Client() as c:
            c.supprimer(i)
    _chez_grimmory(g)
    bibliotheque.retirer(i)
    base.executer("DELETE FROM lectures WHERE livre=?", i)
    if f["serie"] and f["numero"] is not None:  # un livre que tu jettes ne doit pas revenir tout seul
        for d in demandes.toutes():
            if d["oeuvre"]["est_serie"] and f["numero"] in d["voulus"] and cle_serie(d["oeuvre"].get("serie") or d["oeuvre"]["titre"]) == f["serie"]:
                demandes.maj(d["id"], voulus=[n for n in d["voulus"] if n != f["numero"]])
    return {"ok": True}


def _ecarter(f):
    """Ce livre est un faux : son contenu est retenu avant qu'il s'en aille."""
    with contextlib.suppress(lecture.Erreur):
        ronde.ecarter(lecture.chemin(f), f["serie"] if f["numero"] is not None else "", f["numero"], f["titre"])


@routes.post("/api/livre/{i}/mauvais")
def mauvais(i: int):
    """Ce n'est pas le bon livre : il s'en va, cette version ne reviendra plus, et Tomarr en cherche une autre. Réservé à l'admin."""
    f = _ouvrir(lecture.fiche, i)
    if not (t := _voulue(f)):
        raise HTTPException(409, "Ce livre n'est pas arrivé par Tomarr : supprime-le, puis demande-le.")
    _ecarter(f)
    supprimer(i)
    base.executer("DELETE FROM depots WHERE nom=?", t["nom"])  # il n'est plus acquis
    return {"cherche": demandes.reprendre(t["oeuvre"], f["numero"], t["demande"], t["signature"], comptes.en_mon_nom())}


@routes.post("/api/ronde/{i}/garder")
def garder(i: int):
    """La ronde l'a trouvé étrange, mais il est bon. Réservé à l'admin."""
    if not ronde.garder(i):
        raise HTTPException(404, "Ce livre n'attend pas de réponse.")
    return {"ok": True}


@routes.post("/api/ronde/{i}/remplacer")
def remplacer(i: int):
    """Un faux s'en va et le vrai est cherché. Un livre abîmé, lui, reste lisible jusqu'à l'arrivée d'un exemplaire sain. Réservé à l'admin."""
    f = _ouvrir(lecture.fiche, i)
    t, suivie = _voulue(f) or {}, ronde.suivie(f)
    o, abime = t.get("oeuvre") or suivie and suivie["oeuvre"] or envies.de_la_bibliotheque(i), ronde.etat(i) in ("pages", "ferme")
    n, demande = f["numero"] if f["serie"] else None, t.get("demande") or suivie and suivie["id"]
    if abime:
        base.ecrire("abimes", sorted({*base.lire("abimes", []), i}))
        demandes.assainir(o, n, demande, t.get("signature") or "", comptes.en_mon_nom())
        ronde.garder(i)
        return {"cherche": True, "reste": True}
    _ecarter(f)
    supprimer(i)
    if t:
        base.executer("DELETE FROM depots WHERE nom=?", t["nom"])
    return {"cherche": demandes.reprendre(o, n, demande, t.get("signature") or "", comptes.en_mon_nom()), "reste": False}


@routes.post("/api/serie/mauvaise")
def mauvaise_serie(suite: BackgroundTasks, livres: list[int] = Body(embed=True)):
    """Toute une série rangée à la place d'une autre : ce que Tomarr a apporté s'en va, ses versions ne reviendront plus, et la vraie est cherchée. Réservé à l'admin."""
    l = [(i, f, t) for i in dict.fromkeys(livres[:3000]) if (f := next((x for x in bibliotheque.index().get("fiches") or [] if x["id"] == i), None)) and f["numero"] is not None and (t := _voulue(f))]
    if not l:
        raise HTTPException(409, "Cette série n'est pas arrivée par Tomarr : supprime-la, puis demande-la.")

    par = comptes.en_mon_nom()

    def retirer():
        try:
            with grimmory.Client() as c:
                for i, f, t in l:
                    _ecarter(f)
                    c.supprimer(i)
                    bibliotheque.retirer(i)
                    base.executer("DELETE FROM lectures WHERE livre=?", i)
                    base.executer("DELETE FROM depots WHERE nom=?", t["nom"])
                    demandes.reprendre(t["oeuvre"], f["numero"], t["demande"], t["signature"], par)
        except grimmory.Erreur as e:
            journal.warning("série mal identifiée, retirée en partie : %s", e)
        bibliotheque.rafraichir()
    suite.add_task(retirer)
    return {"retires": len(l), "restent": len(set(livres)) - len(l)}
