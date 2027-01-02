"""Les conseils de chacun. Tout part de ce que la personne aime, finit, note et lit. Pour chacune de ces œuvres, on sait ce que les mêmes lecteurs ont aimé aussi
(voisins) : ce que plusieurs d'entre elles désignent passe devant, ce que tout le monde achète pèse moins, et les meilleurs voisins donnent à leur tour les leurs.
Ses auteurs et ses genres complètent. Chaque conseil dit d'où il vient."""
import asyncio
import collections
import contextlib
import hashlib
import logging
import math
import re
import time

from . import adultes, affinites, auteurs, avoir, base, bibliotheque, classement, comptes, demandes, ecoutes, envies, fonds, gouts, palmares, parcourir, regles, relais, sources, vf, voisins
from .sources import JOUR, calme
from .texte import DESSINES, cle_serie, debut, norm, sans_habit

journal = logging.getLogger("tomarr")
MAXI, PAR_AUTEUR = 600, 3
FORME = 2  # une liste écrite autrement par une version d'avant se refait
CATEGORIES = ("manga", "webtoon", "livre", "bd", "comic", "audio")
DEPART, CERCLE = 60, 16  # les œuvres d'où l'on part, et combien de leurs voisins, par catégorie, donnent aussi les leurs
IDS = classement.IDS
# nos genres -> les rayons d'Apple, puis le thème des BD
APPLE = {"policier": (9032,), "sf": (10063,), "fantasy": (10044,), "horreur": (10048,), "romance": (9003,), "historique": (10047,), "classiques": (10042,), "romans": (10049, 11050, 10065), "jeunesse": (11086, 11165), "poesie": (10093, 11047), "aventure": (10039,), "humour": (9012,),
         "histoire": (9015,), "biographie": (9008,), "societe": (11327, 11076, 10120, 9002), "politique": (9034,), "philosophie": (10091,), "psychologie": (10094,), "sciences": (9019,), "technologie": (9027,), "economie": (10011, 9009), "arts": (11234, 10087, 11021, 10092), "mieux": (10119,),
         "sante": (9025,), "spirituel": (10004, 9018), "cuisine": (9028,), "voyages": (9004,), "guerre": (10078,), "lgbt": (10045,)}
THEMES = {"sf": "sf", "policier": "policier", "historique": "histoire", "histoire": "histoire", "humour": "humour", "jeunesse": "jeunesse", "fantasy": "fantasy", "horreur": "horreur", "guerre": "guerre", "aventure": "aventure", "romance": "amour", "biographie": "biographies", "societe": "societe", "sciences": "sciences"}
MOTS = {"aimes": "que tu aimes", "lis": "que tu lis", "as lu": "que tu as lu", "veux lire": "que tu veux lire"}
_memo = {}
RE_BRIBE = re.compile(r"\bchapitres? \d|\bextraits?\b|\bcoffret\b|le texte du film|\bsc[ée]nario\b|\bint[ée]grale? \d|\bmaximum\b.*\d$|\b(?:partie|volume|saison|livre|tome) (?:n ?)?(?:[2-9]|[1-9]\d)\b", re.I)
# ce qui tourne autour d'une œuvre sans en être une : recueils à plusieurs mains, livres d'images, guides, romans tirés d'un manga
RE_A_COTE = re.compile(r"\bantholog|\bfan ?book|\bart ?book|\billustrations?\b|\bguide ?book|\bguide officiel|\bdata ?book|\bbest of\b|\bshort stories\b|\bone[- ]?shots?\b|\blight novel\b|\broman\b|\bnovel\b|\btanpenshuu?\b|\bshuu\b|\bcolou?r walk\b|\bgaiden\b|\bspin[- ]?off\b", re.I)
RE_PAQUET = re.compile(r"\b(?:coffrets?|packs?|bundle|box ?sets?|lot de \d)\b", re.I)  # plusieurs livres vendus ensemble : on conseille le premier, pas le carton
AUDIO = 200  # ce que la page des livres audio a toujours à montrer, même à qui n'en écoute presque jamais
_taches = {}


def rayons_apple(genre):
    return {str(x) for g in APPLE.get(genre, ()) for x in (g, *palmares.enfants(g))}


def parts(u):
    """Ce que cette personne lit, catégorie par catégorie, en proportion. Personne n'est enfermé : chaque catégorie garde une petite place."""
    n = collections.Counter()
    for x in gouts.graines(u):
        if x["poids"] > 0:
            n[x["genre"]] += x["poids"]
    if sum(n.values()) < 4:
        for f in bibliotheque.index().get("fiches") or []:
            n[parcourir.categorie(f)] += .01
    t = sum(n.values()) or 1
    return {g: n[g] / t + (.03 if g == "audio" else .06) for g in CATEGORIES}


# ---------- ce que les mêmes lecteurs ont aimé ----------
def _depart(u):
    """Ses œuvres de départ, la plus parlante d'abord : [(force, nom, mot, œuvre)]. Sans lecture connue, les séries les plus fournies de la bibliothèque."""
    r, vus = [], set()
    for x in gouts.graines(u) if u else []:
        if x["poids"] <= 0 or len(r) >= DEPART:
            continue
        lot = affinites.lots().get(affinites.trouver(x["sorte"], x["nom"]))
        if o := x.get("oeuvre") or (envies.de_la_bibliotheque(lot[0]["id"]) if lot else None):
            force = min(1, .45 + .17 * x["poids"]) * (.75 if x["mot"] == "veux lire" else 1)
            o = {**o, "genre": x["genre"] if x["genre"] in ("manga", "webtoon", "bd", "comic", "livre", "audio") else o["genre"]}
            if (k := voisins.ident(o)) not in vus:  # le livre lu et le même livre écouté ne font qu'un
                vus.add(k)
                r.append((force, x["nom"], x["mot"], o))
    if len(r) < 5:
        from . import rayons
        pris = {cle_serie(n) for _, n, _, _ in r}
        for famille, genre, n in (("dessin", None, 9), ("texte", "livre", 5)):
            for nom, auteur, _ in rayons.mes_series(famille)[:n]:
                if cle_serie(nom) not in pris and (lot := affinites.lots().get(f"{famille}|{cle_serie(nom)}")) and (o := envies.de_la_bibliotheque(lot[0]["id"])):
                    r.append((.35, nom, "as", {**o, "genre": genre or o["genre"]}))
    return r


async def _preparer(l):
    """Les voisins de ces œuvres. AniList répond pour trois séries à la fois : on les lui demande ensemble."""
    from . import rayons
    dessins = {o.get("serie") or o["titre"]: ", ".join(o["auteurs"][:2]) for o in l if o["genre"] in ("manga", "webtoon")}
    try:
        await rayons._identifier(dessins, True)
    except Exception as e:
        journal.info("conseils, séries : %s", type(e).__name__)
    try:
        await voisins.relever(l)
    except Exception as e:
        journal.info("conseils, livres : %s", type(e).__name__)


def _tribu(o):
    return "anilist" if o["genre"] in ("manga", "webtoon") else "livre" if o["genre"] in ("livre", "audio") else "bd"


def _peser(cercles):
    """`cercles` : [(force, nom, mot, portrait de l'œuvre de départ, sa tribu, ses voisins)]. Rend {œuvre: [points, [(part, nom, mot)], fiche]}."""
    freq, total = {}, collections.Counter(c[4] for c in cercles)
    for t in total:
        freq[t] = voisins.frequence([c[5] for c in cercles if c[4] == t])
    r, portraits = {}, {}
    for force, nom, mot, p, tribu, l in cercles:
        for f, o in l:
            k = voisins.ident(o)
            if k not in portraits:
                portraits[k] = affinites.portrait(oeuvre=o)
            # entre livres, un succès du moment s'achète avec n'importe quoi : ce qui raconte la même chose compte davantage, et la célébrité un peu moins
            accord = 1 if not p else (.75 if tribu == "anilist" else .62) + (.8 if tribu == "anilist" else 1.1) * min(.6, affinites.pareil(p, portraits[k]))
            if tribu == "livre":
                accord *= (1 + o["avis"] / 300) ** -.35
            x = r.setdefault(k, [0, [], o])
            x[1].append((force * f * accord * voisins.rarete(freq[tribu][k], total[tribu]) ** (.5 if tribu == "anilist" else .8), nom, mot))
            if o["avis"] > x[2]["avis"]:
                x[2] = o  # l'édition la plus lue
    for x in r.values():
        x[1].sort(key=lambda y: -y[0])
        x[0] = sum(part * .6 ** i for i, (part, *_) in enumerate(x[1]))
    return r


def _qualite(o):
    """Ce qu'en disent ceux qui l'ont lu, et s'il existe dans la langue de la maison."""
    note, lus = o.get("_note"), o.get("_lu")
    q = .8 + .4 * max(0, min(1, (note - 60) / 30)) if note else .92
    if lus is not None and lus < 4000:
        q *= .7
    if o["genre"] in ("manga", "webtoon") and regles.maison() == "fr" and (v := vf.connue(o)) is not None:
        q *= 1.12 if v else .72
    return q


def _dire(parts_):
    """« Parce que tu aimes Dune et Silo » : la deuxième œuvre n'est citée que si elle compte presque autant que la première.
    Un signe invisible suit ce « et » : dans une autre langue, il le distingue de celui de « Crime et châtiment »."""
    (p, nom, mot), autre = parts_[0], next((x for x in parts_[1:] if x[1] != parts_[0][1]), None)
    dit = "as déjà" if mot == "as" else mot
    if autre and autre[2] == mot and autre[0] > .7 * p and len(nom) + len(autre[1]) < 34:
        return f"Parce que tu {dit} {nom} et\u2060 {autre[1]}"
    return f"Parce que tu {dit} {nom}"


async def _des_lecteurs(u, l, vite=False):
    """`vite` : seulement avec ce que l'on sait déjà, sans rien demander à personne."""
    depart = await asyncio.to_thread(_depart, u)
    if not vite:
        await _preparer([o for *_, o in depart])
    lire = lambda d: [(f, nom, mot, affinites.portrait(oeuvre=o), _tribu(o), v) for f, nom, mot, o in d if (v := voisins.connus(o))]
    un = await asyncio.to_thread(lambda: lire(depart))
    r = await asyncio.to_thread(_peser, un)
    # le second cercle : les voisins de ses meilleurs voisins, qui parlent moins fort
    haut, tetes = collections.defaultdict(float), collections.defaultdict(list)
    for x in r.values():
        haut[_tribu(x[2])] = max(haut[_tribu(x[2])], x[0])
    for x in sorted(r.values(), key=lambda x: -x[0]):
        if len(tetes[_tribu(x[2])]) < CERCLE:
            tetes[_tribu(x[2])].append(x)
    suite = [(.42 * x[0] / haut[t], *x[1][0][1:], x[2]) for t, lot in tetes.items() for x in lot]
    if not vite:
        await _preparer([o for *_, o in suite])
    r = await asyncio.to_thread(lambda: _peser(un + lire(suite)))
    haut.clear()
    for x in r.values():
        x[0] *= _qualite(x[2])
        haut[x[2]["genre"]] = max(haut[x[2]["genre"]], x[0])
    from . import rayons
    series = {o["id"] for o in rayons._une_par_licence([x[2] for x in r.values() if x[2]["genre"] in ("manga", "webtoon")])}
    for x in r.values():
        o = x[2]
        if o["genre"] in ("manga", "webtoon") and o["id"] not in series:
            continue
        l.append((o, .25 + .75 * x[0] / haut[o["genre"]], _dire(x[1]), "s " + x[1][0][1]))


def _des_albums(u, l):
    """Une BD se vend trop peu en numérique pour que ses lecteurs se croisent : à défaut, les séries connues qui racontent la même chose."""
    from . import autour
    for force, nom, mot, o in _depart(u):
        if o["genre"] in ("bd", "comic") and mot in MOTS and len(voisins.connus(o) or []) < voisins.PEU:
            for k, x in enumerate(fonds.proches({**o, "resume": autour._au_dos(o)}, {})[:8]):
                l.append((x, (.62 - .035 * k) * force, f"Dans l'esprit de {nom}", "s " + nom))


async def _des_auteurs(u, l):
    """Ce que ses auteurs ont écrit d'autre : leurs œuvres les plus lues, pas leurs brouillons ni ce que d'autres en ont tiré."""
    noms = [(n, m) for n, m in gouts.auteurs(u).values() if m and m != "veux lire" and 2 <= len(n.split()) <= 4][:16] if u else []
    familles = {}
    for x in gouts.graines(u) if u else []:
        for a in x["auteurs"]:
            familles.setdefault(norm(a), "dessin" if x["genre"] in ("manga", "webtoon") else "livre")
    if len(noms) < 4:
        noms += [(n, "") for n, _ in sorted(bibliotheque.index()["auteurs"].items(), key=lambda x: (-x[1], x[0])) if 2 <= len(n.split()) <= 4 and "," not in n and norm(n) not in {norm(a) for a, _ in noms}][:6]
    from . import rayons
    for k, (n, m) in enumerate(noms):
        try:
            await calme()
            _, siens = await auteurs.oeuvres(n, familles.get(norm(n), "livre"))
        except Exception as e:
            journal.info("conseils, %s : %s", n, type(e).__name__)
            continue
        siens = [o for o in rayons._en_series(siens) if not o.get("_a_part") and o.get("_lu", 9999) >= 2500 and any(auteurs._meme(n, a) for a in o["auteurs"][:2]) and len(o["auteurs"]) < 4]
        lus = lambda o: o.get("_lu") or o["avis"]
        siens.sort(key=lambda o: (lus(o), o["date"] or ""), reverse=True)
        for j, o in enumerate(siens[:3]):
            if j and lus(o) < lus(siens[0]) * .05:
                break
            l.append((o, (.72 if m == "aimes" else .62 if m else .4) - .015 * k - .08 * j, f"De {n}, {MOTS[m]}" if m in MOTS else f"De {n}, que tu as dans ta bibliothèque", "a " + n))
        await asyncio.sleep(.4)


# ---------- ses genres, et une fenêtre sur le reste ----------
def _pour_changer(u, l):
    """Une petite place pour ce que la personne ne lit pas : le meilleur de trois autres genres, qui changent chaque jour."""
    siens = {classement.RAYONS[g][0] for g in gouts.penchants(u)} if u else set()
    jour = time.strftime("%Y-%m-%d")
    autres = sorted((g for g in APPLE if g not in siens and g not in ("jeunesse", "cuisine", "lgbt", "romans")), key=lambda g: hashlib.md5(f"{jour} {g}".encode()).hexdigest())[:3]
    for g in autres:
        for genre, lot in (("livre", dict(rayons=rayons_apple(g))), ("bd", dict(theme=THEMES[g]) if g in THEMES else None)):
            for o in fonds.feuilleter(genre, page=1, **lot)[0][:8] if lot else []:
                l.append((o, .42, "Pour changer un peu", "changer"))


def _des_genres(u, l):
    """Dans ses genres préférés : les livres et les BD les plus lus du fonds, et ce qui se vend en ce moment. C'est ce qui reste quand ses lectures n'ont plus rien à dire."""
    p = gouts.penchants(u) if u else {}
    for g, force in sorted(p.items(), key=lambda x: -x[1])[:8]:
        ident, nom = classement.RAYONS[g][0], classement.NOMS[g]
        for genre, lot, n in (("livre", dict(rayons=rayons_apple(ident)) if ident in APPLE else None, 90), ("bd", dict(theme=THEMES[ident]) if ident in THEMES else None, 60)):
            if lot is None:
                continue
            par_auteur = collections.Counter()
            du_moment = {o["id"] for o in palmares.vendus("livre") if o.get("rayon") in lot.get("rayons", ())} if genre == "livre" else set()
            for page in (1, 2, 3)[:max(1, n // 40 + 1)]:
                for o in fonds.feuilleter(genre, page=page, **lot)[0]:
                    qui = norm((o["auteurs"] or [""])[0])
                    if par_auteur[qui] >= 2:
                        continue
                    par_auteur[qui] += 1
                    lus = min(1, math.log10(o["avis"] + 1) / 3)
                    l.append((o, force * (.06 + .2 * lus) + (.08 if o["id"] in du_moment else 0), f"Un de tes genres : {nom[0].lower() + nom[1:] if not nom.startswith('LGBT') else nom}", "g " + ident))
    if u and parts(u)["comic"] > .1:
        for o in fonds.feuilleter("comic", page=1)[0] + fonds.feuilleter("comic", page=2)[0]:
            l.append((o, .2, "Tu lis des comics", "g comics"))


# ---------- ce que l'on a déjà ----------
def _miens():
    """Ce qu'il y a dans la bibliothèque, par nom : (les séries dessinées, sans espaces), {famille d'auteur: les noms de ses livres}, (les séries dessinées)."""
    i = bibliotheque.index()
    v = bibliotheque.etat(i)
    if _memo.get("v") != v:
        colles, par, dessins = {c.replace(" ", "") for c, f in i["series"] if f == "dessin" and len(c) > 3}, collections.defaultdict(set), {c for c, f in i["series"] if f == "dessin" and len(c) > 4}
        for f in i.get("fiches") or []:
            if f["sorte"] != "dessin":
                for a in f["auteurs"][:2]:
                    if m := norm(a).split():
                        par[m[-1]] |= {c for n in (f["serie"], f["titre"]) if n and len(c := cle_serie(n)) > 3}
        _memo.update(v=v, l=(colles, par, dessins))
    return _memo["l"]


def _deja(o):
    """On l'a, sous ce nom ou sous un autre : « Le cycle de Fondation » quand on lit « Fondation », « One Piece Roman » quand on lit « One Piece »."""
    if o["genre"] == "audio":  # l'avoir à lire n'empêche pas de l'écouter
        return bibliotheque.possede(o["titre"], o["auteurs"], "audio")
    colles, par, dessins = _miens()
    noms = [cle_serie(n) for n in avoir.noms_de(o)]
    if o["genre"] == "livre":
        a = norm((o["auteurs"] or [""])[0]).split()
        siens, titre = par.get(a[-1], ()) if a else (), cle_serie(o["titre"])
        if any(voisins.dans(x, n) or voisins.dans(n, x) for x in siens for n in {*noms, titre} if len(n) > 3):
            return True
    elif any(n.replace(" ", "") in colles for n in noms) or any(n.startswith(x + " ") for n in noms for x in [" ".join(n.split()[:k]) for k in range(1, len(n.split()))] if x in dessins):
        return True
    if o.get("est_serie") or o.get("serie") and o.get("numero") is not None:
        return bool(avoir.eus(o))
    return bibliotheque.possede(o["titre"], o["auteurs"], o["genre"])


def _bonne(o):
    """Une œuvre à part entière, avec une vraie couverture."""
    noms = " ".join([o["titre"], o.get("serie") or "", *(o.get("alias") or [])[:2]])
    return bool(o["image"]) and not o.get("gratuit") and not RE_A_COTE.search(noms) and not RE_PAQUET.search(noms) and (o.get("est_serie") or not RE_BRIBE.search(o["titre"])) and relais.presentable(o) \
        and not (o["genre"] in ("manga", "webtoon") and o["total"] == 1 and (o.get("_lu") or 0) < 25000) and (o["genre"] != "livre" or fonds.edite(o)) \
        and (o["genre"] != "audio" or ecoutes.entier(o) and sources.digne(o, True) and o["langue"] in (None, regles.maison()))


def _lus(u):
    """Les livres qu'elle connaît, aime, attend ou a mis sur sa liste, sous toutes leurs formes : un conseil audio ne lui relit pas un livre déjà lu."""
    l = [x["oeuvre"] for x in envies.toutes(u)] + [d["oeuvre"] for d in demandes.partagees() if u["id"] in d["par"]] + [{"titre": x["nom"], "auteurs": x["auteurs"]} for x in gouts.graines(u) if x["sorte"] != "dessin"] if u else []
    return ecoutes.repertoire(o for o in l if o.get("genre") not in DESSINES)


def _trier(u, l):
    """Un conseil par œuvre, la meilleure raison gardée ; sans ce qu'on a, ce qu'on a demandé, ni ce qu'on a déjà mis de côté."""
    jour = time.strftime("%Y-%m-%d")
    connues = {c for x in envies.toutes(u) for c in envies.cles(x["oeuvre"])} if u else set()
    connues |= {k for x in (gouts.graines(u) if u else []) for k in [envies._cle(x["sorte"], x["nom"], None if x["serie"] else x["auteurs"])]}
    lots, vus, signes = collections.defaultdict(list), {}, collections.Counter()
    alea = lambda o: int(hashlib.md5(f"{jour} {o['id']}".encode()).hexdigest()[:4], 16) / 65535 * .05  # la page bouge un peu chaque jour
    siens, lus = gouts.empreintes(u, 20) if u else [], _lus(u)
    for o, s, raison, dou in sorted(l, key=lambda x: -x[1]):
        if o["genre"] not in CATEGORIES or not _bonne(o) or not adultes.visible(o, True):
            continue
        ecoute = o["genre"] == "audio"
        noms = {("audio" if ecoute else o["genre"] == "livre", sans_habit(cle_serie(n))) for n in (avoir.noms_de(o) if o.get("serie") and not ecoute else [ecoutes.court(o["titre"])] if ecoute else [o["titre"]])}
        k = next((vus[n] for n in noms if n in vus), None)
        if k is not None:
            k[1] += .05  # deux raisons valent mieux qu'une
            continue
        if set(envies.cles(o)) & connues or ecoute and ecoutes.connue(o, lus) or demandes.trouver(o) or _deja(o):
            continue
        auteur = (o["genre"], norm((o["auteurs"] or [""])[0]))
        if auteur[1] and signes[auteur] >= PAR_AUTEUR:  # un auteur prolifique ne remplit pas la page à lui seul
            continue
        signes[auteur] += 1
        x = [o, s + alea(o), raison, dou]
        if siens and dou[:2] in ("g ", "a "):  # ce qui raconte la même chose que ses préférés monte, ce qui ressemble à ce qui lui a déplu descend
            p = affinites.portrait(oeuvre=o)
            a, nom, mot = gouts.attrait(p, siens)
            x[1] += .25 * max(-.5, min(1, a))
            if a >= .5 and p["mots"] and dou.startswith("g ") and mot in MOTS:  # deux séries « d'action » ne se ressemblent pas pour autant
                x[2:] = [f"Proche de {nom}, {MOTS[mot]}", "s " + nom]
        vus.update(dict.fromkeys(noms, x))
        lots[o["genre"]].append(x)
    return lots


def _meler(lots, part):
    """Ce qui se lit, mêlé ; puis ce qui s'écoute, à part : la page le glissera entre les autres."""
    audio = {"audio": lots.pop("audio", [])}
    return _enfiler(lots, part, MAXI) + _enfiler(audio, part, AUDIO)


def _enfiler(lots, part, maxi):
    """Chaque catégorie à la mesure des lectures, et jamais deux fois la même raison dans la même poignée de livres."""
    for x in lots.values():
        x.sort(key=lambda y: -y[1])
    pris, r, derniers = collections.Counter(), [], collections.defaultdict(list)
    while len(r) < maxi and any(lots.values()):
        g = min((g for g in lots if lots[g]), key=lambda g: (pris[g] + 1) / part.get(g, .06))
        l = lots[g]
        k = next((i for i, x in enumerate(l[:25]) if x[3] not in derniers[g]), 0)
        o, _, raison, dou = l.pop(k)
        pris[g] += 1
        derniers[g] = [*derniers[g], dou][-4:]
        r.append({**{c: v for c, v in o.items() if not c.startswith("_")}, "resume": debut(o["resume"], 500), "raison": raison})
    return r


def glisser(l, audio, u):
    """Tout mêlé, un livre audio vient de loin en loin, à la mesure de ce que la personne écoute ; jamais le même livre à lire et à écouter."""
    lus = ecoutes.repertoire(o for o in l if o["genre"] == "livre")
    audio = [o for o in audio if not ecoutes.connue(o, lus)]
    if not l:
        return audio
    r, pas, reste = [], max(3, round(1 / parts(u)["audio"]) - 1), iter(audio)
    for k, o in enumerate(l):
        r.append(o)
        if k % pas == pas // 2 and (x := next(reste, None)):
            r.append(x)
    return r


MEILLEURS = (("webtoons-notes", "Très bien noté"), ("webtoons", "En ce moment"), ("mangas-notes", "Très bien noté"), ("comics-essentiels", "Un indispensable"), ("bd-essentielles", "Un indispensable"))


async def _des_meilleurs(u, l):
    """D'une catégorie que l'on ouvre à peine, les lectures ne disent rien : ses meilleurs titres, ceux qui ressemblent à ce que l'on aime d'abord."""
    from . import rayons
    for ident, dit in MEILLEURS:
        for page in (1, 2):
            try:
                r = await asyncio.wait_for(rayons.rayon(ident, page), 20)
            except Exception as e:
                journal.info("conseils, %s : %s", ident, type(e).__name__)
                break
            l += [(o, .1 - .001 * k - .04 * (page - 1), dit, "g " + ident) for k, o in enumerate(r["oeuvres"])]


async def calculer(u, vite=False):
    l = []
    for f in (lambda *a: _des_lecteurs(*a, vite), lambda *a: ecoutes.ajouter(*a, vite)) if vite else (_des_lecteurs, _des_auteurs, _des_meilleurs, ecoutes.ajouter):
        try:
            await f(u, l)
        except Exception as e:
            journal.warning("conseils : %s", type(e).__name__)
    await asyncio.to_thread(_des_albums, u, l)
    await asyncio.to_thread(_des_genres, u, l)
    await asyncio.to_thread(_pour_changer, u, l)
    return await asyncio.to_thread(lambda: _meler(_trier(u, l), parts(u) if u else {}))


_gardees = {}  # personne -> (jusqu'à quand sa liste vaut, la liste)


def _gardee(i):
    """Huit cents livres et leurs résumés : ils ne se rouvrent que quand ils ont changé, pas une fois par rangée de l'accueil."""
    l, x = base.sql("SELECT expire FROM cache WHERE cle=? AND expire>?", f"conseils {i}", time.time()), _gardees.get(i)
    if not l:
        return None
    if not x or x[0] != l[0]["expire"]:
        x = (l[0]["expire"], base.cache_lire(f"conseils {i}"))
        for k in list(_gardees)[:-5]:
            _gardees.pop(k, None)
        _gardees[i] = x
    return x[1]


async def pour(u):
    """La liste entière, tout de suite quand on l'a déjà : celle d'hier s'affiche pendant que celle du jour se prépare."""
    from . import rayons
    i = u["id"] if u else 0
    v = await asyncio.to_thread(_gardee, i)
    if v and v.get("forme") != FORME:
        v = None
    if not v or v["quand"] < max(time.time() - JOUR / 2, rayons._perimes.get(i, 0)):
        if i not in _taches or _taches[i].done():
            async def faire():
                l = await calculer(u)
                await asyncio.to_thread(base.cache_ecrire, f"conseils {i}", {"quand": time.time(), "liste": l, "forme": FORME}, (10 * JOUR) if l else 1800)
                vf.prevoir(l[:240], True)
                relais.prevoir([o["image"] for o in vf.habiller(l[:200])] + [o["image"] for o in l if o["genre"] == "audio"][:40])
                return l
            _taches[i] = asyncio.create_task(faire())
        if not v:  # la toute première fois : une première liste tout de suite, la vraie se prépare pendant qu'on la regarde
            l = await calculer(u, True)
            if len(l) < 12:
                with contextlib.suppress(TimeoutError):
                    l = await asyncio.wait_for(asyncio.shield(_taches[i]), 15)
            return l
    return v["liste"]


_tris = {}  # personne -> (de quoi dépend le tri, les places de ceux qui restent)


def encore_bons(l, u):
    """Entre-temps un livre a pu arriver, être demandé ou mis de côté. Le tri se garde tant que rien de tout cela ne bouge."""
    i, sans = u["id"] if u else 0, set(comptes.ecran(u)["sans"]) if u else ()
    cle = (hash(tuple(o["id"] for o in l)), parcourir.etat_collection(), base.version("envies"), gouts.signature(u) if u else 0, frozenset(sans))
    if _tris.get(i, (None,))[0] != cle:
        _tris[i] = (cle, _restent(l, u, sans))
    return [l[k] for k in _tris[i][1]]


def _restent(l, u, sans):
    connues = {c for x in envies.toutes(u) for c in envies.cles(x["oeuvre"])} if u else set()
    lus = _lus(u)
    return [k for k, o in enumerate(l) if o["genre"] not in sans and not connues & set(envies.cles(o)) and not (o["genre"] == "audio" and ecoutes.connue(o, lus)) and not demandes.trouver(o) and not _deja(o)]
