"""Qui entre dans Tomarr, et ce que chacun a le droit d'y faire.

Trois rôles. L'utilisateur cherche, demande et lit. Le modérateur accepte les demandes et s'occupe des téléchargements
et des fiches. L'admin règle Tomarr et invite. Une route qui n'est pas écrite dans DROITS est réservée à l'admin."""
import hashlib
import ipaddress
import json
import logging
import re
import secrets
import threading
import time
from contextvars import ContextVar
from urllib.parse import urlsplit

from fastapi import HTTPException, Request, Response

from . import base
from .courriel import RE_ADRESSE
from .texte import norm

journal = logging.getLogger("tomarr")
JOUR = 86400
SESSION = 60 * JOUR
NIVEAUX = {"utilisateur": 1, "moderateur": 2, "admin": 3}
TOUS, MODERER = 1, 2
courant = ContextVar("courant", default=None)  # la personne pour qui on répond ; rien quand Tomarr travaille tout seul
PREFS = {"theme": "sombre", "masquer": False, "ecartes": {}, "lecteurs": {}, "texte": {}, "photo": "", "accueil": [], "langue": "", "livres": "", "soutien": True, "ecran": {}, "public": False, "choix_public": False, "discrets": {}}  # « choix_public » : a répondu. À part, car la version 31 écrivait « public : non » avec n'importe quel autre réglage
# l'allure de Tomarr pour chacun : la première valeur est celle d'origine
ECRAN = {"fond": ("", "rouge", "orange", "or", "vert", "turquoise", "bleu", "violet", "rose"), "taille": ("normale", "petite", "grande"), "sous": ("tout", "titre", "rien"),
         "depart": ("accueil", "decouvrir", "collection", "liste", "hors", "calendrier", "demandes", "communaute")}
LISTES = {"sans": ("livre", "bd", "comic", "manga", "webtoon", "audio")}  # les catégories qu'il ne veut pas voir
MENU = ("accueil", "decouvrir", "collection", "liste", "hors", "calendrier", "demandes", "communaute")
SIGNES = ("planete", "ecran", "manette", "note", "bulle", "foule", "livre", "coeur", "etoile", "cadeau")  # le dessin d'un lien ajouté au menu
LIENS = 12

DROITS = {
    # soi
    "POST /api/deconnexion": TOUS, "PUT /api/motdepasse": TOUS, "GET /api/moi": TOUS, "PATCH /api/moi": TOUS, "PUT /api/moi/courriel": TOUS, "PUT /api/moi/grimmory": TOUS, "PUT /api/moi/photo": TOUS, "GET /api/photo/{i}/{v}": TOUS,
    # découvrir
    **dict.fromkeys(("GET /api/parcourir", "GET /api/galerie", "GET /api/portrait", "GET /api/logo/{source}/{site}", "GET /api/image", "GET /api/couverture/{livre}",
                     "GET /api/rayon/{ident}", "GET /api/auteur", "GET /api/recherche", "POST /api/fiche", "POST /api/autour", "GET /api/liens", "POST /api/ecarter", "GET /api/compte"), TOUS),
    **dict.fromkeys(("GET /api/accueil", "GET /api/accueil/plan", "PUT /api/accueil/plan", "POST /api/accueil/autre", "GET /api/quelire", "GET /api/gouts"), TOUS),
    # demander
    "POST /api/demandes": TOUS, "GET /api/souhaits": TOUS, "DELETE /api/souhaits/{i}": TOUS,
    # lire
    **dict.fromkeys(("GET /api/bibliotheque", "GET /api/lectures", "GET /api/reprendre", "GET /api/alire", "GET /api/livre/{i}", "GET /api/livre/{i}/pages", "GET /api/livre/{i}/doubles",
                     "GET /api/livre/{i}/page/{n}", "GET /api/livre/{i}/texte/{k}", "GET /api/livre/{i}/piece/{nom:path}", "GET /api/livre/{i}/son/{k}", "GET /api/livre/{i}/fichier", "PUT /api/livre/{i}/position", "PUT /api/livres/statut", "GET /api/envies", "PUT /api/envie", "GET /api/calendrier", "PUT /api/livre/{i}/note",
                     "POST /api/etageres", "PUT /api/etageres/{i}", "DELETE /api/etageres/{i}", "PUT /api/etageres/{i}/livres"), TOUS),
    # ce que les autres lisent
    **dict.fromkeys(("GET /api/communaute", "GET /api/communaute/choix", "GET /api/communaute/{i}", "PUT /api/communaute/cacher"), TOUS),
    # ses liseuses
    **dict.fromkeys(("GET /api/liseuses", "POST /api/liseuses", "PATCH /api/liseuses/{i}", "DELETE /api/liseuses/{i}", "GET /api/liseuses/{i}/kobo", "POST /api/liseuses/{i}/cle", "POST /api/liseuses/{i}/envoyer",
                     "POST /api/liseuses/koreader", "GET /api/envois", "DELETE /api/envois/{i}"), TOUS),
    # tenir la maison
    **dict.fromkeys(("GET /api/demandes", "PATCH /api/demandes/{i}", "DELETE /api/demandes/{i}", "POST /api/demandes/{i}/refuser", "POST /api/demandes/{i}/a-part", "POST /api/demandes/refuser", "POST /api/demandes/retirer", "POST /api/demandes/{i}/chercher", "POST /api/complet",
                     "POST /api/souhaits/{i}/repondre", "POST /api/auteurs", "DELETE /api/auteurs/{i}", "GET /api/telechargements", "POST /api/telechargements/vider", "POST /api/telechargements/{i}/reessayer",
                     "DELETE /api/telechargements/{i}", "POST /api/depots/trancher", "GET /api/comparer/depot", "GET /api/comparer/page", "GET /api/comparer/couverture", "GET /api/comparer/demande/{i}", "GET /api/comparer/livre/{i}", "POST /api/versions", "GET /api/versions/{vid}/contenu", "POST /api/telecharger", "POST /api/lien", "POST /api/lien/prendre",
                     "POST /api/apports", "PUT /api/apports/{i}/{k}", "DELETE /api/apports/{i}", "POST /api/apports/{i}/lire", "POST /api/apports/{i}/ranger", "DELETE /api/veilles/{i}", "PATCH /api/livre/{i}"), MODERER),
}


# ---------- les personnes ----------
def _hacher(mdp, sel):
    with _calcul:  # chaque calcul prend 16 Mo : quatre à la fois, pas cent
        return hashlib.scrypt(mdp.encode(errors="replace"), salt=bytes.fromhex(sel), n=2 ** 14, r=8, p=1).hex()


def _jeton(j):
    return hashlib.sha256((j or "").encode()).hexdigest()


def _personne(l):
    d = dict(l)
    d["prefs"] = {**PREFS, **json.loads(d["prefs"])}
    d["niveau"] = NIVEAUX.get(d["role"], 0)
    d["accorde"] = bool(d["direct"])  # ce que l'admin a coché, qui revient si la personne redevient lecteur
    d["direct"] = d["accorde"] or d["niveau"] >= MODERER
    return d


def toutes():
    return [_personne(l) for l in base.sql("SELECT * FROM utilisateurs ORDER BY id")]


def lire(i):
    l = base.sql("SELECT * FROM utilisateurs WHERE id=?", i)
    return _personne(l[0]) if l else None


def par_nom(nom):
    l = base.sql("SELECT * FROM utilisateurs WHERE cle=?", norm((nom or "")[:60]))
    return _personne(l[0]) if l else None


def moi():
    return courant.get()


def en_mon_nom():
    """Au nom de qui part une demande. Une tâche de fond n'est personne."""
    return [u["id"]] if (u := moi()) else []


def modere():
    """Tomarr lui-même, un modérateur ou un admin."""
    u = moi()
    return u is None or u["niveau"] >= MODERER


def _nom(nom, sauf=None):
    nom = " ".join((nom or "")[:400].split())[:40]
    if len(norm(nom)) < 2:
        raise HTTPException(400, "Choisis un nom d'au moins deux lettres.")
    if (u := par_nom(nom)) and u["id"] != sauf or base.sql("SELECT 1 FROM inscriptions WHERE cle=?", norm(nom)):
        raise HTTPException(409, "Ce nom est déjà pris, choisis-en un autre.")
    return nom


def _verifier_mdp(mdp):
    if not isinstance(mdp, str) or len(mdp) < 8:
        raise HTTPException(400, "Choisis un mot de passe d'au moins 8 caractères.")
    if len(mdp) > 500:
        raise HTTPException(400, "Ce mot de passe est trop long.")


def adresse_valable(a):
    """Une adresse e-mail, ou rien : elle est facultative."""
    a = (a or "").strip()
    if a and (len(a) > 200 or not RE_ADRESSE.fullmatch(a)):
        raise HTTPException(400, "Cette adresse e-mail n'est pas valable.")
    return a


def sceller(mdp):
    sel = secrets.token_hex(16)
    return sel, _hacher(mdp, sel)


def creer(nom, mdp, role="utilisateur", direct=False, adulte=False, limite=0, prefs=None, courriel=""):
    nom = _nom(nom)
    _verifier_mdp(mdp)
    return inserer(nom, *sceller(mdp), role, direct, adulte, limite, prefs, courriel)


def inserer(nom, sel, hache, role, direct=False, adulte=False, limite=0, prefs=None, courriel=""):
    return base.executer("INSERT INTO utilisateurs(cree,nom,cle,sel,hash,role,direct,adulte,limite,prefs,courriel) VALUES(?,?,?,?,?,?,?,?,?,?,?)", time.time(), nom, norm(nom), sel, hache,
                         role if role in NIVEAUX else "utilisateur", int(direct), int(adulte), int(limite), json.dumps(prefs or {}, ensure_ascii=False), courriel)


def poser(i, **k):
    base.executer(f"UPDATE utilisateurs SET {','.join(c + '=?' for c in k)} WHERE id=?", *(int(v) if isinstance(v, bool) else v for v in k.values()), i)
    if (u := moi()) and u["id"] == i:
        u.update(k)


def changer_mdp(i, mdp):
    """Un nouveau mot de passe déconnecte tous les appareils."""
    _verifier_mdp(mdp)
    sel, h = sceller(mdp)
    poser(i, sel=sel, hash=h)
    base.executer("DELETE FROM sessions WHERE utilisateur=?", i)
    base.executer("DELETE FROM invitations WHERE pour=?", i)  # un lien demandé avant ne sert plus
    retrouve(i)


def retrouve(i):
    """Cette personne n'attend plus de nouveau mot de passe."""
    with base.ensemble():
        if str(i) in (o := base.lire("oublis", {})):
            base.ecrire("oublis", {k: v for k, v in o.items() if k != str(i)})


def seul_admin(i):
    return not base.sql("SELECT 1 FROM utilisateurs WHERE role='admin' AND actif=1 AND id<>?", i)


# ---------- les goûts de chacun ----------
def pref(cle):
    """Ce qu'a choisi la personne connectée. Tomarr, quand il travaille seul, n'écarte rien."""
    u = moi()
    return u["prefs"][cle] if u else json.loads(json.dumps(PREFS[cle]))


def ecran(u=None):
    """L'allure choisie, complétée de celle d'origine."""
    p = ((u or moi() or {}).get("prefs") or PREFS)["ecran"]
    liens = [{**x, "tous": True} for x in base.lire("liens")] + (p.get("liens") or [])
    la, ordre = [*MENU, *(x["id"] for x in liens)], p.get("ordre") or []
    return {**{k: p[k] if p.get(k) in v else v[0] for k, v in ECRAN.items()}, **{k: [x for x in v if x in (p.get(k) or [])] for k, v in LISTES.items()},
            "liens": liens, "ordre": [x for x in ordre if x in la] + [x for x in la if x not in ordre], "menu": [x for x in la if x != "accueil" and x in (p.get("menu") or [])]}


def _lien(x):
    """Un lien ajouté au menu : un nom, une adresse http ou https, un dessin."""
    nom, url = " ".join(str(x.get("nom") or "").split())[:24], str(x.get("url") or "").strip()
    if url and "://" not in url:
        url = "https://" + url
    try:
        u = urlsplit(url)
        bon = u.scheme in ("http", "https") and u.hostname and len(url) <= 500 and not re.search(r"[\s\x00-\x1f\\\"<>]", url) and (u.port or 1)
    except ValueError:
        bon = False
    if not nom or not bon:
        raise HTTPException(400, "Il faut un nom, et une adresse qui commence par http.")
    i = str(x.get("id") or "")
    return {"id": i if re.fullmatch(r"l[a-z0-9]{6,12}", i) else "l" + secrets.token_hex(5), "nom": nom, "url": url, "signe": x.get("signe") if x.get("signe") in SIGNES else SIGNES[0]}


def regler_ecran(d):
    """Ce qui est illisible est laissé de côté. Tout ce qui se lit ne peut pas être caché à la fois."""
    menu = {}
    if isinstance(d.get("liens"), list):
        l = [(_lien(x), bool(x.get("tous"))) for x in d["liens"][:2 * LIENS] if isinstance(x, dict)]
        if moi()["niveau"] >= NIVEAUX["admin"]:  # ceux de tout le monde
            base.ecrire("liens", [x for x, tous in l if tous][:LIENS])
        communs = {x["id"] for x in base.lire("liens")}
        menu["liens"] = [x for x, tous in l if not tous and x["id"] not in communs][:LIENS]
    for k in ("ordre", "menu"):
        if isinstance(d.get(k), list):
            menu[k] = [x for x in dict.fromkeys(str(x)[:20] for x in d[k][:60]) if x in MENU or re.fullmatch(r"l[a-z0-9]{6,12}", x)]
    d = {k: v for k, v in d.items() if k in ECRAN and v in ECRAN[k] or k in LISTES and isinstance(v, list) and all(x in LISTES[k] for x in v)}
    if set(d.get("sans", ())) == set(LISTES["sans"]):
        del d["sans"]
    d.update(menu)
    if d:
        choisir(ecran=lambda p: {**p, **d})


def sans():
    """Les catégories que cette personne ne lit pas : ni conseils, ni rangées, ni dates pour elles. La recherche et la bibliothèque les montrent toujours."""
    return set(ecran()["sans"]) if moi() else set()


def a_choisi(u):
    """Cette personne a-t-elle dit si elle montre ses lectures ?"""
    return bool(u["prefs"]["public"] or u["prefs"]["choix_public"])


def choisir(**k):
    """Retient des choix. Une fonction reçoit la valeur d'aujourd'hui et rend la nouvelle : deux gestes rapprochés ne s'effacent pas l'un l'autre."""
    u = moi()
    with base.ensemble():
        p = lire(u["id"])["prefs"]
        for c, v in k.items():
            p[c] = v(p[c]) if callable(v) else v
        base.executer("UPDATE utilisateurs SET prefs=? WHERE id=?", json.dumps(p, ensure_ascii=False), u["id"])
    u["prefs"] = p


# ---------- entrer ----------
_essais, _garde, _calcul = {}, threading.RLock(), threading.Semaphore(4)


def adresse(req: Request):
    """L'adresse du visiteur. Celle que donne Cloudflare n'est crue que si elle arrive par une machine de la maison."""
    ip = req.client.host if req.client else "?"
    try:
        proche = ipaddress.ip_address(ip).is_private
    except ValueError:
        proche = True
    vrai = ((req.headers.get("cf-connecting-ip") or req.headers.get("x-forwarded-for", "").split(",")[0]).strip()[:60] or ip) if proche else ip
    try:
        a = ipaddress.ip_address(vrai)
        return str(ipaddress.ip_network((a, 64), strict=False).network_address) + "/64" if a.version == 6 and not a.ipv4_mapped else vrai  # un abonné en IPv6 a des milliards d'adresses, mais un seul réseau
    except ValueError:
        return vrai


def _freiner(cles, maxi):
    """Refuse après trop d'échecs en dix minutes. Une clé pour l'adresse, une pour le compte visé."""
    t = time.time()
    with _garde:
        if len(_essais) > 5000:  # seuls les vieux échecs s'oublient : en provoquer beaucoup n'efface pas les siens
            for c in [c for c, l in _essais.items() if not l or l[-1] < t - 600]:
                del _essais[c]
            while len(_essais) > 50_000:
                del _essais[next(iter(_essais))]
        for c, m in zip(cles, maxi):
            l = [x for x in _essais.get(c, ()) if x > t - 600]
            if len(l) >= m:
                _essais[c] = l
                raise HTTPException(429, "Trop d'essais. Attends dix minutes.")
            if l:
                _essais[c] = l
            else:
                _essais.pop(c, None)


def _rater(cles):
    with _garde:
        for c in cles:
            _essais.setdefault(c, []).append(time.time())


def freiner(cles, maxi):
    """L'essai compte avant même d'être vérifié : cent essais lancés ensemble ne passent pas tous. `lacher` l'oublie s'il était bon."""
    _freiner(cles, maxi)
    _rater(cles)


def lacher(cles):
    with _garde:
        for c in cles:
            _essais.pop(c, None)


def entrer(req, nom, mdp, porte="ip", maxi=12):
    """La personne qui a ce nom et ce mot de passe. Tant que tu es seul, le nom est facultatif."""
    l, nom = toutes(), nom[:40] if isinstance(nom, str) else ""
    cles = (f"{porte} {adresse(req)}", "nom " + norm(nom))
    freiner(cles, (maxi, 60))
    u = par_nom(nom) if (nom or "").strip() else l[0] if len(l) == 1 else None
    attend = None if u else next(iter(base.sql("SELECT sel, hash FROM inscriptions WHERE cle=?", norm(nom))), None)
    x = u or attend
    bon = secrets.compare_digest(_hacher((mdp or "")[:500], x["sel"] if x else "00" * 16), x["hash"] if x else "")
    if not bon or not u or not u["actif"]:
        if bon and attend:
            raise HTTPException(403, "Ton inscription attend encore l'accord de l'admin.")
        if bon and u:
            raise HTTPException(403, "Ton accès est suspendu.")
        raise HTTPException(403, "Nom ou mot de passe incorrect." if len(l) > 1 else "Mot de passe incorrect.")
    lacher(cles)
    return u


def ouvrir(req, rep: Response, i):
    j = secrets.token_urlsafe(32)
    base.executer("DELETE FROM sessions WHERE expire<?", time.time())
    base.executer("INSERT INTO sessions(jeton,expire,utilisateur) VALUES(?,?,?)", _jeton(j), time.time() + SESSION, i)
    sur = req.url.scheme == "https" or req.headers.get("x-forwarded-proto") == "https"
    rep.set_cookie("tomarr", j, max_age=SESSION, httponly=True, samesite="strict", secure=sur)
    return {"ok": True}


def fermer(req, rep: Response):
    base.executer("DELETE FROM sessions WHERE jeton=?", _jeton(req.cookies.get("tomarr")))
    rep.delete_cookie("tomarr")


_reconnus = {"cle": None, "l": {}}


def reconnaitre(req: Request):
    if not (j := req.cookies.get("tomarr")):
        return None
    j, cle = _jeton(j), base.version("sessions", "utilisateurs")
    if _reconnus["cle"] != cle:  # un compte suspendu ou un appareil déconnecté ne passe plus à la requête suivante
        _reconnus.update(cle=cle, l={})
    connus = _reconnus["l"]
    if (x := connus.get(j)) is None or x[0] <= time.time():
        l = base.sql("SELECT u.*, s.expire session FROM sessions s JOIN utilisateurs u ON u.id=s.utilisateur WHERE s.jeton=? AND s.expire>? AND u.actif=1", j, time.time())
        if not l:
            return None
        connus[j] = x = (l[0]["session"], _personne(l[0]))
    u = dict(x[1])
    if u["vu"] < time.time() - 300:
        base.executer("UPDATE utilisateurs SET vu=? WHERE id=?", time.time(), u["id"])
    return u


async def connecte(req: Request):
    """La porte de chaque route : qui es-tu, et as-tu le droit d'être ici ?"""
    u = reconnaitre(req)
    if not u:
        raise HTTPException(401, "connexion nécessaire")
    if u["niveau"] < DROITS.get(f"{req.method} {req.scope['route'].path}", NIVEAUX["admin"]):
        raise HTTPException(403, "Ton compte n'a pas accès à ça.")
    courant.set(u)
    return u


# ---------- inviter ----------
def inviter(par, role="utilisateur", direct=False, adulte=False, limite=0, pour=None, duree=None):
    """Un lien à usage unique. `pour` : un compte existant, dont la personne choisira un nouveau mot de passe. Sans `par`, elle l'a demandé elle-même : le lien donné par l'admin reste bon."""
    j = secrets.token_urlsafe(18)
    base.executer("DELETE FROM invitations WHERE expire<?", time.time() - 7 * JOUR)
    if pour:
        base.executer("DELETE FROM invitations WHERE pour=?" + ("" if par else " AND par IS NULL"), pour)
    base.executer("INSERT INTO invitations(jeton,cree,expire,par,role,direct,adulte,limite,pour) VALUES(?,?,?,?,?,?,?,?,?)", _jeton(j), time.time(), time.time() + (duree or (2 if pour else 7) * JOUR), par,
                  role if role in NIVEAUX else "utilisateur", int(direct), int(adulte), int(limite), pour)
    return j


def invitation(req, jeton):
    cles = ("invitation " + adresse(req),)
    _freiner(cles, (30,))
    l = base.sql("SELECT * FROM invitations WHERE jeton=? AND expire>?", _jeton(jeton[:200]), time.time())
    if not l:
        _rater(cles)
        raise HTTPException(404, "Ce lien a déjà servi ou n'est plus valable. Demande-en un nouveau.")
    return dict(l[0])


def accepter(req, jeton, nom, mdp, courriel=""):
    """Rend le numéro du compte, et s'il existait déjà : son mot de passe vient alors de changer."""
    v, courriel = invitation(req, jeton), adresse_valable(courriel)
    _verifier_mdp(mdp)
    if not v["pour"]:
        _nom(nom)  # un nom refusé ne doit pas user le lien
    with base.ensemble():
        if not base.sql("DELETE FROM invitations WHERE jeton=? RETURNING jeton", v["jeton"]):  # le premier arrivé l'emporte
            raise HTTPException(404, "Ce lien a déjà servi ou n'est plus valable. Demande-en un nouveau.")
        if v["pour"]:
            changer_mdp(v["pour"], mdp)
            return v["pour"], True
        return creer(nom, mdp, v["role"], v["direct"], v["adulte"], v["limite"], courriel=courriel), False
