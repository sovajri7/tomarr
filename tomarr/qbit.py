"""qBittorrent : ajout, choix des fichiers et suivi."""
import asyncio
import re

import httpx

from . import base, carnet


class Erreur(Exception):
    pass


FINIS = {"uploading", "stalledUP", "pausedUP", "stoppedUP", "queuedUP", "forcedUP"}


class Client:
    def __init__(self, reglages=None):
        self.r = reglages or base.lire("qbit")
        if not self.r.get("url"):
            raise Erreur("qBittorrent n'est pas encore réglé")
        self.url = self.r["url"].rstrip("/")
        self.c = httpx.AsyncClient(timeout=30, headers={"Referer": self.url})

    async def __aenter__(self):
        try:
            r = await self.c.post(self.url + "/api/v2/auth/login",
                                  data={"username": self.r.get("utilisateur", ""), "password": self.r.get("mdp", "")})
        except (httpx.HTTPError, httpx.InvalidURL):
            await self.c.aclose()
            raise Erreur("qBittorrent est injoignable, vérifie l'adresse")
        if r.status_code >= 300 or r.text.strip() == "Fails.":
            await self.c.aclose()
            raise Erreur("qBittorrent bloque la connexion après trop d'essais" if r.status_code == 403 else "identifiants qBittorrent refusés")
        return self

    async def __aexit__(self, *a):
        await self.c.aclose()

    async def _appel(self, methode, chemin, accepter=(), **kw):
        try:
            with carnet.appel("qBittorrent") as mesure:
                r = await self.c.request(methode, self.url + "/api/v2" + chemin, **kw)
                mesure["etat"] = r.status_code
        except httpx.HTTPError:
            raise Erreur("qBittorrent ne répond plus")
        if r.status_code >= 400 and r.status_code not in accepter:
            raise Erreur(f"qBittorrent refuse l'opération (erreur {r.status_code})")
        return r

    async def version(self):
        return (await self._appel("GET", "/app/version")).text

    async def infos(self, *hashes):
        r = (await self._appel("GET", "/torrents/info", params={"hashes": "|".join(hashes)})).json()
        return {t["hash"]: t for t in r}

    async def fichiers(self, h):
        r = await self._appel("GET", "/torrents/files", accepter=(404,), params={"hash": h})
        return r.json() if r.status_code == 200 else []

    async def categories(self):
        return (await self._appel("GET", "/torrents/categories")).json()

    async def ajouter(self, contenu, indices=None):
        """Ajoute un torrent. S'il est déjà là, on ne fait qu'activer les fichiers demandés."""
        h = contenu["hash"]
        if "magnet" in contenu and re.search(r"[\s\x00-\x1f\x7f]", contenu["magnet"]):
            raise Erreur("ce lien magnet est illisible")
        if h in await self.infos(h):
            if indices is not None:
                await self.priorite(h, indices, 1)
                await self.demarrer(h)
            return False
        d = {"category": self.r.get("categorie") or "", "tags": "tomarr"}
        if d["category"]:
            d["autoTMM"] = "true"  # range dans le dossier de la catégorie
        partiel = indices is not None and len(indices) < len(contenu["fichiers"] or [])
        if partiel:
            d.update(stopped="true", paused="true")
        if "magnet" in contenu:
            r = await self._appel("POST", "/torrents/add", accepter=(409,), data={**d, "urls": contenu["magnet"]})
        else:
            r = await self._appel("POST", "/torrents/add", accepter=(409,), data=d,
                                  files={"torrents": ("tomarr.torrent", contenu["octets"], "application/x-bittorrent")})
        if r.text.strip() == "Fails.":
            raise Erreur("qBittorrent n'a pas accepté ce torrent")
        if partiel:
            tous = [f["index"] for f in contenu["fichiers"]]
            for _ in range(20):
                if len(await self.fichiers(h)) == len(tous):
                    break
                await asyncio.sleep(0.5)
            else:
                raise Erreur("qBittorrent n'a pas encore lu ce torrent, réessaie")
            await self.priorite(h, [i for i in tous if i not in set(indices)], 0)
            await self.demarrer(h)
        return True

    async def priorite(self, h, indices, p):
        if indices:
            await self._appel("POST", "/torrents/filePrio", data={"hash": h, "id": "|".join(map(str, indices)), "priority": p})

    async def rang(self, h, priorite):
        """Une demande urgente passe devant dans la file, une demande tranquille va au bout. Sans file d'attente, il n'y a rien à faire."""
        if priorite != 1:
            await self._appel("POST", "/torrents/topPrio" if priorite > 1 else "/torrents/bottomPrio", accepter=(404, 409), data={"hashes": h})

    async def retirer(self, h):
        """Retire un torrent et ses fichiers, seulement si c'est Tomarr qui l'avait ajouté."""
        t = (await self.infos(h)).get(h)
        if not t or "tomarr" not in [x.strip() for x in (t.get("tags") or "").split(",")]:
            return False
        await self._appel("POST", "/torrents/delete", data={"hashes": h, "deleteFiles": "true"})
        return True

    async def demarrer(self, h):
        r = await self._appel("POST", "/torrents/start", accepter=(404,), data={"hashes": h})
        if r.status_code == 404:  # qBittorrent 4
            await self._appel("POST", "/torrents/resume", data={"hashes": h})
