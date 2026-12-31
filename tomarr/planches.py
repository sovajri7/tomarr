"""Lire une adresse que tu colles : la page d'une série, un chapitre, ou la page d'un livre. Tomarr y trouve les chapitres, les pages dans l'ordre ou les fichiers, puis les emporte.
Rien n'est écrit ici pour un site en particulier ; WEBTOON et MangaDex, qui ont leur propre façon de donner leurs listes, sont dans enligne.py."""
import asyncio
import collections
import itertools
import re
import time
import zipfile
from urllib.parse import unquote, urljoin, urlsplit

import httpx
from lxml import etree, html

from . import enligne, flux, libres, nuage, sites
from .flux import Illisible
from .texte import EXT_AUDIO, EXT_BD, EXT_LIVRE, mots, norm

PAGE = 40 << 20  # une page de bande dessinée ne pèse jamais plus
_MOT = r"(?:chapitres?|chapters?|chap|chp|ch|[ée]pisodes?|eps?|scans?|cap[ií]tulos?)"
RE_TXT = re.compile(rf"(?<![^\W\d_]){_MOT}\s*+(?:[.:#n°-]++\s*+)?0*(\d{{1,4}}(?:[.,]\d{{1,2}})?)(?!\d)", re.I)
RE_DIESE = re.compile(r"^\s*(?:#|n°)\s*0*(\d{1,4}(?:[.,]\d{1,2})?)(?!\d)", re.I)
RE_URL = re.compile(r"(?:^|[/_-])(?:chapitres?|chapters?|chap|chp|ch|episodes?|eps?|scans?|c)[-_/]?0*(\d{1,4}(?:[.-]\d{1,2})?)(?=$|[/_-])", re.I)
RE_REQ = re.compile(r"[?&](?:episode_no|episode|ep|chapter|chapitre|chap|ch|no)=0*(\d{1,4})(?=$|&)", re.I)
RE_FIN = re.compile(r"/0*(\d{1,4}(?:[.-]\d{1,2})?)(?:/|\.html?)?$")
RE_SUITE = re.compile(r"([?&](?:page|p|pg|paged)=|/page/)(\d{1,3})(?=$|[/&#])", re.I)
RE_VERROU = re.compile(r"\b(?:lock(?:ed)?|premium|vip|coins?|paywall|verrou\w*|payant)\b", re.I)
RE_IMG = re.compile(r"\.(?:jpe?g|png|webp|avif)(?:$|[?#])", re.I)
RE_DECOR = re.compile(r"(?:^|[/_.-])(?:logo|avatar|gravatar|icon|favicon|banner|banniere|sprite|emoji|spinner|loader|loading|placeholder|pixel|ads?|pub|share|social|thumb(?:nail)?s?)(?:[/_.-]|\d|$)", re.I)
ATTRIBUTS = ("data-src", "data-url", "data-original", "data-lazy-src", "data-lazy", "data-cfsrc", "data-image", "data-full", "data-full-url", "data-original-src", "src")
RE_BRUT = re.compile(r"""["'`]((?:https?:)?(?:\\?/){1,2}[^"'`<>\s]{4,1000}+)["'`]""", re.I)
RE_BAVARD = re.compile(r"(?:(?:(?<!\s)\s++)?[|•»]|(?<!\s)\s++[-–—:]\s).*$")
RE_MOTS = re.compile(r"^\s*(?:lire|lisez|read|scans?|manga|manhwa|webtoon|t[ée]l[ée]charger|download)\b[\s:]*(?!\s*(?:et|ou|de|des|en|and|or)\s)(?:(?:le |la |les |the )?(?:manga |webtoon |manhwa |scans? ))?|\s*(?:\b(?:scans?|vf|vostfr|en ligne|online|gratuit(?:ement)?|free|fran[çc]ais|french|manga|manhwa|webtoon|en|tous les chapitres|all chapters)\b[\s,.!]*)+$", re.I)
_hotes = {}  # un même serveur ne reçoit jamais plus de quatre demandes d'image à la fois


def _brut(contenu, type_=""):
    """La page entière : scripts et balises « noscript » compris, car les pages y sont parfois écrites."""
    c = re.search(r"charset=([\w-]+)", type_ or "") or re.search(rb"charset=[\"']?([\w-]+)", contenu[:3000])
    c = (c[1].decode() if isinstance(c[1], bytes) else c[1]) if c else "utf-8"
    try:
        return html.document_fromstring(contenu, parser=html.HTMLParser(encoding=c, huge_tree=True))
    except (etree.LxmlError, LookupError, ValueError):
        raise Illisible("page illisible")


def _nombre(s):
    n = float(re.sub(r"[,-]", ".", s))
    return int(n) if n == int(n) else n


# ---------- la liste des chapitres ----------
def _numeros(texte, url):
    """(ce que dit le texte, ce que dit l'adresse, le début de l'adresse commun à toute la série)"""
    u = urlsplit(url)
    m = RE_REQ.search("?" + u.query) if u.query else None
    if m:
        return RE_TXT.search(texte), _nombre(m[1]), f"{u.hostname}{u.path.rsplit('/', 2)[0]}?"
    m = RE_URL.search(u.path) or RE_FIN.search(u.path)
    t = RE_TXT.search(texte) or RE_DIESE.search(texte)
    if m:
        return t, _nombre(m[1]), u.hostname + u.path[:m.start()].rstrip("/")
    return t, None, u.hostname + u.path.rstrip("/").rsplit("/", 1)[0]


def _seul(e, tag):
    """Ce morceau de page ne contient qu'un seul élément de cette sorte."""
    return len(list(itertools.islice(e.iter(tag), 2))) == 1


def chapitres(d, url):
    """[{n, titre, url}], du premier au dernier : le groupe de liens numérotés le plus fourni de la page, celui de la série avant ceux des autres."""
    ici, groupes = urlsplit(url), {}
    l = [(a, u, sites._dit(a) or a.get("title") or "") for a, u in sites._liens(d, url)]
    for o in itertools.islice(d.iter("option"), sites.LIENS):
        v = (o.get("value") or "").strip()
        if v.startswith(("http", "/")):
            l.append((o, urljoin(url, v), sites._dit(o)))
    for a, u, t in l:
        p = urlsplit(u)
        if p.hostname != ici.hostname or p.scheme not in ("http", "https") or sites.RE_EXT.search(u) or RE_SUITE.search(u):
            continue
        dit, adresse, racine = _numeros(t[:200], u)
        if not dit and adresse is None or not dit and not (RE_URL.search(p.path) or RE_REQ.search("?" + p.query)) and not re.fullmatch(r"\W*\d{1,4}\W*", t):
            continue
        case = a.getparent() if a.tag == "a" and a.getparent() is not None and _seul(a.getparent(), "a") else a
        if RE_VERROU.search(" ".join(x.get("class") or "" for x in case.iter() if isinstance(x.tag, str))):
            continue  # un chapitre payant reste chez son éditeur
        groupes.setdefault(racine, {}).setdefault(u.split("#")[0], (_nombre(dit[1]) if dit else None, adresse, t[:160]))
    if not groupes:
        return []
    chemin = (ici.hostname + ici.path).rstrip("/")
    limace = [m for m in re.split(r"[/_-]", ici.path) if len(m) > 3 and not m.isdigit()]
    _, g = max(groupes.items(), key=lambda x: (x[0].startswith(chemin) or x[0].rstrip("?") in chemin and len(x[1]) > 1, sum(m in x[0] for m in limace), len(x[1])))
    # « Saison 2, épisode 1 » : quand le texte recommence à compter, c'est l'adresse qui fait foi
    par_texte = [x[0] for x in g.values() if x[0] is not None]
    par_url = [x[1] for x in g.values() if x[1] is not None]
    texte_bon = len(par_texte) >= 0.9 * len(g) and len(set(par_texte)) >= 0.9 * len(par_texte)
    url_bonne = len(par_url) >= 0.9 * len(g) and len(set(par_url)) >= 0.9 * len(par_url)
    r = {}
    for u, (t, a, dit) in g.items():
        n = (t if t is not None else a) if texte_bon or not url_bonne else (a if a is not None else t)
        if n is not None and n not in r:
            r[n] = {"n": n, "titre": re.sub(r"\s+", " ", dit).strip(), "url": u}
    return [r[n] for n in sorted(r)]


async def liste(client, src, d, url):
    """La liste entière quand elle est coupée en plusieurs pages."""
    l = {c["n"]: c for c in chapitres(d, url)}
    if not l:
        return []
    ici, gabarit, fin = urlsplit(url), None, 1
    for _, u in sites._liens(d, url):
        m = RE_SUITE.search(u)
        if m and urlsplit(u).hostname == ici.hostname and urlsplit(u[:m.start()]).path.rstrip("/") in (ici.path.rstrip("/"), RE_SUITE.sub("", ici.path).rstrip("/")) and int(m[2]) > 1:
            gabarit, fin = (u[:m.start(2)], u[m.end(2):]), max(fin, int(m[2]))
    k = 2
    while gabarit and k <= min(fin, 80):
        lot = [f"{gabarit[0]}{n}{gabarit[1]}" for n in range(k, min(fin, 80, k + 2) + 1)]
        avant = len(l)
        for x in await asyncio.gather(*(sites._ouvrir(client, src, u) for u in lot), return_exceptions=True):
            if isinstance(x, BaseException):
                raise x if isinstance(x, (Illisible, httpx.HTTPError)) else Illisible("page illisible")
            if x[0]:
                e = sites._doc(x[0], x[3])
                for c in chapitres(e, x[1]):
                    l.setdefault(c["n"], c)
                for _, u in sites._liens(e, x[1]):  # « 1 2 3 … suivant » ne montre la fin qu'en avançant
                    if (m := RE_SUITE.search(u)) and u[:m.start(2)] == gabarit[0]:
                        fin = max(fin, int(m[2]))
        if len(l) == avant:
            break
        k += len(lot)
        await asyncio.sleep(0.5)
    return [l[n] for n in sorted(l)]


# ---------- les pages d'un chapitre ----------
def _adresse(i, url):
    for a in ATTRIBUTS:
        v = (i.get(a) or "").strip()
        if v and not v.startswith("data:") and not re.search(r"\.(?:svg|gif)(?:$|\?)", v, re.I):
            if a == "src" and (s := (i.get("data-srcset") or i.get("srcset") or "").strip()):
                v = max((x.split() for x in s.split(", ") if x.strip()), key=lambda x: float(re.sub(r"[^\d.]", "", x[1]) or 0) if len(x) > 1 else 0)[0]
            try:
                return urljoin(url, v)
            except ValueError:
                return None
    return None


def _petite(i):
    return any((v := re.match(r"\d+", i.get(c) or "")) and int(v[0]) < 180 for c in ("width", "height"))


def images(d, url):
    """Les pages d'un chapitre, dans l'ordre : le plus grand groupe d'images qui ne sont ni du décor, ni des vignettes vers d'autres pages."""
    l = []
    for i in itertools.islice(d.iter("img", "amp-img"), 5000):
        u = _adresse(i, url)
        if u and u.startswith("http") and not RE_DECOR.search(urlsplit(u).path.rsplit("/", 1)[-1]) and not RE_DECOR.search(i.get("class") or "") and not _petite(i) and not any(x.tag in ("nav", "header", "footer", "aside") for x in i.iterancestors()):
            l.append((i, u))
    # une image qui mène, seule, vers une autre page est une vignette ; plusieurs qui mènent au même endroit sont les pages que l'on tourne
    cibles = [next((c for a in i.iterancestors("a") if (c := (a.get("href") or "").strip()) and not c.startswith(("#", "javascript")) and not RE_IMG.search(c)), None) for i, _ in l]
    combien = collections.Counter(cibles)
    liees = [x for x, c in zip(l, cibles) if c and combien[c] == 1]
    l = [x for x, c in zip(l, cibles) if not c or combien[c] > 1]
    autour, rang = {}, {}
    for k, (i, u) in enumerate(l):
        for p, x in zip(range(4), i.iterancestors()):
            autour.setdefault(x, []).append(k)
            rang[x] = min(rang.get(x, 9), p)
    mieux = []
    for x, ks in autour.items():
        u = list(dict.fromkeys(l[k][1] for k in ks))
        if (len(u), -rang[x]) > (len(mieux), -9):
            mieux = u
    # certains sites écrivent la liste des pages dans un script, et ne posent les images qu'ensuite
    reste = 2_000_000
    for s in d.iter("script"):
        t = (s.text or "")[:reste]
        reste -= len(t)
        par = {}
        for m in RE_BRUT.finditer(t) if re.search(r"\.(?:jpe?g|png|webp|avif)", t, re.I) else ():
            if not RE_IMG.search(m[1]):
                continue
            v = m[1].replace("\\/", "/").replace("\\u0026", "&")
            try:
                v = urljoin(url, v)
            except ValueError:
                continue
            if not RE_DECOR.search(urlsplit(v).path.rsplit("/", 1)[-1]):
                par.setdefault(v.rsplit("?", 1)[0].rsplit("/", 1)[0], []).append(v)
        g = list(dict.fromkeys(max(par.values(), key=len))) if par else []
        if len(g) > max(2, 1.2 * len(mieux)):
            mieux = g
    if not mieux:  # une planche unique, dont l'image fait passer à la suivante
        seules = [u for i, u in liees if (p := i.getparent()) is not None and (p.getparent() is None or _seul(p.getparent(), "img"))]
        mieux = seules if len(seules) == 1 else []
    return mieux


async def pages(client, src, url):
    """(les images du chapitre à cette adresse, l'adresse à annoncer en les demandant)"""
    if l := await enligne.pages(client, url):
        return l, url if "mangadex.org" not in url else None
    b, ou, fichier, t = await sites._ouvrir(client, src, url)
    if fichier:
        raise Illisible("cette adresse donne un fichier, pas un chapitre")
    l = images(_brut(b, t), ou)
    if len(l) < 2 and nuage.pour(src):  # la page se construit peut-être toute seule, une fois ouverte dans un navigateur
        b, ou, _, t = await sites._ouvrir(client, src, url, True)
        l = images(_brut(b, t), ou)
    if not l:
        raise Illisible("je ne trouve pas les pages de ce chapitre")
    return l, ou


# ---------- emporter ----------
def _sorte(b):
    return "jpg" if b[:3] == b"\xff\xd8\xff" else "png" if b[:8] == b"\x89PNG\r\n\x1a\n" else "webp" if b[:4] == b"RIFF" and b[8:12] == b"WEBP" else "gif" if b[:4] == b"GIF8" else "avif" if b[4:12] in (b"ftypavif", b"ftypavis") else None


class Coupure(Illisible):
    """Le site ne répond plus pour l'instant : la même demande passera plus tard."""


async def _image(client, src, url, venue):
    """Une page. Trois essais, en laissant souffler le site qui le demande."""
    raison, passager = "", False
    for essai in range(4):
        if essai:
            await asyncio.sleep(1.5 ** essai)
        debut, cache, passager = time.monotonic(), False, False
        try:
            ou, b = url, b""
            for _ in range(5):
                if not await flux.permis(src, ou, True):
                    raise Illisible("ce site renvoie vers une adresse interdite")
                async with client.stream("GET", ou, timeout=httpx.Timeout(45, connect=20), headers={**({"Referer": venue} if venue else {}), **nuage.entetes(ou)}, auth=flux.acces(src, ou) or httpx.USE_CLIENT_DEFAULT) as r:
                    if r.is_redirect:
                        ou = urljoin(ou, r.headers["location"])
                        continue
                    cache = r.headers.get("x-cache", "").startswith("HIT")
                    if r.status_code == 429:
                        raison, passager = "le site limite le nombre de demandes", True
                        await asyncio.sleep(min(60, int(r.headers.get("retry-after") or 10) if (r.headers.get("retry-after") or "10").isdigit() else 10))
                        break
                    if r.status_code in (401, 403) and essai:
                        raise Illisible("ce site refuse de donner ses images" + (" : FlareSolverr doit tourner sur la même connexion que Tomarr" if nuage._pour(url) else ""))
                    if r.status_code >= 400:
                        raison, passager = f"erreur {r.status_code}", r.status_code >= 500
                        break
                    async for m in r.aiter_bytes(1 << 17):
                        b += m
                        if len(b) > PAGE:
                            raise Illisible("une page de ce chapitre est anormalement grosse")
                        if time.monotonic() - debut > 240:
                            raise httpx.ReadTimeout("page trop lente")
                break
            e = _sorte(b) if b else None
            await enligne.rendre_compte(client, url, bool(e), len(b), round((time.monotonic() - debut) * 1000), cache)
            if e:
                return e, b
            raison = raison or "ce n'est pas une image"
        except httpx.HTTPError as x:
            raison, passager = "le site coupe la connexion" if isinstance(x, httpx.TransportError) else type(x).__name__, True
    raise (Coupure if passager else Illisible)(raison)


def _notice(credit, page):
    x = etree.Element("ComicInfo")
    for k, v in (("Web", page), ("ScanInformation", credit)):
        if v:
            etree.SubElement(x, k).text = "".join(c for c in v if ord(c) >= 32)[:500]
    return etree.tostring(x, xml_declaration=True, encoding="utf-8")


async def _chapitre(client, src, l, cible, avance, credit=""):
    """Un ou plusieurs chapitres, page après page, dans un seul CBZ."""
    n = 0
    with zipfile.ZipFile(cible, "w", zipfile.ZIP_STORED, allowZip64=True) as z:
        for k, url in enumerate(l):
            for tour in range(2):  # l'adresse des images ne dure pas : au second tour, on la redemande
                adresses, venue = await pages(client, src, url)
                places = _hotes.setdefault(httpx.URL(adresses[0]).host, asyncio.Semaphore(4))

                async def une(u):
                    async with places:
                        return await _image(client, src, u, venue)
                recues = []
                try:
                    for i in range(0, len(adresses), 8):  # huit pages en mémoire, pas cent
                        lot = await asyncio.gather(*(une(u) for u in adresses[i:i + 8]), return_exceptions=True)
                        if e := next((x for x in lot if isinstance(x, BaseException)), None):
                            raise e
                        for j, (e, b) in enumerate(lot):
                            nom = f"{k + 1:03}-{i + j + 1:04}.{e}"
                            if nom.rsplit(".", 1)[0] not in recues:
                                z.writestr(zipfile.ZipInfo(nom, (2026, 1, 1, 0, 0, 0)), b)
                                recues.append(nom.rsplit(".", 1)[0])
                                n += len(b)
                        avance((k + min(1, (i + 8) / len(adresses))) / len(l), n)
                    break
                except Illisible as e:
                    if tour or recues or "mangadex" not in url:
                        raise (Coupure if isinstance(e, Coupure) else Illisible)(f"page {len(recues) + 1} sur {len(adresses)} : {e}")
            await asyncio.sleep(0.8)  # le temps qu'une personne tourne la page
        z.writestr("ComicInfo.xml", _notice(credit, l[0]))
    return n


async def _pistes(client, src, l, cible, avance):
    """Un livre audio donné piste par piste, réuni dans une archive que Tomarr sait assembler."""
    n = 0
    with zipfile.ZipFile(cible, "w", zipfile.ZIP_STORED, allowZip64=True) as z:
        for k, url in enumerate(l):
            piste = cible.with_name(f"{cible.stem}-{k}.piste")
            try:
                await libres.telecharger(client, url, piste, lambda a, b: None, src)
                nom = re.sub(r"[^\w.-]+", " ", unquote(urlsplit(url).path.rsplit("/", 1)[-1]))[-100:]
                await asyncio.to_thread(z.write, piste, f"{k + 1:03} {nom}")
                n += piste.stat().st_size
            finally:
                piste.unlink(missing_ok=True)
            avance((k + 1) / len(l), n)
    return n


async def prendre(client, src, piece, cible, avance):
    """Une pièce choisie devient un fichier. `avance(part, octets)`. Le fichier n'apparaît qu'une fois entier."""
    part = cible.with_name(cible.name + ".part")
    try:
        if piece["sorte"] == "chapitres":
            await _chapitre(client, src, piece["adresses"], part, avance, piece.get("credit") or "")
        elif piece["sorte"] == "pistes":
            await _pistes(client, src, piece["adresses"], part, avance)
        else:
            await libres.telecharger(client, piece["adresses"][0], part, lambda a, b: avance(a / b if b else 0, a), src)
        part.replace(cible)
    finally:
        part.unlink(missing_ok=True)


# ---------- comprendre une adresse ----------
def _meta(d, *noms):
    for n in noms:
        for v in d.xpath("//meta[@property=$n or @name=$n]/@content", n=n):
            if v.strip():
                return re.sub(r"\s+", " ", v).strip()
    return ""


def titre_propre(t):
    """« Lire Machin Truc Scan VF en ligne | MonSite » donne « Machin Truc »."""
    t = re.sub(r"\s+", " ", (t or "")[:2000]).strip()[:300]
    if (c := RE_BAVARD.sub("", t)) and mots(c):
        t = c
    m = RE_TXT.search(t)
    if m and mots(t[:m.start()]):
        t = t[:m.start()]
    for _ in range(3):
        c = RE_MOTS.sub("", t).strip(" -–—:,.|([")
        if not mots(c) or c == t:
            break
        t = c
    return t[:200]


def langue(d):
    m = re.search(r"\b(?:language|langue)\s*:?\s*(french|fran[çc]ais|english|anglais)\b", " ".join(d.text_content().split())[:60000], re.I)
    if m:  # la langue du livre, dite en toutes lettres, vaut mieux que celle du site
        return "fr" if m[1].lower().startswith("fr") else "en"
    l = ((d.get("lang") or "") + " " + _meta(d, "og:locale")).lower()
    return "fr" if re.search(r"\bfr", l) else "en" if re.search(r"\ben", l) else None


def _fiche(d, url):
    h = next((sites._dit(x) for x in d.iter("h1") if 1 < len(sites._dit(x)) < 160), "")
    t = titre_propre(_meta(d, "og:title", "twitter:title") or d.findtext(".//title") or "")
    h = titre_propre(h)
    if h and (not t or norm(h) in norm(t) or len(mots(t)) > len(mots(h)) + 3):
        t = h
    i = _meta(d, "og:image", "twitter:image")
    a = sites._auteur(d, t)
    if (m := re.fullmatch(r"(.+?),? (?:by|par|de) (.+)", t)) and (a and norm(a) == norm(m[2]) or not a and norm(m[2]) in {norm(sites._dit(x)) for x in d.iter("a")}):
        t, a = m[1], a or m[2]
    return {"titre": t or titre_propre(unquote(urlsplit(url).path.rstrip("/").rsplit("/", 1)[-1]).replace("-", " ").replace("_", " ").capitalize()), "image": urljoin(url, i) if i else None, "langue": langue(d),
            "resume": _meta(d, "og:description", "description")[:1500], "auteurs": [a] if a else []}


RE_GENRES = (("webtoon", r"webtoons?|manhwas?|manhuas?"), ("manga", r"mangas?"), ("comic", r"comics?"), ("bd", r"bd|bandes? dessin[ée]es?"))


def _genre(d, url):
    """Ce que la page dit d'elle-même, quand elle le dit."""
    t = " ".join((url, _meta(d, "og:title") or d.findtext(".//title") or "", _meta(d, "og:description", "description"), _meta(d, "keywords"))).lower()
    n = {g: len(re.findall(rf"(?<![^\W_])(?:{r})(?![^\W_])", t)) for g, r in RE_GENRES}
    return max(n, key=n.get) if any(n.values()) else None


def _la_serie(d, url):
    """Depuis un chapitre, l'adresse de sa série : le lien qui mène un étage plus haut."""
    p = urlsplit(url)
    haut = p.path.rstrip("/").rsplit("/", 1)[0]
    propre = re.sub(r"[/_-]?(?:chapitres?|chapters?|chap|ch|episodes?|ep)[-_/]?\d+.*$", "", p.path.rstrip("/"), flags=re.I)
    for v in dict.fromkeys(x for x in (propre, haut) if x.count("/") and len(x) > 1):
        for a, u in sites._liens(d, url):
            q = urlsplit(u)
            if q.hostname == p.hostname and q.path.rstrip("/") == v and not q.query and mots(sites._dit(a) or a.get("title") or ""):
                return u
    return None


def _nom_sur(t, n):
    """Un titre écrit par un site devient un nom de fichier : ni dossier, ni nom caché."""
    from .fichiers import nom_sur
    return nom_sur(t[:n], 180).lstrip(".") or "Livre"


def _nom_piece(n):
    return f"Ch. {int(n):03}" if n == int(n) else f"Ch. {n:05.1f}"


def piece_chapitre(c, credit=""):
    return {"nom": _nom_piece(c["n"]) + ".cbz", "numero": c["n"], "titre": c["titre"][:160], "sorte": "chapitres", "adresses": [c["url"]], "credit": credit}


def _pieces_fichiers(l, titre):
    """Une page de livre : un fichier par livre, dans le meilleur format ; des dizaines de MP3 font un seul livre audio."""
    if any(f in EXT_AUDIO for f, _ in l):  # à côté d'un livre audio, les PDF sont ses pochettes ; et le livre d'un seul tenant vaut mieux que ses pistes
        l = [(f, u) for f, u in l if f != "pdf"]
        l = [(f, u) for f, u in l if f not in EXT_AUDIO or f == "m4b"] if any(f == "m4b" for f, _ in l) else l
    sons = [u for f, u in l if f in EXT_AUDIO and f != "m4b"]
    r = []
    if len(sons) > 1:
        r.append({"nom": _nom_sur(titre, 100) + ".zip", "numero": None, "titre": f"{len(sons)} pistes", "sorte": "pistes", "adresses": sons[:1500]})
    vus = {}
    for f, u in l:
        if f == "torrent" or len(sons) > 1 and u in sons:
            continue
        nom = unquote(urlsplit(u).path.rsplit("/", 1)[-1])
        nom = re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", nom if re.search(rf"\.{f}$", nom, re.I) else f"{titre}.{f}").strip()[-140:]
        c = norm(nom.rsplit(".", 1)[0])
        rang = flux.ORDRE.index(f) if f in flux.ORDRE else 50
        if c not in vus or rang < vus[c][0]:
            vus[c] = (rang, {"nom": nom, "numero": None, "titre": "", "sorte": "fichier", "adresses": [u]})
    return r + [p for _, p in vus.values()]


async def lire(client, src, url):
    """Ce qu'il y a à prendre à cette adresse : {sorte, titre, image, langue, resume, auteurs, pieces, page, choisi}."""
    if url.startswith("magnet:"):
        m = re.search(r"[?&]dn=([^&]+)", url)
        return {"sorte": "torrent", "titre": unquote(m[1]).replace("+", " ")[:200] if m else "Torrent", "image": None, "langue": None, "resume": "", "auteurs": [], "pieces": [], "page": None, "torrent": url}
    if x := await enligne.lire(client, url):
        return x
    for rendu in (False, True):
        if rendu and not nuage.pour(src):
            break
        b, ou, fichier, t = await sites._ouvrir(client, src, url, rendu)
        if fichier:
            nom = unquote(urlsplit(ou).path.rsplit("/", 1)[-1])
            if fichier[0] == "torrent":
                return {"sorte": "torrent", "titre": nom.rsplit(".", 1)[0], "image": None, "langue": None, "resume": "", "auteurs": [], "pieces": [], "page": None, "torrent": url}
            f = fichier[0] or next((e for e in EXT_LIVRE + EXT_BD + EXT_AUDIO if nom.lower().endswith("." + e)), None)
            if not f:
                raise Illisible("cette adresse donne un fichier que Tomarr ne sait pas ranger")
            titre = re.sub(r"[_.+]+", " ", nom.rsplit(".", 1)[0]).strip() or "Livre"
            return {"sorte": "fichiers", "titre": titre, "image": None, "langue": None, "resume": "", "auteurs": [], "page": url, "pieces": _pieces_fichiers([(f, url)], titre)}
        d, brut = sites._doc(b, t), _brut(b, t)
        r = {**_fiche(d, ou), "page": ou, "genre": _genre(d, ou)}
        l, im, fi = await liste(client, src, d, ou), images(brut, ou), sites._fichiers(d, ou)
        p = urlsplit(ou)
        m = RE_REQ.search("?" + p.query) or RE_URL.search(p.path) or (RE_FIN.search(p.path) if len(im) > 3 else None)
        if m and len(im) > 2:  # un chapitre : lui seul est coché, les autres restent à portée
            n = next((c["n"] for c in l if c["url"].rstrip("/") == ou.split("#")[0].rstrip("/")), _nombre(m[1]))
            if s := _la_serie(d, ou):  # la page de la série connaît tous les chapitres, et porte le vrai titre
                try:
                    b2, ou2, f2, t2 = await sites._ouvrir(client, src, s, rendu)
                    if not f2 and len(l2 := await liste(client, src, d2 := sites._doc(b2, t2), ou2)) > 1 and any(c["n"] == n for c in l2):
                        return {**_fiche(d2, ou2), "page": ou2, "genre": _genre(d2, ou2) or r["genre"], "sorte": "chapitres", "choisi": n, "pieces": [piece_chapitre(c, p.hostname) for c in l2]}
                except (Illisible, httpx.HTTPError):
                    pass
            if RE_TXT.match(r["titre"]) and (nom := _meta(d, "og:site_name")):
                r["titre"] = nom
            l = l if len(l) > 1 and any(c["n"] == n for c in l) else [{"n": n, "titre": "", "url": ou}]
            return {**r, "sorte": "chapitres", "choisi": n, "incomplet": True, "pieces": [piece_chapitre(c, p.hostname) for c in l]}
        if fi and all(f == "torrent" for f, _ in fi) and len(l) < 3:
            return {**r, "sorte": "torrent", "pieces": [], "torrent": fi[0][1]}
        if fi and len(fi) >= len(l):
            return {**r, "sorte": "fichiers", "pieces": _pieces_fichiers(fi, r["titre"])}
        if l and (len(l) > 1 or len(im) < 3):
            return {**r, "sorte": "chapitres", "pieces": [piece_chapitre(c, p.hostname) for c in l]}
        if len(im) > 2:
            return {**r, "sorte": "chapitres", "seul": True, "pieces": [{**piece_chapitre({"n": 1, "titre": "", "url": ou}, p.hostname), "nom": _nom_sur(r["titre"], 100) + ".cbz", "numero": None}]}
        x = {"titre": r["titre"], "auteur": "", "page": ou, "fichiers": [], "taille": None}
        await sites._suivre(client, src, x)
        if fi := [y for y in x["fichiers"] if y[0] != "torrent"]:
            return {**r, "sorte": "fichiers", "pieces": _pieces_fichiers(fi, r["titre"])}
        if x["fichiers"]:
            return {**r, "sorte": "torrent", "pieces": [], "torrent": x["fichiers"][0][1]}
    raise Illisible("je ne trouve à cette adresse ni chapitres, ni pages, ni livre à télécharger. Essaie avec la page de la série, ou celle d'un chapitre")
