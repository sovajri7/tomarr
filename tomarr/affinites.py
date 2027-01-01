"""Ce qui se ressemble. Chaque livre est décrit par les mots rares de son résumé et par ses genres ; deux livres qui racontent la même chose ont les mêmes mots.
Les résumés de toute la bibliothèque sont lus d'un coup chez Grimmory, à côté, et gardés : rien n'attend après eux."""
import collections
import logging
import math
import re
import threading
import time

from . import base, bibliotheque, classement, grimmory
from .texte import VIDES, cle_serie, debut, dos as dos_de, norm

journal = logging.getLogger("tomarr")
CLE, JOUR = "dos de la bibliotheque", 86400
MOTS, ECART = 36, 1800  # les mots gardés par œuvre, et le temps minimum entre deux relectures
# des mots de quatrième de couverture : ils sont partout et ne disent rien du livre
CREUX = set("""ainsi alors apres aussi autre autres avant avec avoir beaucoup bien cette ceux chaque chez comme contre dans depuis derniere dernier deux donc elle elles encore entre etait etre faire fait fois grand grande
histoire jamais jeune jour jours leur leurs livre livres lorsque mais meme monde moins nouveau nouvelle nouvelles notre nous ouvrage parce pendant petit petite peut plus plusieurs pour pourtant premier premiere quand quelque quelques qu
roman romans sans sera serie seul seule sont sous suite tandis tome tomes toujours tous tout toute toutes trois trop vers veut vie voici volume vont votre vous ans annees annee auteur auteure lecteur lecteurs lecture edition editions
celui celle celles cela ceci doit doivent deja desormais enfin etaient etant existe fallait font grace jusqu lui moment notamment nombreux part passe peuvent pouvoir pourra prend prix propre puis quoi rien savoir semble souvent telle tels
va venir vite vrai vraie the and with that this from have his her they their when into will who what your about one manga mangas bande dessinee comics heros aventure aventures decouvrir decouvrez retrouvez collection titre version integrale""".split())
_etat = {"cle": None, "dos": {}, "sacs": {}, "idf": {}, "essai": 0, "fait": 0}
_verrou = threading.Lock()


def _racine(m):
    """« pirates » et « pirate », « guerrier » et « guerriers » : le même mot."""
    return m[:-1] if len(m) > 4 and m[-1] in "sx" else m


def mots_de(texte):
    return [_racine(m) for m in norm(re.sub(r"<[^>]+>", " ", texte or "")).split() if len(m) > 3 and m not in CREUX and m not in VIDES and not m.isdigit()]


def cle_de(f):
    """Une série se juge d'un bloc, un livre seul pour lui-même."""
    return f"{f['sorte']}|{f['serie']}" if f["serie"] and f["numero"] is not None else str(f["id"])


def lots():
    """{clé: [ses fiches, dans l'ordre des tomes]}, gardé tant que la bibliothèque ne bouge pas."""
    i = bibliotheque.index()
    v = (i["quand"], i.get("retouche"), len(i.get("fiches") or []))
    if _etat.get("lots", (None,))[0] != v:
        r = {}
        for f in i.get("fiches") or []:
            r.setdefault(cle_de(f), []).append(f)
        for l in r.values():
            l.sort(key=lambda f: f["numero"] if f["numero"] is not None else 0)
        _etat["lots"] = (v, r)
    return _etat["lots"][1]


# ---------- les résumés ----------
def _resumes():
    """({clé: le texte de ses premiers tomes}, {clé: les premières lignes du dos}), lus en une seule question."""
    with grimmory.Client() as c:
        l = c.appel("GET", "/books", patience=120, params={"withDescription": "true"}) or []
    dits = {x["id"]: (x.get("metadata") or {}).get("description") or "" for x in l}
    propre = {i: re.sub(r"\s+", " ", dos_de(d)) for i, d in dits.items()}
    dos = {k: debut(d, 500) for k, lot in lots().items() if (d := next((propre[f["id"]] for f in lot[:3] if propre.get(f["id"])), ""))}
    return {k: t for k, lot in lots().items() if (t := " ".join(re.sub(r"<[^>]+>", " ", d)[:1500] for d in [dits.get(f["id"]) or "" for f in lot[:6]] if len(d) > 40)[:3600])}, dos


def _batir(textes):
    """{clé: {mot: force}} : les mots rares pèsent, ceux que tout le monde emploie s'effacent."""
    comptes = {k: collections.Counter(mots_de(t)) for k, t in textes.items()}
    freq = collections.Counter(m for c in comptes.values() for m in c)
    n = len(comptes) or 1
    idf = {m: math.log(n / k) for m, k in freq.items() if 1 < k < max(3, n * .12)}
    return {k: _sac(c, idf) for k, c in comptes.items()}, idf


def _sac(compte, idf):
    s = sorted(((m, (1 + math.log(k)) * idf[m]) for m, k in compte.items() if m in idf), key=lambda x: -x[1])[:MOTS]
    t = math.sqrt(sum(v * v for _, v in s)) or 1
    return {m: round(v / t, 3) for m, v in s}


def _empreinte():
    return len(lots()), max((f["id"] for l in lots().values() for f in l), default=0)


def _relire():
    if not _verrou.acquire(blocking=False):
        return
    try:
        cle = _empreinte()
        textes, dos = _resumes()
        sacs, idf = _batir(textes)
        if sacs:
            _etat.update(sacs=sacs, idf=idf, dos=dos, cle=cle, fait=time.time())
            base.cache_ecrire(CLE, {"cle": list(cle), "sacs": sacs, "dos": dos, "idf": {m: round(v, 2) for m, v in idf.items()}, "fait": _etat["fait"]}, 90 * JOUR)
    except grimmory.Erreur as e:
        journal.info("résumés de la bibliothèque : %s", e)
    except Exception:
        journal.exception("résumés de la bibliothèque")
    finally:
        _verrou.release()


def preparer(attendre=False):
    """Relit les résumés à côté quand la bibliothèque a changé, une fois par demi-heure au plus."""
    if _etat["cle"] is None and not _etat["sacs"] and (v := base.cache_lire(CLE)):
        _etat.update(cle=tuple(v["cle"]), sacs=v["sacs"], idf=v["idf"], dos=v.get("dos") or {}, fait=v["fait"])
    if not grimmory.actif() or not lots() or _etat["cle"] == _empreinte() and time.time() - _etat["fait"] < 7 * JOUR or time.time() - _etat["essai"] < ECART:
        return
    _etat["essai"] = time.time()
    if attendre:
        _relire()
    else:
        threading.Thread(target=_relire, daemon=True, name="resumes").start()


def dos(cle):
    """Ce que dit le dos du livre, ou rien tant que la bibliothèque n'a pas été lue."""
    return _etat["dos"].get(cle) or ""


def version():
    return _etat["fait"]


# ---------- se ressembler ----------
def _poids_genres():
    """Un genre rare dit plus qu'un genre que la moitié de la bibliothèque porte."""
    v = _etat.get("lots", (None,))[0]
    if "genres" not in _etat or _etat["genres"][0] != v:  # la bibliothèque n'a pas encore été lue : tout pèse pareil
        n = collections.Counter(g for l in lots().values() for g in genres_de(l))
        t = len(lots()) or 1
        _etat["genres"] = (v, {g: math.log(1 + t / k) for g, k in n.items()})
    return _etat["genres"][1]


def genres_de(lot):
    """Les genres d'une série : ceux qui reviennent dans un tiers de ses tomes."""
    n = collections.Counter(g for f in lot for g in classement.ranger(f.get("genres")))
    return {g for g, k in n.items() if k >= len(lot) / 3}


def portrait(cle=None, oeuvre=None):
    """Ce qui décrit une œuvre : {"mots", "genres", "sorte", "auteurs"}. `cle` pour la bibliothèque, `oeuvre` pour un catalogue."""
    if cle is not None and (lot := lots().get(cle)):
        c = _etat.setdefault("portraits", {})
        v = (_etat["lots"][0], _etat["fait"])
        if c.get("v") != v:
            c.clear()
            c["v"] = v
        if cle not in c:
            c[cle] = {"mots": _etat["sacs"].get(cle) or {}, "genres": genres_de(lot), "sorte": lot[0]["sorte"], "auteurs": {norm(a) for f in lot[:3] for a in f["auteurs"]}}
        return c[cle]
    o = oeuvre or {}
    return {"mots": _sac(collections.Counter(mots_de(o.get("resume"))), _etat["idf"]), "genres": set(classement.ranger(o.get("genres"))), "sorte": {"livre": "texte", "audio": "audio"}.get(o.get("genre"), "dessin"), "auteurs": {norm(a) for a in o.get("auteurs") or []}}


def pareil(a, b):
    """De 0 (rien à voir) à 1 (la même veine) : ce qu'ils racontent d'abord, leurs genres ensuite."""
    m, n = (a["mots"], b["mots"]) if len(a["mots"]) < len(b["mots"]) else (b["mots"], a["mots"])
    dit = min(1, 3.2 * sum(v * n[x] for x, v in m.items() if x in n))
    p = _poids_genres()
    commun, tous = sum(p.get(g, 1) for g in a["genres"] & b["genres"]), sum(p.get(g, 1) for g in a["genres"] | b["genres"])
    genre = commun / tous if tous else 0
    r = .55 * dit + .45 * genre if m and n else .75 * genre
    return r * (1 if a["sorte"] == b["sorte"] else .85)


def voisins(cle, combien=40, sauf=()):
    """[(ressemblance, clé)] : ce qui, dans la bibliothèque, se rapproche le plus de cette œuvre."""
    a = portrait(cle)
    r = [(pareil(a, portrait(k)), k) for k in lots() if k != cle and k not in sauf]
    return sorted(r, reverse=True)[:combien]


def trouver(sorte, nom):
    """La clé d'une œuvre de la bibliothèque d'après son nom, ou None."""
    c = f"{sorte}|{cle_serie(nom)}"
    if c in lots():
        return c
    n = cle_serie(nom)
    v = _etat["lots"][0]
    if _etat.get("titres", (None,))[0] != v:
        _etat["titres"] = (v, {(l[0]["sorte"], cle_serie(l[0]["titre"])): k for k, l in lots().items() if "|" not in k})
    return _etat["titres"][1].get((sorte, n))
