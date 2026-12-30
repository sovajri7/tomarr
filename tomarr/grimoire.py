"""Les réglages de Grimmory, tenus depuis Tomarr (admin seulement).

Rien n'est recopié ici : on lit ceux de Grimmory et on ne réécrit que ce qui change. Les clés d'accès aux sites restent chez lui :
Tomarr dit si une clé est posée, sait la remplacer, et ne la montre jamais."""
import threading

from fastapi import APIRouter, Body, Depends, HTTPException

from . import grimmory, identite
from .comptes import connecte

routes = APIRouter(dependencies=[Depends(connecte)])
_verrou = threading.Lock()

# nom ici -> (nom chez Grimmory à la lecture, nom à l'écriture)
OUI_NON = {"infos_depot": ("metadataDownloadOnBookdrop", "METADATA_DOWNLOAD_ON_BOOKDROP"), "infos_seules": ("autoBookSearch", "AUTO_BOOK_SEARCH"), "semblables": ("similarBookRecommendation", "SIMILAR_BOOK_RECOMMENDATION"),
           "opds": ("opdsServerEnabled", "OPDS_SERVER_ENABLED"), "komga": ("komgaApiEnabled", "KOMGA_API_ENABLED")}
NOMBRES = {"envoi_mo": ("maxFileUploadSizeInMb", "MAX_FILE_UPLOAD_SIZE_IN_MB", 10, 5000), "cache_mo": ("pdfCacheSizeInMb", "PDF_CACHE_SIZE_IN_MB", 256, 100_000)}
KOBO = {"kepub": ("convertToKepub", bool), "bd": ("convertCbxToEpub", bool), "bd_mo": ("conversionLimitInMbForCbx", (10, 1000)), "livre_mo": ("conversionLimitInMb", (10, 1000)),
        "qualite": ("conversionImageCompressionPercentage", (30, 100)), "cesure": ("forceEnableHyphenation", bool), "boutique": ("forwardToKoboStore", bool)}
ROGNE = {"hauteur": ("verticalCroppingEnabled", bool), "largeur": ("horizontalCroppingEnabled", bool), "malin": ("smartCroppingEnabled", bool)}
ECRIT = ("epub", "pdf", "cbx", "audiobook")
# ce qui se règle site par site ; « secret » : on l'écrit, on ne le relit jamais
SITES = {"google": ("Google Livres", {"apiKey": "secret", "language": 5}), "amazon": ("Amazon", {"domain": 10, "cookie": "secret"}), "appleBooks": ("Apple Books", {"country": 5}), "openLibrary": ("Open Library", {}),
         "goodReads": ("Goodreads", {}), "hardcover": ("Hardcover", {"apiKey": "secret"}), "comicvine": ("Comic Vine", {"apiKey": "secret"}), "ranobedb": ("RanobeDB", {}), "audible": ("Audible", {"domain": 10}),
         "douban": ("Douban", {}), "lubimyczytac": ("Lubimyczytać", {})}


def _lire(c):
    r = c.appel("GET", "/settings")
    if not isinstance(r, dict):
        raise grimmory.Erreur("Grimmory n'a pas donné ses réglages")
    return r


def _montrer(r):
    k, g, p, s = r.get("koboSettings") or {}, r.get("coverCroppingSettings") or {}, r.get("metadataPersistenceSettings") or {}, r.get("metadataProviderSettings") or {}
    o = p.get("saveToOriginalFile") or {}
    return {**{n: bool(r.get(c)) for n, (c, _) in OUI_NON.items()}, **{n: r.get(c) for n, (c, *_) in NOMBRES.items()}, "kobo": {n: k.get(c) for n, (c, _) in KOBO.items()}, "rogner": {n: bool(g.get(c)) for n, (c, _) in ROGNE.items()},
            "ecrire": {n: bool((o.get(n) or {}).get("enabled")) for n in ECRIT if n in o},
            "sites": [{"id": i, "nom": nom, "actif": bool((s.get(i) or {}).get("enabled")), "champs": {n: bool((s.get(i) or {}).get(n)) if t == "secret" else str((s.get(i) or {}).get(n) or "") for n, t in champs.items()},
                       "secrets": [n for n, t in champs.items() if t == "secret"]} for i, (nom, champs) in SITES.items()] if s else []}


def _valeur(v, regle):
    if regle is bool:
        if not isinstance(v, bool):
            raise HTTPException(400, "réglage incompris")
        return v
    try:
        return max(regle[0], min(regle[1], int(v)))
    except (TypeError, ValueError, OverflowError):
        raise HTTPException(400, "il faut un nombre")


def _partie(corps, table, actuel):
    if not isinstance(corps, dict) or not isinstance(actuel, dict) or not actuel:
        raise HTTPException(400, "réglage incompris")
    return {**actuel, **{table[n][0]: _valeur(v, table[n][1]) for n, v in corps.items() if n in table}}


def _changements(corps, r):
    """Ce qu'il faut écrire chez Grimmory, et rien d'autre."""
    l = [{"name": cle, "value": str(_valeur(corps[n], bool)).lower()} for n, (_, cle) in OUI_NON.items() if n in corps]
    l += [{"name": cle, "value": str(_valeur(corps[n], (a, b)))} for n, (_, cle, a, b) in NOMBRES.items() if n in corps]
    if "kobo" in corps:
        l.append({"name": "KOBO_SETTINGS", "value": _partie(corps["kobo"], KOBO, r.get("koboSettings"))})
    if "rogner" in corps:
        l.append({"name": "COVER_CROPPING_SETTINGS", "value": _partie(corps["rogner"], ROGNE, r.get("coverCroppingSettings"))})
    if "ecrire" in corps:
        p = r.get("metadataPersistenceSettings") or {}
        o = p.get("saveToOriginalFile") or {}
        if not isinstance(corps["ecrire"], dict) or not o:
            raise HTTPException(400, "réglage incompris")
        l.append({"name": "METADATA_PERSISTENCE_SETTINGS", "value": {**p, "saveToOriginalFile": {**o, **{n: {**(o.get(n) or {}), "enabled": _valeur(v, bool)} for n, v in corps["ecrire"].items() if n in ECRIT and n in o}}}})
    if "site" in corps:
        d, tous = corps["site"], r.get("metadataProviderSettings") or {}
        i = d.get("id") if isinstance(d, dict) else None
        if i not in SITES or not tous:
            raise HTTPException(400, "site inconnu")
        neuf = dict(tous.get(i) or {"enabled": False})
        if "actif" in d:
            neuf["enabled"] = _valeur(d["actif"], bool)
        for n, t in SITES[i][1].items():
            v = (d.get("champs") or {}).get(n) if isinstance(d.get("champs"), dict) else None
            if v is None or (t == "secret" and v == ""):  # laissé vide : la clé en place ne bouge pas
                continue
            neuf[n] = str(v).strip()[:4000 if t == "secret" else t]
        l.append({"name": "METADATA_PROVIDER_SETTINGS", "value": {**tous, i: neuf}})
    return l


def _avec(f):
    try:
        with grimmory.Client() as c:
            return f(c)
    except grimmory.Erreur as e:
        raise HTTPException(502, str(e))


@routes.get("/api/grimmory/reglages")
def lire():
    def f(c):
        r = _montrer(_lire(c))
        try:
            sante = c.appel("GET", "/libraries/health") or {}
        except grimmory.Erreur:  # l'état des dossiers est un plus : sans lui, les réglages s'ouvrent quand même
            sante = {}
        return {**r, "bibliotheques": [{"id": b["id"], "nom": b["nom"], "chemins": [x["chemin"] for x in b["chemins"]], "la": sante.get(str(b["id"]), True)} for b in c.bibliotheques()]}
    return _avec(f)


@routes.patch("/api/grimmory/reglages")
def changer(corps: dict = Body(...)):
    with _verrou:  # deux changements à la fois ne s'écrasent pas
        def f(c):
            l = _changements(corps, _lire(c))
            if not l:
                raise HTTPException(400, "rien à changer")
            c.appel("PUT", "/settings", json=l)
            return _montrer(_lire(c))
        r = _avec(f)
    identite.oublier()
    return r


@routes.post("/api/grimmory/relire/{i}")
def relire(i: int):
    """Grimmory reparcourt les dossiers d'une bibliothèque : ce qui a été ajouté ou retiré à la main y apparaît."""
    _avec(lambda c: c.appel("PUT", f"/libraries/{i}/refresh", patience=60))
    return {"ok": True}
