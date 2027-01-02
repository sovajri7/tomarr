"""Les rayons de l'accueil : tendances, meilleures ventes, et ce qui te ressemble d'après ta bibliothèque."""
import asyncio
import collections
import functools
import json
import logging
import re
import time
from pathlib import Path

from . import adultes, avoir, base, bibliotheque, comptes, connus, demandes, departements, fonds, gouts, homonymie, indexeurs, libres, palmares, regles, relais, sources, tirage, vf
from .sources import JOUR, _CHAMPS, _json, _anilist, _series, apple, audible, digne, doucement, fiche, norm, oeuvre, un_genre
from .texte import cle_serie, couverture, debut, mots, nom_probable, sans_habit

journal = logging.getLogger("tomarr")
PAR_PAGE = 40

# id -> (titre, source, réglage)
RAYONS = {
    "pourtoi": ("Pour toi", "toi", None), **{"pourtoi-" + g: ("Pour toi", "toi", g) for g in ("livre", "bd", "comic", "manga", "webtoon", "audio")}, "completer": ("Des tomes te manquent", "completer", None), "completer-livre": ("Des tomes te manquent", "completer", ("livre",)),
    "completer-manga": ("Des tomes te manquent", "completer", ("manga", "webtoon")), "completer-bd": ("Des tomes te manquent", "completer", ("bd",)), "completer-comic": ("Des tomes te manquent", "completer", ("comic",)),
    "frais": ("Fraîchement arrivés sur tes sources", "frais", None), "frais-livre": ("Livres fraîchement arrivés sur tes sources", "frais", ("livre",)),
    "frais-bd": ("Fraîchement arrivées sur tes sources", "frais", ("bd",)), "frais-comic": ("Fraîchement arrivés sur tes sources", "frais", ("comic",)), "frais-manga": ("Fraîchement arrivés sur tes sources", "frais", ("manga", "webtoon")),
    "auteurs": ("De tes auteurs", "auteurs", None),
    "mangas": ("Mangas du moment", "moment", "manga"),
    "mangas-neufs": ("Nouvelles séries manga", "anilist", {"countryOfOrigin": "JP", "sort": "POPULARITY_DESC", "neuf": True}),
    "mangas-notes": ("Mangas les mieux notés", "anilist", {"countryOfOrigin": "JP", "sort": "SCORE_DESC"}),
    "mangas-finis": ("Séries terminées, à lire d'une traite", "anilist", {"countryOfOrigin": "JP", "sort": "POPULARITY_DESC", "status": "FINISHED", "volumes_lesser": 21}),
    "webtoons": ("Webtoons du moment", "moment", "webtoon"),
    "webtoons-notes": ("Webtoons les mieux notés", "anilist", {"countryOfOrigin": "KR", "sort": "SCORE_DESC"}),
    "webtoons-neufs": ("Nouveaux webtoons", "anilist", {"countryOfOrigin": "KR", "sort": "POPULARITY_DESC", "neuf": True}),
    "webtoons-finis": ("Webtoons terminés", "anilist", {"countryOfOrigin": "KR", "sort": "POPULARITY_DESC", "status": "FINISHED"}),
    "manhuas": ("Venus de Chine", "anilist", {"countryOfOrigin": "CN", "sort": "TRENDING_DESC"}),
    "livres": ("Les plus vendus cette semaine", "ventes", None), "manga-ventes": ("Mangas les plus vendus en France", "ventes", 10016),
    "bd": ("BD les plus vendues", "ventes", 9026), "romans-graphiques": ("Romans graphiques", "ventes", 10015), "bd-autres": ("Bandes dessinées à découvrir", "ventes", 50000090),
    "litterature": ("Romans et littérature", "ventes", 9031), "policier": ("Policiers et thrillers", "ventes", 9032), "sf": ("Science-fiction", "ventes", 10063),
    "fantasy": ("Fantasy", "ventes", 10044), "romance": ("Romance", "ventes", 9003), "historique": ("Romans historiques", "ventes", 10047), "horreur": ("Horreur", "ventes", 10048),
    "classiques": ("Classiques", "ventes", 10042), "ados": ("Jeunes adultes", "ventes", 11165), "enfants": ("Pour les enfants", "ventes", 11086),
    "bio": ("Biographies et mémoires", "ventes", 9008), "essais": ("Essais et sciences humaines", "ventes", 9002), "histoire": ("Histoire", "ventes", 9015),
    "developpement": ("Développement personnel", "ventes", 10119), "business": ("Entreprise et argent", "ventes", 9009), "sciences": ("Science et nature", "ventes", 9019),
    "cuisine": ("Cuisine et vin", "ventes", 9028), "humour": ("Humour", "ventes", 9012),
}
for _p, _pays, _nom in (("m", "JP", "Mangas"), ("w", "KR", "Webtoons")):
    for _g, _t in (("Action", "d'action"), ("Romance", "romantiques"), ("Fantasy", "fantastiques"), ("Horror", "d'horreur"), ("Sports", "de sport"), ("Sci-Fi", "de science-fiction"),
                   ("Slice of Life", "du quotidien"), ("Psychological", "psychologiques"), ("Mystery", "à mystère"), ("Comedy", "drôles"), ("Drama", "dramatiques")):
        RAYONS[f"{_p}-{norm(_g).replace(' ', '-')}"] = (f"{_nom} {_t}", "anilist", {"countryOfOrigin": _pays, "sort": "POPULARITY_DESC", "genre": _g})
RAYONS |= departements.RAYONS
# le bout de chaque rayon de livres : tout le fonds de ses genres
for _k, (_i, _nom, _icone, _l, _f) in enumerate(departements.DEPARTEMENTS["livre"]):
    if _n := {str(x) for y in _l.split() if RAYONS[y][1] == "ventes" for x in (RAYONS[y][2], *palmares.enfants(RAYONS[y][2]))}:
        RAYONS["fonds-" + _i] = ("Tout le rayon", "fonds", {"genre": "livre", "rayons": _n})
        departements.DEPARTEMENTS["livre"][_k] = (_i, _nom, _icone, f"{_l} fonds-{_i}", _f)

# Ces rayons n'existent que si le contenu X est activé, chacun au bas de son onglet.
X = {"livre": "x-livre", "bd": "x-bd", "manga": "x-manga", "webtoon": "x-webtoon"}
RAYONS |= {
    "x-livre": ("Littérature érotique", "x", "livre"), "x-bd": ("BD pour adultes", "x", "bd"),
    "x-manga": ("Mangas pour adultes", "anilist", {"countryOfOrigin": "JP", "sort": "POPULARITY_DESC", "adulte": True}),
    "x-webtoon": ("Webtoons pour adultes", "anilist", {"countryOfOrigin": "KR", "sort": "POPULARITY_DESC", "adulte": True}),
}

DEPARTEMENTS = departements.DEPARTEMENTS
LISTES = Path(__file__).parent / "data" / "selections.json"


# ---------- sources ----------
async def _de_anilist(r, page):
    f = f"type:MANGA,isAdult:{'true' if r.get('adulte') else 'false'},format_in:[MANGA,ONE_SHOT]"
    for k, v in r.items():
        if k == "adulte":
            continue
        if k == "neuf":
            f += f",startDate_greater:{time.localtime().tm_year - 1}0000"
        elif k == "sort":
            f += f",sort:{v}"
        elif k in ("genre", "tag"):
            f += f',{k}:"{v}"'
        else:
            f += f",{k}:{v}"
    j = await _json("https://graphql.anilist.co", JOUR / 2, "POST", json={"query": f"query{{Page(page:{page},perPage:{PAR_PAGE}){{pageInfo{{hasNextPage}} media({f}){{{_CHAMPS}}}}}}}"})
    p = j["data"]["Page"]
    return _une_par_licence(_series(p["media"], bool(r.get("adulte")))), p["pageInfo"]["hasNextPage"] and page < 125


def _une_par_licence(l):
    """« Blue Lock » et « Blue Lock: Episode Nagi » : une étagère montre la série, la recherche et la fiche montrent le reste."""
    noms = collections.defaultdict(set)
    for o in l:
        for n in [o["titre"], *o["alias"]]:
            noms[cle_serie(n)].add(o["id"])
    r = {}
    for o in l:
        k = cle_serie(o["titre"])
        mere = cle_serie(re.split(r"\s*:\s|\s[-–]\s", o["titre"])[0])
        if mere != k and noms.get(mere, set()) - {o["id"]}:
            continue
        if k not in r or (r[k]["total"] or 1) < (o["total"] or 1):
            r[k] = o
    return list(r.values())


def _en_series(l):
    """Les tomes d'une même série deviennent une seule fiche, à la place du premier."""
    r, series, tomes, titres, habits, pareils = [], {}, collections.defaultdict(list), set(), {}, {}
    for o in l:
        if o["genre"] != "audio" and o["serie"] and o["numero"] is not None:
            tomes[(cle_serie(o["serie"]), o["genre"] == "livre")].append(o)
    for lot in tomes.values():
        un_genre(lot)
    for o in l:
        if o["genre"] != "audio" and o["serie"] and o["numero"] is not None:
            k = (cle_serie(o["serie"]), o["genre"] == "livre")
            if o.get("date") and norm(o["titre"]) != norm(o["serie"]):  # le même tome, le même jour, dans deux librairies : une seule fiche, même si l'une dit « Gaston » et l'autre « Gaston Lagaffe »
                k = pareils.setdefault((norm(o["titre"]), o["numero"], o["date"]), k)
            if k not in series:
                series[k] = {**o, "est_serie": True, "titre": o["serie"], "isbn13": None, "total": None, "id": "serie:" + o["id"], "numero": None}
                r.append(series[k])
                titres.add(cle_serie(o["serie"]))
            series[k]["image"] = series[k]["image"] or o["image"]
            continue
        c = cle_serie(o["titre"])
        if (nu := sans_habit(c)) not in titres:
            titres.add(nu)
            if nu != c:
                habits[nu] = len(r)
            r.append(o)
        elif nu == c and nu in habits:  # l'édition abrégée passait la première : le livre prend sa place
            r[habits.pop(nu)] = o
    return r


def _dessinees(l):
    return [o for o in l if o["genre"] in ("bd", "comic") and o["image"] and o["langue"] == regles.maison() and not o["adulte"] and not re.search(r"\b(extrait|gratuit|coloriage|chapitre)\b", o["titre"], re.I)]


async def _de_comics(themes, page):
    """Un rayon de comics : plusieurs recherches mêlées, un titre de chacune à tour de rôle."""
    lots = [[o for o in _en_series(_dessinees(l)) if o["genre"] == "comic"] for l in await asyncio.gather(*(apple(q, limite=200) for q in themes))]
    l, vus = [], set()
    for i in range(max(map(len, lots), default=0)):
        for lot in lots:
            if i < len(lot) and (c := cle_serie(lot[i]["titre"])) not in vus:
                vus.add(c)
                l.append(lot[i])
    return l[(page - 1) * PAR_PAGE:page * PAR_PAGE], len(l) > page * PAR_PAGE


async def _comics_vendus(page):
    """Les comics des palmarès où ils sont mélangés aux BD : la librairie d'abord, Apple ensuite."""
    l = [*palmares.vendus("comic"), *(o for lot in await asyncio.gather(*(palmares.ventes(g) for g in (9026, 10015, 50000090))) for o in lot)]
    l = [o for o in _en_series(_dessinees(l)) if o["genre"] == "comic"]
    return l[(page - 1) * PAR_PAGE:page * PAR_PAGE], len(l) > page * PAR_PAGE


async def _de_x(genre, page):
    lots = await asyncio.gather(*(apple(q, limite=200) for q in (("roman érotique", "nouvelles érotiques") if genre == "livre" else ("bande dessinée érotique", "bd érotique adulte"))))
    l = _en_series([o for x in lots for o in x if o["genre"] == genre and o["langue"] == regles.maison() and o["adulte"] and adultes.visible(o, True)])
    return l[(page - 1) * PAR_PAGE:page * PAR_PAGE], len(l) > page * PAR_PAGE


async def _de_ventes(genre, page):
    """Un rayon de librairie : ce qui se vend cette semaine en magasin, puis en numérique, puis dans ses sous-rayons, tant qu'il en faut."""
    forme = "bd" if genre in (9026, 10015, 50000090) else "manga" if genre == 10016 else "livre"
    brut = palmares.vendus(forme) if genre in (None, 9026, 10016) else palmares.du_rayon(genre) if forme == "livre" else []
    for g in (genre, *((50000090, 10015) if genre == 9026 else palmares.enfants(genre) if genre and forme != "bd" else ())):
        brut += [o for o in await palmares.ventes(g) if o["genre"] == forme]
        l = _en_series(brut)
        if len(l) > page * PAR_PAGE:
            break
    return l[(page - 1) * PAR_PAGE:page * PAR_PAGE], len(l) > page * PAR_PAGE


async def _du_moment(genre, page):
    """Ce qui se vend en France et ce qui se lit dans le monde, un titre de chaque à tour de rôle ; ensuite, le monde seul."""
    monde, suite = await _de_anilist({"countryOfOrigin": "JP" if genre == "manga" else "KR", "sort": "TRENDING_DESC"}, page)
    if page > 1:
        return monde, suite
    ici = _en_series(palmares.vendus("manga"))[:PAR_PAGE] if genre == "manga" else _webtoons_de_france()
    r, vus = [], {}
    for k in range(max(len(ici), len(monde))):
        for l in (ici, monde):
            if k < len(l):
                noms = [cle_serie(n) for n in avoir.noms_de(l[k])]
                if not any(n in vus for n in noms):
                    vus.update(dict.fromkeys(noms))
                    r.append(l[k])
    return r, suite


def _webtoons_de_france():
    """Le classement français de Webtoon, avec les fiches que l'on a déjà retrouvées."""
    listes = [[{**v["oeuvre"]} for x in palmares.lu(site) if (v := _reconnue(x["nom"])) and v["oeuvre"] and v["oeuvre"]["genre"] == "webtoon"] for site in ("webtoon", "webtoon-aimes")]
    return palmares.meler(listes)


AU_BOUT = 10  # ce catalogue s'arrête à sa dixième page : au-delà, il la répète sans le dire


async def _de_audible(r, page):
    """Trois pages du catalogue par page affichée : le tamis en écarte beaucoup."""
    neuf = r.get("neuf")
    if neuf:  # les meilleures ventes des deux derniers mois ; trier par date ne donnerait que des précommandes
        lots = await asyncio.gather(*(audible(limite=50, page=p) for p in range(1, 9)))
        bornes = [time.strftime("%Y-%m-%d", time.localtime(time.time() - j * JOUR)) for j in (60, 0)]
        l = sorted((o for x in lots for o in x if bornes[0] <= (o["date"] or "") <= bornes[1] and digne(o, True)), key=lambda o: o["date"], reverse=True)
        fin = True
    else:
        lots = await asyncio.gather(*(audible(limite=50, page=p, **r) for p in range(page * 3 - 2, min(page * 3, AU_BOUT) + 1)))
        l, fin = [o for x in lots for o in x if digne(o)], page * 3 >= AU_BOUT or len(lots[-1]) < 5
    return _uniques(l), not fin


def _uniques(l):
    vus = set()
    return [o for o in l if (k := cle_serie(re.split(r"\s*[:(]|\s+[-–]\s+", o["titre"])[0])) not in vus and not vus.add(k)]


async def _de_voix(rang):
    """Une grande voix, différente chaque jour, et ce qu'elle a lu."""
    v = departements.VOIX
    nom = v[(int(time.time() // JOUR) * 3 + rang) % len(v)]
    return f"Lu par {nom}", await lus_par(nom)


async def lus_par(nom):
    l = await audible(limite=50, tri="BestSellers", voix=nom)
    return _uniques([o for o in l if any(norm(nom) == norm(x) for x in o["lecteurs"]) and not (o["duree"] or 99) < 30])


@functools.lru_cache(1)
def _listes():
    try:
        return json.loads(LISTES.read_text("utf-8"))
    except (OSError, ValueError):
        return {}


def _de_liste(nom, page):
    l = [oeuvre(**o) for o in _listes().get(nom, [])]
    return l[(page - 1) * PAR_PAGE:page * PAR_PAGE], len(l) > page * PAR_PAGE


# ---------- d'après la bibliothèque ----------
def mes_series(famille="dessin", mini=2):
    """Tes séries, la plus fournie d'abord : [(nom, auteur, {numéros})]."""
    i = bibliotheque.index()
    l = [(*i["noms"][c], n) for (c, f), n in i["series"].items() if f == famille and len(n) >= mini and c in i["noms"]]
    return sorted(l, key=lambda x: -len(x[2]))


def _meme(auteur, auteurs):
    """Le même auteur, à une transcription près : « Koyoharu Gotōge » et « Koyoharu Gotouge »."""
    la = {m for a in auteurs for m in norm(a).split()}
    return any(len(m) > 3 and bibliotheque.proche(m, la) for m in norm(auteur).split())


def _la_bonne(nom, auteur, medias):
    """« Demon Slayer » ressemble aussi à « Ayashiya The Demon Slayer » : l'auteur départage, puis le nombre de lecteurs."""
    l = []
    for m in medias:
        o = _anilist(m)
        note = max(couverture(nom, x) * couverture(x, nom) for x in [o["serie"], *o["alias"], (m["title"].get("romaji") or "")])
        debut = any(norm(x).startswith(norm(nom) + " ") for x in [o["serie"], *o["alias"]])  # « Demon Slayer: Kimetsu no Yaiba » porte bien ce nom
        sien = bool(auteur) and _meme(auteur, o["auteurs"])
        if not sien and homonymie.autres({"genre": "manga", "auteurs": [auteur] if auteur else []}, o, [nom]):
            continue
        # un nom approchant ne suffit ni quand l'auteur dit autre chose, ni quand il n'est pas connu : le magazine « Player One » n'est pas « The Number One Player »
        if note >= 0.99 or debut and note >= (0.3 if sien or not auteur else 0.6) or note >= 0.3 and sien:
            l.append(((sien, round(note, 1) >= 1 or debut, m.get("popularity") or 0), m, o))
    return max(l, key=lambda x: x[0])[1:] if l else (None, None)


def _cle_suites(nom, auteur=""):
    """Deux séries portent parfois le même nom : la réponse qui ne tient qu'à l'auteur donné se range avec lui, et ne change pas celle des autres."""
    return f"suites3 {cle_serie(nom)}" + (f" | {norm(auteur)[:80]}" if auteur else "")


def _reconnue(nom, auteur=""):
    """Ce que l'on sait déjà d'une série chez AniList : {"oeuvre", "suites"}, ou None."""
    return auteur and base.cache_lire(_cle_suites(nom, auteur)) or base.cache_lire(_cle_suites(nom)) or base.cache_lire("suites2 " + cle_serie(nom))


async def _identifier(noms, fond=False):
    """Retrouve chaque série sur AniList, avec ce que ses lecteurs aiment aussi. `noms` : {nom: auteur}."""
    r = {n: (a and base.cache_lire(_cle_suites(n, a))) or base.cache_lire(_cle_suites(n)) for n, a in noms.items()}
    manque = [n for n in noms if r[n] is None]
    for k in range(0, len(manque), 3):
        lot = manque[k:k + 3]
        if fond:
            await doucement()
        q = "query(" + ",".join(f"$q{i}:String" for i in range(len(lot))) + "){" + "".join(
            f"p{i}:Page(perPage:5){{media(search:$q{i},type:MANGA,isAdult:false,format_in:[MANGA,ONE_SHOT]){{{_CHAMPS} popularity recommendations(sort:RATING_DESC,perPage:25){{nodes{{rating mediaRecommendation{{type popularity averageScore {_CHAMPS}}}}}}}}}}}"
            for i in range(len(lot))) + "}"
        j = await _json("https://graphql.anilist.co", 60, "POST", json={"query": q, "variables": {f"q{i}": n for i, n in enumerate(lot)}})
        for i, n in enumerate(lot):
            medias = ((j.get("data") or {}).get(f"p{i}") or {}).get("media") or []
            m, o = _la_bonne(n, noms[n], medias)
            if not o:
                r[n] = {"oeuvre": None, "suites": []}
            else:
                s = [(x.get("rating") or 0, x["mediaRecommendation"]) for x in m["recommendations"]["nodes"] if x.get("mediaRecommendation")]
                r[n] = {"oeuvre": o, "suites": [[note, {**(y := _anilist(x)), "resume": debut(y["resume"], 500), "_lu": x.get("popularity") or 0, "_note": x.get("averageScore")}] for note, x in s if x.get("type") == "MANGA" and not x.get("isAdult") and x.get("format") == "MANGA"]}
            seule = not noms[n] or bool(o) and ((_la_bonne(n, "", medias)[1] or {}).get("id") == o["id"])  # la réponse que ce nom donnerait à n'importe qui
            base.cache_ecrire(_cle_suites(n, "" if seule else noms[n]), r[n], 14 * JOUR)
        await asyncio.sleep(0)
    return r


_changes = {}


def changer(u, vues, genre=""):
    """La personne veut d'autres conseils : le prochain tirage laisse de côté ce qu'elle vient de voir."""
    _changes[u["id"]] = (vues, genre)


async def _pour_toi(genre, page):
    from . import conseils
    u = comptes.moi()
    l = await conseils.pour(u)
    vues, seul = _changes.pop(u["id"], (0, "")) if u and page == 1 else (0, "")
    return await asyncio.to_thread(_tirage, u, l, genre, page, vues, seul)


def _tirage(u, l, genre, page, vues, seul):
    from . import conseils
    l = conseils.encore_bons(l, u)
    tirer = lambda ou, l: tirage.tirer(ou, u, l, lambda o: cle_serie(o["serie"] or o["titre"]), lambda o: o["genre"], lambda o: o.get("raison"), vues, 30, seul) if u else l
    audio = tirer("conseils-audio", [o for o in l if o["genre"] == "audio"]) if genre in (None, "audio") else []
    l = audio if genre == "audio" else tirer("conseils", [o for o in l if o["genre"] != "audio"])
    if genre:
        l = tirage.varier([o for o in l if o["genre"] == genre], lambda o: o.get("raison"))
    elif u:
        l = conseils.glisser(l, audio, u)
    return l[(page - 1) * PAR_PAGE:page * PAR_PAGE], len(l) > page * PAR_PAGE


async def _de_auteurs(page):
    """Ce que tes auteurs ont écrit d'autre : ceux que tu lis d'abord, puis ceux de ta bibliothèque, huit par page. On change de départ chaque jour."""
    from .auteurs import oeuvres
    u, bons = comptes.moi(), lambda n: 2 <= len(n.split()) <= 4 and "," not in n and not re.search(r"\d|collectif", n, re.I)
    lus = [n for n, m in gouts.auteurs(u).values() if m and bons(n)] if u else []
    autres = [n for n, _ in sorted(bibliotheque.index()["auteurs"].items(), key=lambda x: (-x[1], x[0])) if bons(n) and n not in lus]
    d = int(time.time() // JOUR) * 8 % (len(autres) or 1)
    noms = lus + autres[d:] + autres[:d]
    lots = await asyncio.gather(*(oeuvres(n, "livre") for n in noms[(page - 1) * 8:page * 8]), return_exceptions=True)
    l = [[o for o in x[1] if o["image"] and not o.get("gratuit") and fonds.edite(o) and not bibliotheque.possede(o["titre"], o["auteurs"], o["genre"])][:8] for x in lots if not isinstance(x, Exception)]
    return _en_series([o for t in zip(*(x + [None] * (8 - len(x)) for x in l)) for o in t if o]), len(noms) > page * 8


async def verifier_serie(nom, auteur, numeros, famille):
    """Compte les tomes sortis d'une série de la bibliothèque. Gardé une semaine."""
    cle = f"complet {famille} {cle_serie(nom)}"
    if (v := base.cache_lire(cle)) is not None and "dates" in v:
        return v
    if famille == "dessin":
        o = (await _identifier({nom: auteur}, True))[nom]["oeuvre"] or oeuvre(genre="bd", serie=nom, titre=nom, est_serie=True, auteurs=[a.strip() for a in auteur.split(",") if a.strip()][:2])
    else:
        o = oeuvre(genre="livre", serie=nom, titre=nom, est_serie=True, auteurs=[a.strip() for a in auteur.split(",") if a.strip()][:2])
    if any((norm(x) + " ").startswith(norm(nom) + " ") for x in o["alias"]):  # la série porte le nom que tu lui connais
        o = {**o, "titre": nom, "serie": nom, "alias": list(dict.fromkeys([nom, *o["alias"]]))}
    o, tomes = await fiche(o)
    if not o["image"] and tomes:
        o["image"] = tomes[0]["image"]
    v = {"oeuvre": o, "nom": nom, "tomes": [t["numero"] for t in tomes if (t["date"] or "") <= time.strftime("%Y-%m-%d")],
         "dates": [{k: t.get(k) for k in ("numero", "titre", "date", "image", "isbn13")} for t in tomes if (t["date"] or "") > time.strftime("%Y-%m-%d", time.localtime(time.time() - 60 * JOUR))][:12]}
    base.cache_ecrire(cle, v, 7 * JOUR)
    return v


def _completer(genres=None):
    """Les séries commencées où il manque des tomes, la plus proche d'être complète d'abord."""
    r, vus = [], set()
    for famille in ("dessin", "texte"):
        for nom, _, n in mes_series(famille):
            v = base.cache_lire(f"complet {famille} {cle_serie(nom)}")
            if not v or not v["tomes"] or v["oeuvre"]["id"] and v["oeuvre"]["id"] in vus or genres and v["oeuvre"]["genre"] not in genres:
                continue
            o = {**v["oeuvre"], "alias": [nom, *v["oeuvre"]["alias"]]}
            a = avoir.eus(o, "manga" if famille == "dessin" else "livre")
            manque = avoir.manquants(o, a | demandes.deposes(o), v["tomes"])
            vus.add(v["oeuvre"]["id"])  # « Dragon Ball Z » et « Dragon Ball » : une seule fois
            if manque and a and len(manque) <= max(12, len(a) * 2):
                r.append((len(manque) / (len(manque) + len(a)), {**v["oeuvre"], "manque": manque}))
    return [o for _, o in sorted(r, key=lambda x: x[0])]


# ---------- derniers arrivages ----------
async def preparer_frais():
    """Met un visage sur les derniers ajouts des trackers : une recherche de couverture par titre, gardée un mois."""
    l = [v for v in await indexeurs.derniers() if v["quand"] > time.time() - 21 * JOUR and v.get("sources")]
    l.sort(key=lambda v: (-int(v["quand"] // (4 * JOUR)), -(v["sources"] or 0)))
    r, vus, appels = [], set(), 0
    for v in l:
        nom = nom_probable(v["titre"])
        k = norm(nom)
        if len(r) >= 36 or appels >= 70:
            break
        if len(k) < 4 or k in vus or re.search(r"\b(janvier|f[ée]vrier|mars|avril|mai|juin|juillet|ao[uû]t|septembre|octobre|novembre|d[ée]cembre|magazine|pack|collection|hors s[ée]rie)\b", v["titre"], re.I):
            continue
        vus.add(k)
        o = base.cache_lire("frais " + k)
        if o is None:
            appels += 1
            try:
                l2 = await apple(" ".join(nom.split()[:9]), limite=8)
            except Exception:
                break
            t = v["titre"]
            o = next((x for x in l2 if couverture(x["serie"] or x["titre"], t) == 1 and any(set(mots(a)[-1:]) & set(norm(t).split()) for a in x["auteurs"]) and x["langue"] == regles.maison()), {}) \
                or next((x for x in l2 if x["serie"] and cle_serie(x["serie"]) == cle_serie(nom) and x["langue"] == regles.maison()), {})
            base.cache_ecrire("frais " + k, o, 30 * JOUR)
            await asyncio.sleep(2)  # Apple n'aime pas les rafales
        if o:
            r.append(o)
    r = [o for o in _en_series(r) if not o.get("adulte")]
    if r:
        base.cache_ecrire("rayon frais", r, 3 * JOUR)
    return r


# ---------- ce que voit le navigateur ----------
_refaits, _perimes, _essais = set(), {}, {}
GARDE, FRAIS = 45 * JOUR, 3 * JOUR  # une liste d'hier vaut mieux qu'une attente : elle sert jusqu'à six semaines, et se refait au repos tous les trois jours
A_SOI = ("toi", "auteurs")  # ces rayons-là dépendent de qui regarde


def _cle(ident, page):
    u = comptes.moi() if RAYONS[ident][1] in A_SOI else None
    return f"rayon4 {ident} {page}" + (f" u{u['id']}" if u else "")


def rafraichir_gouts(i):
    """Cette personne vient de dire ce qu'elle aime : ses suggestions se refont à la prochaine visite, l'ancienne liste s'affiche en attendant."""
    _perimes[i] = time.time()


def _perime(ident):
    """Avant cette heure-là, la liste gardée est à refaire : une demi-journée, moins quand un palmarès vient de changer ou que la personne a dit ce qu'elle aime."""
    source = RAYONS[ident][1]
    u = comptes.moi() if source in A_SOI else None
    return max(time.time() - JOUR / 2, _perimes.get(u["id"], 0) if u else 0, _perimes.get("palmarès", 0) if source in ("ventes", "moment", "comics") else 0)


async def rayon(ident, page=1):
    """Un rayon, tout de suite : on montre celui d'hier pendant qu'on prépare celui du jour."""
    page, source = max(1, min(page, 400)), RAYONS[ident][1]
    if source in ("completer", "frais", "liste", "fonds", "toi"):  # déjà sous la main
        r = await _fabriquer(ident, page)
        if source in ("liste", "fonds"):
            await asyncio.to_thread(connus.retenir, r["oeuvres"])
        return r
    cle = _cle(ident, page)
    v = await asyncio.to_thread(base.cache_lire, cle)
    if not v:
        avant = sources.rythme.set("attendu")
        try:
            t = _une_fois(cle, ident, page)
        finally:
            sources.rythme.reset(avant)
        return await asyncio.shield(t)
    if v["quand"] < _perime(ident) and cle not in _refaits:
        async def refaire():
            sources.rythme.set("fond")
            try:
                await _garder(cle, ident, page)
            except Exception as e:
                journal.warning("rayon %s : %s", ident, type(e).__name__)
            finally:
                _refaits.discard(cle)
        _refaits.add(cle)
        _taches.add(t := asyncio.create_task(refaire()))
        t.add_done_callback(_taches.discard)
    return v


_taches, _chantiers = set(), {}


def _une_fois(cle, ident, page):
    """La même page voulue deux fois en même temps ne se prépare qu'une."""
    if not (t := _chantiers.get(cle)) or t.done():
        t = _chantiers[cle] = asyncio.create_task(_garder(cle, ident, page))
        t.add_done_callback(lambda t: t.cancelled() or t.exception())
    return t


async def _garder(cle, ident, page, devant=40):
    """`devant` : combien de ses livres se préparent jusqu'à leur couverture."""
    v = {**await _fabriquer(ident, page), "quand": time.time()}
    await asyncio.to_thread(base.cache_ecrire, cle, v, GARDE if v["oeuvres"] else 1800)
    vf.prevoir(v["oeuvres"][:devant])
    relais.prevoir([o["image"] for o in vf.habiller(v["oeuvres"][:devant])])
    await asyncio.to_thread(connus.retenir, v["oeuvres"])
    return v


FILES = (("ventes", "comics"), ("anilist", "moment", "originaux"), ("audible", "voix"))  # une par catalogue : celui qui demande une pause n'arrête pas les autres


def _a_preparer(sortes):
    """Le rayon qui manque, sinon le plus ancien de ceux qui ont plus de trois jours : (son nom, s'il manque), ou None."""
    t = time.time()
    la = {l["cle"]: t + GARDE - l["expire"] for l in base.sql("SELECT cle, expire FROM cache WHERE cle>='rayon4 ' AND cle<'rayon4!' AND expire>?", t)}
    genres = [d[3].split() for l in DEPARTEMENTS.values() for d in l] + [[i for i, _ in l] for l in departements.LISTES.values()]
    tous = dict.fromkeys(l[k] for k in range(max(map(len, genres))) for l in genres if k < len(l))  # le premier de chaque genre d'abord, puis les seconds
    l = [(i, la.get(f"rayon4 {i} 1")) for i in tous if i in RAYONS and RAYONS[i][1] in sortes and t - _essais.get(i, 0) > JOUR / 2]
    return next(((i, True) for i, age in l if age is None), None) or max(((i, False) for i, age in l if age > FRAIS), key=lambda x: la[f"rayon4 {x[0]} 1"], default=None)


async def etageres():
    """Tous les rayons de toutes les catégories se préparent d'avance, un à la fois et sans gêner personne : en ouvrir un ne fait plus attendre les catalogues."""
    sources.rythme.set("fond")
    await asyncio.sleep(90)
    await asyncio.gather(*map(_etagere, FILES))


async def _etagere(sortes):
    while True:
        x = None
        try:
            if x := await asyncio.to_thread(_a_preparer, sortes):
                _essais[x[0]] = time.time()
                await _garder(f"rayon4 {x[0]} 1", x[0], 1, 14)
        except Exception as e:
            journal.info("rayon %s, d'avance : %s", x and x[0], type(e).__name__)
        await asyncio.sleep(900 if not x else 10 if x[1] else 60)


async def _fabriquer(ident, page):
    titre, source, r = RAYONS[ident]
    if source == "anilist":
        l, suite = await _de_anilist(r, page)
    elif source == "x":
        l, suite = await _de_x(r, page)
    elif source == "moment":
        l, suite = await _du_moment(r, page)
    elif source == "fonds":
        l, suite = await asyncio.to_thread(lambda: fonds.feuilleter(page=page, **r))
    elif source == "comics":
        l, suite = await (_de_comics(r, page) if r else _comics_vendus(page))
    elif source == "ventes":
        l, suite = await _de_ventes(r, page)
    elif source == "audible":
        l, suite = await _de_audible(r, page)
    elif source == "liste":
        l, suite = _de_liste(r, page)
    elif source == "voix":
        (titre, l), suite = await _de_voix(r), False
    elif source == "librivox":
        l, suite = await libres.rayon_librivox(_json, page)
    elif source == "libre":
        l, suite = await libres.rayon_libre(r), False
    elif source == "originaux":
        l, suite = await sources.originaux(), False
    elif source == "toi":
        l, suite = await _pour_toi(r, page)
    elif source == "completer":
        l, suite = await asyncio.to_thread(_completer, r), False
    elif source == "frais":
        l, suite = [o for o in base.cache_lire("rayon frais") or [] if not r or o["genre"] in r], False
    else:
        l, suite = await _de_auteurs(page)
    return {"id": ident, "titre": titre, "oeuvres": l, "suite": suite}


async def boucle():
    """En arrière-plan, sans se presser : derniers arrivages, puis une série de la bibliothèque à la fois."""
    sources.rythme.set("fond")
    await asyncio.sleep(20)
    try:
        await fonds.purger()
        await asyncio.to_thread(fonds.nettoyer)
    except Exception as e:
        journal.info("fonds : %s", type(e).__name__)
    dernier = 0
    while True:
        try:
            if await palmares.preparer():
                _perimes["palmarès"] = time.time()
            noms = [n for site in ("webtoon", "webtoon-aimes") for x in palmares.lu(site)[:40] if base.cache_lire("suites3 " + cle_serie(n := x["nom"])) is None]
            if noms:
                await _identifier(dict.fromkeys(noms[:60], ""), True)
                _perimes["palmarès"] = time.time()
            for ident in dict.fromkeys([i for _, l in departements.MELANGES.values() for i in l.split()] + [i for g in ("manga", "webtoon") for i, _ in departements.LISTES[g] if i in RAYONS]):
                if RAYONS[ident][1] in ("anilist", "moment", *A_SOI):  # prêts avant qu'on les demande
                    for u in [x for x in comptes.toutes() if x["actif"] and x["vu"] > time.time() - 14 * JOUR] if RAYONS[ident][1] in A_SOI else [None]:
                        comptes.courant.set(u)
                        if RAYONS[ident][1] == "toi":
                            try:
                                await _pour_toi(None, 1)
                            except Exception as e:
                                journal.warning("rayon %s : %s", ident, type(e).__name__)
                            continue
                        v = await asyncio.to_thread(base.cache_lire, _cle(ident, 1))
                        if not v or v["quand"] < _perime(ident):
                            await doucement()
                            try:
                                await _garder(_cle(ident, 1), ident, 1)
                            except Exception as e:
                                journal.warning("rayon %s : %s", ident, type(e).__name__)
                            await asyncio.sleep(2)
                    comptes.courant.set(None)
            for l in DEPARTEMENTS.values():  # le premier rayon de chaque genre s'ouvre ainsi sans attendre
                for d in l:
                    i = d[3].split()[0]
                    if RAYONS[i][1] not in ("liste", "completer", "frais", "fonds") and (not (v := await asyncio.to_thread(base.cache_lire, f"rayon4 {i} 1")) or v["quand"] < _perime(i)):
                        await doucement()
                        try:
                            await _garder(f"rayon4 {i} 1", i, 1)
                        except Exception as e:
                            journal.warning("rayon %s : %s", i, type(e).__name__)
                        await asyncio.sleep(6)
            if time.time() - dernier > 3 * 3600 and base.lire("indexeurs"):
                dernier = time.time()
                await preparer_frais()
            for famille in ("dessin", "texte"):
                for nom, auteur, n in mes_series(famille):
                    if "dates" not in (await asyncio.to_thread(base.cache_lire, f"complet {famille} {cle_serie(nom)}") or {}):
                        try:
                            await verifier_serie(nom, auteur, n, famille)
                        except Exception as e:
                            journal.warning("série %s : %s", nom, type(e).__name__)
                        await asyncio.sleep(5)
            from . import calendrier
            await calendrier.preparer()
        except Exception:
            comptes.courant.set(None)
            journal.exception("rayons")
        await asyncio.sleep(600)
