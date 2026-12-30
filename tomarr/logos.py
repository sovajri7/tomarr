"""Le petit logo de chaque site, pris sur le site lui-même et gardé un mois."""
import asyncio
import base64
import re
from urllib.parse import urljoin, urlsplit

import httpx

from . import base, flux, indexeurs
from .sources import IMAGES, JOUR

NAVIGATEUR = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0 Safari/537.36", "Accept-Language": "fr,en;q=0.7"}
MAXI = 300_000


def nature(b):
    """Seules de vraies images passent ; pas de SVG, qui peut contenir du code."""
    for debut, t in ((b"\x89PNG", "image/png"), (b"\xff\xd8\xff", "image/jpeg"), (b"GIF8", "image/gif"), (b"\x00\x00\x01\x00", "image/x-icon")):
        if b.startswith(debut):
            return t
    return "image/webp" if b[:4] == b"RIFF" and b[8:12] == b"WEBP" else None


async def _lire(c, url, maxi=MAXI):
    try:
        async with c.stream("GET", url) as r:
            if r.status_code != 200:
                return b""
            b = b""
            async for x in r.aiter_bytes():
                b += x
                if len(b) > maxi:
                    break
            return b
    except (httpx.HTTPError, httpx.InvalidURL, ValueError):
        return b""


async def _suivre(c, source, url):
    """Lit une page en suivant ses renvois un par un : aucun ne doit nous envoyer vers une machine de la maison."""
    try:
        for _ in range(4):
            if not await flux.permis(source, url, True):
                return b""
            async with c.stream("GET", url) as r:
                if r.is_redirect:
                    url = urljoin(url, r.headers["location"])
                    continue
                b = b""
                async for x in r.aiter_bytes() if r.status_code == 200 else _rien():
                    b += x
                    if len(b) > MAXI:
                        break
                return b
    except (httpx.HTTPError, httpx.InvalidURL, ValueError, KeyError):
        pass
    return b""


async def _rien():
    return
    yield


CATALOGUES = IMAGES


async def relayer(u):
    """(type, contenu) d'une couverture de catalogue, ou None. Deux essais : ce sont des pannes d'un instant."""
    p = urlsplit(u if len(u) < 600 else "")
    if p.scheme != "https" or p.port or p.username or not ("." + (p.hostname or "")).endswith(CATALOGUES):
        return None
    async with httpx.AsyncClient(timeout=12, headers={"User-Agent": "Tomarr/1.0", "Referer": "https://www.webtoons.com/"} if ("." + p.hostname).endswith(".pstatic.net") else {"User-Agent": "Tomarr/1.0"} if ("." + p.hostname).endswith((".mangadex.org", ".peppercarrot.com", ".framabook.org")) else NAVIGATEUR) as c:
        for k in range(2):
            b = await _lire(c, u, 4_000_000)
            if t := nature(b):
                return t, b
            await asyncio.sleep(0.6)
    return None


async def logo(source, site):
    """(type, contenu) ou None."""
    cle = f"logo {source} {site}"
    v = base.cache_lire(cle)
    if v is None:
        s = {"url": (base.lire(source) or {}).get("url") or ""} if source in ("qbit", "grimmory") else next((s for s in base.lire("indexeurs") if s["id"] == source), None)
        i = None if not s else {"lien": s["url"]} if site == "_" else next((i for i in await indexeurs.lister(s) if i["id"] == site), None)
        v = {"type": None, "image": ""}
        if i and re.match(r"https?://", i.get("lien") or ""):
            async with httpx.AsyncClient(timeout=8, headers=NAVIGATEUR) as c:
                b = await _suivre(c, s, urljoin(i["lien"], "/favicon.ico"))
                if not nature(b):
                    page = (await _suivre(c, s, i["lien"])).decode("utf-8", "replace")
                    liens = [m[0] for m in re.finditer(r"<link\b[^>]*>", page, re.I) if re.search(r"rel\s*=\s*[\"']?[^\"'>]*icon", m[0], re.I)]
                    liens = [m[1] for x in liens if (m := re.search(r"href\s*=\s*[\"']?([^\"'\s>]+)", x, re.I)) and ".svg" not in m[1]]
                    for x in liens[:3]:
                        if nature(b := await _suivre(c, s, urljoin(i["lien"], x))):
                            break
            if t := nature(b):
                v = {"type": t, "image": base64.b64encode(b).decode()}
        base.cache_ecrire(cle, v, (30 if v["type"] else 2) * JOUR)
    return (v["type"], base64.b64decode(v["image"])) if v["type"] else None
