"""Les routes des comptes : entrer, son propre compte, et les personnes que l'admin invite."""
import base64
import binascii
import io
import re
import secrets
import time

from fastapi import APIRouter, BackgroundTasks, Body, Depends, HTTPException, Request, Response
from PIL import Image, ImageOps

from . import base, comptes, grimmory, inscription, lectures, liseuses, logos, regles, souhaits, sources
from .comptes import connecte
from .texte import PARLEES

routes = APIRouter()
porte = [Depends(connecte)]


def carte(u):
    """Ce que l'écran a besoin de savoir de la personne connectée."""
    return {"id": u["id"], "nom": u["nom"], "role": u["role"], "niveau": u["niveau"], "direct": u["direct"], "adulte": bool(u["adulte"]), "limite": u["limite"], "seul": len(comptes.toutes()) == 1,
            "grimmory": u["grim_nom"], "relie": bool(u["grim_nom"] and u["grim_mdp"]), "public": bool(u["prefs"]["public"])}


def photo(u):
    """L'adresse de sa photo. Elle change avec la photo : le navigateur peut garder la précédente sans jamais se tromper."""
    return f"/api/photo/{u['id']}/{v}" if (v := u["prefs"].get("photo")) else None


def photos(u):
    """Les visages que cette personne a le droit de voir : le sien, et ceux de tous pour qui traite les demandes."""
    return {x["nom"]: p for x in (comptes.toutes() if u["niveau"] >= comptes.MODERER else [u]) if (p := photo(x))}


def _fichier_photo(i, v):
    return base.CONFIG / "photos" / f"{int(i)}-{v}"


def retirer_photo(u):
    if v := u["prefs"].get("photo"):
        _fichier_photo(u["id"], v).unlink(missing_ok=True)


# ---------- entrer ----------
@routes.post("/api/initialiser")
def initialiser(req: Request, rep: Response, mdp: str = Body(), nom: str = Body("Admin"), langue: str = Body("fr"), code: str = Body("")):
    with base.ensemble():  # deux visiteurs au même instant : un seul devient le propriétaire
        if comptes.toutes():
            raise HTTPException(403, "Tomarr a déjà un propriétaire.")
        comptes.premier(req, code)
        i = comptes.creer(nom, mdp, "admin", True)
    if langue == "en":
        base.ecrire("choix", {**base.lire("choix"), "langue": "en-fr"})
    base.ecrire("accueillir", True)  # la page « Premiers pas » s'ouvre jusqu'à ce qu'on la referme
    return comptes.ouvrir(req, rep, i)


@routes.post("/api/connexion")
def connexion(req: Request, rep: Response, mdp: str = Body(), nom: str = Body("")):
    return comptes.ouvrir(req, rep, comptes.entrer(req, nom, mdp)["id"])


@routes.post("/api/deconnexion", dependencies=porte)
def deconnexion(req: Request, rep: Response):
    comptes.fermer(req, rep)
    rep.headers["Clear-Site-Data"] = '"cache"'  # les couvertures et les photos déjà vues ne restent pas pour le suivant
    return {"ok": True}


@routes.post("/api/invitation")
def voir_invitation(req: Request, jeton: str = Body(embed=True)):
    v = comptes.invitation(req, jeton)
    par, pour = comptes.lire(v["par"]), comptes.lire(v["pour"]) if v["pour"] else None
    if v["pour"] and not pour:
        raise HTTPException(404, "Ce compte n'existe plus.")
    return {"par": par["nom"] if par else None, "pour": pour["nom"] if pour else None}


@routes.post("/api/invitation/accepter")
def accepter(req: Request, rep: Response, suite: BackgroundTasks, jeton: str = Body(), mdp: str = Body(), nom: str = Body(""), adresse: str = Body("")):
    i, ancien = comptes.accepter(req, jeton, nom, mdp, adresse)
    if ancien:  # mot de passe refait par un lien : peut-être parce qu'il a fui
        suite.add_task(liseuses.deconnecter, comptes.lire(i))
    suite.add_task(lectures.preparer, i)
    return comptes.ouvrir(req, rep, i)


# ---------- mon compte ----------
@routes.get("/api/moi", dependencies=porte)
def moi():
    u = comptes.moi()
    ecartes = [{"cle": k, "nom": n} for k, n in reversed(u["prefs"]["ecartes"].items()) if not k.startswith("astuce|")]
    return {**carte(u), "theme": u["prefs"]["theme"], "masquer": u["prefs"]["masquer"], "livres": u["prefs"]["livres"], "maison": regles.maison(), "soutien": u["prefs"]["soutien"], "ecran": comptes.ecran(u), "lecteurs": {k: v for k, v in u["prefs"]["lecteurs"].items() if k.startswith("toujours ")}, "texte": u["prefs"]["texte"], "courriel": u["courriel"], "ecartes": ecartes, "appareils": base.sql("SELECT count(*) n FROM sessions WHERE utilisateur=? AND expire>?", u["id"], time.time())[0]["n"]}


@routes.patch("/api/moi", dependencies=porte)
def me_regler(nom: str | None = Body(None), theme: str | None = Body(None), masquer: bool | None = Body(None), lecteurs: dict | None = Body(None), texte: dict | None = Body(None), adulte: bool | None = Body(None), langue: str | None = Body(None), livres: str | None = Body(None), soutien: bool | None = Body(None), ecran: dict | None = Body(None), public: bool | None = Body(None), mot: str | None = Body(None), vitrine: list[str] | None = Body(None)):
    u = comptes.moi()
    if nom is not None:
        comptes.freiner((f"renommer {u['id']}",), (10,))  # le refus dit qu'un nom est pris : pas de quoi en essayer mille
        nom = comptes._nom(nom, u["id"])
        comptes.poser(u["id"], nom=nom, cle=comptes.norm(nom))
    k = {}
    if theme in ("sombre", "noir", "clair", "auto"):
        k["theme"] = theme
    if langue in ("fr", "en"):
        k["langue"] = langue
    if livres == "" or livres in PARLEES:  # la langue de ses livres ; vide, celle de la maison
        k["livres"] = livres
    if soutien is not None:
        k["soutien"] = soutien
    if public is not None:
        k |= {"public": public, "choix_public": True}
    if masquer is not None:
        k["masquer"] = masquer
    if mot is not None:  # ce qu'elle dit d'elle, sur sa page
        k["mot"] = " ".join(mot.split())[:160]
    if vitrine is not None:  # les cinq qu'elle met en avant, pris dans ce qu'elle aime ; vide, ses derniers coups de cœur
        from . import communaute, envies
        siens = {x["cle"] for x in envies.toutes(u) if x["aime"]}
        k["vitrine"] = [c for c in dict.fromkeys(vitrine) if c in siens][:communaute.PREFERES]
    for c, v in (("lecteurs", lecteurs), ("texte", texte)):  # la façon de lire de chacun : une page ou deux, la taille des lettres
        if v is not None:
            v = {str(a)[:60]: b for a, b in v.items() if (isinstance(b, str) and len(b) < 40 or isinstance(b, bool) or sources.nombre_vrai(b, -1e9, 1e9) is not None)}
            k[c] = lambda l, v=v: dict(list({**{a: b for a, b in l.items() if a not in v}, **v}.items())[-400:])
    if k:
        comptes.choisir(**k)
    if ecran:
        comptes.regler_ecran(ecran)
        if {"liens", "ordre", "menu"} & set(ecran):
            return {"ok": True, "ecran": comptes.ecran()}
    if adulte is not None and u["niveau"] >= 3:
        comptes.poser(u["id"], adulte=adulte)
    return {"ok": True}


@routes.put("/api/moi/courriel", dependencies=porte)
def mon_courriel(req: Request, adresse: str = Body(), mdp: str = Body()):
    """Là où partira un lien si le mot de passe se perd : la changer demande donc le mot de passe."""
    u, a = comptes.moi(), comptes.adresse_valable(adresse)
    comptes.entrer(req, u["nom"], mdp)
    comptes.poser(u["id"], courriel=a)
    return {"courriel": a}


@routes.put("/api/motdepasse", dependencies=porte)
def motdepasse(req: Request, rep: Response, suite: BackgroundTasks, ancien: str = Body(), nouveau: str = Body(), liseuses_aussi: bool = Body(True)):
    u = comptes.moi()
    comptes.entrer(req, u["nom"], ancien)
    comptes.changer_mdp(u["id"], nouveau)
    if liseuses_aussi:
        suite.add_task(liseuses.deconnecter, u)
    return comptes.ouvrir(req, rep, u["id"])


def _visage(b):
    """La photo, refaite en petit : ni dimensions absurdes, ni lieu de la prise de vue caché dedans. None : ce n'est pas une photo."""
    try:
        i = Image.open(io.BytesIO(b), formats=("JPEG", "PNG", "WEBP"))
        if i.size[0] * i.size[1] > 30_000_000:
            return None
        i.draft("RGB", (768, 768))
        i = ImageOps.exif_transpose(i).convert("RGB")
        i.thumbnail((384, 384), Image.LANCZOS)
        s = io.BytesIO()
        i.save(s, "WEBP", quality=88, method=4)
        return s.getvalue()
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        return None


@routes.put("/api/moi/photo", dependencies=porte)
def me_photographier(image: str = Body(embed=True)):
    """L'image arrive déjà réduite par le navigateur, en texte. Vide : on revient aux initiales."""
    u, v = comptes.moi(), ""
    if image:
        if len(image) > 700_000:
            raise HTTPException(413, "Cette photo est trop lourde.")
        try:
            b = base64.b64decode(re.sub(r"^data:[\w/+.-]+;base64,", "", image), validate=True)
        except (binascii.Error, ValueError):
            b = b""
        if not (b := _visage(b)):
            raise HTTPException(415, "Ce fichier n'est pas une photo que Tomarr sait lire.")
        v = secrets.token_hex(8)
        f = _fichier_photo(u["id"], v)
        f.parent.mkdir(exist_ok=True)
        f.write_bytes(b)
    retirer_photo(u)
    comptes.choisir(photo=v)
    return {"photo": photo(comptes.lire(u["id"]))}


@routes.get("/api/photo/{i}/{v}", dependencies=porte)
def voir_photo(i: int, v: str):
    if not re.fullmatch(r"[0-9a-f]{16}", v) or not (f := _fichier_photo(i, v)).is_file():
        raise HTTPException(404, "Pas de photo.")
    b = f.read_bytes()
    return Response(b, media_type=logos.nature(b) or "application/octet-stream", headers={"Cache-Control": "private, max-age=31536000, immutable", "X-Content-Type-Options": "nosniff"})


@routes.put("/api/moi/grimmory", dependencies=porte)
def me_relier(nom: str = Body(), mdp: str = Body()):
    """Le compte Grimmory où vivent mes lectures. Vide : Tomarr s'en occupe."""
    u = comptes.moi()
    if not nom.strip():
        lectures.detacher(u)
        return {"ok": True}
    cles = (f"grimmory {u['id']}",)
    comptes.freiner(cles, (5,))
    try:
        lectures.relier(u, nom.strip()[:100], mdp[:500])
        comptes.lacher(cles)
    except grimmory.Refus:
        raise HTTPException(400, "Grimmory refuse ce nom ou ce mot de passe.")
    except grimmory.Erreur as e:
        raise HTTPException(502, str(e)[:1].upper() + str(e)[1:] + ".")
    return {"ok": True}


# ---------- les personnes : réservé à l'admin ----------
@routes.get("/api/personnes", dependencies=porte)
def personnes():
    n = souhaits.combien()
    return {"personnes": [{"id": u["id"], "nom": u["nom"], "role": u["role"], "actif": bool(u["actif"]), "direct": u["accorde"], "adulte": bool(u["adulte"]), "limite": u["limite"], "vu": u["vu"], "cree": u["cree"], "demandes": n.get(u["id"], 0), "lit": bool(u["grim_nom"])} for u in comptes.toutes()],
            "invitations": [dict(l) for l in base.sql("SELECT rowid id, cree, expire, role, direct FROM invitations WHERE pour IS NULL AND expire>? ORDER BY cree DESC", time.time())], "adresse": base.lire("adresse"),
            "inscription": inscription.mode(), "attente": inscription.en_attente(), "oublis": inscription.oublis()}


def _role(r):
    if r not in comptes.NIVEAUX:
        raise HTTPException(400, "rôle inconnu")
    return r


@routes.post("/api/invitations", dependencies=porte)
def inviter(role: str = Body("utilisateur"), direct: bool = Body(False), adulte: bool = Body(False), limite: int = Body(0), pour: int | None = Body(None)):
    if pour is not None and not comptes.lire(pour):
        raise HTTPException(404, "Ce compte n'existe plus.")
    j = comptes.inviter(comptes.moi()["id"], _role(role), direct, adulte, max(0, min(limite, 500)), pour)
    if pour is not None:
        comptes.retrouve(pour)
    return {"jeton": j, "adresse": base.lire("adresse")}


@routes.delete("/api/invitations/{i}", dependencies=porte)
def annuler_invitation(i: int):
    base.executer("DELETE FROM invitations WHERE rowid=?", i)
    return {"ok": True}


@routes.patch("/api/personnes/{i}", dependencies=porte)
def regler_personne(i: int, suite: BackgroundTasks, role: str | None = Body(None), direct: bool | None = Body(None), adulte: bool | None = Body(None), limite: int | None = Body(None), actif: bool | None = Body(None)):
    if not comptes.lire(i):
        raise HTTPException(404, "Ce compte n'existe plus.")
    if comptes.seul_admin(i) and (role not in (None, "admin") or actif is False):
        raise HTTPException(409, "Il faut garder au moins un admin.")
    k = {c: v for c, v in (("role", role and _role(role)), ("direct", direct), ("adulte", adulte), ("limite", None if limite is None else max(0, min(limite, 500))), ("actif", actif)) if v is not None}
    if k:
        comptes.poser(i, **k)
    if actif is False:
        base.executer("DELETE FROM sessions WHERE utilisateur=?", i)
    if actif is False or role not in (None, "admin"):
        base.executer("DELETE FROM invitations WHERE par=?", i)  # les liens qu'il avait préparés ne le feront pas revenir
    if actif is not None:
        suite.add_task(liseuses.rouvrir if actif else liseuses.couper, comptes.lire(i))
    return {"ok": True}


@routes.delete("/api/personnes/{i}", dependencies=porte)
def retirer_personne(i: int):
    u = comptes.lire(i)
    if not u:
        raise HTTPException(404, "Ce compte n'existe plus.")
    if i == comptes.moi()["id"]:
        raise HTTPException(409, "Tu ne peux pas supprimer ton propre compte.")
    liseuses.effacer(u)
    lectures.effacer(u)
    retirer_photo(u)
    base.executer("DELETE FROM invitations WHERE par=?", i)
    for t, c in (("sessions", "utilisateur"), ("invitations", "pour"), ("souhaits", "utilisateur"), ("lectures", "utilisateur"), ("envies", "utilisateur"), ("listes", "utilisateur"), ("courriels", "utilisateur"), ("utilisateurs", "id")):
        base.executer(f"DELETE FROM {t} WHERE {c}=?", i)
    return {"ok": True}
