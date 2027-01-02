"""Serveur web de Tomarr."""
import asyncio
import base64
import contextlib
import hashlib
import json
import logging
import mimetypes
import os
import re
import secrets
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit

import anyio
import httpx
from fastapi import Body, Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from starlette.middleware.gzip import GZipMiddleware

from . import accueil as chez_toi
from . import adultes, apports, auteurs, autour, avance, avoir, base, bibliotheque, calendrier, carnet, comics, communaute, comparer, comptes, connus, conseils, demandes, envies, fichiers, flux, fonds, gestion, grimmory, grimoire, identite, indexeurs, inscription, installation, liens, liseuses, listes, livres, logos, manuel, miniatures, opds, parcourir, personnes, portraits, pose, qbit, rayons, soin, regles, relais, releve, relire, reponses, ronde, souhaits, sources, suivi, vf
from . import VERSION
from .comptes import connecte
from .texte import FORMATS, GENRES, PARLEES, cle_serie, debut, est_chapitre, sans_et

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)  # ses lignes contiendraient les clés API
STATIQUE = Path(__file__).parent / "static"
mimetypes.add_type("application/manifest+json", ".webmanifest")
FICHIERS = {f.name: f for f in sorted(STATIQUE.iterdir()) if f.is_file()}
# change dès qu'un fichier de l'interface change : aucun cache, même celui de Cloudflare, ne peut en servir un ancien
EDITION = hashlib.sha256(b"".join(n.encode() + f.read_bytes() for n, f in FICHIERS.items())).hexdigest()[:12]
def _avances(page):
    """Le navigateur apprend dès la page tous les modules dont il aura besoin, au lieu de les découvrir l'un après l'autre."""
    l = "".join(f'<link rel="modulepreload" href="{n}">\n' for n in sorted(FICHIERS) if n.endswith(".js") and n not in ("teinte.js", "app.js", "sw.js"))
    return page.replace("</head>", l + "</head>")


ACCUEIL = re.sub(r'(href|src)="(?!https?:)([\w.-]+)"', rf'\1="/v/{EDITION}/\2"', _avances(FICHIERS["index.html"].read_text()))
MASQUE = gestion.MASQUE
LIGNE = {"id": "ligne", "type": "ligne", "nom": "Lecture en ligne", "url": "", "cle": "", "admin": "", "ignores": [], "coupee": False}
LIBRE = {"id": "libre", "type": "libre", "nom": "Bibliothèques libres", "url": "", "cle": "", "admin": "", "ignores": [], "coupee": False}


def migrer():
    """Ce qu'une nouvelle version change une seule fois dans les réglages."""
    v = base.lire("version", 0)
    if v < 3:
        _vers_3()
    if v < 4:  # le rayon audio est passé au tamis : on oublie l'ancien, et les tomes comptés de travers
        base.executer("DELETE FROM cache WHERE cle LIKE 'rayon3 audio%' OR cle LIKE 'complet % akira'")
        base.ecrire("version", 4)
    if v < 5:  # Grimmory peut maintenant ranger ce qui attend encore dans le dossier de dépôt
        la = set(bibliotheque._attente() or ())
        for l in base.sql("SELECT id, detail FROM telechargements WHERE detail<>'[]' ORDER BY id"):
            for d in json.loads(l["detail"]):
                if d["nom"] in la:
                    grimmory.noter(l["id"], {**d, "chapitre": est_chapitre(d["source"].rsplit("/", 1)[-1])})
        base.ecrire("version", 5)
    if v < 6:
        _vers_6()
    if v < 7:  # trois séries avaient été prises pour une autre
        base.executer("DELETE FROM cache WHERE cle IN ('complet dessin demon slayer', 'complet dessin fairy tail', 'complet dessin parasite')")
        base.ecrire("version", 7)
    if v < 8:
        _vers_8()
    if v < 9:  # les rayons se relisent autrement, et les fausses couvertures d'Apple s'en vont
        base.executer("DELETE FROM cache WHERE cle>='rayon3 ' AND cle<'rayon3!'")
        base.sans_factices()
        if not base.sql("SELECT 1 FROM fonds LIMIT 1"):  # les éditeurs déjà relevés pour le calendrier se relisent une fois : c'est ce qui remplit le fonds
            base.executer("DELETE FROM cache WHERE cle='parutions relevés'")
        base.ecrire("version", 9)
    if v < 10:  # WEBTOON et MangaDex
        l = base.lire("indexeurs")
        if not any(s["type"] == "ligne" for s in l):
            base.ecrire("indexeurs", l + [LIGNE])
        for d in base.sql("SELECT id, connu, refus FROM demandes WHERE tomes='[]' AND voulus='[]' AND connu>0 AND id NOT IN (SELECT demande FROM telechargements WHERE demande IS NOT NULL)"):
            if any(int(m[1]) == d["connu"] for m in re.finditer(r"\d\s?[-~à]\s?0*(\d{1,4})(?!\d)", d["refus"])):  # des chapitres refusés, et comptés comme acquis
                base.executer("UPDATE demandes SET connu=0, prochain=0 WHERE id=?", d["id"])
        base.ecrire("version", 10)
    if v < 11:  # une connexion coupée avait été prise pour un disque plein
        base.executer("UPDATE telechargements SET etat='telechargement', message='' WHERE etat='erreur' AND message LIKE '%[SSL:%' AND id IN (SELECT telechargement FROM colis WHERE fait=0)")
        base.ecrire("version", 11)
    if v < 12:  # les vignettes floues s'en vont, et les séries prises comme webtoons le restent
        base.executer("DELETE FROM cache WHERE cle LIKE 'couverture %'")
        for l in base.sql("SELECT oeuvre FROM telechargements ORDER BY id"):
            soin.noter_sorte(json.loads(l["oeuvre"])["oeuvre"])
        base.ecrire("confort", {"couvertures": True, **base.lire("confort")})
        base.ecrire("version", 12)
    if v < 13:  # un torrent avec une seule source reste souvent bloqué, et prend la place des autres
        if (c := base.lire("choix"))["sources_min"] < 2:
            base.ecrire("choix", {**c, "sources_min": 2})
        for u in comptes.toutes():  # ceux qui lisaient Tomarr en français continuent, quelle que soit la langue de leur appareil
            comptes.poser(u["id"], prefs=json.dumps({**u["prefs"], "langue": u["prefs"].get("langue") or "fr"}, ensure_ascii=False))
        base.ecrire("version", 13)
    if v < 14:  # les couvertures et les conseils se choisissent autrement
        base.executer("DELETE FROM cache WHERE cle LIKE 'couverture2 %' OR cle LIKE 'rayon4 %' OR cle LIKE 'conseils %' OR cle LIKE 'autour2 %'")
        base.cache_serrer()
        base.ecrire("version", 14)
    if v < 15:
        _vers_15()


def _vers_15():
    """« Blake & Mortimer » et « Blake et Mortimer » sont la même série : les noms déjà retenus passent à la même écriture."""
    nu, avec = "replace(replace(cle, ' et ', ' '), ' and ', ' ')", "(cle LIKE '% et %' OR cle LIKE '% and %')"
    base.executer(f"UPDATE fonds SET cle={nu} WHERE {avec}")
    base.executer(f"UPDATE OR REPLACE envies SET cle={nu} WHERE {avec}")
    base.executer(f"UPDATE OR REPLACE soins SET cle={nu} WHERE {avec} AND (cle LIKE 'serie %' OR cle LIKE 'sorte %' OR cle LIKE 'pages %' OR cle LIKE 'chapitres %')")
    base.executer(f"UPDATE OR REPLACE cache SET cle={nu} WHERE {avec} AND (cle LIKE 'complet %' OR cle LIKE 'suites3 %')")
    for u in comptes.toutes():
        p = {k: {sans_et(c): x for c, x in v.items()} if k in ("ecartes", "discrets", "lecteurs") else v for k, v in u["prefs"].items()}
        if p != u["prefs"]:
            comptes.poser(u["id"], prefs=json.dumps(p, ensure_ascii=False))
    for k in ("partages", "complets", "complets_qui"):
        if p := base.lire(k, {}):
            base.ecrire(k, {sans_et(c): x for c, x in p.items()})
    if l := base.lire("reserves", []):  # une série pour adultes le reste
        base.ecrire("reserves", list(dict.fromkeys(map(sans_et, l))))
    base.ecrire("version", 15)


def _vers_8():
    """Tomarr s'ouvre à plusieurs. Le mot de passe unique devient le compte de l'admin, qui garde ses lectures, ses goûts et ses appareils connectés."""
    c, g = base.lire("compte"), base.lire("grimmory")
    if c and not comptes.toutes():
        a = base.lire("affichage", {}) or {}
        nom = " ".join((g.get("lecteur") or "").split())[:40]
        i = comptes.inserer(nom if len(comptes.norm(nom)) > 1 else "Admin", c["sel"], c["hash"], "admin", True, bool((base.lire("contenu", {}) or {}).get("adulte")), 0,
                            {"theme": a.get("theme") or "sombre", "masquer": bool(a.get("masquer")), "ecartes": base.lire("ecartes", {}) or {}})
        if g.get("lecteur") and g.get("lecteur_mdp"):
            base.executer("UPDATE utilisateurs SET grim_nom=?, grim_mdp=? WHERE id=?", g["lecteur"], g["lecteur_mdp"], i)
        base.executer("UPDATE sessions SET utilisateur=? WHERE utilisateur IS NULL", i)
    base.ecrire("grimmory", {k: x for k, x in g.items() if k not in ("lecteur", "lecteur_mdp")})
    x = base.lire("choix")
    mots = [{"mot": m.strip()[:60], "effet": e} for cle, e in (("aimes", "preferer"), ("bannis", "refuser")) for m in str(x.pop(cle, "") or "").split(",") if m.strip()]
    base.ecrire("choix", {**x, "mots": x["mots"] or mots})
    base.executer("DELETE FROM reglages WHERE cle IN ('compte', 'affichage', 'contenu', 'ecartes')")
    base.ecrire("version", 8)


def _vers_3():
    c, l = base.lire("choix"), base.lire("indexeurs")
    if c["langue"] == "fr":
        base.ecrire("choix", {**c, "langue": "fr-en"})
    if not any(s["type"] == "libre" for s in l):
        base.ecrire("indexeurs", l + [LIBRE])
    base.executer("DELETE FROM cache WHERE cle LIKE 'rayon %' AND cle<>'rayon frais'")


def _vers_6():
    """Les comics quittent les BD, chaque genre a sa bibliothèque Grimmory, et le PDF devient un format parmi d'autres."""
    c = base.lire("choix")
    if c.pop("pdf", True) is False:
        c["formats"] = {g: [f for f in l if f != "pdf"] for g, l in FORMATS.items()}
    base.ecrire("choix", c)
    g = base.lire("grimmory")
    a = {k: x for k, x in g["ranger"].items() if x}
    base.ecrire("grimmory", {**g, "ranger": {**{k: a["dessin"] for k in ("bd", "comic", "manga", "webtoon") if "dessin" in a}, **({"livre": a["texte"]} if "texte" in a else {}), **({"audio": a["audio"]} if "audio" in a else {})}})

    def trier(o):
        if o.get("genre") == "bd" and comics.est_comic(f"{o.get('serie') or ''} {o.get('titre') or ''}", o.get("auteurs"), o.get("resume") or ""):
            o["genre"] = "comic"
            return True
    for l in base.sql("SELECT id, oeuvre FROM demandes"):
        o = json.loads(l["oeuvre"])
        if trier(o):
            base.executer("UPDATE demandes SET oeuvre=? WHERE id=?", json.dumps(o, ensure_ascii=False), l["id"])
    for table, cle, champ in (("telechargements", "id", "oeuvre"), ("cache", "cle", "valeur")):
        for l in base.sql(f"SELECT {cle} c, {champ} v FROM {table}" + (" WHERE cle LIKE 'complet dessin %'" if table == "cache" else "")):
            d = json.loads(l["v"])
            if trier(d["oeuvre"]):
                base.executer(f"UPDATE {table} SET {champ}=? WHERE {cle}=?", json.dumps(d, ensure_ascii=False), l["c"])
    base.executer("DELETE FROM cache WHERE cle LIKE 'rayon3 bd%' OR cle LIKE 'rayon3 romans-graphiques%' OR cle LIKE 'rayon3 frais%' OR cle LIKE 'rayon3 completer%' OR cle LIKE 'frais %' OR cle='rayon frais'")
    for k, l in enumerate(base.sql("SELECT id FROM demandes ORDER BY id")):  # la première chasse aux meilleures versions se fait sans se presser
        base.executer("UPDATE demandes SET mieux=? WHERE id=?", time.time() + 3600 + 600 * k, l["id"])
    base.ecrire("version", 6)


@contextlib.asynccontextmanager
async def vie(app):
    sys.setswitchinterval(.001)  # beaucoup de petites réponses à la fois : aucune ne doit retenir les autres
    anyio.to_thread.current_default_thread_limiter().total_tokens = 120
    base.cx()
    carnet.ouvrir(asyncio.get_running_loop())
    carnet.noter("note", f"Tomarr {VERSION} démarre")
    migrer()
    installation.relier()
    if not comptes.toutes():
        logging.getLogger("uvicorn.error").warning("Premier compte, si tu le crées depuis internet / first account, if created from the internet : code %s", comptes.code_premier())
    asyncio.get_running_loop().run_in_executor(None, connus.charger)
    sources.rythme.set("fond")  # ce que Tomarr fait de lui-même passe après ceux qui sont devant leur écran
    connaitre = asyncio.create_task(asyncio.to_thread(fonds.chauffer))
    connaitre.add_done_callback(lambda t: t.cancelled() or t.exception())
    taches = [asyncio.create_task(f()) for f in (suivi.boucle, demandes.boucle, rayons.boucle, rayons.etageres, avance.boucle, grimmory.boucle, liens.boucle, soin.boucle, ronde.boucle, chez_toi.boucle, relais.boucle, miniatures.boucle, vf.boucle)]
    await asyncio.to_thread(bibliotheque.charger)
    await asyncio.to_thread(pose.reprendre)
    asyncio.get_running_loop().run_in_executor(None, fichiers.balayer)
    asyncio.get_running_loop().run_in_executor(None, _demandes)  # la page Demandes est prête avant qu'on l'ouvre
    liseuses.ouvrir_atelier()
    carnet.noter("note", "Tomarr est prêt")
    yield
    carnet.noter("note", "Tomarr s'arrête")
    for t in taches:
        t.cancel()
    await asyncio.to_thread(carnet.fermer)


app = FastAPI(title="Tomarr", docs_url=None, redoc_url=None, openapi_url=None, lifespan=vie, default_response_class=reponses.Reponse)


@app.exception_handler(envies.Plein)
async def trop_d_envies(requete, erreur):
    return JSONResponse({"detail": str(erreur)}, 409)


@app.exception_handler(OverflowError)
async def nombre_absurde(requete, erreur):
    """Un numéro que la base ne sait pas écrire ne désigne rien ici."""
    return JSONResponse({"detail": "Introuvable."}, 404)


@app.exception_handler(UnicodeEncodeError)
@app.exception_handler(httpx.InvalidURL)
async def texte_absurde(requete, erreur):
    """Une adresse impossible, ou un texte coupé au milieu d'un signe."""
    return JSONResponse({"detail": "Ce texte ne se lit pas." if isinstance(erreur, UnicodeEncodeError) else "Cette adresse n'est pas valide."}, 400)


@app.middleware("http")
async def entetes(req: Request, suite):
    if req.method not in ("GET", "HEAD") and req.headers.get("x-tomarr") != "1":
        return JSONResponse({"detail": "requête refusée"}, 403)
    r = await suite(req)
    r.headers.setdefault("Content-Security-Policy", "default-src 'self'; img-src 'self' data:; media-src 'self' blob:; style-src 'self' 'unsafe-inline'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
    r.headers["X-Content-Type-Options"] = "nosniff"
    r.headers["Referrer-Policy"] = "no-referrer"
    if req.url.path.startswith("/api"):
        r.headers["X-Edition"] = EDITION
        r.headers["Cross-Origin-Resource-Policy"] = "same-origin"  # un autre site ne montre pas nos couvertures avec le compte de qui le visite
    if comptes.en_https(req):
        r.headers["Cross-Origin-Opener-Policy"] = "same-origin"
    r.headers.setdefault("Cache-Control", "no-store")
    return r


class Peser:
    """Refuse les envois trop lourds avant de les garder en mémoire, même quand ils n'annoncent pas leur poids."""
    PORTE = ("/api/connexion", "/api/initialiser", "/api/invitation", "/api/inscription", "/api/oubli", "/opds", "/liseuse")

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, recevoir, envoyer):
        if scope["type"] != "http" or scope["method"] in ("GET", "HEAD"):
            return await self.app(scope, recevoir, envoyer)
        maxi = 20_000 if scope["path"].startswith(self.PORTE) else 13_000_000 if re.fullmatch(r"/api/livre/\d+/couverture", scope["path"]) else apports.MORCEAU + 1000 if re.fullmatch(r"/api/apports/[0-9a-f]{20}/\d+", scope["path"]) else 1_500_000
        vu, trop, parti = 0, False, False

        async def refuser():
            await JSONResponse({"detail": "Cet envoi est trop lourd."}, 413)(scope, recevoir, envoyer)
        annonce = next((v for k, v in scope["headers"] if k == b"content-length"), b"0")
        if not annonce.isdigit() or int(annonce) > maxi:
            return await refuser()

        async def compter():
            nonlocal vu, trop
            m = await recevoir()
            vu += len(m.get("body") or b"")
            if vu > maxi:
                trop = True
                return {"type": "http.disconnect"}
            return m

        async def rendre(m):
            nonlocal parti
            if trop and not parti:
                return
            parti = True
            await envoyer(m)
        try:
            await self.app(scope, compter, rendre)
        except Exception:
            if not trop:
                raise
        if trop and not parti:
            await refuser()


RE_NU = re.compile(r"\.(woff2|png)$|^/api/(couverture|image|logo)/|^/api/livre/\d+/(page|piece|son|fichier|couvertures|identites)\b|^/(opds|liseuse)/(livre|couverture)/")  # déjà serré, ou qui se lit par morceaux


class Compresser:
    """Compresse les réponses, sauf celles qui arrivent au fil de l'eau : la compression les retiendrait."""
    def __init__(self, app):
        self.nu, self.serre = app, GZipMiddleware(app, minimum_size=900, compresslevel=5)

    async def __call__(self, scope, recevoir, envoyer):
        nu = scope["type"] != "http" or scope["path"] in ("/api/recherche", "/api/versions", "/api/essai") or bool(RE_NU.search(scope["path"]))
        await (self.nu if nu else self.serre)(scope, recevoir, envoyer)


app.add_middleware(Compresser)
app.add_middleware(Peser)
app.add_middleware(carnet.Chrono)


for r in (personnes.routes, inscription.routes, chez_toi.routes, souhaits.routes, livres.routes, communaute.routes, listes.routes, identite.routes, grimoire.routes, liseuses.routes, opds.routes, liens.routes, apports.routes, comparer.routes, installation.routes, relire.routes):
    app.include_router(r)


# ---------- connexion ----------
def _lecture(req):
    """Où s'ouvre le lecteur de Grimmory : l'adresse choisie, sinon la même machine quand on vient par le réseau local."""
    g = base.lire("grimmory")
    if g.get("lecture") or not grimmory.actif():
        return g.get("lecture") or ""
    hote, u = req.url.hostname or "", urlsplit(g["url"])
    port = os.environ.get("TOMARR_GRIMMORY_PORT") if g["url"] == installation.adresse_grimmory() else None  # le port du serveur n'est pas toujours celui du conteneur
    return f"http://{hote}:{port or u.port or 80}" if re.fullmatch(r"[\d.]+|[^.]+", hote) else ""


@app.get("/api/etat")
async def etat(req: Request):
    u = await asyncio.to_thread(comptes.reconnaitre, req)
    l = await asyncio.to_thread(comptes.toutes)
    r = {"initialise": bool(l), "connecte": bool(u), "seul": len(l) < 2 and not base.sql("SELECT 1 FROM inscriptions LIMIT 1")}
    if not l:
        r["code"] = comptes.dehors(req)
    if not u and l:
        r.update(inscription=inscription.mode() != "ferme", courriel=inscription.par_courriel())
    if u:
        comptes.courant.set(u)
        r.update(moi=personnes.carte(u), photos=personnes.photos(u), ordre=parcourir.habitudes(), masquer=u["prefs"]["masquer"], theme=u["prefs"]["theme"], langue=u["prefs"]["langue"], livres=u["prefs"]["livres"] or regles.maison(), soutien=u["prefs"]["soutien"], ecran=comptes.ecran(u), indexeurs=bool(base.lire("indexeurs")), qbit=bool(base.lire("qbit").get("url")),
                 grimmory=grimmory.actif() and base.lire("grimmory")["auto"], lecture=_lecture(req) if u["niveau"] >= 3 else "", accueillir=u["niveau"] >= 3 and bool(base.lire("accueillir", False)), choisir=len(l) > 1 and not comptes.a_choisi(u),
                 version=VERSION, sure=a if (a := base.lire("adresse", "") or "").startswith("https://") else "")
    return r


# ---------- recherche ----------
def _marquer(l):
    u = comptes.moi()
    attendus = souhaits.attendus(u["id"]) if u and not u["direct"] else None
    noms = None  # qui l'a demandé : pour ceux qui s'occupent des demandes, et eux seuls
    for o in l:
        o.update(sources.nom_appris(o))
        s = avoir.situer(o) or o  # un album seul est peut-être le tome d'une série demandée
        d = demandes.trouver(s)
        o["demande"] = {"id": d["id"], "suivre": bool(d["suivre"]), "attend": bool(d["voulus"]) or not d["pret"], "priorite": d["priorite"]} if d else {"id": None, "suivre": False, "attend": True, "priorite": 1, "accord": True} if attendus and attendus & demandes.cles(s) else None
        if d and d["par"] and u and u["niveau"] >= comptes.MODERER:
            noms = noms or souhaits.nommer()
            o["demande"]["qui"] = noms(d["par"])
        o.setdefault("manque", None)
        avoir.marquer(o)
    return l


def _leger(l, commun=True):
    """Marque les œuvres et raccourcit leur résumé : une liste n'en affiche pas, et le texte entier revient avec la fiche.
    `commun` : elles sortent d'un catalogue. Ce qu'une personne a aimé, listé ou demandé n'entre pas dans la mémoire de tous."""
    if commun:
        connus.retenir(l)
    return envies.marquer(_marquer([{**o, "resume": debut(o["resume"], 240)} for o in l]))


def _plein(o):
    """Rend son résumé entier à une œuvre venue d'une liste."""
    if (p := connus.resume(o.get("id"))) and p.startswith((o.get("resume") or "").rstrip("…")[:200]):
        o["resume"] = p
    return o


@app.get("/api/parcourir", dependencies=[Depends(connecte)])
def carte(genre: str = "tout"):
    return parcourir.carte(genre)


@app.post("/api/ecarter", dependencies=[Depends(connecte)])
def ecarter(sorte: str = Body(), nom: str = Body(), genre: str = Body(""), oui: bool = Body(True)):
    if sorte not in ("idee", "serie", "astuce") or not nom.strip():
        raise HTTPException(400, "rien à écarter")
    parcourir.ecarter(sorte, genre, nom.strip()[:300], oui)
    return {"ok": True}


@app.get("/api/galerie", dependencies=[Depends(connecte)])
async def galerie(genre: str = "tout"):
    return {"auteurs": await portraits.galerie(genre)}


@app.get("/api/portrait", dependencies=[Depends(connecte)])
async def portrait(nom: str, famille: str = "", ref: str = ""):
    if not 2 < len(nom) < 90 or "|" in nom:
        return {"image": None}
    return {"image": (await portraits.chercher([nom])).get(nom) or (await portraits.dessinateur(nom, ref if ref.isdigit() and len(ref) < 10 else None) if famille == "dessin" else None)}


@app.get("/api/logo/{source}/{site}", dependencies=[Depends(connecte)])
async def logo(source: str, site: str):
    try:
        r = await asyncio.wait_for(logos.logo(source, site), 9)  # un site qui traîne garde son initiale
    except (indexeurs.Erreur, TimeoutError):
        r = None
    if not r:
        raise HTTPException(404, "pas de logo")
    return Response(r[1], media_type=r[0], headers={"Cache-Control": "private, max-age=604800"})


@app.get("/api/image", dependencies=[Depends(connecte)])
async def relayer(u: str, g: int = 0, s: str = ""):
    """Une image d'un catalogue, à la bonne taille. Ailleurs, seulement à une adresse que Tomarr a lui-même proposée : `s` est sa signature."""
    try:
        r = await relais.prendre(u, g, signe=relais.signee(u, s))
    except relais.PasEncore:
        raise HTTPException(503, "pas encore")
    if not r:  # un point vide : la page sait tout de suite qu'il est inutile de redemander
        return Response(POINT, media_type="image/gif", headers={"Cache-Control": "private, max-age=3600"})
    return Response(r[1], media_type=r[0], headers={"Cache-Control": "private, max-age=2592000, immutable"})


POINT = base64.b64decode("R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7")
COUVERTURES = anyio.CapacityLimiter(8)  # un mur entier de couvertures ne prend pas la place des autres réponses, et ménage Grimmory


@app.get("/api/couverture/{livre}", dependencies=[Depends(connecte)])
async def couverture(livre: int, v: str = "", g: int = 0):
    v = re.sub(r"\D", "", v)[:17]
    if base.lire("reserves", []) and any(f["id"] == livre and adultes.cacher(f) for f in bibliotheque._etat.get("fiches") or []):
        raise HTTPException(404, "pas de couverture")
    r = miniatures.en_main(livre, v, g) or await anyio.to_thread.run_sync(miniatures.prendre, livre, v, g, limiter=COUVERTURES)
    if not r:
        raise HTTPException(404, "pas de couverture")
    return Response(r[1], media_type=r[0], headers={"Cache-Control": "private, max-age=2592000, immutable" if v else "private, max-age=3600"})


@app.get("/api/rayon/{ident}", dependencies=[Depends(connecte)])
async def rayon(ident: str, page: int = 1):
    if ident in parcourir.MELANGES:
        r = await parcourir.melange(ident, max(1, min(page, 120)))
        return {**r, "oeuvres": await asyncio.to_thread(_leger, parcourir.a_montrer(r["oeuvres"]))}
    if ident not in rayons.RAYONS or ident in rayons.X.values() and not adultes.ouvert():
        raise HTTPException(404, "rayon inconnu")
    try:
        r = await rayons.rayon(ident, page)
    except sources.TropVite as e:
        raise HTTPException(503, "Ce rayon se prépare, il arrive.", headers={"Retry-After": str(int(e.secondes) + 1)})
    except Exception as e:
        logging.getLogger("tomarr").warning("rayon %s : %s", ident, type(e).__name__)
        raise HTTPException(502, "Ce rayon ne répond pas pour l'instant.")
    r = {**r, "oeuvres": await asyncio.to_thread(_leger, parcourir.a_montrer(r["oeuvres"]))}
    return r


@app.get("/api/auteur", dependencies=[Depends(connecte)])
async def auteur(nom: str, famille: str = "livre", ref: str = "", voix: bool = False, page: int = 1):
    """`page` 2 : ce que les catalogues numériques n'ont pas, et que les libraires ont."""
    if famille not in ("livre", "dessin", "audio") or not nom.strip() or len(nom) > 120:
        raise HTTPException(400, "auteur inconnu")
    if voix:
        try:
            l = await rayons.lus_par(nom)
        except Exception:
            raise HTTPException(502, "Impossible de lire la liste de ses lectures pour l'instant.")
        return {"nom": nom, "famille": "audio", "ref": None, "oeuvres": await asyncio.to_thread(_leger, l), "suivi": None}
    try:
        if famille != "audio":
            auteurs.preparer_papier(nom)
        ref, l = await auteurs.oeuvres(nom, famille, ref if ref.isdigit() else None, tout=True)
        if not l and famille == "dessin":
            ref, l = await auteurs.oeuvres(nom, "livre", tout=True)
    except Exception as e:
        logging.getLogger("tomarr").warning("auteur : %s", type(e).__name__)
        if page == 1:
            raise HTTPException(502, "Impossible de lire la liste de ses livres pour l'instant.")
        l = []
    if famille != "audio":  # ce que le fonds a gardé de lui
        l += [o for o in await asyncio.to_thread(fonds.de, nom) if o["id"] not in {x["id"] for x in l}]
        l = rayons._en_series(sources.numeroter(l))
    if page > 1:
        plus = await auteurs.papier(nom, l) if famille != "audio" else []
        if plus is None:
            raise HTTPException(503, "La Bibliothèque nationale tarde à donner la suite. Réessaie dans un instant.")
        return {"nom": nom, "famille": famille, "ref": ref, "oeuvres": await asyncio.to_thread(_leger, [o for o in plus if adultes.visible(o)]), "suivi": None}
    l = await asyncio.to_thread(_leger, [o for o in rayons._en_series(l) if adultes.visible(o)])
    c = " ".join(sorted(sources.norm(nom).split()))
    suivi_ = next((a["id"] for a in demandes.auteurs() if " ".join(sorted(sources.norm(a["nom"]).split())) == c and a["famille"] == famille), None)
    return {"nom": nom, "famille": famille, "ref": ref, "oeuvres": l, "suivi": suivi_}


_posees = {}  # la dernière question de chacun


@app.get("/api/recherche", dependencies=[Depends(connecte)])
async def recherche(q: str, genre: str = "tout", vite: bool = False):
    """Une ligne par étape : ce que Tomarr connaît déjà, puis chaque catalogue dès qu'il répond. `vite` s'arrête à la première."""
    if not q.strip() or len(q) > 200:
        raise HTTPException(400, "Écris un titre, un auteur ou un ISBN.")
    genre = genre if genre in GENRES else "tout"
    marquer = lambda rayons: {g: _leger(l) for g, l in rayons.items()}
    debut, qui_cherche = time.perf_counter(), comptes.moi()["id"]
    _posees[qui_cherche] = (q, debut)

    async def flux():
        numero = sources.identifiant(q)
        l, gens = ({}, []) if numero else await asyncio.to_thread(lambda: (marquer(connus.trouver(q, genre)), auteurs.trouver(q)))
        yield json.dumps(relais.avec_aspects({"rayons": l, "auteurs": gens, "numero": None, "pannes": [], "reste": 1, "provisoire": True}), ensure_ascii=False) + "\n"
        if vite:
            return
        qui = None if numero else asyncio.create_task(auteurs.chercher(q))
        try:
            premier = None
            async for r in sources.chercher(q, genre):
                premier = premier or time.perf_counter() - debut
                r["rayons"] = await asyncio.to_thread(marquer, r["rayons"])
                if qui and qui.done() and not qui.exception():
                    r["auteurs"], qui = qui.result(), None
                yield json.dumps(relais.avec_aspects(r), ensure_ascii=False) + "\n"
            if qui:  # les noms arrivent parfois après les livres
                try:
                    r["auteurs"] = await asyncio.wait_for(qui, 10)
                    yield json.dumps(relais.avec_aspects(r), ensure_ascii=False) + "\n"
                except Exception as e:
                    logging.getLogger("tomarr").info("auteurs : %s", type(e).__name__)
            if _posees.get(qui_cherche) == (q, debut):  # pas une question encore en train de s'écrire
                n = {g: len(l) for g, l in r["rayons"].items() if l}
                carnet.noter("recherche", f"« {q} » : {f'{t} résultat' + 's' * (t > 1) if (t := sum(n.values())) else 'rien'}", rien=not n or None, categories=n, dans=genre if genre != "tout" else None, auteurs=[x["nom"] for x in r.get("auteurs") or []][:4], muets=r.get("pannes"),
                             premier=round((premier or 0) * 1000), ms=round((time.perf_counter() - debut) * 1000))
        except Exception as e:
            logging.getLogger("tomarr").warning("recherche : %s", type(e).__name__)
            yield json.dumps({"erreur": "La recherche n'a pas abouti. Réessaie dans un instant."}) + "\n"
    return StreamingResponse(flux(), media_type="application/x-ndjson", headers={"X-Accel-Buffering": "no", "Cache-Control": "no-store"})


@app.get("/api/liens", dependencies=[Depends(connecte)])
async def ailleurs(id: str):
    """Où lire une série chez son éditeur. Une panne du catalogue ne dit rien, elle ne casse rien."""
    try:
        return await sources.liens(id)
    except (httpx.HTTPError, ValueError, KeyError):
        return []


@app.post("/api/catalogue", dependencies=[Depends(connecte)])
async def au_catalogue(titre: str = Body(), auteurs: str = Body(""), genre: str = Body("livre"), isbn: str = Body("")):
    """Un livre qu'aucun catalogue ne connaît : son titre suffit pour pouvoir le demander. Il n'entre dans la recherche de tous que de la main d'un modérateur."""
    titre, noms = " ".join(titre[:400].split())[:200], [x for x in (" ".join(a.split())[:80] for a in re.split(r"[,;&]", auteurs[:400])) if x][:6]
    i = sources.isbn13(isbn[:40]) if isbn.strip() else None
    if genre not in GENRES or genre == "tout" or not re.search(r"\w", titre):
        raise HTTPException(400, "Il faut au moins un titre.")
    if isbn.strip() and not i:
        raise HTTPException(400, "Un des chiffres de l'ISBN ne va pas avec les autres.")
    if i:  # son numéro suffit peut-être : un catalogue qui le connaît le décrit mieux que nous
        with contextlib.suppress(Exception):
            async with asyncio.timeout(7):
                async for r in sources.chercher(i):
                    if l := [o for x in r["rayons"].values() for o in x]:
                        return {"oeuvre": _leger(l[:1])[0]}
    o = await asyncio.to_thread(fonds.a_la_main, titre, noms, genre, i, comptes.moi()["niveau"] >= comptes.MODERER)
    return {"oeuvre": _leger([o], False)[0]}


@app.post("/api/fiche", dependencies=[Depends(connecte)])
async def fiche(oeuvre: dict = Body(), rapide: bool = Body(False)):
    sources.tiede.set(d_hier := [] if rapide else None)
    o = _plein(sources.nettoyer(oeuvre))
    o, tomes = await avance.lire(o, *((2.5, 2.5 if o["serie"] else 1) if rapide else (20, 10)))  # d'un livre seul, la BnF ne donne que l'éditeur et l'ISBN : la page n'attend pas après eux
    partiel = o.pop("partiel") or bool(d_hier)  # la page reposera la question, sans faire attendre personne
    numero = None
    if o["serie"] and not o["est_serie"] and o["genre"] != "audio" and o["numero"] is not None and len(tomes) > 1:  # un tome ouvert seul : sa fiche est celle de la série, posée sur lui
        numero, premier = o["numero"], tomes[0]
        if t := next((t for t in tomes if t["numero"] == numero), None):
            t["resume"], t["image"] = max(t["resume"], o["resume"], key=len), t["image"] or o["image"]
        o = {**o, "est_serie": True, "titre": o["serie"], "numero": None, "isbn13": None, "id": "serie:" + o["id"].removeprefix("serie:"), "resume": premier["resume"] or o["resume"], "image": premier["image"] or o["image"], "pages": None, "date": None}
    p = await asyncio.to_thread(avoir.eus, o, None, False, tomes)
    b = await asyncio.to_thread(demandes.deposes, o)
    await asyncio.to_thread(lambda: envies.marquer(_marquer([o])))
    d = demandes.lire(o["demande"]["id"]) if o["demande"] and o["demande"]["id"] else None
    if o["est_serie"] and o["genre"] != "audio" and tomes and not partiel:  # la liste qu'on vient de lire est plus fraîche que celle qu'on gardait
        jour = time.strftime("%Y-%m-%d")
        m = avoir.manquants(o, p | b, [t["numero"] for t in tomes if (t["date"] or "") <= jour]) if p or b or avoir.reperer(o) else None
        o["complet"], o["reste"] = m == [] and avoir.reperer(o) is not False, len(m or [])
        o["double"] = m == [] and bool(p) and bibliotheque.edition(avoir.noms_de(o))
    o["choisi"] = avoir.reperer(o)
    tiens = await asyncio.to_thread(bibliotheque.exemplaires, o)
    if p and not tiens and (bloc := await asyncio.to_thread(avoir.d_un_bloc, o, tomes)):  # un seul fichier les contient tous
        tiens = {n: bloc[0] for n in bloc[1]}
    rangs = sorted(n for n in tiens if n is not None)
    if o["est_serie"] and o["genre"] != "audio" and rangs and (o.get("double") or not tomes):  # une intégrale a ses propres numéros, et certaines séries ne sont dans aucun catalogue
        tomes = [{**sources.tome(n), "titre": tiens[n]["titre"] if sources.norm(o["serie"]) not in sources.norm(tiens[n]["titre"]) else ""} for n in rangs]
    if o["est_serie"] and tomes and not o.get("double"):  # un tome que tu as déjà et que les catalogues ne connaissent pas
        connus_ = {t["numero"] for t in tomes}
        tomes = sorted(tomes + [sources.tome(n) for n in p | b if n not in connus_], key=lambda t: t["numero"])
    for t in tomes:
        t["possede"] = t["numero"] in p or o.get("double", False)
        t["depose"] = t["numero"] in b and not t["possede"]
        t["demande"] = bool(d) and t["numero"] in d["voulus"]
    for t in tomes:
        f = tiens.get(t["numero"])
        sienne = parcourir.image(f) if f and f.get("couv") else None  # celle que tu as sous les yeux ailleurs, et de la bonne édition
        t["lire"], t["image"], t["secours"] = parcourir.lire(f), sienne or t["image"], t["image"] if sienne else None
    relais.prevoir([t["image"] for t in tomes], devant=True)
    o["lire"] = parcourir.lire(tiens.get(None))
    return {"oeuvre": o, "tomes": tomes, "auteurs": _suivis(o), "partiel": partiel, "numero": numero}


def _suivis(o):
    """Lesquels de ces auteurs sont suivis."""
    c = lambda n: " ".join(sorted(sources.norm(n).split()))
    l = {c(a["nom"]): a["id"] for a in demandes.auteurs()}
    return {n: l.get(c(n)) for n in o["auteurs"]}


@app.post("/api/autour", dependencies=[Depends(connecte)])
async def autour_(oeuvre: dict = Body(), quoi: str = Body("auteur")):
    """Les autres volumes et les autres livres du même auteur, ou ce qui lui ressemble."""
    if quoi not in ("auteur", "genre"):
        raise HTTPException(400, "rien à chercher")
    try:
        r = await autour.de(_plein(sources.nettoyer(oeuvre)), quoi)
    except Exception as e:
        logging.getLogger("tomarr").warning("autour : %s", type(e).__name__)
        raise HTTPException(502, "Impossible de trouver des livres proches pour l'instant.")
    return {k: await asyncio.to_thread(_leger, l) for k, l in r.items()}


@app.post("/api/versions", dependencies=[Depends(connecte)])
async def versions(oeuvre: dict = Body(), numero: float | None = Body(None), texte: str = Body(""), tout: bool = Body(False), sous_titre: str = Body("")):
    oeuvre, numero = sources.nettoyer(oeuvre), _tome(numero)
    texte = (texte.strip() or indexeurs.requetes(oeuvre, numero))[:200]

    async def flux():
        yield json.dumps({"type": "texte", "texte": texte}) + "\n"
        async for e in indexeurs.chercher(regles.voulue(oeuvre), numero, texte, tout, sous_titre[:200]):
            yield json.dumps(e, ensure_ascii=False) + "\n"
        yield json.dumps({"type": "fin"}) + "\n"
    return StreamingResponse(flux(), media_type="application/x-ndjson", headers={"X-Accel-Buffering": "no", "Cache-Control": "no-store"})


@app.post("/api/fouiller", dependencies=[Depends(connecte)])
async def fouiller(texte: str = Body(), genre: str = Body(""), oeuvre: dict | None = Body(None)):
    """Une recherche à la main sur toutes les sources. Chaque version arrive avec l'œuvre qu'elle contient."""
    if not texte.strip():
        raise HTTPException(400, "Écris ce que tu cherches.")
    voulue = sources.nettoyer(oeuvre) if oeuvre else None

    async def flux():
        async for e in manuel.chercher(texte, genre if genre in GENRES else "", voulue if voulue and voulue["titre"] else None):
            if e["type"] == "oeuvres":
                l = await asyncio.to_thread(_leger, list(e["oeuvres"].values()), False)
                e = {**e, "oeuvres": dict(zip(e["oeuvres"], l))}
            yield json.dumps(e, ensure_ascii=False) + "\n"
        yield json.dumps({"type": "fin"}) + "\n"
    return StreamingResponse(flux(), media_type="application/x-ndjson", headers={"X-Accel-Buffering": "no", "Cache-Control": "no-store"})


@app.get("/api/versions/{vid}/contenu", dependencies=[Depends(connecte)])
async def contenu(vid: str, serie: str = ""):
    try:
        v = await indexeurs.recuperer(vid)
    except indexeurs.Erreur as e:
        raise HTTPException(502, str(e))
    o = await manuel.cible(v)
    return await asyncio.to_thread(manuel.contenu, v, "" if o is not v.get("pour") else serie[:300], await manuel.tomes_de(o), o)


@app.post("/api/telecharger", dependencies=[Depends(connecte)])
async def telecharger(version: str = Body(), oeuvre: dict | None = Body(None), tomes: list = Body([]), numero: float | None = Body(None), fichiers: list[int] | None = Body(None), titre: str = Body(""), genre: str = Body("")):
    """Prend une version choisie à la main. `numero` : le tome de la page ouverte, une indication ; ce que disent le nom et les fichiers passe avant."""
    numero = _tome(numero)
    try:
        v = await indexeurs.recuperer(version)
        c = v["contenu"]
        if fichiers is not None:
            connus = {f["index"] for f in c["fichiers"] or []}
            fichiers = sorted(set(fichiers) & connus) or None
        o = sources.nettoyer(oeuvre) if oeuvre else manuel.sans_fiche(v, titre, genre)
        if o["genre"] not in GENRES or not o["titre"]:
            raise HTTPException(400, "Donne un titre et une catégorie.")
        serie, livres = await manuel.livres_audio(v, o, fichiers) if o["genre"] == "audio" and c["fichiers"] else ("", [])
        parts = [] if livres else await manuel.parts(v, o, numero, fichiers, _tomes(tomes))
        neuf = await suivi.lancer(c, fichiers)
    except (indexeurs.Erreur, qbit.Erreur) as e:
        raise HTTPException(502, str(e))
    if livres:  # un lot de livres audio : chacun arrive pour lui-même, sous sa fiche
        l = [suivi.ajouter(c["hash"], x, [], None, {**v, "choisie": True}, index, demande=d["id"] if (d := demandes.trouver(x)) else None) for x, index in livres]
        x = livres[0][0]
        return {"id": l[0], "neuf": neuf, "oeuvre": {"titre": x["titre"] if len(l) == 1 else serie, "serie": x["serie"] if len(l) == 1 else serie, "genre": "audio"}, "tomes": sorted(x["numero"] for x, _ in livres if x["numero"] is not None), "livres": len(l)}
    r = []
    for (o, numero, dedans, tomes), index in parts:  # un lot de plusieurs séries : chacune arrive pour elle-même
        d = demandes.trouver(o)
        r.append({"id": suivi.ajouter(c["hash"], o, tomes, numero, {**v, "choisie": True}, index, demande=d["id"] if d else None, attendus=manuel.attendus(d, numero, dedans)), "oeuvre": {k: o[k] for k in ("titre", "serie", "genre")}, "tomes": sorted(dedans)})
    return {**r[0], "neuf": neuf, "autres": len(r) - 1}


# ---------- demandes et suivis ----------
def _nombre(n):
    if sources.nombre_vrai(n, 0, 5000) is None:
        raise HTTPException(400, "tome inconnu")
    return int(n) if n == int(n) else n


def _tome(n):
    return None if n is None else _nombre(n)


def _tomes(l):
    """Les tomes d'une série tels que le navigateur les renvoie : un numéro, et de courts textes."""
    r = []
    for t in l[:2000]:
        if isinstance(t, dict) and (t.get("numero") is None or sources.nombre_vrai(t["numero"], 0, 5000) is not None):
            r.append({**sources.tome(t.get("numero")), **{k: v[:4000 if k == "resume" else 300] for k, v in t.items() if k in ("titre", "isbn13", "editeur", "date", "resume") and isinstance(v, str)},
                      **{k: v for k, v in t.items() if k in ("annee", "pages") and (isinstance(v, str) and len(v) < 20 or sources.nombre_vrai(v) is not None)}, "image": sources.image_sure(t.get("image"))})
    return r


@app.get("/api/compte", dependencies=[Depends(connecte)])
def compte():
    """Le badge du menu : ce qui attend ta décision, et ce qui est en train d'arriver. Pour un ami : ce qui est arrivé pour lui."""
    u = comptes.moi()
    if u["niveau"] < comptes.MODERER:
        return {"decider": 0, "nouvelles": souhaits.nouvelles(u["id"]), "route": 0}
    decider = sum(any(not p.get("ok") for p in json.loads(l["propose"])) for l in base.sql("SELECT propose FROM demandes WHERE propose<>'[]'"))
    decider += base.sql("SELECT count(*) n FROM (SELECT DISTINCT telechargement, message FROM depots WHERE etat IN ('choix','erreur'))")[0]["n"] + base.sql("SELECT count(*) n FROM telechargements WHERE etat='erreur'")[0]["n"]
    decider += base.sql("SELECT count(*) n FROM souhaits WHERE etat='attente'")[0]["n"]
    if u["niveau"] > comptes.MODERER:
        decider += len(ronde.a_voir())
    return {"decider": decider, "nouvelles": 0, "route": base.sql("SELECT count(*) n FROM telechargements WHERE etat IN ('telechargement','preparation')")[0]["n"]}


@app.get("/api/demandes", dependencies=[Depends(connecte)])
def liste_demandes(req: Request):
    return reponses.garder(req, "demandes" if _admin() else "demandes, modérateur", _etat_demandes(), _demandes)


def _admin():
    return (comptes.courant.get() or {"niveau": 0})["niveau"] > comptes.MODERER


def _etat_demandes():
    """Tout ce dont dépend la page des demandes. La minute, pour les liens et les dates qui n'ont pas de compteur."""
    return (*base.version("veilles", "demandes", "telechargements", "depots", "souhaits", "auteurs", "reglages", "utilisateurs", "complet"), parcourir.etat_collection(), frozenset(demandes._occupes), tuple(demandes.en_file()), int(time.time() / 60), ronde._etat["v"])


def _langues(d):
    """Celle où on la veut, celle de secours que l'on propose, et si cette dernière vient des réglages de la maison."""
    veut, repli, maison = demandes._langue(d), demandes.en_repli(d), regles.langues(regles.pour(d["oeuvre"]["genre"])["langue"])
    return {"veut": veut, "anglais": repli, "jamais": bool(repli) and maison == [veut, repli], "releve": bool(repli) and bool(regles.ameliorer()["langue"]) and d["oeuvre"]["genre"] != "audio"}


def _visages(d):
    """Ce que montre la carte : le premier tome attendu, sinon le premier que tu as. L'affiche du catalogue, souvent japonaise, ne vient qu'après."""
    o, par = d["oeuvre"], {x["numero"]: x.get("image") for x in d["tomes"]}
    l = [(u := par.get(n)) and relais.forme(u) != 0 and u for n in d["voulus"][:6]] if o["est_serie"] else []
    sienne = [o.get("image")] if o.get("source") != "AniList" else []  # l'image d'un libraire ou de la BnF est celle du livre français
    return [u for u in dict.fromkeys([*l[:1], avoir.visage(o), *sienne, *l[1:], o.get("image")]) if u]


def _demandes(a_trancher=False):
    """`a_trancher` : seulement celles qui attendent une réponse, pour l'accueil."""
    t, r, noms, file = time.strftime("%Y-%m-%d"), [], souhaits.nommer(), {i: k for k, i in enumerate(demandes.en_file(), 1)}
    actifs = {}
    for l in base.sql("SELECT id, demande, etat, progres, attendus, message, muet, version FROM telechargements WHERE demande IS NOT NULL AND etat IN ('telechargement','preparation')"):
        actifs.setdefault(l["demande"], []).append({"id": l["id"], "etat": l["etat"], "progres": l["progres"], "message": l["message"], "muet": bool(l["muet"]), "attendus": [n for n in json.loads(l["attendus"]) if n is not None], "titre": json.loads(l["version"])["titre"]})
    for d in demandes.partagees():
        if a_trancher and all(p.get("ok") for p in d["propose"]):
            continue
        o, nums = d["oeuvre"], [x["numero"] for x in d["tomes"]]
        a = demandes.acquis(o, tomes=d["tomes"]) if o["est_serie"] else set()
        faces = _visages(d)
        r.append({"id": d["id"], "oeuvre": {k: o[k] for k in o if k != "resume"}, "image": next(iter(faces), None), "secours": faces[1:], "voulus": [n for n in d["voulus"] if n is not None], "attend": bool(d["voulus"]), "total": len(nums), "eus": len([n for n in nums if n in a]), "chapitres": bibliotheque.en_chapitres(o),
                  "suivre": bool(d["suivre"]), "pret": bool(d["pret"]), "message": d["message"], "prochain": d["prochain"], "cherche": d["id"] in demandes._occupes, "file": file.get(d["id"]), "telechargements": actifs.get(d["id"], []),
                  "propose": [p for p in d["propose"] if not p.get("ok")], "faible": d["faible"] if d["voulus"] else [], "cree": d["cree"], "essais": d["essais"],
                  "avenir": [{"numero": x["numero"], "date": x["date"]} for x in d["tomes"] if (x.get("date") or "") > t][:3],
                  "officiel": next(iter(sources.liens_connus(o["id"])), None), "priorite": d["priorite"], "langue": d["langue"], **_langues(d), "etape": demandes.etape(d, actifs.get(d["id"])), "qui": noms(d["par"])})
    return {"demandes": r, "auteurs": [{**{k: v for k, v in a.items() if k != "par"}, "qui": noms(a["par"])} for a in demandes.auteurs()], "veilles": liens.veilles(), "auto": base.lire("choix")["auto"], "ronde": ronde.a_voir() if _admin() else []}


@app.post("/api/demandes", dependencies=[Depends(connecte)])
def demander(oeuvre: dict = Body(), choix: str = Body("tout"), numeros: list = Body([]), suivre: bool = Body(False), suivre_auteurs: list[str] = Body([]), priorite: int | None = Body(None)):
    o = sources.nettoyer(oeuvre)
    if o["genre"] not in GENRES or not o["titre"] or choix not in ("tout", "futurs", "liste", "aucun"):
        raise HTTPException(400, "œuvre inconnue")
    _plein(o)
    u = comptes.moi()
    for n in suivre_auteurs[:4] if u["niveau"] >= comptes.MODERER else ():
        if n in o["auteurs"]:
            demandes.suivre_auteur(n, demandes.famille(o["genre"]), o["refs"].get(n), [u["id"]])
    if choix == "aucun":
        return {"id": None}
    if not suivre and choix == "tout" and avoir.marquer({**o})["complet"]:
        raise HTTPException(409, "Tu as déjà tout.")
    return souhaits.demander(u, o, choix, [_nombre(n) for n in numeros[:2000]], suivre, priorite if priorite in (0, 1, 2) else None)


@app.post("/api/complet", dependencies=[Depends(connecte)])
def dire_complet(oeuvre: dict = Body(), complet: bool | None = Body(None)):
    """« J'ai tout » ou « il m'en manque » : ta parole passe avant le calcul. None rend la main à Tomarr."""
    o = sources.nettoyer(oeuvre)
    if o["genre"] not in GENRES or not o["titre"]:
        raise HTTPException(400, "œuvre inconnue")
    c, d = avoir.cles_choix(o), base.lire("complets", {})
    d = {k: v for k, v in d.items() if k not in c}
    if complet is not None:
        d[c[0]] = complet
    base.ecrire("complets", d)
    if complet is not None and o["est_serie"]:  # « j'ai tout » vaut pour cette série, pas pour une autre du même nom
        base.ecrire("complets_qui", {**{k: v for k, v in base.lire("complets_qui", {}).items() if k in d}, c[0]: {k: o[k] for k in ("id", "genre", "auteurs")}})
    if complet and (x := demandes.trouver(o)):
        demandes.maj(x["id"], voulus=[], propose=[], message="")
    return {"ok": True}


@app.patch("/api/demandes/{i}", dependencies=[Depends(connecte)])
async def modifier(i: int, suivre: bool | None = Body(None), priorite: int | None = Body(None), langue: str | None = Body(None), par: list[int] | None = Body(None)):
    if not (d := demandes.lire(i)):
        raise HTTPException(404, "cette demande n'existe plus")
    if par is not None:  # dire qui l'a demandée, à la place de quelqu'un d'autre : à l'admin seulement
        if not _admin():
            raise HTTPException(403, "réservé à l'admin")
        souhaits.signer(d, par)
        return {"ok": True}
    demandes.toucher(i)
    if suivre is not None:
        demandes.maj(i, suivre=suivre, **({"prochain": 0} if suivre else {}))
        demandes._reveil.set()
    if langue == "" or langue in PARLEES:  # « en français seulement », ou comme dans les réglages
        demandes.maj(i, langue=langue, prochain=0, message="")
        demandes._reveil.set()
    if priorite in (0, 1, 2):
        demandes.maj(i, priorite=priorite)
        hashes = [l["hash"] for l in base.sql("SELECT hash FROM telechargements WHERE demande=? AND etat='telechargement' AND hash NOT LIKE 'direct-%'", i)]
        if hashes and priorite != 1:
            with contextlib.suppress(qbit.Erreur):
                async with qbit.Client() as q:
                    await q.rang("|".join(hashes), priorite)
    return {"ok": True}


@app.post("/api/demandes/{i}/refuser", dependencies=[Depends(connecte)])
def refuser(i: int, signature: str = Body("", embed=True)):
    """La version proposée ne convient pas : Tomarr l'oublie et continue de chercher. `signature` : seulement celle-là."""
    if not demandes.lire(i):
        raise HTTPException(404, "cette demande n'existe plus")
    demandes.refuser(i, signature or None)
    return {"ok": True}


@app.post("/api/demandes/{i}/a-part", dependencies=[Depends(connecte)])
async def prendre_a_part(i: int, signature: str = Body(), fin: bool = Body(False)):
    """Ce n'est pas le livre demandé, mais tu le veux aussi : il a sa propre demande, et celle-ci continue, sauf s'il te suffit."""
    if not demandes.lire(i):
        raise HTTPException(404, "cette demande n'existe plus")
    if not (r := await demandes.a_part(i, signature, fin)):
        raise HTTPException(409, "cette proposition n'est plus là")
    return r


@app.post("/api/demandes/refuser", dependencies=[Depends(connecte)])
def refuser_ensemble(ids: list[int] = Body(embed=True)):
    """Tout refuser d'un seul geste."""
    for i in ids[:300]:
        if demandes.lire(i):
            demandes.refuser(i)
    return {"ok": True}


@app.post("/api/demandes/retirer", dependencies=[Depends(connecte)])
def retirer_ensemble(ids: list[int] = Body(), qui: str = Body("")):
    """Retirer d'un seul geste toutes celles qui sont à l'écran. `qui` : celles de cette personne ; ce que quelqu'un d'autre attend aussi reste cherché pour lui."""
    u = comptes.par_nom(qui) if qui else None
    if qui and not u:
        raise HTTPException(404, "ce compte n'existe plus")
    la = {p["id"] for p in comptes.toutes()}
    for i in ids[:1000]:
        if u and (d := demandes.lire(i)) and (la & set(d["par"])) - {u["id"]}:
            demandes.maj(i, par=[x for x in d["par"] if x != u["id"]])
        else:
            oublier_demande(i)
    return {"ok": True}


@app.post("/api/demandes/{i}/chercher", dependencies=[Depends(connecte)])
def chercher_demande(i: int, forcer: bool = Body(False), signature: str = Body(""), fin: bool = Body(False)):
    if not demandes.lire(i):
        raise HTTPException(404, "cette demande n'existe plus")
    demandes.relancer(i, forcer, signature or None, fin)
    return {"ok": True}


@app.delete("/api/demandes/{i}", dependencies=[Depends(connecte)])
def oublier_demande(i: int):
    demandes.oublier(i)
    return {"ok": True}


@app.post("/api/auteurs", dependencies=[Depends(connecte)])
def suivre_auteur(nom: str = Body(), famille: str = Body("livre"), ref: str | int | None = Body(None)):
    if famille not in ("livre", "dessin", "audio") or not sources.mots(nom) or len(nom) > 120:
        raise HTTPException(400, "auteur inconnu")
    return {"id": demandes.suivre_auteur(nom, famille, ref if str(ref or "").isdigit() else None, comptes.en_mon_nom())}


@app.delete("/api/auteurs/{i}", dependencies=[Depends(connecte)])
def oublier_auteur(i: int):
    base.executer("DELETE FROM auteurs WHERE id=?", i)
    return {"ok": True}


# ---------- téléchargements ----------
@app.get("/api/telechargements", dependencies=[Depends(connecte)])
def telechargements(req: Request):
    return reponses.garder(req, "telechargements", (*base.version("telechargements", "depots"), parcourir.etat_collection(), comparer.prets()), suivi.liste)


@app.post("/api/telechargements/{i}/reessayer", dependencies=[Depends(connecte)])
def reessayer(i: int):
    if i in suivi._en_cours:
        raise HTTPException(409, "ce livre est déjà en préparation")
    base.executer("UPDATE telechargements SET etat='telechargement', message='', cree=?, vide=0 WHERE id=? AND etat IN ('erreur','termine')", time.time(), i)
    return {"ok": True}


@app.delete("/api/telechargements/{i}", dependencies=[Depends(connecte)])
def retirer(i: int):
    if i in suivi._en_cours and not base.sql("SELECT 1 FROM colis WHERE telechargement=? LIMIT 1", i):  # une série prise en ligne, elle, s'arrête au chapitre en cours
        raise HTTPException(409, "ce livre est en préparation, attends la fin")
    for t in base.sql("SELECT demande, signature, etat FROM telechargements WHERE id=? AND (etat='erreur' OR id IN (SELECT telechargement FROM colis) AND etat='telechargement')", i):
        demandes.refuser_version(t["demande"], t["signature"])
        if t["etat"] == "erreur":  # une autre version, tout de suite
            demandes.echec(t["demande"])
    suivi.oublier(i)
    return {"ok": True}


@app.post("/api/telechargements/vider", dependencies=[Depends(connecte)])
def vider(ids: list[int] = Body(embed=True)):
    """Retire de la liste ce qui est arrivé, d'un seul geste."""
    for i in ids[:500]:
        if i not in suivi._en_cours and base.sql("SELECT 1 FROM telechargements WHERE id=? AND etat='termine'", i):
            suivi.oublier(i)
    return {"ok": True}


@app.post("/api/depots/trancher", dependencies=[Depends(connecte)])
def trancher(nom: str = Body(), geste: str = Body(), livre: int | None = Body(None), numero: float | None = Body(None)):
    if geste not in ("ranger", "jeter", "remplacer"):
        raise HTTPException(400, "geste inconnu")
    if geste == "remplacer" and livre not in {f["id"] for f in comparer.freres(*comparer._depot(nom))}:  # on n'efface que le livre auquel celui-ci a été comparé
        raise HTTPException(409, "Ce livre n'est plus celui que ce fichier répète. Rouvre la comparaison.")
    try:
        avant, n = [dict(l) for l in base.sql("SELECT d.message, d.numero, t.demande, t.signature, t.oeuvre FROM depots d JOIN telechargements t ON t.id=d.telechargement WHERE d.nom=?", nom)], _tome(numero)
        if n is not None and any(n != t["numero"] and (o := json.loads(t["oeuvre"])["oeuvre"])["est_serie"] and n in avoir.eus(o) for t in avant):
            raise HTTPException(409, f"Tu as déjà le tome {n:g}.")
        for t in avant if geste == "jeter" else ():
            if t["message"].startswith(grimmory.A_VERIFIER):
                o = json.loads(t["oeuvre"])["oeuvre"]
                ronde.ecarter(base.BOOKDROP / nom, cle_serie(o.get("serie") or "") if o["est_serie"] else "", t["numero"], o["titre"])
        grimmory.trancher(nom, geste, livre, n)
        for t in avant if geste == "ranger" and n is not None else ():
            if t["message"].startswith(grimmory.A_VERIFIER) and t["demande"] and t["numero"] not in (None, n):  # c'est un autre tome que celui attendu : le bon est cherché
                demandes.reprendre(json.loads(t["oeuvre"])["oeuvre"], t["numero"], t["demande"], t["signature"], comptes.en_mon_nom())
        for t in avant if geste == "jeter" else ():
            if t["message"].startswith(grimmory.A_VERIFIER) and t["demande"]:  # ce n'était pas le bon : on cherche le vrai
                demandes.reprendre(json.loads(t["oeuvre"])["oeuvre"], t["numero"], t["demande"], t["signature"], comptes.en_mon_nom())
            else:
                demandes.refuser_version(t["demande"], t["signature"])
    except grimmory.Erreur as e:
        raise HTTPException(409, str(e))
    grimmory.reveiller()
    return {"ok": True}


# ---------- réglages ----------
def _reglages():
    idx, q, g = base.lire("indexeurs"), base.lire("qbit"), base.lire("grimmory")
    return {"indexeurs": [{**s, "cle": MASQUE if s.get("cle") else "", "admin": MASQUE if s.get("admin") else "", "mdp": MASQUE if s.get("mdp") else ""} for s in idx], "choix": base.lire("choix"), "depart": regles.depart(), "ameliorer": regles.ameliorer(), "rythme": base.lire("rythme"), "confort": base.lire("confort"), "adresse": base.lire("adresse"), "qbit": {**q, "mdp": MASQUE if q.get("mdp") else ""}, "grimmory": {**g, "mdp": MASQUE if g.get("mdp") else ""},
            "chemins": base.lire("chemins"), "bibliotheque": bibliotheque.index()["nombre"]}


def _url(u):
    u = (u or "").strip().rstrip("/")
    if u and "://" not in u:
        u = "http://" + u
    if u and not u.startswith(("http://", "https://")):
        raise HTTPException(400, "L'adresse doit commencer par http:// ou https://.")
    return u


def _source(s):
    sid = s.get("id") or secrets.token_hex(4)
    garde = {"priorites": next((x.get("priorites") or {} for x in base.lire("indexeurs") if x["id"] == sid), {})}
    if s.get("type") in ("libre", "ligne"):
        return {**(LIBRE if s["type"] == "libre" else LIGNE), **garde, "ignores": [str(i) for i in s.get("ignores") or []], "coupee": bool(s.get("coupee"))}
    if s.get("type") in ("adresse", *flux.TYPES):
        return {**_source_directe(s, sid), **garde}
    if s.get("type") not in ("jackett", "prowlarr", "torznab", "nyaa"):
        raise HTTPException(400, "type d'indexeur inconnu")
    cle, admin = (s.get("cle") or "").strip(), s.get("admin") or ""
    if MASQUE in (cle, admin):
        v = next((x for x in base.lire("indexeurs") if x["id"] == sid), None)
        # Les secrets enregistrés ne partent jamais vers une nouvelle adresse.
        if not v or v["url"] != _url(s.get("url")):
            raise HTTPException(400, "L'adresse a changé : recolle la clé API" + (" et le mot de passe." if admin == MASQUE else "."))
        cle, admin = v["cle"] if cle == MASQUE else cle, v.get("admin", "") if admin == MASQUE else admin
    url = _url(s.get("url")) or (indexeurs.NYAA if s["type"] == "nyaa" else "")
    if not url:
        raise HTTPException(400, "Il manque l'adresse.")
    return {"id": sid, "type": s["type"], "nom": (s.get("nom") or s["type"].capitalize())[:60], "url": url, "cle": cle, "admin": admin[:300], **garde,
            "ignores": [str(i) for i in s.get("ignores") or []], "coupee": bool(s.get("coupee"))}


def _source_directe(s, sid):
    """Un site, un catalogue OPDS ou un flux RSS ajouté par son adresse. « adresse » : Tomarr trouvera lui-même ce que c'est."""
    url, mdp = _url(s.get("url")), s.get("mdp") or ""
    if not url:
        raise HTTPException(400, "Il manque l'adresse.")
    if mdp == MASQUE:
        v = next((x for x in base.lire("indexeurs") if x["id"] == sid), None)
        if not v or v["url"] != url:
            raise HTTPException(400, "L'adresse a changé : retape le mot de passe.")
        mdp = v.get("mdp") or ""
    return {"id": sid, "type": s["type"], "nom": ((s.get("nom") or "").strip() or {"opds": "Catalogue", "rss": "Flux RSS"}.get(s["type"]) or (urlsplit(url).hostname or "Site").removeprefix("www."))[:60], "url": url, "cle": "", "admin": "", "utilisateur": (s.get("utilisateur") or "").strip()[:200], "mdp": mdp[:300],
            "langue": s.get("langue") if s.get("langue") in PARLEES else "", "essai": (s.get("essai") or "").strip()[:120], "genres": [g for g in s.get("genres") or [] if g in GENRES], "ignores": [], "coupee": bool(s.get("coupee"))}


def _qbit(q):
    mdp, v = q.get("mdp") or "", base.lire("qbit")
    if mdp == MASQUE:
        if v["url"] != _url(q.get("url")):
            raise HTTPException(400, "L'adresse a changé : retape le mot de passe qBittorrent.")
        mdp = v["mdp"]
    return {"url": _url(q.get("url")), "utilisateur": q.get("utilisateur") or "", "mdp": mdp, "categorie": (q.get("categorie") or "").strip()}


def _grimmory(g):
    mdp, v = g.get("mdp") or "", base.lire("grimmory")
    if mdp == MASQUE:
        if v["url"] != _url(g.get("url")):
            raise HTTPException(400, "L'adresse a changé : retape le mot de passe Grimmory.")
        mdp = v["mdp"]
    ranger = {k: int(x) for k, x in (g.get("ranger") or {}).items() if k in GENRES and str(x).isdigit()}
    return {"url": _url(g.get("url")), "utilisateur": (g.get("utilisateur") or "").strip(), "mdp": mdp, "auto": bool(g.get("auto", True)), "ranger": ranger, "lecture": _url(g.get("lecture")) if g.get("lecture") else ""}


@app.get("/api/reglages", dependencies=[Depends(connecte)])
def reglages():
    return _reglages()


def changer_de_langue():
    """La maison lit dans une autre langue : les listes et les parutions préparées dans l'ancienne se refont."""
    base.executer("DELETE FROM cache WHERE cle LIKE 'rayon%' OR cle LIKE 'frais %' OR cle LIKE 'parutions%' OR cle LIKE 'papier %' OR cle LIKE 'conseils %' OR cle LIKE 'echos %' OR cle LIKE 'asin %'")
    calendrier._memo.clear()
    conseils._memo.clear()


@app.put("/api/reglages", dependencies=[Depends(connecte)])
def enregistrer(corps: dict = Body()):
    if "indexeurs" in corps:
        base.ecrire("indexeurs", [_source(s) for s in corps["indexeurs"]])
        indexeurs.oublier()
    if "choix" in corps:
        try:
            avant = regles.maison()
            regles.garder(corps["choix"])
            demandes.sans_anglais()
            if regles.maison() != avant:
                changer_de_langue()
        except (AttributeError, KeyError, TypeError, ValueError):
            raise HTTPException(400, "réglage illisible")
    if "ameliorer" in corps:
        regles.garder_ameliorer(corps["ameliorer"] if isinstance(corps["ameliorer"], dict) else {})
    if "rythme" in corps:
        try:
            base.ecrire("rythme", {k: max(1, min(24 * 180, int(float({**base.lire("rythme"), **corps["rythme"]}[k])))) for k in base.DEFAUTS["rythme"]})
        except (TypeError, ValueError):
            raise HTTPException(400, "réglage illisible")
        demandes.recaler()
    if "confort" in corps:
        base.ecrire("confort", {"alleger": bool((corps["confort"] or {}).get("alleger")), "couvertures": bool((corps["confort"] or {}).get("couvertures", True)), "ronde": bool((corps["confort"] or {}).get("ronde", True))})
    if "adresse" in corps:
        base.ecrire("adresse", _url(corps["adresse"]))
    if "inscription" in corps:
        inscription.regler(corps["inscription"])
    if "qbit" in corps:
        base.ecrire("qbit", _qbit(corps["qbit"]))
    if "grimmory" in corps:
        base.ecrire("grimmory", _grimmory(corps["grimmory"]))
        bibliotheque.rafraichir()
        grimmory.reveiller()
    if "chemins" in corps:
        base.ecrire("chemins", [{"distant": c["distant"].strip(), "local": c["local"].strip()} for c in corps["chemins"] if c.get("distant") and c.get("local")])
    return _reglages()


@app.get("/api/catalogues", dependencies=[Depends(connecte)])
async def les_catalogues():
    """D'où viennent les fiches et les couvertures, et qui prend le relais quand l'un se tait."""
    return await releve.essayer(sources.client())


@app.post("/api/essai", dependencies=[Depends(connecte)])
async def essai(oeuvre: dict = Body(), numero: float | None = Body(None)):
    """« Qu'est-ce que Tomarr prendrait ? » : chaque version trouvée, et ce que tes règles en disent."""
    o = sources.nettoyer(oeuvre)
    if o["genre"] not in GENRES or not o["titre"]:
        raise HTTPException(400, "œuvre inconnue")
    numero = _tome(numero)

    async def flux():
        async for e in demandes.essayer(o, numero):
            yield json.dumps(e, ensure_ascii=False) + "\n"
        yield json.dumps({"type": "fin"}) + "\n"
    return StreamingResponse(flux(), media_type="application/x-ndjson", headers={"X-Accel-Buffering": "no", "Cache-Control": "no-store"})


@app.post("/api/depart", dependencies=[Depends(connecte)])
def partir(nom: str = Body(embed=True)):
    """Un départ tout prêt : change l'essentiel d'un coup, garde tes mots, tes formats et tes genres réglés à part."""
    if nom not in regles.DEPARTS:
        raise HTTPException(400, "départ inconnu")
    regles.garder(regles.DEPARTS[nom])
    demandes.sans_anglais()
    return _reglages()


@app.post("/api/tester/indexeur", dependencies=[Depends(connecte)])
async def tester_indexeur(corps: dict = Body()):
    try:
        return {"indexeurs": await indexeurs.lister(_source(corps), True)}
    except indexeurs.Erreur as e:
        raise HTTPException(502, str(e))


@app.post("/api/tester/qbit", dependencies=[Depends(connecte)])
async def tester_qbit(corps: dict = Body()):
    q = _qbit(corps)
    try:
        async with qbit.Client(q) as c:
            v, cats = await c.version(), await c.categories()
    except qbit.Erreur as e:
        raise HTTPException(502, str(e))
    cat = cats.get(q["categorie"]) or {}
    dossier = cat.get("savePath") or ""
    return {"version": v, "categories": sorted(cats), "dossier": dossier, "visible": Path(suivi.local(dossier)).is_dir() if dossier else None}


@app.post("/api/tester/grimmory", dependencies=[Depends(connecte)])
def tester_grimmory(corps: dict = Body()):
    try:
        with grimmory.Client(_grimmory(corps)) as c:
            if not corps.get("doux"):
                c.oublier()
            p, bibs = c.moi()["permissions"], c.bibliotheques()
            version = c.version()
    except grimmory.Erreur as e:
        raise HTTPException(502, str(e))
    manque = [] if p.get("admin") or p.get("isAdmin") else [n for d, n in (("canAccessBookdrop", "accéder au Bookdrop"), ("canEditMetadata", "modifier les métadonnées")) if not p.get(d)]
    selon = {}  # où irait chaque genre si personne ne choisit
    for g in GENRES:
        try:
            selon[g] = grimmory._destination({"genre": g}, bibs, {"ranger": {}})["nom"]
        except grimmory.Erreur:
            selon[g] = ""
    return {"version": version, "bibliotheques": [{"id": b["id"], "nom": b["nom"]} for b in bibs], "selon": selon, "manque": manque}


# ---------- sources ----------
def _la_source(sid):
    s = next((s for s in base.lire("indexeurs") if s["id"] == sid), None)
    if not s:
        raise HTTPException(404, "cette source n'existe plus")
    return s


@app.get("/api/sources", dependencies=[Depends(connecte)])
async def liste_sources():
    """Chaque source, ses sites, et comment ils se portent."""
    sante = indexeurs.sante()

    async def une(s):
        r = {"id": s["id"], "type": s["type"], "nom": s["nom"], "url": s["url"], "cle": MASQUE if s.get("cle") else "", "admin": MASQUE if s.get("admin") else "",
             **({k: s.get(k) for k in ("utilisateur", "langue", "genres", "essai")} | {"mdp": MASQUE if s.get("mdp") else ""} if s["type"] in flux.TYPES else {}),
             "ignores": s.get("ignores") or [], "coupee": bool(s.get("coupee")), "erreur": None, "sites": [], "gerable": s["type"] == "prowlarr" or bool(s.get("admin"))}
        try:
            for i in await indexeurs.lister(s):
                v = sante.get(f"{s['id']}/{i['id']}") or {}
                r["sites"].append({**i, "actif": i["id"] not in r["ignores"], "sante": v or None, "attente": indexeurs.en_panne(s, i), "points": indexeurs.points(s, i["id"])})
        except indexeurs.Erreur as e:
            r["erreur"] = str(e)
        r["sites"].sort(key=lambda i: (not i["livres"], -i["points"], i["nom"].lower()))
        return r
    return await asyncio.gather(*(une(s) for s in base.lire("indexeurs")))


@app.post("/api/sources", dependencies=[Depends(connecte)])
async def enregistrer_source(corps: dict = Body()):
    """Vérifie puis ajoute ou modifie une source."""
    s = _source(corps)
    try:
        if s["type"] == "adresse":
            s = await indexeurs.reconnaitre(s)
        l = await indexeurs.lister(s, True)
        n, vu = len(l), l[0] if l else {}
        if s["type"] == "jackett" and s["admin"]:
            await gestion._jackett(s, True)
    except indexeurs.Erreur as e:
        raise HTTPException(502, str(e))
    l = base.lire("indexeurs")
    k = next((k for k, x in enumerate(l) if x["id"] == s["id"]), None)
    if k is None:
        l.append(s)
    else:
        l[k] = s
    base.ecrire("indexeurs", l)
    indexeurs.oublier()
    if k is None:
        await demandes.ouvertures()  # ce qui était introuvable l'est peut-être chez elle
    return {"id": s["id"], "sites": n, "type": s["type"], "nom": s["nom"], **({"mot": vu["mot"], "lus": vu["lus"]} if vu.get("lus") else {})}


@app.delete("/api/sources/{sid}", dependencies=[Depends(connecte)])
def supprimer_source(sid: str):
    base.ecrire("indexeurs", [s for s in base.lire("indexeurs") if s["id"] != sid])
    base.executer("DELETE FROM sante WHERE cle LIKE ?", sid + "/%")
    indexeurs.oublier()
    return {"ok": True}


@app.put("/api/sources/{sid}/sites/{ident}/actif", dependencies=[Depends(connecte)])
def activer_site(sid: str, ident: str, actif: bool = Body(embed=True)):
    _la_source(sid)
    l = base.lire("indexeurs")
    for s in l:
        if s["id"] == sid:
            s["ignores"] = [i for i in s.get("ignores") or [] if i != ident] + ([] if actif else [ident])
            if s["type"] in ("nyaa", "torznab", *flux.TYPES):
                s["coupee"], s["ignores"] = not actif, []
    base.ecrire("indexeurs", l)
    indexeurs.oublier()
    if actif:
        demandes.reveiller({f"{sid}/{ident}": indexeurs.CATEGORIES})
    return {"ok": True}


@app.put("/api/sources/{sid}/sites/{ident}/points", dependencies=[Depends(connecte)])
def noter_site(sid: str, ident: str, points: int = Body(embed=True)):
    """À titre, langue et format égaux, la source qui a le plus de points passe devant."""
    _la_source(sid)
    l = base.lire("indexeurs")
    for s in l:
        if s["id"] == sid:
            s["priorites"] = {k: v for k, v in (s.get("priorites") or {}).items() if k != ident} | ({ident: max(-999, min(999, points))} if points else {})
    base.ecrire("indexeurs", l)
    return {"ok": True}


@app.post("/api/sources/{sid}/sites/{ident}/tester", dependencies=[Depends(connecte)])
async def tester_site(sid: str, ident: str):
    s = _la_source(sid)
    try:
        i = next((i for i in await indexeurs.lister(s) if i["id"] == ident), None)
    except indexeurs.Erreur as e:
        raise HTTPException(502, str(e))
    if not i:
        raise HTTPException(404, "ce site n'existe plus")
    return await indexeurs.tester(s, i)


async def _gerer(f):
    try:
        return await f
    except indexeurs.Erreur as e:
        raise HTTPException(502, str(e))


def _gerable(sid):
    s = _la_source(sid)
    if s["type"] not in ("jackett", "prowlarr"):
        raise HTTPException(400, "Cette source n'a pas de sites à gérer.")
    return s


@app.get("/api/sources/{sid}/catalogue", dependencies=[Depends(connecte)])
async def catalogue(sid: str):
    return await _gerer(gestion.catalogue(_gerable(sid)))


@app.get("/api/sources/{sid}/sites/{ident}", dependencies=[Depends(connecte)])
async def lire_site(sid: str, ident: str, ajout: bool = False):
    return await _gerer(gestion.champs(_gerable(sid), ident, ajout))


@app.put("/api/sources/{sid}/sites/{ident}", dependencies=[Depends(connecte)])
async def regler_site(sid: str, ident: str, valeurs: dict = Body(), ajout: bool = Body(False)):
    await _gerer(gestion.regler(_gerable(sid), ident, valeurs, ajout))
    base.executer("DELETE FROM sante WHERE cle=?", f"{sid}/{ident}")
    return {"ok": True}


@app.delete("/api/sources/{sid}/sites/{ident}", dependencies=[Depends(connecte)])
async def retirer_site(sid: str, ident: str):
    await _gerer(gestion.retirer(_gerable(sid), ident))
    base.executer("DELETE FROM sante WHERE cle=?", f"{sid}/{ident}")
    return {"ok": True}


@app.get("/sante")
def sante():
    base.sql("SELECT 1")
    return {"ok": True}


@app.get("/")
def page():
    return Response(ACCUEIL, media_type="text/html")


GARDIEN = FICHIERS["sw.js"].read_text().replace("__EDITION__", EDITION).replace("__FICHIERS__", json.dumps([n for n in FICHIERS if n not in ("sw.js", "index.html", "OFL.txt", "icone-512.png", "icone-pleine-512.png")]))


@app.get("/sw.js")
def gardien():
    """Le programme qui garde Tomarr et les livres choisis dans le navigateur. Jamais en cache : une nouvelle version doit prendre la place tout de suite."""
    return Response(GARDIEN, media_type="text/javascript", headers={"Cache-Control": "no-store"})


@app.get("/v/{edition}/{nom}")
def fichier(edition: str, nom: str):
    if nom not in FICHIERS:
        raise HTTPException(404, "fichier inconnu")
    return FileResponse(FICHIERS[nom], headers={"Cache-Control": "public, max-age=31536000, immutable" if edition == EDITION else "no-store"})


@app.get("/{nom}")
def ancien_fichier(nom: str):
    """Les adresses d'avant les éditions : un vieil onglet les demande encore."""
    if nom not in FICHIERS:
        raise HTTPException(404, "page inconnue")
    return FileResponse(FICHIERS[nom])
