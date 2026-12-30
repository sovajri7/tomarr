"""Les goûts de chacun, lus dans ce qu'il fait : ce qu'il lit, ce qu'il finit, ce qu'il note, ce qu'il aime. Rien n'est demandé, rien ne sort d'ici."""
import collections
import re
import time

from . import avoir, base, bibliotheque, classement, envies, grimmory, lectures
from .texte import cle_serie, norm

JOUR = 86400
_memo = {}


def _mot(statut, note, aime):
    return "aimes" if aime or (note or 0) >= 7 else "lis" if statut == "encours" else "as lu"


def signature(u):
    """Ce qu'a fait cette personne, en un nombre. Ce que lisent ou aiment les autres n'y change rien : ses conseils ne se refont que pour elle."""
    p = u["prefs"]
    return hash((tuple(sorted((k, x[0], x[1] > 0, x[2], int((x[3] or 0) // 3600)) for k, x in lectures.etats(u)["livres"].items())), tuple((x["cle"], x["aime"], x["liste"]) for x in envies.toutes(u)),
                 tuple(sorted(p["ecartes"])), tuple(sorted(p["ecran"].get("sans") or ()))))


def graines(u):
    """Ce qui dit le mieux ses goûts, le plus parlant d'abord : [{poids, sorte, nom, auteurs, genres, mot, serie}]. Un poids négatif : ça ne lui a pas plu."""
    if not u:
        return []
    e = lectures.etats(u)["livres"]
    v = (bibliotheque.index()["quand"], signature(u))
    if (m := _memo.get(u["id"])) and m[0] == v:
        return m[1]
    par, r = {f["id"]: f for f in bibliotheque.index().get("fiches") or []}, {}
    for k, (statut, part, note, quand, *_) in e.items():
        f = par.get(int(k))
        if not f or not (statut or part or note):
            continue
        poids = -2 if note and note <= 4 or statut == "abandon" else 3 if note and note >= 8 else 2 if statut in ("lu", "encours") or note else 1
        if poids > 0 and quand and quand < time.time() - 120 * JOUR:
            poids *= .6  # une lecture d'il y a deux ans parle encore, mais moins fort
        en_serie = bool(f["serie"] and f["numero"] is not None)
        c = (f["sorte"], f["serie"]) if en_serie else f["id"]
        x = r.setdefault(c, {"poids": 0, "sorte": f["sorte"], "nom": f["nom_serie"] if en_serie else f["titre"], "auteurs": f["auteurs"][:3], "genres": classement.ranger(f.get("genres")), "mot": "", "serie": en_serie, "quand": 0, "genre": grimmory.categorie(f.get("bib"), f.get("lieu")) or {"dessin": "manga", "texte": "livre"}.get(f["sorte"], "audio")})
        if abs(poids) > abs(x["poids"]):
            x.update(poids=poids, mot=_mot(statut, note, False))
        x["quand"] = max(x["quand"], quand or 0)
    noms = {(x["sorte"], cle_serie(x["nom"])): x for x in r.values()}
    for y in envies.toutes(u):
        o = y["oeuvre"]
        c = (avoir.famille(o["genre"]), cle_serie(o.get("serie") or o["titre"]))
        x = noms.get(c) or noms.setdefault(c, {"poids": 0, "sorte": c[0], "nom": o.get("serie") or o["titre"], "auteurs": o["auteurs"][:3], "genres": classement.ranger(o["genres"]), "mot": "aimes", "serie": bool(o.get("serie")), "quand": 0, "genre": o["genre"], "resume": o.get("resume") or "", "oeuvre": o})
        if y["aime"]:
            x.update(poids=max(x["poids"], 0) + 3, mot="aimes")
        elif y["liste"] and x["poids"] >= 0:
            x["poids"] = max(x["poids"], 1)
            x["mot"] = x["mot"] if x["quand"] else "veux lire"
        x["quand"] = max(x["quand"], y["aime"], y["liste"])
    l = sorted(noms.values(), key=lambda x: (-x["poids"], -x["quand"]))
    _memo[u["id"]] = (v, l)
    return l


def empreintes(u, maxi=40):
    """Les mêmes, décrites par ce qu'elles racontent : [(poids, nom, mot, portrait, clé dans la bibliothèque ou None)]. Ce qui a déplu garde son poids négatif."""
    from . import affinites
    r = []
    for x in graines(u):
        k = affinites.trouver(x["sorte"], x["nom"])
        p = affinites.portrait(k) if k else {**affinites.portrait(oeuvre={"resume": x.get("resume"), "auteurs": x["auteurs"]}), "genres": set(x["genres"]), "sorte": x["sorte"]}
        r.append((x["poids"], x["nom"], x["mot"], p, k))
    return [x for x in r if x[0] > 0][:maxi] + [x for x in r if x[0] < 0][:maxi]


def attrait(p, seeds):
    """(à quel point ça lui irait, l'œuvre qui l'explique, son mot) : la plus proche de ses préférées compte le plus, la deuxième un peu, et ce qui lui a déplu retire."""
    l = sorted(((min(1, .55 + w * .15) * affinites_pareil(p, q), nom, mot) for w, nom, mot, q, _ in seeds if w > 0), key=lambda x: -x[0])[:3]
    if not l:
        return 0, "", ""
    contre = max((min(1, -w / 2) * affinites_pareil(p, q) for w, _, _, q, _ in seeds if w < 0), default=0)
    return l[0][0] + .25 * sum(x[0] for x in l[1:]) - .6 * max(0, contre - .25), l[0][1], l[0][2]


def affinites_pareil(a, b):
    from . import affinites
    return affinites.pareil(a, b)


def penchants(u):
    """{numéro de genre: force}, de 0 à 1. Sans lecture connue, c'est la bibliothèque qui parle."""
    n = collections.Counter()
    for x in graines(u):
        for g in x["genres"]:
            n[g] += x["poids"] / max(1, len(x["genres"])) ** .5
    if not any(v > 0 for v in n.values()):
        vus = set()
        for f in bibliotheque.index().get("fiches") or []:
            c = f["serie"] if f["numero"] is not None else f["id"]
            if c not in vus:
                vus.add(c)
                n.update(classement.ranger(f.get("genres")))
    haut = max(n.values(), default=0)
    return {g: v / haut for g, v in n.items() if v > 0} if haut > 0 else {}


def auteurs(u):
    """{nom écrit simplement: (nom, mot)} : ceux qu'il aime ou lit, puis tous ceux de la bibliothèque."""
    r = {}
    for x in graines(u):
        if x["poids"] > 0:
            for a in x["auteurs"]:
                r.setdefault(norm(a), (a, x["mot"]))
    for a in bibliotheque.index()["auteurs"]:
        for b in re.split(r"\s*,\s*", a):
            r.setdefault(norm(b), (b, ""))
    return {k: v for k, v in r.items() if len(k) > 4 and not re.search(r"\d|collectif|anonyme", k)}


def dessins(u, maxi=15):
    """Les séries dessinées d'où tirer des suggestions : {nom: (auteur, poids, mot)}."""
    r = {x["nom"]: (", ".join(x["auteurs"]), x["poids"], x["mot"]) for x in graines(u) if x["sorte"] == "dessin" and x["poids"] > 0 and x["serie"]}
    r = dict(list(r.items())[:maxi])
    if len(r) < (4 if maxi <= 15 else maxi):  # les séries les plus fournies de la bibliothèque complètent, avec moins de poids
        from . import rayons
        for n, a, _ in rayons.mes_series()[:maxi]:
            if len(r) < maxi and cle_serie(n) not in {cle_serie(x) for x in r}:
                r[n] = (a, .5 if maxi <= 15 else .3, "as")
    return r


def voisines(u):
    """{nom écrit simplement: la série d'où elle vient} : ce que les lecteurs de ses séries aiment aussi, d'après AniList. Seulement ce que l'on sait déjà, sans rien demander."""
    r = {}
    for nom, (_, _, mot) in dessins(u).items():
        for _, o in (base.cache_lire("suites2 " + cle_serie(nom)) or {}).get("suites") or []:
            for n in avoir.noms_de(o):
                r.setdefault(cle_serie(n), nom)
    return r


def score(o, p):
    """(accord avec ses goûts, le genre qui l'explique)."""
    l = classement.ranger(o.get("genres"))
    if not l:
        return 0, None
    g = max(l, key=lambda i: p.get(i, 0))
    return sum(p.get(i, 0) for i in l) / len(l) ** .5, g
