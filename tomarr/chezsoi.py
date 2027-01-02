"""Quoi lire maintenant, parmi ce qui est déjà là. On écarte ce qui est commencé, lu ou laissé, et une série ne se propose que par son début.
Chaque idée dit d'où elle vient : une œuvre que la personne aime et qui raconte la même chose, un de ses auteurs, un de ses genres, l'avis des lecteurs."""
import random
import re
import time

from . import affinites, base, bibliotheque, classement, comptes, conseils, envies, gouts, grimmory, lectures, parcourir, tirage
from .texte import cle_serie, debut, decoller, dos as dos_de, norm

JOUR = 86400
MAXI, RESUMES = 90, 16
_memo, _parts = {}, {}
# une envie du moment -> les genres qui y répondent
HUMEURS = {"frisson": ("Frissonner", "crane", ("policier", "horreur", "surnaturel")), "evasion": ("M'évader", "planete", ("fantasy", "sf", "aventure", "voyages")), "rire": ("Rire", "sourire", ("humour",)),
           "emotion": ("Être touché", "coeur", ("romance", "drame", "quotidien", "poesie")), "action": ("Vibrer", "eclair", ("action", "guerre", "sport")), "savoir": ("Apprendre", "tete", ("histoire", "biographie", "societe", "politique", "philosophie", "psychologie", "sciences", "technologie", "economie", "arts", "mieux", "sante", "spirituel")),
           "classique": ("Un classique", "colonne", ("classiques",))}
# ce qui gâcherait l'envie, et ce qui dit à qui l'on parle plutôt que de quoi
CONTRE = {"frisson": ("humour", "quotidien"), "rire": ("horreur", "drame", "guerre"), "emotion": ("action", "horreur", "policier", "guerre"), "savoir": ("action", "horreur", "fantasy", "policier")}
VAGUES = {classement.IDS[g] for g in ("shonen", "seinen", "shojo", "josei", "romans") if g in classement.IDS}
DUREES = {"court": "Une soirée", "moyen": "Quelques jours", "long": "Un long voyage"}


def _estime(avis):
    """Une note compte d'autant plus qu'elle a de votes."""
    note, n = avis
    return (note * n + 4.0 * 15) / (n + 15) if note else 0


def _depuis(f):
    m = int((time.time() - (parcourir.range_le(f) or time.time())) / (30 * JOUR))
    return "" if m < 1 else f"T'attend depuis {m} mois" if m > 1 else "T'attend depuis un mois"


def duree(lot):
    """court, moyen ou long : d'après ses pages, ou ses tomes quand elle est dessinée. None quand on n'en sait rien."""
    n, pages = len(lot), sum(f.get("pages") or 0 for f in lot)
    if lot[0]["sorte"] == "dessin":
        return "court" if n <= 2 else "moyen" if n <= 8 else "long"
    if n == 1 and pages:
        return "court" if pages <= 170 else "moyen" if pages <= 420 else "long"
    return "long" if n > 2 else None


def _nom(f):
    """Sous quel nom une œuvre de la bibliothèque se retrouve parmi les voisines. Un livre à écouter est le même livre."""
    return "texte" if f["sorte"] == "audio" else f["sorte"], cle_serie(f["nom_serie"] if f["serie"] and f["numero"] is not None else f["titre"])


def _version(u):
    return (bibliotheque.etat(bibliotheque.index()), gouts.signature(u), affinites.version(), int(time.time() // JOUR))


def candidats(u):
    """Ce qui n'a jamais été ouvert, le plus proche de ses goûts d'abord : [{cle, f, lot, points, raison, estime, votes, attrait, genres, genre}]."""
    v = _version(u)
    if _parts.get(u["id"], (None,))[0] == v:
        return _parts[u["id"]][1]
    affinites.preparer()
    e, seeds = lectures.etats(u)["livres"], gouts.empreintes(u)
    aut, penchants, voisines = gouts.auteurs(u), gouts.penchants(u), gouts.voisines(u)
    connues = {c for x in envies.toutes(u) for c in envies.cles(x["oeuvre"])}  # sur sa liste, ou déjà aimées : il les connaît
    laisses, r, connue = comptes.pref("ecartes"), [], any(x["poids"] > 0 for x in gouts.graines(u))
    refus = [affinites.portrait(k) for c in list(laisses)[-60:] if c.startswith("idee|") and (k := affinites.trouver({"livre": "texte"}.get(c.split("|")[1], c.split("|")[1]), laisses[c]))]
    for c, lot in affinites.lots().items():
        f = lot[0]
        serie = bool(f["serie"] and f["numero"] is not None)
        if not bibliotheque.lire(f) or serie and f["numero"] > 1 or any((x := e.get(str(y["id"]))) and (x[0] or x[1]) for y in lot):
            continue
        genre, nom = parcourir.categorie(f), f["nom_serie"] if serie else f["titre"]
        if parcourir.cle_ecart("idee", genre, nom) in laisses or envies._cle(f["sorte"], nom, None if serie else f["auteurs"]) in connues:
            continue
        p, genres = affinites.portrait(c), [g for y in lot[:4] for g in y.get("genres") or []]
        s, g = gouts.score({"genres": genres}, penchants)
        a, deou, mot = gouts.attrait(p, seeds)
        note, votes = max((y["avis"] for y in lot), key=lambda a: a[1])
        estime = _estime((note, votes))
        points, raison = a * .9 + min(s, 1) * .25 + max(0, estime - 3.8) * .3, ""
        if refus:  # un « non » pèse un peu sur ce qui lui ressemble beaucoup
            points -= .3 * max(0, max(affinites.pareil(p, q) for q in refus) - .4)
        qui = next((aut[k] for a_ in f["auteurs"] if (k := norm(a_)) in aut and aut[k][1] in conseils.MOTS and aut[k][1] != "veux lire"), None)
        if (v_ := voisines.get(_nom(f))) and v_[1] in ("aimes", "lis", "as lu"):  # les lecteurs de l'une aiment l'autre : c'est la meilleure des raisons
            points, raison, a = points + .3 + .35 * v_[2], f"Parce que tu {v_[1]} {v_[0]}", max(a, .5)
        elif qui:
            points, raison = points + .4, f"De {qui[0]}, {conseils.MOTS[qui[1]]}"
        elif a >= .3 and mot in ("aimes", "lis", "as lu"):
            raison = f"Parce que tu {mot} {deou}"
        elif connue and s >= .5 and g is not None:
            n = classement.NOMS[g]
            raison = f"Un de tes genres : {n if n.startswith('LGBT') else n[0].lower() + n[1:]}"
        elif estime >= 4.25 and votes >= 20:
            raison = f"Noté {note:.1f} sur 5".replace(".", ",")
        else:
            raison = _depuis(f) or "Arrivé il y a peu"
        r.append({"cle": c, "f": f, "lot": lot, "points": points, "raison": raison, "estime": estime, "votes": votes, "attrait": a, "accord": s, "genres": p["genres"], "genre": genre})
    sans = comptes.sans()
    r = sorted((x for x in r if x["genre"] not in sans), key=lambda x: (-x["points"], -x["f"]["id"]))
    _parts[u["id"]] = (v, r)
    return r


# ---------- les cartes ----------
def _resume(i):
    """Les premières lignes du dos, demandées une fois à Grimmory et gardées un mois."""
    c = f"dos {i}"
    if (v := base.cache_lire(c)) is None:
        try:
            with grimmory.Client() as g:
                v = debut(re.sub(r"\s+", " ", dos_de((g.livre(i).get("metadata") or {}).get("description"))), 500)
        except grimmory.Erreur:
            return ""
        base.cache_ecrire(c, v, 30 * JOUR)
    return v


def carte(lot, raison="", dos=None):
    """Une œuvre de la bibliothèque, telle que l'écran la montre. `dos` : son résumé, déjà lu (True) ou à demander (False)."""
    f = lot[0]
    r = {**lectures._carte(f), "cle": f["serie"], "dessin": envies.CODES[f["sorte"]], "tomes": len(lot) if f["serie"] and f["numero"] is not None else 1, "raison": raison}
    if dos is None:
        return r
    return {**r, "resume": decoller(affinites.dos(affinites.cle_de(f)) or (base.cache_lire(f"dos {f['id']}") or "" if dos else _resume(f["id"])))}


def _pour_changer(l):
    """Une idée sur six vient d'ailleurs : un genre que la personne ne lit pas, mais que ses lecteurs portent aux nues."""
    loin = [x for x in l if x["accord"] < .35 and x["attrait"] < .3 and x["estime"] >= 4.1 and x["votes"] >= 15][:30]
    loin.sort(key=lambda x: -x["estime"])
    if not loin or not any(x["attrait"] >= .3 for x in l):
        return l
    pris, r, reste = {x["cle"] for x in loin[:12]}, [], iter(loin[:12])
    for x in l:
        if x["cle"] not in pris:
            r.append(x)
            if len(r) % 6 == 4 and (y := next(reste, None)):
                r.append({**y, "raison": "Pour changer un peu"})
    return r + [{**y, "raison": "Pour changer un peu"} for y in reste]


def _sujet(x):
    r = x["raison"]
    return r[:6] if r.startswith(("T'attend", "Noté", "Un de tes")) else r


def idees(u, autre=0, seul=""):
    """De quoi remplir la rangée « À lire maintenant », toutes catégories mêlées à la mesure de ses lectures. `autre` : combien d'idées la personne vient de voir, et veut changer."""
    if not u:
        return []
    v = _version(u)
    if _memo.get(u["id"], (None,))[0] != v:
        lots = {}
        for x in _pour_changer(candidats(u)):
            lots.setdefault(x["genre"], []).append(x)
        part, pris, l = {**conseils.parts(u), "audio": .05}, dict.fromkeys(lots, 0), []
        while any(lots.values()):
            g = min((g for g in lots if lots[g]), key=lambda g: (pris[g] + 1) / part.get(g, .06))
            pris[g] += 1
            l.append(lots[g].pop(0))
        _memo[u["id"]] = (v, l)
    l = tirage.tirer("chez", u, _memo[u["id"]][1], lambda x: x["f"]["id"], lambda x: x["genre"], _sujet, autre, 40, seul)
    par, r = {}, []
    for x in l:
        par[x["genre"]] = par.get(x["genre"], 0) + 1
        if len(r) >= MAXI and par[x["genre"]] > 12:
            continue
        r.append(carte(x["lot"], x["raison"], len(r) >= RESUMES))
    return r[:MAXI * 2]


# ---------- les autres rangées de l'accueil ----------
def preparer(u):
    """Ce qui lui ressemble, et ce qui ressemble à ce qu'elle aime : gardé tant que ses lectures et la bibliothèque ne bougent pas."""
    v = _version(u)
    if _bons.get(u["id"], (None,))[0] != v:
        _bons[u["id"]] = (v, _rapprocher(u))
    return _bons[u["id"]][1]


def comme(u, autre=False):
    """Une œuvre qu'elle aime, et ce qui s'en rapproche dans la bibliothèque. L'œuvre change d'une visite à l'autre."""
    bons = preparer(u)
    if not bons:
        return None
    c, t = f"comme {u['id']}", time.time()
    e = base.cache_lire(c)
    if not e or autre or t - e["quand"] > tirage.REPOS and t - e.get("vu", 0) > tirage.ABSENCE:
        e = {"n": (e["n"] + 1 if e else random.randrange(len(bons))), "quand": t}
    base.cache_ecrire(c, {**e, "vu": t}, 90 * JOUR)
    nom, mot, s = bons[e["n"] % len(bons)]
    return {"titre": f"Parce que tu {mot} {nom}", "cartes": [carte(x["lot"]) for x in s], "tour": len(bons) > 1}


_bons = {}


def _rapprocher(u):
    """[(une œuvre qu'elle aime, comment on le sait, ce qui lui ressemble)]. Gardé tant que ses lectures et la bibliothèque ne bougent pas."""
    l, bons = candidats(u), []
    depart = {n: o for _, n, _, o in conseils._depart(u)}
    for poids, nom, mot, p, k in gouts.empreintes(u, 24):
        if poids <= 0 or mot not in ("aimes", "lis", "as lu"):
            continue
        voisines = gouts.voisines_de(depart[nom]) if nom in depart else {}
        s = sorted(((max(affinites.pareil(p, affinites.portrait(x["cle"])), .45 + .5 * voisines[_nom(x["f"])] if _nom(x["f"]) in voisines else 0) + .08 * max(0, x["estime"] - 3.8), x) for x in l if x["cle"] != k), key=lambda y: -y[0])
        s = [x for n, x in s if n >= .2][:24]
        if len(s) >= 7:
            bons.append((nom, mot, s))
    return bons


def _melanger(l, cle, large=30):
    """Le même ordre toute la journée, un autre demain."""
    j = int(time.time() // JOUR)
    return tirage._ordre(l, lambda x: x["cle"], f"{cle} {j}", {}, large)


def rangee(u, ident):
    """Les rangées que chacun peut ajouter à son accueil : [cartes]."""
    l, loin = candidats(u), lambda x: x["accord"] < .4 and x["attrait"] < .3
    if ident == "courts":
        return [carte(x["lot"], f"{x['f']['pages']} pages" if x["f"]["sorte"] == "texte" else "") for x in _melanger([x for x in l if duree(x["lot"]) == "court"], ident)[:60]]
    if ident == "notes":
        return [carte(x["lot"], f"{x['f']['avis'][0] or round(x['estime'], 1):.1f} sur 5".replace(".", ",")) for x in sorted((x for x in l if x["votes"] >= 10), key=lambda x: -x["estime"])[:60]]
    if ident == "oublies":
        vieux = sorted((x for x in l if parcourir.range_le(x["f"]) and time.time() - parcourir.range_le(x["f"]) > 60 * JOUR), key=lambda x: -x["points"])
        return [carte(x["lot"], _depuis(x["f"])) for x in _melanger(vieux[:80], ident)[:60]]
    if ident == "changer":
        return [carte(x["lot"], classement.NOMS[min(x["genres"])] if x["genres"] else "") for x in _melanger(sorted((x for x in l if loin(x) and x["estime"] >= 4 and x["votes"] >= 8), key=lambda x: -x["estime"])[:60], ident)]
    if ident == "auteurs":
        return [carte(x["lot"], x["raison"].split(", que tu")[0]) for x in l if x["raison"].startswith("De ")][:60]
    if ident == "completes":
        ici = {x["cle"]: x for x in l}
        entieres = {f"{sorte}|{s['cle']}" for s in parcourir.collection()["series"] for sorte in (next(k for k, v in envies.CODES.items() if v == s["dessin"]),) if s["manque"] == [] and s["etat"] == "Terminée" and len(s["eus"]) > 2}
        return [carte(x["lot"], f"{len(x['lot'])} tomes, jusqu'à la fin") for x in _melanger([ici[k] for k in entieres if k in ici], ident)[:60]]
    if ident == "relire":
        e, lots, aimes = lectures.etats(u)["livres"], affinites.lots(), {k for w, _, _, _, k in gouts.empreintes(u, 99) if w >= 2 and k}
        r = []
        for k in aimes:
            lus = [x for f in lots[k] if (x := e.get(str(f["id"]))) and x[0] == "lu"]
            if len(lus) == len(lots[k]) and (fin := max(max(x[3], x[4]) for x in lus)) < time.time() - 120 * JOUR:
                r.append((fin, k))
        return [carte(lots[k], "Lu il y a longtemps") for _, k in sorted(r)[:40]]
    return []


# ---------- « que lire ? » : trois questions, une réponse ----------
def _part(x, voulus):
    """À quel point ce livre est de ce côté-là : tout entier, ou un peu parmi d'autres choses."""
    g = x["genres"] - VAGUES
    return len(g & voulus) / len(g) if g else 0


def _de_cette_envie(l, humeur):
    """Les livres d'une envie. Une comédie d'action n'est pas là pour toucher : elle n'y vient que s'il n'y a rien d'autre."""
    oui, non = ({classement.IDS[g] for g in t} for t in (HUMEURS[humeur][2], CONTRE.get(humeur, ())))
    r = [x for x in l if x["genres"] & oui]
    return [x for x in r if not x["genres"] & non] or r, oui


def que_lire(u, genre="", humeur="", temps="", sauf=(), tete=()):
    """Trois livres qui répondent à l'envie du moment, le meilleur d'abord ; `tete` : ceux que l'on vient de voir dans le bac touché. Quand rien ne répond à tout, on relâche la durée, puis l'envie, et on le dit."""
    l, large = [x for x in candidats(u) if (not genre or x["genre"] == genre) and x["f"]["id"] not in set(sauf)], ""
    envie, voulus = _de_cette_envie(l, humeur) if humeur in HUMEURS else (l, None)
    dedans = {x["cle"] for x in envie}
    ok = lambda x, h, t: (not h or x["cle"] in dedans) and (not t or not temps or duree(x["lot"]) == temps)
    r = [x for x in l if ok(x, True, True)]
    if not r and temps and (r := [x for x in l if ok(x, True, False)]):
        large = "temps"
    if not r and voulus and (r := [x for x in l if ok(x, False, True)]):
        large = "humeur"
    if not r:
        return {"livres": [], "large": "", "reste": 0}
    force = lambda x: x["points"] + (.6 * _part(x, voulus) if voulus else 0) + random.random() * .35
    r.sort(key=lambda x: (not any(y["id"] in tete for y in x["lot"]), -force(x)))
    return {"livres": [carte(x["lot"], x["raison"], False) for x in r[:3]], "large": large, "reste": max(0, len(r) - 3)}


def bacs(u, genre=""):
    """« Que lire ? » sur l'accueil : pour chaque envie, trois couvertures d'ici qui y répondent, de toutes les catégories ou d'une seule. Elles changent chaque jour, et aucune ne sert deux fois."""
    l, pris, r = [x for x in candidats(u) if (x["genre"] == genre if genre else x["genre"] != "audio") and x["lot"][0].get("couv")], set(), []
    for k, (nom, *_) in HUMEURS.items():
        envie, voulus = _de_cette_envie(l, k)
        envie.sort(key=lambda x: -x["points"] - .6 * _part(x, voulus))
        bons = [x for x in _melanger(envie[:60], k, 24) if x["cle"] not in pris][:3]
        if len(bons) > 1:
            pris |= {x["cle"] for x in bons}
            r.append({"id": k, "nom": nom, "livres": [{c: y[c] for c in ("id", "titre", "image")} for y in (carte(x["lot"]) for x in bons)]})
    return r if len(r) > 2 else []


# ---------- dire ses goûts en quelques touches ----------
def a_choisir(u, sauf=(), n=24):
    """Des titres connus de toutes les catégories, pour dire en une minute ce qu'on aime. Ce qu'on a déjà dit n'y est pas."""
    connus, lots = {k for *_, k in gouts.empreintes(u, 400) if k}, {}
    for k, lot in affinites.lots().items():
        if k not in connus and lot[0]["id"] not in set(sauf) and bibliotheque.lire(lot[0]) and lot[0].get("couv"):
            lots.setdefault(parcourir.categorie(lot[0]), []).append((max(f["avis"][1] for f in lot) + 40 * len(lot), k, lot))
    for g in lots:
        lots[g].sort(key=lambda x: -x[0])
        tete = lots[g][:30]
        random.shuffle(tete)
        lots[g] = tete + lots[g][30:]
    r, genres = [], [g for g in ("manga", "livre", "bd", "comic", "webtoon", "audio") if g in lots]
    while len(r) < n and any(lots[g] for g in genres):
        for g in genres:
            if lots[g] and len(r) < n:
                r.append(carte(lots[g].pop(0)[2]))
    return r
