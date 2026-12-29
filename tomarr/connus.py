"""Les œuvres déjà croisées (rayons, recherches) : de quoi répondre dès les premières lettres, sans interroger personne."""
import json

from . import adultes, base
from .texte import norm

MAXI = 9000
_l = {}


def retenir(l):
    for o in l:
        if o.get("image") and o.get("titre"):
            avant = _l.pop(o["id"], None)
            if avant and len(avant[1]["resume"]) > len(o["resume"]):
                o = {**o, "resume": avant[1]["resume"]}
            _l[o["id"]] = (" " + norm(" ".join([o["titre"], o["serie"] or "", *o["auteurs"], *o["alias"][:6]])), o)
    while len(_l) > MAXI:
        del _l[next(iter(_l))]


def connait(o):
    """Cette œuvre est-elle bien celle qu'un catalogue a donnée sous ce numéro ?"""
    if not (x := _l.get(o.get("id"))):
        return False
    return norm(o.get("serie") or o.get("titre") or "") in {norm(n) for n in (x[1]["titre"], x[1]["serie"], *x[1]["alias"]) if n}


def resume(ident):
    return _l[ident][1]["resume"] if ident in _l else ""


def charger():
    for l in base.sql("SELECT valeur FROM cache WHERE cle>='rayon4 ' AND cle<'rayon4!'"):
        retenir(json.loads(l["valeur"]).get("oeuvres") or [])


def trouver(q, genre="tout", maxi=60):
    ms = norm(q).split()
    if not ms or len(ms[0]) < 2:
        return {}
    x, debut = adultes.ouvert(), " " + " ".join(ms)
    l = [(not t.startswith(debut), len(t), o) for t, o in list(_l.values()) if (genre == "tout" or o["genre"] == genre) and all(" " + m in t for m in ms)]
    l.sort(key=lambda v: v[:2])
    from .sources import _regrouper, numeroter
    r, vus = {}, set()
    nom = lambda o: " " + norm(o["serie"] if o["est_serie"] else o["titre"])
    for o in sorted(_regrouper(numeroter([{**o} for _, _, o in l[:400]]), q, None), key=lambda o: (not nom(o).startswith(debut), len(nom(o)))):
        k = (o["genre"], norm(o["serie"] or o["titre"]))
        if k in vus or not adultes.visible(o, x):
            continue
        vus.add(k)
        r.setdefault(o["genre"], []).append(o)
        if len(vus) >= maxi:
            break
    return r
