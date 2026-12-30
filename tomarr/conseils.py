"""Les conseils de chacun. On part de ce que la personne lit, finit, note et aime ; on rassemble ce que les lecteurs des mêmes séries apprécient, ce que ses auteurs
ont écrit d'autre et les livres les plus lus de ses genres ; puis on mêle le tout à la mesure de ses lectures. Chaque conseil dit d'où il vient."""
import asyncio
import collections
import contextlib
import hashlib
import logging
import math
import re
import time

from . import adultes, affinites, auteurs, avoir, base, bibliotheque, classement, comptes, demandes, envies, fonds, gouts, palmares, relais
from .sources import JOUR, calme
from .texte import cle_serie, norm

journal = logging.getLogger("tomarr")
MAXI = 600
IDS = classement.IDS
# nos genres -> les rayons d'Apple, puis le thème des BD
APPLE = {"policier": (9032,), "sf": (10063,), "fantasy": (10044,), "horreur": (10048,), "romance": (9003,), "historique": (10047,), "classiques": (10042,), "romans": (10049, 11050, 10065), "jeunesse": (11086, 11165), "poesie": (10093, 11047), "aventure": (10039,), "humour": (9012,),
         "histoire": (9015,), "biographie": (9008,), "societe": (11327, 11076, 10120, 9002), "politique": (9034,), "philosophie": (10091,), "psychologie": (10094,), "sciences": (9019,), "technologie": (9027,), "economie": (10011, 9009), "arts": (11234, 10087, 11021, 10092), "mieux": (10119,),
         "sante": (9025,), "spirituel": (10004, 9018), "cuisine": (9028,), "voyages": (9004,), "guerre": (10078,), "lgbt": (10045,)}
THEMES = {"sf": "sf", "policier": "policier", "historique": "histoire", "histoire": "histoire", "humour": "humour", "jeunesse": "jeunesse", "fantasy": "fantasy", "horreur": "horreur", "guerre": "guerre", "aventure": "aventure", "romance": "amour", "biographie": "biographies", "societe": "societe", "sciences": "sciences"}
MOTS = {"aimes": "que tu aimes", "lis": "que tu lis", "as lu": "que tu as lu", "veux lire": "que tu veux lire"}
_memo = {}
RE_BRIBE = re.compile(r"\bchapitres? \d|\bextraits?\b|\bcoffret\b|le texte du film|\bsc[ée]nario\b|\bint[ée]grale? \d|\bmaximum\b.*\d$|\b(?:partie|volume|saison|livre|tome) (?:n ?)?(?:[2-9]|[1-9]\d)\b", re.I)
_taches, _suites = {}, set()


def rayons_apple(genre):
    return {str(x) for g in APPLE.get(genre, ()) for x in (g, *palmares.enfants(g))}


def parts(u):
    """Ce que cette personne lit, catégorie par catégorie, en proportion. Personne n'est enfermé : chaque catégorie garde une petite place."""
    n = collections.Counter()
    for x in gouts.graines(u):
        if x["poids"] > 0:
            n[x["genre"]] += x["poids"]
    if sum(n.values()) < 4:
        from . import parcourir
        for f in bibliotheque.index().get("fiches") or []:
            n[parcourir.categorie(f)] += .01
    t = sum(n.values()) or 1
    return {g: n[g] / t + .06 for g in ("manga", "webtoon", "livre", "bd", "comic")}


async def _des_series(u, l, vite=False):
    """Ce que les lecteurs de ses séries aiment aussi, d'après AniList. Une série conseillée par plusieurs des siennes monte."""
    from . import rayons
    graines = gouts.dessins(u, 40) if u else rayons._graines()
    if not graines:
        return
    notes, fiches, deou = collections.Counter(), {}, {}
    if vite:
        connus = {n: v for n in graines if (v := base.cache_lire("suites2 " + cle_serie(n)))}
    else:
        connus = await rayons._identifier({n: g[0] for n, g in graines.items()}, True)
    for nom, p in connus.items():
        for note, o in p["suites"]:
            force = math.log10(max(note, 1) + 1) * graines[nom][1]
            if force > deou.get(o["id"], (0,))[0]:
                deou[o["id"]] = (force, nom)
            notes[o["id"]] += force
            fiches[o["id"]] = o
    haut = max(notes.values(), default=1)
    for o in rayons._une_par_licence([fiches[i] for i, _ in notes.most_common()]):
        nom = deou[o["id"]][1]
        mot = graines[nom][2]
        l.append((o, .45 + .55 * notes[o["id"]] / haut, f"Parce que tu {mot} {nom}", "s " + nom))


async def _des_auteurs(u, l):
    """Ce que ses auteurs ont écrit d'autre, les plus lus d'abord."""
    noms = [(n, m) for n, m in gouts.auteurs(u).values() if m and m != "veux lire" and 2 <= len(n.split()) <= 4][:14] if u else []
    familles = {}
    for x in gouts.graines(u) if u else []:
        for a in x["auteurs"]:
            familles.setdefault(norm(a), "dessin" if x["genre"] in ("manga", "webtoon") else "livre")
    if len(noms) < 6:
        noms += [(n, "") for n, _ in sorted(bibliotheque.index()["auteurs"].items(), key=lambda x: (-x[1], x[0])) if 2 <= len(n.split()) <= 4 and "," not in n and norm(n) not in {norm(a) for a, _ in noms}][:8]
    for k, (n, m) in enumerate(noms):
        try:
            await calme()
            _, siens = await auteurs.oeuvres(n, familles.get(norm(n), "livre"))
        except Exception as e:
            journal.info("conseils, %s : %s", n, type(e).__name__)
            continue
        from . import rayons
        # ni les chapitres vendus à l'unité, ni un volume seul d'une réédition, ni ce que d'autres ont tiré de son œuvre
        siens = [o for o in rayons._en_series(siens) if o["image"] and not o.get("gratuit") and not RE_BRIBE.search(o["titre"]) and o.get("_lu", 9999) >= 1500 and any(auteurs._meme(n, a) for a in o["auteurs"][:2])]
        siens.sort(key=lambda o: (o.get("_lu") or o["avis"], o["date"] or ""), reverse=True)
        for j, o in enumerate(siens[:6]):
            l.append((o, (.95 if m == "aimes" else .85 if m else .55) - .02 * k - .05 * j, f"De {n}, {MOTS[m]}" if m in MOTS else f"De {n}, que tu as dans ta bibliothèque", "a " + n))
        await asyncio.sleep(.4)


async def _des_proches(u, l):
    """Ce qui raconte la même chose que ses livres et ses BD préférés, d'après leurs résumés et leurs rayons."""
    from . import autour
    siens = [x for x in gouts.graines(u) if x["poids"] > 0 and x["genre"] in ("livre", "bd", "comic", "audio") and x["mot"] in ("aimes", "lis", "as lu")][:10] if u else []
    for k, x in enumerate(siens):
        lot = affinites.lots().get(affinites.trouver(x["sorte"], x["nom"]))
        o = envies.de_la_bibliotheque(lot[0]["id"], None) if lot else x.get("oeuvre")
        if not o:
            continue
        if o["genre"] == "audio":  # un livre écouté fait un bon point de départ pour des livres à lire
            o = {**o, "genre": "livre"}
        try:
            await calme()
            proches = (await autour.de(o, "genre"))["oeuvres"]
        except Exception as e:
            journal.info("conseils, proches de %s : %s", x["nom"], type(e).__name__)
            continue
        for j, y in enumerate(proches[:14]):
            if y["genre"] in ("livre", "bd", "comic") and not RE_BRIBE.search(y["titre"]):
                l.append((y, .92 - .03 * k - .025 * j, f"Proche de {x['nom']}, {MOTS[x['mot']]}", "p " + x["nom"]))


def _pour_changer(u, l):
    """Une petite place pour ce que la personne ne lit pas : le meilleur de trois autres genres, qui changent chaque jour."""
    siens = {classement.RAYONS[g][0] for g in gouts.penchants(u)} if u else set()
    jour = time.strftime("%Y-%m-%d")
    autres = sorted((g for g in APPLE if g not in siens and g not in ("jeunesse", "cuisine", "lgbt", "romans")), key=lambda g: hashlib.md5(f"{jour} {g}".encode()).hexdigest())[:3]
    for g in autres:
        for genre, lot in (("livre", dict(rayons=rayons_apple(g))), ("bd", dict(theme=THEMES[g]) if g in THEMES else None)):
            for o in fonds.feuilleter(genre, page=1, **lot)[0][:12] if lot else []:
                if o.get("est_serie") or not RE_BRIBE.search(o["titre"]):
                    l.append((o, .5, "Pour changer un peu", "changer"))


def _des_genres(u, l):
    """Dans ses genres préférés : les livres et les BD les plus lus du fonds, et ce qui se vend en ce moment."""
    p = gouts.penchants(u) if u else {}
    for g, force in sorted(p.items(), key=lambda x: -x[1])[:9]:
        ident, nom = classement.RAYONS[g][0], classement.NOMS[g]
        for genre, lot, n in (("livre", dict(rayons=rayons_apple(ident)) if ident in APPLE else None, 90), ("bd", dict(theme=THEMES[ident]) if ident in THEMES else None, 60)):
            if lot is None:
                continue
            par_auteur = collections.Counter()
            du_moment = {o["id"] for o in palmares.vendus("livre") if o.get("rayon") in lot.get("rayons", ())} if genre == "livre" else set()
            for page in (1, 2, 3)[:max(1, n // 40 + 1)]:
                for o in fonds.feuilleter(genre, page=page, **lot)[0]:
                    qui = norm((o["auteurs"] or [""])[0])
                    if par_auteur[qui] >= 2 or not o.get("est_serie") and RE_BRIBE.search(o["titre"]):
                        continue
                    par_auteur[qui] += 1
                    lus = min(1, math.log10(o["avis"] + 1) / 3)
                    l.append((o, force * (.32 + .38 * lus) + (.12 if o["id"] in du_moment else 0), f"Un de tes genres : {nom[0].lower() + nom[1:] if not nom.startswith('LGBT') else nom}", "g " + ident))
    comics = parts(u)["comic"] if u else .06
    if comics > .1:
        for o in fonds.feuilleter("comic", page=1)[0] + fonds.feuilleter("comic", page=2)[0]:
            l.append((o, .4, "Tu lis des comics", "g comics"))


def _colles():
    """Les séries de la bibliothèque, espaces retirés : « Ao Ashi » et « Aoashi » sont la même."""
    v = bibliotheque.index()["quand"]
    if _memo.get("v") != v:
        _memo.update(v=v, l={(f == "texte", c.replace(" ", "")) for c, f in bibliotheque.index()["series"] if len(c) > 3})
    return _memo["l"]


def _deja(o):
    if o.get("serie") and any((o["genre"] == "livre", cle_serie(n).replace(" ", "")) in _colles() for n in avoir.noms_de(o)):
        return True
    if o.get("est_serie") or o.get("serie") and o.get("numero") is not None:
        return bool(bibliotheque.tomes_possedes(avoir.noms_de(o), o["genre"]))
    return bibliotheque.possede(o["titre"], o["auteurs"], o["genre"])


def _trier(u, l):
    """Un conseil par œuvre, la meilleure raison gardée ; sans ce qu'on a, ce qu'on a demandé, ni ce qu'on a déjà mis de côté."""
    jour, en_cours = time.strftime("%Y-%m-%d"), demandes.index()
    connues = {c for x in envies.toutes(u) for c in envies.cles(x["oeuvre"])} if u else set()
    connues |= {k for x in (gouts.graines(u) if u else []) for k in [envies._cle(x["sorte"], x["nom"], None if x["serie"] else x["auteurs"])]}
    lots, vus = collections.defaultdict(list), {}
    alea = lambda o: int(hashlib.md5(f"{jour} {o['id']}".encode()).hexdigest()[:4], 16) / 65535 * .14  # la page bouge un peu chaque jour
    siens = gouts.empreintes(u, 20) if u else []
    for o, s, raison, dou in sorted(l, key=lambda x: -x[1]):
        if o["genre"] not in ("manga", "webtoon", "livre", "bd", "comic") or not o["image"] or not adultes.visible(o, True):
            continue
        noms = {(o["genre"] == "livre", cle_serie(n)) for n in (avoir.noms_de(o) if o.get("serie") else [o["titre"]])}
        k = next((vus[n] for n in noms if n in vus), None)
        if k is not None:
            k[1] += .06  # deux raisons valent mieux qu'une
            continue
        c = envies.cles(o)
        if set(c) & connues or any(x in en_cours for x in demandes.cles(o)) or _deja(o):
            continue
        x = [o, s + alea(o), raison, dou]
        if siens:  # ce qui raconte la même chose que ses préférés monte, ce qui ressemble à ce qui lui a déplu descend
            a, nom, mot = gouts.attrait(affinites.portrait(oeuvre=o), siens)
            x[1] += .35 * max(-.5, min(1, a))
            if a >= .45 and dou.startswith("g ") and mot in MOTS:
                x[2:] = [f"Proche de {nom}, {MOTS[mot]}", "p " + nom]
        vus.update(dict.fromkeys(noms, x))
        lots[o["genre"]].append(x)
    return lots


def _meler(lots, part):
    """Chaque catégorie à la mesure des lectures, et jamais trois fois de suite la même raison."""
    for x in lots.values():
        x.sort(key=lambda y: -y[1])
    pris, r, derniers = collections.Counter(), [], []
    while len(r) < MAXI and any(lots.values()):
        g = min((g for g in lots if lots[g]), key=lambda g: (pris[g] + 1) / part.get(g, .06))
        l = lots[g]
        k = next((i for i, x in enumerate(l[:25]) if derniers.count(x[3]) < 1), 0)
        o, _, raison, dou = l.pop(k)
        pris[g] += 1
        derniers = [*derniers, dou][-4:]
        r.append({**o, "resume": o["resume"][:500], "raison": raison})
    return r


async def calculer(u, vite=False):
    """`vite` : seulement avec ce que l'on sait déjà, sans rien demander à personne."""
    l = []
    for f in (lambda *a: _des_series(*a, vite),) if vite else (_des_series, _des_auteurs, _des_proches):
        try:
            await f(u, l)
        except Exception as e:
            journal.warning("conseils : %s", type(e).__name__)
    await asyncio.to_thread(_des_genres, u, l)
    await asyncio.to_thread(_pour_changer, u, l)
    return await asyncio.to_thread(lambda: _meler(_trier(u, l), parts(u) if u else {}))


async def pour(u):
    """La liste entière, tout de suite quand on l'a déjà : celle d'hier s'affiche pendant que celle du jour se prépare."""
    from . import rayons
    i = u["id"] if u else 0
    v = base.cache_lire(f"conseils {i}")
    if not v or v["quand"] < max(time.time() - JOUR / 2, rayons._perimes.get(i, 0)):
        if i not in _taches or _taches[i].done():
            async def faire():
                l = await calculer(u)
                base.cache_ecrire(f"conseils {i}", {"quand": time.time(), "liste": l}, (10 * JOUR) if l else 1800)
                _suites.add(t := asyncio.create_task(relais.preparer([o["image"] for o in l])))
                t.add_done_callback(lambda x: (_suites.discard(x), x.cancelled() or x.exception()))
                return l
            _taches[i] = asyncio.create_task(faire())
        if not v:  # la toute première fois : une première liste tout de suite, la vraie se prépare pendant qu'on la regarde
            l = await calculer(u, True)
            if len(l) < 12:
                with contextlib.suppress(TimeoutError):
                    l = await asyncio.wait_for(asyncio.shield(_taches[i]), 15)
            return l
    return v["liste"]


def encore_bons(l, u):
    """Entre-temps un livre a pu arriver, être demandé ou mis de côté."""
    en_cours, sans = demandes.index(), set(comptes.ecran(u)["sans"]) if u else ()
    connues = {c for x in envies.toutes(u) for c in envies.cles(x["oeuvre"])} if u else set()
    return [o for o in l if o["genre"] not in sans and not connues & set(envies.cles(o)) and not any(c in en_cours for c in demandes.cles(o)) and not _deja(o)]
