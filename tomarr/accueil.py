"""L'accueil, tel que chacun l'a rangé : ses sections, dans son ordre, avec en une seule réponse tout ce qu'il faut pour les dessiner."""
import asyncio
import logging
import time

from fastapi import APIRouter, Body, Depends, HTTPException, Request

from . import affinites, base, calendrier, chezsoi, communaute, comptes, envies, gouts, inscription, lectures, parcourir, rayons, ronde, souhaits, suivi
from .comptes import connecte
from .reponses import repondre

journal = logging.getLogger("tomarr")
routes = APIRouter(dependencies=[Depends(connecte)])
# ce que l'on voit sans rien régler : lire d'abord, trancher, puis découvrir
LIRE = [("bacs", "Que lire ?", "etagere"), ("reprendre", "Reprendre", "lecture"), ("idees", "À lire maintenant", "livre"), ("neufs", "Derniers ajouts", "collection"), ("suivi", "À toi de décider", "bulle"), ("liste", "Ta liste de lecture", "signet"),
        ("comme", "Parce que tu aimes…", "coeur"), ("autour", "Lu autour de toi", "foule"), ("dates", "Bientôt", "calendrier"), ("manque", "Il te manque", "collection"), ("choisis", "Choisi pour toi", "etincelle")]
CATEGORIES = {"livre": "Livres", "bd": "BD", "comic": "Comics", "manga": "Mangas", "webtoon": "Webtoons", "audio": "Livres audio"}
# ce que chacun peut ajouter
CHEZ_TOI = [("courts", "Vite lus", "eclair"), ("completes", "Séries complètes", "ranger"), ("notes", "Les mieux notés", "etoile"), ("changer", "Pour changer", "de"), ("auteurs", "De tes auteurs", "plume"), ("oublies", "Ils t'attendent", "sablier"), ("relire", "À relire", "recharger")]
LISTES = ("mix-moment", "mix-neufs", "mix-reperes", "mix-primes")
CHAMPS_SERIE = ("cle", "dessin", "nom", "auteur", "genre", "manque", "image", "oeuvre", "demande")


def _signe_rayon(ident):
    return next((s for i, _, s, _ in parcourir.COMMUNS if i == ident), {"mix-moment": "eclair", "mix-neufs": "etincelle", "mix-reperes": "medaille", "mix-primes": "couronne"}.get(ident, "boussole"))


def _rayon(ident):
    """Le nom d'une liste de Découvrir, ou None si elle n'existe pas."""
    if ident in parcourir.MELANGES:
        return parcourir.MELANGES[ident][0]
    return rayons.RAYONS[ident][0] if ident in rayons.RAYONS and ident not in rayons.X.values() else None


def connues(u):
    """{identifiant: (nom, icône)} : toutes les sections que cette personne peut avoir."""
    r = {i: (n, s) for i, n, s in LIRE if i != "manque" or u["niveau"] >= comptes.MODERER}
    if u["niveau"] < comptes.MODERER:
        r["suivi"] = ("Tes demandes", "demandes")
    r |= {g: (CATEGORIES[g], g) for g in parcourir.habitudes()} | {i: (n, s) for i, n, s in CHEZ_TOI}
    r |= {f"etagere:{e['id']}": (e["nom"], "etagere") for e in lectures.etats(u)["etageres"]}
    return r | {f"rayon:{i}": (parcourir.MELANGES[i][0], _signe_rayon(i)) for i in (*LISTES, *(c[0] for c in parcourir.COMMUNS))}


def plan(u):
    """[{id, nom, icone, vu}] : son accueil dans l'ordre. Une section arrivée depuis avec une nouvelle version prend sa place d'origine."""
    c, siens = connues(u), comptes.pref("accueil")
    defaut = [i for i, *_ in LIRE if i in c] + parcourir.habitudes()
    ordre = [x for x in siens if x["id"] in c or x["id"].startswith("rayon:") and _rayon(x["id"][6:])]
    la = {x["id"] for x in ordre}
    for k, i in enumerate(defaut):
        if i not in la:
            avant = next((n for n, x in enumerate(ordre) if x["id"] == defaut[k - 1]), len(ordre) - 1) if k else -1
            ordre.insert(avant + 1, {"id": i, "vu": True})
            la.add(i)
    return [{"id": x["id"], "vu": bool(x["vu"]), **dict(zip(("nom", "icone"), c.get(x["id"]) or (x.get("nom") or _rayon(x["id"][6:]), _signe_rayon(x["id"][6:]))))} for x in ordre]


# ---------- ce que contient chaque section ----------
def _reprendre(u):
    return lectures.reprendre(u)[:60]


def _neufs(u):
    sans = comptes.sans()
    return [x for x in parcourir.neufs({x["id"] for x in lectures.reprendre(u)}, 90) if x["genre"] not in sans]


def _liste(u):
    """Sa liste de lecture : ce qui est là se lit, le reste se demande."""
    from .main import _leger
    e, lots, r = lectures.etats(u)["livres"], affinites.lots(), []
    par = {l[0]["id"]: l for k, l in lots.items() if "|" not in k}
    noms = {f"{envies.CODES[l[0]['sorte']]}|{l[0]['serie']}": l for k, l in lots.items() if "|" in k}
    for x in sorted((x for x in envies.liste(u) if x["liste"]), key=lambda x: -x["liste"])[:120]:
        lot = noms.get(x["serie"]) if x["serie"] else par.get(x["livre"])
        if lot:
            lus = sum((e.get(str(f["id"])) or [""])[0] == "lu" for f in lot)
            r.append({"livre": chezsoi.carte(lot, f"{lus} lu{'s' if lus > 1 else ''} sur {len(lot)}" if lus and len(lot) > 1 else "")})
        else:
            r.append({"oeuvre": {**_leger([x["oeuvre"]], False)[0], "aime": bool(x["aime"]), "liste": True}})
    return r


async def _dates(u):
    """Huit dates : ses séries d'abord, puis ses auteurs, puis ses goûts, dans l'ordre du calendrier."""
    jour = time.strftime("%Y-%m-%d")

    def huit(l):
        l = [x for x in l if x["date"] >= jour and x["sorte"] != "autre" and not x["eu"]]
        return sorted((sorted(l, key=lambda x: ("serie", "auteur", "gout").index(x["sorte"])))[:8], key=lambda x: x["date"])
    return (await calendrier.pour(u, huit))["sorties"]


def _manque(u):
    sans = comptes.sans()
    l = [{**s, "manque": s["demande"]["reste"]} if s["demande"] else s for s in parcourir.collection()["series"] if s["manque"] and s["genre"] not in sans and s["oeuvre"]]  # sans ce qui est déjà demandé
    l = sorted((s for s in l if s["manque"]), key=lambda s: len(s["manque"]))
    return {"series": [{k: s[k] for k in CHAMPS_SERIE} for s in l[:60]], "total": len(l)}


def _suivi(u):
    """Ce qui attend une réponse, et combien de téléchargements sont en route ; pour un ami, où en sont ses demandes."""
    from . import main
    if u["niveau"] < comptes.MODERER:
        return {"miens": souhaits.suivis(u["id"], souhaits.etapes())}
    en_cours = base.sql("SELECT count(*) n FROM telechargements WHERE etat IN ('telechargement','preparation')")[0]["n"]
    return {"demandes": main._demandes(True)["demandes"], "dl": [t for t in suivi.liste() if t["etat"] == "erreur" or any(d["etat"] in ("choix", "erreur") for d in t["depots"])], "souhaits": {"attente": souhaits.a_trancher()}, "ronde": ronde.a_voir() if u["niveau"] > comptes.MODERER else [], "route": en_cours}


def _etagere(u, i):
    par = {f["id"]: f for l in affinites.lots().values() for f in l}
    e = next((e for e in lectures.etats(u)["etageres"] if e["id"] == i), None)
    return [chezsoi.carte([par[n]]) for n in reversed(e["livres"]) if n in par][:90] if e else []


CALCULS = {"bacs": chezsoi.bacs, "reprendre": _reprendre, "idees": chezsoi.idees, "neufs": _neufs, "liste": _liste, "comme": chezsoi.comme, "autour": communaute.autour_de, "dates": _dates, "manque": _manque, "suivi": _suivi}


async def _une(u, ident):
    f = CALCULS.get(ident)
    if ident == "dates":
        return await _dates(u)
    if f:
        return await asyncio.to_thread(f, u)
    if ident.startswith("etagere:"):
        return await asyncio.to_thread(_etagere, u, int(ident[8:]))
    return await asyncio.to_thread(chezsoi.rangee, u, ident)


def a_calculer(ident):
    """Les sections que l'accueil remplit d'ici ; les listes de Découvrir se demandent à part, quand on descend jusqu'à elles."""
    return ident in CALCULS or ident in {i for i, *_ in CHEZ_TOI} or ident.startswith("etagere:")


_en_route = {}


def _a_demander(u):
    """Vrai quand Tomarr ne sait presque rien de ses goûts : l'accueil propose alors de les dire, sauf si la personne a répondu non."""
    return sum(x["poids"] > 0 for x in gouts.graines(u)) < 3 and parcourir.cle_ecart("astuce", "livre", "gouts") not in comptes.pref("ecartes")


@routes.get("/api/accueil")
async def accueil(req: Request, seulement: str = "", genre: str = ""):
    """Tout l'accueil. Une section plus lente que les autres ne retient personne : `attend` la nomme, et l'écran la redemande seule."""
    u = comptes.moi()
    if seulement == "bacs" and genre in CATEGORIES:  # « Que lire ? » pour la catégorie choisie en haut de la page
        return repondre(req, {"sections": {"bacs": await asyncio.to_thread(chezsoi.bacs, u, genre)}, "attend": []})
    p = await asyncio.to_thread(plan, u)
    voulues = [x["id"] for x in p if x["vu"] and a_calculer(x["id"]) and (not seulement or x["id"] in seulement.split(","))]
    taches = {}
    for i in voulues:
        k = (u["id"], i)
        if k not in _en_route or _en_route[k].done():
            _en_route[k] = asyncio.create_task(_une(u, i))
        taches[i] = _en_route[k]
    if taches:
        await asyncio.wait(taches.values(), timeout=20 if seulement else .6)
    r, attend = {}, []
    for i, t in taches.items():
        if not t.done():
            attend.append(i)
        elif t.exception():
            journal.warning("accueil, %s : %s", i, type(t.exception()).__name__)
        else:
            r[i] = t.result()
    if seulement:
        return repondre(req, {"sections": r, "attend": attend})
    n, depuis = await asyncio.to_thread(parcourir.depuis_visite, u["id"])
    return repondre(req, {"plan": p, "sections": r, "attend": attend, "nouveaux": n, "depuis": depuis, "porte": {"attente": [{"id": x["id"], "nom": x["nom"]} for x in inscription.en_attente()][:4], "oublis": inscription.oublis()[:4]} if u["niveau"] >= 3 else None, "gouts": await asyncio.to_thread(_a_demander, u)})


@routes.get("/api/accueil/plan")
def mon_plan():
    """Pour ranger son accueil : ce qui y est, et ce que l'on peut y ajouter."""
    u = comptes.moi()
    p = plan(u)
    la = {x["id"] for x in p}
    groupe = lambda i: "Dans ta bibliothèque" if i in {x for x, *_ in CHEZ_TOI} else "Tes étagères" if i.startswith("etagere:") else "À découvrir"
    return {"plan": p, "autres": [{"id": i, "nom": n, "icone": s, "groupe": groupe(i)} for i, (n, s) in connues(u).items() if i not in la]}


@routes.put("/api/accueil/plan")
def ranger(sections: list[dict] | None = Body(None, embed=True)):
    """Son ordre à elle. Rien : comme au début."""
    u, vus, l = comptes.moi(), set(), []
    c = connues(u)
    for x in (sections or [])[:80]:
        i = str(x.get("id") or "")[:80]
        if i in vus or not (i in c or i.startswith("rayon:") and _rayon(i[6:])):
            continue
        vus.add(i)
        l.append({"id": i, "vu": bool(x.get("vu", True)), **({"nom": str(x["nom"])[:60]} if i not in c and x.get("nom") else {})})
    comptes.choisir(accueil=l)
    return mon_plan()


# ---------- changer d'idées ----------
@routes.post("/api/accueil/autre")
async def autre(section: str = Body(), vues: int = Body(0), genre: str = Body("")):
    """« Autre chose » : ce qui vient d'être vu ne revient pas de sitôt."""
    u, vues = comptes.moi(), max(1, min(vues, 120))
    if section == "idees":
        return {"contenu": await asyncio.to_thread(chezsoi.idees, u, vues, genre)}
    if section == "comme":
        return {"contenu": await asyncio.to_thread(chezsoi.comme, u, True)}
    if section == "choisis":
        rayons.changer(u, vues, genre)
        return {"contenu": None}
    raise HTTPException(400, "cette section ne change pas")


@routes.get("/api/quelire")
async def que_lire(genre: str = "", humeur: str = "", temps: str = "", sauf: str = "", tete: str = ""):
    """Trois livres pour l'envie du moment."""
    vus = {int(x) for x in sauf.split(",")[-300:] if x.isdigit()}
    r = await asyncio.to_thread(chezsoi.que_lire, comptes.moi(), genre if genre in CATEGORIES else "", humeur if humeur in chezsoi.HUMEURS else "", temps if temps in chezsoi.DUREES else "", vus, {int(x) for x in tete.split(",")[:6] if x.isdigit()})
    return {**r, "genres": parcourir.habitudes(), "humeurs": [{"id": k, "nom": n, "icone": s} for k, (n, s, _) in chezsoi.HUMEURS.items()], "durees": [{"id": k, "nom": n} for k, n in chezsoi.DUREES.items()]}


@routes.get("/api/gouts")
async def dire_ses_gouts(sauf: str = ""):
    """Des titres connus à cocher, pour que les conseils démarrent."""
    return {"livres": await asyncio.to_thread(chezsoi.a_choisir, comptes.moi(), {int(x) for x in sauf.split(",")[-400:] if x.isdigit()})}


async def boucle():
    """L'accueil de ceux qui sont passés récemment se prépare d'avance : ce qui prend du temps est déjà là quand ils reviennent."""
    await asyncio.sleep(6)
    while True:
        try:
            await asyncio.to_thread(affinites.preparer)
            for u in [x for x in await asyncio.to_thread(comptes.toutes) if x["actif"] and x["vu"] > time.time() - 3 * 86400]:
                comptes.courant.set(u)
                await _dates(u)
                await asyncio.to_thread(chezsoi.preparer, u)
                await asyncio.to_thread(parcourir.collection)
                await asyncio.sleep(1)
        except Exception as e:
            journal.warning("accueil préparé d'avance : %s", type(e).__name__)
        finally:
            comptes.courant.set(None)
        await asyncio.sleep(60)  # quand rien n'a bougé, ce tour ne coûte rien
