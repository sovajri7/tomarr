"""Ouvrir un livre ne doit faire attendre personne. Les fiches de ceux que l'on met en avant se préparent d'avance, une par une, quand les catalogues sont au calme."""
import asyncio
import logging
import time

from . import avoir, base, comptes, departements, parcourir, rayons, sources
from .sources import JOUR

journal = logging.getLogger("tomarr")
GARDE = 20 * JOUR  # une réponse de catalogue sert encore trois semaines après son terme : la fiche s'ouvre avec, et se rafraîchit à côté
DEVANT = 18  # combien de chaque liste
PAUSE, REPOS = 12, 1800  # les secondes entre deux fiches, puis entre deux tours quand tout est prêt


async def lire(o, situer, patience):
    """(l'œuvre, ses tomes). Passé ces deux délais, la fiche dit ce qu'elle sait : un catalogue lent ne la retient pas, et sa réponse servira la fois d'après."""
    await asyncio.wait([asyncio.ensure_future(sources.situer(o)), asyncio.ensure_future(sources.resume_entier(o))], timeout=situer)
    return await sources.fiche(await asyncio.to_thread(avoir.situer, o) or o, patience=patience)


def _cle(o):
    return f"ouverte {o['genre']} {o['id']}"


async def _liste(ident, u):
    """Ce que cette personne voit sous cet onglet, ou ce que tout le monde y voit."""
    comptes.courant.set(u)
    try:
        if rayons.RAYONS[ident][1] in ("completer", "frais", "liste", "fonds", "toi"):  # déjà sous la main
            r = await rayons.rayon(ident)
        else:
            r = await asyncio.to_thread(base.cache_lire, rayons._cle(ident, 1)) or {"oeuvres": []}
        return await asyncio.to_thread(lambda: [o for o in parcourir.a_montrer(r["oeuvres"]) if o["genre"] != "audio" and not o.get("libre")][:DEVANT])
    finally:
        comptes.courant.set(None)


async def en_vue():
    """Les livres de l'accueil et de Découvrir : les premiers de chaque liste d'abord. Ceux qui sont venus depuis deux semaines y ont aussi les leurs."""
    gens = [u for u in await asyncio.to_thread(comptes.toutes) if u["actif"] and u["vu"] > time.time() - 14 * JOUR]
    listes = []
    for rang in range(max(map(len, departements.LISTES.values()))):
        for l in departements.LISTES.values():
            if rang < len(l) and (ident := l[rang][0]) in rayons.RAYONS:
                for u in gens if rayons.RAYONS[ident][1] in rayons.A_SOI else [None]:
                    try:
                        listes.append(await _liste(ident, u))
                    except Exception as e:
                        journal.info("liste %s, d'avance : %s", ident, type(e).__name__)
    vus = set()
    return [o for k in range(DEVANT) for l in listes if k < len(l) for o in [l[k]] if not (_cle(o) in vus or vus.add(_cle(o)))]


async def un_tour():
    """Combien de fiches viennent d'être préparées."""
    n = 0
    for o in await en_vue():
        if await asyncio.to_thread(base.cache_lire, _cle(o)):
            continue
        try:
            r, _ = await lire({**sources.oeuvre(), **o}, 60, 120)
            entiere = not r["partiel"] and not r.get("panne")
        except Exception as e:
            journal.info("fiche de %s, d'avance : %s", o["titre"], type(e).__name__)
            entiere = False
        await asyncio.to_thread(base.cache_ecrire, _cle(o), 1, GARDE if entiere else JOUR / 4)
        n += 1
        await asyncio.sleep(PAUSE)
    return n


async def boucle():
    await asyncio.sleep(300)  # au démarrage, les listes d'abord
    while True:
        try:
            await un_tour()
        except Exception as e:
            journal.warning("fiches d'avance : %s", type(e).__name__)
        await asyncio.sleep(REPOS)
