"""Les livres audio conseillés à chacun : ce que les auditeurs de ses œuvres ont aussi écouté, ce que ses auteurs ont d'autre à entendre, et les classiques
et les prix, les plus proches de ses goûts d'abord. Ni voix de synthèse, ni programme vendu au kilomètre, ni suite d'une histoire que l'on n'a pas commencée."""
import asyncio
import logging
import math
import re

import httpx

from . import affinites, auteurs, base, classement, demandes, gouts, regles, sources, voisins
from .sources import JOUR
from .texte import cle_serie, debut, norm

journal = logging.getLogger("tomarr")
GARDE, VIDE = 30 * JOUR, 10 * JOUR
DEPART, CERCLE, AUTEURS = 40, 14, 12  # les œuvres d'où l'on part, combien de leurs voisins donnent aussi les leurs, et combien d'auteurs
# les listes que des lecteurs et des jurys ont faites : aucune ne dépend des ventes
REPERES = (("audio-francais", "Un grand classique"), ("audio-ideale", "Un grand classique"), ("audio-cent", "Un grand classique"), ("audio-goncourt", "Prix Goncourt"), ("audio-libraires", "Prix des Libraires"), ("audio-policier-prix", "Polar primé"))
# nos genres -> le rayon d'Audible
RAYONS = {"policier": "audio-policier", "sf": "audio-science-fiction", "fantasy": "audio-fantasy", "horreur": "audio-horreur", "aventure": "audio-aventure", "historique": "audio-roman-histoire", "classiques": "audio-classiques", "romans": "audio-romans", "poesie": "audio-theatre",
          "humour": "audio-humour", "jeunesse": "audio-jeunesse", "romance": "audio-romance", "histoire": "audio-histoire", "biographie": "audio-bio", "societe": "audio-sociologie", "politique": "audio-politique", "philosophie": "audio-philo", "psychologie": "audio-psycho",
          "sciences": "audio-sciences", "economie": "audio-economie", "arts": "audio-arts", "spirituel": "audio-spiritualite", "voyages": "audio-voyage", "guerre": "audio-guerre", "lgbt": "audio-lgbt"}
RE_CROCHETS, RE_DEUX_POINTS = re.compile(r"\s*[(\[][^)\]]*[)\]]?"), re.compile(r"\s*:\s.*$|\s+[-–]\s.*$")
LETTRES = {"2": "deux", "3": "trois", "4": "quatre", "5": "cinq", "6": "six", "7": "sept", "8": "huit", "9": "neuf", "10": "dix", "12": "douze", "15": "quinze", "20": "vingt", "30": "trente", "50": "cinquante", "80": "quatre vingts", "100": "cent", "000": "mille", "1000": "mille"}
_maitres = {}
RE_PREMIER = re.compile(r"(?<=\w)[ ,;:.(-]+(?:(?:volume|tome|partie|livre|vol)\.? )?(?:1|I)\)?$")
RE_SUITE = re.compile(r"\b(?:parties?|tomes?|volumes?|vol|livres?|saisons?|[ée]pisodes?)\b[ .]*(?:[2-9]|[1-9]\d|i{2,3}|iv|vi{0,3}|ix|x)\b|\bt(?:[2-9]|[1-9]\d)\b|[ ,](?:[2-9]|1\d)$", re.I)


def court(nom):
    """« Un palais d'épines et de roses (ACOTAR) », « Ambessa : Choisie par le loup » : le nom par lequel on en parle."""
    nom = RE_DEUX_POINTS.sub("", RE_CROCHETS.sub("", nom)).strip() or nom
    return nom if len(nom) < 45 else re.sub(r"\s+en \d+ .*$", "", nom)  # « … pour les nuls en 50 notions clés »


def _noms(o):
    """(le livre, le livre sans son sous-titre), quelle que soit l'édition : « 80 jours » et « quatre-vingts jours » n'en font qu'un."""
    en_lettres = lambda t: re.sub(r"\d+", lambda m: LETTRES.get(m[0], m[0]), norm(t))
    t, qui = RE_CROCHETS.sub("", o.get("serie") if o.get("est_serie") and o.get("serie") else o["titre"]), norm((o["auteurs"] or [""])[0]).split()[-1:]
    t = RE_PREMIER.sub("", t.strip())  # « Le comte de Monte-Cristo 1 »
    return tuple(" ".join([cle_serie(en_lettres(x)), *qui]) for x in (t, RE_DEUX_POINTS.sub("", t) or t))


def repertoire(oeuvres):
    """De quoi reconnaître ces œuvres sous une autre édition."""
    l = [_noms(o) for o in oeuvres]
    return {a for a, _ in l}, {b for _, b in l}


def connue(o, rep):
    """« Germinal : Les Rougon-Macquart » est « Germinal » ; deux enquêtes « Sherlock Holmes : … » restent deux livres."""
    a, b = _noms(o)
    return a in rep[0] or b in rep[0] or a in rep[1]


def entier(o):
    """Ce que l'on peut commencer : ni le tome 4 d'une série, ni la deuxième moitié d'un roman coupé en deux."""
    return (o["numero"] is None or o["numero"] < 1.2) and not RE_SUITE.search(re.sub(r"\s*[:(].*$", "", o["titre"])) and not RE_SUITE.search(o["titre"])


def depart(u):
    """Ce qui parle pour ses oreilles : ses livres, à lire ou à écouter, puis ce qu'il a demandé. [(force, nom, mot, œuvre)], le plus parlant d'abord."""
    from . import conseils
    r = [(f * (1 if o["genre"] == "audio" else .85), nom, mot, o) for f, nom, mot, o in conseils._depart(u) if o["genre"] in ("livre", "audio")]
    vus = {voisins.ident(o) for *_, o in r}
    for d in demandes.partagees() if u else []:
        o = d["oeuvre"]
        if o["genre"] in ("livre", "audio") and u["id"] in d["par"] and (k := voisins.ident(o)) not in vus:
            vus.add(k)
            r.append((.7 if o["genre"] == "audio" else .5, o.get("serie") if o["est_serie"] and o.get("serie") else o["titre"], "as demandé", o))
    return [(f, court(nom), mot, o) for f, nom, mot, o in sorted(r, key=lambda x: -x[0])[:DEPART]]


async def echos(o, vite=False):
    """[[force, livre audio]] : ce que ses auditeurs ont aussi écouté, le plus proche d'abord. `vite` : seulement ce que l'on sait déjà."""
    cle = "echos " + voisins.ident(o)
    if (v := base.cache_lire(cle)) is not None or vite:
        return v or []
    a = await voisins.chez_audible(o)
    nom, l = cle_serie(o.get("serie") or o["titre"]), await sources.audible_proches(a) if a else []
    await asyncio.sleep(.3)
    sien = lambda x: voisins.ident(x) == voisins.ident(o) or sources._memes_auteurs(x, o) and (cle_serie(x["serie"] or "") == nom or voisins.dans(nom, cle_serie(x["titre"])))
    r = [[round(.96 ** k, 3), {**x, "resume": debut(x["resume"], 500)}] for k, x in enumerate(x for x in l if not sien(x))]
    base.cache_ecrire(cle, r, GARDE if r else VIDE)
    return r


def _de_maitre(o):
    """Ce que des lecteurs et des jurys ont retenu passe devant, puis le reste de leurs auteurs ; ce qu'aucun éditeur reconnu ne signe attend derrière."""
    from . import rayons
    if not _maitres:
        l = [x for ident, _ in REPERES for x in rayons._listes().get(ident, [])]
        _maitres.update(livres={_noms(sources.oeuvre(**x))[1] for x in l}, auteurs={norm(x["auteurs"][0]) for x in l if x["auteurs"]})
    return 1.3 if _noms(o)[1] in _maitres["livres"] else 1.18 if norm((o["auteurs"] or [""])[0]) in _maitres["auteurs"] else 1 if sources.EDITEURS.search(o["editeur"] or "") else .6


def _estime(o):
    """Ce qu'en disent ceux qui l'ont écouté. Trois avis enthousiastes ne font pas un succès."""
    return _de_maitre(o) * (.6 + .4 * min(1, math.log10(o["avis"] + 1) / 2)) * (.8 + .3 * max(0, min(1, ((o["note"] or 4.3) - 3.8) / .9)))


async def _cercle(d, vite):
    """Les échos de ces œuvres, prêts à être pesés. Audible en panne : on garde ce que l'on a."""
    r, rates = [], 0
    for force, nom, mot, o in d:
        try:
            if l := await echos(o, vite or rates > 2):
                r.append((force, nom, mot, affinites.portrait(oeuvre=o), "audio", l))
        except (httpx.HTTPError, KeyError, ValueError) as e:
            rates += 1
            journal.info("échos de %s : %s", o["titre"], type(e).__name__)
    return r


async def _des_auditeurs(d, l, vite):
    from . import conseils
    un = await _cercle(d, vite)
    r = await asyncio.to_thread(conseils._peser, un)
    tetes = sorted(r.values(), key=lambda x: -x[0])[:CERCLE]
    suite = [(.42 * x[0] / tetes[0][0], *x[1][0][1:], x[2]) for x in tetes]  # les voisins de ses meilleurs voisins, qui parlent moins fort
    r = await asyncio.to_thread(conseils._peser, un + await _cercle(suite, vite))
    for x in r.values():
        x[0] *= _estime(x[2])
    haut, appui = max((x[0] for x in r.values()), default=1), min(1, 1.15 * max((f for f, *_ in d), default=0))  # une série qui est juste dans la bibliothèque ne dit presque rien de la personne
    l += [(x[2], (.25 + .75 * x[0] / haut) * appui, conseils._dire(x[1]), "s " + x[1][0][1]) for x in r.values()]


async def _des_auteurs(d, l):
    """Ce que ses auteurs ont d'autre à entendre : leurs livres les plus écoutés."""
    from . import conseils, rayons
    noms = {}
    for force, _, mot, o in d:
        for a in o["auteurs"][:1]:
            if mot not in ("veux lire", "as") and len(norm(a)) > 4 and not re.search(r"\d|,|collectif|anonyme", a, re.I):
                noms.setdefault(norm(a), (a, mot))
    for k, (a, mot) in enumerate(list(noms.values())[:AUTEURS]):
        try:
            siens = [o for o in await sources.audible(auteur=a, limite=50, tri="BestSellers") if any(auteurs._meme(a, x) for x in o["auteurs"]) and sources.digne(o, True) and entier(o)]
        except (httpx.HTTPError, KeyError, ValueError) as e:
            journal.info("à écouter, %s : %s", a, type(e).__name__)
            continue
        for j, o in enumerate(rayons._uniques(sorted(siens, key=lambda o: -o["avis"]))[:4]):
            l.append((o, (.72 if mot == "aimes" else .62 if mot in conseils.MOTS else .56) - .012 * k - .07 * j, f"De {a}, {conseils.MOTS[mot]}" if mot in conseils.MOTS else f"Un autre livre de {a}", "a " + a))
        await asyncio.sleep(.3)


def _reperes(l):
    """Les classiques et les prix. Ils sont écrits d'avance : il y a toujours de quoi conseiller, même sans rien savoir de la personne."""
    from . import rayons
    if regles.maison() != "fr":
        return
    for ident, dit in REPERES:
        for k, o in enumerate(rayons._listes().get(ident, [])):
            l.append((sources.oeuvre(**o), .46 - .002 * k, dit, "g " + ident))


async def _des_genres(u, l):
    """Dans ses genres préférés, ce qui s'écoute le plus."""
    from . import rayons
    for g, force in sorted(gouts.penchants(u).items() if u else (), key=lambda x: -x[1]):
        ident, nom = classement.RAYONS[g][0], classement.NOMS[g]
        if force < .25 or not (r := RAYONS.get(ident)) or r not in rayons.RAYONS:
            continue
        try:
            trouves = (await asyncio.wait_for(rayons.rayon(r), 20))["oeuvres"]
        except Exception as e:
            journal.info("à écouter, %s : %s", r, type(e).__name__)
            continue
        l += [(o, .12 + .2 * force * _estime(o) - .002 * k, f"Un de tes genres : {nom[0].lower() + nom[1:] if not nom.startswith('LGBT') else nom}", "g " + ident) for k, o in enumerate(trouves)]


async def ajouter(u, l, vite=False):
    """Ajoute à `l` de quoi remplir ses conseils audio : [(œuvre, note, raison, d'où)]. `vite` : sans rien demander à personne."""
    _reperes(l)
    d = await asyncio.to_thread(depart, u)
    await _des_auditeurs(d, l, vite)
    if not vite:
        await _des_auteurs(d, l)
        if regles.maison() == "fr":
            await _des_genres(u, l)
