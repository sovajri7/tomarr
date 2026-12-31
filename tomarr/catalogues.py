"""Les catalogues libres que Tomarr garde chez lui : NosLivres (Wikisource, BNR, ÉFÉLÉ, Gloubik) et Audiocité.

Chacun est relu une fois par semaine. Chercher dedans ne demande rien à personne ; seul le livre choisi est téléchargé, et chez celui qui l'offre."""
import asyncio
import html
import json
import logging
import re
import time
from urllib.parse import quote, unquote, urljoin

from . import base
from .texte import norm

journal = logging.getLogger("tomarr")
SEMAINE = 7 * 86400
_memo = {}     # catalogue -> (lu le, [(titre normalisé, titre, auteur, site, lien, page, forme)])
_verrous = {}
MORCEAU = re.compile(r"\b(extraits?|suite|chapitres?|parties?|fragments?|version courte|[ée]pisodes?)\b", re.I)

# Des œuvres publiées gratuitement par leurs auteurs, sous licence libre, avec le fichier qu'ils donnent
FB = "https://archives.framabook.org/"
OFFERTES = [
    {"serie": "Grise Bouille", "numero": n, "titre": f"Grise Bouille T{n:02}", "auteur": "Simon Giraudot", "genre": "bd", "lien": FB + f, "page": FB + p + "/index.html", "forme": f.rsplit(".", 1)[1].upper()}
    for n, f, p in ((1, "docs/Grisebouille1/grise_bouille_t1.epub", "grise-bouille-tome-1"), (2, "docs/Grisebouille2/gbt2.epub", "grise-bouille-tome-ii"),
                    (3, "docs/Grisebouille3/gbT3-Simon-Giraudot-CC-By-Sa2019.epub", "grise-bouille-tome-iii"), (4, "docs/Grisebouille4/gbT4-Simon-Giraudot-CC-By-Sa2020.pdf", "grise-bouille-tome-iv"))
] + [
    {"serie": None, "numero": None, "titre": "GKND, l'intégrale", "auteur": "Simon Giraudot", "genre": "bd", "lien": FB + "docs/GKND/gknd_integrale_Gee-cc-by-sa.epub", "page": FB + "gknd-lintegrale/index.html", "forme": "EPUB"},
    {"serie": None, "numero": None, "titre": "Working Class Heroic Fantasy", "auteur": "Simon Giraudot", "genre": "livre", "lien": FB + "docs/WCHF/working_class_heroic_fantasy-CC-By-Sa-S-gee-giraudot.epub", "page": FB + "working-class-heroic-fantasy/index.html", "forme": "EPUB"},
]
PEPPER = {"titre": "Pepper et Carrot", "auteur": "David Revoy", "lien": "https://www.peppercarrot.com/0_sources/episodes-v1.json", "page": "https://www.peppercarrot.com/fr/", "forme": "CBZ"}


def _nom(a):
    a = re.sub(r"(?:(?<!\s)\s++)?\([^()\d]*+\d[^()]*+\)", "", a or "").replace("(", "").replace(")", "")
    p = [x.strip() for x in a.split(",")]
    return re.sub(r"\s+", " ", " ".join([*p[1:], p[0]]) if len(p) == 2 else a).strip()


def _wikisource(url):
    t = unquote(url.rsplit("/wiki/", 1)[-1])
    return None if t.startswith(("Livre:", "Auteur:", "Catégorie:")) else f"https://ws-export.wmcloud.org/?format=epub&lang=fr&page={quote(t, safe='')}"


async def _page(client, url, maxi=25_000_000):
    """Une page de catalogue, sans jamais en garder plus qu'elle ne devrait peser."""
    b = bytearray()
    async with client.stream("GET", url, timeout=60) as r:
        r.raise_for_status()
        async for x in r.aiter_bytes():
            b += x
            if len(b) > maxi:
                raise ValueError("catalogue anormalement gros")
        return bytes(b).decode(r.encoding or "utf-8", "replace")


async def _noslivres(client):
    l = []
    for x in json.loads(await _page(client, "https://www.noslivres.net/query.php"))["data"]:
        x = [str(y)[:2000] for y in x[:5]]
        m = re.search(r"href='([^']{1,900})'[^<>]{0,300}>([^<]{1,300})", x[4])
        site = {"Wikisource": "wikisource", "BNR": "bnr", "ÉFÉLÉ": "efele", "Gloubik": "gloubik"}.get(m and m[2])
        if not site or not x[0].strip():
            continue
        page = html.unescape(m[1])
        page = "https://" + page[7:] if page.startswith("http://") else page
        lien = _wikisource(page) if site == "wikisource" else page + ("" if site != "efele" or page.endswith("/") else "/")
        if lien:
            l.append([html.unescape(x[0]).strip(), _nom(html.unescape(x[1])), site, lien, page, "PDF" if site == "gloubik" else "EPUB"])
    return l


async def _audiocite(client):
    l = []
    for nom, prenom, lien, titre in re.findall(r'class="bolder">([^<]{0,200})</span>([^<"]{0,200})"<a href="(livres-audio-gratuits-[^"]{1,300})">([^<]{1,400})</a>"', await _page(client, "https://www.audiocite.net/catalogue.html")):
        prenom, deux_points, _ = prenom.partition(":")
        if not deux_points:
            continue
        prenom = prenom.strip().removeprefix("-")
        if "charme" in lien:  # leur rayon érotique
            continue
        t = html.unescape(titre).strip()
        l.append([t[:1].upper() + t[1:], _nom(f"{html.unescape(nom).strip()}, {html.unescape(prenom).strip()}"), "audiocite", *[urljoin("https://www.audiocite.net/", quote(html.unescape(lien), safe="/().,'!%"))] * 2, "MP3"])
    return l


LUS = {"noslivres": (_noslivres, 15000), "audiocite": (_audiocite, 5000)}  # combien de lignes au moins : en dessous, le site a changé et on garde l'ancien


async def _relire(client, nom):
    lire, mini = LUS[nom]
    try:
        l = await lire(client)
        if len(l) < mini // 3:
            raise ValueError(f"{len(l)} lignes seulement")
        v = {"lu": time.time(), "l": l}
        await asyncio.to_thread(base.cache_ecrire, "catalogue " + nom, v, 365 * 86400)
        return v
    except Exception as e:
        journal.warning("catalogue %s : %s %s", nom, type(e).__name__, str(e)[:120])
        return None


async def lignes(client, nom):
    """Le catalogue, depuis la mémoire. Vieux d'une semaine, il sert encore pendant qu'on le relit."""
    async with _verrous.setdefault(nom, asyncio.Lock()):
        if nom not in _memo:
            v = await asyncio.to_thread(base.cache_lire, "catalogue " + nom) or await _relire(client, nom)
            if not v:
                raise ValueError("catalogue injoignable")
            _poser(nom, v)
        if _memo[nom][0] < time.time() - SEMAINE and _memo[nom][2] < time.time() - 6 * 3600:
            _memo[nom] = (*_memo[nom][:2], time.time())
            t = asyncio.create_task(_rafraichir(client, nom))
            _taches.add(t)
            t.add_done_callback(_taches.discard)
        return _memo[nom][1]


_taches = set()


async def _rafraichir(client, nom):
    if v := await _relire(client, nom):
        _poser(nom, v)


def _poser(nom, v):
    _memo[nom] = (v["lu"], [(f" {norm(x[0])} ", *x) for x in v["l"]], 0)


async def chercher(client, nom, site, q):
    """Les livres dont le titre contient tous les mots cherchés, les titres les plus proches d'abord."""
    mots = norm(q).split()
    if not mots:
        return []
    morceaux = MORCEAU.search(q)
    l = [x for x in await lignes(client, nom) if x[3] == site and all(f" {m} " in x[0] for m in mots) and (morceaux or not MORCEAU.search(x[1]))]
    return [dict(zip(("titre", "auteur", "site", "lien", "page", "forme"), x[1:])) for x in sorted(l, key=lambda x: len(x[0]))[:30]]


def offertes(q):
    mots = norm(q).split()
    return [x for x in OFFERTES if mots and all(f" {m} " in f" {norm(x['titre'])} " for m in mots)]


def dans_la_page(url, texte):
    """Les fichiers qu'offre la page d'un livre : le fichier tout prêt s'il y en a un, sinon les chapitres dans l'ordre."""
    l = [urljoin(url, html.unescape(x)) for x in re.findall(r"""href=["']([^"'<>]+)["']""", texte)]
    l = list(dict.fromkeys("https://" + x[7:] if x.startswith("http://") else x for x in l))
    if "audiocite.net" in url:
        son = [x for x in l if re.search(r"\.(?:zip|mp3|m4b)$", x.split("?")[0], re.I)]
        zips = [x for x in son if x.lower().endswith(".zip")]
        return zips[:1] or son[:400]
    for e in (".epub", ".pdf"):
        if x := next((x for x in l if x.split("#")[0].lower().endswith(e)), None):
            return [x]
    return []


async def episodes(client):
    """Les images de Pepper et Carrot en français, dans l'ordre de lecture."""
    r = await client.get(PEPPER["lien"])
    r.raise_for_status()
    l = []
    for k, e in enumerate(r.json()):
        if "fr" not in e.get("translated_languages", []):
            continue
        p, d = e["pages"], f"https://www.peppercarrot.com/0_sources/{quote(e['name'])}/low-res/"
        n = [p[c] for c in (("cover",) if not k else ()) if p.get(c)] + [p[c] for c in ("title", *sorted((c for c in p if c.isdigit()), key=int), "credits") if p.get(c)]
        l += [d + "fr_" + quote(x) for x in n]
    return l
