"""La version française d'un manga ou d'un webtoon : le nom qu'il porte ici et la couverture de son premier tome. AniList les donne en anglais, avec l'image
japonaise ; un libraire d'ici ne les reconnaîtrait pas. Cherché une fois par série, sans se presser : la librairie d'Apple d'abord, le dépôt légal ensuite."""
import asyncio
import collections
import logging

import httpx

from . import avoir, base, couvertures, fonds, regles, relais, sources
from .sources import JOUR
from .texte import DESSINES, cle_serie, parlants

journal = logging.getLogger("tomarr")
TROUVE, RIEN = 120 * JOUR, 40 * JOUR
_file, _reveil = collections.OrderedDict(), None


def connue(o):
    """{"nom", "image"}, {} quand on a cherché pour rien, None quand on n'a pas encore cherché."""
    return base.cache_lire("vf " + o["id"]) if (o.get("id") or "").startswith("anilist:") else {}


def habiller(l):
    """Rend à chaque série son nom et sa couverture d'ici. Les autres noms restent : c'est par eux qu'on la retrouve partout ailleurs."""
    if regles.maison() != "fr":
        return l
    r = []
    for o in l:
        v = connue(o) if o["genre"] in ("manga", "webtoon") and o["source"] == "AniList" else None
        if v:
            nom = v.get("nom") or o["serie"]
            if nom != o["serie"]:
                o = {**o, "serie": nom, "titre": nom, "alias": list(dict.fromkeys([o["serie"], *o["alias"]]))}
            if v.get("image"):
                o = {**o, "image": v["image"]}
        r.append(o)
    return r


def _du_nom(noms, nom):
    """La BnF écrit « Demon slayer » : on garde l'écriture de la série quand c'est le même nom."""
    return next((n for n in noms if cle_serie(n) == cle_serie(nom)), nom[:1].upper() + nom[1:])


def _tome(l):
    """Le premier tome qui a une couverture, dans son édition courante : c'est lui qui représente la série."""
    return min((x for x in l if x["image"]), key=lambda x: (x["numero"] > 2, bool(sources.RE_HABILLEE.search(x["titre"] or "")), x["numero"]), default=None)


def _belle(u):
    """Une vraie couverture : droite, assez grande, et pas une page du livre."""
    try:
        b = couvertures.prendre(couvertures.taille(u, True))
    except Exception:
        return False
    if not b:
        return False
    large, haut = couvertures.dimensions(b)
    return large >= 280 and 1.25 <= haut / large <= 1.75 and not couvertures.planche(b) and not couvertures.objet(b)


async def chercher(o):
    """Le nom et la couverture d'ici, ou {}."""
    noms = avoir.noms_de(o)
    cles = {cle_serie(n) for n in noms}
    bon = lambda x: x["genre"] in DESSINES and x["langue"] == "fr" and x["serie"] and x["numero"] is not None and cle_serie(x["serie"]) in cles and (not o["auteurs"] or sources._memes_auteurs(x, o) or sources._pseudonyme([x], o) or len(parlants(x["serie"])) > 2)  # « Dead Life », la BD, n'est pas « Deadlife », le webtoon
    from . import voisins
    l = await asyncio.to_thread(lambda: [x for x in voisins._au_fonds(noms, (), ("manga", "webtoon", "bd")) if bon(x)])
    for n in noms[:2] if not l else ():
        await sources.calme()
        brut = await sources.apple(n[:100], limite=60)
        await asyncio.to_thread(fonds.retenir, brut)
        if l := await asyncio.to_thread(lambda: [x for x in brut if bon(x)]):
            break
    if (t := _tome(l)) and t["numero"] <= 2 and await asyncio.to_thread(_belle, t["image"]):
        return {"nom": _du_nom([t["serie"], *noms], t["serie"]), "image": t["image"]}
    nom = t["serie"] if t else None
    # pas de version numérique, ou une couverture qui ne va pas : le livre papier est au dépôt légal, et son ISBN mène à l'image de l'éditeur
    await asyncio.sleep(3)
    bn = await sources.tomes_serie(noms[:4], o["auteurs"], 30 * JOUR, o.get("total"), True, qui=o)
    nom = nom or next((_du_nom(noms, f["serie"]) for f in bn.values() if f.get("serie")), None)
    for n in sorted(bn)[:3]:
        for u in sources.images_isbn(bn[n].get("isbn13")) if bn[n].get("isbn13") else ():
            if await asyncio.to_thread(_belle, u):
                return {"nom": nom, "image": u}
    return {"nom": nom} if nom else {}


def prevoir(l, devant=False):
    """Ces séries vont se montrer : leur édition française se cherche en arrière-plan, les plus en vue d'abord."""
    if regles.maison() != "fr":
        return
    for o in l:
        if o["genre"] in ("manga", "webtoon") and o["source"] == "AniList" and o["id"] not in _file and connue(o) is None:
            _file[o["id"]] = o
            if devant:
                _file.move_to_end(o["id"], last=False)
    while len(_file) > 1500:
        _file.popitem()


async def boucle():
    """Une série toutes les quelques secondes, et seulement quand personne n'attend les catalogues."""
    await asyncio.sleep(45)
    while True:
        if not _file:
            await asyncio.sleep(20)
            continue
        _, o = _file.popitem(last=False)
        if connue(o) is not None:
            continue
        try:
            v = await chercher(o)
            await asyncio.to_thread(base.cache_ecrire, "vf " + o["id"], v, TROUVE if v.get("image") else RIEN)
            if v.get("image"):
                relais.prevoir([v["image"]])
        except (httpx.HTTPError, KeyError, ValueError) as e:
            journal.info("version française de %s : %s", o["titre"], type(e).__name__)
            await asyncio.sleep(60)
        except Exception:
            journal.exception("version française")
        await asyncio.sleep(4)
