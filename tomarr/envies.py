"""Ce que chacun aime, et ce qu'il compte lire : une œuvre à la fois, qu'elle soit déjà dans la bibliothèque ou pas encore."""
import json
import time

from . import avoir, base, bibliotheque, comptes
from .texte import cle_serie, debut, norm

CODES = {"texte": 0, "dessin": 1, "audio": 2}
SORTES = ("aime", "liste")
MAXI = 5000


class Plein(ValueError):
    """Cinq mille livres aimés ou à lire : chaque page les relit, il faut une fin."""
_memo = {}


def _cle(sorte, nom, auteurs=None):
    """Une série se reconnaît à son nom ; un livre seul, à son titre et à la famille de son auteur."""
    c = f"{sorte}|{cle_serie(nom or '')}"
    a = norm((auteurs or [""])[0]).split()
    return f"{c}|{a[-1]}" if a else c


def cles(o):
    """Tous les noms sous lesquels cette œuvre peut revenir."""
    f = avoir.famille(o["genre"])
    if o.get("est_serie") or o.get("serie") and o.get("numero") is not None:
        return [_cle(f, n) for n in avoir.noms_de(o)]
    return [_cle(f, o["titre"], o.get("auteurs"))]


def poser(u, o, **k):
    """`aime` ou `liste`, vrai ou faux. L'œuvre est gardée avec : on la retrouve même si aucun catalogue ne la propose plus."""
    with base.ensemble():  # un cœur puis un signet, coup sur coup : le second doit voir le premier
        return _poser(u, o, k)


def _poser(u, o, k):
    l, ici = cles(o), {x["cle"]: x for x in toutes(u)}
    x = next((ici[c] for c in l if c in ici), None) or next((x for x in ici.values() if set(l) & set(cles(x["oeuvre"]))), None)
    v = {s: (x or {}).get(s, 0) for s in SORTES}
    for s in SORTES:
        if s in k:
            v[s] = (v[s] or time.time()) if k[s] else 0
    c = x["cle"] if x else l[0]
    if not x and any(v.values()) and len(ici) >= MAXI:
        raise Plein("Tu as déjà 5000 livres aimés ou à lire. Retires-en avant d'en ajouter.")
    if not any(v.values()):
        base.executer("DELETE FROM envies WHERE utilisateur=? AND cle=?", u["id"], c)
    else:
        o = {**o, "resume": debut(o.get("resume"), 600)}
        base.executer("INSERT INTO envies(utilisateur,cle,aime,liste,oeuvre) VALUES(?,?,?,?,?) ON CONFLICT(utilisateur,cle) DO UPDATE SET aime=excluded.aime, liste=excluded.liste",
                      u["id"], c, v["aime"], v["liste"], json.dumps(o, ensure_ascii=False))
    return {s: bool(v[s]) for s in SORTES}


def toutes(u):
    """[{cle, aime, liste, oeuvre}], gardées tant que rien n'a changé."""
    v = base.version("envies")
    m = _memo.get(u["id"])
    if not m or m["v"] != v:
        l = [{**dict(x), "oeuvre": json.loads(x["oeuvre"])} for x in base.sql("SELECT cle, aime, liste, oeuvre FROM envies WHERE utilisateur=?", u["id"])]
        m = _memo[u["id"]] = {"v": v, "l": l, "par": {c: x for x in l for c in {x["cle"], *cles(x["oeuvre"])}}}
    return m["l"]


def marquer(oeuvres, u=None):
    """Dit de chaque œuvre si cette personne l'aime, et si elle est sur sa liste."""
    u = u or comptes.moi()
    if not u or not toutes(u):
        return oeuvres
    par = _memo[u["id"]]["par"]
    for o in oeuvres:
        if x := next((par[c] for c in cles(o) if c in par), None):
            o["aime"], o["liste"] = bool(x["aime"]), bool(x["liste"])
    return oeuvres


def chez_moi(o):
    """Où est cette œuvre dans la bibliothèque : ("serie", clé de l'écran), ("livre", numéro), ou None."""
    f = avoir.famille(o["genre"])
    if o.get("est_serie") or o.get("serie") and o.get("numero") is not None:
        par = _series()
        return next((("serie", k) for n in avoir.noms_de(o) if (k := par.get((f, cle_serie(n))))), None)
    x = bibliotheque.exemplaires({**o, "est_serie": False}, attendre=False).get(None)
    return ("livre", x["id"]) if x else None


def _series():
    """Tout nom sous lequel une série de la bibliothèque est connue -> sa clé à l'écran."""
    i = bibliotheque.index()
    v = (i["quand"], i.get("retouche"))
    if _memo.get("series", (None,))[0] != v:
        r = {}
        for f in i.get("fiches") or []:
            if f["serie"] and f["numero"] is not None:
                k = f"{CODES[f['sorte']]}|{f['serie']}"
                r.setdefault((f["sorte"], f["serie"]), k)
                if len(f["nom"]) > 2:
                    r.setdefault((f["sorte"], f["nom"]), k)
        _memo["series"] = (v, r)
    return _memo["series"][1]


def liste(u):
    """Pour l'écran : chaque envie, avec sa place dans la bibliothèque quand elle y est."""
    r = []
    for x in toutes(u):
        ou = chez_moi(x["oeuvre"])
        r.append({"aime": x["aime"], "liste": x["liste"], "serie": ou[1] if ou and ou[0] == "serie" else None, "livre": ou[1] if ou and ou[0] == "livre" else None, "oeuvre": {**x["oeuvre"]}})
    return r


def de_la_bibliotheque(livre=None, serie=None):
    """Une œuvre à partir d'un livre rangé, ou de la clé d'une série : ce que l'écran connaît, sans passer par un catalogue."""
    from . import parcourir
    from .sources import oeuvre
    l = bibliotheque.index().get("fiches") or []
    if serie is not None:
        code, _, cle = serie.partition("|")
        f = min((x for x in l if str(CODES[x["sorte"]]) == code and x["serie"] == cle and x["numero"] is not None), key=lambda x: x["numero"], default=None)
    else:
        f = next((x for x in l if x["id"] == livre), None)
    if not f:
        return None
    en_serie = bool(f["serie"] and f["numero"] is not None)
    nom = f["nom_serie"] if en_serie else f["titre"]
    return oeuvre(genre=parcourir.categorie(f), titre=nom, serie=nom if en_serie else None, est_serie=en_serie, auteurs=f["auteurs"][:3], genres=f.get("genres") or [], image=parcourir.image(f), id=f"biblio:{f['id']}", source="Bibliothèque")
