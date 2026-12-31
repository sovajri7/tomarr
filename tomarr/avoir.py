"""Ce que tu as d'une œuvre : quels tomes, s'il en manque, si tout y est."""
import math
import time

from . import base, bibliotheque, homonymie, sources
from .texte import DESSINES, cle_serie

_memo = {"cle": None, "connues": {}}


def nom_a_part(o):
    """Le nom d'une série quand une autre le porte déjà : « Player (2020) »."""
    q = o.get("annee") or next(iter(o.get("auteurs") or []), None)
    return f"{o['serie']} ({q})" if o.get("serie") and q else None


def noms_de(o):
    l = [o.get("serie") or o.get("titre"), *(o.get("alias") or [])]
    return [n for n in dict.fromkeys([*l, *(sources.RE_ORIGINALE.sub("", n) for n in l if n), nom_a_part(o)]) if n and cle_serie(n)]


def eus(o, genre=None, attendre=False):
    """Les tomes que tu as de cette œuvre-là, et pas d'une autre du même nom."""
    return bibliotheque.tomes_possedes(noms_de(o), genre or o["genre"], attendre, o)


def famille(genre):
    return "audio" if genre == "audio" else "dessin" if genre in DESSINES else "texte"


def _qui(o):
    return {k: o.get(k) for k in ("id", "genre", "auteurs")}


def _connues():
    """Les tomes sortis de chaque série que Tomarr a déjà étudiée : celles de ta bibliothèque, puis celles de tes demandes."""
    from . import demandes
    cle = (bibliotheque._etat["quand"], int(time.time() // 60))
    if _memo["cle"] != cle:
        r = {}
        for cle_, v in base.cache_tout("complet"):
            f = cle_.split(" ", 2)[1]
            if v.get("tomes"):
                for n in [v["nom"], *noms_de(v["oeuvre"])]:
                    r.setdefault((f, cle_serie(n)), []).insert(0, (v["tomes"], v["oeuvre"].get("total") if v["oeuvre"].get("etat") == "Terminée" else None, _qui(v["oeuvre"])))
        jour = time.strftime("%Y-%m-%d")
        for d in demandes.partagees():
            o = d["oeuvre"]
            if d["tomes"] and o["genre"] != "audio":
                t = [x["numero"] for x in d["tomes"] if (x.get("date") or "") <= jour]
                for n in noms_de(o):
                    r.setdefault((famille(o["genre"]), cle_serie(n)), []).insert(0, (t, o.get("total") if o.get("etat") == "Terminée" else None, _qui(o)))
        _memo.update(cle=cle, connues=r)
    return _memo["connues"]


def oublier():
    _memo["cle"] = None


def reperer(o):
    """La décision que tu as prise toi-même sur cette œuvre : True « j'ai tout », False « il m'en manque », ou None."""
    d, qui = base.lire("complets", {}), base.lire("complets_qui", {})
    return next((d[c] for c in cles_choix(o) if c in d and not homonymie.autres(o, qui.get(c) or {}, [c.split(":", 1)[-1]])), None)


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
    connu = next((x for n in noms for x in _connues().get((f, cle_serie(n)), ()) if not homonymie.autres(o, x[2], [n])), None)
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


def visage(o):
    """La couverture du premier tome que tu as : elle a été vérifiée, elle est déjà là, et c'est celle de ta bibliothèque. Un webtoon garde son affiche, un chapitre ne le représente pas."""
    from . import parcourir
    if not o["est_serie"] or o["genre"] not in ("manga", "bd", "comic"):
        return None
    f = bibliotheque.premier(noms_de(o), o["genre"], o)
    return parcourir.image(f) if f and f.get("couv") and not bibliotheque.en_chapitres(o) else None


def marquer(o):
    """Ajoute à une œuvre ce que tu en as : possede, attend (déposé, pas encore rangé), complet, manque."""
    from . import demandes
    depot = demandes.depots(o)
    if o["genre"] == "audio" and not o["est_serie"]:  # le numéro d'un livre audio dans sa série manque souvent : son titre suffit
        o["possede"], o["depose"] = bibliotheque.possede(o["titre"], o["auteurs"], "audio"), bool(depot)
    elif o["est_serie"]:
        a = eus(o)
        o["chapitres"] = bool(a) and bibliotheque.en_chapitres(o)
        o["possede"], o["depose"] = len(a), len(depot - a - {None})
        m = manquants(o, a | depot) if a or depot or reperer(o) else None
        o["complet"] = m == [] and reperer(o) is not False
        if m and a:
            o["reste"] = len(m)
        if a and (v := visage(o)):
            o["image"] = v
        return o
    elif o["serie"] and o["numero"] is not None:
        o["possede"], o["depose"] = o["numero"] in eus(o), o["numero"] in depot
    else:
        o["possede"], o["depose"] = bibliotheque.possede(o["titre"], o["auteurs"], o["genre"]), bool(depot)
    choix = reperer(o)
    o["complet"] = choix if choix is not None else bool(o["possede"] or o["depose"])
    return o
