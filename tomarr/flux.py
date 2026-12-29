"""Tes propres sources, par leur adresse : un catalogue OPDS (Calibre-Web, Kavita, Komga, Feedbooks…), un flux RSS de livres ou de torrents, ou un site web (voir sites.py)."""
import asyncio
import contextlib
import ipaddress
import json
import re
import socket
import ssl
import time
from urllib.parse import quote, urljoin

import httpx
from defusedxml import ElementTree

from .texte import EXT_AUDIO, EXT_BD, EXT_LIVRE, couverture, mots

TYPES = ("opds", "rss", "site")
A, O = "{http://www.w3.org/2005/Atom}", "{http://a9.com/-/spec/opensearch/1.1/}"
FORMES = {"application/epub+zip": "epub", "application/pdf": "pdf", "application/x-mobipocket-ebook": "mobi", "application/vnd.amazon.ebook": "azw3", "application/vnd.amazon.mobi8-ebook": "azw3", "application/x-mobi8-ebook": "azw3",
          "application/x-cbz": "cbz", "application/vnd.comicbook+zip": "cbz", "application/x-cbr": "cbr", "application/vnd.comicbook-rar": "cbr", "application/x-cb7": "cb7", "audio/mp4": "m4b", "audio/x-m4b": "m4b", "audio/mpeg": "mp3"}
ORDRE = ("epub", "cbz", "m4b", "azw3", "mobi", "cbr", "cb7", "mp3", "pdf")
RE_PLACE = re.compile(r"\{(?:recherche|searchTerms|q|query)\??\}")
_plans, _flux = {}, {}  # adresse -> (quand, où chercher) ; adresse -> (quand, articles)


class _Suite(httpx.AsyncByteStream):
    def __init__(self, s):
        self.s = s

    async def __aiter__(self):
        try:
            async for m in self.s:
                yield m
        except (ssl.SSLError, ConnectionError) as e:
            raise httpx.ReadError(str(e)) from e

    async def aclose(self):
        with contextlib.suppress(ssl.SSLError, ConnectionError):
            await self.s.aclose()


class Transport(httpx.AsyncHTTPTransport):
    """Une connexion chiffrée qui casse remonte brute de Python, comme une erreur de disque : ici, c'est une coupure comme une autre."""
    async def handle_async_request(self, request):
        try:
            r = await super().handle_async_request(request)
        except (ssl.SSLError, ConnectionError) as e:
            raise httpx.ReadError(str(e), request=request) from e
        r.stream = _Suite(r.stream)
        return r


class Illisible(ValueError):
    """Le message est fait pour être lu tel quel."""


def _hote(url):
    u = httpx.URL(url)
    return u.scheme, u.host, u.port


def acces(src, url):
    """L'identifiant ne part que vers l'adresse que tu as donnée."""
    return (src["utilisateur"], src.get("mdp") or "") if src.get("utilisateur") and _hote(url) == _hote(src["url"]) else None


async def permis(src, url, clair=False):
    """Un fichier de cette source : à son adresse, ou ailleurs sur internet en https, mais jamais vers une autre machine du réseau de la maison."""
    u = httpx.URL(url)
    if u.scheme in ("http", "https") and u.host == httpx.URL(src["url"]).host:
        return True
    if u.scheme not in (("http", "https") if clair else ("https",)) or not u.host:
        return False
    try:
        l = await asyncio.get_running_loop().getaddrinfo(u.host, u.port or (80 if u.scheme == "http" else 443), type=socket.SOCK_STREAM)
    except OSError as e:  # le nom ne se résout pas : internet est coupé ou le site a disparu, ce n'est pas une adresse défendue
        raise httpx.ConnectError(f"{u.host} est introuvable pour l'instant") from e
    return bool(l) and all(ipaddress.ip_address(x[4][0].split("%")[0]).is_global for x in l)


async def _get(client, src, url):
    for _ in range(5):
        if not await permis(src, url):
            raise Illisible("ce catalogue renvoie vers une adresse interdite")
        r = await client.get(url, auth=acces(src, url) or httpx.USE_CLIENT_DEFAULT)
        if not r.is_redirect:
            break
        url = urljoin(url, r.headers["location"])
    if r.status_code in (401, 403):
        raise Illisible("accès refusé, vérifie l'identifiant et le mot de passe" if src.get("utilisateur") else "accès refusé : cette adresse demande un identifiant, ou refuse les programmes")
    r.raise_for_status()
    return r


def _lire(r):
    """La réponse en JSON ou en XML."""
    t = r.content.lstrip()
    if t[:1] == b"{":
        return json.loads(t)
    if b"<html" in t[:400].lower():
        raise Illisible("cette adresse donne une page web, pas un catalogue")
    try:
        return ElementTree.fromstring(t)
    except ElementTree.ParseError:
        raise Illisible("réponse illisible, vérifie l'adresse")


# ---------- OPDS ----------
def _gabarit(href, texte):
    """Remplit « ?q={searchTerms}&page={startPage?} » ou « catalog{?query} »."""
    def groupe(m):
        noms = [n.split(":")[0].rstrip("*") for n in m[2].split(",")]
        n = next((n for n in noms if n in ("query", "q", "search", "title")), noms[0])
        return f"{m[1]}{n}={quote(texte)}"
    href = re.sub(r"\{([?&])([^}]+)\}", groupe, href)
    if "?" not in href and "&" in href:  # Internet Archive écrit « catalog{?query}&type=search »
        href = href.replace("&", "?", 1)
    return re.sub(r"[?&][\w.:-]+=\{[^}]+\}", lambda m: m[0][0] if m[0][0] == "?" else "", RE_PLACE.sub(quote(texte), href)).replace("?&", "?").rstrip("?")


async def _plan(client, src):
    """L'adresse de recherche du catalogue, apprise une fois par heure."""
    cle = (src["url"], src.get("utilisateur"))
    if cle in _plans and _plans[cle][0] > time.time() - 3600:
        return _plans[cle][1]
    x, base_ = _lire(await _get(client, src, src["url"])), src["url"]
    if isinstance(x, dict):
        g = next((l["href"] for l in x.get("links") or [] if "search" in (l["rel"] if isinstance(l.get("rel"), list) else [l.get("rel")])), None)
    else:
        if x.tag != A + "feed":
            raise Illisible("cette adresse n'est pas un catalogue OPDS")
        l = [l for l in x.iter(A + "link") if l.get("rel") == "search"]
        g = next((l.get("href") for l in l if RE_PLACE.search(l.get("href") or "")), None)
        if not g and (d := next((l.get("href") for l in l if "opensearch" in (l.get("type") or "")), None)):
            base_ = urljoin(base_, d)
            u = [u for u in _lire(await _get(client, src, base_)).iter(O + "Url") if "atom" in (u.get("type") or "") or "opds" in (u.get("type") or "")]
            g = next((u.get("template") for u in sorted(u, key=lambda u: "acquisition" not in u.get("type")) if u.get("template")), None)
    if not g:
        raise Illisible("ce catalogue ne propose pas de recherche")
    g = urljoin(base_, g.replace("{", "%7B").replace("}", "%7D")).replace("%7B", "{").replace("%7D", "}")
    _plans[cle] = (time.time(), g)
    return g


def _langue(l):
    l = (l[0] if isinstance(l, list) and l else l or "").lower() if not isinstance(l, dict) else ""
    return "fr" if l[:2] == "fr" else "en" if l[:2] == "en" else "autre" if l else None


def _forme(type_, url):
    f = FORMES.get((type_ or "").split(";")[0].strip().lower())
    return f or next((e for e in EXT_BD + EXT_LIVRE + EXT_AUDIO if re.search(rf"\.{e}(?:$|[?#])", url or "", re.I)), None)


def _version(titre, auteur, forme, lien, page, langue, taille=None, date=None):
    titre = re.sub(r"\s+", " ", titre or "").strip()
    if auteur and not couverture(auteur, titre) == 1:
        titre += " - " + auteur
    return {"titre": f"{titre} [{forme.upper()}]", "taille": taille, "sources": None, "pairs": None, "lien": lien, "page": page, "date": date, "langue_site": langue, "direct": True, "forme": forme}


def _nombre(v):
    return int(v) if str(v or "").isdigit() else None


def _livres_opds(x, url):
    """[(titre, auteur, langue, page, [(forme, lien, taille)], fiche à ouvrir)]"""
    r = []
    if isinstance(x, dict):
        for p in (x.get("publications") or []) + [p for g in x.get("groups") or [] for p in g.get("publications") or []]:
            m, l = p.get("metadata") or {}, p.get("links") or []
            a = m.get("author")
            a = a[0] if isinstance(a, list) and a else a
            t = m.get("title")
            r.append((next(iter(t.values()), "") if isinstance(t, dict) else t or "", a.get("name") if isinstance(a, dict) else a or "", _langue(m.get("language")), None,
                      [(f, urljoin(url, k["href"]), None) for k in l if any(re.search(r"/acquisition(/open-access)?$", y) for y in (k["rel"] if isinstance(k.get("rel"), list) else [k.get("rel") or ""])) and (f := _forme(k.get("type"), k["href"]))], None))
        return r
    for e in x.iter(A + "entry"):
        liens, fiche, page = [], None, None
        for k in e.iter(A + "link"):
            rel, t, h = k.get("rel") or "", k.get("type") or "", urljoin(url, k.get("href") or "")
            if re.search(r"/acquisition(/open-access)?$", rel) and (f := _forme(t, h)):
                liens.append((f, h, _nombre(k.get("length"))))
            elif "type=entry" in t:
                fiche = h
            elif rel == "alternate" and "html" in t:
                page = h
        lang = next((c.text for c in e if c.tag.endswith("}language") and c.text), "")
        r.append((e.findtext(A + "title") or "", ", ".join(a.findtext(A + "name") or "" for a in e.iter(A + "author"))[:120], _langue(lang), page, liens, fiche))
    return r


async def _opds(client, src, texte):
    url = _gabarit(await _plan(client, src), texte)
    l = _livres_opds(_lire(await _get(client, src, url)), url)
    a_ouvrir = [k for k, x in enumerate(l) if not x[4] and x[5] and couverture(texte, x[0]) >= 0.75][:5]  # certains catalogues ne donnent les fichiers que dans la fiche

    async def ouvrir(k):
        try:
            x = _lire(await _get(client, src, l[k][5]))
        except (httpx.HTTPError, ValueError):
            return
        boite = ElementTree.fromstring(b"<feed xmlns='http://www.w3.org/2005/Atom'/>")
        boite.append(x)
        if p := _livres_opds(boite, l[k][5]):
            l[k] = (*l[k][:2], l[k][2] or p[0][2], l[k][3], p[0][4], None)
    await asyncio.gather(*(ouvrir(k) for k in a_ouvrir))
    r = []
    for titre, auteur, langue, page, liens, _ in l:
        if liens:
            f, lien, taille = min(liens, key=lambda x: ORDRE.index(x[0]) if x[0] in ORDRE else 99)
            r.append(_version(titre, auteur, f, lien, page, langue or src.get("langue") or None, taille))
    return r


# ---------- RSS ----------
def _articles(x, src):
    """Chaque article qui mène à un torrent ou à un livre."""
    if isinstance(x, dict):
        raise Illisible("ce flux n'est pas du RSS")
    r = []
    for e in [*x.iter("item"), *x.iter(A + "entry")]:
        d, liens = {}, []
        for k in e.iter():
            n = k.tag.rsplit("}", 1)[-1].lower()
            if n in ("enclosure", "link", "content"):
                u = k.get("url") or k.get("href") or (k.text or "").strip()
                if u.startswith(("http", "magnet:", "/")):
                    liens.append((u if u.startswith("magnet:") else urljoin(src["url"], u), k.get("type") or "", _nombre(k.get("length")), n == "enclosure"))
            elif n == "magneturi" and k.text:
                liens.append((k.text.strip(), "", None, True))
            elif n not in d and k.text:
                d[n] = k.text.strip()
        page = next((u for u, t, _, enc in liens if not enc and u.startswith("http")), None)
        for u, t, taille, enc in sorted(liens, key=lambda l: not l[3]):
            if u.startswith("magnet:") or "bittorrent" in t or re.search(r"\.torrent(?:$|\?)", u):
                r.append({"titre": d.get("title") or "", "taille": taille if taille and taille > 100000 else _nombre(d.get("size") or d.get("contentlength")), "sources": _nombre(d.get("seeders") or d.get("seeds")), "pairs": _nombre(d.get("leechers") or d.get("peers")),
                          "lien": u, "page": page, "date": d.get("pubdate") or d.get("updated"), "langue_site": src.get("langue") or None})
                break
            if f := _forme(t, u):
                r.append(_version(d.get("title"), d.get("creator") or "", f, u, page, src.get("langue") or None, taille, d.get("pubdate") or d.get("updated")))
                break
    return r


async def _rss(client, src, texte):
    if RE_PLACE.search(src["url"]):
        return _articles(_lire(await _get(client, src, RE_PLACE.sub(quote(texte), src["url"]))), src)
    if src["url"] not in _flux or _flux[src["url"]][0] < time.time() - 900:
        _flux[src["url"]] = (time.time(), _articles(_lire(await _get(client, src, src["url"])), src))
    l = _flux[src["url"]][1]
    return [{**v} for v in l if not mots(texte) or couverture(texte, v["titre"]) >= 0.6]


async def chercher(client, src, texte):
    if src["type"] == "site":
        return await sites.chercher(client, src, texte)
    return await (_opds if src["type"] == "opds" else _rss)(client, src, texte)


async def reconnaitre(client, src):
    """La même source, avec le type que son adresse révèle."""
    with _clair():
        return await sites.reconnaitre(client, src)


@contextlib.contextmanager
def _clair():
    """Les pannes du réseau, dites avec des mots."""
    try:
        yield
    except (httpx.TimeoutException, TimeoutError):
        raise Illisible("pas de réponse à temps")
    except httpx.HTTPStatusError as e:
        raise Illisible(f"erreur {e.response.status_code} à cette adresse")
    except (httpx.HTTPError, httpx.InvalidURL):
        raise Illisible("injoignable, vérifie l'adresse")


async def lister(client, src):
    """Vérifie l'adresse pour de vrai. Une source de ce genre est son propre et unique site."""
    with _clair():
        if src["type"] == "site":
            sites.oublier()
            mot, l = await sites.verifier(client, src)
            return [{**fiche(src)[0], "mot": mot, "lus": len(l)}]
        if src["type"] == "opds":
            await _plan(client, src)
        else:
            _flux.pop(src["url"], None)
            if not await _rss(client, src, "") and not RE_PLACE.search(src["url"]):
                raise Illisible("ce flux ne contient ni livre ni torrent")
    return fiche(src)


def fiche(src):
    return [{"id": "0", "nom": src["nom"], "langue": {"fr": "fr-FR", "en": "en-US"}.get(src.get("langue"), ""), "acces": "libre" if src["type"] == "opds" else "", "livres": True, "lien": ""}]


def oublier():
    sites.oublier()
    _plans.clear()
    _flux.clear()


def convient(src, genre):
    """« genres » vide : cette source sert à tout."""
    return not src.get("genres") or genre in src["genres"]


from . import sites  # noqa: E402  (sites.py se sert des outils ci-dessus)
