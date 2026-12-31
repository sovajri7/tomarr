"""Les listes de lecture que chacun compose, à côté de « À lire ». Elles sont privées au départ. Partagée, une liste se voit sous le nom de son auteur, même si ses lectures restent à lui.

Une œuvre pour adultes et un livre caché de la communauté n'y sont montrés à personne d'autre.
Le numéro d'une liste désigne une ligne de la table. En négatif, il désigne la liste « À lire » du compte de ce numéro."""
import json
import time

from fastapi import APIRouter, Body, Depends, HTTPException

from . import adultes, base, communaute, comptes, envies, parcourir, sources
from .comptes import connecte
from .texte import GENRES, debut

routes = APIRouter(dependencies=[Depends(connecte)])
PLEINE, BEAUCOUP = 500, 100
A_LIRE = "À lire"
_memo = {"v": None, "l": {}}


# ---------- ce que contiennent les listes ----------
def _toutes():
    """{numéro: liste}, relues quand l'une d'elles change."""
    v = base.version("listes")
    if _memo["v"] != v:
        _memo.update(v=v, l={x["id"]: {**dict(x), "public": bool(x["public"]), "oeuvres": json.loads(x["oeuvres"])} for x in base.sql("SELECT * FROM listes ORDER BY modifie DESC")})
    return _memo["l"]


def a_lire(u):
    l = sorted((x for x in envies.toutes(u) if x["liste"]), key=lambda x: -x["liste"])
    return {"id": -u["id"], "utilisateur": u["id"], "nom": A_LIRE, "mot": "", "public": bool(u["prefs"]["liste_publique"]), "modifie": l[0]["liste"] if l else 0,
            "oeuvres": [{"cle": x["cle"], "quand": x["liste"], "oeuvre": x["oeuvre"]} for x in l]}


def de(u):
    """Les siennes, « À lire » en tête."""
    return [a_lire(u), *(x for x in _toutes().values() if x["utilisateur"] == u["id"])]


def montrables(l, auteur):
    """Ce que les autres en voient : ni les œuvres pour adultes, ni ce que l'auteur a caché de la communauté."""
    caches = communaute.cachees(auteur)
    return [x for x in l if not (x["oeuvre"].get("adulte") or adultes.RE_ADULTE.search(" ".join([x["oeuvre"]["titre"], x["oeuvre"].get("serie") or "", *(x["oeuvre"].get("genres") or [])])))
            and not communaute.tue(x["cle"], x["oeuvre"], caches)]


def _image(o):
    """La couverture de l'exemplaire rangé quand il y en a un, sinon celle du catalogue."""
    f = communaute.exemplaire(o)
    return parcourir.image(f) if f else o["image"]


def resume(x, oeuvres=None):
    """Une liste vue de loin : son nom, et quatre couvertures."""
    l = x["oeuvres"] if oeuvres is None else oeuvres
    return {"id": x["id"], "nom": x["nom"], "mot": x["mot"], "public": x["public"], "n": len(l), "images": [i for i in (_image(y["oeuvre"]) for y in l[:8]) if i][:4], "genres": list(dict.fromkeys(y["oeuvre"]["genre"] for y in l)), "modifie": x["modifie"]}


def publiques(auteur):
    """Ses listes partagées, telles que les autres les voient. Une liste vide ne se montre pas."""
    return [resume(x, l) for x in de(auteur) if x["public"] and (l := montrables(x["oeuvres"], auteur))]


def partagees(u, gens):
    """Toutes les listes que l'on peut ouvrir ici, les plus récentes d'abord, les siennes à la fin."""
    sans, r = comptes.sans(), []
    for i, x in gens.items():
        r += [{**y, "qui": i} for y in publiques(x) if set(y["genres"]) - set(sans)]
    return sorted(r, key=lambda y: (y["qui"] == u["id"], -y["modifie"]))


# ---------- les pages ----------
def _trouver(i, u=None):
    """(la liste, son auteur), si cette personne a le droit de l'ouvrir. `u` : seul son auteur."""
    x = _toutes().get(i) if i > 0 else None
    auteur = comptes.lire(x["utilisateur"] if x else -i)
    if auteur and i < 0:
        x = a_lire(auteur)
    moi = comptes.moi()
    if not x or not auteur or auteur["id"] != moi["id"] and (u or not x["public"] or not auteur["actif"]):
        raise HTTPException(404, "Cette liste n'existe pas, ou n'est plus partagée.")
    return x, auteur


def _oeuvre(oeuvre, livre, serie):
    o = sources.nettoyer(oeuvre) if oeuvre else envies.de_la_bibliotheque(livre, serie)
    if not o or o["genre"] not in GENRES or not o["titre"]:
        raise HTTPException(404, "Tomarr ne retrouve pas ce livre.")
    return o


def _place(l, o):
    """Où est cette œuvre dans une liste, sous l'un ou l'autre de ses noms."""
    c = set(envies.cles(o))
    return next((k for k, x in enumerate(l) if x["cle"] in c or c & set(envies.cles(x["oeuvre"]))), None)


def _ecrire(x, **k):
    k["modifie"] = time.time()
    if "oeuvres" in k:
        k["oeuvres"] = json.dumps(k["oeuvres"], ensure_ascii=False)
    base.executer(f"UPDATE listes SET {', '.join(c + '=?' for c in k)} WHERE id=?", *k.values(), x["id"])


def _nom(t, u, sauf=None):
    t = " ".join((t or "").split())[:60]
    if not t:
        raise HTTPException(400, "Donne un nom à ta liste.")
    if any(x["nom"].lower() == t.lower() and x["id"] != sauf for x in de(u)):
        raise HTTPException(409, "Tu as déjà une liste de ce nom.")
    return t


def _mot(t):
    return " ".join((t or "").split())[:200]


@routes.get("/api/listes")
def mes_listes():
    return {"listes": [resume(x) for x in de(comptes.moi())]}


@routes.post("/api/listes/pour")
def pour(oeuvre: dict | None = Body(None), livre: int | None = Body(None), serie: str | None = Body(None)):
    """Dans laquelle de ses listes est cette œuvre ?"""
    o = _oeuvre(oeuvre, livre, serie)
    return {"listes": [{**resume(x), "la": _place(x["oeuvres"], o) is not None} for x in de(comptes.moi())]}


@routes.post("/api/listes")
def creer(nom: str = Body(), mot: str = Body(""), public: bool = Body(False), oeuvre: dict | None = Body(None), livre: int | None = Body(None), serie: str | None = Body(None)):
    u, l = comptes.moi(), []
    if oeuvre or livre is not None or serie is not None:
        o = _oeuvre(oeuvre, livre, serie)
        l = [{"cle": envies.cles(o)[0], "quand": time.time(), "oeuvre": {**o, "resume": debut(o.get("resume"), 600)}}]
    with base.ensemble():
        if len(de(u)) > BEAUCOUP:
            raise HTTPException(409, f"Tu as déjà {BEAUCOUP} listes.")
        i = base.executer("INSERT INTO listes(utilisateur,nom,mot,public,cree,modifie,oeuvres) VALUES(?,?,?,?,?,?,?)", u["id"], _nom(nom, u), _mot(mot), int(public), time.time(), time.time(), json.dumps(l, ensure_ascii=False))
    return resume(_toutes()[i])


@routes.get("/api/listes/{i}")
def ouvrir(i: int):
    """La sienne en entier. Celle d'un autre, sans ce qui ne se montre pas, avec mes propres cœurs et mes propres demandes."""
    from .main import _marquer
    x, auteur = _trouver(i)
    u, mienne = comptes.moi(), auteur["id"] == comptes.moi()["id"]
    l = x["oeuvres"] if mienne else montrables(x["oeuvres"], auteur)
    r = []
    for y in l:
        ou = envies.chez_moi(y["oeuvre"])
        r.append({"cle": y["cle"], "serie": ou[1] if ou and ou[0] == "serie" else None, "livre": ou[1] if ou and ou[0] == "livre" else None, "oeuvre": {**y["oeuvre"]}})
    envies.marquer(_marquer([y["oeuvre"] for y in r if y["serie"] is None and y["livre"] is None]), u)
    return {**{k: x[k] for k in ("id", "nom", "mot", "public", "modifie")}, "mienne": mienne, "qui": communaute.visage(auteur), "oeuvres": r}


@routes.patch("/api/listes/{i}")
def changer(i: int, nom: str | None = Body(None), mot: str | None = Body(None), public: bool | None = Body(None)):
    u = comptes.moi()
    x, _ = _trouver(i, u)
    if i < 0:
        if public is not None:
            comptes.choisir(liste_publique=public)
        return {"ok": True}
    k = {**({} if nom is None else {"nom": _nom(nom, u, i)}), **({} if mot is None else {"mot": _mot(mot)}), **({} if public is None else {"public": int(public)})}
    if k:
        _ecrire(x, **k)
    return {"ok": True}


@routes.delete("/api/listes/{i}")
def supprimer(i: int):
    if i < 0:
        raise HTTPException(409, "La liste « À lire » reste, tu peux seulement la vider.")
    x, _ = _trouver(i, comptes.moi())
    base.executer("DELETE FROM listes WHERE id=?", x["id"])
    return {"ok": True}


@routes.put("/api/listes/{i}/oeuvre")
def remplir(i: int, oeuvre: dict | None = Body(None), livre: int | None = Body(None), serie: str | None = Body(None), cle: str | None = Body(None), oui: bool = Body(True)):
    """Ajoute une œuvre, ou l'enlève. `cle` : celle qu'elle porte déjà dans la liste."""
    u = comptes.moi()
    if i < 0:
        _trouver(i, u)
        o = next((x["oeuvre"] for x in envies.toutes(u) if x["cle"] == cle), None) if cle else _oeuvre(oeuvre, livre, serie)
        if o:
            envies.poser(u, o, liste=oui)
        return {"n": len(a_lire(u)["oeuvres"])}
    o = None if cle else _oeuvre(oeuvre, livre, serie)
    with base.ensemble():
        x, _ = _trouver(i, u)
        l = [*x["oeuvres"]]
        k = _place(l, o) if o else next((k for k, y in enumerate(l) if y["cle"] == cle), None)
        if oui and k is None and o:
            if len(l) >= PLEINE:
                raise HTTPException(409, f"Cette liste est pleine : {PLEINE} livres.")
            l.insert(0, {"cle": envies.cles(o)[0], "quand": time.time(), "oeuvre": {**o, "resume": debut(o.get("resume"), 600)}})
        elif not oui and k is not None:
            l.pop(k)
        _ecrire(x, oeuvres=l)
    return {"n": len(l)}


@routes.put("/api/listes/{i}/ordre")
def ranger(i: int, cles: list[str] = Body(embed=True)):
    """L'ordre choisi. Une œuvre ajoutée entre-temps, que l'écran ne connaît pas, reste en tête."""
    with base.ensemble():
        x, _ = _trouver(i, comptes.moi())
        if i < 0:
            raise HTTPException(409, "La liste « À lire » garde l'ordre de tes ajouts.")
        rang = {c: k for k, c in enumerate(cles[:PLEINE * 2])}
        _ecrire(x, oeuvres=sorted(x["oeuvres"], key=lambda y: rang.get(y["cle"], -1)))
    return {"ok": True}
