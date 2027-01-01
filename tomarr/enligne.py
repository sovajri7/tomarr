"""Les sites de lecture en ligne que Tomarr sait interroger : WEBTOON, par ses pages publiques, et MangaDex, par l'interface qu'il ouvre à tous.
MangaDex demande qu'on le cite, ainsi que l'équipe qui a traduit : c'est écrit dans chaque fichier. MANGA Plus brouille ses images ; Tomarr n'y touche pas et garde le lien de lecture."""
import asyncio
import hashlib
import re
import time
from datetime import datetime, timezone
from urllib.parse import urljoin, urlsplit

import httpx
from lxml import html

from . import adultes, base, flux, homonymie, releve
from .flux import Illisible
from .texte import couverture, mots

JOUR = 86400
SITES = {
    "webtoon": {"nom": "WEBTOON", "langue": "fr-FR", "page": "https://www.webtoons.com/fr/", "essai": "tower of god", "genres": ("webtoon",)},
    "mangadex": {"nom": "MangaDex", "langue": "", "page": "https://mangadex.org/", "essai": "one piece", "genres": ("webtoon", "manga")},
}
API = "https://api.mangadex.org"
RE_WEBTOON = re.compile(r"^https?://(?:www\.|m\.)?webtoons\.com/([a-z]{2}(?:-[a-z]+)?)/([\w-]+)/([\w-]+)/", re.I)
RE_MANGADEX = re.compile(r"^https?://(?:www\.)?mangadex\.org/(title|manga|chapter)/([0-9a-f-]{36})", re.I)
JAMAIS = {"Loli", "Shota"}
LONGUE = {"ko", "zh", "zh-hk"}  # lus en bande verticale, et découpés en chapitres plutôt qu'en tomes
_souffle = {}  # MangaDex : une demande tous les quarts de seconde, et une liste de pages toutes les 1,6 s
_files = {}


def lister():
    return [{"id": k, "nom": s["nom"], "langue": s["langue"], "acces": "ligne", "livres": True, "lien": s["page"]} for k, s in SITES.items()]


def convient(ident, genre):
    return genre in SITES[ident]["genres"]


async def _doucement(quoi, ecart):
    async with _files.setdefault(quoi, asyncio.Lock()):
        attente = _souffle.get(quoi, 0) + ecart - time.monotonic()
        if attente > 0:
            await asyncio.sleep(attente)
        _souffle[quoi] = time.monotonic()


def _version(titre, suite, langue, lien, page, date=None):
    return {"titre": f"{titre} {suite} {'FR' if langue == 'fr' else 'EN'} [CBZ]", "taille": None, "sources": None, "pairs": None, "lien": lien, "page": page, "date": date, "langue_site": langue, "direct": True, "forme": "cbz", "en_ligne": True}


def _etendue(l):
    a, b = l[0], l[-1]
    return f"{a:g}" if a == b else f"{int(a)}-{int(b)}"


def _proche(cherches, noms):
    """Le nom de la série qui répond le mieux à l'un des noms cherchés, ou None. « Solo Leveling: Ragnarok » n'est pas « Solo Leveling »."""
    c, n = max(((c, n) for c in cherches for n in noms), key=lambda x: min(couverture(*x), couverture(x[1], x[0])), default=("", ""))
    return n if n and couverture(c, n) >= 0.99 and couverture(n, c) >= (0.75 if len(cherches) == 1 else 0.99) else None


# ---------- WEBTOON ----------
async def _catalogue(client, langue, frais=False):
    """Toutes les séries originales d'une langue : [[titre, adresse, affiche, auteurs]]. Relu une fois par jour en fond (`frais`) ; leur recherche, elle, ne veut pas des programmes.
    La page « Originals » n'en montre que la moitié : les pages par genre les ont toutes."""
    cle = "webtoon catalogue3 " + langue
    l = base.cache_lire(cle)
    if l is not None and not (frais and base.cache_lire(cle + " frais") is None):
        return l
    r = {}

    def comprendre(contenu):
        d = html.document_fromstring(contenu, parser=html.HTMLParser(encoding="utf-8"))
        for a in d.xpath("//a[@data-title-no and contains(@href, 'title_no=')]"):
            dire = lambda c: next((t for e in a.find_class(c) if (t := re.sub(r"\s+", " ", e.text_content()).strip())), "")
            if t := dire("title"):
                r[a.get("data-title-no")] = [t, a.get("href"), next((i.split("?")[0] for i in a.xpath(".//img/@src") if ".pstatic.net/" in i), None), dire("author") or (r.get(a.get("data-title-no")) or [0, 0, 0, ""])[3]]
        return sorted({m[1] for h in d.xpath("//a/@href") if (m := re.search(rf"/{langue}/genres/([a-z_-]+)(?:\?|$)", h))})

    async def lire(page):
        x = await flux.suivre(client, f"https://www.webtoons.com/{langue}/{page}", timeout=25)
        x.raise_for_status()
        await asyncio.sleep(0.4)
        return await asyncio.to_thread(comprendre, x.content)
    for g in await lire("genres"):
        await lire("genres/" + g)
    if not r:  # leur rangement a changé : la moitié vaut mieux que rien
        await lire("originals")
        await lire("originals/complete")
    if len(r) < len(l or ()) / 2:
        return l
    if r:
        base.cache_ecrire(cle, list(r.values()), 7 * JOUR)
        base.cache_ecrire(cle + " frais", 1, JOUR)
    return list(r.values())


async def _episodes(client, url):
    """[{n, titre, url, quand}] : les épisodes en accès libre, numérotés comme sur le site, d'un bout à l'autre des saisons."""
    m, no = RE_WEBTOON.match(url), re.search(r"title_no=(\d+)", url)
    if not m or not no:
        raise Illisible("colle l'adresse de la page de la série sur WEBTOON")
    sorte = "canvas" if m[2].lower() in ("canvas", "challenge") else "webtoon"
    x = await client.get(f"https://m.webtoons.com/api/v1/{sorte}/{no[1]}/episodes", params={"pageSize": 99999}, timeout=25)
    if x.status_code == 404:
        raise Illisible("WEBTOON ne connaît pas cette série")
    x.raise_for_status()
    l = ((x.json().get("result") or {}).get("episodeList")) or []
    return [{"n": e["episodeNo"], "titre": (e.get("episodeTitle") or "")[:160], "url": urljoin("https://www.webtoons.com/", e["viewerLink"]), "quand": (e.get("exposureDateMillis") or 0) / 1000}
            for e in sorted(l, key=lambda e: e["episodeNo"]) if e.get("viewerLink")]


async def _webtoon(client, noms):
    r = []
    for langue in ("fr", "en"):
        for titre, url, qui in [(t, u, a) for t, u, _, a in await _catalogue(client, langue) if _proche(noms, [t])][:2]:
            if l := await _episodes(client, url):
                no = re.search(r"title_no=(\d+)", url)
                r.append(_version(titre, "Chp " + _etendue([e["n"] for e in l]), langue, url, url, datetime.fromtimestamp(l[-1]["quand"], timezone.utc).isoformat() if l[-1]["quand"] else None)
                         | {"fiche": {"id": f"webtoon:{no[1]}" if no else "", "genre": "webtoon", "auteurs": _signataires(qui)}})
    return r


def _signataires(qui):
    return [x.strip() for x in (qui or "").split(" / ") if x.strip()][:3]


# ---------- MangaDex ----------
async def _api(client, chemin, params=()):
    releve.verifier("api.mangadex.org")
    for essai in range(3):
        await _doucement("api", 0.25)
        try:
            x = await client.get(API + chemin, params=list(params), timeout=25)
        except httpx.HTTPError:
            releve.noter("api.mangadex.org", False)
            raise
        if x.status_code == 429 and essai < 2:
            await asyncio.sleep(min(60, max(2, int(x.headers.get("x-ratelimit-retry-after") or 0) - time.time())))
            continue
        break
    if x.status_code == 404:
        raise Illisible("MangaDex ne connaît pas cette adresse")
    releve.noter("api.mangadex.org", x.status_code < 500)
    x.raise_for_status()
    return x.json()


def _auteurs(m):
    return list(dict.fromkeys(x["attributes"]["name"] for x in m.get("relationships") or [] if x["type"] == "author" and x.get("attributes")))[:3]


def _limites(x):
    return [("contentRating[]", c) for c in ("safe", "suggestive", "erotica", *(("pornographic",) if x else ()))]


def _noms(a):
    return list(dict.fromkeys(t.strip() for d in [a["title"], *(a.get("altTitles") or [])] for t in d.values() if t and t.strip()))


def _nom_vendu(a):
    """Le nom français s'il y en a un, sinon l'anglais, sinon celui de la fiche."""
    d = [a["title"], *(a.get("altTitles") or [])]
    return next((x[l] for l in ("fr", "en") for x in d if x.get(l)), None) or next(iter(a["title"].values()), "Sans titre")


def interdit(a):
    return bool(JAMAIS & {t["attributes"]["name"].get("en") for t in a.get("tags") or []})


def _en_bande(a):
    return a.get("originalLanguage") in LONGUE or any(t["attributes"]["name"].get("en") == "Long Strip" for t in a.get("tags") or [])


async def _chapitres(client, ident, langue, x):
    """[{n, tome, titre, url, credit}] : un seul exemplaire de chaque chapitre, de l'équipe qui en a traduit le plus."""
    l, vu = [], 0
    while True:
        j = await _api(client, f"/manga/{ident}/feed", [("limit", 500), ("offset", vu), ("translatedLanguage[]", langue), ("order[chapter]", "asc"), ("includes[]", "scanlation_group"), ("includeExternalUrl", 0), *_limites(x)])
        l += j.get("data") or []
        vu += 500
        if vu >= (j.get("total") or 0) or vu >= 5000:
            break
    combien, par = {}, {}
    for c in l:
        a = c["attributes"]
        if not a.get("pages") or a.get("externalUrl") or a.get("isUnavailable"):
            continue
        c["equipe"] = ", ".join(r["attributes"]["name"] for r in c["relationships"] if r["type"] == "scanlation_group" and r.get("attributes")) or "sans équipe"
        combien[c["equipe"]] = combien.get(c["equipe"], 0) + 1
        try:
            n = float(a["chapter"]) if a.get("chapter") else 1.0 if len(l) == 1 else None
        except ValueError:
            n = None
        if n is not None:
            par.setdefault(int(n) if n == int(n) else n, []).append(c)
    par = _sans_annonces(par)
    r = []
    for n in sorted(par):
        c = max(par[n], key=lambda c: (combien[c["equipe"]], c["attributes"].get("publishAt") or ""))
        r.append({"n": n, "tome": c["attributes"].get("volume"), "titre": c["attributes"].get("title") or "", "url": f"https://mangadex.org/chapter/{c['id']}", "credit": f"MangaDex, {c['equipe']}", "quand": c["attributes"].get("publishAt"), "pages": c["attributes"].get("pages") or 0})
    return r


def _sans_annonces(par):
    """« Fin des publications sur MangaDex » : une équipe qui s'en va poste une image à la place d'un chapitre. Une série faite de planches uniques, elle, reste entière."""
    pages = sorted(max(c["attributes"]["pages"] for c in l) for l in par.values())
    if len(pages) > 2 and pages[len(pages) // 2] < 5:
        return par
    return {n: bons for n, l in par.items() if (bons := [c for c in l if c["attributes"]["pages"] > 3])}


async def _clos(client, ident, t, tomes, dernier):
    """Le dernier tome connu est-il complet ? Oui quand un chapitre le suit, quand la série est finie, ou quand il en a autant que les autres."""
    if max(tomes[t]) < dernier:
        return True
    autres = sorted(len(ns) for u, ns in tomes.items() if u != t)
    if len(autres) > 1 and len(tomes[t]) >= autres[len(autres) // 2]:
        return True
    return (await _api(client, f"/manga/{ident}"))["data"]["attributes"].get("status") in ("completed", "cancelled")


async def _tomes(client, ident, chapitres):
    """{tome: [chapitres]} : seulement les tomes dont aucun chapitre ne manque, d'après ce que MangaDex connaît dans toutes les langues."""
    v = (await _api(client, f"/manga/{ident}/aggregate")).get("volumes") or {}
    v = v if isinstance(v, dict) else {}
    ici = {c["n"]: c for c in chapitres}
    nums = lambda x: {float(c) for c in (x["chapters"] if isinstance(x["chapters"], dict) else {}) if re.fullmatch(r"\d+(?:\.\d+)?", c)}
    v = {int(t) if re.fullmatch(r"\d{1,3}", t) else t: x for t, x in v.items()}
    tous = {t: p for t, x in v.items() if isinstance(t, int) and (p := {n for n in nums(x) if n == int(n)})}
    dernier = max((n for x in v.values() for n in nums(x)), default=0)
    entiers = {}
    for t, pleins in tous.items():  # un bonus « 15.5 » qui manque n'empêche pas de lire le tome
        if pleins <= set(ici) and max(pleins) - min(pleins) + 1 == len(pleins):
            l = [ici[n] for n in sorted(nums(v[t])) if n in ici]
            if sum(c["pages"] for c in l) >= 40 and await _clos(client, ident, t, tous, dernier):
                entiers[t] = l
    return {t: entiers[t] for t in sorted(entiers)}


def _suites(l):
    r = []
    for n in sorted(l):
        if r and n == r[-1][1] + 1:
            r[-1][1] = n
        else:
            r.append([n, n])
    return r


async def _mangadex(client, noms):
    x, r, l = adultes.ouvert(), [], []
    for q in noms[:3]:
        j = await _api(client, "/manga", [("title", q), ("limit", 10), ("order[relevance]", "desc"), ("includes[]", "author"), *_limites(x)])
        l = [(m, n) for m in j.get("data") or [] if not interdit(m["attributes"]) and (n := _proche(noms, _noms(m["attributes"])))]
        if l := [y for y in l if not _a_part(y[0])] or [y for y in l if "colo" in y[1].lower()]:  # l'édition en couleurs, seulement quand c'est bien elle qu'on demande
            break
    l.sort(key=lambda y: "fr" not in (y[0]["attributes"].get("availableTranslatedLanguages") or []))
    fiches = [{"id": f"mangadex:{m['id']}", "genre": "webtoon" if _en_bande(m["attributes"]) else "manga", "auteurs": _auteurs(m), "est_serie": True, "serie": nom, "titre": nom} for m, nom in l]
    homonymie.apprendre(fiches)
    seule = not any(homonymie.autres(fiches[0], f, [f["titre"]]) for f in fiches[1:])
    for (m, nom), fiche in list(zip(l, fiches))[:2 if seule else 4]:  # deux œuvres du même nom : on les lit toutes, l'auteur dira laquelle est la bonne
        a, debut = m["attributes"], len(r)
        for langue in ("fr", "en"):
            if langue not in (a.get("availableTranslatedLanguages") or []) or not (c := await _chapitres(client, m["id"], langue, x)):
                continue
            lien, page = f"mangadex:{m['id']}:{langue}", f"https://mangadex.org/title/{m['id']}"
            if _en_bande(a) or a.get("originalLanguage") in ("fr", "en"):
                ns = [y["n"] for y in c]  # un trou au milieu : seule la première suite compte comme ce que l'on a
                r.append(_version(nom, "Chp " + _etendue(next(iter(_suites([n for n in ns if n == int(n)])), ns) if ns[0] <= 1 else ns), langue, lien + ":ch", page, c[-1]["quand"]))
            else:
                for d, f in _suites(await _tomes(client, m["id"], c)):
                    r.append(_version(nom, f"T{d:02}" if d == f else f"T{d:02} à T{f:02}", langue, f"{lien}:{d}-{f}", page, c[-1]["quand"]))
        r[debut:] = [{**v, "fiche": {k: fiche[k] for k in ("id", "genre", "auteurs")}} for v in r[debut:]]
    return r


def _face(m, large=""):
    f = next((r["attributes"]["fileName"] for r in m.get("relationships") or [] if r["type"] == "cover_art" and r.get("attributes")), None)
    return f"https://uploads.mangadex.org/covers/{m['id']}/{f}{large}" if f else None


A_PART = {"Official Colored", "Fan Colored", "Doujinshi"}


def _a_part(m):
    """Une version mise en couleurs ou un récit d'amateur, rangés sous le même nom que la série : onze tomes de « Blue Exorcist » en couleurs cachaient les trente-quatre vrais."""
    return any(t["attributes"]["name"].get("en") in A_PART for t in m["attributes"].get("tags") or [])


async def _series(client, q, limite=8):
    j = await _api(client, "/manga", [("title", q), ("limit", limite), ("order[relevance]", "desc"), ("includes[]", "cover_art"), ("includes[]", "author"), *_limites(adultes.ouvert())])
    return sorted((m for m in j.get("data") or [] if not interdit(m["attributes"])), key=_a_part)


async def affiches(client, noms):
    """[(adresse, site)] : l'image qui représente cette série sur les deux sites, sous l'un de ses noms."""
    r = []
    for q in noms[:3]:
        if r := [(_face(m), "MangaDex") for m in await _series(client, q) if _face(m) and _proche(noms, _noms(m["attributes"])) and max(couverture(n, x) for n in noms for x in _noms(m["attributes"])) >= 0.99][:2]:
            break
    for langue in ("fr", "en"):
        r += [(i, "WEBTOON") for t, _, i, _a in await _catalogue(client, langue) if i and _proche(noms, [t])][:1]
    return r


async def par_tome(client, noms, auteurs=()):
    """{numéro: [adresses]} : les couvertures de chaque tome sur MangaDex, la française d'abord."""
    r = {}
    for _, n, u in await habits(client, noms, auteurs):
        r.setdefault(n, []).append(u)
    return r


async def habits(client, noms, auteurs=()):
    """[(langue, tome, adresse)] : les couvertures d'une série sur MangaDex, édition par édition."""
    qui = {m for a in auteurs for m in mots(a)}
    for q in noms[:2]:
        for m in await _series(client, q):
            if _a_part(m):
                continue
            n = _noms(m["attributes"])
            signe = {x for r in m["relationships"] if r["type"] == "author" and r.get("attributes") for x in mots(r["attributes"]["name"])}
            if not _proche(noms, n) or max(couverture(a, b) for a in noms for b in n) < 0.99 or qui and signe and not qui & signe:
                continue  # six séries s'appellent « Happiness »
            ordre = {"fr": 0, "en": 1, "ja": 2}
            j = await _api(client, "/cover", [("manga[]", m["id"]), ("limit", 100), ("order[volume]", "asc")])
            return [(c.get("locale") or "", int(c["volume"]), f"https://uploads.mangadex.org/covers/{m['id']}/{c['fileName']}")
                    for c in sorted((d["attributes"] for d in j.get("data") or []), key=lambda c: ordre.get(c.get("locale"), 3)) if re.fullmatch(r"\d{1,3}", c.get("volume") or "")]
    return []


async def oeuvres(client, q, releve_=False):
    """Ce que ces deux sites connaissent sous ce nom, pour la recherche : leurs titres français n'existent dans aucun autre catalogue."""
    from .sources import oeuvre
    r, vus = [], set()
    for langue in () if releve_ else ("fr", "en"):
        for titre, url, image, qui in await _catalogue(client, langue):
            if couverture(q, titre) >= 0.99 and (no := re.search(r"title_no=(\d+)", url)) and (k := " ".join(sorted(mots(titre)))) not in vus:
                vus.add(k)
                r.append(oeuvre(id=f"webtoon:{no[1]}", source="WEBTOON", genre="webtoon", titre=titre, serie=titre, est_serie=True, image=image, langue=langue, alias=[titre], auteurs=_signataires(qui)))
    for m in await _series(client, q, 24 if releve_ else 8):
        a = m["attributes"]
        noms, nom = _noms(a), _nom_vendu(a)
        if releve_:
            if _a_part(m):
                continue
            if couverture(q, nom) < 0.99 and (propre := next((v for v in (a.get("title") or {}).values() if couverture(q, v) >= 0.99), None)):
                nom = propre  # « Avare » est un nom français de « Vagabond », mais personne ne le cherche ainsi
        if max((couverture(q, n) for n in noms), default=0) >= 0.99 and (releve_ or set(a.get("availableTranslatedLanguages") or []) & {"fr", "en"}):
            al = (a.get("links") or {}).get("al") if releve_ else None  # à la place d'AniList : la même fiche, sous le même numéro
            r.append(oeuvre(id=f"anilist:{al}" if str(al or "").isdigit() else f"mangadex:{m['id']}", source="AniList" if str(al or "").isdigit() else "MangaDex", genre="webtoon" if _en_bande(a) else "manga", titre=nom, serie=nom, est_serie=True, image=_face(m, ".512.jpg"), alias=noms[:12],
                            auteurs=_auteurs(m), annee=a.get("year"),
                            resume=((a.get("description") or {}).get("fr") or (a.get("description") or {}).get("en") or "")[:1500], etat={"completed": "Terminée", "ongoing": "En cours"}.get(a.get("status"))))
    homonymie.apprendre(r)
    return r


async def chercher(client, ident, texte):
    """`texte` : un nom par ligne, quand la série en a plusieurs."""
    noms = [n for n in dict.fromkeys(texte.split("\n")) if mots(n)]
    return await {"webtoon": _webtoon, "mangadex": _mangadex}[ident](client, noms) if noms else []


# ---------- ce que contient une version ----------
def _piece(c):
    from . import planches
    return planches.piece_chapitre(c, c.get("credit") or "WEBTOON")


def _piece_tome(t, l):
    return {"nom": f"T{t:02}.cbz", "numero": t, "titre": f"{len(l)} chapitres", "sorte": "chapitres", "dedans": [c["n"] for c in l], "adresses": [c["url"] for c in l], "credit": ", ".join(dict.fromkeys(c["credit"] for c in l))[:300]}


async def pieces(client, lien):
    """Les fichiers que donnera cette version, un par chapitre ou un par tome."""
    if m := re.fullmatch(r"mangadex:([0-9a-f-]{36}):(fr|en):(?:ch|(\d+)-(\d+))", lien):
        c = await _chapitres(client, m[1], m[2], adultes.ouvert())
        return [_piece_tome(t, l) for t, l in (await _tomes(client, m[1], c)).items() if int(m[3]) <= t <= int(m[4])] if m[3] else [_piece(x) for x in c]
    return [_piece(e) for e in await _episodes(client, lien)]


def empreinte(lien):
    return "direct-" + hashlib.sha1(lien.encode()).hexdigest()[:20]


# ---------- une adresse collée ----------
async def lire(client, url):
    """La même réponse que planches.lire pour une adresse de ces deux sites ; None pour les autres."""
    if urlsplit(url).hostname in ("mangaplus.shueisha.co.jp", "jumpg-webapi.tokyo-cdn.com"):
        raise Illisible("MANGA Plus brouille ses images pour empêcher la copie, Tomarr ne les prend pas. Tu peux y lire gratuitement, et souvent trouver la même série sur MangaDex")
    if RE_WEBTOON.match(url) and "title_no=" in url:
        l = await _episodes(client, url)
        if not l:
            raise Illisible("cette série n'a aucun épisode en accès libre")
        no, m = re.search(r"title_no=(\d+)", url)[1], RE_WEBTOON.match(url)
        page = f"https://www.webtoons.com/{m[1]}/{m[2]}/{m[3]}/list?title_no={no}"
        x = await flux.suivre(client, page, timeout=25)
        d = html.document_fromstring(x.content, parser=html.HTMLParser(encoding="utf-8"))
        meta = lambda p: next((v.strip() for v in d.xpath("//meta[@property=$p]/@content", p=p)), "")
        e = re.search(r"episode_no=(\d+)", url)
        return {"sorte": "chapitres", "titre": re.sub(r"\s*\|\s*WEBTOON$", "", meta("og:title")) or m[3].replace("-", " "), "image": next((i for t, u, i, _a in (await _catalogue(client, m[1]) if m[1] in ("fr", "en") else []) if i and f"title_no={no}" in u), None) or meta("og:image") or None, "langue": m[1][:2] if m[1][:2] in ("fr", "en") else "autre", "resume": meta("og:description").strip("“”\" ")[:1500],
                "auteurs": [a.strip() for a in re.split(r"[,/]", meta("com-linewebtoon:webtoon:author")) if a.strip()][:4], "genre": "webtoon", "pieces": [_piece(c) for c in l], "page": page, **({"choisi": int(e[1])} if e else {})}
    if m := RE_MANGADEX.match(url):
        ident, choisi, langue = m[2], None, None
        if m[1].lower() == "chapter":
            c = (await _api(client, f"/chapter/{ident}"))["data"]
            ident, langue = next(r["id"] for r in c["relationships"] if r["type"] == "manga"), c["attributes"]["translatedLanguage"]
            if re.fullmatch(r"\d+(?:\.\d+)?", c["attributes"].get("chapter") or ""):
                choisi = float(c["attributes"]["chapter"])
        j = (await _api(client, f"/manga/{ident}", [("includes[]", "author"), ("includes[]", "cover_art")]))["data"]
        a, x = j["attributes"], adultes.ouvert()
        if interdit(a) or a.get("contentRating") == "pornographic" and not x:
            raise Illisible("Tomarr ne prend pas cette série")
        la = a.get("availableTranslatedLanguages") or []
        l = []
        for langue in dict.fromkeys([langue, "fr", "en"] if langue in la else ["fr", "en"]):
            if langue in la and (l := await _chapitres(client, ident, langue, x)):
                break
        if not l:
            raise Illisible("MangaDex n'a aucun chapitre lisible de cette série, ni en français ni en anglais")
        bande = _en_bande(a)
        tomes = {} if bande or choisi is not None else await _tomes(client, ident, l)
        f = next((r["attributes"]["fileName"] for r in j["relationships"] if r["type"] == "cover_art" and r.get("attributes")), None)
        dans = {c["n"] for t in tomes.values() for c in t}
        return {"sorte": "chapitres", "titre": _nom_vendu(a), "image": f"https://uploads.mangadex.org/covers/{ident}/{f}.512.jpg" if f else None, "langue": langue if langue in ("fr", "en") else "autre", "genre": "webtoon" if bande else "manga",
                "resume": ((a.get("description") or {}).get("fr") or (a.get("description") or {}).get("en") or "")[:1500], "auteurs": list(dict.fromkeys(r["attributes"]["name"] for r in j["relationships"] if r["type"] == "author" and r.get("attributes")))[:4],
                "pieces": [_piece_tome(t, c) for t, c in tomes.items()] + [_piece(c) for c in l if c["n"] not in dans], "page": f"https://mangadex.org/title/{ident}", **({"choisi": choisi} if choisi is not None else {})}
    return None


async def pages(client, url):
    """Les images d'un chapitre de ces deux sites, dans l'ordre ; None pour les autres."""
    if m := RE_MANGADEX.match(url):
        await _doucement("pages", 1.6)
        j = await _api(client, f"/at-home/server/{m[2]}")
        return [f"{j['baseUrl']}/data/{j['chapter']['hash']}/{f}" for f in j["chapter"]["data"]]
    if RE_WEBTOON.match(url) and "/viewer" in url:
        x = await flux.suivre(client, url, timeout=25)
        x.raise_for_status()
        l = html.document_fromstring(x.content, parser=html.HTMLParser(encoding="utf-8", huge_tree=True)).xpath("//*[@id='_imageList']//img/@data-url")
        if not l:
            raise Illisible("WEBTOON garde cet épisode pour son application")
        return list(l)
    return None


async def rendre_compte(client, url, reussi, octets, duree, cache):
    """MangaDex prête les machines de bénévoles, et demande qu'on lui dise comment elles se portent."""
    if ".mangadex.network" not in url:
        return
    try:
        await client.post("https://api.mangadex.network/report", json={"url": url, "success": reussi, "bytes": octets, "duration": duree, "cached": cache}, timeout=5)
    except httpx.HTTPError:
        pass
