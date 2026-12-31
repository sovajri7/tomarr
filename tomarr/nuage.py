"""FlareSolverr, si tu en fais tourner un : un vrai navigateur, chez toi, qui passe la vérification de Cloudflare à la place de Tomarr.
Facultatif. Sans lui, un site protégé reste fermé, et Tomarr le dit."""
import asyncio
import re
import time

import httpx

from . import base

DUREE = 1500  # un laissez-passer de Cloudflare tient une demi-heure
_passes = {}  # domaine -> {"quand", "cookies", "navigateur", "refus"}
_verrou = asyncio.Lock()  # une page à la fois : c'est un navigateur entier qui travaille
_repos = None
RE_DEFI = re.compile(r"just a moment|cf-chl|challenge-platform|checking your browser|enable javascript and cookies", re.I)


class Panne(ValueError):
    """Le message est fait pour être lu tel quel."""


def adresse():
    return (base.lire("flaresolverr") or {}).get("url") or ""


def pour(src):
    """Un vrai navigateur, posé dans la maison, va seulement chez les sites que l'admin a ajoutés, ou là où il l'envoie lui-même."""
    return bool(adresse()) and not src.get("sans_navigateur")


def protege(r, b):
    """Cette réponse vient-elle de la vérification de Cloudflare, et pas d'un simple refus ?"""
    return r.headers.get("cf-mitigated") == "challenge" or r.headers.get("server", "").lower() == "cloudflare" and (r.status_code in (403, 429, 503) or bool(RE_DEFI.search(b[:40000].decode("utf-8", "replace"))))


def _pour(url):
    h = "." + (httpx.URL(url).host or "")
    return next((p for d, p in _passes.items() if h.endswith("." + d.lstrip(".")) and p["quand"] > time.time() - DUREE), None)


def entetes(url):
    """Ce que Cloudflare a donné au navigateur, à montrer aux pages suivantes du même site."""
    p = _pour(url)
    return {"User-Agent": p["navigateur"], "Cookie": "; ".join(f"{k}={v}" for k, v in p["cookies"].items())} if p and p["cookies"] else {}


def inutile(url):
    """Le laissez-passer de ce site ne sert pas ici : FlareSolverr tourne sans doute sur une autre connexion. Autant lui demander chaque page."""
    p = _pour(url)
    return bool(p) and p["refus"] > 0


async def lire(client, url, src=None):
    """La page telle que le navigateur la voit une fois passé : (contenu, adresse, type)."""
    global _repos
    if (src or {}).get("sans_navigateur"):
        raise Panne("ce site est protégé par Cloudflare, seul un admin peut le lire avec Tomarr" if adresse() else "ce site est protégé par Cloudflare")
    if not adresse():
        raise Panne("ce site est protégé par Cloudflare. Indique l'adresse de ton FlareSolverr dans Réglages, Connexions")
    if p := _pour(url):
        p["refus"] += 1
    async with _verrou:
        try:
            r = await client.post(adresse() + "/v1", json={"cmd": "request.get", "url": url, "maxTimeout": 60000, "session": "tomarr", "session_ttl_minutes": 20}, timeout=httpx.Timeout(75, connect=6))
            j = r.json()
        except httpx.TimeoutException:
            raise Panne("FlareSolverr n'a pas répondu à temps")
        except (httpx.HTTPError, ValueError):
            raise Panne("FlareSolverr ne répond pas, vérifie son adresse dans Réglages, Connexions")
    if _repos:
        _repos.cancel()
    _repos = asyncio.get_running_loop().call_later(240, lambda: asyncio.ensure_future(fermer(client)))
    s = j.get("solution") or {} if isinstance(j, dict) else {}
    t = s.get("response") or ""
    if not isinstance(j, dict) or j.get("status") != "ok" or not t or len(t) < 40000 and re.search(r"<title>\s*just a moment", t, re.I):
        raise Panne("FlareSolverr n'a pas réussi à passer la vérification de ce site")
    if (s.get("status") or 200) >= 400:
        raise Panne(f"erreur {s['status']} à cette adresse")
    arrivee = s.get("url") or url
    c = [x for x in s.get("cookies") or [] if isinstance(x, dict) and x.get("name")]
    d = next((x["domain"].lstrip(".") for x in c if x["name"] == "cf_clearance" and x.get("domain")), httpx.URL(arrivee).host)
    vieux = _passes.get(d)
    _passes[d] = {"quand": time.time(), "cookies": {x["name"]: x.get("value") or "" for x in c}, "navigateur": s.get("userAgent") or "", "refus": vieux["refus"] if vieux and vieux["quand"] > time.time() - DUREE else 0}
    return t.encode(), arrivee, "text/html; charset=utf-8"


async def fermer(client):
    """Plus personne n'en a besoin : le navigateur rend sa mémoire."""
    global _repos
    _repos = None
    try:
        await client.post(adresse() + "/v1", json={"cmd": "sessions.destroy", "session": "tomarr"}, timeout=20)
    except (httpx.HTTPError, httpx.InvalidURL):
        pass


async def tester(client, url):
    """La version de FlareSolverr à cette adresse, ou pourquoi ce n'est pas lui."""
    try:
        r = await client.get(url + "/", timeout=8)
        j = r.json()
    except (httpx.HTTPError, httpx.InvalidURL):
        raise Panne("rien ne répond à cette adresse")
    except ValueError:
        j = None
    if not isinstance(j, dict) or "flaresolverr" not in str(j.get("msg", "")).lower() and not j.get("userAgent"):
        raise Panne("ce qui répond à cette adresse n'est pas FlareSolverr")
    return str(j.get("version") or "")[:20]
