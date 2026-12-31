"""S'inscrire soi-même, et retrouver son mot de passe.

Deux portes ouvertes à tout le monde. Elles ne disent jamais qui a un compte ici, et se ferment à qui insiste. Une inscription
sur accord n'ouvre rien : ce n'est qu'un nom qui attend dans « Personnes » que l'admin dise oui."""
import json
import logging
import re
import time

from fastapi import APIRouter, BackgroundTasks, Body, Depends, HTTPException, Request, Response

from . import base, comptes, courriel, langue, lectures
from .comptes import JOUR, connecte
from .texte import norm

journal = logging.getLogger("tomarr")
routes = APIRouter()
porte = [Depends(connecte)]
MODES = ("ferme", "accord", "ouvert")
FILE, PAR_JOUR, PAR_LIEU, LETTRES = 50, 30, 3, 5  # inscriptions en attente, comptes créés sans accord en une journée, inscriptions par adresse et e-mails à l'admin par jour
HEURE = 3600


def mode():
    return m if (m := base.lire("inscription")) in MODES else "accord"


def regler(m):
    if m not in MODES:
        raise HTTPException(400, "réglage illisible")
    base.ecrire("inscription", m)


def en_attente():
    return [dict(l) for l in base.sql("SELECT id, cree, nom, courriel FROM inscriptions ORDER BY cree")]


def oublis():
    """Ceux qui ne retrouvent plus leur mot de passe et n'ont pas pu recevoir de lien : l'admin leur en donne un."""
    return [{"id": u["id"], "nom": u["nom"], "quand": t} for i, t in base.lire("oublis", {}).items() if (u := comptes.lire(int(i))) and u["actif"]]


# ---------- les e-mails ----------
def par_courriel():
    """L'envoi est réglé, et Tomarr connaît son adresse : jamais celle que donne le visiteur, qui pourrait mener ailleurs."""
    return courriel.pret() and bool(base.lire("adresse"))


def _nu(nom):
    """Un nom choisi par n'importe qui ne doit pas devenir une adresse ou une réclame dans un e-mail."""
    return " ".join(re.sub(r"[^\w\s'’-]", " ", nom).split())


def _ecrire(a, u, sujet, *lignes):
    la = langue.de(u)
    courriel.envoyer(a, langue.tr(sujet, la), "\n\n".join(langue.tr(x, la) for x in lignes) + "\n")


def _encore(cle, maxi):
    """Encore une fois aujourd'hui, ou c'est assez ?"""
    with base.ensemble():
        l = [t for t in base.cache_lire(cle) or [] if t > time.time() - JOUR]
        if len(l) >= maxi:
            return False
        base.cache_ecrire(cle, [*l, time.time()], JOUR)
        return True


def _prevenir(nom):
    if not _encore("inscription lettres", LETTRES):
        return
    for u in comptes.toutes():
        if u["niveau"] >= 3 and u["actif"] and u["courriel"] and par_courriel():
            try:
                _ecrire(u["courriel"], u, f"{_nu(nom)} voudrait entrer dans Tomarr", "À toi de dire oui ou non :", base.lire("adresse") + "/#/personnes")
            except courriel.Erreur as e:
                journal.warning("inscription, e-mail à l'admin : %s", e)


def _accueillir(i):
    u = comptes.lire(i)
    if u and u["courriel"] and par_courriel():
        try:
            _ecrire(u["courriel"], u, "Ton compte Tomarr est prêt", "Entre avec le nom et le mot de passe que tu as choisis :", base.lire("adresse"))
        except courriel.Erreur as e:
            journal.warning("inscription, e-mail de bienvenue : %s", e)


# ---------- s'inscrire ----------
@routes.post("/api/inscription")
def inscrire(req: Request, rep: Response, suite: BackgroundTasks, nom: str = Body(), mdp: str = Body(), adresse: str = Body(""), parle: str = Body("fr", alias="langue")):
    if mode() == "ferme" or not comptes.toutes():
        raise HTTPException(403, "Les inscriptions sont fermées ici. Demande un lien d'invitation.")
    comptes.freiner(("inscription " + comptes.adresse(req),), (6,))
    comptes._verifier_mdp(mdp)
    nom, adresse, prefs = comptes._nom(nom), comptes.adresse_valable(adresse), {"langue": parle if parle in ("fr", "en") else "fr"}
    if not _encore("inscription " + base.sceau("lieu " + comptes.adresse(req)), PAR_LIEU):
        raise HTTPException(429, "Trop d'inscriptions aujourd'hui. Reviens demain.")
    if mode() == "ouvert":
        if base.sql("SELECT count(*) n FROM utilisateurs WHERE cree>?", time.time() - JOUR)[0]["n"] >= PAR_JOUR:
            raise HTTPException(429, "Trop d'inscriptions aujourd'hui. Reviens demain.")
        i = comptes.creer(nom, mdp, prefs=prefs, courriel=adresse)
        suite.add_task(lectures.preparer, i)
        return comptes.ouvrir(req, rep, i)
    base.executer("DELETE FROM inscriptions WHERE cree<?", time.time() - 30 * JOUR)
    sel, h = comptes.sceller(mdp)
    with base.ensemble():
        if base.sql("SELECT count(*) n FROM inscriptions")[0]["n"] >= FILE:
            raise HTTPException(429, "Trop d'inscriptions attendent déjà. Réessaie plus tard.")
        comptes._nom(nom)
        base.executer("INSERT INTO inscriptions(cree,nom,cle,sel,hash,courriel,prefs) VALUES(?,?,?,?,?,?,?)", time.time(), nom, norm(nom), sel, h, adresse, json.dumps(prefs))
    suite.add_task(_prevenir, nom)
    return {"attente": True}


@routes.post("/api/inscriptions/{i}", dependencies=porte)
def trancher(i: int, suite: BackgroundTasks, oui: bool = Body(embed=True)):
    """Oui : le compte naît avec le mot de passe choisi en s'inscrivant. Non : il n'en reste rien."""
    with base.ensemble():
        l = base.sql("DELETE FROM inscriptions WHERE id=? RETURNING *", i)
        if not l:
            raise HTTPException(404, "Cette inscription a déjà sa réponse.")
        if not oui:
            return {"ok": True}
        n = comptes.inserer(l[0]["nom"], l[0]["sel"], l[0]["hash"], "utilisateur", prefs=json.loads(l[0]["prefs"]), courriel=l[0]["courriel"])
    suite.add_task(lectures.preparer, n)
    suite.add_task(_accueillir, n)
    return {"ok": True, "id": n}


@routes.delete("/api/inscriptions", dependencies=porte)
def tout_refuser():
    base.executer("DELETE FROM inscriptions")
    return {"ok": True}


# ---------- mot de passe oublié ----------
@routes.post("/api/oubli")
def oubli(req: Request, suite: BackgroundTasks, qui: str = Body(embed=True)):
    """La réponse est toujours la même, et vient avant de chercher : elle ne dit pas si ce compte existe."""
    comptes.freiner(("oubli " + comptes.adresse(req),), (5,))
    suite.add_task(_secourir, " ".join(qui[:200].split()))
    return {"ok": True}


def _secourir(qui):
    cle, a = norm(qui), qui.lower() if courriel.RE_ADRESSE.fullmatch(qui) else None
    for u in [u for u in comptes.toutes() if u["actif"] and (cle and u["cle"] == cle or a and u["courriel"].lower() == a)][:5]:
        t, c = time.time(), f"oubli {u['id']}"
        partis = [x for x in base.cache_lire(c) or [] if x > t - JOUR]
        if u["courriel"] and par_courriel() and len(partis) < 5:
            base.cache_ecrire(c, [*partis, t], JOUR)
            j = comptes.inviter(None, pour=u["id"], duree=HEURE)
            try:
                _ecrire(u["courriel"], u, "Ton mot de passe Tomarr", f"Bonjour {_nu(u['nom'])},", "Ouvre ce lien pour choisir un nouveau mot de passe :", f"{base.lire('adresse')}/#/invitation/{j}",
                        "Il sert une seule fois et dure une heure. Tu n'as rien demandé ? Ne fais rien, ton mot de passe reste le même.")
                continue
            except courriel.Erreur as e:
                journal.warning("mot de passe oublié, e-mail : %s", e)
        with base.ensemble():
            base.ecrire("oublis", {**base.lire("oublis", {}), str(u["id"]): t})


@routes.delete("/api/oublis/{i}", dependencies=porte)
def classer(i: int):
    comptes.retrouve(i)
    return {"ok": True}
