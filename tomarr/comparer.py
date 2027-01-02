"""Deux livres côte à côte : de quoi parle-t-on quand Tomarr te pose une question ? Il ouvre les deux, les mesure, et ne modifie rien."""
import asyncio
import collections
import contextlib
import json
import re
import statistics
import threading
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.responses import RedirectResponse

from . import base, bibliotheque, couvertures, demandes, fichiers, grimmory, lecture, parcourir, regles, ronde
from .comptes import connecte
from .logos import nature
from .texte import FORMES, au_titre, code_langue, groupe, langue_de, lire_version, norm

routes = APIRouter(dependencies=[Depends(connecte)])
MOTS = 300  # en dessous, il n'y a pas assez de texte pour dire si c'est le même
SUITE = 5  # cinq mots à la suite : deux traductions d'un même roman n'en partagent presque jamais
SEUILS = {"texte": 0.4, "pages": 0.6, "son": 0.97}
PAREILLES = 0.75  # deux pages d'un même dessin, même numérisées autrement
_vus, _textes, _dits, _verrou, _deux = collections.OrderedDict(), collections.OrderedDict(), collections.OrderedDict(), threading.Lock(), threading.Semaphore(2)


def _garder(memoire, cle, faire, maxi):
    """Ouvrir un livre prend une seconde : ce qu'on en a tiré sert tant que son fichier ne change pas."""
    with _verrou:
        if cle in memoire:
            memoire.move_to_end(cle)
            return memoire[cle]
    r = faire()
    with _verrou:
        memoire[cle] = r
        while len(memoire) > maxi:
            memoire.popitem(last=False)
    return r


def _cle(p):
    s = p.stat()
    return str(p), s.st_mtime_ns, s.st_size


# ---------- ce qu'un fichier montre ----------
def regarder(p):
    """Format, poids, longueur, finesse des pages, langue, premières lignes."""
    return _garder(_vus, _cle(p), lambda: _regarder(p), 80)


def _regarder(p):
    pieces = ronde._pieces(p)
    e = fichiers.ext(p.name) if p.is_file() else fichiers.ext(pieces[0].name) if pieces else ""
    g, r = lecture.sorte(e), {"format": e, "octets": sum(x.stat().st_size for x in pieces)}
    with contextlib.suppress(Exception):  # un fichier abîmé se montre quand même : son format, son poids
        if g == "son":
            r["duree"] = round(sum(float((lecture._sonder(x).get("format") or {}).get("duration") or 0) for x in pieces[:400]))
        if g in ("page", "pdf"):
            n = r["pages"] = lecture.compter(p, g)
        if g == "page":
            r["large"] = round(statistics.median(couvertures.dimensions(lecture.montrer(p, g, k)[1])[0] for k in {max(1, n // 4), max(1, n // 2), max(1, 3 * n // 4)}))
        if g in ("texte", "pdf") and (t := _texte(p, g))["mots"] >= MOTS:
            r.update({k: t[k] for k in ("mots", "langue", "extrait")})
    return r


def _texte(p, g):
    """Le texte réduit à ce qui sert à le comparer : ses suites de mots, sa langue, son début."""
    def faire():
        l, extrait, brut = [], "", ""
        for x in lecture.paroles(p, g):
            m = norm(x).split()
            l += m
            if not extrait and len(m) > (120 if g == "pdf" else 250) and len(l) > 400:  # ni la page de titre, ni le sommaire
                extrait = _debut(x)
            if extrait and len(brut) < 60000:
                brut += "\n" + x
            if len(l) > 1_500_000:
                break
        return {"mots": len(l), "langue": langue_de(" ".join(l[len(l) // 2:len(l) // 2 + 3000])), "extrait": extrait, "brut": brut, "suites": frozenset(hash(tuple(l[k:k + SUITE])) for k in range(max(0, len(l) - SUITE + 1)))}
    return _garder(_textes, _cle(p), faire, 6)


def _debut(t):
    """Les premières phrases d'un chapitre, sans son titre."""
    l = [re.sub(r"\s+", " ", x).strip() for x in t.split("\n")]
    return _couper(" ".join(l[next((k for k, x in enumerate(l) if len(x) > 80), 0):][:12]))


def _couper(t):
    s = re.sub(r"\s+", " ", t[:900]).strip()
    return s[:360].rsplit(" ", 1)[0] + "…" if len(s) > 360 else s


def _passage(x, y):
    """Le même passage, tel que chacun des deux l'écrit : voir les deux côte à côte vaut mieux qu'un pourcentage."""
    a, b = ([(norm(m.group()), m.start()) for m in re.finditer(r"[^\W_]+", t)] for t in (x, y))
    suite = lambda l, k: tuple(m for m, _ in l[k:k + 12])
    la, vus = {suite(b, k): b[k][1] for k in range(len(b) - 12)}, [(k, d) for k, (_, d) in enumerate(a[:-12])]
    debuts = [(k, d) for k, d in vus if x[d].isupper() and re.search(r"(?:^|[.!?…»\n])\s*$", x[max(0, d - 4):d])]
    return next(([_couper(x[d:]), _couper(y[la[suite(a, k)]:])] for k, d in [*debuts, *vus] if suite(a, k) in la), None)


# ---------- est-ce le même livre ----------
def pareils(a, b):
    """{"quoi": texte, pages ou son, "part": de 0 à 1, "meme"}, ou None quand rien ne permet de le dire."""
    return _garder(_dits, (_cle(a), _cle(b)), lambda: _comparer(a, b), 200)


def _comparer(a, b):
    x, y = regarder(a), regarder(b)
    passage = None
    if x.get("mots") and y.get("mots"):
        u, v = (_texte(p, lecture.sorte(fichiers.ext(p.name))) for p in (a, b))
        quoi, part = "texte", len(u["suites"] & v["suites"]) / max(1, min(len(u["suites"]), len(v["suites"])))
        passage = _passage(u["brut"], v["brut"]) if part >= SEUILS["texte"] else None
    elif x.get("pages") and y.get("pages"):
        quoi, part = "pages", _memes_pages(a, b, x["pages"], y["pages"])
    elif x.get("duree") and y.get("duree"):
        quoi, part = "son", min(x["duree"], y["duree"]) / max(x["duree"], y["duree"])
    else:
        return None
    return None if part is None else {"quoi": quoi, "part": round(part, 3), "meme": part >= SEUILS[quoi], **({"passage": passage} if passage else {})}


def _face_a_face(gauche, droite, p, q, genre):
    """Deux livres que l'on a sous la main : sont-ils le même, et lequel garder."""
    x = pareils(p, q)
    if x and x.get("passage"):
        gauche, droite, x = {**gauche, "extrait": x["passage"][0]}, {**droite, "extrait": x["passage"][1]}, {k: v for k, v in x.items() if k != "passage"}
    return {"gauche": gauche, "droite": droite, "pareil": x, "conseil": _conseil(gauche, droite, x, genre) if genre else ""}


def _allure(p, g, k):
    try:
        return couvertures.empreinte(lecture.montrer(p, g, k, 0 if g == "page" else 300)[1], 60)
    except lecture.Erreur:
        return None


def _memes_pages(a, b, na, nb):
    """Six pages de l'un, cherchées dans l'autre autour de la même place : une page de garde en plus ne change rien."""
    if min(na, nb) < 4:
        return None
    ga, gb, marge = lecture.sorte(fichiers.ext(a.name)), lecture.sorte(fichiers.ext(b.name)), 6 + min(8, abs(na - nb) // 2)
    with ThreadPoolExecutor(4) as x:
        vus = [(k * nb / na, e) for k in sorted({max(1, round(na * f)) for f in (.15, .3, .42, .55, .7, .85)}) if (e := _allure(a, ga, k))]
        if len(vus) < 2:
            return None
        autour = sorted({j for k, _ in vus for j in range(max(1, round(k) - marge), min(nb, round(k) + marge) + 1)})
        la = dict(zip(autour, x.map(lambda j: _allure(b, gb, j), autour)))
    return sum(max((couvertures.ressemblance(e, la[j]) for j in autour if la[j] and abs(j - k) <= marge + 1), default=0) >= PAREILLES for k, e in vus) / len(vus)


def _rang(e, genre):
    ordre = regles.pour(genre)["formats"][groupe(genre)]
    return next((k for k, x in enumerate(ordre) if FORMES.get(x, x) == FORMES.get(e, e)), 99)


def moins_bon(p, l, genre):
    """Ce fichier répète-t-il un livre déjà rangé sans rien apporter : ni un format que tu préfères, ni des pages en plus, ni des pages plus nettes ? Au moindre doute, non."""
    with _deux:
        for x in l:
            try:
                q = lecture.chemin(x)
                if not q.is_file() or (k := _rang(fichiers.ext(q.name), genre) - _rang(fichiers.ext(p.name), genre)) > 0:
                    continue
                d, a, b = pareils(p, q), regarder(p), regarder(q)
                if not d or not d["meme"] or k == 0 and d["part"] < 0.97:  # dans le même format, il faut que tout se retrouve
                    continue
                quoi = {"texte": "mots", "pages": "pages"}.get(d["quoi"])
                if quoi and b[quoi] >= (0.9 if k else 0.99) * a[quoi] and (k or quoi == "mots" or b.get("large", 0) >= 0.95 * a.get("large", 1e9)):
                    return True
            except (lecture.Erreur, OSError):
                continue
    return False


def _conseil(a, b, d, genre):
    """Lequel garder quand c'est le même livre : le plus complet, puis le format que tu préfères, puis les pages les plus fines. À égalité, celui qui est déjà rangé."""
    if not d or not d["meme"]:
        return ""
    for k, ecart in (("mots", 1.15), ("pages", 1.15)):
        if a.get(k) and b.get(k) and max(a[k], b[k]) > ecart * min(a[k], b[k]):
            return "gauche" if a[k] > b[k] else "droite"
    if (x := _rang(a["format"], genre)) != (y := _rang(b["format"], genre)):
        return "gauche" if x < y else "droite"
    return "droite" if a.get("large") and b.get("large", 0) > 1.15 * a["large"] else "gauche"


# ---------- les deux côtés ----------
def _du_livre(f):
    """Un livre déjà rangé."""
    r = regarder(lecture.chemin(f))
    return {"id": f["id"], "titre": f["titre"], "serie": f["nom_serie"] if f["serie"] else "", "numero": f["numero"], "auteurs": f["auteurs"], "image": parcourir.image(f), "isbn": f.get("isbn") or "", "date": f.get("paru") or "",
            "voir": f"/api/livre/{f['id']}/page/{{n}}?l=800" if r.get("pages") else "", **_venue(f), **r, "langue": r.get("langue") or code_langue(f["langue"]) or ""}


def _venue(f):
    """D'où vient un livre rangé, s'il est arrivé par Tomarr."""
    from .livres import _origine
    t = _origine(f)
    return _annonce(t["id"], t["nom"], f["numero"] if f["serie"] else None) if t else {"fichier": ""}


def _annonce(telechargement, nom, n):
    """Le nom qu'avait ce fichier en arrivant, et le tome qu'il annonce quand ce n'est pas le `n` : tout son lot aide à le lire."""
    l = base.sql("SELECT detail, oeuvre FROM telechargements WHERE id=?", telechargement)
    tous, d = (json.loads(l[0]["detail"] or "[]"), json.loads(l[0]["oeuvre"])) if l else ([], {})
    bruts = {x["nom"]: str(x.get("source") or "").rsplit("/", 1)[-1] for x in tous}
    r = {"fichier": bruts.get(nom) or ""}
    if n is not None and nom in bruts and (o := d["oeuvre"])["est_serie"] and o["genre"] != "audio":
        dits = au_titre({x["nom"]: (bruts[x["nom"]].rsplit(".", 1)[0], x.get("numero")) for x in tous if not x.get("chapitre")}, d["tomes"], o["serie"] or "", o["auteurs"])
        if dits.get(nom, n) != n:
            r["annonce"] = {"numero": dits[nom], "titre": next((t["titre"] for t in d["tomes"] if t["numero"] == dits[nom]), "")}
    return r


def _du_depot(l, m):
    """Un fichier arrivé, pas encore rangé : ce qu'il montre, pas ce que Tomarr en suppose. Un inconnu d'un lot dit aussi ce qui est écrit dedans."""
    p, q, dit = base.BOOKDROP / l["nom"], quote(l["nom"], safe=""), {}
    if l["nature"] == "neutre":
        from .apports import lire_fiche
        with contextlib.suppress(Exception):
            dit = lire_fiche(p, l["nom"])
    r = regarder(p)
    return {"titre": dit.get("titre") or "", "auteurs": dit.get("auteurs") or [], "image": f"/api/comparer/couverture?nom={q}",
            "voir": f"/api/comparer/page?nom={q}&n={{n}}" if r.get("pages") else "", **(v := _annonce(l["telechargement"], l["nom"], m.get("numero"))), "fichier": v["fichier"] or l["nom"], "recu": True, **r}


def _du_catalogue(o, tomes, n):
    """Le livre demandé, tel que le décrit le catalogue."""
    t = next((t for t in tomes or [] if n is not None and t.get("numero") == n), {})
    seul = not o["est_serie"]
    return {"titre": t.get("titre") or o["titre"], "serie": o["serie"] or "", "numero": n, "auteurs": o["auteurs"], "image": t.get("image") or o["image"] or "", "editeur": t.get("editeur") or o.get("editeur") or "", "demande": True,
            "date": t.get("date") or str(t.get("annee") or (o.get("date") or o.get("annee") if seul else "") or ""), "isbn": t.get("isbn13") or (o.get("isbn13") if seul else "") or "", "feuilles": t.get("pages") or (o.get("pages") if seul else None),
            "resume": (t.get("resume") or o.get("resume") or "")[:600], "langue": o.get("voulue") or o.get("langue") or ""}


def _inventaire():
    """La bibliothèque telle que Grimmory la décrit, sans la lui redemander."""
    return [{**f, "bib": f["lieu"] or "", "serie": f["nom_serie"], "fichier": (f["chemin"] or "").rsplit("/", 1)[-1], "type": f["type"] or ""} for f in bibliotheque.index().get("fiches") or []]


def freres(l, d, m=None, tout=None):
    """Les livres rangés que ce fichier en attente répéterait."""
    m = m or grimmory.fiche_du_depot(l, d)
    ids = [x["id"] for x in grimmory.jumeaux(d["oeuvre"], m, tout if tout is not None else _inventaire())] if l["nature"] != "neutre" else []
    return [f for f in bibliotheque.index().get("fiches") or [] if f["id"] in ids]


def _depot(nom):
    l = base.sql("SELECT d.*, t.oeuvre FROM depots d JOIN telechargements t ON t.id=d.telechargement WHERE d.nom=? AND d.etat IN ('choix','erreur')", nom)
    if not l or "/" in nom or not (base.BOOKDROP / nom).is_file():
        raise HTTPException(404, "Ce fichier n'attend plus de réponse.")
    return dict(l[0]), json.loads(l[0]["oeuvre"])


# ---------- les questions ----------
@routes.get("/api/comparer/depot")
def depot(nom: str):
    """Un fichier reçu, face au tien s'il le répète, sinon face au livre demandé."""
    l, d = _depot(nom)
    m = grimmory.fiche_du_depot(l, d)
    with _deux:
        droite, p = _du_depot(l, m), base.BOOKDROP / nom
        for f in freres(l, d, m) if l["message"].startswith(grimmory.REPETE) else ():
            try:
                gauche, q = _du_livre(f), lecture.chemin(f)
            except (lecture.Erreur, OSError):
                continue
            return _face_a_face(gauche, droite, q, p, d["oeuvre"]["genre"])
        return {"gauche": None if l["nature"] == "neutre" else _du_catalogue(d["oeuvre"], d["tomes"], m.get("numero")), "droite": droite, "pareil": None, "conseil": ""}


@routes.get("/api/comparer/page")
def page(nom: str, n: int):
    """Une page d'un fichier qui attend ta réponse."""
    _depot(nom)
    p = base.BOOKDROP / nom
    try:
        t, b = lecture.montrer(p, lecture.sorte(fichiers.ext(nom)), n, 800)
    except lecture.Erreur as e:
        raise HTTPException(404, str(e))
    return Response(b, media_type=t, headers={"Cache-Control": "private, max-age=86400"})


@routes.get("/api/comparer/couverture")
def couverture(nom: str):
    _depot(nom)
    try:
        b = lecture.face(base.BOOKDROP / nom, lecture.sorte(fichiers.ext(nom)))
    except lecture.Erreur:
        b = None
    if not b or not (t := nature(b)):
        raise HTTPException(404, "pas d'image dans ce fichier")
    b = couvertures.reduire(b, 800)
    return Response(b, media_type=nature(b) or t, headers={"Cache-Control": "private, max-age=86400"})


def _annoncee(d, p):
    """Le livre qu'annonce cette version quand ce n'est pas tout à fait celui demandé, et dans quel genre le chercher."""
    o = d["oeuvre"]
    q = p.get("livre") or p.get("audio") and {"titre": o["titre"], "auteurs": o["auteurs"]} or p.get("edition") and {"titre": f"{o['serie'] or o['titre']} {p['edition']}", "auteurs": o["auteurs"]}
    return q or None, "audio" if p.get("audio") else o["genre"]


@routes.get("/api/comparer/trouve/{i}")
async def trouve(i: int, signature: str):
    """La couverture du livre trouvé, telle qu'un catalogue la connaît. Aucun ne l'a : un point vide, et la carte garde son titre dessiné."""
    from .main import POINT
    d = demandes.lire(i)
    p = next((p for p in (d or {}).get("propose") or [] if p.get("signature") == signature), None)
    q, genre = _annoncee(d, p) if p else (None, "")
    if not q:
        raise HTTPException(404, "Cette version n'attend plus de réponse.")
    cle = f"trouve {genre} {norm(q['titre'])} {norm(' '.join(q['auteurs']))}"
    async with _faces:  # une question à la fois : les catalogues comptent leurs visiteurs
        if (u := base.cache_lire(cle)) is None:
            try:
                u = (await asyncio.wait_for(demandes._fiche_de(q, genre, p.get("edition")), 10)).get("image") or ""
            except asyncio.TimeoutError:
                raise HTTPException(503, "pas encore")
            base.cache_ecrire(cle, u, 604800 if u else 21600)
    garde = {"Cache-Control": "private, max-age=3600"}
    return RedirectResponse(u if u.startswith("/api/") else "/api/image?u=" + quote(u, safe=""), 302, headers=garde) if u else Response(POINT, media_type="image/gif", headers=garde)


@routes.get("/api/comparer/demande/{i}")
async def demande(i: int, signature: str = ""):
    """Ce que tu as demandé, ou ce que tu as déjà, face à la version trouvée."""
    d = demandes.lire(i)
    p = next((p for p in (d or {}).get("propose") or [] if not p.get("ok") and (not signature or p.get("signature") == signature)), None)
    if not p:
        raise HTTPException(404, "Cette version n'attend plus de réponse.")
    o, v, nums = d["oeuvre"], lire_version(p["titre"]), p.get("tomes") or d["voulus"]
    n = nums[0] if len(nums) == 1 or p.get("mieux") and nums else o.get("numero")
    droite = {"fichier": p["titre"], "octets": p["taille"], "format": " ".join(v["formats"]), "langue": p["langue"] or "", "seeds": None if p.get("direct") else p["sources"] or 0, "source": p["indexeur"], "tomes": p.get("tomes") or [], "trouve": True}
    if p.get("mieux"):
        for f in await asyncio.to_thread(freres, {"nature": "tome", "numero": n, "nom": ""}, d):
            with contextlib.suppress(lecture.Erreur, OSError):
                return {"gauche": await asyncio.to_thread(_du_livre, f), "droite": droite, "pareil": None, "conseil": "droite"}
    q, genre = _annoncee(d, p)
    if q:
        droite.update(titre=q["titre"], auteurs=q["auteurs"])
        with contextlib.suppress(Exception):  # le catalogue ne le connaît pas, ou ne répond pas : son nom suffit
            x = await asyncio.wait_for(demandes._fiche_de(q, genre, p.get("edition")), 8)
            if x.get("image") or x.get("editeur"):
                droite.update({k: y for k, y in _du_catalogue(x, [], None).items() if y and k in ("titre", "auteurs", "image", "editeur", "date", "isbn", "feuilles", "resume")})
    return {"gauche": _du_catalogue(o, d["tomes"], n), "droite": droite, "pareil": None, "conseil": ""}


@routes.get("/api/comparer/livre/{i}")
async def livre(i: int):
    """Un livre que la ronde trouve étrange, face à son double ou au livre qu'il devrait être."""
    try:
        f = await asyncio.to_thread(lecture.fiche, i)
        r = ronde._lire(i)[1]
        sien = await asyncio.to_thread(_du_livre, f)
        if r.get("mal") == "copie":
            autre = await asyncio.to_thread(lecture.fiche, r["autre"])
            return await asyncio.to_thread(lambda: _face_a_face(sien, _du_livre(autre), lecture.chemin(f), lecture.chemin(autre), None))
    except (lecture.Erreur, OSError) as e:
        raise HTTPException(404, str(e) if isinstance(e, lecture.Erreur) else "Tomarr ne trouve pas le fichier de ce livre.")
    if r.get("mal") != "faux":
        return {"gauche": None, "droite": sien, "pareil": None, "conseil": "", "abimees": r.get("pages") or []}
    d = ronde.suivie(f)
    o, tomes, n = ronde._oeuvre(f, d), d["tomes"] if d else [], f["numero"] if f["serie"] else None
    with contextlib.suppress(Exception):
        if not d and o["est_serie"]:
            tomes = await asyncio.wait_for(ronde._tomes([f]), 10)
        elif not d:
            o = await asyncio.wait_for(demandes._fiche_de({"titre": f["titre"], "auteurs": f["auteurs"]}, o["genre"]), 8)
    return {"gauche": _du_catalogue(o, tomes, n), "droite": sien, "pareil": None, "conseil": ""}


_faces = asyncio.Semaphore(1)
_prets, _avance = {}, threading.Lock()  # nom -> (l'état de son fichier, ce que la comparaison a dit)


def _etat(nom):
    try:
        return _cle(base.BOOKDROP / nom)
    except OSError:
        return None


def prets():
    """Combien de comparaisons sont faites : une de plus, et la page a un conseil à montrer."""
    return sum(1 for x in _prets.values() if x[1])


def _resume(r):
    """Ce qu'une carte doit savoir des deux livres pour conseiller, sans ouvrir la fenêtre."""
    return {**{c: {k: (r[c] or {}).get(k) for k in ("id", "format", "pages", "mots", "large")} for c in ("gauche", "droite")}, "pareil": r["pareil"], "conseil": r["conseil"]}


def _avancer(noms):
    """Quelqu'un regarde les demandes : ce qui attend sa réponse s'ouvre d'avance, un livre à la fois, et la fenêtre s'affiche aussitôt."""
    noms = [n for n in noms if n not in _prets or _prets[n][0] != _etat(n)][:12]
    if not noms or not _avance.acquire(blocking=False):
        return

    def faire():
        try:
            for n in noms:
                _prets[n] = (e := _etat(n)), None
                with contextlib.suppress(Exception):  # il a eu sa réponse entre-temps, ou il est illisible : la fenêtre le dira
                    _prets[n] = e, _resume(depot(n))
        finally:
            _avance.release()
    threading.Thread(target=faire, daemon=True).start()


def tien(depots, d):
    """Pour chaque fichier en attente qui répète un livre rangé : lequel, et son format. De quoi poser la question sans rien ouvrir."""
    _avancer([x["nom"] for x in depots if x["etat"] == "choix"])
    l = [x for x in depots if x["etat"] == "choix" and x["message"].startswith(grimmory.REPETE)]
    tout = _inventaire() if l else []
    for x in l:
        if f := next(iter(freres({"nature": "tome", **x}, d, None, tout)), None):
            etat, vu = _prets.get(x["nom"], (None, None))
            x["tien"] = {"id": f["id"], "format": f["format"], "image": parcourir.image(f), **({"vu": vu} if vu and vu["gauche"]["id"] == f["id"] and etat == _etat(x["nom"]) else {})}
    return depots
