"""Ajouter, régler et retirer les sites de Jackett ou de Prowlarr sans quitter Tomarr."""
import html
import re
import time

import httpx

from . import indexeurs

MASQUE = "••••••••"
Erreur = indexeurs.Erreur
_sessions = {}  # source -> (quand, client) : la connexion d'administration de Jackett
_catalogues = {}
NOMS = {"sitelink": "Adresse du site", "baseurl": "Adresse du site", "username": "Identifiant", "email": "E-mail", "password": "Mot de passe", "apikey": "Clé API", "key": "Clé",
        "cookie": "Cookie", "cookieheader": "Cookie", "passkey": "Passkey", "rsskey": "Clé RSS", "pin": "Code PIN", "2facode": "Code à deux facteurs", "useragent": "User-Agent",
        "apiurl": "Adresse de l'API", "category": "Catégorie", "filter": "Filtre", "freeleech": "Freeleech seulement"}
AVANCES = re.compile(r"^(tags|improve|removefirst|replace|prefermagnet|sort|order|stripcyr|basesettings|torrentbasesettings|multilang|vostfr)", re.I)
SECRETS = re.compile(r"pass|key|cookie|token|secret|pin|2fa|user|mail|rss", re.I)


def _sans_balises(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def _nom(cle, libelle):
    return NOMS.get(re.sub(r"[^a-z0-9]", "", (cle or "").split(".")[-1].lower()), libelle or cle)


def _ident(i):
    if not re.fullmatch(r"[\w.\- ]{1,80}", str(i)):
        raise Erreur("site inconnu")
    return str(i)


# ---------- Jackett ----------
async def _jackett(src, neuve=False):
    cle = (src["id"], src["url"], src.get("admin"))
    if not neuve and cle in _sessions and _sessions[cle][0] > time.time() - 600:
        return _sessions[cle][1]
    c = httpx.AsyncClient(base_url=src["url"], timeout=httpx.Timeout(75, connect=8))
    try:
        await c.get("/UI/Login")
        await c.get("/UI/Dashboard", follow_redirects=True)  # sans mot de passe, Jackett ouvre tout seul
        if src.get("admin"):
            await c.post("/UI/Dashboard", data={"password": src["admin"]})
        r = await c.get("/api/v2.0/server/config")
    except (httpx.HTTPError, httpx.InvalidURL):
        await c.aclose()
        raise Erreur("Jackett est injoignable, vérifie l'adresse")
    if r.status_code != 200:
        await c.aclose()
        raise Erreur("mot de passe de Jackett refusé" if src.get("admin") else "Jackett demande son mot de passe d'administration")
    if cle in _sessions:
        await _sessions.pop(cle)[1].aclose()
    _sessions[cle] = (time.time(), c)
    return c


async def _appel(src, methode, chemin, **kw):
    if src["type"] == "jackett":
        for essai in (False, True):
            c = await _jackett(src, essai)
            try:
                r = await c.request(methode, "/api/v2.0" + chemin, **kw)
            except httpx.TimeoutException:
                raise Erreur("le site ne répond pas à temps")
            except httpx.HTTPError:
                raise Erreur("Jackett ne répond plus")
            if r.status_code != 302:
                break
    else:
        try:
            r = await indexeurs.client().request(methode, src["url"] + "/api/v1" + chemin, headers={"X-Api-Key": src["cle"]}, timeout=75, **kw)
        except httpx.TimeoutException:
            raise Erreur("le site ne répond pas à temps")
        except (httpx.HTTPError, httpx.InvalidURL):
            raise Erreur("Prowlarr est injoignable, vérifie l'adresse")
    if r.status_code == 401:
        raise Erreur("clé API refusée")
    if r.status_code >= 400:
        try:
            j = r.json()
            t = " ".join(x.get("errorMessage") or "" for x in j) if isinstance(j, list) else j.get("error") or j.get("message") or ""
        except (ValueError, AttributeError):
            t = ""
        t = re.sub(r"^.*?Exception \([^)]*\):\s*", "", _sans_balises(t))
        raise Erreur(indexeurs.expliquer(t)[:300] or f"erreur {r.status_code}")
    return r


def _resume(i, prowlarr):
    cats = [str(c.get("id") or c.get("ID")) for c in ((i.get("capabilities") or {}).get("categories") if prowlarr else i.get("caps")) or []]
    adresses = i.get("indexerUrls") if prowlarr else [i.get("site_link"), *(i.get("alternativesitelinks") or [])]
    return {"id": str(i["id"]) if prowlarr and i.get("id") else i.get("definitionName") if prowlarr else i["id"], "nom": i["name"], "description": i.get("description") or "",
            "langue": i.get("language") or "", "acces": {"semi-private": "semiprivate", "semiPrivate": "semiprivate"}.get(i.get("privacy" if prowlarr else "type"), i.get("privacy" if prowlarr else "type")),
            "livres": any(c.startswith("7") and len(c) == 4 for c in cats), "adresses": list(dict.fromkeys(a for a in adresses or [] if a))}


async def catalogue(src):
    """Tous les sites que l'on peut encore ajouter."""
    k = (src["id"], src["url"])
    if k not in _catalogues or _catalogues[k][0] < time.time() - 6 * 3600:
        if src["type"] == "jackett":
            l = [i for i in (await _appel(src, "GET", "/indexers", params={"configured": "false"})).json() if not i.get("configured")]
        else:
            l = [i for i in (await _appel(src, "GET", "/indexer/schema")).json() if i.get("protocol") == "torrent"]
        _catalogues[k] = (time.time(), l)
    return sorted((_resume(i, src["type"] == "prowlarr") for i in _catalogues[k][1]), key=lambda i: (not i["langue"].startswith("fr"), not i["livres"], i["nom"].lower()))


def _options(o):
    if isinstance(o, dict):
        return [{"v": k, "n": n} for k, n in o.items()]
    return [{"v": x.get("value"), "n": x.get("name")} for x in o or []]


async def _brute(src, ident, ajout):
    """La fiche complète d'un site, telle que Jackett ou Prowlarr la garde."""
    if src["type"] == "jackett":
        return (await _appel(src, "GET", f"/indexers/{_ident(ident)}/config")).json()
    if ajout:
        await catalogue(src)
        d = next((i for i in _catalogues[(src["id"], src["url"])][1] if i.get("definitionName") == ident), None)
        if not d:
            raise Erreur("site inconnu")
        p = (await _appel(src, "GET", "/appprofile")).json()
        return {**d, "enable": True, "priority": 25, "appProfileId": p[0]["id"] if p else 1}
    return (await _appel(src, "GET", f"/indexer/{_ident(ident)}")).json()


async def champs(src, ident, ajout=False):
    """Les réglages d'un site, prêts à afficher. Les secrets ne sortent jamais."""
    b, r = await _brute(src, ident, ajout), []
    if src["type"] == "jackett":
        adresses = []
        if any(c["id"] == "sitelink" for c in b):
            tous = (await _appel(src, "GET", "/indexers", params={"configured": "false" if ajout else "true"})).json()
            adresses = next((_resume(i, False)["adresses"] for i in tous if i["id"] == ident), [])
        for c in b:
            t, v = c.get("type"), c.get("value")
            if t in ("hiddendata", "displayimage", "recaptcha") or c["id"] == "tags":
                continue
            if t == "displayinfo":
                if len(_sans_balises(v)) > 3:
                    r.append({"id": c["id"], "nom": "", "type": "info", "valeur": _sans_balises(v), "avance": False})
                continue
            genre = {"inputbool": "case", "inputselect": "liste", "password": "secret"}.get(t, "texte")
            if genre == "texte" and SECRETS.search(c["id"]):
                genre = "secret"
            r.append({"id": c["id"], "nom": _nom(c["id"], c.get("name")), "type": genre, "valeur": (MASQUE if v else "") if genre == "secret" else v,
                      "options": _options(c.get("options")), "adresses": adresses if c["id"] == "sitelink" else [], "avance": bool(AVANCES.match(c["id"]))})
    else:
        for c in b.get("fields") or []:
            if c.get("hidden") == "hidden" or c["name"] == "definitionFile":
                continue
            v, t = c.get("value"), c.get("type")
            if t == "info":
                r.append({"id": c["name"], "nom": "", "type": "info", "valeur": _sans_balises(v or c.get("helpText")), "avance": False})
                continue
            url = c["name"] == "baseUrl"
            genre = "case" if t == "checkbox" else "liste" if t == "select" and not url else "secret" if t == "password" or c.get("privacy") not in (None, "normal") or SECRETS.search(c["name"].split(".")[-1]) else "texte"
            r.append({"id": c["name"], "nom": _nom(c["name"], c.get("label")), "type": genre,
                      "valeur": (MASQUE if v else "") if genre == "secret" else (v or (b.get("indexerUrls") or [""])[0]) if url else v,
                      "options": _options(c.get("selectOptions")), "adresses": b.get("indexerUrls") or [] if url else [], "avance": bool(c.get("advanced")) or bool(AVANCES.match(c["name"]))})
    return r


async def regler(src, ident, valeurs, ajout=False):
    """Enregistre un site. Jackett et Prowlarr vérifient les identifiants avant d'accepter."""
    b = await _brute(src, ident, ajout)
    liste, cle = (b, "id") if src["type"] == "jackett" else (b.get("fields") or [], "name")
    for c in liste:
        if c[cle] in valeurs and valeurs[c[cle]] != MASQUE:
            v = valeurs[c[cle]]
            c["value"] = v if isinstance(v, (bool, int, float)) or v is None else str(v)[:4000]
    if src["type"] == "jackett":
        await _appel(src, "POST", f"/indexers/{_ident(ident)}/config", json=b)
    elif ajout:
        b.pop("id", None)
        await _appel(src, "POST", "/indexer", json=b)
    else:
        await _appel(src, "PUT", f"/indexer/{_ident(ident)}", json=b)
    _catalogues.pop((src["id"], src["url"]), None)
    indexeurs.oublier()


async def retirer(src, ident):
    await _appel(src, "DELETE", f"/{'indexers' if src['type'] == 'jackett' else 'indexer'}/{_ident(ident)}")
    _catalogues.pop((src["id"], src["url"]), None)
    indexeurs.oublier()
