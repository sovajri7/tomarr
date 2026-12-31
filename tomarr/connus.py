"""Les œuvres déjà croisées (rayons, recherches) : de quoi répondre dès les premières lettres, sans interroger personne."""

from . import adultes, base
from .texte import norm

MAXI = 9000
_l, _champs = {}, []


def retenir(l):
    """N'y entre que ce qu'un catalogue dit d'une œuvre. Tout le monde s'en sert : la raison d'un conseil ou le cœur de quelqu'un n'a rien à y faire."""
    if not _champs:
        from .sources import oeuvre
        _champs.extend([*oeuvre(), "rayon", "gratuit"])
    for o in l:
        if o.get("image") and o.get("titre"):
            avant, o = _l.pop(o["id"], None), {k: o[k] for k in _champs if k in o}
            if avant and len(avant[1]["resume"]) > len(o["resume"]):
                o["resume"] = avant[1]["resume"]
            _l[o["id"]] = (" " + norm(" ".join([o["titre"], o["serie"] or "", *o["auteurs"], *o["alias"][:6]])), o)
    while len(_l) > MAXI:
        del _l[next(iter(_l))]


def connait(o):
    """Cette œuvre est-elle, mot pour mot, celle qu'un catalogue a donnée sous ce numéro ? Un nom ou un auteur glissé en route, et ce n'est plus elle."""
    def noms(y):
        return {norm(n) for n in (y.get("titre"), y.get("serie"), *(y.get("alias") or [])[:40]) if n}

    def gens(y):
        return {norm(a) for a in (y.get("auteurs") or [])[:40]}
    x = _l.get(o.get("id"))
    return bool(x) and noms(o) == noms(x[1]) and gens(o) == gens(x[1])


def resume(ident):
    return _l[ident][1]["resume"] if ident in _l else ""


def charger():
    for _, r in base.cache_tout("rayon4", True):
        retenir(r.get("oeuvres") or [])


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
