"""Bibliothèques libres : des livres du domaine public ou offerts par leurs auteurs, en téléchargement direct."""
import asyncio
import hashlib
import re
import ssl
import tempfile
import time
import zipfile
from urllib.parse import quote, unquote

import httpx
from defusedxml import ElementTree

from . import catalogues, flux
from .sources import oeuvre, propre
from .texte import norm

SITES = {
    "ebooksgratuits": {"nom": "Ebooks libres et gratuits", "langue": "fr-FR", "famille": "livre", "essai": "germinal", "page": "https://www.ebooksgratuits.com"},
    "wikisource": {"nom": "Wikisource", "langue": "fr-FR", "famille": "livre", "essai": "salammbô", "page": "https://fr.wikisource.org"},
    "bnr": {"nom": "Bibliothèque numérique romande", "langue": "fr-FR", "famille": "livre", "essai": "confessions", "page": "https://ebooks-bnr.com"},
    "efele": {"nom": "ÉFÉLÉ", "langue": "fr-FR", "famille": "livre", "essai": "immémoriaux", "page": "https://efele.net/ebooks/"},
    "gloubik": {"nom": "Gloubik", "langue": "fr-FR", "famille": "livre", "essai": "seigneur", "page": "https://livres.gloubik.info"},
    "framabook": {"nom": "Framabook", "langue": "fr-FR", "famille": "dessin", "essai": "grise bouille", "page": "https://archives.framabook.org"},
    "pepper": {"nom": "Pepper et Carrot", "langue": "fr-FR", "famille": "dessin", "essai": "pepper et carrot", "page": "https://www.peppercarrot.com/fr/"},
    "audiocite": {"nom": "Audiocité", "langue": "fr-FR", "famille": "audio", "essai": "candide", "page": "https://www.audiocite.net"},
    "archive": {"nom": "Internet Archive", "langue": "fr-FR", "famille": "audio", "essai": "maupassant", "page": "https://archive.org/details/audio_bookspoetry"},
    "gutenberg": {"nom": "Projet Gutenberg", "langue": "en-US", "famille": "livre", "essai": "dracula", "page": "https://www.gutenberg.org"},
    "librivox": {"nom": "LibriVox", "langue": "en-US", "famille": "audio", "essai": "germinal", "page": "https://librivox.org"},
}
HOTES = (".ebooksgratuits.com", ".gutenberg.org", ".archive.org", ".ws-export.wmcloud.org", ".ebooks-bnr.com", ".efele.net", ".gloubik.info", ".framabook.org", ".peppercarrot.com", ".audiocite.net")
PAGES = (".ebooks-bnr.com", ".efele.net", ".gloubik.info", ".audiocite.net")  # ici le lien est la page du livre : le fichier s'y trouve
MAXI = 4 * 1024 ** 3
A = "{http://www.w3.org/2005/Atom}"
LANGUES = {"french": "fr", "fr": "fr", "english": "en", "en": "en"}


def convient(ident, genre):
    """Un catalogue n'est interrogé que pour ce qu'il a."""
    f = SITES[ident]["famille"]
    return f == genre if f in ("audio", "livre") and ident != "framabook" else genre == "bd" or ident == "framabook" and genre == "livre"


def lister():
    return [{"id": k, "nom": s["nom"], "langue": s["langue"], "acces": "libre", "livres": True, "lien": s["page"]} for k, s in SITES.items()]


def texte(o):
    """Ces catalogues cherchent dans les titres : l'auteur y ferait perdre le livre."""
    if re.fullmatch(r"librivox:[\w.-]+|libre:pepper", o.get("id") or ""):
        return f"{o['id']}|{o['titre']}"
    t = o.get("sous_titre") or o.get("titre") or o.get("serie") or ""
    t = re.split(r"\s+[-–:(]\s*|\s*:\s+", t)[0]
    return re.sub(r"\s+", " ", re.sub(r"[’'`´\"«»!?:;,()\[\]]", " ", t)).strip()


def _nom(auteur):
    p = [x.strip() for x in (auteur or "").split(",")]
    return " ".join([*p[1:], p[0]]).strip() if len(p) == 2 else (auteur or "").strip()


def _version(titre, auteur, langue, forme, lien, page):
    return {"titre": re.sub(r"\s+", " ", f"{titre.strip()}{' - ' + auteur if auteur else ''} [{forme}]"), "taille": None, "sources": None, "pairs": None,
            "lien": lien, "page": page, "date": None, "langue_site": langue, "direct": True}


async def chercher(client, ident, q):
    if not q:
        return []
    if m := re.fullmatch(r"librivox:([\w.-]+)\|(.+)", q):  # choisi sur le rayon : on sait déjà quel enregistrement prendre
        return [_direct_librivox(m[1], m[2])] if ident == "librivox" else []
    if q.startswith("libre:pepper|"):
        q = "pepper et carrot" if ident == "pepper" else ""
    if ident in ("wikisource", "bnr", "efele", "gloubik", "audiocite"):
        l = await catalogues.chercher(client, "audiocite" if ident == "audiocite" else "noslivres", ident, q)
        return [_version(x["titre"], x["auteur"], "fr", x["forme"], x["lien"], x["page"]) for x in l]
    if ident == "framabook":
        return [_version(x["titre"], x["auteur"], "fr", x["forme"], x["lien"], x["page"]) for x in catalogues.offertes(q)]
    if ident == "pepper":
        p = catalogues.PEPPER
        return [_version(p["titre"], p["auteur"], "fr", p["forme"], p["lien"], p["page"])] if {"pepper", "carrot"} <= set(norm(q).split()) else []
    return await {"ebooksgratuits": _ebooksgratuits, "gutenberg": _gutenberg, "librivox": _librivox, "archive": _archive}[ident](client, q)


async def _ebooksgratuits(client, q):
    # leur moteur plante sur les accents et ne connaît que l'apostrophe courbe : on envoie les mots nus
    r = await client.get("https://www.ebooksgratuits.com/opds/feed.php", params={"mode": "search", "query": norm(q)})
    r.raise_for_status()
    l = []
    for e in ElementTree.fromstring(r.content).iter(A + "entry"):
        liens = {x.get("type"): x.get("href") for x in e.iter(A + "link") if "acquisition" in (x.get("rel") or "")}
        for genre, forme in (("application/epub+zip", "EPUB"), ("application/pdf", "PDF")):
            if liens.get(genre):
                l.append(_version(e.findtext(A + "title") or "", _nom(e.findtext(f"{A}author/{A}name")), "fr", forme, liens[genre], e.findtext(A + "id")))
                break
    return l


async def _gutenberg(client, q):
    r = await client.get("https://www.gutenberg.org/ebooks/search.opds/", params={"query": q})
    r.raise_for_status()
    l = []
    for e in ElementTree.fromstring(r.content).iter(A + "entry"):
        m = re.search(r"/ebooks/(\d+)\.opds", e.findtext(A + "id") or "")
        if not m:
            continue
        t = (e.findtext(A + "title") or "").strip()
        k = re.search(r"\s*\(([A-Z][a-z]+)\)$", t)  # « Germinal (French) » ; sans mention, c'est de l'anglais
        l.append(_version(t[:k.start()] if k else t, e.findtext(A + "content") or "", LANGUES.get(k[1].lower(), "autre") if k else "en", "EPUB",
                          f"https://www.gutenberg.org/ebooks/{m[1]}.epub3.images", f"https://www.gutenberg.org/ebooks/{m[1]}"))
    return l


async def _librivox(client, q):
    r = await client.get("https://librivox.org/api/feed/audiobooks", params={"title": "^" + q, "format": "json", "limit": 30})
    if r.status_code == 404:  # sa façon de dire « aucun résultat »
        return []
    r.raise_for_status()
    l = []
    for b in r.json().get("books") or []:
        m = re.match(r"https?://(?:www\.)?archive\.org/compress/([\w.-]+)/", b.get("url_zip_file") or "")
        if not m:
            continue
        a = " ".join(f"{x.get('first_name') or ''} {x.get('last_name') or ''}".strip() for x in (b.get("authors") or [])[:1])
        l.append(_version(re.sub(r"\s*\((French|English)[^)]*\)$", "", b["title"]), a, LANGUES.get((b.get("language") or "").lower(), "autre"), "MP3",
                          f"https://archive.org/compress/{m[1]}/formats=64KBPS%20MP3&file=/{m[1]}.zip", b.get("url_librivox") or None))
    return l


async def _archive(client, q):
    """Les livres audio d'Internet Archive, seulement ceux qui affichent une licence libre ou le domaine public. LibriVox y est aussi, mais il a déjà sa place."""
    m = [x for x in norm(q).split() if len(x) > 1]
    if not m:
        return []
    cherche = " AND ".join(f"(title:{x} OR creator:{x})" for x in m[:8])
    r = await client.get("https://archive.org/advancedsearch.php", timeout=20, params=[
        ("q", f"mediatype:audio AND {cherche} AND licenseurl:(*creativecommons* OR *publicdomain*) AND -collection:librivoxaudio AND (subject:(audiobook OR audiobooks OR audiolivre OR \"livre audio\" OR \"audio book\" OR litterature OR literature) OR collection:audio_bookspoetry)"),
        *(("fl[]", x) for x in ("identifier", "title", "creator", "language", "subject")), ("rows", 12), ("sort[]", "downloads desc"), ("output", "json")])
    r.raise_for_status()

    async def un(d):
        x = await client.get(f"https://archive.org/metadata/{d['identifier']}/files", timeout=20)
        x.raise_for_status()
        formes = {}
        for f in x.json().get("result") or []:
            if (f.get("name") or "").lower().endswith((".mp3", ".m4b")):
                formes[f.get("format")] = formes.get(f.get("format"), 0) + 1
        bonne = next((f for f in ("128Kbps MP3", "VBR MP3", "64Kbps MP3", "128KBPS MP3", "64KBPS MP3", *formes) if f in formes and "M3U" not in f), None)
        if not bonne:
            return None
        premier = lambda v: re.sub(r"\s+", " ", str((v[0] if isinstance(v, list) and v else v) or "")).strip()
        dite, sujets = premier(d.get("language")).lower(), norm(" ".join(d["subject"]) if isinstance(d.get("subject"), list) else str(d.get("subject") or ""))
        langue = "fr" if dite[:2] == "fr" else "en" if dite[:2] == "en" else "autre" if dite else "fr" if re.search(r"livres? audio|audio ?livres?|litterature audio|francais|\bfrench\b", sujets) else None  # rien d'écrit : on ne sait pas
        titre, qui = premier(d.get("title")), _nom(premier(d.get("creator")).split(";")[0])
        return _version(titre, "" if norm(qui) in norm(titre) else qui, langue, "MP3",
                        f"https://archive.org/compress/{d['identifier']}/formats={quote(bonne.upper())}&file=/{d['identifier']}.zip", f"https://archive.org/details/{d['identifier']}")
    l = await asyncio.gather(*(un(d) for d in r.json()["response"]["docs"][:8] if re.fullmatch(r"[\w.-]+", d.get("identifier") or "")), return_exceptions=True)
    return [x for x in l if x and not isinstance(x, BaseException)]


# « Comte de Monte-Cristo, Le » ou « Les Misérables, tome 1 »
RE_VERSION = re.compile(r"\s*\((?:french|version|v\.|bnd|abr)[^)]*\)\s*$", re.I)


async def rayon_librivox(lire, page):
    """Les enregistrements français les plus téléchargés de LibriVox, sans les bibles ni les recueils sans nom."""
    j = await lire("https://archive.org/advancedsearch.php", 3 * 86400, params={"q": "collection:librivoxaudio AND language:(French OR fre OR fra)", "fl[]": ["identifier", "title", "creator", "description"],
                                                                            "rows": 320, "page": 1, "output": "json", "sort[]": "downloads desc"})
    l, vus = [], set()
    for d in j["response"]["docs"]:
        auteur = d.get("creator") or ""
        auteur = re.sub(r"\s+", " ", _nom((auteur[0] if isinstance(auteur, list) else auteur).split(";")[0]))
        t = RE_VERSION.sub("", re.sub(r"\s+", " ", d["title"])).strip()
        t = re.sub(r"^L'\s+", "L'", re.sub(r"^(.*), (L[ea]s?|L'|Une?|Des)(?=,|$)", lambda m: f"{m[2]} {m[1]}", t)).strip()
        k = re.sub(r"\W+", "", re.sub(r",? tome.*$", "", t, flags=re.I).lower())
        if not auteur or re.search(r"\b(bible|evangile|évangile|[ée]p[iî]tres?|segond|fillion|compilation|various|anonymous|collection)\b", f"{t} {auteur}", re.I) or k in vus or len(t) > 90:
            continue
        vus.add(k)
        r = d.get("description") or ""
        l.append(oeuvre(id="librivox:" + d["identifier"], source="LibriVox", genre="audio", titre=t[0].upper() + t[1:], auteurs=[auteur], lecteurs=["des bénévoles"], editeur="LibriVox",
                        image=f"https://archive.org/services/img/{d['identifier']}", resume=propre(r[0] if isinstance(r, list) else r)[:1500]))
    return l[(page - 1) * 40:page * 40], len(l) > page * 40


_FB = "https://archives.framabook.org/wordpress/wp-content/uploads/"
IMAGES = {"Grise Bouille": _FB + "2016/03/grisebouillePremCouv.png", "GKND, l'intégrale": _FB + "2019/09/gknd_integralecouv1.jpg", "Working Class Heroic Fantasy": _FB + "2018/06/couverture_framabook_petite.png"}
RESUMES = {
    "Grise Bouille": "Le blog dessiné de Gee : la politique, l'informatique, la science et le quotidien passés à la moulinette, avec autant de mauvaise foi que de documentation. Quatre recueils offerts sous licence libre.",
    "GKND, l'intégrale": "La vie d'une bande de geeks, entre logiciels libres, jeux de rôle et administration système. L'intégrale des bandes dessinées de Gee, offerte sous licence libre.",
    "Working Class Heroic Fantasy": "Dans un monde de fantasy où les orcs pointent à l'usine, Barne Mustii, employé de bureau sans histoire, se retrouve mêlé à une révolte. Un roman de Gee, offert sous licence libre."}


def _direct_librivox(ident, titre):
    return _version(titre, "", "fr", "MP3", f"https://archive.org/compress/{ident}/formats=64KBPS%20MP3&file=/{ident}.zip", f"https://archive.org/details/{ident}")


def contenu(v):
    """La même forme qu'un torrent lu, pour que la suite n'ait pas à faire la différence."""
    e = v.get("forme") or next((e for m, e in (("[MP3]", "zip"), ("[PDF]", "pdf"), ("[CBZ]", "cbz")) if m in v["titre"]), "epub")
    nom = re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", re.sub(r"\s*\[\w+\]$", "", v["titre"])).strip()[:120] or "livre"
    return {"direct": v["lien"], "hash": "direct-" + hashlib.sha1(v["lien"].encode()).hexdigest()[:20], "nom": nom,
            "fichiers": [{"index": 0, "nom": f"{nom}.{e}", "taille": 0, "bourrage": False}]}


def permis(url):
    u = httpx.URL(url)
    return u.scheme == "https" and ("." + u.host).endswith(HOTES)


def traine(debut, n):
    """Moins de deux kilo-octets par seconde pendant dix minutes : ce téléchargement ne finira jamais, et il tient la place d'un autre."""
    if (s := time.monotonic() - debut) > 600 and n < 2000 * s:
        raise ValueError("ce site est trop lent, le téléchargement n'avance plus")


async def telecharger(client, url, cible, avance, src=None):
    """Télécharge un fichier de ces bibliothèques ou d'une source que tu as ajoutée (`src`), et de nulle part ailleurs."""
    sienne = src if src and src["type"] in flux.TYPES else None
    if not sienne and url == catalogues.PEPPER["lien"]:
        return await _assembler(client, await catalogues.episodes(client), cible, avance)
    lue, eu = False, cible.stat().st_size if cible.exists() else 0  # déjà reçu avant une coupure ou un redémarrage : on demande la suite
    for _ in range(6):
        if not (await flux.permis(sienne, url) if sienne else permis(url)):
            raise ValueError("adresse refusée")
        async with client.stream("GET", url, timeout=httpx.Timeout(120, connect=15), auth=sienne and flux.acces(sienne, url) or httpx.USE_CLIENT_DEFAULT, headers={"Range": f"bytes={eu}-", "Accept-Encoding": "identity"} if eu else None) as r:
            if eu and r.status_code == 416:  # rien après : tout était déjà là
                if (m := re.search(r"/(\d+)$", r.headers.get("content-range") or "")) and int(m[1]) != eu:
                    eu = 0
                    continue
                return
            if r.is_redirect:
                url = str(r.url.join(r.headers["location"]))
                if url.startswith("http://") and not sienne:
                    url = "https://" + url[7:]
                continue
            r.raise_for_status()
            if "html" in r.headers.get("content-type", ""):
                if sienne or lue or not ("." + r.url.host).endswith(PAGES):
                    raise ValueError("le site a renvoyé une page web au lieu du livre")
                b, lue = b"", True
                async for x in r.aiter_bytes():
                    b += x
                    if len(b) > 3_000_000:
                        break
                l = [x for x in catalogues.dans_la_page(str(r.url), b.decode(r.encoding or "utf-8", "replace")) if permis(x)]
                if not l:
                    raise ValueError("le fichier n'est plus sur la page du livre")
                if len(l) > 1 or str(cible).endswith(".zip") and not l[0].lower().endswith(".zip"):
                    break
                url = l[0]
                continue
            suite = eu and r.status_code == 206 and (r.headers.get("content-range") or "").startswith(f"bytes {eu}-")
            n = eu if suite else 0
            total = n + int(r.headers["content-length"]) if r.headers.get("content-length") else 0
            with open(cible, "ab" if suite else "wb") as f:
                debut, deja = time.monotonic(), n
                async for b in r.aiter_bytes(1 << 18):
                    n += len(b)
                    if n > MAXI:
                        raise ValueError("fichier trop gros")
                    traine(debut, n - deja)
                    f.write(b)
                    avance(n, total)
            if total and n < total and "content-encoding" not in r.headers:
                raise ValueError("téléchargement coupé en route")
            return
    else:
        raise ValueError("trop de redirections")
    await _assembler(client, l, cible, avance)


async def _assembler(client, l, cible, avance):
    """Des chapitres ou des pages séparés, réunis dans une seule archive, dans l'ordre."""
    recus = 0

    async def un(url, f, k):
        n = 0
        for _ in range(6):
            if not permis(url):
                raise ValueError("adresse refusée")
            async with client.stream("GET", url, timeout=httpx.Timeout(120, connect=15)) as r:
                if r.is_redirect:
                    url = str(r.url.join(r.headers["location"]))
                    url = "https://" + url[7:] if url.startswith("http://") else url
                    continue
                r.raise_for_status()
                if "html" in r.headers.get("content-type", ""):
                    raise ValueError("le site a renvoyé une page web au lieu d'un chapitre")
                debut = time.monotonic()
                async for b in r.aiter_bytes(1 << 18):
                    n += len(b)
                    if recus + n > MAXI:
                        raise ValueError("fichier trop gros")
                    traine(debut, n)
                    f.write(b)
                    avance(recus + n, (recus + n) * len(l) // (k + 1))
                return n
        raise ValueError("trop de redirections")
    with zipfile.ZipFile(cible, "w", zipfile.ZIP_STORED, allowZip64=True) as z:
        for k, url in enumerate(l):
            for essai in range(4):  # une coupure au milieu de deux cents pages ne fait pas tout recommencer
                with tempfile.SpooledTemporaryFile(16 << 20, dir=cible.parent) as f:
                    try:
                        n = await un(url, f, k)
                    except (httpx.TransportError, ssl.SSLError):
                        if essai == 3:
                            raise ValueError("le site coupe la connexion") from None
                        await asyncio.sleep(2 * essai + 1)
                        continue
                    f.seek(0)
                    nom = re.sub(r"[^\w.-]+", " ", unquote(httpx.URL(url).path.rsplit("/", 1)[-1]))[-100:]
                    with z.open(zipfile.ZipInfo(f"{k + 1:03} {nom}", (2026, 1, 1, 0, 0, 0)), "w", force_zip64=True) as s:
                        while b := f.read(1 << 20):
                            s.write(b)
                    recus += n
                    break


async def rayon_libre(genre):
    """Les bandes dessinées et les romans que leurs auteurs donnent, sous licence libre."""
    p = catalogues.PEPPER
    l = [oeuvre(id="libre:pepper", source="Licence libre", genre="bd", titre=p["titre"], auteurs=[p["auteur"]], editeur="peppercarrot.com", image="https://www.peppercarrot.com/0_sources/ep01_Potion-of-Flight/low-res/fr_Pepper-and-Carrot_by-David-Revoy_E01.jpg",
                resume="Pepper, une jeune sorcière, et son chat Carrot vivent dans un monde de potions, de créatures et de rivalités entre écoles de magie. Tous les épisodes en français, dessinés par David Revoy et offerts sous licence libre.")] if genre == "bd" else []
    for x in catalogues.OFFERTES:
        if x["genre"] == genre and x["numero"] in (None, 1):
            s = bool(x["serie"])
            l.append(oeuvre(id="libre:" + norm(x["serie"] or x["titre"]).replace(" ", "-"), source="Licence libre", genre=genre, serie=x["serie"], titre=x["serie"] or x["titre"], est_serie=s, total=4 if s else None, etat="Terminée" if s else None,
                            auteurs=[x["auteur"]], editeur="Framabook", image=IMAGES.get(x["serie"] or x["titre"]), resume=RESUMES.get(x["serie"] or x["titre"], "")))
    return l
