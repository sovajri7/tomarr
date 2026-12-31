"""Le fonds de la librairie : tout ce que les éditeurs français vendent, relevé peu à peu chez Apple et gardé ici, rangé par genre.
C'est lui qui permet de feuilleter un rayon sans jamais en voir le bout, et de chercher un conseil parmi des milliers de vrais livres."""
import collections
import json
import math
import re
import threading
import time

from . import adultes, base
from .texte import RE_AILLEURS, VEDETTES, cle_serie, debut, mots, nommes, norm, ordonner

PAR = 40
# En plus des éditeurs du calendrier, relus tous les deux jours : ceux-là le sont toutes les trois semaines, pour la profondeur des rayons.
EDITEURS = """folio classique;gf flammarion;le livre de poche classiques;points seuil;pocket;j'ai lu;babel actes sud;rivages;gaïa éditions;liana levi;métailié;zulma;minuit;verdier;p.o.l;christian bourgois;l'iconoclaste;julliard;héloïse d'ormesson;anne carrière;phébus;libretto;buchet chastel;le tripode;l'olivier;mercure de france;denoël;fayard;grasset jeunesse
le masque;série noire;rivages noir;points policier;grands détectives 10-18;jigal polar;hugo thriller;hauteville;city éditions;milady;harlequin;hugo new romance;bmr;addictives;j'ai lu pour elle;charleston;folio sf;lunes d'encre;mnémos;actusf;le bélial;pocket science-fiction;j'ai lu science-fiction;critic;callidor;fleuve noir;de saxus;rageot;pocket jeunesse
gallimard jeunesse;l'école des loisirs;casterman jeunesse;bayard jeunesse;milan jeunesse;nathan jeunesse;castor poche;auzou;gründ;fleurus;hachette jeunesse;albin michel jeunesse;flammarion jeunesse;thierry magnier;sarbacane;syros;didier jeunesse;larousse jeunesse;usborne;père castor
perrin;tallandier;nouveau monde éditions;passés composés;cnrs éditions;armand colin;presses universitaires de france;que sais-je;les belles lettres;payot;vrin;allia;raisons d'agir;agone;érès;la fabrique;lux éditeur;amsterdam éditions;textuel;zones éditions;karthala;fayard histoire;texto tallandier;champs flammarion;champs histoire;folio essais;folio histoire;points essais;points histoire;pluriel;tel gallimard
dalloz;lgdj;gualino;bruylant;dunod;eyrolles;vuibert;pearson;de boeck;ellipses;foucher;eni éditions;first interactive;o'reilly français;le pommier;belin;quae;delachaux et niestlé;edp sciences;odile jacob;humensis;alisio;diateino;maxima;valor éditions;gereso
leduc;guy trédaniel;jouvence;dangles;pocket développement personnel;j'ai lu bien-être;thierry souccar;marabout;solar;larousse cuisine;hachette pratique;mango;first éditions;pour les nuls;rustica;ulmer;artémis;terre vivante;horay;éditions de l'homme;québec amérique;amphora;talent sport;chiron;guérin;paulsen;vagnon
lonely planet;guide du routard;petit futé;michelin guide;assimil;harrap's;le robert;larousse;bescherelle;cerf;salvator;albouraq;desclée de brouwer;artège;labor et fides;sully éditions;le mot et le reste;castor astral;capricci;actes sud papiers;l'avant-scène théâtre;poésie gallimard;seghers;bruno doucet;citadelles;flammarion arts;hazan;dessain et tolra;pyramyd
grand angle bd;vents d'ouest;les humanoïdes associés;les arènes bd;sarbacane bd;çà et là;fluide glacial;jungle bd;kennes;petit à petit bd;marabulles;steinkis;la boîte à bulles;éditions paquet;mosquito;bd kids;la gouttière;dargaud bd;dupuis spirou;lombard bd;gallimard bande dessinée;fayard graphic;casterman écritures;delcourt mirages;vega dupuis;robinson bd
delcourt comics;hi comics;bliss comics;akileos;urban indies;panini marvel deluxe;marvel must-have;star wars panini;dc comics urban;urban link""".replace("\n", ";").split(";")

# La BD n'a qu'un seul rayon chez Apple : c'est le résumé qui dit de quoi elle parle.
THEMES = {k: re.compile(v, re.I) for k, v in {
    "aventure": r"aventur|exp[ée]dition|p[ée]riple|pirate|tr[ée]sor|corsaire|explorat|jungle", "sf": r"science[- ]?fiction|futuriste|\bplan[èe]te|vaisseau|spatial|robot|galax|extraterrestre|apocalyp|andro[iï]de|cyber|colonie humaine|dystopi",
    "policier": r"\bpolici|enqu[êe]t|meurtr|assassin|d[ée]tective|commissaire|inspecteur|\bpolar\b|gangster|tueurs?\b|mafia|braquage", "histoire": r"moyen.?[âa]ge|m[ée]di[ée]val|napol[ée]on|r[ée]volution fran|\b(?:xv|xvi|xvii|xviii|xix)e? si[èe]cle|\b1[0-8]\d\d\b|renaissance|croisade|roi de france|la reine|empereur",
    "humour": r"\bgags?\b|humour|hilar|\bdr[ôo]les?\b|loufoque|absurde|d[ée]sopilant|\brires?\b", "jeunesse": r"d[èe]s (?:\d|six|sept|huit|neuf|dix) ans|jeunes lecteurs|cour de r[ée]cr[ée]|coll[ée]gien|[ée]coli[èe]r|\bcopains\b|les enfants",
    "western": r"western|far.?west|cow.?boy|sh[ée]rif|apache|comanche|sioux|hors-la-loi|guerre de s[ée]cession", "fantasy": r"\bfantasy\b|dragon|\belfes?\b|sorci[èe]r|magicien|\bmagie\b|\borcs?\b|\bnains?\b|troll", "espionnage": r"espion|services? secrets?|\bcia\b|\bkgb\b|complot|agent secret|conspiration|\bdgse\b",
    "horreur": r"horreur|vampire|zombie|d[ée]moniaque|d[ée]mons?\b|mal[ée]diction|fant[ôo]me|terrifi|cauchemar|surnaturel|lovecraft", "guerre": r"seconde guerre|premi[èe]re guerre|grande guerre|tranch[ée]es|1914|1939|1940|1944|r[ée]sistan[ct]|nazi|indochine|alg[ée]rie|vietnam|d[ée]barquement|aviat", "antiquite": r"antiqu|\brom(?:e|ain)|gr[èe]ce|[ée]gypt|pharaon|gladiateur|ath[èe]n|c[ée]sar|ulysse|mytholog",
    "reportage": r"reportage|journaliste|documentaire|enqu[êe]te de terrain|t[ée]moignage|r[ée]fugi[ée]s", "societe": r"soci[ée]t[ée]|f[ée]minis|racis|capitalis|[ée]cologi|climat|sociolog|politique", "sciences": r"scientifique|physicien|math[ée]mati|biolog|astronom|physique quantique|darwin|einstein|\bsciences?\b", "biographies": r"biograph|la vie d[e'u]|destin d[e'u]|portrait d[e'u]",
    "vie": r"autobiograph|r[ée]cit intime|son enfance|souvenirs|maladie|deuil|t[ée]moigne|famille", "romans": r"adapt(?:ation|[ée]e?)\b.{0,60}\b(?:roman|chef|livre|[œo]uvre)|d'apr[èe]s (?:le roman|l'[œo]uvre)|roman (?:culte|[ée]ponyme)", "amour": r"amoureu|histoire d'amour|passion amoureuse|\bcouple\b|coup de foudre|romance"}.items()}
RE_NON = re.compile(r"\b(?:extraits?|gratuit|coloriages?|cahier de vacances|agenda|coffret|pack|bundle|fiches? de lecture|annales|corrig[ée]s|chapitre \d+)\b|histoire de la (?:bande dessin|bd)|\bbac\b|\b(?:cap|bts|dcg|dscg|but) \d?", re.I)

_index = {"cle": None, "par": {}, "l": []}
_verrou = threading.Lock()


def retenir(l):
    """Garde les vrais livres d'une réponse d'Apple : en français, vendus, avec leur couverture d'éditeur."""
    n = 0
    with base.ensemble():
        for o in l:
            if o["source"] != "Apple Books" or not o.get("rayon") or o.get("gratuit") or o["langue"] != "fr" or not o["image"] or RE_NON.search(o["titre"]) or not (re.search(r"/97[89]\d{10}", o["image"]) or o["avis"] >= 10):
                continue
            themes = " ".join(k for k, m in THEMES.items() if m.search(f"{o['titre']} {o['resume']}")) if o["genre"] == "bd" else ""
            base.executer("INSERT INTO fonds VALUES(?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET texte=excluded.texte, avis=excluded.avis, date=excluded.date, oeuvre=excluded.oeuvre, themes=excluded.themes, rayon=excluded.rayon, genre=excluded.genre, vu=excluded.vu",
                          o["id"], o["genre"], str(o["rayon"]), cle_serie(o["serie"] or o["titre"]), o["numero"], o["avis"], o["date"] or "", themes, json.dumps({**o, "resume": debut(o["resume"], 500)}, ensure_ascii=False), time.time(), _texte(o))
            n += 1
    return n


def _texte(o):
    return " " + norm(" ".join([o["titre"], o["serie"] or "", *o["auteurs"]])) + " "


def trouver(q, genre="tout", maxi=80):
    """Ce que le fonds a sous ces mots, le dernier peut-être encore en train d'être tapé : la recherche répond même quand Apple fait attendre."""
    m = mots(q)[:6]
    if not m or max(map(len, m)) < 3:
        return []
    ou = " AND ".join(["texte LIKE ?"] * len(m)) + ("" if genre == "tout" else " AND genre=?")
    return [json.loads(l["oeuvre"]) for l in base.sql(f"SELECT oeuvre FROM fonds WHERE {ou} ORDER BY avis DESC, date DESC LIMIT ?", *(f"% {x}{'' if x != m[-1] else '%'}{' %' if x != m[-1] else ''}" for x in m), *([] if genre == "tout" else [genre]), maxi)]


def de(auteur, maxi=300):
    """Tout ce que le fonds a de cet auteur."""
    from .auteurs import _meme
    m = mots(auteur, True)[:5]
    if not m or max(map(len, m)) < 3:
        return []
    l = base.sql(f"SELECT oeuvre FROM fonds WHERE {' AND '.join(['texte LIKE ?'] * len(m))} ORDER BY avis DESC, date DESC LIMIT ?", *(f"% {x} %" for x in m), maxi)
    r = [o for o in (json.loads(x["oeuvre"]) for x in l) if len(RE_AILLEURS.findall(o["titre"])) < 3 and any(_meme(auteur, a) for a in o["auteurs"])]
    for o in r:
        o["auteurs"] = ordonner(o["auteurs"], o["resume"])
    return r


def vedettes():
    """Qui écrit, qui traduit : un auteur signe seul ou son nom est dans le résumé de ses livres, un traducteur presque jamais. Relu une fois par semaine."""
    if (v := base.cache_lire("vedettes")) is None:
        preuves, tous = collections.Counter(), collections.Counter()
        for x in base.sql("SELECT oeuvre FROM fonds WHERE genre='livre'"):
            o = json.loads(x["oeuvre"])
            tous.update(o["auteurs"])
            preuves.update(o["auteurs"] if len(o["auteurs"]) == 1 else nommes(o["auteurs"], o["resume"]))
        v = {norm(a): round(n / tous[a], 2) for a, n in preuves.items() if n > 2}
        base.cache_ecrire("vedettes", v, 7 * 86400 if v else 3600)
    VEDETTES.clear()
    VEDETTES.update(v)


def rayons_de(o, siens, rayon=None):
    """{rayon: poids}. Celui du livre, ceux où son auteur se vend plus souvent que les autres (l'horreur pour Stephen King), et leurs voisins quand ils sont trop petits."""
    lignes = [x for x in _lignes() if x[0] == o["genre"]]
    tailles = collections.Counter(x[1] for x in lignes)
    n = collections.Counter(str(x["rayon"]) for x in siens if x.get("rayon") and x["genre"] == o["genre"])
    hausse = {r: k / sum(n.values()) / (tailles[r] / len(lignes)) for r, k in n.items() if k > 1 and k / sum(n.values()) >= 0.15 and tailles[r]}
    hausse = {r: v for r, v in hausse.items() if v >= 2}  # tout le monde écrit dans « Romans et littérature » : cela n'apprend rien
    haut = max(hausse.values(), default=1)
    r = {k: round(0.25 + 0.75 * v / haut, 2) for k, v in hausse.items()}
    if rayon:
        r[rayon] = max(r.get(rayon, 0), 0.8)
    if sum(tailles[k] for k in r) < 250:  # « Action et aventure pour enfants » n'a que vingt titres : « Fiction pour enfants » est juste à côté
        noms = {g for g in o["genres"]} | {g for x in siens if str(x.get("rayon")) in r for g in x["genres"]}
        par = base.sql("SELECT rayon, oeuvre FROM fonds WHERE genre=? GROUP BY rayon HAVING avis=max(avis)", o["genre"])
        for x in par:
            if x["rayon"] not in r and (commun := noms & set(json.loads(x["oeuvre"])["genres"]) - {"Romans et littérature", "Fiction et littérature"}):
                r[x["rayon"]] = 0.2 + 0.1 * len(commun)
    return r


def proches(o, rayons, n=60, large=1800):
    """Des mêmes rayons, ou des mêmes thèmes pour une BD : d'abord ce dont le résumé parle de la même chose et ce qui a été beaucoup lu. Un titre par auteur, deux au plus."""
    texte = lambda x: {m for m in norm(f"{x['titre']} {x['resume']}").split() if len(m) > 4}
    themes, rares = set(), {}
    if o["genre"] == "bd":
        tomes = [x["themes"].split() for x in base.sql("SELECT themes FROM fonds WHERE genre='bd' AND cle=?", cle_serie(o["serie"] or o["titre"]))]
        themes = _dominants(tomes) or {k for k, m in THEMES.items() if m.search(f"{o['titre']} {o['resume']}")}
        vus = collections.Counter(k for x in _lignes() if x[0] == "bd" for k in x[2])
        rares = {k: math.log(1 + sum(vus.values()) / v) for k, v in vus.items()}  # « western » en dit plus long que « famille »
    norme = lambda s: math.sqrt(sum(rares.get(k, 1) ** 2 for k in s)) or 1
    l = [x for x in _lignes() if x[0] == o["genre"] and (o["genre"] == "comic" or (not themes or themes & x[2] if o["genre"] == "bd" else x[1] in rayons))][:large]
    par_id, lot = {x[5]: x for x in l}, prendre(l)
    sacs, siens, freq = [texte(x) for x in lot], texte(o), collections.Counter()
    for s in sacs:
        freq.update(s)
    poids = {m: math.log(len(lot) / freq[m]) for m in siens if 1 < freq[m] < max(4, len(lot) * .1)}
    notes = []
    for k, (x, s) in enumerate(zip(lot, sacs)):
        x0 = par_id[x["id"].removeprefix("serie:")]
        memes = 4 * sum(rares.get(k, 1) ** 2 for k in themes & x0[2]) / norme(themes) / norme(x0[2]) if themes else 0
        notes.append((min(3, sum(poids[m] for m in s if m in poids) / math.sqrt(len(s) + 20)) + memes + 1.6 * (rayons or {}).get(x0[1], 0) + 0.7 * math.log10(x0[3] + 1), k))
    r, par, eux = [], collections.Counter(), {norm(a) for a in o["auteurs"]}
    for _, k in sorted(notes, reverse=True):
        qui = {norm(a) for a in lot[k]["auteurs"]}
        if not qui & eux and lot[k]["langue"] == "fr" and max((par[q] for q in qui), default=0) < (1 if len(r) < 20 else 2):
            par.update(qui)
            r.append(lot[k])
            if len(r) >= n:
                break
    return r


def _dominants(l):
    """Les thèmes d'une série : un seul tome où passe un dragon n'en fait pas de la fantasy."""
    n = collections.Counter(k for x in l for k in set(x))
    return {k for k, v in n.items() if v >= len(l) / 3}


def _lignes():
    """Un livre par ligne, une série aussi : (genre, rayon, thèmes, avis de lecteurs, date, id, est une série)."""
    def vieux():
        return _index["cle"] is None or _index["cle"][0] != base.version("fonds") and time.time() - _index["cle"][1] > 60
    # Un seul le relit à la fois ; en attendant, les autres se servent de celui d'avant. À huit ensemble, ils mettaient une demi-minute au lieu d'une demi-seconde.
    if not vieux() or not _verrou.acquire(blocking=_index["cle"] is None):
        return _index["l"]
    try:
        if not vieux():
            return _index["l"]
        v, groupes = base.version("fonds"), {}
        # tout d'un bloc : ligne par ligne, chaque lecture rendait la main aux autres et attendait son tour, 36 000 fois
        for l in json.loads(base.sql("SELECT json_group_array(json_object('id', id, 'genre', genre, 'rayon', rayon, 'cle', cle, 'numero', numero, 'avis', avis, 'date', date, 'themes', themes)) l FROM fonds WHERE date<=? AND genre<>'audio'", time.strftime("%Y-%m-%d"))[0]["l"]):
            groupes.setdefault((l["genre"], l["cle"]), []).append(l)
        r = []
        for (genre, _), lot in groupes.items():
            tete = min(lot, key=lambda l: (l["numero"] is None, l["numero"] or 0))
            r.append((genre, tete["rayon"], _dominants([l["themes"].split() for l in lot]), max(l["avis"] for l in lot), max(l["date"] for l in lot), tete["id"], tete["numero"] is not None))
        r.sort(key=lambda x: (x[3], x[4]), reverse=True)  # les plus lus d'abord, puis les plus récents
        _index.update(cle=(v, time.time()), l=r, par={})
        return r
    finally:
        _verrou.release()


def nombre():
    return len(_lignes())


def feuilleter(genre="livre", rayons=None, theme=None, page=1, par=PAR):
    """Une page du fonds : (œuvres, y en a-t-il d'autres)."""
    l = _lignes()
    cle = (genre, tuple(sorted(rayons)) if rayons else None, theme)
    if cle not in _index["par"]:
        _index["par"][cle] = [x for x in l if x[0] == genre and (not rayons or x[1] in rayons) and (not theme or theme in x[2])]
    l = _index["par"][cle]
    return prendre(l[(page - 1) * par:page * par]), len(l) > page * par


def prendre(lignes):
    ids = [x[5] for x in lignes]
    par = {l["id"]: json.loads(l["oeuvre"]) for l in base.sql(f"SELECT id, oeuvre FROM fonds WHERE id IN ({','.join('?' * len(ids))})", *ids)} if ids else {}
    ouvert, r = adultes.ouvert(), []
    for x in lignes:
        o = par.get(x[5])
        if o and adultes.visible(o, ouvert):
            o["auteurs"] = ordonner(o["auteurs"], o["resume"])
            r.append({**o, "est_serie": True, "titre": o["serie"], "isbn13": None, "total": None, "id": "serie:" + o["id"], "numero": None} if x[6] and o["serie"] else o)
    return r
