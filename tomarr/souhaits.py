"""Les demandes des amis. Elles attendent l'accord d'un modérateur, puis deviennent des demandes de Tomarr ; chacun suit les siennes."""
import json
import time

from fastapi import APIRouter, Body, Depends, HTTPException

from . import avoir, base, bibliotheque, comptes, demandes
from .comptes import connecte

routes = APIRouter()
JOUR, ATTENTE = 86400, 100


def _ligne(l):
    d = dict(l)
    d["oeuvre"], d["numeros"] = json.loads(d["oeuvre"]), json.loads(d["numeros"])
    return d


def _maj(i, **k):
    k["maj"] = time.time()
    base.executer(f"UPDATE souhaits SET {','.join(c + '=?' for c in k)} WHERE id=?", *(json.dumps(v) if isinstance(v, list) else v for v in k.values()), i)


def de(u):
    return [_ligne(l) for l in base.sql("SELECT * FROM souhaits WHERE utilisateur=? AND cache=0 ORDER BY id DESC LIMIT 300", u)]


def en_attente():
    return [_ligne(l) for l in base.sql("SELECT * FROM souhaits WHERE etat='attente' ORDER BY id")]


def attendus(u):
    """Les noms de ce que cette personne a déjà demandé et qui attend un accord."""
    return {c for l in base.sql("SELECT oeuvre FROM souhaits WHERE utilisateur=? AND etat='attente'", u) for c in demandes.cles(json.loads(l["oeuvre"]))}


def promis(u):
    """Le détail de ces demandes-là : quels noms, quels tomes."""
    return [{"cles": demandes.cles(json.loads(l["oeuvre"])), "choix": l["choix"], "numeros": set(json.loads(l["numeros"]))} for l in base.sql("SELECT oeuvre, choix, numeros FROM souhaits WHERE utilisateur=? AND etat='attente' ORDER BY id", u)]


def reste(u):
    """Combien de demandes il lui reste cette semaine, et quand la prochaine se libère. None : autant qu'il veut."""
    if not u["limite"] or u["direct"]:
        return None, None
    l = [x["cree"] for x in base.sql("SELECT cree FROM souhaits WHERE utilisateur=? AND etat<>'refuse' AND cree>? ORDER BY cree", u["id"], time.time() - 7 * JOUR)]
    return max(0, u["limite"] - len(l)), l[0] + 7 * JOUR if len(l) >= u["limite"] else None


def demander(u, o, choix, numeros, suivre, priorite=None):
    """Tout de suite pour qui en a le droit, sinon en attente d'un accord."""
    if u["prefs"].get("livres"):
        o = {**o, "voulue": u["prefs"]["livres"]}  # ses livres à lui, dans sa langue
    if u["niveau"] >= comptes.MODERER:
        return {"id": demandes.creer(o, choix, numeros, suivre, priorite, [u["id"]]), "accord": False}
    with base.ensemble():  # dix demandes lancées au même instant comptent pour dix
        return _demander(u, o, choix, numeros, suivre)


def _demander(u, o, choix, numeros, suivre):
    c = demandes.cles(o)
    ancien = next((s for s in de(u["id"]) if c & demandes.cles(s["oeuvre"]) and not demandes.homonymes(o, s["oeuvre"])), None)
    if not (ancien and ancien["etat"] == "attente"):
        n, quand = reste(u)
        if n == 0:
            raise HTTPException(429, f"Tu as fait {f"tes {u['limite']} demandes" if u['limite'] > 1 else 'ta demande'} de la semaine. La prochaine sera possible {_jour(quand)}.")
    if u["direct"]:
        d = demandes.creer(o, choix, numeros, suivre, par=[u["id"]])
        if ancien and ancien["etat"] != "refuse":
            _maj(ancien["id"], demande=d, etat="accepte", vu="")
        else:
            _creer(u, o, choix, numeros, suivre, "accepte", d)
        return {"id": d, "accord": False}
    if ancien and ancien["etat"] == "attente":
        tout = "tout" in (choix, ancien["choix"])
        _maj(ancien["id"], choix="tout" if tout else choix, numeros=[] if tout else sorted({*ancien["numeros"], *numeros}), suivre=int(suivre or ancien["suivre"]))
    else:
        if base.sql("SELECT count(*) n FROM souhaits WHERE utilisateur=? AND etat='attente'", u["id"])[0]["n"] >= ATTENTE:
            raise HTTPException(429, f"Tu as déjà {ATTENTE} demandes en attente. Laisse le temps d'y répondre.")
        _creer(u, o, choix, numeros, suivre, "attente")
    return {"id": None, "accord": True}


def _creer(u, o, choix, numeros, suivre, etat, demande=None):
    t = time.time()
    return base.executer("INSERT INTO souhaits(cree,maj,utilisateur,oeuvre,choix,numeros,suivre,etat,demande) VALUES(?,?,?,?,?,?,?,?,?)", t, t, u["id"], json.dumps(o, ensure_ascii=False), choix, json.dumps(list(numeros)), int(suivre), etat, demande)


def _jour(t):
    j = int((t - time.time()) // JOUR)
    return "demain" if j < 1 else f"dans {j + 1} jours"


def _ou(s, par_demande):
    """Où en est un souhait, en un mot : attente, refuse, cherche, route, arrive ou suivie."""
    if s["etat"] != "accepte":
        return s["etat"], None
    d, o = par_demande.get(s["demande"]), s["oeuvre"]
    if d and d["etape"] in ("route", "choix"):
        return "route" if d["etape"] == "route" else "cherche", d["progres"]
    eus = demandes.acquis(o) if o["est_serie"] or o.get("numero") is not None else set()
    voulus = set(s["numeros"]) or ({o["numero"]} if not o["est_serie"] and o.get("numero") is not None else set())
    la = voulus <= eus if voulus else bool(avoir.marquer({**o})["complet"])
    if la and s["choix"] != "futurs":
        return "arrive", None
    if d:
        return ("suivie", None) if d["etape"] == "suivie" else ("cherche", None) if d["etape"] == "cherche" else ("arrive", None)
    return ("arrive" if bibliotheque.exemplaires(o if o["est_serie"] or o.get("numero") is None else {**o, "est_serie": True}) else "retire"), None


def _livre(o, numeros):
    """Le livre à ouvrir quand il est arrivé : le premier des tomes demandés."""
    t = bibliotheque.exemplaires(o if o["est_serie"] or o.get("numero") is None else {**o, "est_serie": True})
    voulus = numeros or ([o["numero"]] if o.get("numero") is not None else [])
    f = next((t[n] for n in sorted(voulus) if n in t), None) or t.get(None) or (t[min(k for k in t if k is not None)] if any(k is not None for k in t) else None)
    return bibliotheque.lire(f)


def suivis(u, etapes):
    r = []
    for s in de(u):
        ou, progres = _ou(s, etapes)
        r.append({"id": s["id"], "oeuvre": {k: v for k, v in s["oeuvre"].items() if k != "resume"}, "numeros": s["numeros"], "choix": s["choix"], "suivre": bool(s["suivre"]), "cree": s["cree"], "maj": s["maj"], "ou": ou, "progres": progres, "mot": s["mot"],
                  "neuf": ou in ("arrive", "refuse", "retire") and s["vu"] != ou, "lire": _livre(s["oeuvre"], s["numeros"]) if ou == "arrive" else None})
    return r


def etapes(ids=None):
    """demande -> où elle en est, sans tout le détail de l'écran des modérateurs."""
    actifs = {}
    for l in base.sql("SELECT demande, progres FROM telechargements WHERE demande IS NOT NULL AND etat IN ('telechargement','preparation')"):
        actifs.setdefault(l["demande"], []).append(l["progres"] or 0)
    return {d["id"]: {"etape": demandes.etape(d, actifs.get(d["id"])), "progres": round(100 * sum(actifs[d["id"]]) / len(actifs[d["id"]])) if actifs.get(d["id"]) else None} for d in demandes.partagees()}


def nouvelles(u):
    """Combien de ses demandes ont abouti ou ont été refusées depuis sa dernière visite."""
    l = [s for s in de(u) if s["etat"] != "attente" and s["vu"] not in ("arrive", "refuse", "retire")]
    if not l:
        return 0
    e = etapes()
    return sum(_ou(s, e)[0] in ("arrive", "refuse", "retire") for s in l)


@routes.post("/api/souhaits/vus", dependencies=[Depends(connecte)])
def tout_vu():
    """La personne vient de lire ses demandes : ce qui était neuf ne l'est plus."""
    for s in suivis(comptes.moi()["id"], etapes()):
        if s["neuf"]:
            base.executer("UPDATE souhaits SET vu=? WHERE id=?", s["ou"], s["id"])
    return {"ok": True}


@routes.get("/api/souhaits", dependencies=[Depends(connecte)])
def liste():
    u = comptes.moi()
    n, quand = reste(u)
    r = {"miens": suivis(u["id"], etapes()), "reste": n, "quand": quand, "attente": []}
    if u["niveau"] >= comptes.MODERER:
        r["attente"] = a_trancher()
    return r


def a_trancher():
    """Ce que les amis demandent et qui attend l'accord d'un modérateur."""
    noms = {p["id"]: p["nom"] for p in comptes.toutes()}
    return [{"id": s["id"], "qui": noms.get(s["utilisateur"], "?"), "oeuvre": s["oeuvre"], "numeros": s["numeros"], "choix": s["choix"], "suivre": bool(s["suivre"]), "cree": s["cree"]} for s in en_attente()]


@routes.post("/api/souhaits/{i}/repondre", dependencies=[Depends(connecte)])
def repondre(i: int, oui: bool = Body(), mot: str = Body("")):
    with base.ensemble():
        return _repondre(i, oui, mot)


def _repondre(i, oui, mot):
    l = base.sql("SELECT * FROM souhaits WHERE id=?", i)
    if not l:
        raise HTTPException(404, "Cette demande n'existe plus.")
    s = _ligne(l[0])
    if s["etat"] != "attente":
        raise HTTPException(409, "Quelqu'un y a déjà répondu.")
    if not oui:
        _maj(i, etat="refuse", mot=" ".join(mot.split())[:200], par=comptes.moi()["id"])
        return {"id": None}
    d = demandes.creer(s["oeuvre"], s["choix"], s["numeros"], bool(s["suivre"]), par=[s["utilisateur"]])
    _maj(i, etat="accepte", demande=d, par=comptes.moi()["id"])
    return {"id": d}


@routes.delete("/api/souhaits/{i}", dependencies=[Depends(connecte)])
def retirer(i: int):
    """Chacun retire les siennes. Ce que Tomarr cherche déjà continue : quelqu'un d'autre peut l'attendre."""
    u = comptes.moi()["id"]
    base.executer("DELETE FROM souhaits WHERE id=? AND utilisateur=? AND etat='attente'", i, u)
    base.executer("UPDATE souhaits SET cache=1 WHERE id=? AND utilisateur=?", i, u)  # acceptée, elle a compté dans la semaine : elle ne fait que quitter la liste
    base.executer("DELETE FROM souhaits WHERE utilisateur=? AND cache=1 AND cree<?", u, time.time() - 8 * JOUR)
    return {"ok": True}


def signer(d, par):
    """L'admin corrige qui a fait une demande. Un compte ordinaire la retrouve dans les siennes, ou ne l'y voit plus."""
    gens = {p["id"]: p for p in comptes.toutes()}
    par = [i for i in dict.fromkeys(par) if i in gens]
    demandes.maj(d["id"], par=par)
    for i in set(d["par"]) - set(par):
        base.executer("DELETE FROM souhaits WHERE demande=? AND utilisateur=? AND etat='accepte'", d["id"], i)
    for i in par:
        if gens[i]["niveau"] < comptes.MODERER and not base.sql("SELECT 1 FROM souhaits WHERE demande=? AND utilisateur=?", d["id"], i):
            _creer(gens[i], d["oeuvre"], d["choix"], d["voulus"], d["suivre"], "accepte", d["id"])


def nommer():
    """Une fonction qui change des numéros de comptes en noms. Un compte supprimé n'en a plus."""
    noms = {p["id"]: p["nom"] for p in comptes.toutes()}
    return lambda par: [noms[i] for i in par if i in noms]


def combien():
    """compte -> le nombre de ses demandes, celles qui attendent un accord comprises."""
    r = {l["utilisateur"]: l["n"] for l in base.sql("SELECT utilisateur, count(*) n FROM souhaits WHERE etat='attente' GROUP BY utilisateur")}
    for d in demandes.partagees():
        for i in d["par"]:
            r[i] = r.get(i, 0) + 1
    return r
