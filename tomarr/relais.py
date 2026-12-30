"""Les couvertures des catalogues que Tomarr va chercher lui-même : réduites, gardées sur le disque, et jamais attendues trop longtemps.
Un catalogue qui traîne ne doit figer personne : on répond vite « pas encore », la recherche continue, et la page redemande un peu plus tard."""
import asyncio
import hashlib
import logging
import os
import re
import time
from urllib.parse import urlsplit

import anyio
import httpx

from . import base, couvertures, flux, logos
from .sources import IMAGES

DOSSIER = base.CONFIG / "images"
MAXI, MEMOIRE = 400_000_000, 40_000_000  # sur le disque, puis sous la main
PATIENCE, REPOS = 6, 30  # secondes : ce qu'une page attend, et le silence laissé à un catalogue en panne
_main, _cours, _rates, _rien, _fortes = {}, {}, {}, {}, {}
_reduire = anyio.CapacityLimiter(6)


class PasEncore(Exception):
    """Le catalogue n'a pas répondu : l'image existe peut-être."""


def permise(u):
    p = urlsplit(u if len(u) < 600 else "")
    return p.hostname if p.scheme == "https" and not p.port and not p.username and ("." + (p.hostname or "")).endswith(IMAGES) else None


def _chemin(u, g):
    c = hashlib.sha256(f"{u} {g}".encode()).hexdigest()
    return DOSSIER / c[:2] / c


def _retenir(cle, r):
    _main[cle] = r
    while sum(len(x[1]) for x in _main.values()) > MEMOIRE:
        _main.pop(next(iter(_main)), None)
    return r


def _relire(u, g):
    try:
        b = _chemin(u, g).read_bytes()
    except OSError:
        return None
    return (t, b) if (t := logos.nature(b)) else None


def _garder(u, g, b):
    p = _chemin(u, g)
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        x = p.with_name(p.name + ".neuf")
        x.write_bytes(b)
        x.replace(p)
    except OSError as e:  # disque plein : l'image se montre quand même
        logging.getLogger("tomarr").warning("couverture non gardée : %s", type(e).__name__)


def menage():
    """Au-delà de la place prévue, les plus anciennes s'en vont."""
    l = sorted((e.stat().st_mtime, e.stat().st_size, e.path) for d in (os.scandir(DOSSIER) if DOSSIER.is_dir() else ()) if d.is_dir() for e in os.scandir(d.path))
    trop = sum(x[1] for x in l) - MAXI
    for _, n, p in l:
        if trop <= 0:
            break
        os.unlink(p)
        trop -= n


def _entetes(h):
    if h.endswith(".pstatic.net"):
        return {"User-Agent": "Tomarr/1.0", "Referer": "https://www.webtoons.com/"}
    return {"User-Agent": "Tomarr/1.0"} if ("." + h).endswith((".mangadex.org", ".peppercarrot.com", ".framabook.org")) else logos.NAVIGATEUR


async def chercher(u):
    """L'image telle que le catalogue la donne, b"" s'il n'en a pas. `PasEncore` quand il ne répond pas, deux fois de suite."""
    h = permise(u)
    if not h:
        return b""
    async with httpx.AsyncClient(timeout=httpx.Timeout(9, connect=4), headers=_entetes(h), transport=flux.Transport()) as c:
        for k in range(2):
            try:
                async with c.stream("GET", u) as r:
                    b = b""
                    async for x in r.aiter_bytes() if r.status_code == 200 else logos._rien():
                        b += x
                        if len(b) > 4_000_000:
                            break
                if logos.nature(b):
                    return b
                if r.status_code < 500 and r.status_code != 429:
                    return b""
            except (httpx.HTTPError, httpx.InvalidURL, ValueError):
                pass
            if not k:
                await asyncio.sleep(.5)
    raise PasEncore


async def _rapporter(u, g, h):
    async with _fortes.setdefault(h, asyncio.Semaphore(6)):  # jamais plus de six à la fois chez le même
        try:
            b = await chercher(u)
        except PasEncore:
            _rates[h] = [t for t in _rates.get(h, []) if time.time() - t < 60] + [time.time()]
            raise
    _rates.pop(h, None)
    if not b:
        _rien[u] = time.time()
        while len(_rien) > 2000:
            _rien.pop(next(iter(_rien)))
        return None
    b = await anyio.to_thread.run_sync(couvertures.reduire, b, 1000 if g else 450, 250_000 if g else 60_000, limiter=_reduire)
    await asyncio.to_thread(_garder, u, g, b)
    return _retenir((u, g), (logos.nature(b), b))


async def prendre(u, g=False, patience=PATIENCE):
    """(type, contenu), ou None quand il n'y a rien. Deux personnes devant le même mur ne font qu'une demande."""
    g, h = bool(g), permise(u)
    if not h or time.time() - _rien.get(u, 0) < 3600:
        return None
    if r := _main.get((u, g)):
        return r
    if r := await asyncio.to_thread(_relire, u, g):
        return _retenir((u, g), r)
    t = _cours.get((u, g))
    if not t:
        l = _rates.get(h, [])
        if len(l) >= 3 and time.time() - l[-1] < REPOS:
            raise PasEncore
        t = _cours[u, g] = asyncio.create_task(_rapporter(u, g, h))
        t.add_done_callback(lambda x: (_cours.pop((u, g), None), x.cancelled() or x.exception()))
    try:
        return await asyncio.wait_for(asyncio.shield(t), patience)
    except TimeoutError:
        raise PasEncore from None


def a_relayer(u):
    """Celles que la page demande toujours à Tomarr : la même règle que `vignette`, dans outils.js."""
    return bool(u) and (".pstatic.net/" in u or "epagine.fr/" in u or re.search(r"anilist\.co/.*\.png$", u) is not None)


async def preparer(urls, combien=160):
    """Les couvertures des prochains conseils, prises d'avance et sans se presser : « Autre chose » les trouve prêtes."""
    for u in [u for u in dict.fromkeys(urls) if a_relayer(u)][:combien]:
        if (u, False) in _main or _chemin(u, False).exists():
            continue
        try:
            await prendre(u, patience=20)
        except PasEncore:
            return  # il est en panne : on n'insiste pas
        await asyncio.sleep(.15)


async def boucle():
    while True:
        await asyncio.sleep(600)
        await asyncio.to_thread(menage)
        await asyncio.sleep(6 * 3600)
