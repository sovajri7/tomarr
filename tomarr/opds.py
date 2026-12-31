"""La bibliothèque vue d'une liseuse. Le même arbre sert deux fois : en catalogue OPDS pour les applications (/opds), et en pages
toutes simples pour le navigateur d'une liseuse (/liseuse) : du noir, du blanc, de gros liens, et pas une ligne de JavaScript."""
import base64
import binascii
import datetime
import re
import time
import unicodedata
from html import escape
from urllib.parse import quote

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse

from . import base, bibliotheque, communaute, comptes, langue, lecture, lectures, liseuses, listes, livres, miniatures, parcourir
from .liseuses import MIMES, extension, lisible, nom_de, nom_fichier
from .texte import norm

routes = APIRouter()
GENRES = {"livre": "Livres", "manga": "Mangas", "bd": "BD", "comic": "Comics", "webtoon": "Webtoons"}
LOT, LETTRES = 40, 90  # livres par page ; au-delà de tant de titres, on passe par l'alphabet
SESSION = 730 * 86400
RE_ARTICLE = re.compile(r"^(?:l'|l’|les? |la |the |une? |a )", re.I)
INTERDITS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")


def x(s):
    return escape(INTERDITS.sub("", str(s or "")))


# ---------- l'arbre ----------
def _tri(titre):
    return norm(RE_ARTICLE.sub("", titre or ""))


def _lettre(titre):
    c = unicodedata.normalize("NFKD", _tri(titre)[:1]).upper()[:1]
    return c if "A" <= c <= "Z" else "0-9"


def _fiches():
    return [f for f in bibliotheque.index().get("fiches") or [] if lisible(f)]


def _rayon(genre):
    """Un rayon : ses séries d'un côté, ses livres seuls de l'autre, mêlés par ordre alphabétique."""
    series, l = {}, []
    for f in _fiches():
        if parcourir.categorie(f) != genre:
            continue
        if f["numero"] is not None and f["serie"]:
            series.setdefault(f["serie"], []).append(f)
        else:
            l.append((_tri(f["titre"]), f["titre"], f))
    for cle, t in series.items():
        if len(t) == 1 and genre == "livre":
            l.append((_tri(t[0]["titre"]), t[0]["titre"], t[0]))
        else:
            l.append((_tri(t[0]["nom_serie"]), t[0]["nom_serie"], (cle, len(t))))
    return sorted(l, key=lambda e: e[0])


def _noeud(titre, liens=(), livres_=(), page=1, total=0):
    return {"titre": titre, "liens": list(liens), "livres": list(livres_), "page": page, "pages": max(1, -(-total // LOT))}


def _entrees(titre, l, genre, page):
    """Une page de rayon : des séries à ouvrir et des livres à prendre."""
    lot = l[(page - 1) * LOT:page * LOT]
    return _noeud(titre, [(n, f"serie/{genre}/{quote(e[0], safe='')}", f"{e[1]} tome{'s' if e[1] > 1 else ''}") for _, n, e in lot if isinstance(e, tuple)], [e for _, _, e in lot if not isinstance(e, tuple)], page, len(l))


def _suite(titre, l, page):
    return _noeud(titre, (), l[(page - 1) * LOT:page * LOT], page, len(l))


def _choisis(ids):
    par = {f["id"]: f for f in _fiches()}
    return [par[i] for i in ids if i in par]


def _envoyes(lis):
    return _choisis([e["livre"] for e in base.sql("SELECT livre FROM envois WHERE liseuse=? AND etat='pret' ORDER BY pris>0, id DESC LIMIT 200", lis["id"])])


def _prets(u, oeuvres):
    """Ce qui se lit tout de suite dans une liste : le livre, ou le premier tome pas encore lu quand c'est une série."""
    lus, r = lectures.etats(u)["livres"], []
    for o in oeuvres:
        l = communaute.exemplaires(o)
        if len(l) > 1:
            l = [f for f in l if (lus.get(str(f["id"])) or [""])[0] != "lu"]
        r += [f["id"] for f in l[:1]]
    return _choisis(r)


def _trouver(q):
    mots, r = norm(q).split(), []
    for f in _fiches() if mots else ():
        t = norm(f"{f['nom_serie'] if f['numero'] is not None else ''} {f['titre']} {' '.join(f['auteurs'])}")
        if all(m in t for m in mots):
            r.append((not t.startswith(mots[0]), _tri(nom_de(f)[:200]) if f["numero"] is None else _tri(f["nom_serie"]), f["numero"] or 0, f))
    return [e[3] for e in sorted(r, key=lambda e: e[:3])[:400]]


def noeud(u, lis, chemin, page=1, q=""):
    page = max(1, min(page, 5000))
    p = [s for s in chemin.split("/") if s]
    if not p:
        n = {g: 0 for g in GENRES}
        for f in _fiches():
            g = parcourir.categorie(f)
            n[g] = n.get(g, 0) + 1
        envoyes, rangs, miennes = _envoyes(lis), [t for t in lectures.etats(u)["etageres"] if t["livres"]], [x for x in listes.de(u)[1:] if x["oeuvres"]]
        return _noeud("Tomarr", [*([("Envoyés ici", "envoyes", f"{len(envoyes)} livre{'s' if len(envoyes) > 1 else ''}")] if envoyes else []), ("En cours de lecture", "en-cours", ""), ("Derniers arrivés", "arrivees", ""), ("À lire", "liste", ""), *([("Mes listes", "listes", f"{len(miennes)} liste{'s' if len(miennes) > 1 else ''}")] if miennes else []),
                                 *((nom, f"rayon/{g}", f"{n[g]} livre{'s' if n[g] > 1 else ''}") for g, nom in GENRES.items() if n.get(g)), *([("Mes étagères", "etageres", f"{len(rangs)} étagère{'s' if len(rangs) > 1 else ''}")] if rangs else [])])
    if p == ["envoyes"]:
        return _suite("Envoyés ici", _envoyes(lis), page)
    if p == ["en-cours"]:
        return _suite("En cours de lecture", _choisis([r["id"] for r in lectures.reprendre(u)]), page)
    if p == ["arrivees"]:
        return _suite("Derniers arrivés", sorted(_fiches(), key=lambda f: -f["id"])[:400], page)
    if p == ["liste"]:
        return _suite("À lire", _prets(u, [x["oeuvre"] for x in listes.a_lire(u)["oeuvres"]]), page)
    if p == ["listes"]:
        return _noeud("Mes listes", [(x["nom"], f"liste/{x['id']}", f"{len(x['oeuvres'])} livre{'s' if len(x['oeuvres']) > 1 else ''}") for x in listes.de(u)[1:] if x["oeuvres"]])
    if len(p) == 2 and p[0] == "liste":
        t = next((x for x in listes.de(u)[1:] if str(x["id"]) == p[1]), None)
        if t:
            return _suite(t["nom"], _prets(u, [x["oeuvre"] for x in t["oeuvres"]]), page)
    if p == ["chercher"]:
        return _suite(f"« {q[:60]} »", _trouver(q[:120]), page)
    if p == ["etageres"]:
        return _noeud("Mes étagères", [(t["nom"], f"etagere/{t['id']}", f"{len(t['livres'])} livre{'s' if len(t['livres']) > 1 else ''}") for t in lectures.etats(u)["etageres"] if t["livres"]])
    if len(p) == 2 and p[0] == "etagere":
        t = next((t for t in lectures.etats(u)["etageres"] if str(t["id"]) == p[1]), None)
        if t:
            return _suite(t["nom"], sorted(_choisis(t["livres"]), key=lambda f: (_tri(f["nom_serie"] or f["titre"]), f["numero"] or 0)), page)
    if len(p) in (2, 3) and p[0] == "rayon" and p[1] in GENRES:
        l = _rayon(p[1])
        if len(p) == 3:
            return _entrees(f"{GENRES[p[1]]}, {p[2]}", [e for e in l if _lettre(e[1]) == p[2]], p[1], page)
        if len(l) <= LETTRES:
            return _entrees(GENRES[p[1]], l, p[1], page)
        par = {}
        for e in l:
            par[_lettre(e[1])] = par.get(_lettre(e[1]), 0) + 1
        return _noeud(GENRES[p[1]], [(c, f"rayon/{p[1]}/{c}", f"{k} titre{'s' if k > 1 else ''}") for c, k in sorted(par.items(), key=lambda e: (e[0] != "0-9", e[0]))])
    if len(p) == 3 and p[0] == "serie":
        t = sorted((f for f in _fiches() if f["serie"] == p[2] and f["numero"] is not None and parcourir.categorie(f) == p[1]), key=lambda f: f["numero"])
        if t:
            return _suite(t[0]["nom_serie"], t, page)
    raise HTTPException(404, "Cette page n'existe pas.")


# ---------- donner un fichier, une couverture ----------
def _donner(lis, i):
    f = livres._ouvrir(lecture.fiche, i)
    if not lisible(f):
        raise HTTPException(415, "Ce format ne se lit pas sur une liseuse.")
    e = base.sql("SELECT id FROM envois WHERE liseuse=? AND livre=? AND etat='pret'", lis["id"], i)
    p = liseuses.fichier_pret(e[0]["id"]) if e else None
    p = p or livres._ouvrir(lecture.chemin, f)
    if p.is_dir():
        raise HTTPException(415, "Ce format ne se lit pas sur une liseuse.")
    if e:
        base.executer("UPDATE envois SET pris=? WHERE id=?", time.time(), e[0]["id"])
    ext = p.suffix[1:].lower()
    return FileResponse(p, filename=nom_fichier(f, ext), media_type=MIMES.get(ext, "application/octet-stream"))


def _face(i):
    try:
        c = miniatures.prendre(i, str(lecture.fiche(i).get("couv") or ""), 2)
    except lecture.Erreur:
        c = None
    if not c:
        raise HTTPException(404, "Pas de couverture.")
    return Response(c[1], media_type=c[0], headers={"Cache-Control": "private, max-age=86400"})


# ---------- OPDS ----------
def _entrer(req):
    """La personne et son application : avec le nom et le mot de passe de Tomarr, ou avec un mot de passe fait pour cette application."""
    a, r = req.headers.get("authorization") or "", None
    if a[:6].lower() == "basic ":
        try:
            nom, _, mdp = base64.b64decode(a[6:1000], validate=True).decode("utf-8", "replace").partition(":")
        except (binascii.Error, ValueError):
            nom = mdp = ""
        if liseuses.RE_CLE.fullmatch(mdp.strip()):
            cles = ("opds " + comptes.adresse(req),)
            comptes.freiner(cles, (25,))
            if r := liseuses.par_jeton(liseuses.propre(mdp), ("appli",)):
                comptes.lacher(cles)
        if r := r or (liseuses.par_mot_de_passe(req, nom, mdp) if mdp else None):
            comptes.courant.set(r[0])
            return r
    raise HTTPException(401, "Il faut ton nom et ton mot de passe de Tomarr.", headers={"WWW-Authenticate": 'Basic realm="Tomarr", charset="UTF-8"'})


def _date(t=None):
    return datetime.datetime.fromtimestamp(t or time.time(), datetime.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


NAV, ACQ = "application/atom+xml;profile=opds-catalog;kind=navigation", "application/atom+xml;profile=opds-catalog;kind=acquisition"


def _atom(n, chemin, q=""):
    ici = "/opds" + (f"/{quote(chemin)}" if chemin else "")
    lien = lambda page: x(f"{ici}?" + (f"q={quote(q)}&" if q else "") + f"page={page}")
    genre = ACQ if n["livres"] else NAV
    r = [f'<?xml version="1.0" encoding="UTF-8"?>\n<feed xmlns="http://www.w3.org/2005/Atom" xmlns:dc="http://purl.org/dc/terms/" xmlns:opds="http://opds-spec.org/2010/catalog"><id>urn:tomarr:{x(chemin or "racine")}{x(":" + q if q else "")}</id><title>{x(n["titre"])}</title><updated>{_date()}</updated><author><name>Tomarr</name></author>',
         f'<link rel="self" href="{lien(n["page"])}" type="{genre}"/><link rel="start" href="/opds" type="{NAV}"/><link rel="search" href="/opds/recherche.xml" type="application/opensearchdescription+xml"/>']
    if n["page"] > 1:
        r.append(f'<link rel="previous" href="{lien(n["page"] - 1)}" type="{genre}"/>')
    if n["page"] < n["pages"]:
        r.append(f'<link rel="next" href="{lien(n["page"] + 1)}" type="{genre}"/>')
    for titre, vers, detail in n["liens"]:
        r.append(f'<entry><title>{x(titre)}</title><id>urn:tomarr:{x(vers)}</id><updated>{_date()}</updated><content type="text">{x(detail)}</content><link rel="subsection" href="/opds/{x(vers)}" type="{ACQ}"/></entry>')
    for f in n["livres"]:
        e, i = extension(f), f["id"]
        dos = " : ".join(filter(None, [f["titre"] if f["titre"] != nom_de(f) else "", base.cache_lire(f"dos {i}")]))  # le résumé, quand Tomarr l'a déjà lu
        try:
            quand = _date(datetime.datetime.fromisoformat((f.get("ajout") or "")[:19]).replace(tzinfo=datetime.UTC).timestamp())
        except ValueError:
            quand = _date()
        r.append(f'<entry><title>{x(nom_de(f))}</title><id>urn:tomarr:livre:{i}</id><updated>{quand}</updated>' + "".join(f"<author><name>{x(a)}</name></author>" for a in f["auteurs"][:4]) + (f"<dc:language>{x(f['langue'])}</dc:language>" if f.get("langue") else "") + "".join(f'<category term="{x(g)}" label="{x(g)}"/>' for g in (f.get("genres") or [])[:5])
                 + (f'<content type="text">{x(dos)}</content>' if dos else "") + f'<link rel="http://opds-spec.org/image" href="/opds/couverture/{i}" type="image/jpeg"/><link rel="http://opds-spec.org/image/thumbnail" href="/opds/couverture/{i}" type="image/jpeg"/>'
                 f'<link rel="http://opds-spec.org/acquisition" href="/opds/livre/{i}/{quote(nom_fichier(f))}" type="{MIMES[e]}" length="{int(f.get("ko") or 0) * 1000}"/></entry>')
    return Response("".join(r) + "</feed>", media_type=genre + ";charset=utf-8")


@routes.api_route("/opds/recherche.xml", methods=["GET", "HEAD"])
def opds_recherche(req: Request):
    _entrer(req)
    return Response(f'<?xml version="1.0" encoding="UTF-8"?><OpenSearchDescription xmlns="http://a9.com/-/spec/opensearch/1.1/"><ShortName>Tomarr</ShortName><Description>Chercher dans la bibliothèque</Description><InputEncoding>UTF-8</InputEncoding><Url type="application/atom+xml" template="{x(liseuses._ici(req))}/opds/chercher?q={{searchTerms}}"/></OpenSearchDescription>', media_type="application/opensearchdescription+xml")


@routes.api_route("/opds/livre/{i}/{nom}", methods=["GET", "HEAD"])
def opds_livre(req: Request, i: int, nom: str):
    return _donner(_entrer(req)[1], i)


@routes.api_route("/opds/couverture/{i}", methods=["GET", "HEAD"])
def opds_couverture(req: Request, i: int):
    _entrer(req)
    return _face(i)


@routes.api_route("/opds", methods=["GET", "HEAD"])
@routes.api_route("/opds/{chemin:path}", methods=["GET", "HEAD"])
def opds(req: Request, chemin: str = "", page: int = 1, q: str = ""):
    if req.headers.get("sec-fetch-dest") == "document" or req.headers.get("upgrade-insecure-requests"):  # ouverte dans un navigateur : cette adresse n'est pas une page
        l = langue.de(None, req)
        return _page("Tomarr", f'<h1>Cette adresse va dans une application de lecture</h1><p>KOReader, Moon+ Reader, Librera, Panels… : ajoute-y un catalogue OPDS avec cette adresse, ton nom et ton mot de passe de Tomarr.</p><p class=c style="font-size:1.1em;letter-spacing:0;padding:.7em .4em">{x(liseuses._ici(req))}/opds</p><p class=h><a href="/">Ouvrir Tomarr</a></p>', l=l)
    u, lis = _entrer(req)
    chemin = chemin.strip("/")
    n, l = noeud(u, lis, chemin, page, q), langue.de(u)
    n["titre"], n["liens"] = langue.tr(n["titre"], l), [(langue.tr(t, l), vers, langue.tr(d, l)) for t, vers, d in n["liens"]]
    return _atom(n, chemin, q)


# ---------- les pages du navigateur de la liseuse ----------
STYLE = """html{font-size:22px}body{margin:0 auto;max-width:900px;padding:18px 20px 60px;background:#fff;color:#000;font-family:Georgia,serif;line-height:1.35}h1{font-size:1.7em;margin:.5em 0 .5em;line-height:1.15}a{color:#000}
.l{display:block;padding:15px 0;border-top:1px solid #000;text-decoration:none;font-size:1.15em}.l small{display:block;font-size:.75em}.b{overflow:hidden;padding:16px 0;border-top:1px solid #000}.b img{float:left;width:92px;height:138px;margin-right:18px}.b b{display:block;font-size:1.1em}.b small{display:block;font-size:.8em;margin:3px 0 10px}
.p{display:inline-block;padding:9px 16px;border:2px solid #000;text-decoration:none;font-weight:bold}.h a{margin-right:22px}input{font-size:1em;padding:9px;border:2px solid #000;width:58%;background:#fff;color:#000}button{font-size:1em;padding:9px 14px;border:2px solid #000;background:#fff;color:#000;font-weight:bold}.c{font-size:3.6em;font-family:monospace;font-weight:bold;letter-spacing:.08em;margin:.4em 0;border:3px solid #000;text-align:center;padding:.15em 0}"""


def _page(titre, corps, tete="", statut=200, l="fr"):
    return HTMLResponse(langue.page(f'<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">{tete}<title>{x(titre)}</title><style>{STYLE}</style></head><body>{corps}</body></html>', l), statut)


def _cookie(req, rep, nom, valeur, duree):
    sur = req.url.scheme == "https" or req.headers.get("x-forwarded-proto") == "https"
    rep.set_cookie(nom, valeur, max_age=duree, httponly=True, samesite="lax", secure=sur, path="/liseuse")
    return rep


def _lue(req):
    r = liseuses.par_jeton(req.cookies.get("liseuse"), ("navigateur",))
    if r:
        comptes.courant.set(r[0])
    return r


def _exiger(req):
    if not (r := _lue(req)):
        raise HTTPException(401, "Cette liseuse n'est plus reliée à Tomarr. Ouvre de nouveau l'adresse de départ.")
    return r


@routes.get("/liseuse")
def accueil(req: Request, page: int = 1):
    if r := _lue(req):
        return _montrer(*r, "", page)
    code, secret, jeton = liseuses.attendre_code(req, req.cookies.get("attente"))
    if jeton:
        rep = _cookie(req, RedirectResponse("/liseuse", 303), "liseuse", jeton, SESSION)
        rep.delete_cookie("attente", path="/liseuse")
        return rep
    corps = f"<h1>Relier cette liseuse</h1><p>Sur ton téléphone ou ton ordinateur, ouvre Tomarr, puis Réglages, puis Liseuses. Choisis ta liseuse et tape ce code :</p><p class=c>{code[:3]} {code[3:]}</p><p>Cette page avance toute seule dès que c'est fait. Sinon : <a href=\"/liseuse\">continuer</a></p>"
    return _cookie(req, _page("Relier cette liseuse", corps, '<meta http-equiv="refresh" content="6">', l=langue.de(None, req)), "attente", secret, 900)


@routes.get("/liseuse/livre/{i}/{nom}")
def lis_livre(req: Request, i: int, nom: str):
    return _donner(_exiger(req)[1], i)


@routes.get("/liseuse/couverture/{i}")
def lis_couverture(req: Request, i: int):
    _exiger(req)
    return _face(i)


@routes.get("/liseuse/{chemin:path}")
def lis(req: Request, chemin: str, page: int = 1, q: str = ""):
    if not (r := _lue(req)):
        return RedirectResponse("/liseuse", 303)
    try:
        return _montrer(*r, chemin.strip("/"), page, q)
    except HTTPException as e:
        return _page("Introuvable", f'<h1>{x(e.detail)}</h1><p class=h><a href="/liseuse">Revenir au début</a></p>', statut=e.status_code, l=langue.de(r[0]))


def _bloc(f, prepare=None):
    ext = (prepare.suffix[1:] if prepare else extension(f)).upper()
    ko = prepare.stat().st_size // 1000 if prepare else f.get("ko") or 0
    poids = f"{ko / 1000:.0f} Mo" if ko >= 1000 else f"{ko:.0f} Ko"
    faits = ", ".join(s for s in (" et ".join(f["auteurs"][:2]), f"{ext} de {poids}") if s)
    return f'<div class=b><img src="/liseuse/couverture/{f["id"]}" alt=""><b>{x(nom_de(f))}</b><small>{x(faits)}</small><a class=p href="/liseuse/livre/{f["id"]}/{quote(nom_fichier(f, ext.lower()))}">Télécharger</a></div>'


def _montrer(u, lis, chemin, page=1, q=""):
    r, prets = [], {}
    if not chemin:
        n, e = noeud(u, lis, ""), _envoyes(lis)
        attente = base.sql("SELECT count(*) n FROM envois WHERE liseuse=? AND etat IN ('attente','cours')", lis["id"])[0]["n"]
        prets = {x_["livre"]: liseuses.fichier_pret(x_["id"]) for x_ in base.sql("SELECT id, livre FROM envois WHERE liseuse=? AND etat='pret'", lis["id"])}
        r.append(f'<h1>{x(lis["nom"])}</h1>')
        r.append(f"<p>{attente} livre{'s' if attente > 1 else ''} en préparation. <a href=\"/liseuse\">Actualiser</a></p>" if attente else "")
        r.append("".join(_bloc(f, prets.get(f["id"])) for f in e[:8]) or ("" if attente else "<p>Dans Tomarr, ouvre un livre et choisis « Envoyer sur ma liseuse » : il apparaîtra ici.</p>"))
        r.append('<h1>La bibliothèque</h1><form action="/liseuse/chercher"><input name="q" aria-label="Titre ou auteur"> <button>Chercher</button></form><br>')
        n["liens"] = [l for l in n["liens"] if l[1] != "envoyes" or len(e) > 8]
    else:
        n = noeud(u, lis, chemin, page, q)
        r.append(f'<p class=h><a href="/liseuse">Début</a></p><h1>{x(n["titre"])}</h1>')
    r.append("".join(f'<a class=l href="/liseuse/{x(vers)}">{x(t)}{f"<small>{x(d)}</small>" if d else ""}</a>' for t, vers, d in n["liens"]))
    r.append("".join(_bloc(f) for f in n["livres"]))
    if chemin and not n["liens"] and not n["livres"]:
        r.append("<p>Rien ici pour l'instant.</p>")
    if n["pages"] > 1:
        lien = lambda k: x(f"/liseuse/{quote(chemin)}?" + (f"q={quote(q)}&" if q else "") + f"page={k}")
        r.append(f'<p class=h>Page {n["page"]} sur {n["pages"]}<br><br>' + (f'<a class=p href="{lien(n["page"] - 1)}">Avant</a> ' if n["page"] > 1 else "") + (f'<a class=p href="{lien(n["page"] + 1)}">Suite</a>' if n["page"] < n["pages"] else "") + "</p>")
    return _page(n["titre"], "".join(r), l=langue.de(u))
