"""Les œuvres d'un auteur : Apple Books pour les livres et BD, AniList pour les mangas, Audible pour l'audio, la Bibliothèque nationale pour ce qui n'existe qu'en papier."""
import asyncio
import collections
import re
from xml.etree import ElementTree

import httpx

from . import base
from .sources import RE_ETUDE, RE_ORGANISME, _CHAMPS, _apple, _famille, _json, _series, _sru, audible, client, image_isbn, numeroter, oeuvre, JOUR
from .texte import DESSINES, cle_serie, mots, norm


def _romanise(n):
    """« Kentarou Miura » et « Kentaro Miura », « Yuuki Tabata » et « Yuki Tabata » : les voyelles longues s'écrivent comme on veut."""
    return {re.sub(r"ou|oo|oh(?![aeiou])", "o", re.sub("uu", "u", m)) for m in mots(n, True)}


def _meme(a, b):
    return set(mots(a, True)) == set(mots(b, True)) or norm(a) == norm(b) or _romanise(a) == _romanise(b)


async def _signes(nom, ref=None):
    """Tout ce qu'Apple vend en français sous ce nom. Ses deux cents dernières parutions sont surtout des traductions étrangères : la recherche par auteur, elle, reste en français."""
    q = [_json("https://itunes.apple.com/search", params={"country": "fr", "lang": "fr_fr", "media": "ebook", "limit": 200, "term": nom, "attribute": "authorTerm"})]
    if ref:
        q.append(_json("https://itunes.apple.com/lookup", params={"id": ref, "entity": "ebook", "sort": "recent", "limit": 200, "country": "fr", "lang": "fr_fr"}))
    rep = await asyncio.gather(*q, return_exceptions=True)
    if all(isinstance(r, Exception) for r in rep):
        raise rep[0]
    l = {o["id"]: o for r in rep if not isinstance(r, Exception) for x in r["results"] if x.get("trackName") and (o := _apple(x))["langue"] == "fr" and any(_meme(nom, a) for a in o["auteurs"])}
    refs = collections.Counter(o["refs"][a] for o in l.values() for a in o["refs"] if _meme(nom, a))
    return ref or (refs.most_common(1)[0][0] if refs else None), numeroter(sorted(l.values(), key=lambda o: o["date"] or "", reverse=True))


async def oeuvres(nom, famille, ref=None, tout=False):
    """Rend (référence, [œuvres de la plus récente à la plus ancienne]). `tout` : son œuvre entière, pour sa page ; sinon ses parutions récentes, pour guetter la prochaine."""
    if famille == "dessin":
        r = await _anilist_staff(nom, ref, 6 if tout else 1)
        if r[1]:
            if tout:  # ses albums sortis ici, que les catalogues japonais ne connaissent pas ou nomment autrement
                try:
                    ap = [o for o in _uniques((await _signes(nom))[1]) if o["genre"] in DESSINES]
                except (httpx.HTTPError, KeyError, ValueError):
                    ap = []
                from .rayons import _en_series
                ap = _en_series(ap)
                an = _famille(r[1], ap, nom)
                connus = {cle_serie(n) for o in an for n in [o["serie"], *o["alias"]] if n}
                return r[0], an + [o for o in ap if cle_serie(o["serie"] or o["titre"]) not in connus]
            return r
        ref = None  # auteur de BD : Apple le connaît mieux
    if famille == "audio":
        l = []
        for page in range(1, 5 if tout else 2):
            suite = await audible(auteur=nom, limite=50, tri="-ReleaseDate", page=page)
            l += [o for o in suite if any(_meme(nom, a) for a in o["auteurs"])]
            if not suite:
                break
        return None, _uniques(l)
    if tout:
        ref, l = await _signes(nom, ref)
        return ref, _uniques(l)
    if not ref:
        j = await _json("https://itunes.apple.com/search", params={"country": "fr", "lang": "fr_fr", "media": "ebook", "limit": 50, "term": nom, "attribute": "authorTerm"})
        c = [r["artistId"] for r in j["results"] if r.get("artistId") and any(_meme(nom, a) for a in re.split(r"\s*(?:,|&| et )\s*", r.get("artistName") or ""))]
        if not c:
            return None, []
        ref = max(set(c), key=c.count)
    j = await _json("https://itunes.apple.com/lookup", params={"id": ref, "entity": "ebook", "sort": "recent", "limit": 200, "country": "fr", "lang": "fr_fr"})
    l = [_apple(r) for r in j["results"] if r.get("trackName")]
    l = [o for o in l if o["langue"] == "fr"]
    l.sort(key=lambda o: o["date"] or "", reverse=True)
    return ref, _uniques(l)


def _uniques(l):
    r = []
    for o in l:
        if not any(cle_serie(x["titre"]) == cle_serie(o["titre"]) and x["serie"] == o["serie"] for x in r):
            r.append(o)
    return r


async def _anilist_staff(nom, ref, pages=1):
    media = f"staffMedia(type:MANGA,sort:START_DATE_DESC,perPage:25){{pageInfo{{hasNextPage}} nodes{{{_CHAMPS} popularity}}}}"
    if ref:
        q = {"query": f"query($i:Int){{Page(perPage:1){{staff(id:$i){{id name{{full}} {media}}}}}}}", "variables": {"i": int(ref)}}
    else:
        q = {"query": f"query($n:String){{Page(perPage:4){{staff(search:$n){{id name{{full}} {media}}}}}}}", "variables": {"n": nom}}
    j = await _json("https://graphql.anilist.co", JOUR / 2, "POST", json=q)
    s = next((s for s in j["data"]["Page"]["staff"] if ref or _meme(nom, s["name"]["full"])), None)
    if not s:
        return None, []
    suite = s["staffMedia"]["pageInfo"]["hasNextPage"]
    for page in range(2, pages + 1):
        if not suite:
            break
        j = await _json("https://graphql.anilist.co", JOUR * 2, "POST", json={"query": f"query($i:Int,$p:Int){{Staff(id:$i){{staffMedia(type:MANGA,sort:START_DATE_DESC,page:$p,perPage:25){{pageInfo{{hasNextPage}} nodes{{{_CHAMPS} popularity}}}}}}}}", "variables": {"i": s["id"], "p": page}})
        x = j["data"]["Staff"]["staffMedia"]
        s["staffMedia"]["nodes"] += x["nodes"]
        suite = x["pageInfo"]["hasNextPage"]
    l = _uniques(_series([m for m in s["staffMedia"]["nodes"] if m.get("format") in ("MANGA", "ONE_SHOT")]))
    lus = {f"anilist:{m['id']}": m.get("popularity") or 0 for m in s["staffMedia"]["nodes"]}
    return s["id"], [{**o, "_lu": lus.get(o["id"], 0)} for o in l]


# ---------- ce qui n'existe qu'en papier ----------
_taches = {}
RE_SUPPORT = re.compile(r"sonore|multim|vid[ée]o|enregistr|braille|[ée]lectronique", re.I)
RE_EDITION = re.compile(r"\s*(?::|;|/|\[|\().*$")


async def _couvrir(o, isbns):
    """La couverture de l'édition la plus récente qui en a une."""
    for i in isbns[:4]:
        u = image_isbn(i)
        try:
            r = await client().get(u, timeout=12) if u else None
        except httpx.HTTPError:
            continue
        if r is not None and r.status_code == 200 and len(r.content) > 2500:
            o["image"], o["isbn13"] = u, None if o["est_serie"] else i
            return


async def _papier(nom):
    """Les livres que la Bibliothèque nationale range sous ce nom, un par titre, éditions confondues."""
    cql = f'bib.author all "{norm(nom)}" and bib.doctype any "a" and bib.language any "fre"'
    total, l = await _sru(cql, 1, 50)
    deux = asyncio.Semaphore(2)  # la moitié des places : les fiches passent aussi

    async def suite(d):
        async with deux:
            return await _sru(cql, d, 50)
    suites = await asyncio.gather(*(suite(d) for d in range(51, min(total, 600) + 1, 50)), return_exceptions=True)
    l += [f for s in suites if not isinstance(s, Exception) for f in s[1]]
    lots, noms = collections.defaultdict(list), {}
    for f in l:
        siens = [" ".join(reversed(a.split(", "))) for a in f["auteurs"]]
        if not f["isbn13"] or f["langue"] not in (None, "fre") or RE_SUPPORT.search(f["support"]) or not any(_meme(nom, a) for a in siens[:3]):
            continue
        serie = f["serie"] if f["numero"] is not None else None
        titre = serie or RE_EDITION.sub("", f["titre"] or f["serie"] or "").strip()
        if len(norm(titre)) < 2 or RE_ETUDE.search(titre) or norm(titre) == norm(nom):
            continue
        k = (cle_serie(titre), bool(f.get("bd")))
        lots[k].append(f)
        noms.setdefault(k, (titre, bool(serie), siens))
    r = []
    for k, lot in lots.items():
        titre, serie, siens = noms[k]
        lot.sort(key=lambda f: (f["numero"] or 0 if serie else 0, -(f["annee"] or 0)))
        f = lot[0]
        r.append((oeuvre(id=("serie:" if serie else "") + "bnf:" + f["isbn13"], source="BnF", genre="bd" if k[1] else "livre", serie=titre if serie else None, titre=titre[0].upper() + titre[1:], est_serie=serie,
                         auteurs=siens[:2], annee=min((x["annee"] for x in lot if x["annee"]), default=None), editeur=f["editeur"], resume=next((x["resume"] for x in lot if x["resume"]), ""),
                         isbn13=None if serie else f["isbn13"]), list(dict.fromkeys(x["isbn13"] for x in lot))))
    places = asyncio.Semaphore(12)

    async def un(o, isbns):
        async with places:
            await _couvrir(o, isbns)
    await asyncio.gather(*(un(o, i) for o, i in r[:260]))
    l = [o for o, _ in sorted(r, key=lambda x: (not x[0]["image"], -len(x[1]), -(x[0]["annee"] or 0)))]
    entier = not any(isinstance(s, Exception) for s in suites)
    base.cache_ecrire("papier " + norm(nom), l, 30 * JOUR if entier else JOUR / 4)
    return l


def preparer_papier(nom):
    """La Bibliothèque nationale prend son temps : on lui demande dès que la page s'ouvre."""
    cle = norm(nom)
    if not RE_ORGANISME.match(cle) and base.cache_lire("papier " + cle) is None and (cle not in _taches or _taches[cle].done()):
        _taches[cle] = t = asyncio.create_task(_papier(nom))
        t.add_done_callback(lambda t: t.cancelled() or t.exception())
    return _taches.get(cle)


async def papier(nom, deja, patience=50):
    """Ce que les libraires ont de cet auteur en plus de `deja`, ou None si la réponse tarde trop."""
    if (l := base.cache_lire("papier " + norm(nom))) is None:
        t = preparer_papier(nom)
        if t is None:
            return []
        try:
            l = await asyncio.wait_for(asyncio.shield(t), patience)
        except TimeoutError:
            return None
        except (httpx.HTTPError, ElementTree.ParseError):
            return []
    connus = {cle_serie(n) for o in deja for n in [o["serie"], o["titre"], RE_EDITION.sub("", o["titre"]), *o["alias"]] if n}
    return [o for o in l if cle_serie(o["titre"]) not in connus]
