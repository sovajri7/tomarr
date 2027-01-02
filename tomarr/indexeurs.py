"""Recherche sur Jackett, Prowlarr, Nyaa ou n'importe quelle adresse Torznab."""
import asyncio
import collections
import contextlib
import contextvars
import json
import re
import secrets
import time
import unicodedata
from datetime import datetime
from email.utils import parsedate_to_datetime
from urllib.parse import urljoin

import httpx
from defusedxml import ElementTree

from . import adultes, autrenom, base, carnet, enligne, flux, fonds, homonymie, libres, palmares, regles, reseau, torrent
from .texte import courant, PARLEES, RE_AILLEURS, RE_NUMEROTE, couverture, dans, groupe, lire_version, mots, nom_probable, norm, noms_surs, noter, ordonner, prefere, signataires, titre_court, tome_ecrit

CATEGORIES = {"livre": [7000, 7020], "bd": [7000, 7030, 7020], "comic": [7000, 7030, 7020], "manga": [7000, 7030, 7020], "webtoon": [7000, 7030, 7020], "audio": [3030]}
RE_RAYON_LIVRE = re.compile(r"livre|book|\bbds?\b|bandes? dessin|comic|manga|roman|presse|\bmags?\b", re.I)
RE_RAYON_AUDIO = re.compile(r"(?:livres?|romans?)[ ./_-]*audio|audio[ ./_-]*(?:books?|livres?)|h[öo]e?rb[üu]e?ch|audiolib", re.I)
VERSIONS = {}  # id -> version trouvée : le navigateur n'envoie jamais d'adresse, seulement cet id
_guichets = {"boucle": None, "l": {}}
fond = contextvars.ContextVar("fond", default=False)  # une recherche que personne n'attend devant son écran
_posees = contextvars.ContextVar("posees", default=None)  # les questions d'un même passage, pour revenir sur celles restées sans réponse
_brut = {}  # (source, indexeur, texte, catégories) -> (quand, réponse) : changer de tome ne réinterroge pas les trackers
NYAA = "https://nyaa.si"
PANNE = 1800  # après trois échecs de suite, on laisse un indexeur tranquille une demi-heure
SURSIS = {"limite": 65, "échec": 20}  # combien de secondes souffler avant de reposer une question ratée
MOTS, LONGUEUR = 8, 96  # un site refuse parfois une question de plus de cent caractères. Huit mots suffisent : chaque site les veut tous, en demander plus ne fait que cacher des versions
ILLISIBLE, AUTRE = "le site a rendu une page illisible", "le site a répondu par une erreur"  # la faute peut venir de la question, pas du site
MUET = "ne trouve plus rien, même ce qu'il a"
_client = None


class Erreur(Exception):
    pass


def client():
    global _client
    if _client is None:
        _client = reseau.Client(True, httpx.Limits(max_connections=100, max_keepalive_connections=20, keepalive_expiry=60), timeout=httpx.Timeout(40, connect=20), headers={"User-Agent": "Tomarr/1.0"})  # une connexion ouverte sert longtemps : certains sites mettent plusieurs secondes à en accepter une
    return _client


def _masquer(e, src):
    t = str(e) or type(e).__name__
    return t.replace(src.get("cle") or "\0", "***")[:200]


# ---------- état de santé ----------
def sante():
    return {l["cle"]: {k: x for k, x in json.loads(l["valeur"]).items() if k != "temoins"} for l in base.sql("SELECT * FROM sante")}


def nom_de(src, idx):
    return f"{src['id']}/{idx['id']}"


def borner(t, maxi=LONGUEUR):
    """Une question tenue à cette longueur, sans couper un mot."""
    return t if len(t) <= maxi else t[:maxi + 1].rsplit(" ", 1)[0][:maxi].strip()


def _lire_sante(src, idx):
    l = base.sql("SELECT valeur FROM sante WHERE cle=?", nom_de(src, idx))
    return json.loads(l[0]["valeur"]) if l else {}


def _noter_sante(src, idx, ms, nombre=None, erreur=None, question=None, suite=1, sur=True):
    """`question` : ce qu'on vient de lui demander. S'il a su répondre, on lui reposera un jour pour savoir s'il entend encore.
    `sur` : il vient de répondre lui-même. Jackett rend aussi ses souvenirs, qui ne prouvent rien."""
    v, t = _lire_sante(src, idx), time.time()
    temoins = v.get("temoins") or []
    if question and nombre and nombre < 60 and len(norm(question[0])) > 3:
        temoins = [[question[0], list(question[1]), t], *(x for x in temoins if x[0] != question[0])][:6]
    if erreur in (ILLISIBLE, AUTRE) and (v.get("vu") or 0) > t - 600:
        suite = 0  # il vient de répondre à autre chose : cette question-là lui déplaît, il n'est pas en panne
    v = {"ok": not erreur, "quand": t, "ms": ms, "nombre": v.get("nombre") if erreur else nombre, "erreur": erreur,
         "suite": v.get("suite", 0) + suite if erreur else 0, "vu": v.get("vu") if erreur else t, "plein": t if nombre and sur else v.get("plein"), "temoins": temoins}
    base.executer("INSERT INTO sante VALUES(?,?) ON CONFLICT(cle) DO UPDATE SET valeur=excluded.valeur", nom_de(src, idx), json.dumps(v, ensure_ascii=False))
    carnet.juger(idx.get("nom") or str(idx["id"]), ms / 1000, _masquer(erreur, src) if erreur else "")
    return v


def en_panne(src, idx):
    """Combien de minutes attendre encore avant de réessayer un indexeur qui ne répond plus."""
    v = _lire_sante(src, idx)
    reste = v.get("quand", 0) + PANNE - time.time()
    return max(1, round(reste / 60)) if v.get("suite", 0) >= 3 and reste > 0 else 0


def expliquer(e):
    """Les messages de Jackett en clair. Une page entière peut s'y trouver, et l'adresse du site avec ta clé : rien n'en est recopié."""
    e = re.sub(r"https?://\S+", "<adresse>", e).strip()
    if re.search(r"maintenance", e, re.I):
        return "le site est en maintenance"
    if re.search(r"BadGateway|GatewayTimeout|InternalServerError", e):
        return "le site est en panne"
    if re.search(r"flaresolverr|cloudflare|challenge", e, re.I):
        return "site protégé par Cloudflare, et FlareSolverr n'arrive pas à passer"
    if re.search(r"ServiceUnavailable|\b50[0-4]\b", e):
        return "le site est en panne"
    if re.search(r"^[^<]*(login|credential|unauthorized|forbidden|invalid (api|pass|user)|api ?key|passkey|cookie)", e, re.I):
        return "le site refuse tes identifiants, vérifie-les dans ses réglages"
    if re.search(r"name or service|resolve|refused|unreachable|no such host", e, re.I):
        return "le site est injoignable à cette adresse"
    if re.search(r"timed? ?out|timeout", e, re.I):
        return "le site ne répond pas à temps"
    if re.search(r"too many|rate.?limit|429", e, re.I):
        return "le site limite le nombre de recherches, il faut patienter"
    if re.search(r"pars(e|ing)\b|unexpected (character|token|end)", e, re.I):
        return ILLISIBLE
    return AUTRE if re.search(r"<|[\w-]{24,}", e) else e


async def _get(src, chemin, _liste=None, **params):
    entetes = {"X-Api-Key": src["cle"]} if src["type"] == "prowlarr" else {}
    if src["type"] != "prowlarr":
        params["apikey"] = src["cle"]
    params = _liste or params
    try:
        r = await client().get(src["url"].rstrip("/") + chemin, params=params, headers=entetes)
    except httpx.TimeoutException:
        raise Erreur("pas de réponse à temps")
    except (httpx.HTTPError, httpx.InvalidURL) as e:
        raise Erreur("injoignable, vérifie l'adresse (" + _masquer(e, src) + ")")
    if r.status_code in (301, 302, 303, 307, 308) or r.status_code in (401, 403):
        raise Erreur("clé API refusée")
    if r.status_code >= 400:
        if b"<error" in r.content[:300]:
            _xml(r)  # Jackett dit ce qui s'est passé
        raise Erreur(f"erreur {r.status_code}")
    return r


def _xml(r):
    try:
        x = ElementTree.fromstring(r.content)
    except ElementTree.ParseError:
        raise Erreur("réponse illisible, vérifie l'adresse")
    if x.tag == "error":
        d = re.sub(r"\s+", " ", re.sub(r"^.*?Exception \([^)]*\):", "", x.get("description") or "erreur", flags=re.S))
        raise Erreur("clé API refusée" if x.get("code") in ("100", "101", "102") else expliquer(d)[:160])
    return x


def rayons(l):
    """Où ce site range chaque genre, d'après les catégories qu'il déclare : [(numéro, nom)]. Un site met parfois ses livres audio avec les livres, sous un numéro à lui. None : il n'a rien pour ce genre."""
    l = [(n, nom or "") for c, nom in l if (n := _entier(c)) is not None]
    connus, r = {n for n, _ in l}, {}
    if not l:
        return None  # il ne dit rien de ses rayons : on lui parle comme à tout le monde
    # Un seul rayon pour tous les livres, et un « Autres » : c'est souvent là que sont les BD et une partie des EPUB
    vrac = [8000] if 8000 in connus and not any(n not in (7000, 107000) and (7000 < n < 8000 or n >= 100000 and RE_RAYON_LIVRE.search(nom)) for n, nom in l) else []
    for g, voulues in CATEGORIES.items():
        bons = [n for n in voulues if n in connus]
        if g == "audio":
            bons += [n for n, nom in l if n not in bons and n != 3030 and RE_RAYON_AUDIO.search(nom)]
            bons = bons or [n for n in (3000, 7000) if n in connus]  # pas de rayon à eux : ils sont avec la musique ou avec les livres
        r[g] = [*bons, *vrac] if bons else []
    return r


async def lister(src, essai=False):
    """Les indexeurs configurés derrière une source. `essai` : on vient de l'ajouter, on vérifie qu'elle répond."""
    if essai and src.get("url"):
        reseau.essayer(src["url"])
    if src["type"] == "jackett":
        x = _xml(await _get(src, "/api/v2.0/indexers/all/results/torznab/api", t="indexers", configured="true"))
        return [{"id": i.get("id"), "nom": i.findtext("title") or i.get("id"), "langue": i.findtext("language") or "", "acces": i.findtext("type") or "", "lien": i.findtext("link") or "",
                 "livres": any((c.get("id") or "")[:1] == "7" for c in i.iter("category")), "rayons": rayons([(c.get("id"), c.get("name")) for c in i.iter() if c.tag in ("category", "subcat")])} for i in x.iter("indexer")]
    if src["type"] == "prowlarr":
        r = await _get(src, "/api/v1/indexer")
        try:
            return [{"id": str(i["id"]), "nom": i["name"], "langue": i.get("language") or "", "acces": i.get("privacy") or "", "lien": next(iter(i.get("indexerUrls") or []), ""),
                     "livres": any(c.get("id", 0) // 1000 == 7 for c in (i.get("capabilities") or {}).get("categories") or []),
                     "rayons": rayons([(x.get("id"), x.get("name")) for c in (i.get("capabilities") or {}).get("categories") or [] for x in [c, *(c.get("subCategories") or [])]])}
                    for i in r.json() if i.get("enable") and i.get("protocol") == "torrent"]
        except (ValueError, TypeError, KeyError):
            raise Erreur("réponse illisible, vérifie l'adresse")
    if src["type"] == "libre":
        return libres.lister()
    if src["type"] == "ligne":
        return enligne.lister()
    if src["type"] in flux.TYPES:
        if not essai:
            return flux.fiche(src)
        try:
            return await flux.lister(client(), src)
        except ValueError as e:
            raise Erreur(str(e) if isinstance(e, flux.Illisible) else "réponse illisible, vérifie l'adresse")
    if src["type"] == "nyaa":
        return [{"id": "0", "nom": "Nyaa", "langue": "en-US", "acces": "public", "livres": True, "lien": src.get("url") or ""}]
    x = _xml(await _get(src, "", t="caps"))
    s = x.find("server")
    return [{"id": "0", "nom": (s.get("title") if s is not None else None) or src.get("nom") or "Torznab", "langue": "", "acces": "", "livres": True,
             "rayons": rayons([(c.get("id"), c.get("name")) for c in x.iter() if c.tag in ("category", "subcat")])}]


async def reconnaitre(src):
    """Une adresse collée telle quelle : site, catalogue ou flux ?"""
    reseau.essayer(src["url"])
    try:
        return await flux.reconnaitre(client(), src)
    except ValueError as e:
        raise Erreur(str(e) if isinstance(e, flux.Illisible) else "réponse illisible, vérifie l'adresse")


def _entier(v):
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return None


def _octets(t):
    m = re.match(r"(\d{1,12}(?:\.\d{1,9})?)\s{0,3}([KMGT]?)i?B", t or "")
    return int(float(m[1]) * 1024 ** " KMGT".index(m[2] or " ")) if m else None


async def _nyaa(src, texte):
    """Nyaa sans intermédiaire : son flux donne tout, et seulement le rayon littérature."""
    try:
        r = await flux.suivre(client(), (src.get("url") or NYAA).rstrip("/") + "/", {"url": src.get("url") or NYAA}, params={"page": "rss", "q": texte, "c": "3_0", "f": "0"})
    except flux.Illisible as e:
        raise Erreur(str(e))
    except httpx.TimeoutException:
        raise Erreur("pas de réponse à temps")
    except (httpx.HTTPError, httpx.InvalidURL):
        raise Erreur("injoignable à cette adresse")
    if r.status_code in (403, 503):
        raise Erreur("cette adresse est protégée par Cloudflare, utilise " + NYAA)
    if r.status_code >= 400:
        raise Erreur(f"erreur {r.status_code}")
    l = []
    for it in _xml(r).iter("item"):
        d = {e.tag.rsplit("}", 1)[-1]: (e.text or "").strip() for e in it}
        l.append({"titre": d.get("title") or "", "taille": _octets(d.get("size")), "sources": _entier(d.get("seeders")), "pairs": _entier(d.get("leechers")),
                  "lien": d.get("link"), "page": d.get("guid"), "date": d.get("pubDate"), "langue_site": {"3_1": "en", "3_3": "autre"}.get(d.get("categoryId"))})
    return l


async def interroger(src, idx, texte, cats, frais=False):
    """`frais` : sans passer par ce que Jackett a gardé en mémoire, où un faux « rien » peut rester une demi-heure."""
    if src["type"] in ("libre", "ligne", *flux.TYPES):
        try:
            return await (libres.chercher(client(), idx["id"], texte) if src["type"] == "libre" else enligne.chercher(client(), idx["id"], texte) if src["type"] == "ligne" else flux.chercher(client(), src, texte))
        except flux.Illisible as e:
            raise Erreur(str(e))
        except httpx.TimeoutException:
            raise Erreur("pas de réponse à temps")
        except httpx.HTTPStatusError as e:
            raise Erreur(f"erreur {e.response.status_code}")
        except httpx.HTTPError:
            raise Erreur("injoignable")
        except (ValueError, ElementTree.ParseError):
            raise Erreur("réponse illisible")
    if src["type"] == "nyaa":
        return await _nyaa(src, texte) if not cats or cats != CATEGORIES["audio"] else []
    if src["type"] == "prowlarr":
        params = [("query", texte), ("type", "search"), ("indexerIds", idx["id"]), ("limit", 100)] + [("categories", c) for c in cats]
        r = await _get(src, "/api/v1/search", params)
        return [{"titre": x.get("title") or "", "taille": x.get("size"), "sources": x.get("seeders"), "pairs": x.get("leechers"),
                 "lien": x.get("downloadUrl") or x.get("magnetUrl"), "page": x.get("infoUrl"), "date": x.get("publishDate"), "cats": [n for c in x.get("categories") or [] if (n := _entier(c.get("id")))]}
                for x in r.json()]
    chemin = f"/api/v2.0/indexers/{idx['id']}/results/torznab/api" if src["type"] == "jackett" else ""
    params = {"t": "search", "q": texte, "limit": 100, **({"cache": "false"} if frais and src["type"] == "jackett" else {})}
    if cats:
        params["cat"] = ",".join(map(str, cats))
    x, l = _xml(await _get(src, chemin, **params)), []
    for it in x.iter("item"):
        att = {a.get("name"): a.get("value") for a in it if a.tag.endswith("}attr")}
        enc = it.find("enclosure")
        lien = (enc.get("url") if enc is not None else None) or it.findtext("link") or att.get("magneturl")
        s, p = _entier(att.get("seeders")), _entier(att.get("peers"))
        l.append({"titre": it.findtext("title") or "", "taille": _entier(it.findtext("size")) or _entier(att.get("size")) or (_entier(enc.get("length")) if enc is not None else None),
                  "sources": s, "pairs": max(0, p - (s or 0)) if p is not None else None, "lien": lien,
                  "page": it.findtext("comments"), "date": it.findtext("pubDate"), "cats": [n for a in it if a.tag.endswith("}attr") and a.get("name") == "category" and (n := _entier(a.get("value")))]})
    return l


def propre(o, numero=None):
    """Un livre seul qui fait partie d'une série se cherche sous son titre à lui : « Un palais de colère et de brume », et non tout « Un palais d'épines et de roses ». Rend (l'œuvre, le numéro)."""
    if len(l := signataires(o.get("auteurs"))) < len(o.get("auteurs") or []):
        o = {**o, "auteurs": l}
    if numero is None and not o.get("est_serie") and not o.get("serie") and o.get("tome_livre") is None and o.get("genre") in ("livre", "audio") and (e := tome_ecrit(o.get("titre"))):
        return {**o, "serie_livre": e[0], "tome_livre": e[1]}, None  # « 1Q84 - Livre 2 Juillet-Septembre »
    if numero is not None or o.get("est_serie") or not o.get("serie") or not o.get("titre"):
        return o, numero
    if norm(sans_precision(o["titre"])) == norm(sans_precision(o["serie"])):
        return o, o.get("numero")
    return {**o, "serie": None, "serie_livre": o["serie"], "tome_livre": o.get("numero")}, None


def sans_precision(t):
    """« Un palais d'épines et de roses (ACOTAR) » : ce que le catalogue ajoute entre parenthèses, aucune version ne le porte."""
    return re.sub(r"\s*[(\[][^()\[\]]*[)\]]\s*$", "", t or "").strip() or t or ""


def requetes(o, numero):
    """Le texte à chercher : court, car les trackers exigent que tous les mots soient présents."""
    o = propre(o, numero)[0]
    t = sans_precision(o.get("serie")) or (e[0] if (e := tome_ecrit(o.get("titre"))) else titre_court(o.get("titre")))  # aucun site n'écrit « tome II » comme toi
    t = re.sub(r"\b(?:[ldjcsnm]|qu)[’'`´](?=\w)", "", t, flags=re.I)
    t = re.sub(r"\s+", " ", re.sub(r"[’'`´\"«»!?:;,()\[\]]|(?<=\s)&(?=\s)|…|\.{2,}", " ", t)).strip()
    if len(mots(t)) > 1:  # « Seven.Deadly.Sins.[INTEGRALE] » : l'article du début manque souvent
        t = re.sub(r"^(?:the|les?|la|une?)\s+(?=\S)", "", t, flags=re.I)
    # Un titre d'un ou deux mots ramène n'importe quoi : le nom de l'auteur aide.
    if not o.get("serie") and len(mots(t)) < {"livre": 3, "audio": 2}.get(o.get("genre"), 0) and o.get("auteurs"):
        t += " " + (plume(o).split() or [""])[-1]
    return borner(" ".join(t.split()[:MOTS]), LONGUEUR - 8)  # « T07 » s'ajoute parfois au bout


def plume(o):
    """Celui qui a écrit le livre, pas celui qui l'a traduit : « Après » est de Stephen King, même si Marina Boraso vient avant dans la liste."""
    return (ordonner(o.get("auteurs") or [], o.get("resume") or "") or [""])[0]


def _simple(t):
    return borner(" ".join(re.sub(r"[’'`´\"«»!?:;,()\[\]/|…]|\.{2,}", " ", t or "").split()[:MOTS]), LONGUEUR - 8)


def secours(o, autres=(), maxi=4):
    """D'autres façons de poser la même question, de la plus sûre à la plus large, quand la première ne ramène rien de bon.

    Une question qui contient tous les mots d'une question déjà posée ne peut rien apporter de plus : elle est sautée."""
    o = propre(o)[0]
    titre, serie = o.get("titre") or "", sans_precision(o.get("serie"))
    ref, noms = serie or titre_court(titre), []
    colle = _simple(re.sub(r"(?<=\w)[’'`´](?=\w)", "", ref))  # « LAutre Moi », « Hells Paradise »
    auteur = plume(o)
    famille = (auteur.split() or [""])[-1]
    if serie:
        noms += [f"{m[1]} N{m[2]}"] if (m := RE_NUMEROTE.match(serie)) else []  # « Kaiju.N8.T14 »
        if (court := re.split(r"\s*:\s+|\s+[-–]\s+", serie)[0]) != serie and len(mots(court)) == 1 and len(famille) > 2:
            noms.append(f"{norm(court)} {courant(famille) if o.get('genre') == 'manga' else famille}")  # « Domu Otomo » : le premier mot seul ramènerait tout
        noms += [requetes({"serie": n}, None) for n in [*noms_surs(o)[1:], *autres] if not RE_AILLEURS.search(n)]
        noms += [colle] if colle != _simple(ref) else []
        if court != serie and len(mots(court)) > 1:
            noms.append(requetes({"serie": court}, None))
    else:
        if o.get("serie_livre"):  # « Un palais d'épines et de roses 2 » : rangé sous le nom de sa série
            noms.append(requetes({"serie": o["serie_livre"]}, None) + (f" {o['tome_livre']:g}" if o.get("tome_livre") is not None else ""))
        noms += [requetes({"serie": n}, None) + (f" {famille}" if len(mots(n)) < 3 else "") for n in autres]
        nu = requetes({"serie": ref}, None)
        noms += [colle if len(mots(colle)) > 2 else f"{colle} {famille}"] if colle != _simple(ref) else []
        long = max(mots(ref), key=len, default="")
        if famille and len(famille) > 2:
            noms += [f"{long} {famille}" if len(long) > 4 else "", auteur if len(auteur.split()) < 5 else famille]
        noms.append(nu if len(mots(nu)) > 1 or len(nu) > 7 else "")
    posees, r = [set(norm(requetes(o, None)).split())], []
    for n in noms:
        m = set(norm(n).split())
        if m and max(map(len, m)) > 2 and not any(p <= m for p in posees):
            posees.append(m)
            r.append(n.strip())
    return r[:maxi]


def autres_noms(o, combien=2):
    """Un webtoon est souvent rangé sous son nom français, ou sous un nom anglais plus court : on demande aussi avec ceux-là."""
    if o.get("genre") != "webtoon" or not o.get("serie"):
        return []
    r, vus = [], {norm(requetes(o, None))}
    for n in [palmares.nom_francais([o["serie"], *(o.get("alias") or [])]), *(o.get("alias") or [])]:
        if n and norm(q := requetes({"serie": n}, None)) not in vus and (len(mots(n)) > 1 or len(n) > 5):
            vus.add(norm(q))
            r.append(n)
    return r[:combien]


# C411 accepte quinze questions par minute, et d'autres programmes l'interrogent souvent par le même Jackett. D'autres se taisent après mille en une heure.
FENETRE, PAR_MINUTE, AILLEURS = 60, {"c411": 12}, 10
RELAIS = ("jackett", "prowlarr", "torznab")  # un relais ne dit pas quand le site n'écoute plus : il rend une liste vide


class _Guichet:
    """Un site n'entend qu'une question à la fois, et souffle entre deux. C411 en accepte quinze par minute : au-delà il répond « rien » sans prévenir, et un livre bien présent passait pour introuvable.
    Ce que quelqu'un attend devant son écran passe devant les recherches de fond, qui lui laissent la place dans le compte de la minute."""

    def __init__(self, maxi=AILLEURS, depart=None):
        self.porte, self.file, self.libre, self.posees = asyncio.Lock(), asyncio.Lock(), 0.0, collections.deque([depart] * maxi if depart else (), maxlen=maxi)

    def reste(self):
        """Combien de secondes une recherche de fond doit encore patienter."""
        return max(self.libre, self.posees[0] + FENETRE if len(self.posees) == self.posees.maxlen else 0) - time.monotonic()

    @contextlib.asynccontextmanager
    async def tour(self, presse):
        async with contextlib.nullcontext() if presse else self.file:
            while not presse and (reste := self.reste()) > 0:
                await asyncio.sleep(reste)
            async with self.porte:
                yield

    def souffler(self, s):
        self.libre = max(self.libre, time.monotonic() + s)


PAUSE = 1.5  # secondes entre deux questions de fond au même site, davantage s'il est lent à répondre


def _guichet(src, idx):
    if _guichets["boucle"] is not (b := asyncio.get_running_loop()):
        _guichets.update(boucle=b, l={})
    if (cle := nom_de(src, idx)) not in _guichets["l"]:
        n = norm(f"{idx['id']} {idx['nom']}")
        _guichets["l"][cle] = _Guichet(next((v for k, v in PAR_MINUTE.items() if k in n), AILLEURS), _guichets.get("depart"))
    return _guichets["l"][cle]


def partir():
    """Tomarr démarre : ce qu'il demandait juste avant d'être arrêté compte encore dans la minute des sites, les recherches de fond laissent passer celle-ci."""
    _guichets["depart"] = time.monotonic()


async def _cache(src, idx, texte, cats, frais=False):
    """Une question posée à un indexeur, gardée un quart d'heure, avec le suivi de sa santé. `frais` : on veut une vraie réponse, pas un souvenir."""
    if src["type"] in (*RELAIS, "nyaa"):
        texte = borner(texte)
    cle = (src["id"], src["url"], idx["id"], texte, tuple(cats))

    def connue():
        return None if frais or cle not in _brut or _brut[cle][0] <= time.time() - 900 else _brut[cle][1]
    l = connue()
    if l is None:
        presse, g = not fond.get(), _guichet(src, idx)
        for essai in (1, 2):
            async with g.tour(presse):
                if (l := connue()) is not None:  # une autre demande vient de poser la même
                    break
                t = time.monotonic()
                if src["type"] not in ("libre", "ligne"):
                    g.posees.append(t)
                try:
                    l = await _demander(src, idx, texte, cats, cle, frais or presse, dernier=presse or essai == 2)
                    break
                except Erreur as e:
                    if presse or essai == 2 or "clé API" in str(e):
                        raise
                    g.souffler(SURSIS["limite" if "limite le nombre" in str(e) or str(e) == ILLISIBLE else "échec"])  # personne n'attend : on le laisse souffler, puis on redemande une fois
                finally:
                    if src["type"] not in ("libre", "ligne"):
                        g.souffler(max(PAUSE, (time.monotonic() - t) / 2))
    if (p := _posees.get()) is not None:
        p.append({"src": src, "idx": idx, "texte": texte, "cats": cats, "nombre": len(l)})
    return l


def _titre_borne(t):
    """Le nom d'une version, tel quel. Seul un nom fait pour bloquer la lecture est raccourci."""
    t = t if isinstance(t, str) else ""
    return " ".join(t[:2000].split())[:400] if len(t) > 400 or re.search(r"\s{4}", t) else t


async def _demander(src, idx, texte, cats, cle, frais=False, dernier=True):
    """`dernier` : un échec compte pour de bon. Sinon on redemandera, et c'est cette réponse-là qui comptera."""
    t = time.monotonic()
    try:
        l = [{**v, "titre": _titre_borne(v.get("titre"))} for v in (await interroger(src, idx, texte, cats, **({"frais": True} if frais else {})))[:2000]]
    except Exception as e:
        err = str(e) if isinstance(e, Erreur) else "réponse inattendue (" + _masquer(e, src)[:80] + ")"
        if dernier:
            _noter_sante(src, idx, round((time.monotonic() - t) * 1000), erreur=err)
        raise e if isinstance(e, Erreur) else Erreur(err)
    _noter_sante(src, idx, round((time.monotonic() - t) * 1000), len(l), question=(texte, cats), sur=frais or src["type"] != "jackett")
    _brut[cle] = (time.time(), l)
    return l


@contextlib.contextmanager
def passage():
    """Retient les questions posées pendant une recherche de fond, pour pouvoir y revenir."""
    l = []
    jeton = _posees.set(l)
    try:
        yield l
    finally:
        _posees.reset(jeton)


async def verifier(posees):
    """Avant de dire « introuvable ». Un site qui n'a rien rendu est interrogé une seconde fois ; s'il se tait encore, on lui demande une chose qu'il savait.
    Rend (quelque chose est apparu, {site: nom} de ceux qui n'entendent plus)."""
    par, du_neuf, muets = {}, False, {}
    for q in posees:
        if q["src"]["type"] in RELAIS and q["texte"]:
            par.setdefault(nom_de(q["src"], q["idx"]), []).append(q)

    async def un(cle, l):
        nonlocal du_neuf
        vides, t = [q for q in l if not q["nombre"]], time.time()
        if not vides:
            return
        src, idx = vides[0]["src"], vides[0]["idx"]
        try:
            if await _cache(src, idx, vides[0]["texte"], vides[0]["cats"], frais=True):  # la première question est la plus juste
                du_neuf = True
                for q in vides[1:]:  # il avait dit « rien » à tort : ses autres « rien » ne valent pas mieux
                    await _cache(src, idx, q["texte"], q["cats"], frais=True)
            elif not await _entend(src, idx, t):
                muets[cle] = idx["nom"]
        except Erreur:
            muets[cle] = idx["nom"]
    await asyncio.gather(*(un(*x) for x in par.items()))
    return du_neuf, muets


async def _entend(src, idx, depuis):
    """Ce site répond-il encore pour de bon ? S'il ne l'a pas prouvé `depuis` cette heure, on lui repose jusqu'à deux questions dont il connaissait la réponse."""
    v = _lire_sante(src, idx)
    if (v.get("plein") or 0) >= depuis or not v.get("temoins"):
        return True
    for texte, cats, _ in v["temoins"][:2]:
        if await _cache(src, idx, texte, cats, frais=True):
            return True
    for k in [k for k, (_, l) in _brut.items() if k[:3] == (src["id"], src["url"], idx["id"]) and not l]:
        del _brut[k]  # ses derniers « rien » ne seront pas répétés
    _noter_sante(src, idx, v.get("ms") or 0, erreur=MUET, suite=3)  # inutile que les autres demandes l'interrogent pour rien
    return False


async def _sourd(src, idx, rendu):
    """Devant l'écran : ce site n'a rien rendu du tout. N'a-t-il rien, ou n'écoute-t-il plus ? Les recherches de fond, elles, posent la question avant de conclure."""
    return not rendu and src["type"] in RELAIS and not fond.get() and not await _entend(src, idx, time.time() - 900)


async def _interroger(src, idx, texte, cats, precis=None):
    """Beaucoup de versions sont nommées sans accents : on retente sans si rien ne sort."""
    l = list(await _cache(src, idx, texte, cats))
    if precis and len(l) >= 50:  # liste coupée par le tracker : le tome voulu peut manquer
        vus = {(v["titre"], v["taille"]) for v in l}
        l += [v for v in await _cache(src, idx, precis, cats) if (v["titre"], v["taille"]) not in vus]
    nu = "".join(c for c in unicodedata.normalize("NFKD", texte.replace("œ", "oe")) if not unicodedata.combining(c))
    return l if l or nu == texte else await _cache(src, idx, nu, cats)


def categories(idx, genre):
    """Ce qu'il faut demander à ce site pour ce genre, ou None s'il n'a rien de tel."""
    r = idx.get("rayons")
    return CATEGORIES.get(genre, [7000]) if r is None else r.get(genre, r["livre"]) or None


def _rayon(v, idx):
    """Ce que le site dit de cette version par l'endroit où il la range : « audio », « ecran » (film, série, jeu, logiciel), ou None pour un livre."""
    c = set(v.get("cats") or ())
    if c & ({3030, *((idx.get("rayons") or {}).get("audio") or ())} - {3000, 7000, 8000}) or any(3000 <= n < 4000 for n in c):  # un livre lu, ou de la musique
        return "audio"
    nets = {n // 1000 for n in c if n < 100000}
    return "ecran" if nets and nets <= {1, 2, 4, 5} else None


_listes = {}  # source -> (quand, indexeurs) : la liste change rarement


async def cibles():
    """Tous les indexeurs actifs, et les sources qui ne répondent pas."""
    async def liste(src):
        cle = (src["id"], src["url"], src.get("cle"))
        if cle not in _listes or _listes[cle][0] < time.time() - 120:
            try:
                _listes[cle] = (time.time(), await lister(src))
            except Erreur as e:
                return src, [], str(e)
        return src, [i for i in _listes[cle][1] if i["id"] not in (src.get("ignores") or [])], None
    ok, pannes = [], []
    for src, l, err in await asyncio.gather(*(liste(s) for s in base.lire("indexeurs") if not s.get("coupee"))):
        if err:
            pannes.append((src.get("nom") or src["type"], err))
        ok += [(src, i) for i in l]
    return ok, pannes


def oublier():
    _listes.clear()
    _brut.clear()
    flux.oublier()


async def _relais(o):
    """Les autres questions à poser, et les autres titres de l'œuvre."""
    alias = [] if o.get("alias") or o.get("genre") not in ("livre", "bd", "comic", "audio") else await autrenom.titres(client(), o)
    return secours(o, alias), alias


def _assez(vus, src, o):
    """A-t-on déjà une bonne version, dans la bonne langue, que quelqu'un partage encore ?"""
    return any(v["correspond"] and v["sources"] != 0 and v["tome"] != "autre" and (src["type"] == "nyaa" or o.get("langue") == "en" or dans(v, o.get("langue") if o.get("langue") in PARLEES else "fr")) for v in vus)


# la clé personnelle d'un compte, dans l'adresse d'un site fermé : « ?passkey=… », « /rss/download/12/9f3a… »
RE_CLE = re.compile(r"[?&](?:\w*pass\w*|\w*key|\w*token|auth\w*|secret|sig(?:nature)?|secure|sid|session)=|/(?:rss|download|dl|get|telecharger)\b[^?#]*/[0-9a-z]{16,}(?:[/.?]|$)", re.I)


def page_montrable(page, lien):
    """La page d'une version, sauf si c'est le lien de téléchargement ou si elle porte la clé du compte : elle s'affiche chez ceux qui choisissent, pas seulement chez l'admin."""
    return page if re.match(r"https?://", page or "") and page != lien and not RE_CLE.search(page) else None


def _menage():
    vieux = time.time() - 6 * 3600
    for k in [k for k, v in VERSIONS.items() if v["quand"] < vieux]:
        del VERSIONS[k]
    for k in [k for k, v in _brut.items() if v[0] < time.time() - 900]:
        del _brut[k]


async def fouiller(texte, precis=None, genre=""):
    """Tes mots tels quels, sur toutes les sources, sans rien écarter. `precis` : la même question avec son numéro, pour un site qui coupe sa liste."""
    _menage()
    visees, pannes = await cibles()
    if genre:
        visees = [(s, i) for s, i in visees if flux.convient(s, genre) and (s["type"] != "libre" or libres.convient(i["id"], genre)) and (s["type"] != "ligne" or enligne.convient(i["id"], genre))]
    for nom, err in pannes:
        yield {"nom": nom, "erreur": err, "versions": []}
    yield {"total": len(visees)}
    visees = [(s, i) for s, i in visees if not genre or categories(i, genre)]

    async def un(src, idx):
        r = {"nom": idx["nom"], "source": src, "site": idx, "versions": []}
        cats = categories(idx, genre) if genre else list(dict.fromkeys(n for g in ("bd", "audio") for n in categories(idx, g) or ()))
        if attente := en_panne(src, idx):
            return {**r, "erreur": f"en panne, nouvel essai dans {attente} min"}
        try:
            l = await (_cache(src, idx, texte, []) if src["type"] in ("ligne", "libre", "opds", "site") else _interroger(src, idx, texte, cats, precis))
            return {**r, "erreur": MUET} if await _sourd(src, idx, l) else {**r, "versions": l}
        except Erreur as e:
            return {**r, "erreur": str(e)}
    taches = [asyncio.ensure_future(un(s, i)) for s, i in visees]
    try:
        for t in asyncio.as_completed(taches):
            yield await t
    finally:
        for t in taches:
            t.cancel()


def presenter(vid, b, src, idx):
    """Une version telle que le navigateur la reçoit. Son adresse, qui peut porter une clé, reste ici."""
    v = {k: x for k, x in b.items() if k not in ("langue_site", "fiche")}
    dit = lire_version(b["titre"])
    v.update({k: dit[k] for k in ("tomes", "chapitres", "formats", "integrale")}, langue=dit["langue"] or b.get("langue_site"), id=vid, indexeur=idx["nom"], logo=f"{src['id']}/{idx['id']}", page=page_montrable(b["page"], b["lien"]),
             nom=nom_probable(b["titre"]), correspond=False, doute=None, ecarte=None, note=0, rang=0, oeuvre=None)
    VERSIONS[vid] = {**v, "quand": time.time(), "source": src}
    return {**{k: x for k, x in v.items() if k not in ("lien", "cats")}, "date": _date(b["date"])}


async def chercher(o, numero, texte, tout, sous_titre="", seuls=None, **plus):
    """Interroge tous les indexeurs en même temps et rend les réponses au fil de l'eau. `seuls` : seulement ces sites-là."""
    auto, demandee = texte == requetes(o, numero), o
    o, numero = propre(o, numero)
    voulu = {**o, "numero": numero, "sous_titre": sous_titre, **plus}
    if not voulu.get("serie") and voulu.get("auteurs") and o.get("genre") in ("livre", "audio"):  # « La femme de ménage se marie » n'est pas « La femme de ménage » : ses autres livres aident à ne pas confondre
        r = norm(voulu["titre"])
        voulu["freres"] = [t for t in {x["titre"] for x in await asyncio.to_thread(fonds.de, plume(voulu))} if norm(t) != r and couverture(r, t) == 1]
    precis = f"{texte} T{numero:02}" if isinstance(numero, int) and auto else None
    _menage()
    visees, pannes = await cibles()
    visees = [(s, i) for s, i in visees if s["type"] != "libre" or libres.convient(i["id"], o.get("genre"))]
    visees = [(s, i) for s, i in visees if flux.convient(s, o.get("genre")) and (s["type"] != "ligne" or enligne.convient(i["id"], o.get("genre")))]
    visees = [(s, i) for s, i in visees if (tout or categories(i, o.get("genre"))) and (seuls is None or nom_de(s, i) in seuls)]
    gouts = regles.pour(o.get("genre") or "livre")
    x, texte_libre = adultes.ouvert(), libres.texte(voulu) if auto else texte
    for nom, err in pannes:
        yield {"type": "indexeur", "nom": nom, "erreur": err, "versions": []}
    yield {"type": "debut", "total": len(visees)}

    noms = autres_noms(o) if auto else []
    relais = []
    tous = [n for n in dict.fromkeys([o.get("serie") or o.get("titre"), *(o.get("alias") or [])]) if n][:15] if auto else [texte]

    async def un(src, idx):
        cats = [] if tout else categories(idx, o.get("genre"))
        if attente := en_panne(src, idx):
            return {"type": "indexeur", "nom": idx["nom"], "site": nom_de(src, idx), "erreur": f"en panne, nouvel essai dans {attente} min", "versions": []}
        try:
            l = await (_cache(src, idx, "\n".join(tous), []) if src["type"] == "ligne" else _cache(src, idx, texte_libre, []) if src["type"] in ("libre", "opds", "site") else _interroger(src, idx, texte, cats, precis))
            if noms and src["type"] not in ("libre", "ligne", "opds", "site"):
                eus = {(v["titre"], v["taille"]) for v in l}
                for n in noms:
                    l = [*l, *(v for v in await _interroger(src, idx, requetes({"serie": n}, None), cats) if (v["titre"], v["taille"]) not in eus)]
                    eus |= {(v["titre"], v["taille"]) for v in l}
            if not auto and await _sourd(src, idx, l):
                raise Erreur(MUET)
        except Erreur as e:
            return {"type": "indexeur", "nom": idx["nom"], "site": nom_de(src, idx), "erreur": str(e), "versions": []}
        vus = juger(src, idx, l, voulu)
        large = auto and src["type"] not in ("libre", "ligne", "opds", "site") and not _assez(vus, src, o) and not (src["type"] == "nyaa" and any(v["correspond"] for v in vus))
        return {"type": "indexeur", "nom": idx["nom"], "site": nom_de(src, idx), "versions": vus, "encore": (l, vus) if large else None}

    async def insister(src, idx, l, vus):
        """Rien de bon sous le premier nom : le même site, sous les autres noms de l'œuvre, puis avec le seul nom de l'auteur."""
        if not relais:
            relais.append(asyncio.ensure_future(_relais(o)))
        questions, alias = await asyncio.shield(relais[0])
        cats, rate = [] if tout else categories(idx, o.get("genre")), ""
        deja, plus, aussi = {(v["titre"], v["taille"]) for v in l}, [], {**voulu, "alias": [*(voulu.get("alias") or []), *alias]}
        for q in questions:
            try:
                neuves = [v for v in await _cache(src, idx, q, cats) if (v["titre"], v["taille"]) not in deja]
            except Erreur as e:
                rate = str(e)  # ce site n'a pas entendu toutes les questions : on ne pourra pas dire qu'il n'a rien
                break
            deja |= {(v["titre"], v["taille"]) for v in neuves}
            # Une question large ramène surtout autre chose : on ne garde que ce qui ressemble à l'œuvre.
            plus += [v for v in juger(src, idx, neuves, aussi) if v["correspond"] or v["doute"]]
            if _assez(plus, src, o):
                break
        try:
            muet = MUET if not rate and await _sourd(src, idx, deja) else ""
        except Erreur as e:
            muet = str(e)
        return {"type": "indexeur", "nom": idx["nom"], "site": nom_de(src, idx), "versions": plus, "suite": True, **({"rate": rate} if rate else {}), **({"erreur": muet} if muet else {})}

    def juger(src, idx, l, voulu):
        vus = []
        # le même livre, rangé sous le nom de sa série : il ne compte que si son numéro est écrit
        sous_sa_serie = {**voulu, "serie": sans_precision(voulu["serie_livre"]), "numero": voulu["tome_livre"], "serie_livre": None, "tome_livre": None} if not voulu.get("serie") and voulu.get("serie_livre") and voulu.get("tome_livre") is not None else None
        for v in l:
            if not v["lien"] or not adultes.version_visible(v["titre"], voulu, x):
                continue
            if v.get("fiche") and homonymie.autres(voulu, v["fiche"], tous):  # le site a une autre œuvre du même nom
                continue
            v, vid = dict(v), secrets.token_urlsafe(9)
            site, rayon = v.pop("langue_site", None), _rayon(v, idx)
            avis = [noter(v["titre"], v["sources"], v["taille"], w, site, gouts, rayon) for w in [voulu, *({**voulu, "serie": n, "titre": n} for n in (tous if v.get("en_ligne") and src["type"] == "ligne" and len(tous) > 1 else noms))]]
            if sous_sa_serie and not avis[0]["correspond"] and (y := noter(v["titre"], v["sources"], v["taille"], sous_sa_serie, site, gouts, rayon))["correspond"] and y["tome"] == "exact":
                avis.append(y)
            v.update(max(avis, key=lambda x: (x["correspond"], x["note"])), id=vid, indexeur=idx["nom"], logo=f"{src['id']}/{idx['id']}", fr=(idx.get("langue") or "").startswith("fr"), chez=(idx.get("langue") or "")[:2])
            if v.get("direct"):
                v["note"], v["rang"] = min(100, v["note"] + 6), v["rang"] + 6  # toujours disponible, sans attendre de source
            p = points(src, idx["id"])
            v["points"] = p if p < 0 or not v["evites"] and prefere(v["formats"], gouts["formats"][groupe(o.get("genre") or "livre")]) else 0  # ils ne font pas passer un PDF devant un EPUB
            v["page"] = page = page_montrable(v["page"], v["lien"])
            VERSIONS[vid] = {**v, "quand": time.time(), "source": src, "pour": demandee}
            vus.append({**{k: v[k] for k in v if k != "lien"}, "page": page, "date": _date(v["date"])})
        return vus
    attente, dit = {asyncio.ensure_future(un(s, i)): (s, i) for s, i in visees}, False
    try:
        while attente:
            for t in (await asyncio.wait(attente, return_when=asyncio.FIRST_COMPLETED))[0]:
                (s, i), e = attente.pop(t), t.result()
                encore = e.pop("encore", None)
                yield e
                if encore:
                    if not dit:
                        dit = True
                        yield {"type": "relais"}
                    attente[asyncio.ensure_future(insister(s, i, *encore))] = (s, i)
    finally:
        for t in attente:  # la page est fermée : inutile de continuer à questionner les sites
            t.cancel()


def _date(d):
    """Date de mise en ligne, en secondes."""
    try:
        return datetime.fromisoformat(d.replace("Z", "+00:00")).timestamp() if re.match(r"\d{4}-", d or "") else parsedate_to_datetime(d).timestamp()
    except (ValueError, TypeError, AttributeError):
        return None


async def derniers():
    """Ce que les trackers français viennent de recevoir côté livres et BD."""
    fond.set(True)
    visees, _ = await cibles()

    async def un(src, idx):
        if src["type"] in ("libre", "ligne", *flux.TYPES) or not (idx.get("langue") or "").startswith("fr") or en_panne(src, idx):
            return []
        try:
            return [{**v, "quand": _date(v["date"]) or 0} for v in await _cache(src, idx, "", categories(idx, "bd") or CATEGORIES["bd"])]
        except Erreur:
            return []
    return [v for l in await asyncio.gather(*(un(s, i) for s, i in visees)) for v in l]


def points(src, ident):
    """Les points donnés à ce site dans « Sources ». Avant la version 40, deux mots en tenaient lieu."""
    p = (src.get("priorites") or {}).get(ident, 0)
    return p if isinstance(p, int) else {"haute": 10, "basse": -10}.get(p, 0)


async def tester(src, idx):
    """Interroge vraiment un indexeur, sans tenir compte de ses pannes passées."""
    for k in [k for k in _brut if k[0] == src["id"] and k[2] == idx["id"]]:
        del _brut[k]
    try:
        await _cache(src, idx, libres.SITES[idx["id"]]["essai"] if src["type"] == "libre" else enligne.SITES[idx["id"]]["essai"] if src["type"] == "ligne" else "le" if src["type"] == "opds" else src.get("essai") or "victor hugo" if src["type"] == "site" else "" if src["type"] != "nyaa" else "FR", categories(idx, "bd") or [])
    except Erreur:
        pass
    return sante().get(f"{src['id']}/{idx['id']}")


def en_colis(pieces, nom, lien):
    """Plusieurs pièces à prendre une par une, présentées comme les fichiers d'un torrent."""
    return {"direct": lien, "hash": enligne.empreinte(lien), "nom": nom, "colis": pieces, "fichiers": [{"index": k, "nom": p["nom"], "titre": p.get("titre") or "", "taille": 0, "bourrage": False} for k, p in enumerate(pieces)]}


async def _en_ligne(v):
    """Les chapitres d'une série lue en ligne : chez WEBTOON et MangaDex, ou sur un site que tu as ajouté."""
    from . import planches
    try:
        l = await enligne.pieces(client(), v["lien"]) if v["source"]["type"] == "ligne" else (await planches.lire(client(), v["source"], v["lien"]))["pieces"]
    except ValueError as e:
        raise Erreur(str(e) if isinstance(e, flux.Illisible) else "réponse illisible")
    except httpx.HTTPError:
        raise Erreur(f"{v['indexeur']} ne répond pas")
    if not l:
        raise Erreur(f"{v['indexeur']} ne donne plus ces chapitres")
    return en_colis(l, re.sub(r"\s*\[\w+\]$", "", v["titre"]), v["lien"])


async def recuperer(vid):
    """Le .torrent (ou le magnet) d'une version trouvée plus tôt."""
    v = VERSIONS.get(vid)
    if not v:
        raise Erreur("cette recherche a expiré, relance-la")
    if "contenu" in v:
        return v
    lien = v["lien"]
    if v.get("en_ligne"):
        v["contenu"] = await _en_ligne(v)
        return v
    if v.get("direct"):
        v["contenu"] = libres.contenu(v)
        return v
    for _ in range(6):
        if lien.startswith("magnet:"):
            try:
                v["contenu"] = {"magnet": lien, "hash": torrent.hash_magnet(lien), "nom": v["titre"], "fichiers": None}
            except ValueError:
                raise Erreur("ce lien magnet est illisible")
            return v
        try:
            if not await flux.permis(v["source"], lien, v["source"]["type"] not in flux.TYPES):
                raise Erreur("cette source renvoie vers une adresse interdite")
            r = await client().get(lien, headers={"X-Api-Key": v["source"]["cle"]} if v["source"]["type"] == "prowlarr" and flux._hote(lien) == flux._hote(v["source"]["url"]) else {})
        except httpx.HTTPError as e:
            raise Erreur("l'indexeur ne donne pas le fichier (" + _masquer(e, v["source"]) + ")")
        if r.is_redirect:
            lien = urljoin(lien, r.headers["location"])
            continue
        if r.status_code >= 400:
            raise Erreur(f"l'indexeur refuse de donner le fichier (erreur {r.status_code})")
        try:
            v["contenu"] = {**torrent.lire(r.content), "octets": r.content}
        except (ValueError, KeyError, IndexError, TypeError, AttributeError):
            raise Erreur("l'indexeur n'a pas renvoyé un vrai fichier torrent")
        return v
    raise Erreur("trop de redirections")
