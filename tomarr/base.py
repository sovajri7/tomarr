"""Base SQLite : réglages, sessions, cache et téléchargements."""
import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import threading
import time
import zlib
from pathlib import Path

from .texte import FORMATS, RE_FACTICE

CONFIG = Path(os.environ.get("TOMARR_CONFIG", "/config"))
BOOKDROP = Path(os.environ.get("TOMARR_BOOKDROP", "/bookdrop"))
BIBLIOTHEQUE = Path(os.environ.get("TOMARR_BIBLIOTHEQUE", "/bibliotheque"))

_verrou = threading.RLock()
_cx = None
_lecteurs = threading.local()  # une connexion par fil pour lire : personne n'attend son tour
_versions, _reglages = {}, {}
temoin, LENTE = None, .25  # qui prévenir quand la base met plus d'un quart de seconde à répondre
RE_TABLE = re.compile(r"\b(?:INTO|UPDATE|FROM)\s+(\w+)")

DEFAUTS = {
    "indexeurs": [],
    "qbit": {"url": "", "utilisateur": "", "mdp": "", "categorie": "Livres"},
    "chemins": [],
    # « ranger » : le numéro de la bibliothèque Grimmory pour chaque genre ; vide, Tomarr choisit d'après son nom.
    "grimmory": {"url": "", "utilisateur": "", "mdp": "", "auto": True, "ranger": {}, "lecture": ""},
    # Ce que Tomarr a le droit de prendre tout seul pour une demande.
    "choix": {"auto": True, "langue": "fr-en", "sources_min": 2, "taille_max": 0, "taille_min": 0, "poids": "", "lots": "", "formats": FORMATS, "mots": [],
              "par": {}},  # « par » : pour un genre, seulement ce qui change
    "liens": [],  # ceux que l'admin met au menu de tout le monde
    "inscription": "accord",  # qui peut créer un compte : « ferme » (sur invitation), « accord » (l'admin dit oui), « ouvert »
    "adresse": "",  # celle que tes amis ouvrent, pour les liens d'invitation
    # Ce qui mérite de remplacer un livre déjà rangé, et si Tomarr peut le faire sans demander.
    # « langue » : « auto » celle de la recherche, une langue précise, ou rien pour ne jamais remplacer.
    "ameliorer": {"langue": "auto", "format": True, "mots": False, "auto": False},
    # Les attentes, en heures : tome introuvable, puis introuvable depuis un mois, série suivie, auteur suivi, meilleure version, torrent sans source, site en panne.
    "rythme": {"absent": 24, "vieux": 168, "serie": 48, "auteur": 168, "mieux": 336, "muet": 24, "panne": 3},
    "contenu": {"adulte": False},
    "courriel": {"hote": "", "port": 587, "securite": "starttls", "utilisateur": "", "mdp": "", "de": "", "maxi": 25},
    "confort": {"alleger": True, "couvertures": True, "ronde": True},
    "flaresolverr": {"url": ""},
    "moteur": 0,  # la dernière façon de chercher essayée sur les demandes introuvables
}
COLONNES = {
    "sessions": {"utilisateur": "INTEGER"},
    "utilisateurs": {"courriel": "TEXT NOT NULL DEFAULT ''"},
    "telechargements": {"detail": "TEXT NOT NULL DEFAULT '[]'", "demande": "INTEGER", "attendus": "TEXT NOT NULL DEFAULT '[]'", "signature": "TEXT NOT NULL DEFAULT ''",
                        "remplace": "TEXT NOT NULL DEFAULT '{}'", "bouge": "REAL NOT NULL DEFAULT 0", "muet": "INTEGER NOT NULL DEFAULT 0", "chutes": "INTEGER NOT NULL DEFAULT 0", "vide": "INTEGER NOT NULL DEFAULT 0"},
    "demandes": {"priorite": "INTEGER NOT NULL DEFAULT 1", "mieux": "REAL NOT NULL DEFAULT 0", "vus_mieux": "TEXT NOT NULL DEFAULT '[]'",
                 "refus": "TEXT NOT NULL DEFAULT '[]'", "langue": "TEXT NOT NULL DEFAULT ''", "par": "TEXT NOT NULL DEFAULT '[]'",
                 "muets": "TEXT NOT NULL DEFAULT '{}'", "faible": "TEXT NOT NULL DEFAULT '[]'"},
    "auteurs": {"par": "TEXT NOT NULL DEFAULT '[]'"},
    "fonds": {"texte": "TEXT NOT NULL DEFAULT ''"},
    "souhaits": {"cache": "INTEGER NOT NULL DEFAULT 0"},
    "veilles": {"sur": "INTEGER NOT NULL DEFAULT 1"},
}
SOMMAIRES = {"fonds_cle": "fonds(cle, genre)", "fonds_mots": "fonds(texte, genre, avis, date)",  # sans eux, chercher un titre relisait le fonds entier, résumés compris
             "cache_cle": "cache(cle, expire)", "cache_terme": "cache(expire, cle)"}  # savoir ce qui est gardé, et jusqu'à quand, sans relire ce qui l'est


def cx():
    global _cx
    if _cx is None:
        CONFIG.mkdir(parents=True, exist_ok=True)
        if not os.access(CONFIG, os.W_OK):
            raise PermissionError(f"Tomarr ne peut pas écrire dans son dossier {CONFIG}. Sur le serveur, donne ce dossier à l'utilisateur {os.getuid()} : chown -R {os.getuid()}:{os.getgid()} suivi du chemin du dossier. / Tomarr can't write to its folder: give it to user {os.getuid()}.")
        chemin = CONFIG / "tomarr.db"
        neuf = not chemin.exists()
        _cx = sqlite3.connect(chemin, check_same_thread=False, isolation_level=None)
        _cx.row_factory = sqlite3.Row
        if neuf:
            os.chmod(chemin, 0o600)
        _cx.executescript("""
            PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS reglages(cle TEXT PRIMARY KEY, valeur TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS sessions(jeton TEXT PRIMARY KEY, expire REAL NOT NULL);
            CREATE TABLE IF NOT EXISTS cache(cle TEXT PRIMARY KEY, valeur TEXT NOT NULL, expire REAL NOT NULL);
            DROP INDEX IF EXISTS cache_expire;
            CREATE TABLE IF NOT EXISTS telechargements(
                id INTEGER PRIMARY KEY AUTOINCREMENT, cree REAL NOT NULL, maj REAL NOT NULL,
                hash TEXT NOT NULL, etat TEXT NOT NULL, progres REAL NOT NULL DEFAULT 0,
                message TEXT NOT NULL DEFAULT '', oeuvre TEXT NOT NULL, version TEXT NOT NULL,
                fichiers TEXT, sortie TEXT NOT NULL DEFAULT '[]');
            CREATE TABLE IF NOT EXISTS demandes(
                id INTEGER PRIMARY KEY AUTOINCREMENT, cree REAL NOT NULL, maj REAL NOT NULL, oeuvre TEXT NOT NULL,
                tomes TEXT NOT NULL DEFAULT '[]', choix TEXT NOT NULL, voulus TEXT NOT NULL DEFAULT '[]', connu REAL NOT NULL DEFAULT 0,
                suivre INTEGER NOT NULL DEFAULT 0, pret INTEGER NOT NULL DEFAULT 0, fiche REAL NOT NULL DEFAULT 0, prochain REAL,
                essais INTEGER NOT NULL DEFAULT 0, message TEXT NOT NULL DEFAULT '', vus TEXT NOT NULL DEFAULT '[]', propose TEXT NOT NULL DEFAULT '[]');
            CREATE TABLE IF NOT EXISTS auteurs(
                id INTEGER PRIMARY KEY AUTOINCREMENT, cree REAL NOT NULL, nom TEXT NOT NULL, famille TEXT NOT NULL, ref TEXT,
                connus TEXT NOT NULL DEFAULT '[]', pret INTEGER NOT NULL DEFAULT 0, prochain REAL NOT NULL DEFAULT 0,
                nouveautes TEXT NOT NULL DEFAULT '[]', message TEXT NOT NULL DEFAULT '');
            CREATE TABLE IF NOT EXISTS depots(
                nom TEXT PRIMARY KEY, telechargement INTEGER NOT NULL, numero REAL, nature TEXT NOT NULL DEFAULT 'tome',
                cree REAL NOT NULL, maj REAL NOT NULL, etat TEXT NOT NULL, message TEXT NOT NULL DEFAULT '', essais INTEGER NOT NULL DEFAULT 0, livre INTEGER);
            CREATE TABLE IF NOT EXISTS sante(cle TEXT PRIMARY KEY, valeur TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS utilisateurs(
                id INTEGER PRIMARY KEY AUTOINCREMENT, cree REAL NOT NULL, nom TEXT NOT NULL, cle TEXT NOT NULL UNIQUE, sel TEXT NOT NULL, hash TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'utilisateur', actif INTEGER NOT NULL DEFAULT 1, direct INTEGER NOT NULL DEFAULT 0, adulte INTEGER NOT NULL DEFAULT 0,
                limite INTEGER NOT NULL DEFAULT 0, vu REAL NOT NULL DEFAULT 0, prefs TEXT NOT NULL DEFAULT '{}',
                grim_id INTEGER, grim_nom TEXT NOT NULL DEFAULT '', grim_mdp TEXT NOT NULL DEFAULT '', grim_cree INTEGER NOT NULL DEFAULT 0);
            CREATE TABLE IF NOT EXISTS inscriptions(
                id INTEGER PRIMARY KEY AUTOINCREMENT, cree REAL NOT NULL, nom TEXT NOT NULL, cle TEXT NOT NULL UNIQUE, sel TEXT NOT NULL, hash TEXT NOT NULL,
                courriel TEXT NOT NULL DEFAULT '', prefs TEXT NOT NULL DEFAULT '{}');
            CREATE TABLE IF NOT EXISTS invitations(
                jeton TEXT PRIMARY KEY, cree REAL NOT NULL, expire REAL NOT NULL, par INTEGER, role TEXT NOT NULL, direct INTEGER NOT NULL DEFAULT 0,
                adulte INTEGER NOT NULL DEFAULT 0, limite INTEGER NOT NULL DEFAULT 0, pour INTEGER);
            CREATE TABLE IF NOT EXISTS souhaits(
                id INTEGER PRIMARY KEY AUTOINCREMENT, cree REAL NOT NULL, maj REAL NOT NULL, utilisateur INTEGER NOT NULL, oeuvre TEXT NOT NULL, choix TEXT NOT NULL,
                numeros TEXT NOT NULL DEFAULT '[]', suivre INTEGER NOT NULL DEFAULT 0, etat TEXT NOT NULL DEFAULT 'attente', mot TEXT NOT NULL DEFAULT '',
                demande INTEGER, par INTEGER, vu TEXT NOT NULL DEFAULT '');
            CREATE TABLE IF NOT EXISTS lectures(
                utilisateur INTEGER NOT NULL, livre INTEGER NOT NULL, position TEXT NOT NULL, part REAL NOT NULL, quand REAL NOT NULL, envoye INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY(utilisateur, livre));
            CREATE TABLE IF NOT EXISTS envies(
                utilisateur INTEGER NOT NULL, cle TEXT NOT NULL, aime REAL NOT NULL DEFAULT 0, liste REAL NOT NULL DEFAULT 0, oeuvre TEXT NOT NULL,
                PRIMARY KEY(utilisateur, cle));
            CREATE TABLE IF NOT EXISTS listes(
                id INTEGER PRIMARY KEY AUTOINCREMENT, utilisateur INTEGER NOT NULL, nom TEXT NOT NULL, mot TEXT NOT NULL DEFAULT '', public INTEGER NOT NULL DEFAULT 0,
                cree REAL NOT NULL, modifie REAL NOT NULL, oeuvres TEXT NOT NULL DEFAULT '[]');
            CREATE TABLE IF NOT EXISTS liseuses(
                id INTEGER PRIMARY KEY AUTOINCREMENT, utilisateur INTEGER NOT NULL, nom TEXT NOT NULL, sorte TEXT NOT NULL, jeton TEXT NOT NULL UNIQUE,
                adresse TEXT NOT NULL DEFAULT '', leger INTEGER NOT NULL DEFAULT 1, cree REAL NOT NULL, vu REAL NOT NULL DEFAULT 0);
            CREATE TABLE IF NOT EXISTS courriels(utilisateur INTEGER NOT NULL, quand REAL NOT NULL);
            CREATE TABLE IF NOT EXISTS envois(
                id INTEGER PRIMARY KEY AUTOINCREMENT, liseuse INTEGER NOT NULL, livre INTEGER NOT NULL, quand REAL NOT NULL, etat TEXT NOT NULL,
                message TEXT NOT NULL DEFAULT '', essais INTEGER NOT NULL DEFAULT 0, pris REAL NOT NULL DEFAULT 0);
            CREATE TABLE IF NOT EXISTS colis(
                telechargement INTEGER NOT NULL, rang INTEGER NOT NULL, nom TEXT NOT NULL, piece TEXT NOT NULL, fait INTEGER NOT NULL DEFAULT 0, essais INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY(telechargement, rang));
            CREATE TABLE IF NOT EXISTS veilles(
                id INTEGER PRIMARY KEY AUTOINCREMENT, cree REAL NOT NULL, url TEXT NOT NULL UNIQUE, nom TEXT NOT NULL, oeuvre TEXT NOT NULL, vus TEXT NOT NULL DEFAULT '[]',
                prochain REAL NOT NULL, vu REAL NOT NULL DEFAULT 0, message TEXT NOT NULL DEFAULT '');
            CREATE TABLE IF NOT EXISTS formes(cle TEXT PRIMARY KEY, forme REAL NOT NULL) WITHOUT ROWID;
            CREATE TABLE IF NOT EXISTS soins(cle TEXT PRIMARY KEY, version TEXT NOT NULL DEFAULT '', quand REAL NOT NULL, dit TEXT NOT NULL DEFAULT '');
            CREATE TABLE IF NOT EXISTS fonds(
                id TEXT PRIMARY KEY, genre TEXT NOT NULL, rayon TEXT NOT NULL, cle TEXT NOT NULL, numero REAL, avis INTEGER NOT NULL, date TEXT NOT NULL,
                themes TEXT NOT NULL, oeuvre TEXT NOT NULL, vu REAL NOT NULL);
        """)
        neuves = set()
        for table, colonnes in COLONNES.items():
            la = {l["name"] for l in _cx.execute(f"PRAGMA table_info({table})")}
            for nom, genre in colonnes.items():
                if nom not in la:
                    _cx.execute(f"ALTER TABLE {table} ADD COLUMN {nom} {genre}")
                    neuves.add((table, nom))
        for nom, quoi in SOMMAIRES.items():
            _cx.execute(f"CREATE INDEX IF NOT EXISTS {nom} ON {quoi}")
        if ("demandes", "par") in neuves:
            _qui_a_demande(_cx)
    return _cx


def _qui_a_demande(c):
    """Les demandes d'avant la version 33 n'avaient pas toujours de nom. Il se retrouve par le souhait accepté, ou parce qu'il n'y avait alors qu'un seul compte. Sinon, rien n'est inventé."""
    par = {}
    for l in c.execute("SELECT demande, utilisateur FROM souhaits WHERE demande IS NOT NULL GROUP BY demande, utilisateur ORDER BY min(id)"):
        par.setdefault(l["demande"], []).append(l["utilisateur"])
    gens, dernier = c.execute("SELECT id, cree FROM utilisateurs ORDER BY id").fetchall(), c.execute("SELECT seq FROM sqlite_sequence WHERE name='utilisateurs'").fetchone()
    if gens and dernier and dernier["seq"] == len(gens):  # aucun compte n'a été supprimé depuis
        for l in c.execute("SELECT id, cree FROM demandes").fetchall():
            if sum(g["cree"] <= l["cree"] for g in gens) < 2:
                par.setdefault(l["id"], [gens[0]["id"]])
    c.executemany("UPDATE demandes SET par=? WHERE id=?", [(json.dumps(v), k) for k, v in par.items()])


def sans_factices():
    """Les fausses couvertures d'Apple, notées avant que Tomarr sache les reconnaître, laissent la place aux vraies."""
    n, motif = 0, re.compile(r'"https://[^"\s]*' + RE_FACTICE.pattern + r'[^"]*"')
    for table, colonnes in {"cache": ("valeur",), "demandes": ("oeuvre", "tomes"), "telechargements": ("oeuvre",), "envies": ("oeuvre",), "souhaits": ("oeuvre",)}.items():
        for c in colonnes:
            for l in sql(f"SELECT rowid k, {c} v FROM {table} WHERE {c} LIKE '%/coverArt.%' OR {c} LIKE '%/default_2x.%'"):
                if (v := motif.sub("null", l["v"])) != l["v"]:
                    executer(f"UPDATE {table} SET {c}=? WHERE rowid=?", v, l["k"])
                    n += 1
    return n


def sceau(texte):
    """La signature d'un texte par cette maison. Sa clé est tirée une fois, et ne se montre jamais."""
    if not (k := lire("cle_images")):
        with _verrou:
            if not (k := lire("cle_images")):
                ecrire("cle_images", k := secrets.token_hex(24))
    return hmac.new(k.encode(), texte.encode(errors="replace"), hashlib.sha256).hexdigest()[:32]


def ensemble():
    """« with base.ensemble() » : lire puis écrire sans que personne ne passe entre les deux."""
    return _verrou


def _lecteur():
    if getattr(_lecteurs, "de", None) is not _cx or _cx is None:
        with _verrou:
            cx()
        _lecteurs.cx = sqlite3.connect(CONFIG / "tomarr.db", isolation_level=None, timeout=20)
        _lecteurs.cx.row_factory = sqlite3.Row
        _lecteurs.cx.execute("PRAGMA query_only=1")
        _lecteurs.de = _cx
    return _lecteurs.cx


def sql(requete, *args):
    t = time.perf_counter()
    if requete.startswith("SELECT"):
        r = _lecteur().execute(requete, args).fetchall()
    else:
        with _verrou:
            r = cx().execute(requete, args).fetchall()
    if temoin and (d := time.perf_counter() - t) > LENTE:
        temoin(requete, d)
    return r


def executer(requete, *args):
    debut = time.perf_counter()
    with _verrou:
        r = cx().execute(requete, args).lastrowid
        if temoin and (d := time.perf_counter() - debut) > LENTE:
            temoin(requete, d)
        t = RE_TABLE.search(requete)[1]
        if t == "reglages":
            _reglages.clear()
        elif t == "cache" and ("complet" in requete or args and str(args[0]).startswith("complet ")):
            t = "complet"  # ce que l'on sait de tes séries ; le reste du cache change sans arrêt et n'intéresse personne
        _versions[t] = _versions.get(t, 0) + 1
        return r


def version(*tables):
    """Change dès qu'une de ces tables change : de quoi garder un calcul tant qu'il est juste."""
    return tuple(_versions.get(t, 0) for t in tables)


def copie(v):
    """Une copie où chacun écrit sans toucher à celle des autres."""
    return {k: copie(x) for k, x in v.items()} if type(v) is dict else [copie(x) for x in v] if type(v) in (list, tuple) else v


def _reglage(cle):
    """(sa valeur complétée, celle d'origine, s'il est écrit) : décodé une seule fois, jusqu'au prochain changement."""
    x, origine = _reglages.get(cle), DEFAUTS.get(cle)
    if x is None or x[1] is not origine:
        with _verrou:
            l = sql("SELECT valeur FROM reglages WHERE cle=?", cle)
            d, v = copie(origine), json.loads(l[0]["valeur"]) if l else None
            x = _reglages[cle] = (d if not l else {**d, **v} if isinstance(d, dict) and isinstance(v, dict) else v, origine, bool(l))
    return x


def partage(cle):
    """Un réglage à lire seulement : le même objet pour tous, tant qu'il ne change pas."""
    return _reglage(cle)[0]


def lire(cle, defaut=None):
    v, _, ecrit = _reglage(cle)
    if cle in DEFAUTS or ecrit and not (isinstance(defaut, dict) and isinstance(v, dict)):
        return copie(v)
    return {**copie(defaut), **copie(v)} if ecrit else copie(defaut)


def ecrire(cle, valeur):
    executer("INSERT INTO reglages VALUES(?,?) ON CONFLICT(cle) DO UPDATE SET valeur=excluded.valeur",
             cle, json.dumps(valeur, ensure_ascii=False))


GARDE = 21 * 86400  # une réponse de catalogue sert encore trois semaines après son terme, si le catalogue ne répond plus


def _serrer(t):
    """Une longue réponse de catalogue se garde comprimée : elle prend huit fois moins de place."""
    return zlib.compress(t.encode("utf-8", "surrogatepass")) if len(t) > 2000 else t


def _rouvrir(v):
    return json.loads(zlib.decompress(v) if isinstance(v, bytes) else v)


def cache_lire(cle, perime=False):
    l = sql("SELECT valeur FROM cache WHERE cle=? AND expire>?", cle, 0 if perime else time.time())
    return _rouvrir(l[0]["valeur"]) if l else None


def cache_tout(famille, perime=False):
    """[(clé, valeur)] de tout ce que le cache garde sous ce mot."""
    return [(l["cle"], _rouvrir(l["valeur"])) for l in sql("SELECT cle, valeur FROM cache WHERE cle>=? AND cle<? AND expire>?", famille + " ", famille + "!", 0 if perime else time.time())]


def cache_serrer():
    """Comprime ce qui était gardé tel quel, puis rend la place au disque."""
    with _verrou:
        cles = [l["cle"] for l in sql("SELECT cle FROM cache WHERE typeof(valeur)='text'")]
        for k in range(0, len(cles), 200):
            cx().execute("BEGIN")
            for c in cles[k:k + 200]:
                v = cx().execute("SELECT valeur FROM cache WHERE cle=?", (c,)).fetchone()["valeur"]
                if len(v) > 2000:
                    cx().execute("UPDATE cache SET valeur=? WHERE cle=?", (_serrer(v), c))
            cx().execute("COMMIT")
        cx().execute("VACUUM")


_menage = [0]


def cache_ecrire(cle, valeur, duree):
    if time.time() - _menage[0] > 600:  # sans l'index, chaque ménage relisait toute la base
        _menage[0] = time.time()
        executer("DELETE FROM cache WHERE rowid IN (SELECT rowid FROM cache WHERE expire<? AND (expire<? OR NOT (cle LIKE 'GET http%' OR cle LIKE 'POST http%' OR cle LIKE 'bnf %')))", time.time(), time.time() - GARDE)
    executer("INSERT INTO cache VALUES(?,?,?) ON CONFLICT(cle) DO UPDATE SET valeur=excluded.valeur, expire=excluded.expire",
             cle, _serrer(json.dumps(valeur, ensure_ascii=False)), time.time() + duree)
