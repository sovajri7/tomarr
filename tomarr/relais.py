"""Toutes les images des catalogues passent par ici : réduites à la taille de l'écran, sans bandes sur les bords, gardées sur le disque, et jamais attendues trop longtemps.
Le navigateur ne parle ainsi qu'à Tomarr : aucun catalogue ne sait qui regarde quoi.
Un catalogue qui traîne ne doit figer personne : on répond vite « pas encore », la recherche continue, et la page redemande un peu plus tard."""
import asyncio
import collections
import contextlib
import hashlib
import hmac
import json
import logging
import os
import re
import secrets
import time
from http.cookiejar import DefaultCookiePolicy
from urllib.parse import quote, unquote, urlsplit

import anyio
import httpx

from . import base, couvertures, flux, logos, reseau
from .sources import IMAGES

DOSSIER = base.CONFIG / "images"
MAXI, MEMOIRE = 1_200_000_000, 60_000_000  # sur le disque, puis sous la main
LARGES = {3: 160, 0: 360, 2: 600, 1: 1000}  # une ligne, l'étagère, une carte, la page du livre
LEGERES = {3: 14_000, 0: 60_000, 2: 140_000, 1: 250_000}
PATIENCE, REPOS = 6, 30  # secondes : ce qu'une page attend, et le silence laissé à un catalogue en panne
SOLIDES = (".mzstatic.com", ".media-amazon.com", ".anilist.co")  # faits pour servir des milliers d'images : on peut leur en demander douze à la fois, six ailleurs
_main, _cours, _rates, _rien, _fortes = {}, {}, {}, {}, {}
_file, _prevues = collections.deque(maxlen=8000), {}
_formes = {"l": None}
_reduire = anyio.CapacityLimiter(6)


class PasEncore(Exception):
    """Le catalogue n'a pas répondu : l'image existe peut-être."""


def permise(u):
    p = urlsplit(u if len(u) < 600 else "")
    return p.hostname if p.scheme == "https" and not p.port and not p.username and ("." + (p.hostname or "")).endswith(IMAGES) else None


def _chemin(u, g):
    c = hashlib.sha256(f"{u} {LARGES[g]}".encode()).hexdigest()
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


_ecrit = [0]


def _garder(u, g, b):
    p = _chemin(u, g)
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        x = p.with_name(f"{p.name}.{secrets.token_hex(4)}")
        x.write_bytes(b)
        x.replace(p)
        _ecrit[0] += len(b)
        if _ecrit[0] > 100_000_000:  # sans attendre le ménage du jour
            _ecrit[0] = 0
            menage()
    except OSError as e:  # disque plein : l'image se montre quand même
        logging.getLogger("tomarr").warning("couverture non gardée : %s", type(e).__name__)


def menage():
    """Au-delà de la place prévue, les plus anciennes s'en vont."""
    l = []
    for d in (os.scandir(DOSSIER) if DOSSIER.is_dir() else ()):
        for e in os.scandir(d.path) if d.is_dir() else ():
            with contextlib.suppress(OSError):  # une autre tâche vient de la remplacer
                l.append((e.stat().st_mtime, e.stat().st_size, e.path))
    trop = sum(x[1] for x in l) - MAXI
    for _, n, p in sorted(l):
        if trop <= 0:
            break
        with contextlib.suppress(OSError):
            os.unlink(p)
        trop -= n


def _entetes(h):
    if h.endswith(".pstatic.net"):
        return {"User-Agent": "Tomarr/1.0", "Referer": "https://www.webtoons.com/"}
    return {"User-Agent": "Tomarr/1.0"} if ("." + h).endswith((".mangadex.org", ".peppercarrot.com", ".framabook.org")) else logos.NAVIGATEUR


# ---------- la forme : une œuvre dont l'image manque ou est couchée ne tient pas sa place dans une rangée ----------
def _cle(u):
    return hashlib.sha1(u.encode()).hexdigest()[:20]


FORMES = 60_000


def _connues():
    if _formes["l"] is None:
        _formes["l"] = {x["cle"]: x["forme"] for x in base.sql("SELECT cle, forme FROM formes")}
    return _formes["l"]


def _retenir_forme(u, f):
    l, k = _connues(), _cle(u)
    if l.get(k) != (f := round(f, 3)):
        if len(l) >= FORMES:  # une sur cinq s'en va : une forme se remesure d'un coup d'œil
            base.executer("DELETE FROM formes WHERE cle IN (SELECT cle FROM formes LIMIT ?)", FORMES // 5)
            _formes["l"] = None
            l = _connues()
        l[k] = f
        base.executer("INSERT INTO formes VALUES(?,?) ON CONFLICT(cle) DO UPDATE SET forme=excluded.forme", k, f)


def _mesurer(u, b):
    l, haut = couvertures.dimensions(b) if b else (0, 0)
    _retenir_forme(u, 0 if not l or couvertures.objet(b) else -haut / l if couvertures.planche(b) else haut / l)


def forme(u):
    """La hauteur pour une largeur de un, 0 quand le catalogue n'a rien de montrable, None tant qu'on ne l'a pas vue. Négative : du noir sur du blanc, comme une page de l'histoire."""
    return _connues().get(_cle(u)) if u else 0


def presentable(o):
    """De quoi tenir sa place dans une rangée : une image, debout. Tant qu'on ne l'a pas vue, on lui fait confiance. La recherche, elle, montre tout."""
    f = forme(o.get("image"))
    if f is not None and f < 0:  # un roman ou une BD de Tardi en noir et blanc, c'est sa couverture ; un manga, c'est que le libraire montre une page
        f = 0 if o.get("genre") == "manga" and o.get("source") != "AniList" else -f
    return f is None or f >= (.8 if o.get("genre") == "audio" else 1.12)


# ---------- une image d'ailleurs, que Tomarr a lui-même proposée ----------
def _signature(u):
    return base.sceau(u)


def adresse(u):
    """L'adresse que la page peut montrer. Chez un site inconnu, elle porte notre signature : personne ne fait aller Tomarr où il veut."""
    if not isinstance(u, str) or not u.startswith("https://") or len(u) > 1500:
        return None
    return u if permise(u) else f"/api/image?u={quote(u, safe='')}&s={_signature(u)}"


def signee(u, s):
    return bool(s) and hmac.compare_digest(_signature(u), s)


def notre(a):
    """Cette adresse est-elle de celles que Tomarr donne lui-même ?"""
    if not (m := re.fullmatch(r"/api/image\?u=([\w%.~+!'()*-]+)(?:&s=([0-9a-f]{32}))?", a)):
        return False
    u = unquote(m[1])
    return u.startswith("https://") and (permise(u) or signee(u, m[2]))


def _source(u, g):
    """La taille à demander : la plus grande quand il le faut, jamais la vignette."""
    if ".mzstatic.com/" in u:
        return re.sub(r"/\d+x\d+bb(?:\.\w+)?$", "/1200x1800bb.jpg" if g == 1 else "/600x900bb.jpg", u)
    return re.sub(r"(anilist\.co/.*/cover)/(?:medium|small)/", r"\1/large/", u)


async def _ailleurs(u):
    """Chez un site quelconque : jamais dans le réseau de la maison, même après une redirection."""
    from urllib.parse import urljoin
    async with reseau.Client(timeout=httpx.Timeout(12, connect=5)) as c:
        for _ in range(4):
            if not await flux.permis(flux.AILLEURS, u):
                return b""
            async with c.stream("GET", u, headers=couvertures.entetes(u)) as r:
                if r.is_redirect:
                    u = urljoin(u, r.headers["location"])
                    continue
                b = b""
                async for x in r.aiter_bytes() if r.status_code == 200 else logos._rien():
                    b += x
                    if len(b) > 12_000_000:
                        return b""
                return b if logos.nature(b) in ("image/jpeg", "image/png", "image/webp", "image/gif") else b""
    return b""


_liaison = {"boucle": None, "client": None}


def _client():
    """Une liaison ouverte sert à toutes les images d'un catalogue : en rouvrir une à chaque fois prenait plus de temps que l'image elle-même."""
    b = asyncio.get_running_loop()
    if _liaison["boucle"] is not b or _liaison["client"].is_closed:
        c = reseau.Client(timeout=httpx.Timeout(9, connect=4), limits=httpx.Limits(max_connections=80, max_keepalive_connections=40, keepalive_expiry=180))
        c.cookies.jar.set_policy(DefaultCookiePolicy(allowed_domains=()))  # aucun catalogue ne nous suit d'une image à l'autre
        _liaison.update(boucle=b, client=c)
    return _liaison["client"]


async def chercher(u):
    """L'image telle que le catalogue la donne, b"" s'il n'en a pas. `PasEncore` quand il ne répond pas, deux fois de suite."""
    h = permise(u)
    if not h:
        try:
            return await _ailleurs(u)
        except (httpx.HTTPError, httpx.InvalidURL, ValueError) as e:
            raise PasEncore from e
    c, repos = _client(), .5
    for k in range(3):
        try:
            async with c.stream("GET", u, headers=_entetes(h)) as r:
                b = b""
                async for x in r.aiter_bytes() if r.status_code == 200 else logos._rien():
                    b += x
                    if len(b) > 4_000_000:
                        break
            if logos.nature(b):
                return b
            if r.status_code < 500 and r.status_code != 429:
                return b""
        except (httpx.RemoteProtocolError, httpx.ReadError, httpx.WriteError):  # une liaison gardée que le catalogue venait de refermer : on en reprend une neuve, tout de suite
            if not k:
                continue
        except (httpx.HTTPError, httpx.InvalidURL, ValueError):
            pass
        if not repos:
            break
        await asyncio.sleep(repos)
        repos = 0
    raise PasEncore


async def _rapporter(u, g, h):
    async with _fortes.setdefault(h, asyncio.Semaphore(12 if h.endswith(SOLIDES) else 6)):
        try:
            b = await chercher(_source(u, g))
        except PasEncore:
            _rates[h] = [t for t in _rates.get(h, []) if time.time() - t < 60] + [time.time()]
            raise
    _rates.pop(h, None)
    l, haut = await asyncio.to_thread(couvertures.dimensions, b)
    if l < 60 or (l, haut) == (154, 173) and "epagine" in h:  # un point vide, un livre ouvert dessiné : leur façon de dire qu'ils n'ont rien
        b = b""
    if permise(u):
        await asyncio.to_thread(_mesurer, u, b)
    if not b:
        _rien[u] = time.time()
        while len(_rien) > 2000:
            _rien.pop(next(iter(_rien)))
        return None
    r = None
    for k in dict.fromkeys((g, *((0, 3) if g in (0, 3) else ()))):  # la petite vient avec la moyenne : le catalogue n'est dérangé qu'une fois
        x = await anyio.to_thread.run_sync(couvertures.reduire, b, LARGES[k], LEGERES[k], 74 if k in (0, 3) else 80, limiter=_reduire)
        await asyncio.to_thread(_garder, u, k, x)
        r = r or _retenir((u, k), (logos.nature(x), x))
    return r


async def prendre(u, g=0, patience=PATIENCE, signe=False):
    """(type, contenu), ou None quand il n'y a rien. Deux personnes devant le même mur ne font qu'une demande. `signe` : l'adresse vient de nous, le site peut être inconnu."""
    g, h = int(g) if int(g) in LARGES else 0, permise(u) or (urlsplit(u).hostname if signe else None)
    if not h or time.time() - _rien.get(u, 0) < 3600:
        return None
    if r := _main.get((u, g)):
        return r
    if r := await asyncio.to_thread(_relire, u, g):
        if forme(u) is None and permise(u):  # déjà sur le disque, jamais regardée
            await asyncio.to_thread(_mesurer, u, r[1])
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


def prevoir(urls, devant=False):
    """Des images que l'on va sûrement regarder : Tomarr les prend d'avance. `devant` : quelqu'un vient d'ouvrir la page. Peut s'appeler de partout."""
    t = time.time()
    for u in reversed(list(urls)) if devant else urls:
        if u and u.startswith("https://") and t - _prevues.get(u, 0) > 86400 and permise(u):
            _prevues[u] = t
            (_file.appendleft if devant else _file.append)(u)
    while len(_prevues) > 20000:
        _prevues.pop(next(iter(_prevues)), None)


async def _avancer():
    """Sans se presser : qui regarde une page passe devant."""
    while True:
        try:
            u = _file.popleft()
        except IndexError:
            await asyncio.sleep(3)
            continue
        if (u, 0) in _main or await asyncio.to_thread(_chemin(u, 0).exists) and forme(u) is not None:
            continue
        try:
            await prendre(u, 0, patience=20)
        except PasEncore:
            _prevues.pop(u, None)  # il est en panne : on y reviendra
        await asyncio.sleep(3 if "openlibrary" in u else .02 if permise(u).endswith(SOLIDES) else .25)


def _du_jour():
    """Le début de chaque rangée déjà prête, puis tous les tomes des séries demandées."""
    r = []
    for _, x in base.cache_tout("rayon4"):
        r += [o.get("image") for o in (x.get("oeuvres") or [])[:24]]
    return r + [t.get("image") for d in base.sql("SELECT tomes FROM demandes ORDER BY id DESC") for t in json.loads(d["tomes"] or "[]")]


async def boucle():
    await asyncio.sleep(30)
    prevoir(await asyncio.to_thread(_du_jour))
    ouvriers = [asyncio.create_task(_avancer()) for _ in range(4)]
    try:
        while True:
            await asyncio.sleep(600)
            await asyncio.to_thread(menage)
            await asyncio.sleep(6 * 3600)
    finally:
        for t in ouvriers:
            t.cancel()
