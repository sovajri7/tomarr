"""Prend soin des couvertures toute seule : une image floue laisse sa place à la même en net, les chapitres d'un webtoon portent tous l'affiche de la série,
et un tome habillé autrement que ses frères reprend l'habit commun. Une couverture choisie à la main n'est jamais touchée. L'ancienne est gardée de côté."""
import asyncio
import collections
import contextlib
import json
import logging
import re
import time

import httpx

from . import base, bibliotheque, couvertures, enligne, grimmory, indexeurs, lecture, logos, sources
from .texte import DESSINES, cle_serie, couverture, plumes

journal = logging.getLogger("uvicorn.error")
RE_CHAPITRE = re.compile(r"- Chapitre \d")
AVANT = base.CONFIG / "couvertures-avant"  # celles d'avant, au cas où
JOUR = 86400
PAR_TOUR = 60  # couvertures changées avant de souffler
REGLE = 2  # à monter quand la façon de juger change : chaque série est alors revue une fois
_etat = {"boucle": None, "reveil": None}


# ---------- la mémoire ----------
def _lire(cle):
    l = base.sql("SELECT version, quand, dit FROM soins WHERE cle=?", cle)
    return (l[0]["version"], l[0]["quand"], l[0]["dit"]) if l else (None, 0, "")


def _noter(cle, version="", dit=""):
    base.executer("INSERT INTO soins(cle,version,quand,dit) VALUES(?,?,?,?) ON CONFLICT(cle) DO UPDATE SET version=excluded.version, quand=excluded.quand, dit=excluded.dit", cle, str(version), time.time(), dit)
    if cle.startswith("sorte "):
        _sortes["l"] = None


def _vu(cle, version, jours):
    v, quand, _ = _lire(cle)
    return v == str(version) and quand > time.time() - jours * JOUR


def choisie(i):
    """Quelqu'un a choisi cette couverture : elle reste, et sert de modèle aux autres chapitres."""
    _noter(f"choisie {i}")
    reveiller()


def reveiller():
    if _etat["reveil"]:
        _etat["boucle"].call_soon_threadsafe(_etat["reveil"].set)


# ---------- manga ou webtoon ----------
_sortes = {"l": None}
VUE, SIGNEE = "2", "2 signée"  # retrouvée par son nom, ou par son nom et ses auteurs : cette dernière ne bouge plus


def webtoons():
    """Les séries qui sont des webtoons, même rangées avec les mangas."""
    if (l := _sortes["l"]) is None:
        l = _sortes["l"] = frozenset(x["cle"][6:] for x in base.sql("SELECT cle FROM soins WHERE cle LIKE 'sorte %' AND dit='webtoon'"))
    return l


def noter_sorte(o):
    if o.get("genre") in ("manga", "webtoon") and o.get("serie"):
        version, quand, _ = _lire(c := "sorte " + cle_serie(o["serie"]))
        if not quand or o["genre"] == "webtoon" and version != SIGNEE:
            _noter(c, VUE, o["genre"])


async def _trier(livres):
    """Un webtoon rangé chez les mangas : AniList sait d'où vient chaque série. « Monster » d'Urasawa est aussi l'autre nom d'un webtoon :
    entre plusieurs séries du même nom, la bonne est celle que signent les mêmes personnes."""
    series = {}
    for f in livres:
        if f["serie"] and grimmory.categorie(f["bib_id"], f["bib"]) in (None, "manga"):
            series.setdefault(cle_serie(f["serie"]), (f["serie"], set()))[1].update(plumes(f.get("auteurs")))
    l = [(k, *x) for k, x in series.items() if _lire("sorte " + k)[0] not in (VUE, SIGNEE)]
    for k, nom, siens in l[:8]:
        try:
            r = await sources.anilist(nom, limite=8)
        except (httpx.HTTPError, KeyError, TypeError):  # il est débordé : on redemandera au prochain tour
            return False
        meme = [o for o in r if k in {cle_serie(n) for n in [o["serie"] or o["titre"], *o["alias"]]}]
        if o := next((o for o in meme if siens & plumes(o["auteurs"])), None):
            _noter("sorte " + k, SIGNEE, o["genre"])
        else:  # personne en commun : ce que l'on savait déjà, sinon celle dont c'est le vrai nom, sinon la première
            o = next((o for o in meme if k == cle_serie(o["serie"] or o["titre"])), meme[0] if meme else None)
            _noter("sorte " + k, VUE, _lire("sorte " + k)[2] or (o["genre"] if o else "?"))
        await asyncio.sleep(2.5)
    return len(l) > 8


# ---------- mesurer ----------
def _relever():
    """Chaque livre avec la taille de sa couverture. Seules les nouvelles sont ouvertes."""
    with grimmory.Client() as c:
        l = grimmory.inventaire(c)
        connues = {x["cle"][7:]: (x["version"], x["dit"]) for x in base.sql("SELECT cle, version, dit FROM soins WHERE cle LIKE 'taille %'")}
        for f in l:
            v, d = connues.get(str(f["id"]), (None, ""))
            if v != (f["couv"] or "0"):
                b = c.couverture(f["id"])
                d = "%dx%d" % couvertures.dimensions(b)
                _noter(f"taille {f['id']}", f["couv"] or "0", d)
            f["large"], f["haut"] = (int(x) for x in d.split("x"))
    return l


def _poser(c, f, b):
    """Change la couverture d'un livre, en gardant l'ancienne."""
    d = AVANT
    d.mkdir(exist_ok=True)
    if vieille := c.couverture(f["id"]):
        if not (garde := d / f"{f['id']}-{f['couv'] or 0}.jpg").exists():  # la toute première reste
            garde.write_bytes(vieille)
    t = logos.nature(b)
    b = couvertures.propre(b)
    c.appel("POST", f"/books/{f['id']}/metadata/cover/upload", patience=60, files={"file": ("couverture." + t[6:].replace("jpeg", "jpg"), b, t)})
    bibliotheque.remettre(c.livre(f["id"]))


# ---------- les chapitres portent l'affiche de la série ----------
async def affiches(serie, noms=()):
    """[(adresse, d'où elle vient)], la meilleure source d'abord."""
    noms, r = list(dict.fromkeys(n for n in (serie, *noms) if n)), []
    for l in await asyncio.gather(enligne.affiches(indexeurs.client(), noms), sources.anilist(serie, limite=8), return_exceptions=True):
        if isinstance(l, Exception):
            continue
        k = {cle_serie(n) for n in noms}
        r += [x if isinstance(x, tuple) else (x["image"], "AniList") for x in l if isinstance(x, tuple) or x["image"] and k & {cle_serie(n) for n in [x["serie"] or x["titre"], *x["alias"]]}]
    ordre = {"WEBTOON": 0, "MangaDex": 1, "AniList": 2}  # la sienne porte un titre qu'on sait lire
    return sorted(dict.fromkeys(r), key=lambda x: ordre.get(x[1], 3))


async def _modele(serie):
    """L'image que tous les chapitres doivent porter, ou None."""
    connues = [json.loads(l["oeuvre"])["oeuvre"] for l in base.sql("SELECT oeuvre FROM telechargements WHERE oeuvre LIKE ? ORDER BY id DESC LIMIT 5", f"%{json.dumps(serie, ensure_ascii=False)}%")]
    connues = [o for o in connues if o.get("serie") == serie]
    l = await affiches(serie, [n for o in connues for n in o.get("alias") or []][:6])
    l += [(o["image"], "") for o in connues if o.get("image") and o["image"] not in {u for u, _ in l}][:2]
    secours = None
    for u, _ in l[:6]:
        b = await asyncio.to_thread(couvertures.prendre, couvertures.taille(u, True))
        if couvertures.nette(b):
            return b
        if couvertures.dimensions(b)[0] > couvertures.dimensions(secours)[0]:
            secours = b
    return secours if couvertures.dimensions(secours)[0] >= 300 else None


def _habiller(l, modele):
    """Donne le modèle aux chapitres qui portent autre chose. Rend combien ont changé."""
    e, n, forme = couvertures.empreinte(modele, 60), 0, couvertures.forme(modele)
    with grimmory.Client() as c:
        for f in l:
            if n >= PAR_TOUR:
                break
            b = c.couverture(f["id"])
            # une page du chapitre et l'affiche ont souvent les mêmes couleurs : il faut aussi les mêmes proportions
            if couvertures.ressemblance(couvertures.empreinte(b, 60), e) >= .85 and abs(couvertures.forme(b) / forme - 1) < .04 and f["large"] >= min(couvertures.NETTE, couvertures.dimensions(modele)[0]):
                continue
            _poser(c, f, modele)
            n += 1
    return n


async def _chapitres(livres):
    n, par = 0, collections.defaultdict(list)
    for f in livres:
        if f["serie"] and RE_CHAPITRE.search(f["titre"]) and not f["verrou"]:
            par[f["serie"]].append(f)
    choisies = {l["cle"][8:] for l in base.sql("SELECT cle FROM soins WHERE cle LIKE 'choisie %'")}
    for serie, l in par.items():
        l.sort(key=lambda f: f["numero"] or 0)
        main = [f for f in l if str(f["id"]) in choisies]
        cle, version = "chapitres " + cle_serie(serie), f"{len(l)}|{max(f['couv'] for f in l)}|{','.join(str(f['id']) for f in main)}"
        if _vu(cle, version, 1 if _lire(cle)[2] == "aucune affiche" else 30):
            continue
        if main:
            def choisi(i=max(main, key=lambda f: f["couv"])["id"]):
                with grimmory.Client() as c:
                    return c.couverture(i)
            modele = await asyncio.to_thread(choisi)
        else:
            modele = await _modele(serie)
        faits = await asyncio.to_thread(_habiller, l, modele) if modele else 0
        n += faits
        if faits < PAR_TOUR:  # la version change avec les couvertures : on la relit au tour suivant, où il n'y aura plus rien à faire
            _noter(cle, version, "" if modele else "aucune affiche")
        if n >= PAR_TOUR:
            break
    return n


# ---------- les couvertures floues, et celles qui jurent avec les autres ----------
def remplacante(actuelle, pages, sures, autres=()):
    """La même couverture en net, sinon, si l'actuelle est vraiment illisible, celle dont on est sûr. None : on ne touche à rien."""
    a, large = couvertures.empreinte(actuelle, 60), couvertures.dimensions(actuelle)[0]
    bonne = lambda b: couvertures.nette(b) and couvertures.dimensions(b)[0] >= large * 1.3
    memes = [b for b in (*sures, *pages) if bonne(b) and couvertures.pareilles(a, couvertures.empreinte(b))] or [b for b in autres if bonne(b) and couvertures.pareilles(a, couvertures.empreinte(b))]
    if memes:
        return max(memes, key=lambda b: min(couvertures.dimensions(b)[0], 1000))
    return next((b for b in sures if bonne(b) and couvertures.empreinte(b)), None) if large < 350 else None


def _sures(t, isbn):
    """La couverture de cette édition, en grand : par le catalogue, puis par l'ISBN. Un ISBN désigne parfois un coffret ou un guide : son image doit montrer le même dessin que celle du catalogue."""
    vues, temoin, siennes = [], None, t.get("image") and couvertures.taille(t["image"], True)
    for u in dict.fromkeys(u for u in (siennes, *sources.images_isbn(t.get("isbn13")), *sources.images_isbn(isbn)) if u):
        b = couvertures.prendre(u)
        if u == siennes:
            temoin = couvertures.empreinte(b, 60)
        elif temoin and not couvertures.pareilles(temoin, couvertures.empreinte(b, 60)):
            continue
        if couvertures.nette(b) and not couvertures.planche(b):
            vues.append(b)
            if len(vues) == 2:
                break
    return vues


async def _tomes(serie, l):
    """{numéro: tome} d'après le catalogue."""
    await sources.calme()
    auteurs = collections.Counter(a for f in l for a in f["auteurs"][:3]).most_common(3)  # une série dérivée partage souvent son scénariste avec la grande, jamais tous ses auteurs
    genre = grimmory.categorie(l[0]["bib_id"], l[0]["bib"]) or "manga"
    _, tomes = await sources.fiche(sources.oeuvre(genre=genre if genre in DESSINES else "manga", serie=serie, titre=serie, est_serie=True, auteurs=[a for a, _ in auteurs]))
    return {t["numero"]: t for t in tomes}


def _pages(f):
    try:
        return couvertures.pages(lecture.chemin(f), 5) if f["type"] == "CBX" else []
    except Exception:  # le fichier vient de bouger
        return []


def temoins(serie, auteurs, n, isbns=()):
    """D'autres images du même tome, une par une, pour savoir qui a raison : par l'ISBN, puis celles de MangaDex. À appeler hors de la boucle."""
    for u in dict.fromkeys(u for i in isbns if i for u in sources.images_isbn(i)):
        if b := couvertures.prendre(u):
            yield b
    cle = (serie, tuple(auteurs or ()))
    if cle not in _par_tome and _etat["boucle"]:
        with contextlib.suppress(Exception):  # MangaDex ne répond pas : on juge sans lui
            _par_tome[cle] = asyncio.run_coroutine_threadsafe(enligne.par_tome(indexeurs.client(), [serie], auteurs or ()), _etat["boucle"]).result(25)
        while len(_par_tome) > 30:
            _par_tome.pop(next(iter(_par_tome)), None)
    for u in _par_tome.get(cle, {}).get(n, [])[:4]:
        if b := couvertures.prendre(u):
            yield b


_par_tome = {}  # les dernières séries demandées à MangaDex : vingt tomes d'un même lot ne posent qu'une question


def reedite(tomes, n):
    """Daté d'après l'un des tomes qui le suivent : c'est une réédition, souvent sous un autre habit que le reste de la série."""
    a = (tomes.get(n) or {}).get("annee")
    return bool(a) and any((t.get("annee") or a) < a for m, t in tomes.items() if m > n)


def _autre_habit(x, t, actuelle, serie, unis):
    """Ce tome ne porte pas l'image du catalogue. Laquelle lui donner ? None : la sienne reste.
    Le fichier a le dernier mot dès qu'une autre source le confirme : le catalogue parle alors d'une autre édition, ou d'une autre série du même nom."""
    if couvertures.etrangere(t.get("image")):
        return None
    mauvaise = couvertures.planche(actuelle) or couvertures.objet(actuelle) or not 1.15 < couvertures.forme(actuelle) < 1.85
    if not (unis or mauvaise):
        return None
    page, e = (_pages(x) or [None])[0], couvertures.empreinte(actuelle, 60)
    if page and couvertures.confirmee(page, temoins(serie, x["auteurs"], x["numero"], (x["isbn"],))):
        return None if couvertures.pareilles(e, couvertures.empreinte(page)) else page
    if not mauvaise and any(couvertures.pareilles(e, couvertures.empreinte(b, 60)) for b in temoins(serie, x["auteurs"], x["numero"], (x["isbn"],))):
        return None  # la sienne est connue ailleurs : le catalogue se trompe
    return next(iter(_sures(t, "")), None)


async def _serie_dessinee(serie, l):
    """Remet au net et à l'unisson les tomes d'une série."""
    tomes, md = await _tomes(serie, l), {}
    if any(x["large"] < couvertures.NETTE for x in l) and grimmory.categorie(l[0]["bib_id"], l[0]["bib"]) in (None, "manga", "webtoon"):
        with contextlib.suppress(httpx.HTTPError, ValueError, KeyError):
            md = await enligne.par_tome(indexeurs.client(), [serie], l[0]["auteurs"])

    def f():
        n, vus = 0, []
        with grimmory.Client() as c:
            for x in l:
                actuelle, t = c.couverture(x["id"]), tomes.get(x["numero"]) or {}
                if x["large"] < couvertures.NETTE and not couvertures.nette(actuelle):  # elle a pu changer depuis la mesure
                    sures, pages = _sures(t, x["isbn"]), _pages(x)
                    if not (b := remplacante(actuelle, pages, sures)):
                        b = remplacante(actuelle, [], [], [couvertures.prendre(u) for u in md.get(x["numero"], [])[:4]])
                    if b:
                        _poser(c, x, b)
                        actuelle, n = b, n + 1
                petite = t.get("image") and couvertures.prendre(couvertures.taille(t["image"], False))
                if e := couvertures.empreinte(petite, 60):
                    vus.append((x, t, actuelle, couvertures.pareilles(couvertures.empreinte(actuelle, 60), e)))
            accord = sum(ok for *_, ok in vus)
            unis = accord >= 3 and accord >= 0.7 * len(vus)  # presque tous portent l'édition du catalogue : les autres aussi
            for x, t, actuelle, ok in vus:
                if not ok and (b := _autre_habit(x, t, actuelle, serie, unis and not reedite(tomes, x["numero"]))):
                    _poser(c, x, b)
                    n += 1
        return n
    return await asyncio.to_thread(f)


async def _livre(f):
    await sources.calme()
    autres = [o for o in await sources.apple(" ".join([f["titre"], *f["auteurs"][:1]]), limite=12) if o["image"] and couverture(f["titre"], o["titre"]) >= 0.9 and couverture(o["titre"], f["titre"]) >= 0.6]

    def g():
        with grimmory.Client() as c:
            actuelle, sures = c.couverture(f["id"]), _sures({}, f["isbn"])
            b = remplacante(actuelle, _pages(f), sures) or remplacante(actuelle, [], [], [couvertures.prendre(couvertures.taille(o["image"], True)) for o in autres[:3]])
            if b:
                _poser(c, f, b)
            return bool(b)
    return await asyncio.to_thread(g)


async def un_tour():
    """Une minute de travail, pas plus. Rend vrai s'il en reste."""
    livres, fin = await asyncio.to_thread(_relever), time.time() + 60
    choisies = {l["cle"][8:] for l in base.sql("SELECT cle FROM soins WHERE cle LIKE 'choisie %'")}
    if await _chapitres(livres):
        return True
    if base.lire("confort").get("couvertures", True):
        libres = [f for f in livres if str(f["id"]) not in choisies and not f["verrou"] and not RE_CHAPITRE.search(f["titre"]) and (grimmory.categorie(f["bib_id"], f["bib"]) or "livre") != "audio"]
        series, seuls = collections.defaultdict(list), []
        for f in libres:
            if f["serie"] and f["numero"] is not None and f["type"] == "CBX":
                series[f["serie"]].append(f)
            elif f["large"] < couvertures.NETTE:
                seuls.append(f)
        floues = {s: sum(f["large"] < couvertures.NETTE for f in l) for s, l in series.items()}
        for f in seuls:
            if not _vu(f"livre {f['id']}", f["couv"], 60):
                fait = await _livre(f)
                _noter(f"livre {f['id']}", f["couv"], "changée" if fait else "rien de mieux")
                if time.time() > fin:
                    return True
        for serie, l in sorted(series.items(), key=lambda x: -floues[x[0]]):  # les plus floues d'abord, puis l'harmonie de chaque série, une fois tous les deux mois
            cle, version = "serie " + cle_serie(serie), f"{REGLE}|{len(l)}|{floues[serie]}"
            if not floues[serie] and len(l) < 3 or _vu(cle, version, 60):
                continue
            n = await _serie_dessinee(serie, sorted(l, key=lambda f: f["numero"]))
            _noter(cle, f"{REGLE}|{len(l)}|{max(0, floues[serie] - n)}", f"{n} changées")
            if n:
                journal.info("couvertures, %s : %s remises au net", serie, n)
            if time.time() > fin:
                return True
    return await _trier(livres)


async def boucle():
    _etat.update(boucle=asyncio.get_running_loop(), reveil=asyncio.Event())
    await asyncio.sleep(90)
    while True:
        attente = 600
        for langue in ("fr", "en"):  # prêt d'avance : la recherche ne l'attend jamais
            with contextlib.suppress(httpx.HTTPError, ValueError):
                await enligne._catalogue(indexeurs.client(), langue, frais=True)
        try:
            if (base.lire("grimmory") or {}).get("url") and grimmory.actif():
                attente = 10 if await un_tour() else 600
        except grimmory.Erreur as e:
            journal.info("couvertures : %s", e)
        except Exception as e:
            journal.warning("couvertures : %r", e)
        _etat["reveil"].clear()
        try:
            await asyncio.wait_for(_etat["reveil"].wait(), attente)
        except TimeoutError:
            pass
