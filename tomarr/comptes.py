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
PREFS = {"theme": "sombre", "masquer": False, "ecartes": {}, "lecteurs": {}, "texte": {}, "photo": "", "accueil": [], "langue": "", "livres": "", "soutien": True, "ecran": {}, "public": False, "choix_public": False, "discrets": {}, "liste_publique": False, "mot": "", "vitrine": []}  # « choix_public » : a répondu. À part, car la version 31 écrivait « public : non » avec n'importe quel autre réglage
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
    "POST /api/journal": TOUS, "POST /api/catalogue": TOUS, "POST /api/demandes": TOUS, "GET /api/souhaits": TOUS, "POST /api/souhaits/vus": TOUS, "DELETE /api/souhaits/{i}": TOUS,
    # lire
    **dict.fromkeys(("GET /api/bibliotheque", "GET /api/lectures", "GET /api/reprendre", "GET /api/alire", "GET /api/livre/{i}", "GET /api/livre/{i}/pages", "GET /api/livre/{i}/doubles",
                     "GET /api/livre/{i}/page/{n}", "GET /api/livre/{i}/texte/{k}", "GET /api/livre/{i}/piece/{nom:path}", "GET /api/livre/{i}/son/{k}", "GET /api/livre/{i}/fichier", "PUT /api/livre/{i}/position", "PUT /api/livres/statut", "GET /api/envies", "PUT /api/envie", "GET /api/calendrier", "PUT /api/livre/{i}/note",
                     "POST /api/etageres", "PUT /api/etageres/{i}", "DELETE /api/etageres/{i}", "PUT /api/etageres/{i}/livres"), TOUS),
    # ce que les autres lisent
    **dict.fromkeys(("GET /api/communaute", "GET /api/communaute/choix", "GET /api/communaute/{i}", "PUT /api/communaute/cacher"), TOUS),
    # ses listes, et celles que les autres partagent
    **dict.fromkeys(("GET /api/listes", "POST /api/listes", "POST /api/listes/pour", "GET /api/listes/{i}", "PATCH /api/listes/{i}", "DELETE /api/listes/{i}", "PUT /api/listes/{i}/oeuvre", "PUT /api/listes/{i}/ordre"), TOUS),
    # ses liseuses
    **dict.fromkeys(("GET /api/liseuses", "POST /api/liseuses", "PATCH /api/liseuses/{i}", "DELETE /api/liseuses/{i}", "GET /api/liseuses/{i}/kobo", "POST /api/liseuses/{i}/cle", "POST /api/liseuses/{i}/envoyer",
                     "POST /api/liseuses/koreader", "GET /api/envois", "DELETE /api/envois/{i}"), TOUS),
    # tenir la maison
    **dict.fromkeys(("GET /api/demandes", "PATCH /api/demandes/{i}", "DELETE /api/demandes/{i}", "POST /api/demandes/{i}/refuser", "POST /api/demandes/{i}/a-part", "POST /api/demandes/refuser", "POST /api/demandes/retirer", "POST /api/demandes/{i}/chercher", "POST /api/complet",
                     "POST /api/souhaits/{i}/repondre", "POST /api/auteurs", "DELETE /api/auteurs/{i}", "GET /api/telechargements", "POST /api/telechargements/vider", "POST /api/telechargements/{i}/reessayer",
                     "DELETE /api/telechargements/{i}", "POST /api/depots/trancher", "GET /api/comparer/depot", "GET /api/comparer/page", "GET /api/comparer/couverture", "GET /api/comparer/demande/{i}", "GET /api/comparer/trouve/{i}", "GET /api/comparer/livre/{i}", "POST /api/versions", "POST /api/fouiller", "GET /api/versions/{vid}/contenu", "POST /api/telecharger", "POST /api/lien", "POST /api/lien/prendre",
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
    base.executer("DELETE FROM invitations WHERE pour=? OR par=? AND role<>'utilisateur'", i, i)  # un lien demandé avant ne sert plus, et celui qui donne des pouvoirs non plus : un autre l'a peut-être préparé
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
CLOUDFLARE = [ipaddress.ip_network(x) for x in """173.245.48.0/20 103.21.244.0/22 103.22.200.0/22 103.31.4.0/22 141.101.64.0/18 108.162.192.0/18 190.93.240.0/20 188.114.96.0/20 197.234.240.0/22 198.41.128.0/17
    162.158.0.0/15 104.16.0.0/13 104.24.0.0/14 172.64.0.0/13 131.0.72.0/22 2400:cb00::/32 2606:4700::/32 2803:f800::/32 2405:b500::/32 2405:8100::/32 2a06:98c0::/29 2c0f:f248::/32""".split()]  # cloudflare.com/ips


def _ip(x):
    try:
        a = ipaddress.ip_address(x.strip().strip("[]"))
        return getattr(a, "ipv4_mapped", None) or a
    except ValueError:
        return None


def adresse(req: Request):
    """L'adresse du visiteur. Une liste d'adresses n'est crue que si une machine de la maison l'apporte, et par la fin : chaque relais y ajoute celui qui lui parle, le début n'est que ce que le visiteur a bien voulu écrire."""
    a = _ip(req.client.host) if req.client else None
    if a and not a.is_global:
        a = next((x for x in map(_ip, reversed(",".join(req.headers.getlist("x-forwarded-for")).split(","))) if not x or x.is_global), None) or a
        if any(a in r for r in CLOUDFLARE):  # le dernier relais est Cloudflare : lui sait qui a appelé, et personne n'écrit cet en-tête à sa place
            a = _ip(req.headers.get("cf-connecting-ip", "")) or a
    if not a:
        return "?"
    return str(ipaddress.ip_network((a, 64), strict=False).network_address) + "/64" if a.version == 6 else str(a)  # un abonné en IPv6 a des milliards d'adresses, mais un seul réseau


# ---------- le tout premier compte ----------
_code = {"v": None}
MAISON = (".local", ".lan", ".home", ".internal", ".localdomain", ".home.arpa", ".ts.net")


def dehors(req):
    """Cette visite vient-elle d'internet ? Son adresse le dit, ou le nom public par lequel elle est arrivée."""
    try:
        a, h = _ip(adresse(req).split("/")[0]), (req.url.hostname or "").lower().rstrip(".")
    except ValueError:
        return True
    ip = _ip(h)
    return not a or a.is_global or (ip.is_global if ip else "." in h and not h.endswith(MAISON))


def code_premier():
    """Ce qu'il faut donner pour créer le premier compte depuis internet : le premier venu ne prend pas la place. Écrit dans le journal seulement, et neuf à chaque démarrage."""
    if not _code["v"]:
        c = "".join(secrets.choice("ABCDEFGHJKMNPQRSTUVWXYZ23456789") for _ in range(8))
        _code["v"] = f"{c[:4]}-{c[4:]}"
    return _code["v"]


def premier(req, code):
    """À la maison, le premier venu est le bon. Depuis internet, il doit avoir lu le journal."""
    if not dehors(req):
        return
    cles = (f"premier {adresse(req)}", "premier")
    freiner(cles, (8, 60))
    if not secrets.compare_digest(re.sub(r"[^A-Z0-9]", "", code.upper()[:40]), code_premier().replace("-", "")):
        raise HTTPException(403, "Ce n'est pas le bon code. Il est écrit dans le journal de Tomarr : docker logs tomarr")
    lacher(cles)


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


def rendre(cles):
    """Cet essai-là était bon, lui seul s'oublie. Les ratés d'avant comptent encore : entrer chez soi ne remet pas à zéro ce qu'on tente chez les autres."""
    with _garde:
        for c in cles:
            if _essais.get(c):
                _essais[c].pop()


def _lieux(u):
    return {k: t for k, t in (base.cache_lire(f"lieux {u['id']}") or {}).items() if t > time.time() - 90 * JOUR}


def _retenir_lieu(u, ici):
    """D'où cette personne entre d'habitude. L'adresse elle-même n'est écrite nulle part."""
    l = _lieux(u)
    if l.get(ici, 0) < time.time() - 7 * JOUR:
        base.cache_ecrire(f"lieux {u['id']}", dict(sorted({**l, ici: time.time()}.items(), key=lambda x: -x[1])[:20]), 90 * JOUR)


def entrer(req, nom, mdp, porte="ip", maxi=12):
    """La personne qui a ce nom et ce mot de passe. Tant que tu es seul, le nom est facultatif."""
    l, nom = toutes(), nom[:40] if isinstance(nom, str) else ""
    u = par_nom(nom) if (nom or "").strip() else l[0] if len(l) == 1 else None
    ici = base.sceau("lieu " + adresse(req))
    cles = (f"{porte} {adresse(req)}", *(() if u and ici in _lieux(u) else ("nom " + norm(nom),)))  # ce que des inconnus essaient ailleurs ne ferme pas la porte à un habitué
    freiner(cles, (maxi, 60))
    attend = None if u else next(iter(base.sql("SELECT sel, hash FROM inscriptions WHERE cle=?", norm(nom))), None)
    x = u or attend
    bon = secrets.compare_digest(_hacher((mdp or "")[:500], x["sel"] if x else "00" * 16), x["hash"] if x else "")
    if not bon or not u or not u["actif"]:
        if bon and attend:
            raise HTTPException(403, "Ton inscription attend encore l'accord de l'admin.")
        if bon and u:
            raise HTTPException(403, "Ton accès est suspendu.")
        raise HTTPException(403, "Nom ou mot de passe incorrect." if len(l) > 1 else "Mot de passe incorrect.")
    rendre(cles)
    _retenir_lieu(u, ici)
    return u


def ouvrir(req, rep: Response, i):
    j = secrets.token_urlsafe(32)
    base.executer("DELETE FROM sessions WHERE expire<?", time.time())
    base.executer("INSERT INTO sessions(jeton,expire,utilisateur) VALUES(?,?,?)", _jeton(j), time.time() + SESSION, i)
    rep.set_cookie(SUR if en_https(req) else "tomarr", j, max_age=SESSION, httponly=True, samesite="strict", secure=en_https(req))
    return {"ok": True}


SUR = "__Host-tomarr"  # en https : un site voisin, sur le même domaine, ne peut pas en poser un à sa place


def en_https(req):
    return req.url.scheme == "https" or req.headers.get("x-forwarded-proto") == "https"


def temoin(req):
    """Ce que le navigateur garde pour prouver qu'on est entré."""
    return req.cookies.get(SUR) or req.cookies.get("tomarr")


def fermer(req, rep: Response):
    base.executer("DELETE FROM sessions WHERE jeton IN (?,?)", _jeton(req.cookies.get(SUR)), _jeton(req.cookies.get("tomarr")))
    rep.delete_cookie("tomarr")
    if en_https(req):
        rep.delete_cookie(SUR, secure=True, httponly=True, samesite="strict")


_reconnus = {"cle": None, "l": {}}


def reconnaitre(req: Request):
    if not (j := temoin(req)):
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
        u["vu"] = time.time()
        base.executer("UPDATE utilisateurs SET vu=? WHERE id=?", u["vu"], u["id"])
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
