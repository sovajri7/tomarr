"""La communauté : ce que lisent, notent et aiment les personnes de ce serveur.

Personne n'y porte son nom sans l'avoir choisi. Les autres ne comptent que dans des totaux, et seulement quand elles sont au moins deux,
sans compter celle qui regarde : un total ne doit jamais désigner quelqu'un. Une note, elle, ne se moyenne qu'entre ceux qui se montrent : à deux, un total ne dit rien, mais une moyenne dit tout.
Le contenu pour adultes et les livres que l'on a cachés n'y sont pour personne."""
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
_memo, _maison, _tour = {"cle": None, "r": ({}, {})}, {"cle": None, "r": None}, {"fil": None, "essai": 0}


# ---------- ce que chacun a lu, noté, aimé ----------
def _reserve(lot):
    """Une œuvre pour adultes ne se montre jamais ici, même à qui y a droit."""
    return any(adultes.RE_ADULTE.search(" ".join([f["titre"], f["nom_serie"] or "", *(f.get("genres") or [])])) for f in lot)


def cachee(u, f):
    """Cette personne a-t-elle caché cette œuvre ? Ses tomes sont retenus un par un : un nom de série corrigé depuis ne la fait pas réapparaître."""
    d = u["prefs"]["discrets"]
    return affinites.cle_de(f) in d or any(isinstance(l, list) and f["id"] in l for l in d.values())


def _cachees(u, ou):
    d = u["prefs"]["discrets"]
    return {*d, *(ou[i] for l in d.values() if isinstance(l, list) for i in l if i in ou)}


def _gens():
    return {u["id"]: u for u in comptes.toutes() if u["actif"]}


def releve():
    """({œuvre: {personne: ce qu'elle en a fait}}, les œuvres elles-mêmes, telles qu'elles étaient à ce moment-là). Refait quand un compte, une lecture ou la bibliothèque change, et sinon chaque minute."""
    i = bibliotheque.index()
    cle = (base.version("lectures", "envies", "utilisateurs"), i["quand"], i.get("retouche"), int(time.time() // 60))
    if _memo["cle"] == cle:
        return _memo["r"]
    lots = {k: lot for k, lot in affinites.lots().items() if not _reserve(lot)}
    ou = {f["id"]: k for k, lot in lots.items() for f in lot}
    r = {}

    def place(k, i):
        return r.setdefault(k, {}).setdefault(i, {"quand": 0, "livre": None, "part": 0, "lus": 0, "lit": False, "fini": 0, "notes": [], "aime": 0})
    for i, u in _gens().items():
        caches = _cachees(u, ou)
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
                if k in lots and k not in caches:
                    place(k, i)["aime"] = e["aime"]
    _memo.update(cle=cle, r=(r, lots))
    return r, lots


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


def _classement(r, u, publics, garder, valeur=None, nommes_seuls=False):
    """[(œuvre, qui, combien, valeur)] : ce que l'on a le droit d'en dire à cette personne. `nommes_seuls` : les autres n'y comptent pas, même à plusieurs."""
    l = []
    for k, gens in r.items():
        la = {i: x for i, x in gens.items() if garder(x) and (not nommes_seuls or i in publics or i == u["id"])}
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


def _personne(u, r, lots):
    """Sa carte : son visage, ce qu'elle a fait, et trois couvertures qui la racontent."""
    siens = sorted(((k, g[u["id"]]) for k, g in r.items() if u["id"] in g), key=lambda x: -max(x[1]["quand"], x[1]["aime"]))
    return {**visage(u), "encours": sum(x["lit"] for _, x in siens), "lus": sum(x["lus"] for _, x in siens), "notes": sum(bool(x["notes"]) for _, x in siens),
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


def _moyenne(l):
    """(la note à montrer, celle qui sert à classer) : une seule note de 5 ne passe pas devant dix de 4,8."""
    s = [sum(x["notes"]) / len(x["notes"]) / 2 for x in l]
    return sum(s) / len(s), (sum(s) + 3.5) / (len(s) + 1)


def visage(u):
    return {"id": u["id"], "nom": u["nom"], "photo": personnes.photo(u)}


def autour(f):
    """Qui d'autre lit cette œuvre ici, et ce qu'ils en pensent. Rien s'il n'y a personne à nommer ni assez de monde à compter."""
    u, gens = comptes.moi(), _gens()
    la = {f["id"]: {i: x for i, x in releve()[0].get(affinites.cle_de(f), {}).items() if i != u["id"]}}
    publics = {i for i, x in gens.items() if x["prefs"]["public"]}
    lus = _classement(la, u, publics, lambda x: x["livre"])
    if not lus:
        return None
    _, nommes, n, _ = lus[0]
    notes = _classement(la, u, publics, lambda x: x["notes"], _moyenne, True)
    nommes.sort(key=lambda i: -la[f["id"]][i]["quand"])
    return {"gens": [visage(gens[i]) for i in nommes[:3]], "n": n, "note": round(notes[0][3][0], 1) if notes else None}


def autour_de(u):
    """Pour l'accueil : ce que lisent et aiment ceux qui se montrent, et que cette personne n'a jamais ouvert. Le plus partagé d'abord, puis le plus récent."""
    gens, r, t, l = _gens(), releve()[0], time.time(), []
    publics = {i for i, x in gens.items() if x["prefs"]["public"] and i != u["id"]}
    if not publics:
        return []
    for c in chezsoi.candidats(u):
        la = {i: x for i, x in r.get(c["cle"], {}).items() if i in publics and (x["quand"] > t - 90 * JOUR or x["aime"])}
        notes = [x for x in la.values() if x["notes"]]
        note = _moyenne(notes)[0] if notes else None
        if la and (note is None or note >= 3):  # ce qui leur a déplu n'est pas un conseil
            l.append((len(la), max(max(x["quand"], x["aime"]) for x in la.values()), c, sorted(la, key=lambda i: -la[i]["quand"]), note))
    l.sort(key=lambda x: (-x[0], -x[1]))
    return [{**chezsoi.carte(c["lot"]), "gens": [visage(gens[i]) for i in qui[:3]], "n": n, "note": round(note, 1) if note else None} for n, _, c, qui, note in l[:40]]


# ---------- les pages ----------
@routes.get("/api/communaute/choix")
def illustrer():
    """La question « tu montres tes lectures ? » se pose avec trois couvertures : les siennes, sinon les dernières arrivées ici."""
    u, sans = comptes.moi(), comptes.sans()
    r, lots = releve()
    siennes = _personne(u, r, lots)["images"]
    if len(siennes) < 3:
        neufs = sorted((lot[0] for lot in lots.values() if parcourir.categorie(lot[0]) not in sans), key=parcourir.range_le, reverse=True)
        siennes = list(dict.fromkeys([*siennes, *(parcourir.image(f) for f in neufs[:6])]))[:3]
    return {"images": siennes}


@routes.get("/api/communaute")
def tout():
    """Une réponse pour toute la page. Ce qu'un privé a lu n'y est que dans un total."""
    u, gens, (r, lots), t = comptes.moi(), _gens(), releve(), time.time()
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
    notes = sorted(_classement(r, u, publics, lambda x: x["notes"], _moyenne, True), key=lambda x: -x[3][1])
    aimes = sorted(_classement(r, u, publics, lambda x: x["aime"], lambda l: max(x["aime"] for x in l)), key=lambda x: (-x[2], -x[3]))
    la = sorted((_personne(gens[i], r, lots) for i in publics), key=lambda x: (x["id"] != u["id"], -x["quand"]))
    return {"public": u["id"] in publics, "inviter": not comptes.a_choisi(u), "moment": sorted(moment, key=lambda x: -x["quand"])[:40],
            "lus": lus, "notes": _cartes(notes, sans, lots, note=lambda v: round(v[0], 1)), "aimes": _cartes(aimes, sans, lots), "gens": la, "moi": visage(u), "serveur": serveur()}


@routes.get("/api/communaute/{i}")
def une_personne(i: int):
    """Ses lectures, si elle les montre. La sienne s'ouvre toujours : on y voit ce que les autres verraient."""
    u, x = comptes.moi(), _gens().get(i)
    if not x or i != u["id"] and not x["prefs"]["public"]:
        raise HTTPException(404, "Cette personne garde ses lectures pour elle.")
    r, lots = releve()
    par = {f["id"]: f for lot in lots.values() for f in lot}
    siens = [(k, g[i]) for k, g in r.items() if i in g]

    def note(y):
        return round(sum(y["notes"]) / len(y["notes"]) / 2, 1) if y["notes"] else None
    lit = sorted((y for y in siens if y[1]["livre"] and y[1]["lit"]), key=lambda y: -y[1]["quand"])
    lus = sorted((y for y in siens if y[1]["lus"]), key=lambda y: -y[1]["fini"])
    aimes = sorted((y for y in siens if y[1]["aime"]), key=lambda y: -y[1]["aime"])
    notes = sorted((y for y in siens if y[1]["notes"]), key=lambda y: (-note(y[1]), -y[1]["quand"]))
    miens = {k: g[u["id"]] for k, g in r.items() if u["id"] in g} if i != u["id"] else {}
    commun = sorted(((k, y) for k, y in siens if y["livre"] and k in miens and miens[k]["livre"]), key=lambda y: (-((note(y[1]) or 0) + (note(miens[y[0]]) or 0)), -y[1]["quand"]))
    caches = [chezsoi.carte(lots[k]) for k in _cachees(x, {f["id"]: k for k, lot in lots.items() for f in lot}) if k in lots] if i == u["id"] else []
    return {**_personne(x, r, lots), "toi": i == u["id"], "public": bool(x["prefs"]["public"]), "commun": [{**chezsoi.carte(lots[k]), "note": note(y), "mienne": note(miens[k])} for k, y in commun[:200]], "lit": [{**lectures._carte(par[y["livre"]]), "avance": round(y["part"]), "quand": y["quand"], "tomes": 1} for _, y in lit[:60]],
            "finis": [{**chezsoi.carte(lots[k]), "lus": y["lus"], "note": note(y)} for k, y in lus[:200]], "notees": [{**chezsoi.carte(lots[k]), "note": note(y)} for k, y in notes[:200]],
            "aimees": [chezsoi.carte(lots[k]) for k, _ in aimes[:200]], "caches": caches}


@routes.put("/api/communaute/cacher")
def cacher(livre: int = Body(), oui: bool = Body(True)):
    """Ce livre, et toute sa série, ne se verra plus dans la communauté : ni sous ton nom, ni dans un total."""
    try:
        f = lecture.fiche(livre)
    except lecture.Erreur as e:
        raise HTTPException(404, str(e))
    k = affinites.cle_de(f)
    ids = [x["id"] for x in affinites.lots().get(k) or [f]]
    comptes.choisir(discrets=lambda l: dict(list({**{a: b for a, b in l.items() if a != k and not (isinstance(b, list) and {*ids} & {*b})}, **({k: ids} if oui else {})}.items())[-2000:]))
    return {"ok": True}
