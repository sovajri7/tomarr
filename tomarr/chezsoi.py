"""Quoi lire maintenant, parmi ce qui est déjà là. On écarte ce qui est commencé, lu ou laissé, et une série ne se propose que par son début.
Chaque idée dit d'où elle vient : une série que la personne aime, un de ses auteurs, un de ses genres, l'avis des lecteurs."""
import re
import time

from . import base, bibliotheque, classement, comptes, conseils, envies, gouts, grimmory, lectures, parcourir, tirage
from .texte import cle_serie, norm

JOUR = 86400
MAXI, RESUMES = 90, 16
_memo = {}


def _estime(avis):
    """Une note compte d'autant plus qu'elle a de votes."""
    note, n = avis
    return (note * n + 4.0 * 15) / (n + 15) if note else 0


def _depuis(f):
    m = int((time.time() - (parcourir.range_le(f) or time.time())) / (30 * JOUR))
    return "" if m < 1 else f"T'attend depuis {m} mois" if m > 1 else "T'attend depuis un mois"


def candidats(u):
    """[(note, fiche, raison, combien de tomes)] : ce qui n'a jamais été ouvert, le plus proche de ses goûts d'abord."""
    e, lots = lectures.etats(u)["livres"], {}
    for f in bibliotheque.index().get("fiches") or []:
        lots.setdefault((f["sorte"], f["serie"]) if f["serie"] and f["numero"] is not None else f["id"], []).append(f)
    aut, penchants, voisines = gouts.auteurs(u), gouts.penchants(u), gouts.voisines(u)
    mots = {n: m for n, (_, _, m) in gouts.dessins(u).items()}
    listes = {c for x in envies.toutes(u) if x["liste"] for c in envies.cles(x["oeuvre"])}
    laisses, r, connue = comptes.pref("ecartes"), [], any(x["poids"] > 0 for x in gouts.graines(u))
    for c, lot in lots.items():
        f = min(lot, key=lambda f: f["numero"] if f["numero"] is not None else 0)
        serie = isinstance(c, tuple)
        if not bibliotheque.lire(f) or serie and f["numero"] > 1 or any((x := e.get(str(y["id"]))) and (x[0] or x[1]) for y in lot):
            continue
        genre, nom = parcourir.categorie(f), f["nom_serie"] if serie else f["titre"]
        if parcourir.cle_ecart("idee", genre, nom) in laisses or envies._cle(f["sorte"], nom, None if serie else f["auteurs"]) in listes:
            continue
        genres = [g for y in lot[:4] for g in y.get("genres") or []]
        s, g = gouts.score({"genres": genres}, penchants)
        note, votes = max((y["avis"] for y in lot), key=lambda a: a[1])
        estime = _estime((note, votes))
        points, raison = min(s, 1) * .5 + max(0, estime - 3.8) * .35, ""
        qui = next((aut[k] for a in f["auteurs"] if (k := norm(a)) in aut and aut[k][1] in conseils.MOTS and aut[k][1] != "veux lire"), None)
        if f["sorte"] == "dessin" and (v := voisines.get(cle_serie(nom))) and mots.get(v) in ("aimes", "lis", "as lu"):
            points, raison = points + .55, f"Parce que tu {mots[v]} {v}"
        elif qui:
            points, raison = points + .5, f"De {qui[0]}, {conseils.MOTS[qui[1]]}"
        elif connue and s >= .5 and g is not None:
            n = classement.NOMS[g]
            raison = f"Un de tes genres : {n if n.startswith('LGBT') else n[0].lower() + n[1:]}"
        elif estime >= 4.25 and votes >= 20:
            raison = f"Noté {note:.1f} sur 5 par ses lecteurs".replace(".", ",")
        else:
            raison = _depuis(f) or "Arrivé il y a peu"
        r.append((points, f, raison, len(lot) if serie else 1))
    return sorted(r, key=lambda x: (-x[0], -x[1]["id"]))


def _resume(i):
    """Les premières lignes du dos, demandées une fois à Grimmory et gardées un mois."""
    c = f"dos {i}"
    if (v := base.cache_lire(c)) is None:
        try:
            with grimmory.Client() as g:
                v = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", (g.livre(i).get("metadata") or {}).get("description") or "")).strip()[:500]
        except grimmory.Erreur:
            return ""
        base.cache_ecrire(c, v, 30 * JOUR)
    return v


def idees(u, autre=False):
    """De quoi remplir la rangée « À lire maintenant », toutes catégories mêlées à la mesure de ses lectures."""
    if not u:
        return []
    v = (base.version("envies", "lectures", "utilisateurs"), bibliotheque.index()["quand"], hash(tuple((k, x[0], x[1] > 0) for k, x in sorted(lectures.etats(u)["livres"].items()))), len(comptes.pref("ecartes")), int(time.time() // JOUR))
    if _memo.get(u["id"], (None,))[0] != v:
        lots = {}
        for x in candidats(u):
            lots.setdefault(parcourir.categorie(x[1]), []).append(x)
        part, pris, l = {**conseils.parts(u), "audio": .05}, dict.fromkeys(lots, 0), []
        while any(lots.values()):
            g = min((g for g in lots if lots[g]), key=lambda g: (pris[g] + 1) / part.get(g, .06))
            pris[g] += 1
            l.append((g, *lots[g].pop(0)))
        _memo[u["id"]] = (v, l)
    l = tirage.tirer("chez", u, _memo[u["id"]][1], lambda x: x[2]["id"], lambda x: x[0], lambda x: x[3][:6] if x[3].startswith(("T'attend", "Noté", "Un de tes")) else x[3], autre, 40)
    par, r = {}, []
    for g, _, f, raison, n in l:
        par[g] = par.get(g, 0) + 1
        if len(r) >= MAXI and par[g] > 12:
            continue
        r.append({**lectures._carte(f), "cle": f["serie"], "dessin": envies.CODES[f["sorte"]], "tomes": n, "raison": raison, "resume": _resume(f["id"]) if len(r) < RESUMES else base.cache_lire(f"dos {f['id']}") or ""})
    return r[:MAXI * 2]
