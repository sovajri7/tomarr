"""Les liseuses de chacun, et ce qu'on leur envoie.

Quatre façons d'y arriver. « navigateur » : la liseuse ouvre /liseuse et montre un code. « appli » : KOReader, Moon+ Reader, Panels… par le
catalogue OPDS. « courriel » : l'adresse d'une Kindle. « kobo » : la synchronisation d'origine de la Kobo, tenue par Grimmory."""
import hashlib
import hmac
import logging
import re
import secrets
import shutil
import threading
import time
import unicodedata
from urllib.parse import unquote

from fastapi import APIRouter, Body, Depends, HTTPException, Request

from . import base, bibliotheque, comptes, courriel, grimmory, langue, lecture, lectures, livrel, livres, parcourir
from .comptes import connecte
from .texte import norm

journal = logging.getLogger("tomarr")
routes = APIRouter(dependencies=[Depends(connecte)])
SORTES = ("navigateur", "appli", "courriel", "kobo")
LETTRES = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"  # ni 0 ni O, ni 1 ni I : le code se recopie à la main
CODE, MAXI, GARDE, POIDS = 600, 12, 7 * 86400, 4_000_000_000
ATTENTE, PAR_JOUR, MAISON, LIBRE = 150, 60, 300, 5_000_000_000  # livres en préparation et e-mails par personne, e-mails pour toute la maison, place à laisser sur le disque
MIMES = {"epub": "application/epub+zip", "pdf": "application/pdf", "cbz": "application/vnd.comicbook+zip", "zip": "application/vnd.comicbook+zip", "cbr": "application/vnd.comicbook-rar", "rar": "application/vnd.comicbook-rar",
         "cb7": "application/x-cb7", "7z": "application/x-cb7", "cbt": "application/x-cbt", "mobi": "application/x-mobipocket-ebook", "azw3": "application/vnd.amazon.ebook", "azw": "application/vnd.amazon.ebook", "fb2": "application/x-fictionbook+xml"}
_codes, _secrets, _purge, _servis, _verrou, _reveil, _calcul = {}, {}, [0], {}, threading.Lock(), threading.Event(), threading.Lock()


# ---------- les livres qu'une liseuse sait lire ----------
def extension(f):
    return (f.get("chemin") or f.get("fichier") or "").rsplit(".", 1)[-1].lower()


def lisible(f):
    return f.get("type") != "AUDIOBOOK" and extension(f) in MIMES


def nom_de(f):
    """« One Piece - Tome 1 », tel que la liseuse l'affichera."""
    if f.get("numero") is not None and f.get("nom_serie"):
        return f"{f['nom_serie']} - {'Chapitre' if '- Chapitre ' in (f['titre'] or '') else 'Tome'} {f['numero']:g}"
    return f["titre"]


def nom_fichier(f, ext=None, suite=""):
    n = unicodedata.normalize("NFKD", nom_de(f) + (f" {suite}" if suite else "")).encode("ascii", "ignore").decode()
    return (re.sub(r"[^\w .,()-]+", " ", n).strip(" .")[:90] or f"livre {f['id']}") + "." + (ext or extension(f))


# ---------- reconnaître une liseuse ----------
def cle_lisible():
    """Cinq syllabes, faciles à taper sur un clavier lent, et cinquante bits de hasard."""
    s = [secrets.choice("bcdfgjklmnprstvz") + secrets.choice("aeiou") + secrets.choice("bcdfgjklmnprstvz") for _ in range(5)]
    return "-".join(s)


def propre(cle):
    return re.sub(r"[^a-z]", "", (cle or "").lower())[:60]


def par_jeton(jeton, sortes):
    """(personne, liseuse), ou rien. Le jeton n'est gardé que haché."""
    l = base.sql("SELECT l.id lid, l.nom lnom, l.sorte lsorte, l.leger lleger, l.vu lvu, u.* FROM liseuses l JOIN utilisateurs u ON u.id=l.utilisateur WHERE l.jeton=? AND u.actif=1", comptes._jeton(jeton)) if jeton else ()
    if not l or l[0]["lsorte"] not in sortes:
        return None
    x = dict(l[0])
    lis = {"id": x.pop("lid"), "nom": x.pop("lnom"), "sorte": x.pop("lsorte"), "leger": x.pop("lleger"), "vu": x.pop("lvu")}
    if lis["vu"] < time.time() - 300:
        base.executer("UPDATE liseuses SET vu=? WHERE id=?", time.time(), lis["id"])
    return comptes._personne(x), lis


# (ce que contient la signature de l'application, le nom à montrer)
APPLIS = (("koreader", "KOReader"), ("moon+", "Moon+ Reader"), ("moonreader", "Moon+ Reader"), ("librera", "Librera"), ("panels", "Panels"), ("mihon", "Mihon"), ("tachiyomi", "Tachiyomi"), ("readest", "Readest"), ("thorium", "Thorium"), ("kybook", "KyBook"), ("chunky", "Chunky"),
          ("yomu", "Yomu"), ("cantook", "Cantook"), ("aldiko", "Cantook"), ("fbreader", "FBReader"), ("readera", "ReadEra"), ("pocketbook", "PocketBook"), ("mapleread", "MapleRead"), ("cdisplay", "CDisplayEx"), ("kuro", "Kuro Reader"), ("calibre", "Calibre"))
RE_CLE = re.compile(r"[a-z]{3}(?:[\s-]*[a-z]{3}){4}", re.I)
_reconnus, _refuses, _grain, _tour = {}, {}, secrets.token_bytes(32), threading.Lock()


def nom_appli(req):
    s = re.sub(r"[^\x20-\x7e]", "", req.headers.get("user-agent") or "")[:300]
    if n := next((n for m, n in APPLIS if m in s.lower()), None):
        return n
    if m := re.match(r"([A-Za-z][\w%+ .-]{1,30})/\S+ CFNetwork", s):  # sur iPhone et iPad, une application dit son nom d'abord
        n = unquote(m[1]).strip()[:30]
        return n[:1].upper() + n[1:]
    return "Application iPhone" if re.search(r"iphone|ipad|\bios\b|darwin", s, re.I) else "Application Android" if re.search(r"android|okhttp|dalvik", s, re.I) else "Application"


def _appli(u, req):
    """L'application qui vient d'entrer avec le mot de passe du compte : elle prend place d'elle-même parmi les liseuses."""
    nom = nom_appli(req)
    marque = f"auto:{u['id']}:{norm(nom)}"  # pas une empreinte : aucun mot de passe ne peut y répondre
    with _tour:
        l = base.sql("SELECT * FROM liseuses WHERE jeton=?", marque)
        if not l and nom.startswith("Application "):  # venue avant que Tomarr sache dire pour quel appareil : c'est la même
            base.executer("UPDATE liseuses SET nom=?, jeton=? WHERE jeton=?", nom, marque, f"auto:{u['id']}:application")
            l = base.sql("SELECT * FROM liseuses WHERE jeton=?", marque)
        if not l:
            if base.sql("SELECT count(*) n FROM liseuses WHERE utilisateur=?", u["id"])[0]["n"] >= MAXI:
                return {"id": 0, "nom": nom, "sorte": "appli", "leger": 0, "vu": time.time()}
            base.executer("INSERT INTO liseuses(utilisateur,nom,sorte,jeton,adresse,cree) VALUES(?,?,?,?,?,?)", u["id"], nom, "appli", marque, "", time.time())
            l = base.sql("SELECT * FROM liseuses WHERE jeton=?", marque)
    if l[0]["vu"] < time.time() - 300:
        base.executer("UPDATE liseuses SET vu=? WHERE id=?", time.time(), l[0]["id"])
    return {k: l[0][k] for k in ("id", "nom", "sorte", "leger", "vu")}


def par_mot_de_passe(req, nom, mdp):
    """(personne, application), ou rien. Une application redonne le mot de passe à chaque image : une fois vérifié, il est reconnu une heure sans refaire le calcul."""
    t, d = time.time(), hmac.new(_grain, f"{nom}\0{mdp}".encode(errors="replace"), hashlib.sha256).digest()

    def connue():
        x = _reconnus.get(d)
        u = comptes.lire(x[0]) if x and x[2] > t else None
        return u if u and u["actif"] and u["hash"] == x[1] else None
    if not (u := connue()):
        if _refuses.get(d, 0) > t:  # le même mauvais mot de passe, répété toutes les secondes : un seul essai
            return None
        with _calcul:
            if not (u := connue()):
                if not comptes.par_nom(nom):  # « jean-paul », plus simple à taper que « Jean Paul »
                    nom = next((x["nom"] for x in comptes.toutes() if identifiant(x) == nom.strip().lower()), nom)
                try:
                    u = comptes.entrer(req, nom, mdp, "opds", 25)
                except HTTPException as e:
                    if e.status_code != 403:
                        raise
                    if len(_refuses) > 2000:
                        _refuses.clear()
                    _refuses[d] = t + 60
                    return None
                if len(_reconnus) > 500:
                    _reconnus.clear()
                _reconnus[d] = (u["id"], u["hash"], t + 3600)
    return u, _appli(u, req)


def attendre_code(req, secret):
    """Le code que montre la liseuse : (code, secret, jeton). Le jeton arrive quand quelqu'un l'a accepté dans Tomarr."""
    t = time.time()
    with _verrou:
        if _purge[0] < t - 5:
            _purge[0] = t
            for c in [c for c, x in _codes.items() if x["quand"] < t - CODE]:
                _secrets.pop(_codes.pop(c)["secret"], None)
        s = comptes._jeton(secret[:200]) if secret else None
        x = _codes.get(c := _secrets.get(s))
        if x and x["quand"] >= t - CODE:
            if x["jeton"]:
                del _codes[c], _secrets[s]
                return None, None, x["jeton"]
            return c, secret, None
        comptes.freiner(("liseuse " + comptes.adresse(req),), (20,))
        if len(_codes) >= 20_000:
            raise HTTPException(503, "Trop de liseuses attendent en même temps. Réessaie dans dix minutes.")
        c, secret = "".join(secrets.choice(LETTRES) for _ in range(6)), secrets.token_urlsafe(24)
        s = comptes._jeton(secret)
        _codes[c], _secrets[s] = {"quand": t, "secret": s, "jeton": None}, c
        return c, secret, None


# ---------- les liseuses d'une personne ----------
def _la_mienne(i):
    l = base.sql("SELECT * FROM liseuses WHERE id=? AND utilisateur=?", i, comptes.moi()["id"])
    if not l:
        raise HTTPException(404, "Cette liseuse n'est plus là.")
    return dict(l[0])


def _nom(nom, defaut):
    return " ".join(str(nom or "").split())[:40] or defaut


def _creer(u, nom, sorte, jeton="", adresse=""):
    if base.sql("SELECT count(*) n FROM liseuses WHERE utilisateur=?", u["id"])[0]["n"] >= MAXI:
        raise HTTPException(409, "Tu as déjà beaucoup de liseuses, retire celles qui ne servent plus.")
    return base.executer("INSERT INTO liseuses(utilisateur,nom,sorte,jeton,adresse,cree) VALUES(?,?,?,?,?,?)", u["id"], nom, sorte, comptes._jeton(jeton) if jeton else secrets.token_hex(16), adresse, time.time())


def _ici(req):
    """L'adresse que la liseuse doit ouvrir."""
    return (base.lire("adresse") or f"{req.headers.get('x-forwarded-proto') or req.url.scheme}://{req.headers.get('host', '')}").rstrip("/")


def _la_bas():
    g = base.lire("grimmory")
    return (g["lecture"] or g["url"]).rstrip("/")


def _titres(l):
    par = {f["id"]: nom_de(f) for f in bibliotheque.index().get("fiches") or []}
    return [{"id": x["id"], "livre": x["livre"], "titre": par.get(x["livre"], "Livre supprimé"), "etat": x["etat"], "message": x["message"], "quand": x["quand"], "pris": x["pris"]} for x in l]


@routes.get("/api/liseuses")
def les_liseuses(req: Request):
    u = comptes.moi()
    envois = base.sql("SELECT e.* FROM envois e JOIN liseuses l ON l.id=e.liseuse WHERE l.utilisateur=? ORDER BY e.id DESC LIMIT 200", u["id"])
    return {"liseuses": [{"id": l["id"], "nom": l["nom"], "sorte": l["sorte"], "adresse": l["adresse"], "leger": bool(l["leger"]), "vu": l["vu"], "auto": l["jeton"].startswith("auto:"), "envois": _titres([e for e in envois if e["liseuse"] == l["id"]][:12])}
                         for l in base.sql("SELECT * FROM liseuses WHERE utilisateur=? ORDER BY id", u["id"])],
            "ici": _ici(req), "nom": u["nom"], "courriel": {"pret": courriel.pret(), "de": courriel.reglages()["de"] if courriel.pret() else ""}, "grimmory": bool(grimmory.actif() and _la_bas())}


@routes.post("/api/liseuses")
def ajouter(req: Request, sorte: str = Body(), nom: str = Body(""), code: str = Body(""), adresse: str = Body("")):
    u = comptes.moi()
    if sorte == "navigateur":
        cles = (f"code {u['id']}",)
        comptes._freiner(cles, (15,))
        c, jeton = re.sub(r"[^A-Z0-9]", "", code.upper()), secrets.token_urlsafe(32)
        with _verrou:
            x = _codes.get(c)
            if not x or x["jeton"] or x["quand"] < time.time() - CODE:
                comptes._rater(cles)
                raise HTTPException(404, "Ce code n'est pas le bon, ou il a changé. Regarde de nouveau l'écran de ta liseuse.")
            i = _creer(u, _nom(nom, "Ma liseuse"), sorte, jeton)
            x["jeton"] = jeton
        return {"id": i}
    if sorte == "appli":
        cle = cle_lisible()
        return {"id": _creer(u, _nom(nom, "Mon application"), sorte, propre(cle)), "adresse": _ici(req) + "/opds", "nom": identifiant(u), "mdp": cle}
    if sorte == "courriel":
        a = adresse.strip()
        if not courriel.RE_ADRESSE.fullmatch(a):
            raise HTTPException(400, "Cette adresse e-mail n'est pas valable.")
        if not courriel.RE_LISEUSE.search(a) and u["niveau"] < comptes.MODERER:
            raise HTTPException(400, "Il faut l'adresse de la liseuse elle-même, qui finit par @kindle.com ou @pbsync.com.")
        if base.sql("SELECT 1 FROM liseuses WHERE utilisateur=? AND lower(adresse)=?", u["id"], a.lower()):
            raise HTTPException(409, "Cette adresse est déjà dans tes liseuses.")
        return {"id": _creer(u, _nom(nom, "Ma Kindle" if "kindle" in a.lower() else "Ma liseuse"), sorte, adresse=a)}
    if sorte == "kobo":
        k = _reglage_kobo(u)
        l = base.sql("SELECT id FROM liseuses WHERE utilisateur=? AND sorte='kobo'", u["id"])
        return {"id": l[0]["id"] if l else _creer(u, _nom(nom, "Ma Kobo"), sorte), "ligne": f"api_endpoint={_la_bas()}/api/kobo/{k}"}
    raise HTTPException(400, "liseuse inconnue")


@routes.get("/api/liseuses/{i}/kobo")
def revoir_kobo(i: int):
    """La ligne à écrire dans la Kobo, pour qui l'a perdue."""
    if _la_mienne(i)["sorte"] != "kobo":
        raise HTTPException(400, "liseuse inconnue")
    return {"ligne": f"api_endpoint={_la_bas()}/api/kobo/{_reglage_kobo(comptes.moi())}"}


@routes.post("/api/liseuses/{i}/cle")
def nouvelle_cle(req: Request, i: int):
    """Un nouveau mot de passe pour l'application ; l'ancien ne marche plus."""
    if _la_mienne(i)["sorte"] != "appli":
        raise HTTPException(400, "liseuse inconnue")
    cle = cle_lisible()
    base.executer("UPDATE liseuses SET jeton=? WHERE id=?", comptes._jeton(propre(cle)), i)
    return {"adresse": _ici(req) + "/opds", "nom": identifiant(comptes.moi()), "mdp": cle}


@routes.patch("/api/liseuses/{i}")
def renommer(i: int, nom: str | None = Body(None), leger: bool | None = Body(None)):
    l = _la_mienne(i)
    base.executer("UPDATE liseuses SET nom=?, leger=? WHERE id=?", _nom(nom, l["nom"]), int(l["leger"] if leger is None else leger), i)
    return {"ok": True}


@routes.delete("/api/liseuses/{i}")
def oublier(i: int):
    l = _la_mienne(i)
    if l["sorte"] == "kobo":
        livres._chez_grimmory(_couper_kobo, comptes.moi(), True)
    _effacer(i)
    return {"ok": True}


def _effacer(i):
    for e in base.sql("SELECT id FROM envois WHERE liseuse=?", i):
        _jeter(e["id"])
    base.executer("DELETE FROM envois WHERE liseuse=?", i)
    base.executer("DELETE FROM liseuses WHERE id=?", i)


def deconnecter(u):
    """Le mot de passe a changé : ce qui ouvrait la bibliothèque sans lui doit être relié de nouveau, avec d'autres clés. Une adresse d'e-mail n'ouvre rien, elle reste."""
    couper(u, True)
    for l in base.sql("SELECT id FROM liseuses WHERE utilisateur=? AND sorte<>'courriel'", u["id"]):
        _effacer(l["id"])


def couper(u, changer=False):
    """Ferme ce que Grimmory ouvre directement à ses liseuses, sans passer par Tomarr. `changer` : les clés d'avant n'ouvriront plus rien, même une fois l'accès rendu."""
    if not grimmory.actif():
        return
    for f in (_couper_kobo, _couper_koreader):
        try:
            f(u, changer)
        except grimmory.Erreur as e:
            journal.info("liseuses de %s : %s", u["id"], e)


def rouvrir(u):
    """Son accès est rendu : sa Kobo se synchronise de nouveau."""
    if base.sql("SELECT 1 FROM liseuses WHERE utilisateur=? AND sorte='kobo'", u["id"]):
        try:
            _reglage_kobo(u)
        except HTTPException as e:
            journal.info("liseuses de %s : %s", u["id"], e.detail)


def effacer(u):
    """La personne s'en va, ses liseuses aussi."""
    couper(u, True)
    for l in base.sql("SELECT id FROM liseuses WHERE utilisateur=?", u["id"]):
        _effacer(l["id"])


def identifiant(u):
    return re.sub(r"[^a-z0-9]+", "-", unicodedata.normalize("NFKD", u["nom"]).encode("ascii", "ignore").decode().lower()).strip("-") or "tomarr"


# ---------- ce que Grimmory sait faire tout seul ----------
def _permettre(u, droit):
    """Donne à ce compte Grimmory le droit de synchroniser, sans toucher à ses autres droits."""
    if not (grimmory.actif() and lectures.preparer(u["id"], True)):
        raise HTTPException(409, "Il faut d'abord que Tomarr soit relié à Grimmory.")
    u = comptes.lire(u["id"])
    with lectures.client(u) as c:
        moi = c.moi()
    if not (moi.get("permissions") or {}).get(droit):
        with grimmory.Client() as c:
            x = c.appel("GET", f"/users/{moi['id']}")
            c.appel("PUT", f"/users/{moi['id']}", json={"name": x.get("name"), "email": x.get("email"), "permissions": {**(x.get("permissions") or {}), droit: True}, "assignedLibraries": [b["id"] for b in x.get("assignedLibraries") or []]})
    return u


def _reglage_kobo(u):
    def f():
        with lectures.client(_permettre(u, "canSyncKobo")) as c:
            r = c.appel("GET", "/kobo-settings")
            if not r.get("syncEnabled"):
                r = c.appel("PUT", "/kobo-settings", json={**r, "syncEnabled": True})
            return r["token"]
    return livres._chez_grimmory(f)


def _etagere_kobo(c):
    return next((t["id"] for t in c.appel("GET", "/shelves") or [] if t.get("name") == "Kobo"), None)


RE_JAMAIS_SERVI = re.compile(r"not found|404|droit|403", re.I)


def _couper_kobo(u, changer=False):
    if not (c := lectures.client(u)):
        return
    with c:
        try:
            r = c.appel("GET", "/kobo-settings")
            if r.get("syncEnabled"):
                c.appel("PUT", "/kobo-settings", json={**r, "syncEnabled": False})
            if changer and r.get("token"):
                c.appel("PUT", "/kobo-settings/token")
        except grimmory.Erreur as e:
            if not RE_JAMAIS_SERVI.search(str(e)):
                raise


def _couper_koreader(u, changer=False):
    if not (c := lectures.client(u)):
        return
    with c:
        try:
            r = c.appel("GET", "/koreader-users/me")
            if r.get("syncEnabled"):
                c.appel("PATCH", "/koreader-users/me/sync", params={"enabled": "false"})
            if changer and r.get("username"):
                c.appel("PUT", "/koreader-users/me", json={"username": r["username"], "password": cle_lisible()})
        except grimmory.Erreur as e:
            if not RE_JAMAIS_SERVI.search(str(e)):
                raise


@routes.post("/api/liseuses/koreader")
def koreader():
    """De quoi régler « Progress sync » dans KOReader : la page où l'on en est suit alors partout, Tomarr compris."""
    u = comptes.moi()

    def f():
        v = _permettre(u, "canSyncKoReader")
        with lectures.client(v) as c:
            try:
                r = c.appel("GET", "/koreader-users/me")
            except grimmory.Erreur as e:
                if isinstance(e, grimmory.Refus) or not re.search(r"not found|404", str(e), re.I):
                    raise
                r = c.appel("PUT", "/koreader-users/me", json={"username": v["grim_nom"], "password": cle_lisible()})
            if not r.get("syncEnabled"):
                c.appel("PATCH", "/koreader-users/me/sync", params={"enabled": "true"})
            return {"adresse": _la_bas() + "/api/koreader", "nom": r["username"], "mdp": r.get("password") or ""}
    return livres._chez_grimmory(f)


# ---------- envoyer ----------
TROP = f"{PAR_JOUR} e-mails par jour, c'est le maximum. Le reste partira demain si tu recommences."


def _partis(u=None):
    """Les e-mails des dernières vingt-quatre heures. Tenus à part : effacer un envoi n'en rend pas."""
    return base.sql("SELECT count(*) n FROM courriels WHERE quand>?" + (" AND utilisateur=?" if u else ""), time.time() - 86400, *([u] if u else []))[0]["n"]


@routes.post("/api/liseuses/{i}/envoyer")
def envoyer(i: int, ids: list[int] = Body(embed=True)):
    l, u, r = _la_mienne(i), comptes.moi(), []
    if l["sorte"] == "courriel":
        if not courriel.pret():
            raise HTTPException(409, "L'envoi d'e-mails n'est pas encore réglé.")
        if _partis(u["id"]) >= PAR_JOUR:
            raise HTTPException(429, TROP)
    if base.sql("SELECT count(*) n FROM envois e JOIN liseuses l ON l.id=e.liseuse WHERE l.utilisateur=? AND e.etat IN ('attente','cours')", u["id"])[0]["n"] + min(len(ids), 60) > ATTENTE:
        raise HTTPException(429, "Beaucoup de livres se préparent déjà. Attends qu'ils soient prêts pour en envoyer d'autres.")
    par = {f["id"]: f for f in bibliotheque.index().get("fiches") or []}
    for n in list(dict.fromkeys(ids))[:60]:
        f = par.get(n) or livres._ouvrir(lecture.fiche, n)
        if not lisible(f):
            if len(ids) == 1:
                raise HTTPException(415, "Ce format ne se lit pas sur une liseuse.")
            continue
        chutes = base.sql("SELECT max(essais) n FROM envois WHERE livre=?", n)[0]["n"] or 0  # ce livre a déjà fait tomber Tomarr : on s'en souvient
        for e in base.sql("SELECT id FROM envois WHERE liseuse=? AND livre=?", i, n):
            _jeter(e["id"])
            base.executer("DELETE FROM envois WHERE id=?", e["id"])
        attendre = l["sorte"] in ("courriel", "kobo") or l["sorte"] == "navigateur" and l["leger"] and lecture.genre(f) == "page"
        r.append(base.executer("INSERT INTO envois(liseuse,livre,quand,etat,essais) VALUES(?,?,?,?,?)", i, n, time.time(), "attente" if attendre else "pret", chutes))
    _reveil.set()
    return {"envois": r}


@routes.get("/api/envois")
def suivre(ids: str = ""):
    l = [int(x) for x in ids.split(",")[:60] if x.isdigit()]
    return _titres(base.sql(f"SELECT e.* FROM envois e JOIN liseuses l ON l.id=e.liseuse WHERE l.utilisateur=? AND e.id IN ({','.join('?' * len(l))})", comptes.moi()["id"], *l)) if l else []


@routes.delete("/api/envois/{i}")
def reprendre(i: int):
    l = base.sql("SELECT e.livre, l.sorte FROM envois e JOIN liseuses l ON l.id=e.liseuse WHERE e.id=? AND l.utilisateur=?", i, comptes.moi()["id"])
    if l:
        if l[0]["sorte"] == "kobo" and (c := lectures.client(comptes.moi())):
            def f():
                with c:
                    if t := _etagere_kobo(c):
                        c.appel("POST", "/books/shelves", json={"bookIds": [l[0]["livre"]], "shelvesToAssign": [], "shelvesToUnassign": [t]})
            livres._chez_grimmory(f)
        _jeter(i)
        base.executer("DELETE FROM envois WHERE id=?", i)
    return {"ok": True}


# ---------- l'atelier : un livre à la fois, pour ne gêner personne ----------
def _dossier():
    d = base.CONFIG / "liseuses"
    d.mkdir(exist_ok=True)
    return d


def _jeter(i):
    for p in _dossier().glob(f"{int(i)}[-.]*"):
        p.unlink(missing_ok=True)


def fichier_pret(e):
    """Le fichier préparé pour cet envoi, s'il existe."""
    return next(iter(sorted(_dossier().glob(f"{int(e)}.*"))), None)


def _preparer(e):
    f = lecture.fiche(e["livre"])
    if e["sorte"] == "kobo":
        u = comptes.lire(e["utilisateur"])
        if extension(f) != "epub":
            with grimmory.Client() as c:
                k = (c.appel("GET", "/settings") or {}).get("koboSettings") or {}
            if lecture.genre(f) != "page" or not k.get("convertCbxToEpub"):
                raise livrel.Erreur("La Kobo ne prend les BD que si Grimmory les convertit : Réglages, Bibliothèque, « BD et mangas sur Kobo »." if lecture.genre(f) == "page" else "La synchronisation Kobo ne prend que les EPUB et les BD.")
            if (f.get("ko") or 0) / 1000 > (k.get("conversionLimitInMbForCbx") or 100):
                raise livrel.Erreur("Cette BD dépasse le poids que Grimmory accepte de convertir pour Kobo.")
        with lectures.client(u) as c:
            if not (t := _etagere_kobo(c)):
                raise livrel.Erreur("La synchronisation Kobo n'est plus active, ajoute de nouveau ta Kobo.")
            c.appel("POST", "/books/shelves", json={"bookIds": [e["livre"]], "shelvesToAssign": [t], "shelvesToUnassign": []}, patience=60)
        return "envoye"
    p, g, d = lecture.chemin(f), lecture.genre(f), _dossier()
    if shutil.disk_usage(d).free < LIBRE:
        raise livrel.Erreur("Il n'y a plus assez de place sur le serveur.")
    rtl, auteurs = parcourir.categorie(f) == "manga", f["auteurs"][:4]
    if e["sorte"] == "navigateur":
        livrel.en_cbz(f, d / f"{e['id']}.cbz")
        return "pret"
    u = comptes.lire(e["utilisateur"])
    if not courriel.RE_LISEUSE.search(e["adresse"]) and u["niveau"] < comptes.MODERER:
        raise livrel.Erreur("Cette adresse n'est pas celle d'une liseuse.")
    if _partis(u["id"]) >= PAR_JOUR or _partis() >= MAISON:
        raise livrel.Erreur(TROP)
    limite = courriel.limite()
    if g == "page" or g == "pdf" and p.stat().st_size > limite:
        l = livrel.en_epub(f, d / f"{e['id']}.epub", nom_de(f), auteurs, f.get("langue") or "fr", rtl, limite)
    elif p.stat().st_size > limite and extension(f) == "epub":
        l = livrel.maigrir(p, d / f"{e['id']}.epub", limite)
    elif p.stat().st_size > limite:
        raise livrel.Erreur("Ce livre est trop lourd pour un e-mail.")
    else:
        l = [(p, "")]
    try:
        for q, suite in l:
            n = nom_fichier(f, q.suffix[1:], suite)
            base.executer("INSERT INTO courriels(utilisateur,quand) VALUES(?,?)", u["id"], time.time())
            courriel.envoyer(e["adresse"], n, langue.tr("Envoyé depuis Tomarr.", langue.de(u)), q, n)
    finally:
        _jeter(e["id"])
    return "envoye"


def _menage():
    """Un fichier préparé ne sert que quelques jours."""
    total, t = 0, time.time()
    for p in sorted(_dossier().iterdir(), key=lambda p: -p.stat().st_mtime):
        s = p.stat()
        total += s.st_size
        if t - s.st_mtime > GARDE or total > POIDS:
            p.unlink(missing_ok=True)


def _un_livre():
    """Prépare le prochain livre qui attend. Faux s'il n'y en a pas."""
    l = base.sql("SELECT min(e.id) premier, e.*, l.sorte, l.adresse, l.utilisateur FROM envois e JOIN liseuses l ON l.id=e.liseuse JOIN utilisateurs u ON u.id=l.utilisateur WHERE e.etat='attente' AND u.actif=1 GROUP BY l.utilisateur")
    if not l:
        return False
    e, etat, mot = dict(min(l, key=lambda x: _servis.get(x["utilisateur"], 0))), "erreur", ""  # chacun son tour : une série entière ne fait pas attendre le livre d'un autre
    _servis[e["utilisateur"]] = time.monotonic()
    # compté avant d'essayer : un livre qui ferait tomber Tomarr n'est pas repris sans fin
    base.executer("UPDATE envois SET etat='cours', essais=essais+1 WHERE id=?", e["id"])
    try:
        if e["essais"] >= 2:
            raise livrel.Erreur("Ce livre n'a pas pu être préparé.")
        etat = _preparer(e)
    except (livrel.Erreur, courriel.Erreur, lecture.Erreur) as x:
        mot = str(x)
    except grimmory.Erreur as x:
        mot = str(x)[:1].upper() + str(x)[1:] + "."
    except Exception:
        journal.exception("liseuse : envoi %s", e["id"])
        mot = "Ce livre n'a pas pu être préparé."
    if etat == "erreur":
        _jeter(e["id"])
    base.executer("UPDATE envois SET etat=?, message=?, pris=?, essais=? WHERE id=?", etat, mot[:300], time.time() if etat == "envoye" else 0, 0 if e["essais"] < 2 else e["essais"], e["id"])
    return True


def atelier():
    base.executer("UPDATE envois SET etat='attente' WHERE etat='cours'")  # Tomarr a été arrêté au milieu
    while True:
        try:
            _menage()
            if not _un_livre():
                base.executer("DELETE FROM courriels WHERE quand<?", time.time() - 2 * 86400)
                _reveil.wait(3600)
                _reveil.clear()
        except Exception:
            journal.exception("atelier des liseuses")
            time.sleep(30)


def ouvrir_atelier():
    threading.Thread(target=atelier, daemon=True, name="liseuses").start()


# ---------- le compte qui envoie les e-mails : réservé à l'admin ----------
@routes.get("/api/courriel")
def voir_courriel():
    r = courriel.reglages()
    return {**r, "mdp": "••••••••" if r["mdp"] else ""}


@routes.put("/api/courriel")
def regler_courriel(hote: str = Body(""), port: int = Body(587), securite: str = Body("starttls"), utilisateur: str = Body(""), mdp: str = Body(""), de: str = Body(""), maxi: int = Body(25), essai: str = Body(""), ici: str = Body("")):
    a, hote, de = courriel.reglages(), hote.strip(), de.strip()
    if not hote:
        base.ecrire("courriel", base.DEFAUTS["courriel"])
        return {"ok": True}
    if not re.fullmatch(r"[A-Za-z0-9.-]{1,250}", hote) or not 0 < port < 65536 or securite not in ("starttls", "ssl", "aucune"):
        raise HTTPException(400, "Il faut le nom du serveur, comme smtp.exemple.fr, et son port.")
    if not courriel.RE_ADRESSE.fullmatch(de):
        raise HTTPException(400, "Il faut l'adresse e-mail qui envoie.")
    if mdp == "••••••••":
        if a["hote"] != hote:
            raise HTTPException(400, "Le serveur a changé : retape le mot de passe.")
        mdp = a["mdp"]
    r = {"hote": hote, "port": port, "securite": securite, "utilisateur": utilisateur.strip()[:200], "mdp": mdp[:500], "de": de, "maxi": max(5, min(50, maxi))}
    if essai.strip():
        try:
            courriel.envoyer(essai.strip(), "Tomarr", langue.tr("Les e-mails de Tomarr partent bien.", langue.de(comptes.moi())), r=r)
        except courriel.Erreur as e:
            raise HTTPException(400, str(e))
    base.ecrire("courriel", r)
    if not base.lire("adresse") and re.fullmatch(r"https?://[\w.:\[\]-]{1,200}", ici):  # l'adresse d'où l'admin règle Tomarr : celle des liens dans les e-mails, tant qu'il n'en donne pas une autre
        base.ecrire("adresse", ici)
    return {"ok": True}

