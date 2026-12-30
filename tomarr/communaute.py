"""La communauté : ce que lisent, notent et aiment les personnes de ce serveur.

Personne n'y porte son nom sans l'avoir choisi. Les autres ne comptent que dans des totaux, et seulement quand elles sont au moins deux,
sans compter celle qui regarde : un total ne doit jamais désigner quelqu'un. Le contenu pour adultes et les livres que l'on a cachés n'y sont pour personne."""
import collections
import logging
import threading
import time

from fastapi import APIRouter, Body, Depends, HTTPException

from . import adultes, affinites, base, bibliotheque, chezsoi, comptes, envies, grimmory, lecture, lectures, parcourir, personnes
from .comptes import connecte

journal = logging.getLogger("tomarr")
routes = APIRouter(dependencies=[Depends(connecte)])
SEUIL, JOUR = 2, 86400
PERIODES = (("mois", 31 * JOUR), ("an", 366 * JOUR), ("tout", None))
FAMILLE = {n: s for s, n in envies.CODES.items()}
_memo, _maison, _tour = {"cle": None, "r": {}}, {"cle": None, "r": None}, {"fil": None, "essai": 0}


# ---------- ce que chacun a lu, noté, aimé ----------
def _reserve(lot):
    """Une œuvre pour adultes ne se montre jamais ici, même à qui y a droit."""
    return any(adultes.RE_ADULTE.search(" ".join([f["titre"], f["nom_serie"] or "", *(f.get("genres") or [])])) for f in lot[:4])


def _gens():
    return {u["id"]: u for u in comptes.toutes() if u["actif"]}


def releve():
    """{œuvre: {personne: ce qu'elle en a fait}}. Refait quand un compte, une lecture ou la bibliothèque change, et sinon chaque minute."""
    i = bibliotheque.index()
    cle = (base.version("lectures", "envies", "utilisateurs"), i["quand"], i.get("retouche"), int(time.time() // 60))
    if _memo["cle"] == cle:
        return _memo["r"]
    lots = affinites.lots()
    ou = {f["id"]: k for k, lot in lots.items() if not _reserve(lot) for f in lot}
    r = {}

    def place(k, i):
        return r.setdefault(k, {}).setdefault(i, {"quand": 0, "livre": None, "part": 0, "lus": 0, "lit": False, "fini": 0, "notes": [], "aime": 0})
    for i, u in _gens().items():
        caches = u["prefs"]["discrets"]
        for n, (statut, part, note, quand, fini) in lectures.connus(u)[0].items():
            k = ou.get(int(n))
            if not k or k in caches or statut == "abandon":
                continue
            lu = statut == "lu" or part >= 99.5
            if not (lu or part >= 1 or note):
                continue
            x = place(k, i)
            if note:
                x["notes"].append(note)
            if lu or part >= 1:
                x["lus"] += lu
                x["fini"] = max(x["fini"], fini or quand) if lu else x["fini"]
                if x["livre"] is None or (quand, not lu) >= (x["quand"], x["lit"]):  # à la même minute, le tome ouvert passe devant le tome fini
                    x.update(quand=max(quand, fini), livre=int(n), part=100 if lu else part, lit=not lu and statut != "pause")
        for e in envies.toutes(u):
            if e["aime"] and (c := envies.chez_moi(e["oeuvre"])):
                k = ou.get(c[1]) if c[0] == "livre" else f"{FAMILLE[int(c[1].split('|', 1)[0])]}|{c[1].split('|', 1)[1]}"
                if k in lots and k not in caches and not _reserve(lots[k]):
                    place(k, i)["aime"] = e["aime"]
    _memo.update(cle=cle, r=r)
    return r


def rafraichir():
    """Les lectures faites ailleurs, sur une liseuse ou dans Grimmory : relues une personne après l'autre, une fois par heure au plus."""
    t = time.time()
    if not grimmory.actif() or t - _tour["essai"] < 600 or _tour["fil"] and _tour["fil"].is_alive():
        return
    vieux = [i for i, u in _gens().items() if u["grim_nom"] and lectures.connus(u)[1] < t - 3600]
    _tour["essai"] = t
    if vieux:
        _tour["fil"] = f = threading.Thread(target=lambda: [lectures._relire(i) for i in vieux], daemon=True, name="communaute")
        f.start()


# ---------- qui l'on nomme, et combien ils sont ----------
def compter(qui, moi, publics):
    """(les personnes que l'on peut nommer, combien elles sont en tout). Les autres ne comptent que si elles sont au moins deux sans moi."""
    nommes = [i for i in qui if i in publics]
    autres = sum(i not in publics and i != moi for i in qui)
    n = len(nommes) + (autres if autres >= SEUIL else 0)
    if n and moi in qui and moi not in publics:
        nommes, n = [*nommes, moi], n + 1  # je me vois toujours, et je suis seul à me voir
    return nommes, n


def _classement(r, u, publics, garder, valeur=None):
    """[(œuvre, qui, combien, valeur)] : ce que l'on a le droit d'en dire à cette personne."""
    l = []
    for k, gens in r.items():
        la = {i: x for i, x in gens.items() if garder(x)}
        nommes, n = compter(la, u["id"], publics)
        if n:
            comptes_ = [x for i, x in la.items() if i in nommes or n > len(nommes)]
            l.append((k, nommes, n, valeur(comptes_) if valeur else max(x["quand"] for x in comptes_)))
    return l


def _cartes(l, sans, lots, combien=60, **k):
    r = []
    for cle, nommes, n, v in l:
        c = chezsoi.carte(lots[cle])
        if c["genre"] not in sans:
            r.append({**c, "gens": nommes[:4], "n": n, **{a: f(v) for a, f in k.items()}})
        if len(r) >= combien:
            break
    return r


def _personne(u, r):
    """Sa carte : son visage, ce qu'elle a fait, et trois couvertures qui la racontent."""
    siens = sorted(((k, g[u["id"]]) for k, g in r.items() if u["id"] in g), key=lambda x: -max(x[1]["quand"], x[1]["aime"]))
    lots = affinites.lots()
    return {"id": u["id"], "nom": u["nom"], "photo": personnes.photo(u), "encours": sum(x["lit"] for _, x in siens), "lus": sum(x["lus"] for _, x in siens), "notes": sum(bool(x["notes"]) for _, x in siens),
            "aimes": sum(bool(x["aime"]) for _, x in siens), "quand": max((x["quand"] for _, x in siens), default=0), "images": [parcourir.image(lots[k][0]) for k, _ in siens[:3]]}


def serveur():
    """Ce que contient la maison, catégorie par catégorie."""
    i = bibliotheque.index()
    cle = (i["quand"], i.get("retouche"), base.version("reglages"), int(time.time() // JOUR))
    if _maison["cle"] != cle:
        n, tomes, hier, fiches = collections.Counter(), collections.defaultdict(set), time.time() - 30 * JOUR, i.get("fiches") or []
        for f in fiches:
            g = parcourir.categorie(f)
            n[g] += 1
            if f["serie"] and f["numero"] is not None:
                tomes[g, f["serie"]].add(f["numero"])
        series = collections.Counter(g for (g, _), l in tomes.items() if len(l) > 1)  # un seul tome n'est pas encore une série : la bibliothèque compte pareil
        _maison.update(cle=cle, r={"rayons": [{"genre": g, "livres": k, "series": series[g]} for g, k in n.most_common()], "livres": len(fiches), "series": sum(series.values()),
                                   "pages": sum(f.get("pages") or 0 for f in fiches), "neufs": sum(parcourir.range_le(f) > hier for f in fiches)})
    return _maison["r"]


# ---------- les pages ----------
@routes.get("/api/communaute")
def tout():
    """Une réponse pour toute la page. Ce qu'un privé a lu n'y est que dans un total."""
    u, gens, r, lots, t = comptes.moi(), _gens(), releve(), affinites.lots(), time.time()
    rafraichir()
    publics, sans = {i for i, x in gens.items() if x["prefs"]["public"]}, comptes.sans()
    par, moment = {f["id"]: f for lot in lots.values() for f in lot}, []
    for i in publics:
        siens = sorted((x for g in r.values() if (x := g.get(i)) and x["livre"] and x["quand"] > t - 30 * JOUR), key=lambda x: -x["quand"])
        for x in siens[:4]:
            c = lectures._carte(par[x["livre"]])
            if c["genre"] not in sans:
                moment.append({**c, "qui": i, "avance": round(x["part"]), "fini": x["part"] >= 99.5, "quand": x["quand"]})
    lus = {}
    for nom, duree in PERIODES:
        l = _classement(r, u, publics, lambda x: x["livre"] and (duree is None or x["quand"] > t - duree))
        lus[nom] = _cartes(sorted(l, key=lambda x: (-x[2], -x[3])), sans, lots, 40)

    def moyenne(l):
        s = [sum(x["notes"]) / len(x["notes"]) / 2 for x in l]
        return sum(s) / len(s), (sum(s) + 3.5) / (len(s) + 1)  # une seule note de 5 ne passe pas devant dix de 4,8
    notes = sorted(_classement(r, u, publics, lambda x: x["notes"], moyenne), key=lambda x: -x[3][1])
    aimes = sorted(_classement(r, u, publics, lambda x: x["aime"], lambda l: max(x["aime"] for x in l)), key=lambda x: (-x[2], -x[3]))
    la = sorted((_personne(gens[i], r) for i in publics), key=lambda x: (x["id"] != u["id"], -x["quand"]))
    return {"public": u["id"] in publics, "inviter": u["id"] not in publics and parcourir.cle_ecart("astuce", "livre", "public") not in comptes.pref("ecartes"), "moment": sorted(moment, key=lambda x: -x["quand"])[:40],
            "lus": lus, "notes": _cartes(notes, sans, lots, note=lambda v: round(v[0], 1)), "aimes": _cartes(aimes, sans, lots), "gens": la, "moi": {"id": u["id"], "nom": u["nom"], "photo": personnes.photo(u)}, "serveur": serveur()}


@routes.get("/api/communaute/{i}")
def une_personne(i: int):
    """Ses lectures, si elle les montre. La sienne s'ouvre toujours : on y voit ce que les autres verraient."""
    u, x = comptes.moi(), _gens().get(i)
    if not x or i != u["id"] and not x["prefs"]["public"]:
        raise HTTPException(404, "Cette personne garde ses lectures pour elle.")
    r, lots = releve(), affinites.lots()
    par = {f["id"]: f for lot in lots.values() for f in lot}
    siens = [(k, g[i]) for k, g in r.items() if i in g]

    def note(y):
        return round(sum(y["notes"]) / len(y["notes"]) / 2, 1) if y["notes"] else None
    lit = sorted((y for y in siens if y[1]["livre"] and y[1]["lit"]), key=lambda y: -y[1]["quand"])
    lus = sorted((y for y in siens if y[1]["lus"]), key=lambda y: -y[1]["fini"])
    aimes = sorted((y for y in siens if y[1]["aime"]), key=lambda y: -y[1]["aime"])
    notes = sorted((y for y in siens if y[1]["notes"]), key=lambda y: (-note(y[1]), -y[1]["quand"]))
    caches = [chezsoi.carte(lots[k]) for k in x["prefs"]["discrets"] if k in lots] if i == u["id"] else []
    return {**_personne(x, r), "toi": i == u["id"], "public": x["prefs"]["public"], "lit": [{**lectures._carte(par[y["livre"]]), "avance": round(y["part"]), "quand": y["quand"], "tomes": 1} for _, y in lit[:60]],
            "finis": [{**chezsoi.carte(lots[k]), "lus": y["lus"], "note": note(y)} for k, y in lus[:200]], "notees": [{**chezsoi.carte(lots[k]), "note": note(y)} for k, y in notes[:200]],
            "aimees": [chezsoi.carte(lots[k]) for k, _ in aimes[:200]], "caches": caches}


@routes.put("/api/communaute/cacher")
def cacher(livre: int = Body(), oui: bool = Body(True)):
    """Ce livre, et toute sa série, ne se verra plus dans la communauté : ni sous ton nom, ni dans un total."""
    try:
        k = affinites.cle_de(lecture.fiche(livre))
    except lecture.Erreur as e:
        raise HTTPException(404, str(e))
    comptes.choisir(discrets=lambda l: dict(list({**{a: b for a, b in l.items() if a != k}, **({k: int(time.time())} if oui else {})}.items())[-2000:]))
    return {"ok": True}
