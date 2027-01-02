"""Autour d'un livre : les autres volumes que rien ne numérote, ce que son auteur a écrit d'autre, et ce qui lui ressemble dans le même genre."""
import asyncio
import collections
import json
import logging
import re
import time

import httpx

from . import adultes, auteurs, avoir, base, bibliotheque, connus, fonds, grimmory, regles, sources
from .sources import JOUR
from .texte import DESSINES, cle_serie, debut, mots, norm, sans_habit

journal = logging.getLogger("tomarr")
MAXI = 30
PALIERS = ((.8, 8), (4, 1))  # passé ces secondes, ce que le fonds sait déjà s'affiche, dès qu'il en sait autant ; le relevé se termine à côté et servira la prochaine fois
RARES = ["Sports", "Mecha", "Music", "Horror", "Mystery", "Thriller", "Sci-Fi", "Psychological", "Romance", "Slice of Life", "Supernatural", "Fantasy", "Adventure", "Comedy", "Drama", "Action"]  # du genre qui en dit le plus à celui qui en dit le moins

RE_EDITION = re.compile(r"\b(?:texte (?:abrege|integral|original)|abregee?|suivie? d[eu]s?|moeurs de|version|edition|illustree?s?|annotee?s?|extraits?|commentee?s?)\b")


def _reedition(nom, titre):
    """« Madame Bovary, texte abrégé » : le même livre sous une autre couverture, pas une suite."""
    a, b = norm(nom), norm(titre)
    return b.startswith(a + " ") and bool(RE_EDITION.search(b[len(a):]))


def _noms(o):
    return {sans_habit(c) for n in (*avoir.noms_de(o), o["titre"], o.get("court")) if n and (c := cle_serie(n))}


def _debut(a, b):
    """« Harry Potter et la Chambre des secrets », « Harry Potter et le Prisonnier d'Azkaban » : le même début, une même série que le catalogue ne numérote pas."""
    a, b, n = norm(a).split(), norm(b).split(), 0
    while n < min(len(a), len(b)) and a[n] == b[n]:
        n += 1
    commun = mots(" ".join(a[:n]))
    return n > 1 and len(commun) > 1 or n == len(a) and n > 0 and len(a[0]) > 4 or n == 1 and len(a[0]) > 5 and a[0] not in ("petit", "petite", "grand", "grande", "histoire", "histoires", "journal", "guide", "manuel", "contes", "nouvelles", "dictionnaire")


async def _au_calme(patience=25):
    """Apple refuse au-delà d'une vingtaine de questions par minute : la recherche passe avant les recommandations, qui attendent leur tour."""
    fin = time.time() + patience
    while sum(t > time.time() - 60 for t in sources._recents["itunes.apple.com"]) >= 14 or time.time() < sources._pause.get("itunes.apple.com", 0):
        if time.time() > fin:
            return False
        await asyncio.sleep(1)
    return True


async def meme_auteur(o, vite=False):
    """(les volumes de la même série, le reste de son œuvre), les plus lus d'abord. `vite` : sans rien demander à personne."""
    from . import rayons
    l, vus = [], set()
    for nom in [a for a in o["auteurs"][:2 if o["genre"] in DESSINES else 1] if len(norm(a)) > 3 and not sources.RE_ORGANISME.match(norm(a))]:
        siens = await asyncio.to_thread(fonds.de, nom) if o["genre"] != "audio" else []
        if not vite and len(siens) < 60 and (o["genre"] in ("manga", "webtoon", "audio") or await _au_calme()):
            try:
                famille = "audio" if o["genre"] == "audio" else "livre" if o["genre"] == "livre" else "dessin"
                _, plus = await auteurs.oeuvres(nom, famille, (o.get("refs") or {}).get(nom), tout=True)
                siens = plus + siens
            except (httpx.HTTPError, KeyError, ValueError) as e:
                journal.info("autour de %s : %s", nom, type(e).__name__)
        l += [x for x in siens if x["id"] not in vus and not vus.add(x["id"])]
    moi, r = _noms(o), {}
    for x in rayons._en_series(sources.numeroter([{**x} for x in l])):
        c = cle_serie(x["serie"] if x["est_serie"] else x["titre"])
        if x["image"] and c not in r and not _noms(x) & moi and not (not o["est_serie"] and _reedition(o["titre"], x["titre"])) and x["langue"] == regles.maison() and (x["genre"] == "audio") == (o["genre"] == "audio") and adultes.visible(x) and not fonds.fiche(x) and (o["genre"] in DESSINES or len(x["auteurs"]) < 7) and not (x.get("gratuit") and fonds.RE_NON.search(x["titre"])):
            r[c] = x
    nom = o["serie"] or o["titre"]
    serie = sorted((x for x in r.values() if o["genre"] != "audio" and _debut(nom, x["titre"])), key=lambda x: (x["date"] or "9", x["annee"] or 0))
    reste = sorted((x for x in r.values() if not any(x is y for y in serie)), key=lambda x: (x["genre"] != o["genre"], -(x.get("_lu") or 0), -x["avis"], -(x["annee"] or 0)))
    return serie[:MAXI], reste[:MAXI]


async def _rayon(o, siens, vite=False):
    """Le rayon d'Apple où ce livre se vend, même quand sa fiche vient d'ailleurs."""
    ident = (o["id"] or "").removeprefix("serie:")
    if l := base.sql("SELECT rayon FROM fonds WHERE id=?", ident):
        return l[0]["rayon"]
    if (x := connus._l.get(o["id"])) and x[1].get("rayon"):
        return str(x[1]["rayon"])
    if not vite and len(siens) < 3 and await _au_calme():
        try:
            siens = siens + [x for x in await sources.apple(" ".join([o["serie"] or o["titre"], *o["auteurs"][:1]]), limite=25) if sans_habit(cle_serie(x["serie"] or x["titre"])) in _noms(o)]
        except (httpx.HTTPError, KeyError, ValueError):
            pass
    n = collections.Counter(str(x["rayon"]) for x in siens if x.get("rayon") and x["genre"] == o["genre"])
    return n.most_common(1)[0][0] if n else None


def _au_dos(o):
    """Ce que le livre raconte. Une série de la bibliothèque arrive sans son résumé, et c'est lui qui dit ce qui lui ressemble."""
    cle = cle_serie(o["serie"] or o["titre"])
    if r := o["resume"] or connus.resume(o["id"]) or " ".join(json.loads(l["oeuvre"])["resume"] for l in base.sql("SELECT oeuvre FROM fonds WHERE genre=? AND cle=? ORDER BY numero LIMIT 4", o["genre"], cle)):
        return r[:6000]
    f = sorted((f for f in bibliotheque.index().get("fiches") or [] if cle in (f["serie"], cle_serie(f["titre"]))), key=lambda f: f["numero"] or 0)
    try:
        with grimmory.Client() as c:
            return next((re.sub(r"<[^>]+>", " ", d) for x in f[:3] if (d := (c.livre(x["id"]).get("metadata") or {}).get("description"))), "")[:6000]
    except grimmory.Erreur:
        return ""


async def meme_genre(o, vite=False):
    """Ce qui lui ressemble. Mangas et webtoons : ce que leurs lecteurs conseillent. Livres et BD : le même rayon, les résumés qui parlent de la même chose d'abord."""
    from . import rayons
    l, moi = [], _noms(o)
    if vite and o["genre"] in ("audio", "manga", "webtoon"):  # leurs lecteurs le disent mieux que le fonds : on les attend
        return []
    if o["genre"] == "audio":
        a = o.get("asin") or (o["id"] or "").removeprefix("audible:")
        if not a and o["auteurs"]:  # venu de la bibliothèque : on le retrouve par son titre et son auteur
            a = next((x["asin"] for x in await sources.audible(" ".join([o["serie"] or o["titre"], o["auteurs"][0]]), limite=10) if x["asin"] and sources._memes_auteurs(x, o)), "")
        if re.fullmatch(r"[A-Z0-9]{10}", a or ""):
            l = await sources.audible_proches(a)
            autres = [x for x in l if not sources._memes_auteurs(x, o)]
            for x in autres[:3] if len(autres) < 12 else []:  # peu de réponses : ce que les auditeurs de ceux-là ont écouté
                autres += await sources.audible_proches(x["asin"])
            l = [x for x in autres if not sources._memes_auteurs(x, o)]
    elif o["genre"] in ("manga", "webtoon"):
        nom, genres, pays = o["serie"] or o["titre"], o["genres"], "JP" if o["genre"] == "manga" else "KR"
        p = (await rayons._identifier({nom: ", ".join(o["auteurs"][:2])}))[nom]
        if p["oeuvre"]:
            genres = p["oeuvre"]["genres"] or genres
            l = [x for _, x in sorted(p["suites"], key=lambda x: -x[0])]
        if len(l) < 16 and (g := next((g for g in RARES if g in genres), None)):
            l += (await rayons._de_anilist({"countryOfOrigin": pays, "sort": "POPULARITY_DESC", "genre": g}, 1))[0]
    else:
        from . import voisins
        l = [x for _, x in (voisins.connus(o) or [] if vite else await voisins.de(o, False)) if not sources._memes_auteurs(x, o)]  # ce que ses lecteurs ont lu aussi vaut mieux que ce qui se raconte pareil
        o = {**o, "resume": await asyncio.to_thread(_au_dos, o)}
        siens = await asyncio.to_thread(fonds.de, o["auteurs"][0]) if o["auteurs"] else []
        r = await asyncio.to_thread(fonds.rayons_de, o, siens, await _rayon(o, siens, vite)) if o["genre"] == "livre" else {}
        l += await asyncio.to_thread(fonds.proches, o, r)
    vus, r = set(moi), []
    for x in l:
        c = _noms(x)
        if x["image"] and not c & vus and adultes.visible(x) and fonds.edite(x):
            vus |= c
            r.append(x)
    return r[:MAXI]


async def _reunir(o, quoi, vite=False):
    if quoi == "genre":
        v = {"oeuvres": await meme_genre(o, vite)}
    else:
        s, l = await meme_auteur(o, vite)
        v = {"serie": s, "oeuvres": l}
    return {k: [{**x, "resume": debut(x["resume"], 500)} for x in l] for k, l in v.items()}


_releves = {}


async def _relever(o, quoi, cle):
    await asyncio.sleep(.3)  # la fiche du livre pose ses questions d'abord
    v = await _reunir(o, quoi)
    await asyncio.to_thread(base.cache_ecrire, cle, v, JOUR if any(v.values()) else 60)
    return v


async def de(o, quoi):
    """Gardé une journée : rouvrir la fiche ne redemande rien à personne."""
    appuis = [str((o.get("refs") or {}).get(n) or "") for n in o["auteurs"][:3]] if quoi == "auteur" else [str(o.get("asin") or o["id"])] if o["genre"] == "audio" else []  # ce dont dépend aussi la réponse
    cle = f"autour4 {quoi} {o['genre']} {cle_serie(o['serie'] or o['titre'])} {norm((o['auteurs'] or [''])[0])} {int(adultes.ouvert())} {' '.join(appuis)}".rstrip()
    if (v := await asyncio.to_thread(base.cache_lire, cle)) is not None:
        return v
    if not (t := _releves.get(cle)):
        t = _releves[cle] = asyncio.create_task(_relever(o, quoi, cle))
        t.add_done_callback(lambda t: (_releves.pop(cle, None), t.cancelled() or t.exception()))
    debut_, ici = time.time(), None
    for secondes, assez in PALIERS:
        await asyncio.wait({t}, timeout=max(0, debut_ + secondes - time.time()))
        if t.done():
            break
        ici = ici or await _reunir(o, quoi, True)
        if sum(map(len, ici.values())) >= assez:
            return ici
    return await asyncio.shield(t)
