"""La première installation : ce que le serveur a préparé pour Tomarr, et les premiers pas de son propriétaire.

installer.sh démarre Grimmory, qBittorrent et Prowlarr à côté de Tomarr et lui donne leurs adresses et leurs clés par
l'environnement. Tomarr s'y relie une seule fois : ce que tu changes ensuite dans les réglages n'est jamais repris."""
import base64
import hashlib
import logging
import os
import secrets
import sys
import unicodedata
from pathlib import Path

import httpx
from fastapi import APIRouter, Body, Depends, HTTPException

from . import base, bibliotheque, grimmory
from .comptes import connecte

journal = logging.getLogger("tomarr")
routes = APIRouter()
porte = [Depends(connecte)]
GENRES = {"livre": "Livres", "bd": "BD", "manga": "Mangas", "webtoon": "Webtoons", "comic": "Comics", "audio": "Livres audio"}
ICONES = {"audio": "headphones", "comic": "zap", "bd": "panels-top-left", "webtoon": "smartphone", "manga": "book-open"}
RACINE = "/books"  # là où Grimmory voit les livres, dans compose.grimmory.yml


def _env(nom):
    return (os.environ.get(nom) or "").strip().rstrip("/")


def adresse_grimmory():
    return _env("TOMARR_GRIMMORY")


# ---------- se relier à ce qui a été installé avec lui ----------
def relier():
    """Une seule fois par application, et jamais par-dessus un réglage déjà fait."""
    fait = base.lire("prerelie", [])
    avant = list(fait)
    if (u := _env("TOMARR_QBITTORRENT")) and "qbittorrent" not in fait:
        if not (q := base.lire("qbit"))["url"]:
            base.ecrire("qbit", {**q, "url": u, "utilisateur": _env("TOMARR_QBITTORRENT_NOM") or "admin", "mdp": _env("TOMARR_QBITTORRENT_MDP")})
        fait.append("qbittorrent")
    if (d := _env("TOMARR_QBITTORRENT_DOSSIER")) and "dossier" not in fait:  # un qBittorrent déjà là : son dossier porte un autre nom chez Tomarr
        if not base.lire("chemins"):
            base.ecrire("chemins", [{"distant": d, "local": "/telechargements"}])
        fait.append("dossier")
    if (u := _env("TOMARR_PROWLARR")) and (cle := _env("TOMARR_PROWLARR_CLE")) and "prowlarr" not in fait:
        l = base.lire("indexeurs")
        if not any(s["type"] == "prowlarr" for s in l):
            base.ecrire("indexeurs", [*l, {"id": secrets.token_hex(4), "type": "prowlarr", "nom": "Prowlarr", "url": u, "cle": cle, "admin": "", "priorites": {}, "ignores": [], "coupee": False}])
        fait.append("prowlarr")
    if (u := _env("TOMARR_FLARESOLVERR")) and "flaresolverr" not in fait:
        if not base.lire("flaresolverr")["url"]:
            base.ecrire("flaresolverr", {"url": u})
        fait.append("flaresolverr")
    if fait != avant:
        base.ecrire("prerelie", fait)
        journal.info("relié à ce qui a été installé avec Tomarr : %s", ", ".join(x for x in fait if x not in avant))


# ---------- Grimmory, préparé d'ici ----------
def _etat_grimmory(url):
    """« neuf » : personne n'y a encore de compte. « occupe » : quelqu'un s'en sert déjà. « demarre » : il ne répond pas encore."""
    try:
        r = httpx.get(url + "/api/v1/setup/status", timeout=4)
        if r.status_code == 200:
            return "occupe" if r.json().get("data") else "neuf"
    except (httpx.HTTPError, httpx.InvalidURL, ValueError, AttributeError):
        pass
    return "demarre"


def _creer_bibliotheques(c):
    """Une bibliothèque pour chaque dossier dont le nom dit le genre. Rend les genres qui n'ont pas trouvé leur dossier."""
    la, servis = {b["nom"].lower() for b in c.bibliotheques()}, set()
    for chemin in sorted(c.appel("GET", "/path", params={"path": RACINE}) or []):
        nom = chemin.rstrip("/").rsplit("/", 1)[-1]
        g = grimmory._categorie(None, nom)
        if not g:
            continue
        servis.add(g)
        if nom.lower() not in la:
            c.appel("POST", "/libraries", patience=60, json={
                "name": nom, "icon": ICONES.get(g, "book"), "iconType": "LUCIDE", "paths": [{"path": chemin}], "watch": True, "allowedFormats": [], "formatPriority": [],
                "metadataSource": "EMBEDDED", "organizationMode": "AUTO_DETECT"})
    return [n for g, n in GENRES.items() if g not in servis]


def _preparer(nom, mdp):
    url = adresse_grimmory()
    if not url:
        raise HTTPException(400, "Grimmory n'a pas été installé avec Tomarr : relie-le avec son adresse.")
    nom = " ".join((nom or "").split())[:40]
    if len(nom) < 2:
        raise HTTPException(400, "Choisis un nom d'au moins deux lettres.")
    if not 8 <= len(mdp or "") or len(mdp.encode()) > 72:
        raise HTTPException(400, "Choisis un mot de passe de 8 à 72 caractères.")
    ou = _etat_grimmory(url)
    if ou == "demarre":
        raise HTTPException(503, "Grimmory n'a pas fini de démarrer, réessaie dans une minute.")
    if ou == "occupe":
        raise HTTPException(409, "Ce Grimmory a déjà un compte : relie-le avec ses identifiants.")
    boite = "".join(x for x in unicodedata.normalize("NFKD", nom).lower() if x.isascii() and x.isalnum()) or "admin"
    try:  # Grimmory exige une adresse e-mail, il n'y envoie rien
        r = httpx.post(url + "/api/v1/setup", timeout=60, json={"username": nom, "name": nom, "email": f"{boite}@exemple.fr", "password": mdp})
    except httpx.HTTPError:
        raise HTTPException(502, "Grimmory ne répond plus, réessaie dans une minute.")
    if r.status_code >= 300:
        raise HTTPException(502, "Grimmory a refusé de créer ce compte. Essaie un autre nom ou un autre mot de passe.")
    v = {**base.lire("grimmory"), "url": url, "utilisateur": nom, "mdp": mdp}
    try:
        with grimmory.Client(v) as c:
            c.oublier()
            c.moi()
            base.ecrire("grimmory", v)  # le compte existe : même si la suite échoue, Tomarr doit s'en souvenir
            manque = _creer_bibliotheques(c)
    except grimmory.Erreur as e:
        raise HTTPException(502, str(e))
    bibliotheque.rafraichir()
    grimmory.reveiller()
    return manque


# ---------- les premiers pas ----------
@routes.get("/api/premiers-pas", dependencies=porte)
def premiers_pas():
    """Où en est l'installation : de quoi savoir ce qu'il reste à faire."""
    url, relie = adresse_grimmory(), grimmory.actif()
    return {"grimmory": "relie" if relie else _etat_grimmory(url) if url else "absent", "adresse": url, "prepares": base.lire("prerelie", [])}


@routes.post("/api/premiers-pas/grimmory", dependencies=porte)
def preparer_grimmory(nom: str = Body(), mdp: str = Body()):
    """Crée le compte administrateur de Grimmory et ses bibliothèques, puis s'y relie."""
    return {"manque": _preparer(nom, mdp)}


@routes.post("/api/premiers-pas/fini", dependencies=porte)
def fini():
    base.ecrire("accueillir", False)
    return {"ok": True}


# ---------- ce qu'installer.sh demande ----------
def conf_qbittorrent(mdp):
    """De quoi démarrer qBittorrent avec un mot de passe connu. Lui ne garde que l'empreinte."""
    sel = secrets.token_bytes(16)
    b64 = lambda x: base64.b64encode(x).decode()
    empreinte = b64(hashlib.pbkdf2_hmac("sha512", mdp.encode(), sel, 100_000, 64))
    return "\n".join((
        "[LegalNotice]", "Accepted=true", "", "[BitTorrent]", r"Session\DefaultSavePath=/telechargements", r"Session\Port=6881", r"Session\DisableAutoTMMByDefault=false", "",
        "[Preferences]", r"General\Locale=" + ("en" if os.environ.get("TOMARR_LANGUE") == "en" else "fr"), r"WebUI\Port=8080", r"WebUI\Username=admin", rf'WebUI\Password_PBKDF2="@ByteArray({b64(sel)}:{empreinte})"', ""))


def principal(args):
    if args[:1] == ["qbittorrent"] and len(args) == 2:  # le dossier de configuration ; le mot de passe arrive par l'environnement
        f = Path(args[1]) / "qBittorrent" / "qBittorrent.conf"
        if not f.exists():
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(conf_qbittorrent(os.environ["QBITTORRENT_MDP"]))
            f.chmod(0o600)
        return 0
    print("usage : python -m tomarr.installation qbittorrent <dossier>", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(principal(sys.argv[1:]))
