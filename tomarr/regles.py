"""Ce que Tomarr a le droit de prendre : une règle pour tout, et pour un genre ce qui change."""
from . import base
from .texte import FORMATS, GENRES, PARLEES, groupe

CLES = ("auto", "langue", "sources_min", "taille_min", "taille_max", "poids", "lots", "formats", "mots")
EFFETS = ("exiger", "preferer", "eviter", "refuser")


def langues(v):
    """« fr-en » : le français d'abord, l'anglais ensuite. Rien : toutes se valent."""
    return [k for k in (v or "").split("-") if k in PARLEES]


def _langue(v):
    l = list(dict.fromkeys(langues(v)))[:2] if isinstance(v, str) else []
    return "toutes" if v == "toutes" else "-".join(l) or "fr-en"


def maison():
    """La langue dans laquelle on lit ici : celle des catalogues et des conseils."""
    return (langues(base.lire("choix")["langue"]) or ["fr"])[0]


_faites = {"de": None}


def pour(genre):
    """La règle d'un genre. Ses mots s'ajoutent à ceux de la règle commune, le reste la remplace. Refaite quand un réglage change."""
    global _faites
    if (d := _faites)["de"] is not (c := base.partage("choix")):
        d = _faites = {"de": c}
    if genre not in d:
        d[genre] = _faire(base.copie(c), genre)
    return base.copie(d[genre])


def _faire(c, genre):
    x = {k: v for k, v in (c["par"].get(genre) or {}).items() if k in CLES}
    r = {k: x.get(k, c[k]) for k in CLES}
    r["formats"] = {**c["formats"], **({groupe(genre): x["formats"]} if x.get("formats") else {})}
    siens = {m["mot"].lower() for m in x.get("mots") or []}
    r["mots"] = [m for m in c["mots"] if m["mot"].lower() not in siens] + (x.get("mots") or [])
    for e in EFFETS:
        r[e] = ",".join(m["mot"] for m in r["mots"] if m["effet"] == e)
    return r


def voulue(o):
    """L'œuvre telle qu'on la cherche : quand la règle préfère l'anglais ou l'espagnol, tout ce qui choisit une version doit le savoir.
    `voulue` : la langue de la personne qui la demande. Une fiche étrangère choisie exprès garde la sienne."""
    if o.get("voulue") in PARLEES:
        return {**o, "langue": o["voulue"]} if o.get("langue") != o["voulue"] else o
    l = langues(pour(o["genre"])["langue"])
    if l[1:] and l[1] not in ("fr", "en"):
        o = {**o, "aussi": l[1:]}
    premiere = (l or ["fr"])[0]
    return o if o.get("langue") == "en" or o.get("langue") in l[1:] and o["langue"] != "fr" or (o.get("langue") or "fr") == premiere else {**o, "langue": premiere}


def langue_de(o):
    """La langue où l'on veut cette œuvre."""
    return x if (x := voulue(o).get("langue")) in PARLEES else "fr"


def ameliorer():
    """Ce qui mérite de remplacer un livre déjà rangé. Avant la version 26, la langue n'était que oui ou non."""
    r = base.lire("ameliorer")
    return {**r, "langue": {True: "auto", False: ""}.get(r["langue"], r["langue"])}


def garder_ameliorer(d):
    r = {**ameliorer(), **{k: d[k] for k in base.DEFAUTS["ameliorer"] if k in d}}
    l = "auto" if r["langue"] is True else r["langue"] if isinstance(r["langue"], str) else ""
    base.ecrire("ameliorer", {**{k: bool(v) for k, v in r.items()}, "langue": l if l == "auto" or l in PARLEES else ""})


def mieux_en(o, voulu):
    """La langue qui mérite de remplacer celle d'un livre rangé. Une œuvre demandée exprès dans une autre langue que celle d'ici garde la sienne."""
    v = langue_de(o)
    return voulu["langue"] if voulu["langue"] in PARLEES and v == (langues(pour(o["genre"])["langue"]) or ["fr"])[0] else v


def _mots(l):
    r = {}
    for m in l or []:
        mot = " ".join(str(m.get("mot") or "").replace(",", " ").split())[:60]
        if mot and m.get("effet") in EFFETS:
            r[mot.lower()] = {"mot": mot, "effet": m["effet"]}
    return list(r.values())[:60]


def _entier(v, bas, haut):
    return max(bas, min(haut, int(float(v or 0))))


def _une(c, tous_formats):
    """Une règle nettoyée, avec seulement les clés données."""
    r = {}
    for k, v in c.items():
        if k == "auto":
            r[k] = bool(v)
        elif k == "langue":
            r[k] = _langue(v)
        elif k == "sources_min":
            r[k] = _entier(v, 1, 100)
        elif k in ("taille_min", "taille_max"):
            r[k] = _entier(v, 0, 100000)
        elif k == "poids":
            r[k] = v if v in ("leger", "beau") else ""
        elif k == "lots":
            r[k] = v if v in ("entiers", "seuls") else ""
        elif k == "mots":
            r[k] = _mots(v)
        elif k == "formats":
            r[k] = tous_formats(v)
    if r.get("taille_max") and r.get("taille_min", 0) >= r["taille_max"]:
        r["taille_min"] = 0
    return r


def garder(neuf):
    """Enregistre une règle modifiée. `par` : {genre: {clé: valeur}} ; une valeur None rend la main à la règle commune."""
    with base.ensemble():
        c = base.lire("choix")
        liste = lambda g, l: list(dict.fromkeys(f for f in l or [] if f in FORMATS[g])) or list(FORMATS[g])
        commune = _une({**c, **{k: v for k, v in neuf.items() if k in CLES}}, lambda f: {g: liste(g, f.get(g)) for g in FORMATS})
        par = {}
        for g in GENRES:
            if g == "tout":
                continue
            x = {**(c["par"].get(g) or {}), **((neuf.get("par") or {}).get(g) or {})}
            x = _une({k: v for k, v in x.items() if k in CLES and v is not None}, lambda f: liste(groupe(g), f))
            if x := {k: v for k, v in x.items() if not (k == "mots" and not v)}:
                par[g] = x
        base.ecrire("choix", {**commune, "par": par})


# trois départs tout prêts : le reste des réglages (langue, mots, formats, genres à part) n'y perd rien
DEPARTS = {
    "equilibre": {"auto": True, "sources_min": 2, "taille_min": 0, "taille_max": 0, "poids": "", "lots": ""},
    "beau": {"auto": True, "sources_min": 2, "taille_min": 0, "taille_max": 0, "poids": "beau", "lots": ""},
    "leger": {"auto": True, "sources_min": 2, "taille_min": 0, "taille_max": 200, "poids": "leger", "lots": ""},
    "main": {"auto": False, "sources_min": 2, "taille_min": 0, "taille_max": 0, "poids": "", "lots": ""},
}


def depart():
    """Lequel de ces départs correspond aux réglages d'aujourd'hui."""
    c = base.lire("choix")
    return next((n for n, d in DEPARTS.items() if all(c[k] == v for k, v in d.items())), "")
