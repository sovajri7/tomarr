"""Deux œuvres portent le même nom : est-ce la même ? Il existe deux webtoons « Player », trois mangas « Eden », et « Wind Breaker » est un manga et un webtoon.
L'auteur départage, sauf pour les webtoons : un sur trois signe autrement d'un site à l'autre. Là, on attend de savoir que le nom sert deux fois."""
import re

from . import base
from .texte import DESSINES, _plume, cle_serie, memes_plumes, norm

RE_BANDE, RE_MANGA, RE_BD = re.compile(r"webtoon"), re.compile(r"manga|manhwa|manhua"), re.compile(r"\bbds?\b|bandes? dessinee|comics?")
CATALOGUES = ("anilist", "mangadex", "webtoon")  # un même catalogue ne donne pas deux fiches à une œuvre
MAXI = 2000


def _sorte(o):
    """bande, manga, bd, livre ou audio. Un livre de la bibliothèque se reconnaît à son rayon, et peut rester inconnu."""
    g = o.get("genre")
    if not g:
        l = norm(o.get("lieu") or "")
        return "bande" if RE_BANDE.search(l) else "manga" if RE_MANGA.search(l) else "bd" if RE_BD.search(l) else None
    return {"webtoon": "bande", "comic": "bd"}.get(g, g)


def _communs(a, b):
    x = set().union(*map(_plume, a or ()))
    return len(x & set().union(*map(_plume, b or ())))


def apprendre(l):
    """Un catalogue vient de répondre : s'il connaît deux œuvres du même nom, on le retient."""
    par = {}
    for o in l:
        if o.get("est_serie") and o["genre"] in DESSINES and o.get("auteurs") and str(o.get("id") or "").split(":")[0] in CATALOGUES and (c := cle_serie(o["serie"] or o["titre"])):
            par.setdefault((c, o["id"].split(":")[0]), []).append(o)
    neufs = {}
    for (c, _), memes in par.items():
        if any(a["id"] != b["id"] and not memes_plumes(a["auteurs"], b["auteurs"]) for a in memes for b in memes):
            neufs.setdefault(c, []).extend(memes)
    if not neufs:
        return
    d = base.lire("partages", {})
    avant = repr(d)
    for c, memes in neufs.items():
        la = d.setdefault(c, [])
        for o in memes:
            if all(o["id"] not in x["ids"] for x in la):
                x = max(la, key=lambda x: _communs(x["auteurs"], o["auteurs"]), default=None)
                if x and _communs(x["auteurs"], o["auteurs"]) > 1:
                    x["ids"], x["auteurs"] = [*x["ids"], o["id"]], list(dict.fromkeys([*x["auteurs"], *o["auteurs"]]))[:8]
                else:
                    la.append({"ids": [o["id"]], "auteurs": o["auteurs"][:4]})
    if repr(d) != avant:
        base.ecrire("partages", dict(list(d.items())[-MAXI:]))


def partage(nom):
    """Ce nom est-il porté par plusieurs œuvres connues ?"""
    return cle_serie(nom) in base.lire("partages", {})


def _laquelle(o, l):
    """Le rang de l'œuvre dans la liste de celles qui portent ce nom, ou None."""
    for k, x in enumerate(l):
        if o.get("id") and o["id"] in x["ids"]:
            return k
    k = max(range(len(l)), key=lambda k: _communs(l[k]["auteurs"], o.get("auteurs")))
    return k if _communs(l[k]["auteurs"], o.get("auteurs")) else None


def autres(a, b, noms=(), avec=None):
    """Vrai quand ces deux œuvres du même nom n'en sont pas une seule. Dans le doute, c'est la même. `avec` : {auteur: ceux qui signent avec lui}."""
    if all(str(x.get("id") or "").startswith("anilist:") for x in (a, b)):  # « SAO » est le petit nom de dix séries, que ce catalogue distingue
        return a["id"] != b["id"]
    if a.get("id") and a["id"] == b.get("id") or not a.get("auteurs") or not b.get("auteurs"):
        return False
    la = base.lire("partages", {})
    l = next((la[c] for c in map(cle_serie, noms) if c in la), None) if la else None
    if l and (x := _laquelle(a, l)) is not None and (y := _laquelle(b, l)) is not None:
        return x != y
    if memes_plumes(a["auteurs"], b["auteurs"]):
        return False
    x, y = _sorte(a), _sorte(b)
    if not l and ("bande" in (x, y) or x == y == "bd" or None in (x, y)):
        return False
    cercle = set(a["auteurs"]).union(*((avec or {}).get(norm(n), ()) for n in a["auteurs"]))
    return not memes_plumes(cercle, b["auteurs"])
