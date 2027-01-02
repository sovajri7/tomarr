"""Où chacun en est dans ses livres. Tomarr retient la page tout de suite, puis la confie au compte Grimmory de la personne,
pour qu'elle la retrouve partout. Entre les deux, la plus récente gagne."""
import datetime
import json
import logging
import secrets
import threading
import time

from . import base, bibliotheque, comptes, grimmory
from .texte import norm

journal = logging.getLogger("tomarr")
FRAIS, REPOS = 300, 1800  # au-delà, on redemande à Grimmory, sans faire attendre : toutes les cinq minutes pour qui est là, toutes les demi-heures pour les autres
TOUT = 6 * 3600  # une note ou une étagère changée dans Grimmory ne se voit pas à la trace : tout se relit de temps en temps
STATUTS = {"lu": "READ", "nonlu": "UNREAD", "encours": "READING", "pause": "PAUSED", "abandon": "ABANDONED"}
LUS = {"READ": "lu", "READING": "encours", "RE_READING": "encours", "PARTIALLY_READ": "encours", "PAUSED": "pause", "WONT_READ": "abandon", "ABANDONED": "abandon"}
_sessions, _etats, _verrous, _rates = {}, {}, {}, {}
_verrou = threading.Lock()


# ---------- le compte Grimmory de chacun ----------
def client(u):
    """Grimmory, vu par cette personne. None si elle n'y a pas de compte."""
    if not (grimmory.actif() and u.get("grim_nom") and u.get("grim_mdp")):
        return None
    s = _sessions.setdefault(u["id"], dict.fromkeys(("cle", "jeton", "refus")))
    return grimmory.Client({**base.lire("grimmory"), "utilisateur": u["grim_nom"], "mdp": u["grim_mdp"]}, s)


def preparer(i, presse=False):
    """Ouvre à cette personne son compte dans Grimmory, si elle n'en a pas. Sans lui, Tomarr garde ses lectures chez lui.
    `presse` : elle vient de faire un geste qui en a besoin, on n'attend pas dix minutes après un échec."""
    u = comptes.lire(i)
    if not u or u["grim_nom"] or not grimmory.actif():
        return bool(u and u["grim_nom"])
    with _verrous.setdefault(i, threading.Lock()):  # s'il est justement en train de s'ouvrir, on attend qu'il le soit
        if not (u := comptes.lire(i)) or u["grim_nom"]:
            return bool(u)
        if _rates.get(i, 0) > time.time() - (5 if presse else 600):
            return False
        _rates[i] = time.time()
        try:
            with grimmory.Client() as c:
                pris = {(x.get("username") or "").lower() for x in c.appel("GET", "/users") or []}
                nom = base_ = norm(u["nom"]).replace(" ", "-")[:30] or f"ami-{i}"
                k = 1
                while nom in pris:
                    k += 1
                    nom = f"{base_}-{k}"
                mdp = secrets.token_urlsafe(24)
                c.appel("POST", "/auth/register", json={"username": nom, "password": mdp, "name": u["nom"], "email": f"tomarr-{i}-{secrets.token_hex(3)}@tomarr.invalid", "permissionDownload": True, "selectedLibraries": [b["id"] for b in c.bibliotheques()]})
                ident = next((x["id"] for x in c.appel("GET", "/users") or [] if x.get("username") == nom), None)
        except grimmory.Erreur as e:
            journal.warning("compte de lecture : %s", e)
            return False
        base.executer("UPDATE utilisateurs SET grim_id=?, grim_nom=?, grim_mdp=?, grim_cree=1 WHERE id=?", ident, nom, mdp, i)
        _rates.pop(i, None)
        return True


def relier(u, nom, mdp):
    """Ses lectures viennent d'un compte Grimmory qu'elle avait déjà."""
    s = dict.fromkeys(("cle", "jeton", "refus"))
    with grimmory.Client({**base.lire("grimmory"), "utilisateur": nom, "mdp": mdp}, s) as c:
        ident = c.moi()["id"]
    if u["grim_cree"]:
        _supprimer(u)
    base.executer("UPDATE utilisateurs SET grim_id=?, grim_nom=?, grim_mdp=?, grim_cree=0 WHERE id=?", ident, nom, mdp, u["id"])
    _sessions[u["id"]] = s
    oublier(u["id"])


def detacher(u):
    if u["grim_cree"]:
        return
    base.executer("UPDATE utilisateurs SET grim_id=NULL, grim_nom='', grim_mdp='', grim_cree=0 WHERE id=?", u["id"])
    _sessions.pop(u["id"], None)
    oublier(u["id"])


def _supprimer(u):
    """Le compte que Tomarr avait créé dans Grimmory. Jamais un compte qui existait avant."""
    if u["grim_cree"] and u["grim_id"] and grimmory.actif():
        try:
            with grimmory.Client() as c:
                x = c.appel("GET", f"/users/{int(u['grim_id'])}")
                if x and x.get("username") == u["grim_nom"]:
                    c.appel("DELETE", f"/users/{int(u['grim_id'])}")
        except grimmory.Erreur as e:
            journal.warning("compte de lecture non supprimé : %s", e)


def effacer(u):
    _supprimer(u)
    _sessions.pop(u["id"], None)
    oublier(u["id"])


def oublier(i):
    _etats.pop(i, None)
    base.executer("DELETE FROM cache WHERE cle=?", f"lectures {i}")


# ---------- l'état de tous ses livres ----------
def _temps(s):
    """« 2026-12-28T10:00:00Z » en secondes."""
    try:
        return datetime.datetime.fromisoformat(str(s).replace("Z", "+00:00")).timestamp() if s else 0
    except ValueError:
        return 0


def _part(x):
    return max((float(p.get("percentage") or 0) for p in (x.get(k) or {} for k in ("epubProgress", "pdfProgress", "cbxProgress", "audiobookProgress"))), default=0)


def _trace(u):
    """Ses livres en cours et finis, en deux petites questions. Tant qu'elle ne change pas, relire toute la bibliothèque n'apprendrait rien : pour neuf personnes, Grimmory ne faisait plus que ça."""
    r = []
    try:
        with client(u) as c:
            for s in ("READING", "READ"):
                d = c.appel("GET", "/app/books", params={"page": 0, "size": 100, "status": s})
                if any(x.get("readStatus") != s for x in d["content"]):
                    return None  # ce Grimmory ne sait pas trier ainsi
                r.append([d["totalElements"], sorted(json.dumps([x["id"], x.get("readProgress"), x.get("lastReadTime"), x.get("personalRating")]) for x in d["content"])])
    except (grimmory.Erreur, TypeError, KeyError):
        return None
    return json.dumps(r)


_places = threading.Semaphore(2)  # deux relectures entières à la fois, pas neuf


def _lire_grimmory(u):
    """{livre: [statut, part, note, quand, fini]} et ses étagères, d'après Grimmory."""
    with client(u) as c:
        l, e = c.livres(), c.appel("GET", "/shelves") or []
    etats, moi = {}, u["grim_id"]
    ranges = {}
    for x in l:
        s, p, n = LUS.get(x.get("readStatus") or "", ""), round(min(100, _part(x)), 1), x.get("personalRating")
        if s or p or n:
            etats[str(x["id"])] = [s, p, n, _temps(x.get("lastReadTime")), _temps(x.get("dateFinished"))]
        for t in x.get("shelves") or []:
            ranges.setdefault(t["id"], []).append(x["id"])
    return {"livres": etats, "etageres": [{"id": t["id"], "nom": "Favoris" if t["name"] == "Favorites" else t["name"], "livres": ranges.get(t["id"], [])} for t in e if moi is None or t.get("userId") in (None, moi)]}


def _etat(i):
    if i not in _etats:
        _etats[i] = {"livres": {}, "etageres": [], "quand": 0, "poses": {}, **(base.cache_lire(f"lectures {i}") or {})}
    return _etats[i]


def _relire(i):
    v = _verrous.setdefault(("lire", i), threading.Lock())
    if not v.acquire(blocking=False):
        return
    try:
        u = comptes.lire(i)
        if u and not u["grim_nom"]:
            preparer(i)
            u = comptes.lire(i)
        if not u or not client(u):
            return
        debut = time.time()
        envoyer(u)
        trace, vieux = _trace(u), _etat(i)
        if trace and vieux.get("trace") == trace and debut - vieux["entier"] < TOUT:
            vieux["quand"] = debut
            return
        with _places:
            r = _lire_grimmory(u)
        r.update(quand=debut, entier=debut, trace=trace)
        vieux = _etat(i)
        for k, (quand, x) in list((vieux.get("poses") or {}).items()):  # ce que tu as fait pendant la relecture passe devant
            if quand > debut:
                r["livres"][k] = x
        r["poses"] = {k: v for k, v in (vieux.get("poses") or {}).items() if v[0] > debut}
        _etats[i] = r
        base.cache_ecrire(f"lectures {i}", {k: r[k] for k in ("livres", "etageres", "quand", "entier", "trace")}, 90 * 86400)
    except grimmory.Erreur as e:
        journal.info("lectures : %s", e)
        _etat(i)["essai"] = time.time()
    finally:
        v.release()


def etats(u, attendre=False):
    """L'état connu, tout de suite ; s'il a vieilli, il se relit à côté."""
    i, e = u["id"], _etat(u["id"])
    if grimmory.actif() and time.time() - max(e["quand"], e.get("essai", 0)) > (FRAIS if time.time() - (u.get("vu") or 0) < 900 else REPOS):
        if attendre or not e["quand"] and u["grim_nom"]:
            _relire(i)
        else:
            threading.Thread(target=_relire, args=(i,), daemon=True, name="lectures").start()
    e = _etat(i)
    return {"livres": _meler(i, e), "etageres": e["etageres"], "pret": bool(e["quand"]) or not grimmory.actif()}


def connus(u):
    """Ce que Tomarr sait déjà de ses livres, et quand il l'a appris. Rien n'est redemandé à Grimmory : on regarde plusieurs personnes à la fois."""
    e = _etats.get(u["id"]) or base.cache_lire(f"lectures {u['id']}", True) or {"livres": {}, "quand": 0}
    return _meler(u["id"], e), e["quand"]


def _meler(i, e):
    """Ce que dit Grimmory, et les pages tournées ici depuis."""
    livres = dict(e["livres"])
    for l in base.sql("SELECT livre, part, quand, envoye FROM lectures WHERE utilisateur=?", i):
        a = livres.get(str(l["livre"])) or ["", 0, None, 0, 0]
        if l["quand"] >= a[3] - 1:
            fini = l["part"] >= 99.5
            livres[str(l["livre"])] = ["lu" if fini else a[0] if a[0] in ("lu", "pause", "abandon") and l["envoye"] and l["quand"] <= a[3] + 1 else "encours", l["part"], a[2], l["quand"], a[4] or (l["quand"] if fini else 0)]
    return livres


def _poser(u, livre, **k):
    """Retient tout de suite un geste, sans attendre la prochaine relecture."""
    e = _etat(u["id"])
    x = list(e["livres"].get(str(livre)) or ["", 0, None, 0, 0])
    for c, v in k.items():
        x[("statut", "part", "note", "quand", "fini").index(c)] = v
    e["livres"][str(livre)] = x
    e.setdefault("poses", {})[str(livre)] = (time.time(), x)
    e["trace"] = None


# ---------- la page où l'on est ----------
def position(u, livre, genre):
    """Où reprendre : {position, part}, la plus récente entre ici et Grimmory."""
    l = base.sql("SELECT position, part, quand FROM lectures WHERE utilisateur=? AND livre=?", u["id"], livre)
    ici = {"position": json.loads(l[0]["position"]), "part": l[0]["part"], "quand": l[0]["quand"]} if l else None
    c = client(u)
    if not c:
        return ici
    try:
        with c:
            x = c.appel("GET", f"/app/books/{livre}", patience=4) or {}
    except grimmory.Erreur:
        return ici
    p, la = x.get({"page": "cbxProgress", "pdf": "pdfProgress", "texte": "epubProgress", "son": "audiobookProgress"}[genre]) or {}, None
    if p.get("percentage"):
        pos = {"page": p.get("page")} if genre in ("page", "pdf") else {"cfi": p.get("cfi"), "href": p.get("href")} if genre == "texte" else {"ms": p.get("trackPositionMs") if p.get("trackIndex") else p.get("positionMs"), "piste": p.get("trackIndex") or 0}
        la = {"position": pos, "part": round(float(p["percentage"]), 1), "quand": _temps(p.get("updatedAt"))}
    return max((v for v in (ici, la) if v), key=lambda v: (v["quand"], v is ici), default=None)


def retenir(u, livre, genre, pos, part, quand=None):
    part = round(max(0, min(100, float(part))), 1)
    base.executer("INSERT INTO lectures(utilisateur,livre,position,part,quand,envoye) VALUES(?,?,?,?,?,0) ON CONFLICT(utilisateur,livre) DO UPDATE SET position=excluded.position, part=excluded.part, quand=excluded.quand, envoye=0",
                  u["id"], livre, json.dumps({**pos, "genre": genre}), part, quand or time.time())


_envois = {}


def envoyer(u, livre=None):
    """Confie à Grimmory ce qui n'y est pas encore. Ce qui échoue repartira la prochaine fois."""
    if not u["grim_nom"] or not grimmory.actif():
        return
    with _verrous.setdefault(("envoi", u["id"]), threading.Lock()):
        l = [dict(x) for x in base.sql("SELECT livre, position, part, quand FROM lectures WHERE utilisateur=? AND envoye=0" + (" AND livre=?" if livre else ""), *([u["id"], livre] if livre else [u["id"]]))]
        if not l:
            return
        fiches = {f["id"]: f for f in bibliotheque.index().get("fiches") or []}
        with client(u) as c:
            for x in l:
                p, f = json.loads(x["position"]), fiches.get(x["livre"]) or {}
                g = p.get("genre")
                d = {"positionData": str(p.get("page") or 1)} if g in ("page", "pdf") else {"positionData": p.get("cfi"), "positionHref": p.get("href")} if g == "texte" else {"positionData": str(int(p.get("ms") or 0)), "positionHref": str(int(p.get("piste") or 0))}
                if not f.get("fid"):
                    base.executer("UPDATE lectures SET envoye=1 WHERE utilisateur=? AND livre=?", u["id"], x["livre"])
                    continue
                try:
                    c.appel("POST", "/books/progress", patience=15, json={"bookId": x["livre"], "fileProgress": {"bookFileId": f["fid"], **d, "progressPercent": x["part"]}})
                except grimmory.Refus:
                    return
                except grimmory.Erreur as e:
                    journal.info("progression : %s", e)
                    if "injoignable" in str(e) or "répond" in str(e) or "répondre" in str(e):
                        return
                base.executer("UPDATE lectures SET envoye=1 WHERE utilisateur=? AND livre=? AND quand=?", u["id"], x["livre"], x["quand"])


def bientot(u):
    """La page change vite : on n'écrit à Grimmory que quand on s'arrête dix secondes dessus."""
    cle = u["id"]
    if (t := _envois.pop(cle, None)) is not None:
        t.cancel()

    def f():
        _envois.pop(cle, None)
        try:
            envoyer(comptes.lire(u["id"]) or u)
        except grimmory.Erreur as e:
            journal.info("progression : %s", e)
    _envois[cle] = t = threading.Timer(10, f)
    t.daemon = True
    t.start()


# ---------- lu, noté, rangé sur une étagère ----------
def _compte(u):
    c = client(u) or (preparer(u["id"], presse=True) and client(comptes.lire(u["id"])))
    if not c:
        raise grimmory.Erreur("Grimmory n'est pas relié, impossible de le retenir")
    return c


def marquer(u, livres, statut):
    with _compte(u) as c:
        for k in range(0, len(livres), 200):
            lot = livres[k:k + 200]
            if statut == "nonlu":
                c.appel("POST", "/books/reset-progress", params={"type": "BOOKLORE"}, json=lot, patience=60)
            c.appel("POST", "/books/status", json={"bookIds": lot, "status": STATUTS[statut]}, patience=60)
    t = time.time()
    for i in livres:
        base.executer("DELETE FROM lectures WHERE utilisateur=? AND livre=?", u["id"], i)
        _poser(u, i, statut="" if statut == "nonlu" else statut, quand=t, **({"part": 0, "fini": 0} if statut == "nonlu" else {"part": 100, "fini": t} if statut == "lu" else {}))


def noter(u, livre, note):
    with _compte(u) as c:
        if note:
            c.appel("PUT", "/books/personal-rating", json={"ids": [livre], "rating": note})
        else:
            c.appel("POST", "/books/reset-personal-rating", json=[livre])
    _poser(u, livre, note=note or None)


def etagere(u, geste, i=None, nom="", ajouter=(), retirer=()):
    with _compte(u) as c:
        if geste == "creer":
            r = c.appel("POST", "/shelves", json={"name": nom, "icon": "bookmark", "iconType": "LUCIDE", "publicShelf": False})
        elif geste == "renommer":
            avant = next((x for x in c.appel("GET", "/shelves") or [] if x["id"] == i), {})  # son icône et son partage ne changent pas
            r = c.appel("PUT", f"/shelves/{i}", json={"icon": "bookmark", "iconType": "LUCIDE", "publicShelf": False, **{k: avant[k] for k in ("icon", "iconType", "publicShelf") if avant.get(k)}, "name": nom})
        elif geste == "supprimer":
            r = c.appel("DELETE", f"/shelves/{i}")
        else:
            r = None
            for l, a, b in ((ajouter, [i], []), (retirer, [], [i])):
                if l:
                    c.appel("POST", "/books/shelves", json={"bookIds": list(l), "shelvesToAssign": a, "shelvesToUnassign": b}, patience=60)
    e = _etat(u["id"])
    l = [dict(x) for x in e["etageres"]]
    if geste == "creer":
        l.append({"id": r["id"], "nom": nom, "livres": []})
    elif geste == "supprimer":
        l = [x for x in l if x["id"] != i]
    for x in l:
        if x["id"] == i and geste == "renommer":
            x["nom"] = nom
        elif x["id"] == i:
            x["livres"] = [b for b in dict.fromkeys([*x["livres"], *ajouter]) if b not in retirer]
    e["etageres"], e["trace"] = l, None
    return r["id"] if geste == "creer" else i


# ---------- ce que l'accueil propose de reprendre ----------
def reprendre(u, maxi=300):
    """Les livres commencés, le dernier ouvert d'abord ; et quand on vient de finir un tome, le suivant."""
    i, e = bibliotheque.index().get("fiches") or [], etats(u)["livres"]
    par, suites, r = {f["id"]: f for f in i}, {}, []
    rangs = {}
    for f in i:
        if f["serie"] and f["numero"] is not None:
            rangs.setdefault((f["sorte"], f["serie"]), {})[f["numero"]] = f
    for k, (statut, part, _, quand, fini) in sorted(e.items(), key=lambda x: -x[1][3]):
        f = par.get(int(k))
        if not f or not bibliotheque.lire(f):
            continue
        serie = (f["sorte"], f["serie"])
        if statut == "lu" or part >= 99.5:
            t = rangs.get(serie) if f["serie"] and f["numero"] is not None else None
            if t and max(quand, fini) > time.time() - 60 * 86400 and serie not in suites:
                n = min((n for n in t if n > f["numero"]), default=None)
                x = e.get(str(t[n]["id"])) if n is not None else None
                suites[serie] = None
                if n is not None and bibliotheque.lire(t[n]) and not (x and (x[0] in ("lu", "abandon", "pause") or x[1])):
                    r.append((max(quand, fini), {**_carte(t[n]), "avance": 0, "suite": True}))
            continue
        if statut in ("pause", "abandon", "") and not (statut == "" and part):
            continue
        if serie[1] and serie in suites:
            continue  # un seul tome par série : le dernier ouvert
        if f["numero"] is not None and f["serie"]:
            suites[serie] = None
        r.append((quand, {**_carte(f), "avance": round(part), "suite": False}))
    return [x for _, x in sorted(r, key=lambda x: -x[0])[:maxi]]


def _carte(f):
    from . import parcourir
    return {"id": f["id"], "titre": f["titre"], "serie": f["nom_serie"] if f["numero"] is not None and f["serie"] else None, "numero": f["numero"], "auteur": ", ".join(f["auteurs"][:2]), "image": parcourir.image(f), "lire": f["id"], "genre": parcourir.categorie(f)}
