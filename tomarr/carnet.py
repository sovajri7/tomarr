"""Le journal : ce qui a raté, ce qui a traîné, ce qui a été cherché et ce qui a été décidé, gardé une dizaine de jours pour comprendre après coup.

Jamais une clé, un mot de passe, une adresse complète ni le nom d'une personne : chaque texte passe par `taire` avant d'être écrit.
Et jamais d'attente : ce que l'on note part dans une file, un fil à part l'écrit."""
import collections
import contextlib
import json
import logging
import os
import queue
import re
import sys
import threading
import time
import traceback
from pathlib import Path
from urllib.parse import quote, urlsplit

from . import base

DOSSIER = base.CONFIG / "journal"
TAILLE, COMBIEN = 5 << 20, 8  # huit fichiers de 5 Mo
SORTES = ("erreur", "lent", "recherche", "demande", "fichier", "site", "ecran", "note")
TROP = 30  # au-delà, en dix minutes, la même ligne est seulement comptée
_file, _fin, _fil = queue.SimpleQueue(), threading.Event(), None
_rang = threading.local()


# ---------- ce qui ne s'écrit jamais ----------
RE_ADRESSE = re.compile(r"(?i)\b(?:https?|wss?|ftp|udp)://([^\s/?#\"'<>()\[\]{}|\\]+)[^\s\"'<>()\[\]{}|\\]*|magnet:\?[^\s\"'<>]+")
RE_DIT = re.compile(r"(?i)\b(api[_-]?key|pass[_-]?key|passwd|password|mdp|token|jeton|secret|authorization|cookie|session|sid|auth)\b([\"']?\s*[:=]\s*[\"']?)[^\s,;&\"'}]+")
RE_PORTEUR = re.compile(r"(?i)\b(bearer|basic)\s+[\w.+/=-]{8,}")
RE_CLE = re.compile(r"\b(?:eyJ[\w.-]{20,}|[0-9a-fA-F]{20,}|(?=[A-Za-z]*\d)(?=\d*[A-Za-z])[A-Za-z0-9]{28,})\b")
RE_COURRIEL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
RE_IP = re.compile(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?::\d+)?(?![\d.])")
RE_NOM_CLE = re.compile(r"cle|mdp|admin|jeton|secret|pass|token|key", re.I)
_connues = {"quand": 0, "l": []}


def _cles():
    """Les clés et les mots de passe que Tomarr garde : ils ne sortent pas, où qu'ils apparaissent."""
    if time.time() - _connues["quand"] > 60:
        r = set()

        def voir(x, nom):
            if isinstance(x, dict):
                for k, v in x.items():
                    voir(v, k)
            elif isinstance(x, list):
                for v in x:
                    voir(v, nom)
            elif isinstance(x, str) and len(x) > 5 and RE_NOM_CLE.search(nom):
                r.update((x, quote(x, safe="")))
        with contextlib.suppress(Exception):
            for l in base.sql("SELECT cle, valeur FROM reglages"):
                with contextlib.suppress(ValueError):
                    voir(json.loads(l["valeur"]), l["cle"])
            for l in base.sql("SELECT grim_mdp m FROM utilisateurs WHERE grim_mdp IS NOT NULL"):
                voir(l["m"], "mdp")
        _connues.update(quand=time.time(), l=sorted(r, key=len, reverse=True))
    return _connues["l"]


def taire(t):
    """Le même texte, sans rien de ce qui ouvre une porte ou désigne quelqu'un."""
    for c in _cles():
        if c in t:
            t = t.replace(c, "…")

    def hote(m):
        h = (m[1] or "").rsplit("@", 1)[-1]
        return "un torrent" if not h else "une machine de la maison" if RE_IP.fullmatch(h) or "." not in h else re.sub(r":\d+$", "", h)
    t = RE_DIT.sub(r"\1\2…", RE_PORTEUR.sub(r"\1 …", RE_ADRESSE.sub(hote, t)))
    return RE_CLE.sub("…", RE_IP.sub("une adresse", RE_COURRIEL.sub("une adresse e-mail", t)))


def _propre(v, maxi=1500):
    if v is None or isinstance(v, (bool, int, float)):
        return v
    if isinstance(v, dict):
        return {taire(str(k))[:120]: _propre(x, 300) for k, x in list(v.items())[:40]}
    if isinstance(v, (list, tuple, set)):
        return [_propre(x, 300) for x in list(v)[:40]]
    return taire(str(v))[:maxi]


# ---------- écrire ----------
def noter(sorte, quoi, **plus):
    """Une ligne de plus. Ne fait attendre personne, et ne lève jamais rien."""
    if _fil and not getattr(_rang, "ecrit", False):
        _file.put({"t": round(time.time(), 2), "sorte": sorte, "quoi": quoi, **{k: v for k, v in plus.items() if v not in (None, "", [], {}, ())}})


_vus = {}  # (sorte, même phrase) -> [depuis quand, combien]


def _laisser(x):
    """La même ligne, répétée sans fin, ne remplit pas le journal : au-delà de trente en dix minutes, on la compte."""
    k, t = (x["sorte"], re.sub(r"\d+", "#", str(x["quoi"]))[:120]), x["t"]
    e = _vus.get(k)
    if not e or t - e[0] > 600:
        trop = e[1] - TROP if e else 0
        _vus[k] = [t, 1]
        if len(_vus) > 4000:
            _vus.clear()
        if trop > 0:
            x["avant"] = trop  # et autant de fois juste avant
        return True
    e[1] += 1
    return e[1] <= TROP


def _tourner():
    for k in range(COMBIEN - 1, 0, -1):
        p = DOSSIER / ("journal.jsonl" if k == 1 else f"journal-{k - 1}.jsonl")
        if p.exists():
            p.replace(DOSSIER / f"journal-{k}.jsonl")


def fichiers():
    """Du plus récent au plus ancien."""
    return [p for p in (DOSSIER / "journal.jsonl", *(DOSSIER / f"journal-{k}.jsonl" for k in range(1, COMBIEN))) if p.exists()]


def _ecrire():
    _rang.ecrit, heure = True, int(time.time() // 3600)
    while True:
        l = []
        with contextlib.suppress(queue.Empty):
            l.append(_file.get(timeout=20))
            while len(l) < 800:
                l.append(_file.get_nowait())
        fin = None in l
        try:
            if fin or time.time() // 3600 != heure:
                heure = int(time.time() // 3600)
                l += _bilan()
            lignes = [json.dumps({**x, "quoi": _propre(x["quoi"], 400), **{k: _propre(v, 4000 if k == "trace" else 1500) for k, v in x.items() if k not in ("t", "sorte", "quoi")}}, ensure_ascii=False) + "\n" for x in l if x and _laisser(x)]
            if lignes:
                f = os.fdopen(os.open(DOSSIER / "journal.jsonl", os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600), "a", encoding="utf-8", errors="replace")
                with f:
                    f.writelines(lignes)
                    trop = f.tell() > TAILLE
                if trop:
                    _tourner()
        except Exception as e:  # le disque est plein, ou une ligne ne se laisse pas écrire : le journal s'en passe, Tomarr continue
            sys.stderr.write(f"journal : {type(e).__name__}\n")
        if fin:
            return
        _fin.wait(1)


class Pont(logging.Handler):
    """Ce que Tomarr écrivait déjà dans la console du conteneur arrive ici aussi, et y reste."""
    def emit(self, r):
        with contextlib.suppress(Exception):
            quoi = r.getMessage()
            if r.name.startswith("uvicorn") and (r.levelno < logging.WARNING or "ASGI application" in quoi) or "Premier compte" in quoi:  # déjà noté avec son adresse, ou un code qui ouvre la maison
                return
            noter("erreur" if r.levelno >= logging.WARNING else "note", quoi, grave=r.levelno >= logging.ERROR or None, trace=_trace(r.exc_info[1]) if r.exc_info and r.exc_info[1] else None)


def _trace(e):
    """La fin de la trace, là où ça s'est cassé."""
    return "".join(traceback.format_exception(e)[-9:])[-4000:]


# ---------- mesurer ----------
_reponses, _sites = collections.defaultdict(list), collections.defaultdict(list)
_pas = threading.Lock()


def _retenir(ou, cle, v):
    with _pas:
        l = ou[cle]
        l.append(v)
        if len(l) > 4000:
            del l[:2000]


def _bilan():
    """Une fois par heure : combien de réponses, combien de temps, et quels sites ont traîné."""
    with _pas:
        r, s = dict(_reponses), dict(_sites)
        _reponses.clear()
        _sites.clear()
    dire, l = lambda x: {"n": len(x), "moitie": round(sorted(x)[len(x) // 2]), "maxi": round(max(x))}, []
    if r:
        tout = sorted(x for v in r.values() for x in v)
        l.append({"t": round(time.time(), 2), "sorte": "note", "quoi": "L'heure passée, côté serveur", "reponses": len(tout), "moitie": round(tout[len(tout) // 2], 1), "neuf_sur_dix": round(tout[int(len(tout) * .9)], 1), "maxi": round(tout[-1]),
                  "les_plus_longues": {k: dire(v) for k, v in sorted(r.items(), key=lambda x: -sum(x[1]))[:12]}})
    if s:
        l.append({"t": round(time.time(), 2), "sorte": "note", "quoi": "L'heure passée, côté sites", "sites": {k: {**dire([x[0] for x in v]), "rates": sum(bool(x[1]) for x in v)} for k, v in sorted(s.items(), key=lambda x: -len(x[1]))[:30]}})
    return l


DITES = ("genre", "page", "seulement", "quoi", "g", "famille", "vite", "sorte")  # ce que l'on peut répéter d'une adresse
SUES = ("ident", "i", "livre", "n", "k", "page", "genre", "source", "site", "id")
RE_FIL = re.compile(r"^/api/(recherche|versions|essai|fouiller|livre/[^/]+/(fichier|son|identites|piece)|comparer|image|couverture)|^/(opds|liseuse|v)/")  # au fil de l'eau, ou lourd : seul le premier mot compte


def _nom(scope):
    """« GET /api/rayon/polar » : le chemin écrit dans le programme, et seulement les mots qui ne disent rien de personne."""
    route = getattr(scope.get("route"), "path", None)
    if not route:
        return f"{scope['method']} /"
    for k, v in (scope.get("path_params") or {}).items():
        if k in SUES and re.fullmatch(r"[\w.:-]{1,40}", str(v)):
            route = route.replace("{" + k + "}", str(v))
    plus = [x for x in scope.get("query_string", b"").decode("latin-1").split("&") if x.split("=")[0] in DITES and re.fullmatch(r"[\w=.,:-]{1,60}", x)]
    return f"{scope['method']} {route}" + ("?" + "&".join(plus) if plus else "")


# Une page se reconnaît à son nom. Son adresse reste écrite dans le détail de la ligne.
LIEUX = {**dict.fromkeys(("rayon", "parcourir", "catalogue", "catalogues"), "Liste de Découvrir"), **dict.fromkeys(("accueil", "quelire", "alire", "envies"), "Accueil"), **dict.fromkeys(("bibliotheque", "livres", "complet"), "Bibliothèque"),
         **dict.fromkeys(("image", "couverture", "photo", "logo", "portrait", "galerie", "v"), "Image"), **dict.fromkeys(("moi", "gouts", "compte", "lectures", "envie"), "Compte"), **dict.fromkeys(("liseuses", "liseuse", "opds", "envois"), "Liseuses"),
         **dict.fromkeys(("personnes", "invitations", "invitation", "inscription", "inscriptions", "oubli", "oublis"), "Personnes"), **dict.fromkeys(("listes", "etageres"), "Mes listes"), **dict.fromkeys(("auteur", "auteurs"), "Page d'un auteur"),
         **dict.fromkeys(("telechargements", "telecharger", "reprendre", "depots"), "Téléchargements"), **dict.fromkeys(("demandes", "souhaits", "veilles", "ronde"), "Demandes"), **dict.fromkeys(("versions", "essai"), "Recherche dans les sources"),
         "fiche": "Page d'un livre", "serie": "Page d'une série", "livre": "Livre de la bibliothèque", "autour": "Suggestions sous un livre", "recherche": "Recherche", "fouiller": "Recherche à la main", "calendrier": "Calendrier", "communaute": "Communauté", "comparer": "Comparaison",
         "apports": "Dépôt d'un livre", "etat": "Ouverture de Tomarr", "sources": "Sources", "reglages": "Réglages", "journal": "Journal", "lien": "Liens", "liens": "Liens", "grimmory": "Grimmory", "courriel": "E-mails"}


def _lieu(nom):
    return LIEUX.get(m[1] if (m := re.match(r"\w+ /(?:api/)?([\w-]+)", nom)) else "", nom)


class Chrono:
    """Mesure chaque réponse. Le navigateur apprend par l'en-tête `Server-Timing` la part du serveur ; le reste, c'est le réseau."""
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, recevoir, envoyer):
        if scope["type"] != "http":
            return await self.app(scope, recevoir, envoyer)
        debut, etat, premier, octets = time.perf_counter(), 0, None, 0

        async def rendre(m):
            nonlocal etat, premier, octets
            if m["type"] == "http.response.start":
                etat, premier = m["status"], (time.perf_counter() - debut) * 1000
                if scope["path"].startswith("/api/"):
                    m = {**m, "headers": [*m["headers"], (b"server-timing", b"tomarr;dur=%.1f" % premier)]}
            elif m["type"] == "http.response.body":
                octets += len(m.get("body") or b"")
            await envoyer(m)
        try:
            await self.app(scope, recevoir, rendre)
        except Exception as e:
            noter("erreur", f"{_lieu(_nom(scope))} : {type(e).__name__}", grave=True, dit=str(e)[:300], adresse=_nom(scope), trace=_trace(e))
            raise
        finally:
            fil = bool(RE_FIL.search(scope["path"]))
            ms, nom = premier if fil and premier is not None else (time.perf_counter() - debut) * 1000, _nom(scope)
            if not scope["path"].startswith("/sante"):
                _retenir(_reponses, re.sub(r"/\d+(?=/|$|\?)", "/#", nom), ms)
            if etat >= 500 or ms > (1500 if fil else 400):
                noter("erreur" if etat >= 500 else "lent", _lieu(nom), ms=round(ms), etat=etat, ko=round(octets / 1000) or None, adresse=nom)
            elif etat in (400, 403, 409, 413, 422) and scope["path"].startswith("/api/") and scope["path"] not in ("/api/connexion", "/api/motdepasse"):
                noter("note", f"{_lieu(nom)} : refusé ({etat})", ms=round(ms), adresse=nom)


LENTE = 6  # secondes : au-delà, la réponse d'un site est notée seule


@contextlib.contextmanager
def appel(hote):
    """Une question posée dehors : combien de temps, et ce qui a raté. « with appel(hote) as r: … ; r["etat"] = 200 »."""
    t, r = time.perf_counter(), {"etat": 0}
    try:
        yield r
    except Exception as e:
        juger(hote, time.perf_counter() - t, type(e).__name__)
        raise
    else:
        juger(hote, time.perf_counter() - t, str(r["etat"]) if r["etat"] >= 500 or r["etat"] in (403, 429) else "")


def juger(hote, s, rate=""):
    """Ce site vient de répondre en `s` secondes, ou de rater : c'est compté, et noté seul quand il a traîné ou raté."""
    hote = _machine(hote)
    _retenir(_sites, hote, (s * 1000, rate))
    if rate or s > LENTE:
        noter("site", f"{hote} : {'trop de questions' if rate == '429' else f'erreur {rate}' if rate.isdigit() else rate}" if rate else f"{hote} a mis {s:.0f} s", ms=round(s * 1000))


def _machine(hote):
    """Une machine de la maison porte le nom que l'admin lui a donné, pas son adresse."""
    if not RE_IP.fullmatch(hote) and "." in hote or not re.fullmatch(r"[\w.:-]+", hote):
        return hote
    with contextlib.suppress(Exception):
        for s in (*(base.lire("indexeurs") or ()), {"nom": "FlareSolverr", **(base.lire("flaresolverr") or {})}):
            if urlsplit(s.get("url") or "").hostname == hote:
                return s["nom"]
    return hote if hote.isalpha() else "une machine de la maison"


# ---------- quand le serveur se fige ----------
def _ou(f):
    """« fonds.py:120 feuilleter < main.py:44 rayon » : les nôtres, du plus proche au plus lointain."""
    l = []
    while f and len(l) < 6:
        if "/tomarr/" in f.f_code.co_filename:
            l.append(f"{Path(f.f_code.co_filename).name}:{f.f_lineno} {f.f_code.co_name}")
        f = f.f_back
    return " < ".join(l)


def _veiller(boucle):
    """Deux fois par seconde, la boucle principale doit répondre présent. Sinon, on note ce que chacun était en train de faire."""
    fil, moi = threading.main_thread().ident, threading.get_ident()
    while not _fin.wait(.5):
        la, t = threading.Event(), time.perf_counter()
        try:
            boucle.call_soon_threadsafe(la.set)
        except RuntimeError:
            return
        if la.wait(.3):
            continue
        piles = sys._current_frames()
        ou, autres = _ou(piles.get(fil)), [x for k, f in piles.items() if k not in (fil, moi) and (x := _ou(f)) and "carnet.py" not in x]
        la.wait(60)
        noter("lent", "Le serveur s'est figé", ms=round((time.perf_counter() - t) * 1000), ou=ou or "en attente", pendant=autres[:4])


def _base_lente(requete, s):
    r = re.sub(r"\s+", " ", requete).strip()
    noter("lent", "Lecture de la base" if r[:6].upper() in ("SELECT", "PRAGMA") else "Écriture dans la base", ms=round(s * 1000), requete=r[:160])


def ouvrir(boucle=None):
    """Commence le journal. Sans dossier où écrire, Tomarr s'en passe."""
    global _fil
    if _fil:
        return
    try:
        DOSSIER.mkdir(parents=True, exist_ok=True)
        DOSSIER.chmod(0o700)
    except OSError:
        return
    _fin.clear()
    _fil = threading.Thread(target=_ecrire, name="journal", daemon=True)
    _fil.start()
    pont = Pont(logging.INFO)
    for n in ("", "uvicorn.error"):
        if not any(isinstance(x, Pont) for x in logging.getLogger(n).handlers):
            logging.getLogger(n).addHandler(pont)
    base.temoin = _base_lente
    threading.excepthook = lambda a: noter("erreur", f"{getattr(a.thread, 'name', 'un fil')} : {a.exc_type.__name__}", grave=True, trace=_trace(a.exc_value)) if a.exc_value else None
    if boucle:
        threading.Thread(target=_veiller, args=(boucle,), name="veille", daemon=True).start()


def fermer():
    """Ce qui reste à écrire l'est avant de partir."""
    global _fil
    if _fil:
        f, _fil = _fil, None
        base.temoin = None
        _file.put(None)
        _fin.set()
        f.join(4)
