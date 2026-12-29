"""Ce que tu as d'une œuvre : quels tomes, s'il en manque, si tout y est."""
import math
import time

from . import base, bibliotheque, sources
from .texte import DESSINES, cle_serie

_memo = {"cle": None, "connues": {}}


def noms_de(o):
    l = [o.get("serie") or o.get("titre"), *(o.get("alias") or [])]
    return [n for n in dict.fromkeys([*l, *(sources.RE_ORIGINALE.sub("", n) for n in l if n)]) if n and cle_serie(n)]


def famille(genre):
    return "audio" if genre == "audio" else "dessin" if genre in DESSINES else "texte"


def _connues():
    """Les tomes sortis de chaque série que Tomarr a déjà étudiée : celles de ta bibliothèque, puis celles de tes demandes."""
    from . import demandes
    cle = (bibliotheque._etat["quand"], int(time.time() // 60))
    if _memo["cle"] != cle:
        r = {}
        for l in base.sql("SELECT cle, valeur FROM cache WHERE cle>='complet ' AND cle<'complet!' AND expire>?", time.time()):
            v = base.json.loads(l["valeur"])
            f = l["cle"].split(" ", 2)[1]
            if v.get("tomes"):
                for n in [v["nom"], *noms_de(v["oeuvre"])]:
                    r[(f, cle_serie(n))] = (v["tomes"], v["oeuvre"].get("total") if v["oeuvre"].get("etat") == "Terminée" else None)
        jour = time.strftime("%Y-%m-%d")
        for d in demandes.partagees():
            o = d["oeuvre"]
            if d["tomes"] and o["genre"] != "audio":
                t = [x["numero"] for x in d["tomes"] if (x.get("date") or "") <= jour]
                for n in noms_de(o):
                    r[(famille(o["genre"]), cle_serie(n))] = (t, o.get("total") if o.get("etat") == "Terminée" else None)
        _memo.update(cle=cle, connues=r)
    return _memo["connues"]


def oublier():
    _memo["cle"] = None


def reperer(o):
    """La décision que tu as prise toi-même sur cette œuvre : True « j'ai tout », False « il m'en manque », ou None."""
    d = base.lire("complets", {})
    return next((d[c] for c in cles_choix(o) if c in d), None)


def cles_choix(o):
    if o.get("est_serie"):
        return [f"{famille(o['genre'])}:{cle_serie(n)}" for n in noms_de(o)]
    return [f"{famille(o['genre'])}:{cle_serie(o['titre'])}:{cle_serie((o.get('auteurs') or [''])[0])}"]


def utiles(tomes, total, eus=()):
    """Les vrais tomes d'une série : ni le numéro perdu très loin des autres, ni ceux d'une réédition au découpage différent."""
    t = sorted(x for x in tomes if x > 0)
    if total and sum(x <= total for x in t) >= total * 0.6:
        t = [x for x in t if x <= total]
    return [x for i, x in enumerate(t) if i == 0 or x - t[i - 1] <= 3 or x <= max(eus, default=0)]


def manquants(o, eus, tomes=None):
    """Les tomes sortis que tu n'as pas. None quand on ne sait pas combien il en existe."""
    choix, noms = reperer(o), noms_de(o)
    if choix:
        return []
    f = famille(o["genre"])
    connu = next((_connues()[k] for n in noms if (k := (f, cle_serie(n))) in _connues()), None)
    total = (o.get("total") if o.get("etat") == "Terminée" else None) or (connu[1] if connu else None)
    t = utiles(tomes or (connu[0] if connu else None) or (range(1, total + 1) if total else []), total, eus)
    if not t:
        return None
    if choix is None and eus and total and bibliotheque.edition(noms):
        # Une intégrale ou une édition double tient en deux fois moins de tomes, avec ses propres numéros.
        n = max(eus)
        if set(range(1, int(n) + 1)) <= set(eus) and math.ceil(total / 2) <= n < total:
            return []
    return [x for x in t if x not in eus]


def marquer(o):
    """Ajoute à une œuvre ce que tu en as : possede, attend (déposé, pas encore rangé), complet, manque."""
    from . import demandes
    depot = demandes.depots(o)
    if o["genre"] == "audio" and not o["est_serie"]:  # le numéro d'un livre audio dans sa série manque souvent : son titre suffit
        o["possede"], o["depose"] = bibliotheque.possede(o["titre"], o["auteurs"], "audio"), bool(depot)
    elif o["est_serie"]:
        eus = bibliotheque.tomes_possedes(noms_de(o), o["genre"])
        o["possede"], o["depose"] = len(eus), len(depot - eus - {None})
        m = manquants(o, eus | depot) if eus or depot or reperer(o) else None
        o["complet"] = m == [] and reperer(o) is not False
        if m and eus:
            o["reste"] = len(m)
        return o
    elif o["serie"] and o["numero"] is not None:
        o["possede"], o["depose"] = o["numero"] in bibliotheque.tomes_possedes(noms_de(o), o["genre"]), o["numero"] in depot
    else:
        o["possede"], o["depose"] = bibliotheque.possede(o["titre"], o["auteurs"], o["genre"]), bool(depot)
    choix = reperer(o)
    o["complet"] = choix if choix is not None else bool(o["possede"] or o["depose"])
    return o
