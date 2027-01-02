"""Ce qui est déjà dans la bibliothèque, d'après les noms de fichiers et de dossiers."""
import difflib
import logging
import itertools
import os
import re
import threading
import time

from . import adultes, base, comptes, homonymie
from .texte import HABILLAGE, JUMEAUX, EXT_AUDIO, EXT_BD, EXT_LIVRE, RE_TOME, VIDES, cle_serie, mots, nettoyer, nombre, norm, numero_fichier, tome_ecrit

VIDE = {"quand": 0, "series": {}, "livres": [], "nombre": 0, "noms": {}, "auteurs": {}, "editions": {}, "attente": [], "titres": {}, "exact": False, "fiches": []}
_etat = dict(VIDE)
_verrou = threading.Lock()
journal = logging.getLogger("tomarr")
CLE = "bibliotheque 9"
RE_PREFIXE = re.compile(r"^\s*!?(\d{1,3}(?:\.\d)?)\.\s+(?=\S)")  # « 16. The Promised Neverland T6 » : Grimmory met le vrai numéro devant
RE_EDITION = re.compile(r"\b(int[ée]grale|deluxe|de luxe|perfect|prestige|kanzenban|ultimate|double|omnibus|star edition|[ée]dition (?:originale|collector|grand format))\b", re.I)
RE_SANS_EDITION = re.compile(RE_EDITION.pattern + r"|\b[ée]dition\b", re.I)
RE_DESSIN = re.compile(r"\b(mangas?|bds?|comics?|webtoons?|bandes? dessinees?|manhwas?)\b")
RE_COUPE = re.compile(r"(?:(?<!\s)\s++)?[:(\[]|(?<!\s)\s++[-–]\s++|,\s++tome\b", re.I)


def serie_du_fichier(nom):
    """« Dragon Ball Super - Tome 06.cbz » rangé en vrac : la série est dans le nom."""
    s = nettoyer(RE_PREFIXE.sub("", nom.rsplit(".", 1)[0]))  # « 27. Vagabond, Tome 27 »
    m = RE_TOME.search(s)
    return s[:m.start()].strip(" -–") if m and m.start() > 1 else None


def _titre_et_auteurs(nom):
    """« 1. La Servante écarlate - Margaret Atwood (2021).epub » donne le titre et l'auteur, à la façon dont Grimmory range."""
    s = re.sub(r"\s*\(\d{4}\)\s*$", "", RE_PREFIXE.sub("", nom.rsplit(".", 1)[0]))
    p = re.split(r"\s+-\s+", s)
    return (" - ".join(p[:-1]), p[-1]) if len(p) > 1 else (s, "")


def _attente():
    try:
        return [f for f in os.listdir(base.BOOKDROP) if not f.startswith(".")]
    except OSError:
        return None


def _editions(series, editions):
    return {c: k for c, k in editions.items() if (n_c := max((len(v) for (x, _), v in series.items() if x == c), default=0)) and k * 2 >= n_c}


def fiche(x):
    """Un livre tel qu'on le garde en mémoire : son nom, sa place dans sa série, et où est son fichier."""
    from .grimmory import est_dessin, famille, numero, serie_du_titre
    nom = serie_du_titre(x)
    serie, ext = x["serie"] or nom or "", x["fichier"].rsplit(".", 1)[-1].lower() if "." in x["fichier"] else {"CBX": "cbz"}.get(x["type"], x["type"].lower())
    return {"id": x["id"], "bib": x.get("bib_id"), "lieu": x.get("bib"), "dessin": est_dessin(x), "sorte": famille(x), "serie": cle_serie(serie), "nom_serie": serie, "nom": cle_serie(nom or ""), "numero": numero(x), "titre": x["titre"], "sous": x.get("sous") or "", "auteurs": x["auteurs"], "langue": x["langue"], "format": JUMEAUX.get(ext, ext),
            "couv": (habits.get(x["id"]) or (x.get("couv") or "",))[0], **{k: x.get(k) for k in ("chemin", "fid", "ko", "type", "ajout", "genres", "pages", "paru", "isbn")}, "avis": list(x.get("avis") or (0, 0))}


LISIBLES = {"cbz", "cbr", "cbt", "cbx", "zip", "rar", "7z", "epub", "pdf", "m4b", "mp3", "audiobook", "flac", "opus", "ogg", "aac", "wav"}


def lire(f):
    """Le numéro du livre si Tomarr sait l'ouvrir, sinon None."""
    return f["id"] if f and f.get("format") in LISIBLES else None


_retouches, _plume = itertools.count(1), threading.Lock()
habits = {}  # livre -> (la couverture qu'on vient de lui choisir, celle d'avant), le temps que Grimmory l'enregistre


def _retoucher(f):
    """Un changement à la fois dans la liste des livres en mémoire."""
    global _etat
    with _plume:
        _etat = {**_etat, "retouche": next(_retouches), "fiches": f(_etat.get("fiches") or [])}


def retirer(i):
    """Ce livre vient d'être supprimé : il disparaît tout de suite, la relecture complète suit."""
    _retoucher(lambda l: [f for f in l if f["id"] != i])
    rafraichir()


def habiller(i, v=None):
    """La couverture de ce livre change tout de suite sur tous les écrans, avant que Grimmory l'ait enregistrée. Sans `v`, celle d'avant revient."""
    def f(l):
        avant = habits.pop(i)[1] if i in habits else next((x.get("couv") or "" for x in l if x["id"] == i), "")
        if v:
            habits[i] = (v, avant)
        return [{**x, "couv": v or avant} if x["id"] == i else x for x in l]
    _retoucher(f)


def remettre(brut):
    """Cette fiche vient d'être corrigée : la nouvelle version se voit tout de suite, la relecture complète suit."""
    from .grimmory import reduire
    n = fiche(reduire(brut))
    _retoucher(lambda l: [n if f["id"] == n["id"] else f for f in l])
    rafraichir()


def _depuis_grimmory(l):
    """L'inventaire exact, d'après les fiches de Grimmory : pas de nom de fichier à deviner, et les disques dorment."""
    from .grimmory import famille, numero, serie_du_titre
    series, titres, noms, auteurs, editions, fiches = {}, [], {}, {}, {}, []
    for x in l:
        sorte, auteur, nom = famille(x), ", ".join(x["auteurs"]), serie_du_titre(x)
        serie, num = x["serie"] or nom, numero(x)
        if auteur and sorte != "dessin":
            auteurs[auteur] = auteurs.get(auteur, 0) + 1
        if num is not None and serie:
            c, f = cle_serie(serie), sorte
            noms.setdefault(c, (serie, auteur))
            cles = {c, cle_serie(nom or "")}
            if RE_EDITION.search(f"{x['titre']} {serie}"):
                cles |= {cle_serie(RE_SANS_EDITION.sub(" ", y)) for y in (serie, nom or "")}
                for k in cles:
                    editions[k] = editions.get(k, 0) + 1
            for k in cles:
                if k == c or len(k) > 2:
                    series.setdefault((k, f), set()).add(int(num) if num == int(num) else num)
        titres.append((x["titre"], set(norm(auteur).split()), sorte))
        fiches.append(fiche(x))
    return {"quand": time.time(), "series": series, "livres": titres, "nombre": len(l), "noms": noms, "auteurs": auteurs, "editions": _editions(series, editions), "attente": _attente(), "exact": True, "fiches": fiches}


_lu = {"brut": None, "etat": None}  # la dernière liste reçue de Grimmory, et ce que l'on en a fait


def _inventorier():
    """Grimmory s'il est relié, sinon les dossiers."""
    from . import grimmory
    if grimmory.actif():
        try:
            with grimmory.Client() as c:
                brut = grimmory.inventaire(c)
            if brut != _lu["brut"] or not _lu["etat"]:
                _lu.update(brut=brut, etat=_depuis_grimmory(brut))
            return {**_lu["etat"], "quand": time.time(), "attente": _attente(), "fiches": [{**f, "couv": x.get("couv") or ""} for x, f in zip(brut, _lu["etat"]["fiches"])]}
        except grimmory.Erreur as e:
            journal.warning("bibliothèque lue dans les dossiers : %s", e)
            if _etat.get("exact"):  # mieux vaut l'inventaire exact d'il y a dix minutes
                return {**_etat, "quand": time.time(), "attente": _attente()}
    return _parcourir()


def _parcourir():
    series, livres, n, noms, auteurs, editions = {}, [], 0, {}, {}, {}
    for racine, dossiers, fichiers in os.walk(base.BIBLIOTHEQUE):
        dossiers[:] = [d for d in dossiers if not d.startswith(".")]
        parent = os.path.basename(racine)
        chemin = [] if racine == str(base.BIBLIOTHEQUE) else os.path.relpath(racine, base.BIBLIOTHEQUE).split(os.sep)
        dessin = bool(chemin and RE_DESSIN.search(norm(chemin[0])))
        for f in fichiers:
            ext = f.rsplit(".", 1)[-1].lower()
            if f.startswith(".") or ext not in EXT_BD + EXT_LIVRE + EXT_AUDIO:
                continue
            n += 1
            du_nom = serie_du_fichier(f)
            serie = parent if len(chemin) >= 3 else du_nom or (parent if len(chemin) == 2 and ext in EXT_BD else None)
            if len(chemin) == 2 and serie and cle_serie(parent) in (cle_serie(serie), cle_serie(serie.split(" - ")[0])):
                serie = parent
            devant = RE_PREFIXE.match(f) if serie and ext not in EXT_AUDIO else None
            num = nombre(devant[1]) if devant else numero_fichier(f, serie or parent)
            auteur = chemin[1] if len(chemin) >= 2 else ""
            if auteur and not dessin and (ext in EXT_LIVRE + EXT_AUDIO):
                auteurs[auteur] = auteurs.get(auteur, 0) + 1
            if num is not None and serie:
                c = cle_serie(serie)
                noms.setdefault(c, (serie, auteur if len(chemin) >= 3 else ""))
                # un manga reste un manga même en EPUB ; ailleurs un PDF peut être l'un ou l'autre
                familles = ("dessin",) if dessin or ext in EXT_BD else ("audio",) if ext in EXT_AUDIO else ("texte",) if ext != "pdf" else ("dessin", "texte")
                # le dossier dit « Yakusoku no Neverland », les fichiers « The Promised Neverland » : les deux noms comptent,
                # et « 20th Century Boys Perfect Edition » reste « 20th Century Boys »
                cles = {c, cle_serie(du_nom or "")}
                if RE_EDITION.search(f"{f} {serie}"):
                    cles |= {cle_serie(RE_SANS_EDITION.sub(" ", x)) for x in (serie, du_nom or "")}
                    for k in cles:
                        editions[k] = editions.get(k, 0) + 1
                for k in cles:
                    if k == c or len(k) > 2:
                        for famille in familles:
                            series.setdefault((k, famille), set()).add(num)
            titre, aut = _titre_et_auteurs(f)
            livres.append((titre, set(norm(f"{aut} {auteur}").split()), "dessin" if dessin or ext in EXT_BD else "audio" if ext in EXT_AUDIO else "texte"))
    return {"quand": time.time(), "series": series, "livres": livres, "nombre": n, "noms": noms, "auteurs": auteurs, "editions": _editions(series, editions), "attente": _attente(), "exact": False}


def etat(i=None):
    """Change dès qu'un livre arrive, part ou se corrige, et seulement alors : de quoi garder un calcul tant que la bibliothèque n'a pas bougé."""
    i = i or _etat
    depuis, relue = i.get("vu") or (0, None)
    return depuis if relue == i.get("quand") else i.get("quand"), i.get("retouche")


STABLES = ("series", "livres", "nombre", "noms", "auteurs", "editions", "exact", "fiches")


def _relire(max_age=0):
    """Reparcourt les dossiers. Les disques du serveur dorment : ça peut prendre trente secondes, donc jamais pendant qu'une page attend."""
    global _etat
    with _verrou:
        if time.time() - _etat["quand"] <= max_age:
            return
        try:
            neuf = _inventorier()
        except OSError:
            neuf = None
        if neuf and (neuf["nombre"] or not _etat["nombre"]):  # un disque absent ne vide pas la bibliothèque
            def poser():
                for f in neuf.get("fiches") or []:  # choisie pendant la relecture
                    f["couv"] = (habits.get(f["id"]) or (f["couv"],))[0]
            with _plume:
                poser()
                if pareille := all(neuf.get(k) == _etat.get(k) for k in STABLES):
                    _etat = {**_etat, "vu": (etat()[0], neuf["quand"]), "quand": neuf["quand"], "attente": neuf["attente"]}
            if not pareille:
                _indexer(neuf)
                with _plume:
                    poser()
                    _etat = neuf
                _garder()
        else:
            with _plume:
                t = time.time()
                _etat = {**_etat, "vu": (etat()[0], t), "quand": t}


def _garder():
    e = {**_etat, "series": [[*k, sorted(v)] for k, v in _etat["series"].items()], "livres": [[t, sorted(a), s] for t, a, s in _etat["livres"]]}
    e.pop("titres", None)
    base.cache_ecrire(CLE, e, 365 * 86400)


def charger():
    """L'inventaire de la dernière fois, pour répondre dès le démarrage ; la relecture suit en arrière-plan."""
    global _etat
    if not _etat["quand"] and (e := base.cache_lire(CLE)):
        _etat = {**e, "series": {(c, f): set(v) for c, f, v in e["series"]}, "livres": [(t, set(a), s) for t, a, s in e["livres"]]}
        _indexer(_etat)
    rafraichir()


_relecture = threading.Lock()
_encore = threading.Event()


ESPACE = 12  # secondes entre deux relectures : quarante albums rangés d'affilée en demandaient quarante, et le serveur ne faisait plus que ça
_derniere = 0


def rafraichir(max_age=0):
    """Relit en arrière-plan. Un changement arrivé pendant une relecture en demande une autre juste après, sinon il attendrait dix minutes."""
    def f():
        global _derniere
        with _relecture:
            time.sleep(max(0, min(ESPACE, _derniere + ESPACE - time.time())))
            _encore.clear()
            _relire(max_age)
            _derniere = time.time()
        if _encore.is_set():
            _encore.clear()
            rafraichir()
    if not _relecture.locked():
        threading.Thread(target=f, daemon=True, name="bibliotheque").start()
    elif not max_age:
        _encore.set()


def pret():
    return bool(_etat["quand"])


def index(max_age=600, attendre=False):
    """L'inventaire connu, tout de suite. S'il a vieilli, il se relit à côté ; `attendre` seulement avant de décider d'un téléchargement."""
    if time.time() - _etat["quand"] > max_age:
        if attendre:
            _relire(max_age)
        else:
            rafraichir(max_age)
    u = comptes.moi()
    return _sans_reserves() if u and not u["adulte"] and base.lire("reserves", []) else _etat


_sans = {"v": None, "e": None}


def _sans_reserves():
    """L'inventaire de ceux qui n'ont pas droit aux œuvres pour adultes."""
    e = _etat
    v = (*etat(e), len(e.get("fiches") or []), base.version("reglages"))
    if _sans["v"] != v:
        _sans.update(v=v, e={**e, "retouche": f"{e.get('retouche')} sans", "fiches": [f for f in e.get("fiches") or [] if not adultes.reserve(f)],
                        "series": {k: x for k, x in (e.get("series") or {}).items() if k[0] not in base.lire("reserves", [])}})
    return _sans["e"]


RE_CHAPITRE = re.compile(r"\bchapitre \d", re.I)
_signees = {"v": None, "series": {}, "avec": {}}


def signatures():
    """Qui signe chaque série rangée, et qui travaille avec qui : « Kid Paddle » est de Midam ici, de Patelin ailleurs. Refait quand la bibliothèque change."""
    v = etat()
    if _signees["v"] != v:
        series, avec = {}, {}
        for f in _etat.get("fiches") or []:
            for a in f["auteurs"]:
                avec.setdefault(norm(a), set()).update(f["auteurs"])
            for c in {f["serie"], f["nom"]} - {""} if f["numero"] is not None else ():
                s = series.setdefault((c, f["sorte"]), {"auteurs": [], "lieu": f["lieu"], "chapitres": True})
                s["chapitres"] &= bool(RE_CHAPITRE.search(f["titre"]))
                s["auteurs"] += [a for a in f["auteurs"] if a not in s["auteurs"]]
        _signees.update(v=v, series=series, avec=avec)
    return _signees


def homonyme(cle, sorte, o):
    """La série rangée sous ce nom est-elle celle de quelqu'un d'autre ?"""
    s = signatures()
    return bool(o and (siens := s["series"].get((cle, sorte)))) and homonymie.autres(o, siens, [cle], s["avec"])


def tomes_possedes(noms, genre, attendre=False, o=None):
    """Les tomes rangés de cette série, sur le même support : écouter « Dune » n'est pas le lire. `o` : l'œuvre voulue, pour écarter une autre série du même nom."""
    from .avoir import famille
    i, r, f = index(attendre=attendre), set(), famille(genre)
    for c in {cle_serie(n) for n in noms}:
        if (l := i["series"].get((c, f))) and not homonyme(c, f, o):
            r |= l
    return r


_premiers = {"v": None, "de": None, "par": {}}


def premier(noms, genre, o=None, numero=1):
    """Le tome 1 rangé de cette série : c'est lui qui la représente. Ou celui dont on donne le numéro."""
    from .avoir import famille
    i, f = index(), famille(genre)
    l, v = i.get("fiches") or [], etat(i)
    if _premiers["de"] is not l or _premiers["v"] != v:
        par = {}
        for x in l:
            for c in {x["serie"], x["nom"]} - {""} if x["numero"] is not None else ():
                par.setdefault((c, x["sorte"], x["numero"]), x)
        _premiers.update(v=v, de=l, par=par)
    return next((x for c in {cle_serie(n) for n in noms} if (x := _premiers["par"].get((c, f, numero))) and not homonyme(c, f, o)), None)


_rangees = {"v": None, "de": None, "par": {}}


def _par_titre(i):
    """(support, titre simplifié) -> les livres rangés, dans l'ordre. Refait quand la bibliothèque change : chercher un titre ne la relit plus en entier."""
    l, v = i.get("fiches") or [], etat(i)
    if _rangees["de"] is not l or _rangees["v"] != v:
        par = {}
        for n, f in enumerate(l):
            for t in _formes(f["titre"]):
                par.setdefault((f["sorte"], t), []).append((n, f))
        _rangees.update(v=v, de=l, par=par)
    return _rangees["par"]


def exemplaires(o, attendre=True):
    """numéro -> le livre rangé, avec sa langue et son format. Un livre seul a le numéro None. Vide si Grimmory n'est pas relié."""
    from .avoir import famille, noms_de
    i, sorte = index(attendre=attendre), famille(o["genre"])
    if o["est_serie"]:
        l = [f for f in i.get("fiches") or [] if f["sorte"] == sorte]
        c = {k for k in (cle_serie(n) for n in noms_de(o)) if not homonyme(k, sorte, o)}
        return {f["numero"]: f for f in l if f["numero"] is not None and c & {f["serie"], f["nom"]}}
    par, noms, k = _par_titre(i), {m for a in o["auteurs"] for m in norm(a).split() if len(m) > 2}, norm(o["titre"])
    l = [f for _, f in sorted((x for t in _formes(o["titre"]) for x in par.get((sorte, t), ())), key=lambda x: (norm(x[1]["titre"]) != k, x[0]))]  # le titre exact d'abord : « Dune » avant « Dune : le messie »
    return next(({None: f} for f in l if not autre_suite(o["titre"], f["titre"]) and (not noms or any(proche(m, set(norm(" ".join(f["auteurs"])).split())) for m in noms))), {})


def seul(o):
    """Le livre rangé sans numéro sous le nom exact de cette série, du même auteur."""
    from .avoir import noms_de
    f = exemplaires({**o, "est_serie": False, "titre": o.get("serie") or o["titre"]}, attendre=False).get(None) if o.get("auteurs") else None
    return f if f and f["numero"] is None and cle_serie(f["titre"]) in {cle_serie(n) for n in noms_de(o)} else None


def epaisseurs(o):
    """{"pages": {numéro: pages des volumes rangés}, "sur": vrai si elles ont été comptées dans les fichiers}. À défaut, ce qu'annoncent les fiches : c'est parfois l'épaisseur d'une autre édition, ou la moitié quand une image montre deux pages."""
    from . import soin
    l = {n: f for n, f in exemplaires(o, attendre=False).items() if f and n is not None and not RE_CHAPITRE.search(f["titre"])}
    vues = {n: p for n, f in l.items() if (p := (soin.epaisseurs(f["serie"]) or {}).get(float(n)))}
    pages = vues or {n: f["pages"] for n, f in l.items() if f.get("pages")}
    milieu = sorted(pages.values())[len(pages) // 2] if pages else 0
    return {"pages": {n: p for n, p in pages.items() if .62 * milieu < p < 1.6 * milieu}, "sur": bool(vues)}  # deux fois plus mince ou plus gros que ses frères, un fichier ne dit rien : un extrait, un scan à part, deux tomes en un


def en_chapitres(o):
    """Cette série est-elle rangée chapitre par chapitre, comme la plupart des webtoons ?"""
    from .avoir import famille, noms_de
    s, f = signatures()["series"], famille(o["genre"])
    return any(x["chapitres"] for n in noms_de(o) if (x := s.get((cle_serie(n), f))))


def edition(noms):
    """Cette série est-elle rangée en intégrale ou en édition double, avec ses propres numéros ?"""
    return any(cle_serie(n) in _etat["editions"] for n in noms)


def proche(m, autres):
    """« Dostoïevski » ou « Dostoevsky », « Tolstoï » ou « Tolstoy » : le même nom, transcrit autrement."""
    return m in autres or len(m) > 5 and any(len(x) > 5 and x[0] == m[0] and difflib.SequenceMatcher(None, m, x).ratio() >= 0.78 for x in autres)


def _formes(titre):
    """Le titre entier, puis sans son sous-titre."""
    c = RE_COUPE.split(titre.strip(), maxsplit=1)[0]
    return [x for x in dict.fromkeys([" ".join(mots(titre)), " ".join(mots(c))]) if x]


def _debuts(titre):
    """« Sapiens Une brève histoire » : le sous-titre a perdu ses deux-points mais gardé sa majuscule. « La femme de ménage se marie » est un autre livre."""
    p = titre.split()
    return [" ".join(mots(" ".join(p[:k]))) for k in range(1, len(p)) if p[k][:1].isupper() and any(m not in VIDES for m in norm(" ".join(p[:k])).split())]


def autre_suite(a, b):
    """Deux titres qui commencent pareil et continuent autrement : « Les misérables - Tome 1 » n'est pas « Les Misérables, tome II », « X : Renaissance » n'est pas « X : Brotherhood ». Un sous-titre absent ne contredit rien."""
    if norm(a) == norm(b):
        return False
    x, y = tome_ecrit(a), tome_ecrit(b)
    if x and y:
        return x[1] != y[1]
    p, q = (set(f[0].split()) - set(f[-1].split()) - HABILLAGE for f in (_formes(a) or [""], _formes(b) or [""]))
    return bool(p and q) and not p & q


def _indexer(e):
    e["titres"] = t = {}
    for titre, auteurs, sorte in e["livres"]:
        for f in {*_formes(titre), *_debuts(titre)}:
            t.setdefault((sorte, f), []).append((auteurs, titre))


def possede(titre, auteurs, genre="livre"):
    """Ce livre précis est-il dans la bibliothèque ? Même titre, à un sous-titre près, même auteur, même support."""
    from .avoir import famille
    if not mots(titre or "") or len(mots(titre)) == 1 and not auteurs:
        return False
    noms, t = {m for a in auteurs or [] for m in norm(a).split() if len(m) > 2}, index().get("titres") or {}
    return any((not noms or any(proche(m, a) for m in noms)) and not autre_suite(titre, x) for f in _formes(titre) for a, x in t.get((famille(genre), f), ()))
