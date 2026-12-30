"""Quand un catalogue se tait : la dernière réponse gardée d'abord, un autre catalogue ensuite."""
import asyncio
import collections
import time

import httpx

from . import base, regles

# (adresse, nom, ce qu'il décrit, qui prend le relais, une petite question pour savoir s'il répond)
CATALOGUES = (("itunes.apple.com", "Apple Books", "Livres, BD, comics et audio", "la BnF et Open Library", ("GET", "https://itunes.apple.com/search", {"params": {"term": "zola", "media": "ebook", "limit": 1, "country": "FR"}})),
              ("graphql.anilist.co", "AniList", "Mangas et webtoons", "MangaDex", ("POST", "https://graphql.anilist.co", {"json": {"query": "{Media(id:30002){id}}"}})),
              ("api.audible.fr", "Audible", "Livres audio", "Apple Books", ("GET", "https://api.audible.fr/1.0/catalog/products", {"params": {"keywords": "zola", "num_results": 1}})),
              ("catalogue.bnf.fr", "BnF", "Tomes et ISBN", "Apple Books", ("GET", "https://catalogue.bnf.fr/api/SRU", {"params": {"version": "1.2", "operation": "searchRetrieve", "query": 'bib.isbn any "9782070413119"', "maximumRecords": 1}})),
              ("api.mangadex.org", "MangaDex", "Couvertures des mangas", "AniList", ("GET", "https://api.mangadex.org/ping", {})),
              ("openlibrary.org", "Open Library", "Éditions étrangères", "Apple Books", ("GET", "https://openlibrary.org/search.json", {"params": {"q": "zola", "limit": 1, "fields": "key"}})))
HOTES = {c[0] for c in CATALOGUES}
PANNES, PAUSE = 3, 45  # au bout de trois silences de suite, on ne fait plus attendre personne : un seul essai toutes les 45 secondes
_etat = collections.defaultdict(lambda: {"rates": 0, "quand": 0, "bon": 0})


def noter(hote, repond):
    e = _etat[hote]
    e["quand"] = time.time()
    e["rates"] = 0 if repond else e["rates"] + 1
    if repond:
        e["bon"] = e["quand"]


def panne(x):
    """Une vraie panne, ou un simple « je ne connais pas » ?"""
    return not isinstance(x, httpx.HTTPStatusError) or x.response.status_code >= 500 or x.response.status_code in (401, 403)


def muet(hote):
    """Inutile de l'interroger : il vient de se taire plusieurs fois."""
    e = _etat[hote]
    if e["rates"] < PANNES or time.time() - e["quand"] > PAUSE:
        return False
    return True


def verifier(hote):
    if muet(hote):
        raise httpx.ConnectError(f"{hote} ne répond pas en ce moment")


def etat():
    r = []
    for hote, nom, sert, secours, _ in CATALOGUES:
        e = _etat[hote]
        r.append({"id": hote, "nom": nom, "sert": sert, "secours": secours, "repond": None if not e["quand"] else e["rates"] == 0, "quand": e["bon"] or None})
    return r


async def essayer(client):
    """Une petite question à chacun de ceux dont on n'a pas de nouvelles depuis dix minutes."""
    async def un(hote, methode, url, plus):
        try:
            r = await client.request(methode, url, timeout=9, **plus)
            r.raise_for_status()
            noter(hote, True)
        except httpx.HTTPError as x:
            if isinstance(x, httpx.HTTPStatusError) and x.response.status_code == 429:
                noter(hote, True)  # il répond, il demande juste d'aller moins vite
            else:
                noter(hote, False)
    await asyncio.gather(*(un(c[0], *c[4]) for c in CATALOGUES if time.time() - _etat[c[0]]["quand"] > 600 or _etat[c[0]]["rates"]))
    return etat()


async def mangas(q):
    """AniList se tait : MangaDex connaît les mêmes séries et leur numéro chez AniList, si bien que la fiche reste la même quand il revient."""
    from . import enligne, indexeurs
    return await asyncio.wait_for(enligne.oeuvres(indexeurs.client(), q, True), 12)


async def livres(q):
    """Apple Books se tait : Open Library, dans la langue de la maison quand l'édition existe."""
    from .sources import _json, image_isbn, isbn13, oeuvre
    l = regles.maison()
    j = await _json("https://openlibrary.org/search.json", params={"q": q, "lang": l, "limit": 20, "fields": "key,title,author_name,first_publish_year,cover_i,editions,editions.title,editions.language,editions.isbn,editions.cover_i"})
    code, r = {"fr": "fre", "en": "eng", "es": "spa", "de": "ger", "it": "ita", "pt": "por"}[l], []
    for d in j.get("docs") or []:
        e = next(iter((d.get("editions") or {}).get("docs") or []), {})
        if code not in (e.get("language") or []) or not e.get("title"):
            continue
        i = next((x for x in map(isbn13, e.get("isbn") or []) if x), None)
        c = e.get("cover_i") or d.get("cover_i")
        r.append(oeuvre(id="isbn:" + i if i else "ol:" + d["key"].rsplit("/", 1)[-1], source="Open Library", titre=e["title"], auteurs=(d.get("author_name") or [])[:3], annee=d.get("first_publish_year"), isbn13=i, langue=l,
                        image=f"https://covers.openlibrary.org/b/id/{c}-L.jpg" if c else image_isbn(i)))
    return r
