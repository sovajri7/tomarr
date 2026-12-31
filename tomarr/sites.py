"""N'importe quel site, par son adresse : Tomarr y trouve la case de recherche, lit la page de résultats, puis le lien du fichier, comme tu le ferais à la main.
Rien n'est écrit ici pour un site en particulier. Un site qui demande un compte reste fermé ; un site derrière Cloudflare aussi, sauf si tu as ton FlareSolverr (voir nuage.py)."""
import asyncio
import itertools
import re
import time
from urllib.parse import quote_plus, urlencode, urljoin, urlsplit

import httpx
from defusedxml import ElementTree
from lxml import etree, html

from . import flux, nuage
from .flux import FORMES, O, ORDRE, RE_PLACE, Illisible
from .texte import EXT_AUDIO, EXT_BD, EXT_LIVRE, couverture, mots, norm

FAMILLES = (EXT_LIVRE, EXT_BD, EXT_AUDIO, ("torrent",))
_plans = {}  # adresse -> (quand, modèle d'adresse de recherche)
MAXI, LIENS = 4 << 20, 6000  # une page pèse moins que ça, et la plus longue des séries a deux mille chapitres
ATTENTE = httpx.Timeout(12, connect=8)
RE_EXT = re.compile(r"\.(%s)(?:\d?(?:\.[a-z]{3,8})?)?(?:$|[?#])" % "|".join(e for e in EXT_LIVRE + EXT_BD + EXT_AUDIO if e not in ("zip", "rar", "7z")), re.I)
RE_PRENDRE = re.compile(r"t[ée]l[ée]charg|download|\b(?:epub|pdf|mobi|azw3|kindle|cb[zr]|m4b|mp3|torrent)\b", re.I)
RE_CASE = re.compile(r"^(?:q|s|query|search\w*|recherche\w*|rech|terms?|keywords?|kw|mots?|text\w*|titre?|title|lookfor|find|k)(?:\[\])?$", re.I)
RE_CHERCHER = re.compile(r"search|recherch|catalog|livres|ebooks|browse", re.I)
RE_AUTEUR = re.compile(r"author|auteur|creator|byline|writer", re.I)
RE_ROBOT = re.compile(r"just a moment|captcha|cf-chl|checking your browser|v[ée]rifi\w+ que vous|enable javascript and cookies", re.I)
RE_TAILLE = re.compile(r"(?<!\d)(\d{1,9}(?:[.,]\d{1,9})?)\s{0,5}(k|m|g)(?:i?[bo]|io)\b", re.I)
RE_LANGUE = (("fr", re.compile(r"\b(?:fran[çc]ais|french|vf|langue\s*+(?::\s*+)?fr)\b", re.I)), ("en", re.compile(r"\b(?:anglais|english|langue\s*+(?::\s*+)?en)\b", re.I)))
RE_FORME = re.compile(r"\b(%s)\b" % "|".join(ORDRE), re.I)
ESSAIS = ("victor hugo", "one piece", "le petit prince", "candide", "batman")


def oublier():
    _plans.clear()


# ---------- lire une page ----------
def _doc(contenu, type_=""):
    c = re.search(r"charset=([\w-]+)", type_ or "") or re.search(rb"charset=[\"']?([\w-]+)", contenu[:3000])
    c = (c[1].decode() if isinstance(c[1], bytes) else c[1]) if c else "utf-8"
    try:
        d = html.document_fromstring(contenu, parser=html.HTMLParser(encoding=c))
    except (etree.LxmlError, LookupError, ValueError):
        raise Illisible("page illisible")
    for e in list(d.iter("script", "style", "noscript", "template")):
        e.drop_tree()
    return d


async def _permis(src, url):
    if not await flux.permis(src, url, bool(src.get("clair"))):
        raise Illisible("ce site renvoie vers une adresse interdite")


async def _navigateur(client, src, url):
    """La même page, lue par ton FlareSolverr."""
    try:
        b, url, t = await nuage.lire(client, url, src)
    except nuage.Panne as e:
        raise Illisible(str(e))
    await _permis(src, url)
    return b, url, None, t


async def _ouvrir(client, src, url, rendu=False):
    """La page à cette adresse, ou le fichier s'il s'agit déjà d'un livre : dans ce cas on ne lit que son étiquette. `rendu` : passer par un vrai navigateur."""
    for _ in range(6):
        await _permis(src, url)
        if rendu or nuage.pour(src) and nuage.inutile(url):
            return await _navigateur(client, src, url)
        async with client.stream("GET", url, timeout=ATTENTE, headers=nuage.entetes(url), auth=flux.acces(src, url) or httpx.USE_CLIENT_DEFAULT) as r:
            if r.is_redirect:
                url = urljoin(url, r.headers["location"])
                continue
            t = r.headers.get("content-type", "").lower()
            if r.status_code < 400 and "html" not in t and "xml" not in t and "json" not in t and not t.startswith("text/"):
                f = FORMES.get(t.split(";")[0].strip()) or next((m[1].lower() for x in (r.headers.get("content-disposition", ""), url) if (m := RE_EXT.search(x.strip('"; ')))), None)
                if "bittorrent" in t:
                    f = "torrent"
                return None, url, (f, flux._nombre(r.headers.get("content-length"))), t
            b, debut = b"", time.monotonic()
            async for m in r.aiter_bytes():
                b += m
                if len(b) > MAXI:
                    break
                if time.monotonic() - debut > 60:
                    raise httpx.ReadTimeout("page trop lente")
        if nuage.protege(r, b):
            return await _navigateur(client, src, url)
        if r.status_code in (401, 403, 429, 503) or r.status_code < 400 and len(b) < 40000 and RE_ROBOT.search(b[:40000].decode("utf-8", "replace")):
            raise Illisible("ce site refuse les programmes (vérification anti-robot ou compte obligatoire)")
        if r.status_code >= 400:
            raise Illisible(f"erreur {r.status_code} à cette adresse")
        return b, url, None, t
    raise Illisible("ce site tourne en rond")


def _dit(e):
    """Le texte d'un morceau de page. Quatre mille lettres suffisent à juger un livre ; une page entière glissée dans un lien n'en est pas un."""
    r, n = [], 0
    for t in e.itertext():
        r.append(t[:4000])
        if (n := n + len(r[-1])) > 4000:
            break
    return re.sub(r"\s+", " ", " ".join(r)).strip()[:4000]


def _liens(e, url):
    for a in itertools.islice(e.iter("a"), LIENS):
        if any(x.tag in ("nav", "footer") for x in a.iterancestors()):  # ce qui est écrit sur toutes les pages du site n'est jamais un livre
            continue
        h = (a.get("href") or "").strip()
        if h and not h.startswith(("#", "javascript:", "mailto:", "data:")):
            try:
                yield a, h if h.startswith("magnet:") else urljoin(url, h)
            except ValueError:
                continue


def _fichiers(e, url):
    """Les liens de ce morceau de page qui mènent droit à un fichier : [(format, adresse)]."""
    r = []
    for a, u in _liens(e, url):
        if u.startswith("magnet:") or "bittorrent" in (a.get("type") or "") or re.search(r"\.torrent(?:$|\?)", u):
            r.append(("torrent", u))
        elif f := FORMES.get((a.get("type") or "").split(";")[0].strip().lower()) or next((m[1].lower() for x in (a.get("download") or "", u) if (m := RE_EXT.search(x))), None):
            r.append((f, u))
    return list(dict.fromkeys(r))


# ---------- où chercher ----------
def _formulaire(d, url):
    """Le formulaire de recherche de la page, transformé en adresse à trou."""
    mieux = None
    for f in d.iter("form"):
        if (f.get("method") or "get").lower() != "get" or f.xpath(".//input[@type='password' or @type='email']"):
            continue
        cases = [i for i in f.iter("input") if (i.get("type") or "text").lower() in ("text", "search") and i.get("name")]
        for i in cases:
            note = 3 * (i.get("type") == "search") + 3 * bool(RE_CASE.match(i.get("name"))) + 2 * (f.get("role") == "search" or bool(RE_CHERCHER.search(" ".join([f.get("action") or "", f.get("class") or "", f.get("id") or ""])))) \
                + bool(re.search(r"search|recherch|titre|title", (i.get("placeholder") or "") + (i.get("aria-label") or ""), re.I))
            juste = i.get("type") == "search" or RE_CASE.match(i.get("name")) or re.search(r"search|recherch|cherch", i.get("placeholder") or "", re.I)
            if juste and (not mieux or note > mieux[0]):
                mieux = (note, f, i)
    if not mieux:
        return None
    _, f, case = mieux
    champs = []
    for i in f.iter("input", "select"):
        n = i.get("name")
        if not n or i is case:
            continue
        if i.tag == "select":
            o = next(iter(i.xpath(".//option[@selected]") or i.xpath(".//option")), None)
            champs.append((n, (o.get("value") if o.get("value") is not None else _dit(o)) if o is not None else ""))
        elif (i.get("type") or "").lower() == "hidden" or (i.get("type") or "").lower() in ("checkbox", "radio") and i.get("checked") is not None:
            champs.append((n, i.get("value") or ""))
    base_ = urljoin(url, f.get("action") or url).split("#")[0].split("?")[0]
    return base_ + "?" + "&".join([urlencode([(case.get("name"), "")]) + "{recherche}", *([urlencode(champs)] if champs else [])])


async def _opensearch(client, src, d, url):
    for l in d.xpath("//link[@rel='search' and contains(@type,'opensearch')]"):
        try:
            b, u, _, _ = await _ouvrir(client, src, urljoin(url, l.get("href") or ""))
            g = next((x.get("template") for x in ElementTree.fromstring(b or b"").iter(O + "Url") if "html" in (x.get("type") or "") and RE_PLACE.search(x.get("template") or "")), None)
        except (Illisible, httpx.HTTPError, ElementTree.ParseError):
            continue
        if g:
            g = re.sub(r"[?&][\w.:-]+=\{(?!searchTerms)[^}]+\}", lambda m: "?" if m[0][0] == "?" else "", g).replace("?&", "?")
            return urljoin(u, g.replace("{", "%7B").replace("}", "%7D")).replace("%7B", "{").replace("%7D", "}")


async def plan(client, src):
    """L'adresse de recherche du site, apprise une fois par jour."""
    if RE_PLACE.search(src["url"]):
        return src["url"]
    if src["url"] in _plans and _plans[src["url"]][0] > time.time() - 86400:
        return _plans[src["url"]][1]
    b, url, fichier, _ = await _ouvrir(client, src, src["url"])
    if fichier:
        raise Illisible("cette adresse donne un fichier, pas un site")
    d = _doc(b)
    g = _formulaire(d, url) or await _opensearch(client, src, d, url)
    if not g:  # la case de recherche est parfois une page plus loin
        for u in list(dict.fromkeys(u for a, u in _liens(d, url) if urlsplit(u).hostname == urlsplit(url).hostname and RE_CHERCHER.search(_dit(a) + " " + urlsplit(u).path)))[:3]:
            try:
                b2, u2, f2, _ = await _ouvrir(client, src, u)
                g = None if f2 else _formulaire(_doc(b2), u2)
            except (Illisible, httpx.HTTPError):
                continue
            if g:
                break
    if not g:
        raise Illisible("je ne trouve pas sa case de recherche. Cherche un mot sur ce site, puis colle ici l'adresse de la page de résultats en remplaçant ce mot par {recherche}")
    _plans[src["url"]] = (time.time(), g)
    return g


# ---------- lire les résultats ----------
def _nom(e):
    """Le titre dans un lien qui contient parfois toute la fiche."""
    for x in e.iter():
        if x is not e and isinstance(x.tag, str) and (re.fullmatch(r"h[1-6]", x.tag) or re.search(r"title|titre", x.get("class") or "", re.I)) and (t := _dit(x)):
            return t[:200]
    t = [s.strip() for s in e.itertext() if s.strip()]
    if t and len(" ".join(t)) > 160:
        return t[0][:200]
    return re.sub(r"\s+", " ", " ".join(t))[:200] or e.get("title") or next((i.get("alt") for i in e.iter("img") if i.get("alt")), "")


def _bloc(e, autres):
    """La fiche entière autour d'un titre : on remonte tant qu'aucun autre titre n'y entre."""
    while (p := e.getparent()) is not None and p.tag not in ("body", "html", "main") and not any(x in autres for x in p.iter("a")):
        e = p
    return e


def _auteur(b, titre):
    if m := b.xpath(".//meta[@name='author' or @property='book:author']/@content"):
        return m[0].strip()[:70]
    for x in sorted((x for x in itertools.islice(b.iter(), 20000) if isinstance(x.tag, str)), key=lambda x: not (x.get("itemprop") or x.get("rel"))):
        if isinstance(x.tag, str) and x.tag not in ("html", "body") and RE_AUTEUR.search(" ".join([x.get("class") or "", x.get("itemprop") or "", x.get("rel") or "", x.get("href") or "" if x.tag == "a" else ""])):
            t = re.sub(r"^\s*(?:de|auteurs?|authors?)\s*:?\s+|^.*?\b(?:par|by)\s+", "", _dit(x), flags=re.I)
            if 2 < len(t) < 70 and norm(t) != norm(titre):
                return t
    m = re.search(r"\b(?:[Pp]ar|[Bb]y|[Aa]uteurs? ?:|[Aa]uthors? ?:)\s+((?:[A-ZÉÈÀÂÎÔÇ][\w.'’-]*\s?(?:de |von |van |du |la )?){1,5})", " | ".join(s.strip()[:500] for s in itertools.islice(b.itertext(), 400) if s.strip())[:8000].replace(titre, " "))
    return m[1].strip() if m else ""


def _details(b, titre):
    t = _dit(b).replace(titre, " ")
    m = RE_TAILLE.search(t)
    graines = next((int(n[0]) for x in b.iter() if isinstance(x.tag, str) and re.search(r"seed", x.get("class") or "", re.I) and (n := re.findall(r"\d+", _dit(x)))), None)
    return {"taille": int(float(m[1].replace(",", ".")) * 1000 ** ("kmg".index(m[2].lower()) + 1)) if m else None, "langue": next((l for l, r in RE_LANGUE if r.search(t)), None), "sources": graines, "forme": next(iter(RE_FORME.findall(t)), "").lower()}


def resultats(d, url, texte):
    """[{titre, auteur, page, fichiers, taille, langue}] : chaque lien dont le nom répond à la recherche, avec ce qui est écrit autour."""
    hote, vus, l = urlsplit(url).hostname, {}, []
    for a, u in _liens(d, url):
        if u.startswith("magnet:") or RE_EXT.search(u) or re.search(r"\.torrent(?:$|\?)", u) or RE_AUTEUR.search(f"{a.get('class')} {a.get('rel')} {a.get('itemprop')} {urlsplit(u).path}") or urlsplit(u).hostname != hote or u.split("#")[0] == url.split("#")[0]:
            continue
        t = _nom(a)
        if len(t) > 1 and any(m in norm(t).split() for m in mots(texte)):
            l.append((a, u.split("#")[0], t))
    l = l[:400]
    if not l:  # le titre n'est pas un lien : seul le fichier l'est
        for a, u in itertools.islice(_liens(d, url), 1500):
            if u.startswith("magnet:") or RE_EXT.search(u) or RE_PRENDRE.search(_dit(a)):
                e = a
                while (e := e.getparent()) is not None and e.tag not in ("body", "html", "main"):
                    if couverture(texte, _dit(e)) >= 0.75:
                        t = next((x for x in e.iter() if isinstance(x.tag, str) and x.tag in ("h1", "h2", "h3", "h4", "h5", "td", "strong", "b", "dt") and couverture(texte, _dit(x)) >= 0.5), None)
                        if t is not None and len(_dit(e)) < 3000:
                            l.append((a, u.split("#")[0], _dit(t)[:200]))
                        break
    r = []
    for a, u, t in l:
        if u in vus:
            if couverture(texte, t) > couverture(texte, vus[u]["titre"]):
                vus[u]["titre"] = t
            continue
        b = _bloc(a, {x for x, v, _ in l if v != u})
        if len(t) > 160 or couverture(texte, t + " " + _dit(b)) < 0.75:
            continue
        x = {"titre": t, "auteur": _auteur(b, t), "page": u, "fichiers": _fichiers(b, url), **_details(b, t)}
        if not x["fichiers"] and (RE_EXT.search(u) or u.startswith("magnet:")):
            x["fichiers"] = _fichiers(a.getparent(), url)
        vus[u] = x
        r.append(x)
    return sorted(r, key=lambda x: -couverture(texte, x["titre"]))


async def _suivre(client, src, x):
    """Ouvre la fiche d'un résultat pour y trouver son fichier."""
    try:
        b, url, fichier, _ = await _ouvrir(client, src, x["page"])
        if fichier:
            if fichier[0]:
                x["fichiers"], x["taille"] = [(fichier[0], url)], fichier[1] or x["taille"]
            return
        d = _doc(b)
        x["fichiers"] = _fichiers(d, url)
        x["auteur"] = x["auteur"] or _auteur(d, x["titre"])
        if x["fichiers"]:
            return
        from . import planches
        if len(l := await planches.liste(client, src, d, url)) > 1:  # un site de lecture : des chapitres à la place d'un fichier
            x["chapitres"], x["page"], x["langue"] = [l[0]["n"], l[-1]["n"]], url, x["langue"] or planches.langue(d)
            return
        for u in list(dict.fromkeys(u for a, u in _liens(d, url) if RE_PRENDRE.search(" ".join([_dit(a), a.get("title") or "", a.get("class") or ""]))))[:4]:
            _, u2, f2, _ = await _ouvrir(client, src, u)
            if f2 and f2[0]:
                x["fichiers"].append((f2[0], u2 if f2[0] == "torrent" else u))
                x["taille"] = x["taille"] or f2[1]
    except (Illisible, httpx.HTTPError, ValueError):
        pass


async def chercher(client, src, texte):
    """Une demi-minute au plus : passé ce délai, un site qui traîne ne retient plus la recherche."""
    try:
        return await asyncio.wait_for(_chercher(client, src, texte), 80 if nuage.adresse() else 30)
    except TimeoutError:
        raise Illisible("pas de réponse à temps")


async def _chercher(client, src, texte):
    url = RE_PLACE.sub(lambda m: quote_plus(texte), await plan(client, src))
    b, url, fichier, t = await _ouvrir(client, src, url)
    if fichier:
        return []
    d = _doc(b, t)
    l = resultats(d, url, texte)
    if not l and d.xpath("//input[@type='password']") and not d.xpath("//form[not(.//input[@type='password'])]//input[@type='text' or @type='search']"):
        raise Illisible("ce site demande de se connecter avant de chercher")
    trois = asyncio.Semaphore(3)  # sans bousculer le site

    async def suivre(x):
        async with trois:
            await _suivre(client, src, x)
    await asyncio.gather(*(suivre(x) for x in [x for x in l if not x["fichiers"]][:6]))
    partout = {u for x in l for _, u in x["fichiers"] if sum(any(u == v for _, v in y["fichiers"]) for y in l) > 1}  # le même fichier sur deux fiches : le catalogue du site, pas un livre
    for x in l:
        x["fichiers"] = [y for y in x["fichiers"] if y[1] not in partout]
    r = []
    for x in l:
        if x.get("chapitres"):
            a, b = x["chapitres"]
            r.append({**flux._version(x["titre"] + (f" Chp {int(a)}-{int(b)}"), "", "cbz", x["page"], x["page"], src.get("langue") or x["langue"]), "en_ligne": True})
    for x, famille in ((x, f) for x in l for f in FAMILLES):  # un livre proposé en EPUB et en MP3 compte pour deux
        liens = [y for y in x["fichiers"] if y[0] in famille]
        if not liens:
            continue
        f, lien = min(liens, key=lambda y: ORDRE.index(y[0]) if y[0] in ORDRE else 50)
        langue = src.get("langue") or x["langue"]
        if f == "torrent":
            r.append({"titre": x["titre"], "taille": x["taille"], "sources": x["sources"], "pairs": None, "lien": lien, "page": x["page"], "date": None, "langue_site": langue})
        else:
            r.append(flux._version(x["titre"], x["auteur"], f, lien, x["page"], langue, x["taille"] if len(x["fichiers"]) == 1 or x["forme"] == f else None))
    return r


# ---------- reconnaître une adresse ----------
async def reconnaitre(client, src):
    """Ce que cache une adresse : un catalogue OPDS, un flux RSS, ou une simple page web. Rend la source, prête à servir."""
    trou = RE_PLACE.search(src["url"])
    b, url, fichier, t = await _ouvrir(client, src, RE_PLACE.sub("victor+hugo", src["url"]))
    if fichier:
        raise Illisible("cette adresse donne un fichier, pas un site")
    debut = b.lstrip()[:600].lower()
    if debut[:1] == b"{" and b"metadata" in b[:4000]:
        return {**src, "type": "opds"}
    if b"<html" not in debut and b"<!doctype html" not in debut and (b"<rss" in debut or b"<feed" in debut or b"<rdf" in debut):
        return {**src, "type": "opds" if b"<feed" in debut and not trou and (b"opds" in b[:20000] or b"acquisition" in b[:60000]) else "rss"}
    if not trou:  # beaucoup de bibliothèques affichent leur catalogue OPDS dans l'en-tête de la page
        for l in _doc(b, t).xpath("//link[contains(@type,'opds')]"):
            s = {**src, "type": "opds", "url": urljoin(url, l.get("href") or "")}
            try:
                await flux.lister(client, s)
                return s
            except (ValueError, httpx.HTTPError):
                continue
    return {**src, "type": "site"}


async def verifier(client, src):
    """Cherche pour de vrai, avec le titre que tu as donné ou quelques grands noms : (mot essayé, livres lus)."""
    await asyncio.wait_for(plan(client, src), 80 if nuage.adresse() else 30)
    for mot in [src["essai"]] if src.get("essai") else ESSAIS:
        if l := await chercher(client, src, mot):
            return mot, l
    if src.get("essai"):
        raise Illisible(f"je trouve la recherche de ce site, mais aucun fichier pour « {src['essai']} ». Essaie un autre titre, ou ce site cache ses fichiers derrière un compte")
    raise Illisible("je trouve la recherche de ce site, mais aucun fichier à télécharger. Donne le titre d'un livre que tu sais y trouver, pour un essai plus juste")
