"""Ce que les mêmes lecteurs ont lu. Deux résumés se ressemblent parfois par hasard ; deux livres achetés par les mêmes gens, presque jamais.
Livres et BD : les achats liés de la librairie d'Apple et les écoutes liées d'Audible ; quand une traduction se vend trop peu ici, ceux de son édition d'origine. Mangas et webtoons : ce que leurs lecteurs se conseillent sur AniList.
Chaque réponse est gardée six semaines, et la page d'un livre n'est lue qu'une fois : personne n'est dérangé pour rien."""
import asyncio
import collections
import json
import logging
import math
import re

import httpx

from . import base, fonds, regles, releve, sources
from .sources import JOUR, calme, ici
from .texte import DESSINES, cle_serie, couverture, debut, norm

journal = logging.getLogger("tomarr")
GARDE, VIDE = 45 * JOUR, 12 * JOUR
PEU = 6  # en dessous, on demande aussi à la librairie américaine
RE_LIE = re.compile(r'href="https://books\.apple\.com/[a-z]{2}/(?:audio)?book/[^"]*?id(\d+)"')
RE_ASIN = re.compile(r"[A-Z0-9]{10}")
RE_NON = re.compile(r"\bchapitres? \d|\bextraits?\b|\bcoffret\b|\bcahier d|\bcoloriages?\b|\bbundle\b|\bpack\b", re.I)


def ident(o):
    """La même œuvre sous toutes ses éditions : son nom, et la famille de l'auteur pour un livre."""
    texte = o["genre"] in ("livre", "audio")
    qui = norm((o["auteurs"] or [""])[0]).split() if texte else []
    return f"{'livre' if texte else 'dessin'} {cle_serie(o.get('serie') or o['titre'])}{' ' + qui[-1] if qui else ''}"


def connus(o):
    """[[force, œuvre]] déjà relevés, ou None : rien n'est demandé à personne."""
    if o["genre"] in ("manga", "webtoon"):
        from . import rayons
        v = rayons._reconnue(o.get("serie") or o["titre"], ", ".join(o["auteurs"][:2]))
        return _des_votes(v["suites"]) if v else None
    return base.cache_lire("voisins " + ident(o))


async def relever(l):
    """Les voisins de plusieurs œuvres à la fois, pour qui prépare des conseils : une page par livre, sans se presser, puis toutes leurs fiches ensemble."""
    a_faire = list({ident(o): o for o in l if o["genre"] not in ("manga", "webtoon") and base.cache_lire("voisins " + ident(o)) is None}.items())
    for k in range(0, len(a_faire), 20):
        lot, pages = dict(a_faire[k:k + 20]), {}
        for c, o in lot.items():
            try:
                i = await _edition({**o, "genre": "livre"} if o["genre"] == "audio" else o, True)
                pages[c] = await _lies(i) if i else []
            except (httpx.HTTPError, KeyError, ValueError) as e:
                journal.info("voisins de %s : %s", o["titre"], type(e).__name__)
            await asyncio.sleep(.5)
        await _fiches([x for ids in pages.values() for x in ids], True)
        for c, ids in pages.items():
            await de(lot[c], True, ids)


async def de(o, fond=True, ids=None):
    """[[force, œuvre]], de 1 (presque tous ses lecteurs) à presque rien. `fond` : on passe après ceux qui sont devant leur écran."""
    if o["genre"] in ("manga", "webtoon"):
        from . import rayons
        nom = o.get("serie") or o["titre"]
        return _des_votes((await rayons._identifier({nom: ", ".join(o["auteurs"][:2])}, fond))[nom]["suites"])
    cle = "voisins " + ident(o)
    if (l := base.cache_lire(cle)) is not None:
        return l
    pris, entendus, rate = [], [], False
    lu = {**o, "genre": "livre"} if o["genre"] == "audio" else o
    for f, ou in ((lambda: _achats(lu, fond, ids), pris), (lambda: _ecoutes(lu), entendus)):
        if ou is entendus and lu["genre"] != "livre":
            continue
        try:
            ou += await f()
        except (httpx.HTTPError, KeyError, ValueError) as e:
            journal.info("voisins de %s : %s", o["titre"], type(e).__name__)
            rate = True
    if len(l := _reunir(o, pris, entendus)) < PEU and o["auteurs"]:
        try:
            l = _reunir(o, pris, entendus, await _ailleurs(lu, fond))
        except (httpx.HTTPError, KeyError, ValueError) as e:
            journal.info("voisins de %s, ailleurs : %s", o["titre"], type(e).__name__)
            rate = True
    base.cache_ecrire(cle, l, 3600 if rate and not l else GARDE if l else VIDE)
    return l


def _des_votes(suites):
    """Deux cents lecteurs qui conseillent la même suite pèsent plus que deux, mais pas cent fois plus."""
    haut = max((n for n, _ in suites), default=0)
    return [[round(math.log10(max(n, 0) + 1.5) / math.log10(haut + 1.5), 3), o] for n, o in suites if n > 0] if haut > 0 else [[.5, o] for _, o in suites]


def dans(petit, grand):
    """« Fondation » est dans « Le cycle de Fondation » ; « Dune » n'est pas dans « Dunes blanches »."""
    return f" {petit} " in f" {grand} "


def _reunir(o, *listes):
    """Un titre par œuvre, sans ses propres suites ; celui que les deux librairies donnent passe devant."""
    r, moi, nom = {}, ident(o), cle_serie(o.get("serie") or o["titre"])
    sien = lambda x: cle_serie(x["titre"]) == cle_serie(o["titre"]) or bool(o["auteurs"]) and len(nom) > 3 and dans(nom, cle_serie(x.get("serie") or x["titre"])) and sources._memes_auteurs(x, o)
    for l in listes:
        vus = set()
        for x in l:
            k = ident(x)
            if k == moi or k in vus or sien(x):
                continue
            force = .96 ** len(vus)
            vus.add(k)
            if k in r:
                r[k][0] = round(min(1.3, max(r[k][0], force) + .3), 3)
            else:
                r[k] = [round(force, 3), {**x, "resume": debut(x["resume"], 500)}]
    return sorted(r.values(), key=lambda x: -x[0])


# ---------- Apple : « D'autres ont aussi acheté » ----------
def _au_fonds(noms, auteurs, genres):
    """Ce que le fonds de la librairie a sous ce nom, du même auteur."""
    cles = list({c for n in noms if n and (c := cle_serie(n))})[:8]
    l = [json.loads(x["oeuvre"]) for x in base.sql(f"SELECT oeuvre FROM fonds WHERE cle IN ({','.join('?' * len(cles))}) AND genre IN ({','.join('?' * len(genres))})", *cles, *genres)] if cles else []
    return [x for x in l if not auteurs or sources._memes_auteurs(x, {"auteurs": auteurs})]


async def _edition(o, fond):
    """Le numéro chez Apple de l'édition la plus lue, ou du tome par lequel on entre dans la série."""
    genres = tuple(DESSINES) if o["genre"] in DESSINES else ("livre",)
    l = await asyncio.to_thread(_au_fonds, [o.get("serie"), o["titre"]], o["auteurs"], genres)
    if not l:
        if fond:
            await calme()
        brut = await sources.apple(" ".join([o.get("serie") or o["titre"], *(o["auteurs"] or [])[:1]])[:120], limite=25)
        await asyncio.to_thread(fonds.retenir, brut)
        l = [x for x in brut if x["genre"] in genres and x["langue"] == regles.maison() and (not o["auteurs"] or sources._memes_auteurs(x, o))
             and cle_serie(o.get("serie") or o["titre"]) in (cle_serie(x["serie"] or ""), cle_serie(x["titre"]))]
    if not l:
        return None
    entree = [x for x in l if (x["numero"] or 1) <= 2] or l
    return max(entree, key=lambda x: (x["avis"], -(x["numero"] or 0)))["id"].split(":")[-1]


async def _lies(i, pays=None):
    """Les numéros de ce que ses acheteurs ont pris aussi, le plus souvent d'abord : la page publique du livre, lue une fois."""
    hote = "books.apple.com"
    releve.verifier(hote)
    try:
        r = await sources._patiemment(hote, "GET", f"https://{hote}/{(pays or ici()['country']).lower()}/book/id{i}", params={"see-all": "customers-also-bought"})
        r.raise_for_status()
    except httpx.HTTPError as x:
        if releve.panne(x):
            releve.noter(hote, False)
        raise
    releve.noter(hote, True)
    return [x for x in dict.fromkeys(RE_LIE.findall(r.text)) if x != str(i)][:24]


async def _fiches(ids, fond):
    """{numéro: œuvre}. Le fonds en connaît la plupart ; les autres se demandent par paquets de cent cinquante."""
    ids, r = list(dict.fromkeys(ids)), {}
    for k in range(0, len(ids), 400):
        lot = [f"apple:{x}" for x in ids[k:k + 400]]
        r |= await asyncio.to_thread(lambda: {x["id"].split(":")[-1]: json.loads(x["oeuvre"]) for x in base.sql(f"SELECT id, oeuvre FROM fonds WHERE id IN ({','.join('?' * len(lot))})", *lot)})
    reste = [x for x in ids if x not in r]
    for k in range(0, len(reste), 150):
        if fond:
            await calme()
        j = await sources._demander("https://itunes.apple.com/lookup", params={"id": ",".join(reste[k:k + 150]), **ici()})
        l = await asyncio.to_thread(lambda: {str(x["trackId"]): sources._apple(x) for x in j["results"] if x.get("trackId") and x.get("trackName") and x.get("kind") == "ebook"})
        await asyncio.to_thread(fonds.retenir, l.values())
        r |= l
    return r


async def _achats(o, fond, ids=None):
    if ids is None:
        i = await _edition(o, fond)
        ids = await _lies(i) if i else []
    par = await _fiches(ids, fond)
    l = [par[x] for x in ids if x in par]
    from . import rayons
    return rayons._en_series([x for x in l if x["image"] and x["langue"] == regles.maison() and x["genre"] != "audio" and not x.get("gratuit") and fonds.edite(x) and not RE_NON.search(x["titre"])])


# ---------- la librairie américaine, pour ce qui se vend trop peu en français ----------
RE_COLLECTION = re.compile(r"(?:(?:(?<!\s)\s++)?(?:[(\[:]|\bomnibus\b|\bdeluxe\b|\bcompendium\b|#\d)|(?:(?<!\s)\s++|, )\b(?:vol(?:ume)?s?\b\.? ?\d|book (?:one|two|three|four|five|six|seven|eight|nine|ten|\d+)\b)).*$", re.I)


async def _noms_ailleurs(titres, de_, vers):
    """{titre: [(son titre dans l'autre langue, auteur)]}, le plus célèbre d'abord. Wikidata les traduit tous en une question."""
    propre = [t.replace("\\", "").replace('"', "").strip() for t in titres]
    q = f"""SELECT DISTINCT ?t ?l ?a ?n WHERE {{ VALUES ?t {{ {" ".join(f'"{t}"@{de_}' for t in dict.fromkeys(propre) if t)} }}
      ?o rdfs:label ?t; wdt:P50|wdt:P58 ?qui; wikibase:sitelinks ?n; rdfs:label ?l. ?qui rdfs:label ?a. FILTER(lang(?l)="{vers}" && lang(?a)="{vers}") }} ORDER BY DESC(?n) LIMIT 200"""
    j = await sources._json("https://query.wikidata.org/sparql", GARDE, params={"query": q, "format": "json"})
    r = collections.defaultdict(list)
    for x in j["results"]["bindings"]:
        r[x["t"]["value"]].append((x["l"]["value"], x["a"]["value"]))
    return {t: r[p] for t, p in zip(titres, propre)}


async def _ailleurs(o, fond):
    """Ce que les lecteurs de l'édition américaine ont acheté aussi, retrouvé en français. Rien pour un livre qui n'existe pas là-bas."""
    maison = regles.maison()
    if maison == "en":
        return []
    noms, meme = [n for n in dict.fromkeys((o["titre"], o.get("serie"))) if n], lambda a, x=o: sources._memes_auteurs({"auteurs": [a]}, x)
    la_bas = await _noms_ailleurs(noms, maison, "en")
    titre = next((t for n in noms for t, a in la_bas[n] if meme(a)), o.get("serie") or o["titre"])

    async def us(chemin, **p):
        if fond:
            await calme()
        return (await sources._demander(f"https://itunes.apple.com/{chemin}", params={**p, "country": "us"}))["results"]
    l = [x for x in await us("search", term=f"{titre} {o['auteurs'][0]}"[:120], media="ebook", limit=20) if meme(x.get("artistName") or "") and couverture(titre, x.get("trackName") or "") >= .75]
    if not l or not (ids := await _lies(max(l, key=lambda x: x.get("userRatingCount") or 0)["trackId"], "us")):
        return []
    par = {str(x.get("trackId")): x for x in await us("lookup", id=",".join(ids))}
    vus = {}  # titre anglais -> auteur, une série pour tous ses recueils
    for x in (par[i] for i in ids if i in par):
        if (t := RE_COLLECTION.sub("", x.get("trackName") or "").strip()) and not RE_NON.search(x["trackName"]):
            vus.setdefault(t, re.split(r"\s*(?:,|&)\s*", x.get("artistName") or "")[0])
    ici_ = await _noms_ailleurs(list(vus), "en", maison)
    r, cherches = [], 0
    from . import rayons
    genres = tuple(DESSINES) if o["genre"] in DESSINES else ("livre",)
    for t, a in vus.items():
        fr = next((n for n, qui in ici_[t] if sources._memes_auteurs({"auteurs": [qui]}, {"auteurs": [a]})), t)
        trouves = await asyncio.to_thread(_au_fonds, [fr, t], [a], genres)
        if not trouves and cherches < 8:
            cherches += 1
            if fond:
                await calme()
            brut = await sources.apple(f"{fr} {a}"[:120], limite=15)
            await asyncio.to_thread(fonds.retenir, brut)
            trouves = [x for x in brut if x["genre"] in genres and x["langue"] == maison and sources._memes_auteurs(x, {"auteurs": [a]}) and max(couverture(fr, x["titre"]), couverture(fr, x["serie"] or "")) >= .75]
        if trouves := [x for x in trouves if x["image"] and fonds.edite(x) and not x.get("gratuit")]:
            r.append(min(trouves, key=lambda x: (x["numero"] or 0, -x["avis"])))
    return rayons._en_series(r)


# ---------- Audible : « les auditeurs ont aussi écouté » ----------
def _en_papier(x):
    """Le livre à lire derrière un livre à écouter, s'il est au fonds."""
    l = _au_fonds([x["serie"], x["titre"], re.split(r"\s*[:(]\s*|\s+[-–]\s+", x["titre"])[0]], x["auteurs"], ("livre",))
    return max(l, key=lambda y: (y["numero"] in (None, x["numero"] or 1), y["avis"])) if l else None


async def chez_audible(o):
    """Le numéro de ce livre chez Audible, ou rien. Gardé un mois, même quand il n'y est pas."""
    a = o.get("asin") or (o["id"] or "").removeprefix("audible:") if o["genre"] == "audio" else ""
    if RE_ASIN.fullmatch(a or "") or not o["auteurs"]:
        return a if RE_ASIN.fullmatch(a or "") else ""
    cle, nom = "asin " + ident(o), o.get("serie") or o["titre"]
    if (v := base.cache_lire(cle)) is not None:
        return v
    l = await sources.audible(" ".join([nom, *o["auteurs"][:1]])[:120], limite=10)
    a = next((x["asin"] for x in l if sources._memes_auteurs(x, o) and (cle_serie(nom) in (cle_serie(x["titre"]), cle_serie(x["serie"] or "")) or couverture(nom, x["titre"]) == 1)), "")
    base.cache_ecrire(cle, a, 30 * JOUR if a else VIDE)
    return a


async def _ecoutes(o):
    if not (a := await chez_audible(o)):
        return []
    from . import rayons
    l = await sources.audible_proches(a)
    return await asyncio.to_thread(lambda: rayons._en_series([y for x in l if (y := _en_papier(x))]))  # vingt recherches au fonds : le serveur se figeait le temps qu'elles durent


# ---------- compter ----------
def frequence(listes):
    """{œuvre: combien de listes la portent}. Ce que tout le monde achète ne dit rien des goûts de quelqu'un."""
    return collections.Counter(k for l in listes for k in {ident(o) for _, o in l})


def rarete(n, total):
    """De 1 (vu une fois) à presque rien (partout)."""
    return math.log(1 + total / max(n, 1)) / math.log(1 + total) if total > 1 else 1
