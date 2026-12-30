"""Des idées qui changent. Les listes de conseils sont longues et bougent peu : à chaque visite on en montre un autre morceau, les meilleures gardant
plus de chances, et ce qui a déjà été vu attend son tour."""
import hashlib
import math
import random
import time

from . import base

JOUR = 86400
REPOS, ABSENCE = 3 * 3600, 900  # un nouveau tirage au bout de trois heures, et jamais sous les yeux de quelqu'un qui est en train de regarder
MONTREES, OUBLI = 8, 21 * JOUR  # ce que l'on voit sans défiler, et le temps avant de le revoir en tête
_vus = {}


def _hasard(graine, cle):
    return (int(hashlib.md5(f"{graine} {cle}".encode()).hexdigest()[:12], 16) + 1) / (16 ** 12 + 1)


def _ordre(l, cle, graine, vus, large):
    """Tirage au sort sans remise : le premier de la liste a bien plus de chances que le centième. Ce qui a été vu passe après, le plus ancien d'abord."""
    t = time.time()
    def rang(k, x):
        c = cle(x)
        if (q := vus.get(c)) and q > t - OUBLI:
            return 1, q, _hasard(graine, c)
        return 0, -math.log(_hasard(graine, c)) * math.exp(k / large), k
    return [x for _, x in sorted(enumerate(l), key=lambda y: rang(*y))]


def varier(l, raison, large=25):
    """Jamais deux fois de suite la même raison, tant qu'il y en a d'autres."""
    r, derniers, reste = [], [], list(l)
    while reste:
        k = next((k for k, x in enumerate(reste[:large]) if raison(x) not in derniers), 0)
        r.append(x := reste.pop(k))
        derniers = [*derniers, raison(x)][-2:]
    return r


def _nouveau(e, l, cle, genre, raison, large, montrees=MONTREES, seul=""):
    """Ce qui était en tête, au total et dans chaque catégorie, vient d'être vu. `montrees` : jusqu'où la personne a regardé."""
    t, par = time.time(), {}
    devant = varier(_ordre(l, cle, e["graine"], e["vus"], large), raison) if e else []
    vus = {k: q for k, q in (e or {"vus": {}})["vus"].items() if q > t - OUBLI}
    for k, x in enumerate(devant):
        par[genre(x)] = par.get(genre(x), 0) + 1
        if k < (MONTREES if seul else max(MONTREES, montrees)) or par[genre(x)] <= (max(MONTREES, montrees) if genre(x) == seul else MONTREES):
            vus[cle(x)] = t
    return {"graine": random.getrandbits(48), "quand": t, "vus": vus}


def tirer(ou, u, l, cle, genre, raison, autre=0, large=60, seul=""):
    """La liste dans l'ordre du moment. `ou` : quelle rangée. `autre` : la personne demande d'autres idées, après en avoir vu tant, `seul` : dans cette catégorie."""
    c = f"tirage {ou} {u['id'] if u else 0}"
    e, t = base.cache_lire(c), time.time()
    if l and (not e or autre or t - e["quand"] > REPOS and t - _vus.get(c, 0) > ABSENCE):
        e = _nouveau(e, l, cle, genre, raison, large, min(int(autre), 120), seul)
        base.cache_ecrire(c, e, 90 * JOUR)
    _vus[c] = t
    return varier(_ordre(l, cle, e["graine"], e["vus"], large), raison) if e else l
