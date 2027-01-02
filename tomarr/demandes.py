"""Demandes et suivis : ce que Tomarr cherche, télécharge et surveille tout seul."""
import asyncio
import collections
import contextlib
import json
import logging
import math
import re
import time

from . import auteurs as fiches_auteurs
from . import avoir, base, bibliotheque, carnet, homonymie, indexeurs, lots, qbit, regles, relais, sources, suivi
from .fichiers import utile
from .texte import _auteur_vu as texte_auteur
from .texte import au_titre, DESSINES, EXT_AUDIO, EXT_BD, EXT_IMAGE, EXT_LIVRE, PARLEES, RE_CHAP, autre_livre, cle_serie, code_langue, contient, couverture, dans, en_trop, est_ce_livre, est_chapitre, est_roman, groupe, memes_plumes, mots, norm, numero_fichier, parlants, rang_format

journal = logging.getLogger("tomarr")
H, JOUR = 3600, 86400
BASSE, NORMALE, HAUTE = 0, 1, 2
_reveil = asyncio.Event()
_occupes = set()
MAX_PRISES = 8  # par passage, pour ne pas inonder les trackers
PLACES = 3  # demandes cherchées en même temps, et une de plus pour celle que quelqu'un vient de faire
AVANCE = 30  # jours : un tome circule souvent avant sa date officielle
_touches = {}  # demande -> combien de fois quelqu'un y a répondu : une recherche commencée avant ne doit pas effacer sa réponse


def toucher(i):
    _touches[i] = _touches.get(i, 0) + 1


def attente(quoi, d=None):
    """Combien de secondes avant de revérifier, d'après tes réglages : deux fois plus souvent pour une demande urgente, deux fois moins pour une demande tranquille."""
    return base.lire("rythme")[quoi] * H * {HAUTE: 0.5, BASSE: 2}.get((d or {}).get("priorite", NORMALE), 1)


def recaler():
    """Tu viens de changer les délais : une demande qui dormait plus longtemps que prévu avance son réveil, une autre le recule."""
    t = time.time()
    for d in toutes():
        if d["prochain"] and d["prochain"] > t + 600 and not _loin(d) and not d["muets"].get("sites"):
            q = "vieux" if d["voulus"] and t - d["cree"] > 30 * JOUR else "absent" if d["voulus"] or not d["suivre"] else "serie"
            maj(d["id"], prochain=max(t + 60, d["maj"] + attente(q, d)))
        if d["mieux"] > t + attente("mieux", d):
            maj(d["id"], mieux=t + attente("mieux", d))
    base.executer("UPDATE auteurs SET prochain=min(prochain, ?) WHERE prochain>?", t + attente("auteur"), t)
    _reveil.set()


def _sorties(d, apres=0):
    """{tome: date} de ce qu'elle attend et qui n'est pas encore sorti, `apres` : dans plus de tant de jours."""
    jour = time.strftime("%Y-%m-%d", time.localtime(time.time() + apres * JOUR))
    if not d["oeuvre"]["est_serie"]:
        return {None: d["oeuvre"]["date"]} if (d["oeuvre"].get("date") or "") > jour else {}
    return {x["numero"]: x["date"] for x in d["tomes"] if x.get("date") and x["date"] > jour}


def _loin(d):
    """Tout ce qu'elle attend sort dans plus d'un mois : inutile de chercher d'ici là."""
    return bool(d["voulus"]) and set(d["voulus"]) <= set(_sorties(d, AVANCE))


def _quand(date, avance=0):
    return time.mktime(time.strptime(date, "%Y-%m-%d")) + 8 * H - avance * JOUR


def duree_txt(s):
    h = s / H
    return f"{max(1, round(s / 60))} min" if h < 1 else f"{round(h)} h" if h < 36 else f"{round(h / 24)} jours"


# ---------- identité ----------
def famille(genre):
    return "audio" if genre == "audio" else "livre" if genre == "livre" else "dessin"


def cles(o):
    """Les noms sous lesquels une œuvre peut être déjà demandée."""
    f = famille(o["genre"])
    if o.get("est_serie") or (f != "audio" and o.get("serie") and o.get("numero") is not None):
        return {f"{f}:s:{cle_serie(n)}" for n in [o.get("serie") or o["titre"], *(o.get("alias") or [])] if n and cle_serie(n)}
    a = mots(o["auteurs"][0])[-1:] if o.get("auteurs") else []
    return {f"{f}:t:{cle_serie(o['titre'])}:{''.join(a)}"}


def en_serie(o):
    """Un tome précis devient une demande sur sa série : (œuvre, numéros)."""
    if o["genre"] != "audio" and o["serie"] and o["numero"] is not None and not o["est_serie"]:
        return {**o, "est_serie": True, "titre": o["serie"], "numero": None, "isbn13": None, "asin": None, "resume": o["resume"]}, [o["numero"]]
    return o, []


def _ligne(l):
    d = dict(l)
    for k in ("oeuvre", "tomes", "voulus", "vus", "propose", "vus_mieux", "refus", "par", "muets", "faible"):
        d[k] = json.loads(d[k])
    return d


def lire(i):
    l = base.sql("SELECT * FROM demandes WHERE id=?", i)
    return _ligne(l[0]) if l else None


def toutes():
    return [_ligne(l) for l in base.sql("SELECT * FROM demandes ORDER BY id DESC")]


def maj(i, **k):
    k["maj"] = time.time()
    relais.prevoir(t.get("image") for t in k.get("tomes") or ())  # ses couvertures seront là quand on ouvrira la série
    v = [json.dumps(x, ensure_ascii=False) if isinstance(x, (list, dict)) else int(x) if isinstance(x, bool) else x for x in k.values()]
    base.executer(f"UPDATE demandes SET {','.join(c + '=?' for c in k)} WHERE id=?", *v, i)


_index = {"cle": None, "toutes": [], "listes": {}, "lues": {}, "fois": 0}
CUISINE = {"maj", "prochain", "essais", "vus", "vus_mieux", "muets", "connu", "mieux", "fiche"}  # ce que la recherche note pour elle : rien de ce que l'on voit n'en dépend


def homonymes(a, b):
    """Le même nom, mais personne en commun : deux œuvres, donc deux demandes."""
    return homonymie.autres(a, b, avoir.noms_de(a) if a.get("est_serie") else (), bibliotheque.signatures()["avec"])


def _visible(l):
    return [l[k] for k in l.keys() if k not in CUISINE], l["prochain"] is None


def _partager():
    """Ne rouvre que les demandes qui ont changé, et une seule fois même quand dix rangées les veulent ensemble."""
    if _index["cle"] != base.version("demandes"):
        with base.ensemble():
            if _index["cle"] != (cle := base.version("demandes")):
                avant, lues, listes = _index["lues"], {}, {}
                for l in base.sql("SELECT * FROM demandes ORDER BY id DESC"):
                    x = avant.get(l["id"])
                    lues[l["id"]] = x if x and tuple(x[0]) == tuple(l) else (l, d := _ligne(l), cles(d["oeuvre"]))
                for _, d, c in lues.values():
                    for k in c:
                        listes.setdefault(k, []).append(d)
                autre = lues.keys() != avant.keys() or any(x is not avant[i] and _visible(x[0]) != _visible(avant[i][0]) for i, x in lues.items())
                _index.update(toutes=[x[1] for x in lues.values()], listes=listes, lues=lues, fois=_index["fois"] + autre, cle=cle)
    return _index


def etat():
    """Change quand ce que l'on voit d'une demande change, et non chaque fois que la recherche y repasse."""
    return _partager()["fois"]


def trouver(o):
    """La demande de cette œuvre-là, ou None. À lire seulement."""
    l = _partager()["listes"]
    return next((d for c in cles(o) for d in l.get(c, ()) if not homonymes(o, d["oeuvre"])), None)


def partagees():
    """Toutes les demandes, à lire seulement : tout le monde se les partage."""
    return _partager()["toutes"]


_depots = {"vu": None, "cle": None, "par": {}, "fois": 0}  # `fois` : change quand ce qui est livré change


def depots(o):
    """Ce que Tomarr a livré pour cette œuvre et qui attend dans le bookdrop. Un livre seul a le numéro None."""
    _relire_depots()
    return {n for c in cles(o) for de, nums in _depots["par"].get(c, ()) if not homonymes(o, de) for n in nums}


def _relire_depots():
    e = bibliotheque._etat
    if _depots["vu"] != (base.version("telechargements"), e["quand"]):
        with base.ensemble():
            if _depots["vu"] != (vu := (base.version("telechargements"), e["quand"])):
                _livres(e, vu)


def _livres(e, vu):
    l = base.sql("SELECT count(*) n, max(maj) m FROM telechargements WHERE detail<>'[]'")[0]  # un téléchargement qui avance n'a encore rien livré
    cle = (l["n"], l["m"], e["quand"])
    if _depots["cle"] != cle:
        par, ici = {}, e.get("attente")
        for l in base.sql("SELECT oeuvre, detail, maj FROM telechargements WHERE detail<>'[]' ORDER BY id DESC LIMIT 2000"):
            # Un fichier que tu as retiré du bookdrop sans le ranger ne compte plus : tu n'en voulais pas.
            nums = {x.get("numero") for x in json.loads(l["detail"]) if ici is None or l["maj"] > e["quand"] - 60 or x.get("nom") in ici}
            if nums:
                o = suivi.livree(l["oeuvre"])["oeuvre"]
                de = {k: o.get(k) for k in ("id", "genre", "auteurs", "est_serie")}
                for c in cles(o):
                    par.setdefault(c, []).append((de, nums))
        _depots.update(cle=cle, par=par, fois=_depots["fois"] + (par != _depots["par"]))
    _depots["vu"] = vu


def etape(d, actifs, cherche=None):
    """Où en est une demande : une seule réponse, celle qui te concerne d'abord."""
    cherche = d["id"] in _occupes if cherche is None else cherche
    if any(not p.get("ok") for p in d["propose"]):
        return "choix"
    if actifs:
        return "route"
    ouverte = d["oeuvre"]["est_serie"] and d["oeuvre"]["genre"] != "audio" and not d["tomes"] and d["choix"] == "tout"
    return "cherche" if d["voulus"] or not d["pret"] or cherche or ouverte and d["prochain"] is not None and not d["suivre"] else "suivie" if d["suivre"] else "finie"


def deposes(o):
    """Les tomes que Tomarr a déjà mis dans le bookdrop, même si Grimmory ne les a pas encore rangés."""
    return depots(o) - {None}


def acquis(o, attendre=False, tomes=None):
    return avoir.eus(o, attendre=attendre, tomes=tomes) | deposes(o)


def a_prendre(o, a, nums, montres=()):
    """Les tomes qui manquent d'après la liste connue, et ceux que l'écran montrait au moment du clic : cette liste a pu vieillir."""
    m = avoir.manquants(o, a, sorted({*nums, *montres}))
    if avoir.reperer(o) or m == [] and bibliotheque.edition(avoir.noms_de(o)):
        return []
    return sorted({*(m or []), *(n for n in avoir.utiles({*nums, *a, *montres}, None, a) if n in montres and n not in a)})


# ---------- création ----------
def auteurs_de(i):
    """Les comptes qui ont fait cette demande."""
    l = base.sql("SELECT par FROM demandes WHERE id=?", i)
    return json.loads(l[0]["par"]) if l else []


def creer(o, choix="tout", numeros=(), suivre=False, priorite=None, par=()):
    """Ajoute à la demande de la même série s'il y en a une. Deux ajouts rapprochés passent l'un après l'autre : jamais de doublon. `par` : les comptes qui la font."""
    with base.ensemble():
        return _creer(o, choix, numeros, suivre, priorite, list(par))


def _creer(o, choix, numeros, suivre, priorite, par):
    o, seul = en_serie(avoir.situer(o) or o)
    if seul and choix != "tout":
        numeros = numeros or seul
    elif seul:
        choix, numeros = "liste", seul
    c = cles(o)
    d = next((d for d in toutes() if c & cles(d["oeuvre"]) and not homonymes(o, d["oeuvre"])), None)
    if d:
        k = {"suivre": bool(suivre or d["suivre"]), "vus": [], "essais": 0, "prochain": 0, "message": "", "par": reunir(d["par"], par), **({"priorite": priorite} if priorite is not None else {})}
        if d["pret"]:
            nums = [t["numero"] for t in d["tomes"]]
            a = acquis(d["oeuvre"])
            plus = [None] if choix == "tout" and not o["est_serie"] else a_prendre(d["oeuvre"], a, nums, numeros) if choix == "tout" and (nums or numeros) else list(numeros)
            k["voulus"] = sorted({*d["voulus"], *plus}, key=lambda n: (n is None, n or 0))
        elif choix == "liste" and d["choix"] == "liste":
            k["voulus"] = sorted({*d["voulus"], *numeros})
        else:
            k["choix"] = "tout" if "tout" in (choix, d["choix"]) else choix
            if numeros:
                k["voulus"] = sorted({*d["voulus"], *numeros})
        maj(d["id"], **k)
        toucher(d["id"])
        i = d["id"]
    else:
        t = time.time()
        i = base.executer("INSERT INTO demandes(cree,maj,oeuvre,choix,voulus,suivre,prochain,priorite,mieux,par) VALUES(?,?,?,?,?,?,0,?,?,?)", t, t, json.dumps(o, ensure_ascii=False),
                          choix, json.dumps(sorted(set(numeros)) if o["est_serie"] and o["genre"] != "audio" else [None]), int(suivre), NORMALE if priorite is None else priorite, t + attente("mieux"), json.dumps(par))
    _reveil.set()
    return i


def reunir(a, b):
    """Ceux qui la demandaient déjà, puis les nouveaux, chacun une fois."""
    return list(dict.fromkeys([*a, *b]))


def _alleger(d):
    """Avant de chercher : ce qui est arrivé entre-temps dans la bibliothèque n'est plus à prendre."""
    o = d["oeuvre"]
    if not d["voulus"] or o["genre"] == "audio" and o["est_serie"]:
        return
    if o["est_serie"]:
        a = acquis(o, True, d["tomes"])
        m = a_prendre(o, a, [t["numero"] for t in d["tomes"]], d["voulus"]) if d["choix"] == "tout" and d["tomes"] else None
        reste = [n for n in d["voulus"] if n not in a and (m is None or n in m or n > max((t["numero"] for t in d["tomes"]), default=0))]
    else:
        bibliotheque.index(attendre=True)
        reste = [] if bibliotheque.possede(o["titre"], o["auteurs"], o["genre"]) or (s := avoir.situer(o)) and s["numero"] in acquis(s) else d["voulus"]
    if reste != d["voulus"]:
        maj(d["id"], voulus=reste, propose=[], message="")


def _rejoindre(d, ici=False):
    """« Les Spectaculaires prennent l'eau », demandé seul, est le tome 3 de « Les Spectaculaires », demandée aussi : une seule demande, sinon le même album arrive deux fois.
    Rend vrai quand la première s'est fondue dans l'autre. `ici` : c'est elle que l'on est en train de chercher."""
    o = d["oeuvre"]
    if o["est_serie"] or d["id"] in _occupes and not ici or not (s := avoir.situer(o)) or not (v := trouver(s)) or v["id"] == d["id"] or not v["oeuvre"]["est_serie"]:
        return False
    n = s["numero"]
    with base.ensemble():
        siens = base.sql("SELECT id, etat FROM telechargements WHERE demande=?", d["id"])
        if any(x["etat"] == "preparation" for x in siens):  # son fichier est en train d'être rangé : au prochain passage
            return False
        v = lire(v["id"])
        for x in siens:
            base.executer("UPDATE telechargements SET oeuvre=?, attendus=? WHERE id=?", json.dumps({"oeuvre": v["oeuvre"], "tomes": v["tomes"], "numero": n}, ensure_ascii=False), json.dumps([n]), x["id"])
        veut = bool(d["voulus"]) and n not in acquis(v["oeuvre"], tomes=v["tomes"])
        maj(v["id"], par=reunir(v["par"], d["par"]), refus=list(dict.fromkeys([*v["refus"], *d["refus"]]))[-600:], priorite=max(v["priorite"], d["priorite"]),
            **({"voulus": sorted({*v["voulus"], n}, key=lambda x: (x is None, x or 0)), "prochain": 0} if veut else {}))
        oublier(d["id"], pour=v["id"])
    journal.info("« %s » rejoint « %s », c'est le tome %g", o["titre"], v["oeuvre"]["titre"], n)
    toucher(v["id"])
    _reveil.set()
    return True


def _fondre(d, v):
    """« Blake & Mortimer » et « Blake et Mortimer », demandées chacune de leur côté : une seule demande, celle qui connaît le plus de tomes."""
    with base.ensemble():
        d, v = lire(d["id"]), lire(v["id"])
        if d["id"] in _occupes or v["id"] in _occupes or base.sql("SELECT 1 FROM telechargements WHERE demande=? AND etat='preparation'", d["id"]):  # au prochain passage
            return
        la = {t["numero"] for t in v["tomes"]}
        tomes = sorted([*v["tomes"], *(t for t in d["tomes"] if t["numero"] not in la)], key=lambda t: t["numero"])
        a = acquis(v["oeuvre"], tomes=tomes)
        maj(v["id"], par=reunir(v["par"], d["par"]), refus=list(dict.fromkeys([*v["refus"], *d["refus"]]))[-600:], priorite=max(v["priorite"], d["priorite"]), suivre=bool(v["suivre"] or d["suivre"]), tomes=tomes,
            choix="tout" if "tout" in (v["choix"], d["choix"]) else v["choix"], voulus=sorted({*v["voulus"], *(n for n in d["voulus"] if n not in a)}, key=lambda x: (x is None, x or 0)), prochain=0)
        oublier(d["id"], pour=v["id"])
    journal.info("« %s » et « %s » sont la même série : une seule demande", d["oeuvre"]["titre"], v["oeuvre"]["titre"])
    toucher(v["id"])
    _reveil.set()


def rassembler():
    """Les albums demandés seuls rejoignent la série dont ils sont un tome, et une série demandée sous deux écritures n'en fait plus qu'une."""
    vues = {}
    for d in sorted((d for d in partagees() if d["oeuvre"]["est_serie"] and d["oeuvre"]["genre"] in DESSINES), key=lambda d: (-len(d["tomes"]), d["id"])):
        c = cle_serie(d["oeuvre"]["serie"] or d["oeuvre"]["titre"])
        if v := next((v for v in vues.get(c, ()) if v["oeuvre"]["genre"] == d["oeuvre"]["genre"] and v["langue"] == d["langue"] and memes_plumes(d["oeuvre"]["auteurs"], v["oeuvre"]["auteurs"]) and not homonymes(d["oeuvre"], v["oeuvre"])), None):
            _fondre(d, v)
        else:
            vues.setdefault(c, []).append(d)
    for d in [d for d in partagees() if not d["oeuvre"]["est_serie"] and d["oeuvre"]["genre"] in DESSINES]:
        _rejoindre(d)


def _muette(d):
    """Une série voulue en entier, dont aucun catalogue n'a encore donné les tomes."""
    return bool(d["pret"] and d["oeuvre"]["est_serie"] and d["oeuvre"]["genre"] != "audio" and d["choix"] == "tout" and not d["tomes"])


def reconcilier():
    """Au démarrage : retire des demandes ce que tu as déjà, et la même série demandée deux fois."""
    l = toutes()
    par = {(famille(d["oeuvre"]["genre"]), c): d for d in l if d["oeuvre"]["est_serie"] for c in (cle_serie(n) for n in avoir.noms_de(d["oeuvre"]))}
    for d in l:
        o = d["oeuvre"]
        # Un manga en EPUB a pu passer pour un roman : sa vraie demande suffit.
        if o["est_serie"] and o["genre"] == "livre" and not avoir.eus(o, "livre") and (v := par.get(("dessin", cle_serie(o["serie"] or o["titre"])))) \
                and {m for a in o["auteurs"] for m in mots(a)} & {m for a in v["oeuvre"]["auteurs"] for m in mots(a)}:
            maj(v["id"], voulus=sorted({*v["voulus"], *d["voulus"]}), prochain=0, par=reunir(v["par"], d["par"]))
            base.executer("UPDATE telechargements SET demande=? WHERE demande=?", v["id"], d["id"])
            base.executer("DELETE FROM demandes WHERE id=?", d["id"])
    rassembler()
    for d in toutes():
        if d["choix"] == "liste" and _muette({**d, "choix": "tout"}) and not d["voulus"] and d["langue"] in PARLEES and not acquis(d["oeuvre"], True) and not base.sql("SELECT 1 FROM telechargements WHERE demande=? LIMIT 1", d["id"]):
            maj(d["id"], choix="tout", connu=0, prochain=0, message=_pas_encore(d["langue"]))  # sa seule version a été refusée : rien n'est venu, elle n'est donc pas terminée
            d = lire(d["id"])
        if d["pret"] and d["oeuvre"]["est_serie"] and (n := sources.trous(t["numero"] for t in d["tomes"])):  # un tome que le catalogue avait oublié n'était jamais cherché
            maj(d["id"], tomes=sorted([*d["tomes"], *map(sources.tome, n)], key=lambda t: t["numero"]), **({"voulus": sorted({*d["voulus"], *n}, key=lambda x: (x is None, x or 0)), "prochain": 0, "message": ""} if d["choix"] == "tout" else {}))
            d = lire(d["id"])
        if d["pret"]:
            _alleger(d)


MOTEUR = 23  # à augmenter quand Tomarr apprend à mieux reconnaître les titres : ce qui était introuvable mérite un nouvel essai


def reveiller(sites=None):
    """Un Tomarr qui cherche mieux : ce qui restait introuvable est cherché à nouveau, sans attendre son tour, mais pas tout d'un coup.
    `sites` : {source: les genres qu'elle a}. Une source de plus : elle seule est interrogée, et la date du prochain vrai passage ne change pas."""
    t, n = time.time(), 0
    for d in sorted(toutes(), key=lambda d: (-d["priorite"], d["essais"])):
        if d["prochain"] and d["prochain"] > t + 300 and (d["voulus"] or d["message"] or _muette(d)) and not d["propose"] and not _loin(d) and not (en_route(d["id"]) >= set(d["voulus"]) and d["voulus"]):
            if sites is None:
                maj(d["id"], prochain=t + 1 + 30 * n, muets={}, **({"vus": []} if d["voulus"] or d["message"] else {}), **({"fiche": 0} if d["oeuvre"]["est_serie"] else {}))  # et sa liste de tomes est relue avant
            elif (l := {s for s, genres in sites.items() if d["oeuvre"]["genre"] in genres}) and d["prochain"] > (quand := t + 1 + 60 * n) + 300:
                m = d["muets"] if d["muets"].get("sites") else {}
                maj(d["id"], prochain=quand, muets={"sites": sorted({*l, *m.get("sites", ())}), "fois": m.get("fois", 0), "entier": m.get("entier") or d["prochain"]})
            else:
                continue
            n += 1
    if n:
        _reveil.set()
    return n


async def ouvertures():
    """Une source ajoutée dans Jackett, ou qui ouvre un rayon : ce qui manque lui est demandé sans attendre le prochain passage. Rend le nombre de demandes réveillées."""
    visees, _ = await indexeurs.cibles()
    avant, noms, ici = base.lire("sources_vues"), {}, {}
    for s, i in visees:
        k = indexeurs.nom_de(s, i)
        noms[k], ici[k] = i["nom"], {g: set(indexeurs.categories(i, g) or ()) for g in indexeurs.CATEGORIES}
    vues = {k: set(l) for k, l in (avant or {}).items()}
    neuves = {k: g for k, r in ici.items() if (g := {g for g, l in r.items() if l - vues.get(k, set())})}  # les genres où elle a du nouveau
    if avant is not None and not neuves:
        return 0
    base.ecrire("sources_vues", {k: sorted(vues.get(k, set()).union(*ici.get(k, {}).values())) for k in {**vues, **ici}})  # rien ne s'oublie : un rayon fermé puis rouvert n'est pas nouveau
    n = await asyncio.to_thread(reveiller, neuves) if avant is not None and neuves else 0  # la première fois, tout est déjà connu
    if n:
        carnet.noter("note", f"{' et '.join(noms[k] for k in list(neuves)[:3])} : ce qui manque y est cherché", demandes=n)
    return n


async def _guetter():
    await asyncio.sleep(90)
    while True:
        try:
            await ouvertures()
        except Exception:
            journal.exception("nouvelles sources")
        await asyncio.sleep(600)


async def rendre_noms():
    """« Death Note: a-Kira » avait pris le nom et les treize tomes de « Death Note », que l'on a : elle passait pour complète et n'était plus jamais cherchée."""
    for d in toutes():
        if d["oeuvre"]["est_serie"] and (o := await sources.rendre_nom(d["oeuvre"])):
            maj(d["id"], oeuvre=o, tomes=[], connu=0, pret=0, fiche=0, vus=[], essais=0, message="", prochain=0, **({"voulus": []} if d["choix"] == "tout" else {}))


def _autre_edition(d):
    """Tu acceptes une autre édition : la demande devient celle de cette édition, avec ses propres tomes."""
    p, o = d["propose"][0], d["oeuvre"]
    nom = f"{o['serie'] or o['titre']} {p['edition']}"
    return {"oeuvre": {**o, "id": f"edition:{norm(nom)}", "serie": nom, "titre": nom, "alias": [], "total": None, "isbn13": None, "est_serie": True, "numero": None},
            "choix": "tout", "tomes": [], "voulus": [], "connu": 0, "pret": 0, "fiche": 0, "vus": [], "prochain": 0, "essais": 0, "message": "", "propose": [{"ok": True, "signature": p["signature"]}]}


def oublier(i, pour=None):
    """Cette demande s'en va. `pour` : celle qui la remplace, ce que quelqu'un attendait d'elle la suit."""
    with base.ensemble():
        base.executer("UPDATE telechargements SET demande=? WHERE demande=?", pour, i)
        base.executer("DELETE FROM demandes WHERE id=?", i)
        base.executer("UPDATE souhaits SET demande=?, vu='' WHERE demande=?", pour, i)
    toucher(i)


def relancer(i, forcer=False, signature=None, fin=False):
    """`signature` : parmi plusieurs propositions, celle que tu as choisie. `fin` : ce qui est trouvé te suffit, dans cette langue ou en audio, et le reste n'est plus cherché."""
    d = lire(i)
    toucher(i)
    if forcer and signature and any(p["signature"] == signature for p in d["faible"]):  # peu partagée, mais tu la veux
        maj(i, propose=[{"ok": True, "signature": signature}], faible=[], muets={}, prochain=0, essais=0, vus=[], message="")
        return _reveil.set()
    if signature:
        d["propose"] = [p for p in d["propose"] if p.get("signature") == signature] or d["propose"]
    if forcer and d["propose"] and d["propose"][0].get("edition"):
        maj(i, **_autre_edition(d))
        return _reveil.set()
    if forcer and d["propose"] and d["propose"][0].get("audio"):  # le livre audio arrive à part : le texte, lui, est toujours cherché
        o, s = d["oeuvre"], d["propose"][0]["signature"]
        with base.ensemble():
            j = creer({**o, "genre": "audio", "id": f"audio:{norm(o['titre'])}", "isbn13": None}, par=d["par"])
            maj(j, propose=[{"ok": True, "signature": s}], prochain=0)
            oublier(i, j) if fin else _refuser(i, s)
        return _reveil.set()
    if fin and (l := en_repli(d)):  # le reste de la série aussi est voulu dans cette langue
        maj(i, langue=l)
    if forcer and d["propose"] and d["propose"][0].get("mieux"):  # tu acceptes un remplacement
        maj(i, mieux=0, propose=[{"ok": True, "mieux": True}])
    else:
        oui = [{"ok": True, "signature": p["signature"]} for p in d["propose"] if p.get("doute")]
        maj(i, prochain=0, essais=0, vus=[], muets={}, message="", **({"propose": oui or [{"ok": True}]} if forcer else {}))
    _reveil.set()


def en_repli(d):
    """La langue de secours, quand on ne propose qu'elle pour une œuvre voulue dans une autre."""
    l = {p.get("langue") for p in d["propose"] if not p.get("mieux")} if d["propose"] and not any(p.get("mieux") for p in d["propose"]) else set()
    return next(iter(l)) if len(l) == 1 and l < set(PARLEES) and l != {_langue(d)} else ""


def _langue(d):
    """Celle où cette demande est voulue."""
    return (regles.langues(d["langue"]) or [regles.langue_de(d["oeuvre"])])[0] if d.get("langue") and not d["oeuvre"].get("voulue") else regles.langue_de(d["oeuvre"])


def _pas_encore(langue):
    return f"Pas encore trouvé en {PARLEES[langue]}"


def _sans_suite(t):
    """Le titre jusqu'à son sous-titre, même d'un seul mot : l'auteur est là pour lever le doute."""
    c = re.split(r"\s*[.:(]\s+|\s+[-–(]\s*", t)[0]
    return cle_serie(c if len(norm(c)) > 3 else t)


async def _fiche_de(livre, genre, edition=""):
    """La fiche d'un livre dont on ne connaît que le nom du fichier : celle d'un catalogue s'il a le même auteur, sinon une fiche toute simple. `edition` : une série, dans cette édition-là."""
    from .apports import _catalogue
    nom, plumes, court = " ".join([livre["titre"], *livre["auteurs"]]), {mots(a)[-1] for a in livre["auteurs"] if mots(a)}, _sans_suite(livre["titre"])

    def sien(o):  # « Sapiens » et « Sapiens. Une brève histoire de l'humanité », du même auteur : c'est lui
        return plumes & {mots(a)[-1] for a in o["auteurs"] if mots(a)} and _sans_suite(o["titre"]) == court
    with contextlib.suppress(Exception):
        for o in await _catalogue({"titre": livre["titre"], "serie": "", "auteurs": livre["auteurs"], "du_nom": nom, "isbn": None, "dessin": False, "numeros": []}, genre, sien):
            o.pop("_n", None)
            if o["genre"] == genre and (set(norm(edition).split()) <= set(norm(f"{o['serie']} {o['titre']}").split()) if edition else not o["est_serie"]) and plumes & {mots(a)[-1] for a in o["auteurs"] if mots(a)}:
                return o
    return sources.oeuvre(id=f"libre:{norm(nom)}", genre=genre, titre=livre["titre"], auteurs=livre["auteurs"])


async def a_part(i, signature, fin=False):
    """« Pas lui, mais je prends quand même » : ce livre devient une demande à lui, avec son titre et son auteur. Celle d'ici continue de chercher le sien, sauf si celui-là te suffit (`fin`)."""
    from . import comptes, souhaits
    d = lire(i)
    p = next((p for p in d["propose"] if p.get("signature") == signature and p.get("livre")), None)
    if not p:
        return None
    toucher(i)
    o = await _fiche_de(p["livre"], "audio" if p.get("audio") else d["oeuvre"]["genre"])
    with base.ensemble():
        j = souhaits.demander(comptes.moi(), o, "tout", [], False, d["priorite"])["id"]
        if j and j != i:
            maj(j, propose=[{"ok": True, "signature": signature}], prochain=0)
        oublier(i, j) if fin and j and j != i else _refuser(i, signature)
    _reveil.set()
    return {"id": j, "titre": o["titre"], "auteurs": o["auteurs"]}


def refuser(i, signature=None):
    """Un non est définitif. De l'anglais : cette demande n'en verra plus. Un remplacement : tu gardes le tien.
    Une version française : celle-là ne reviendra jamais, on en cherche une autre."""
    with base.ensemble():
        _refuser(i, signature)


def _refuser(i, signature=None):
    d = lire(i)
    if not d:
        return
    restent = [p for p in d["propose"] if signature and p.get("signature") != signature]
    d["propose"] = [p for p in d["propose"] if p not in restent]
    s = [p["signature"] for p in d["propose"] if p.get("signature")]
    journal.info("demande %s : %s version(s) refusée(s)", i, len(s))
    k = {"propose": [], "refus": [*d["refus"], *s]}
    if d["propose"] and d["propose"][0].get("mieux"):
        k["refus"] += [f"mieux|{n}" for p in d["propose"] for n in (p.get("tomes") or [None])]
    elif any(p.get("edition") or p.get("doute") or p.get("audio") for p in d["propose"]):  # ni cette édition, ni un autre titre approchant, ni le livre audio
        k["refus"] += [f"edition|{p['edition']}" if p.get("edition") else "audio|" if p.get("audio") else p.get("cle") or "doute|" for p in d["propose"]]
        k.update(prochain=0, message="")
    elif en_repli(d):
        k.update(langue=_langue(d), message=_pas_encore(_langue(d)))
    else:
        k.update(prochain=0, message="")
    o, nums = d["oeuvre"], [n for p in d["propose"] if not p.get("mieux") for n in p.get("tomes") or [] if n is not None]
    if o["est_serie"] and o["genre"] != "audio" and not d["tomes"] and nums:  # ce que l'on refuse n'est pas acquis : ces chapitres restent à trouver
        k["connu"] = min(d["connu"], min(nums) - 1)
    k["refus"] = list(dict.fromkeys(k["refus"]))[-600:]
    if restent:  # il reste d'autres propositions à regarder : la recherche attend la dernière réponse
        k = {"propose": restent, "refus": k["refus"]}
    maj(i, **k)
    toucher(i)
    if k.get("prochain") == 0:
        _reveil.set()


def refuser_version(i, s):
    """Un fichier que tu as supprimé, un téléchargement que tu as oublié : pas la peine de le reprendre."""
    with base.ensemble():
        d = lire(i) if i and s else None
        if d and s not in d["refus"]:
            maj(i, refus=[*d["refus"], s][-600:])
            toucher(i)


def reprendre(o, n, i, s, par=()):
    """Un livre rangé à tort : sa version est refusée, et le vrai est cherché de nouveau. `par` : qui le dit, quand plus aucune demande n'existait. Rend faux quand ce tome n'existe pas encore : il n'y a rien à chercher."""
    n = int(n) if n is not None and n == int(n) else n
    with base.ensemble():
        d = lire(i) if i else None
        if not d:
            i = creer(o, "liste" if o["est_serie"] and n is not None else "tout", [n] if o["est_serie"] and n is not None else (), par=par)
            d = lire(i)
        seul = not d["oeuvre"]["est_serie"] or d["oeuvre"]["genre"] == "audio"
        connus = [t["numero"] for t in d["tomes"] if t["numero"] is not None]
        k = {"propose": [], "vus": [], "prochain": 0, "message": "", "essais": 0}
        if s:
            k["refus"] = list(dict.fromkeys([*d["refus"], s]))[-600:]
        existe = seul or n is None or not connus or n in connus
        if seul:
            k["voulus"] = [None]
        elif n is not None and existe:
            k["voulus"] = sorted({*d["voulus"], n}, key=lambda x: (x is None, x or 0))
        elif connus:  # un numéro que personne ne vend : les prochains tomes restent à guetter à partir du dernier vrai
            k["connu"], k["voulus"] = min(d["connu"], max(connus)), [x for x in d["voulus"] if x != n]
        maj(i, **k)
        toucher(i)
    _reveil.set()
    return existe


def assainir(o, n, i, s, par=()):
    """Ce livre est le bon, mais son fichier est abîmé : on en cherche un sain, qui prendra sa place une fois rangé."""
    n = int(n) if n is not None and n == int(n) else n
    with base.ensemble():
        if not (i and lire(i)):
            i = creer(o, "liste", par=par)
        d = lire(i)
        maj(i, mieux=0, propose=[{"ok": True, "mieux": True}], refus=list(dict.fromkeys([*(r for r in d["refus"] if r != f"mieux|{n}"), *([s] if s else [])]))[-600:])
        toucher(i)
    _reveil.set()


def sans_anglais():
    """L'anglais vient d'être coupé dans les réglages : ce qui était proposé dans cette langue s'en va."""
    for d in toutes():
        if en_repli(d) and len(regles.langues(regles.pour(d["oeuvre"]["genre"])["langue"])) == 1:
            maj(d["id"], propose=[], message=_pas_encore(_langue(d)))
            toucher(d["id"])


def _sans_etendue(titre):
    """Une série lue en ligne gagne un chapitre par semaine : c'est toujours la même version."""
    return norm(re.sub(r"\s(?:Chp \d+(?:-\d+)?|T\d+(?: à T\d+)?)(?= |$)", "", titre))


def _refusees(d):
    """Dit si une version a déjà été refusée, même quand un autre site la présente avec une taille arrondie."""
    par = {}
    for s in d["refus"]:
        t, _, taille = s.rpartition("|")
        par.setdefault(norm(t), []).append(int(taille) if taille.isdigit() else 0)

    en_ligne = {_sans_etendue(s.rpartition("|")[0]) for s in d["refus"]}

    def refusee(v):
        if v.get("en_ligne") and _sans_etendue(v["titre"]) in en_ligne:
            return True
        t = v["taille"] or 0
        return any(not x or not t or abs(x - t) <= 0.03 * x for x in par.get(norm(v["titre"]), ()))
    return refusee


# ---------- choix d'une version ----------
def signature(v):
    return f"{v['titre']}|{v['taille']}"


def note(v, c):
    """L'anglais est pénalisé face au français, mais plus quand c'est lui que l'on cherche."""
    return v["note"] + (20 if c.get("repli") and v["langue"] == c["langue"] else 0)


def passes(langue, o, agir, force):
    """Dans quelles langues chercher, dans l'ordre : [(langue, repli, prendre sans demander)]."""
    if langue == "toutes":
        return [("toutes", False, agir)]
    l = regles.langues(langue)
    veut = o["langue"] if o.get("langue") in PARLEES else "fr"
    if o.get("voulue") and veut != l[0]:  # la langue de la personne d'abord, celle de la maison seulement avec son accord
        return [(veut, False, agir), (l[0], True, force)]
    if veut != l[0] and l != ["en"]:  # une fiche anglaise choisie exprès : c'est la version anglaise qui est voulue
        return [(veut, False, agir), (l[0], False, agir)]
    # La deuxième langue est proposée, jamais prise d'office.
    return [(l[0], False, agir)] + [(x, True, force) for x in l[1:]]


def pourquoi_pas(v, c, vus=(), nombre=1):
    """Ce qui empêche de prendre cette version, en quelques mots, ou None si elle convient."""
    if v.get("sur"):
        return None  # tu l'as choisie toi-même
    if not v["correspond"]:
        return "ce n'est pas la bonne œuvre"
    if v.get("ecarte"):
        return v["ecarte"]
    if (l := regles.langues(c["langue"])) and not dans(v, l[0], c.get("repli")):
        return "pas en anglais" if l[0] == "en" else f"en {PARLEES[v['langue']]}" if v["langue"] in PARLEES else "langue non précisée" if v["langue"] is None else "dans une autre langue"
    if v["sources"] is not None and v["sources"] < max(1, c["sources_min"]):
        return "aucun seed" if not v["sources"] else f"{v['sources']} seed{'s' if v['sources'] > 1 else ''} seulement"
    par_tome = v["taille"] / max(1, nombre) if v["taille"] else None
    if par_tome and c["taille_max"] and par_tome > c["taille_max"] * 1e6:
        return f"trop lourde, {round(par_tome / 1e6)} Mo par tome"
    if par_tome and c.get("taille_min") and par_tome < c["taille_min"] * 1e6:
        return f"trop légère, {round(par_tome / 1e6, 1):g} Mo par tome".replace(".", ",")
    if note(v, c) < 50:
        return "titre trop éloigné"
    return "déjà essayée" if signature(v) in vus else None


def acceptable(v, c, vus, nombre=1):
    return pourquoi_pas(v, c, vus, nombre) is None


def _etendue(v):
    p = v["tomes"] or v["chapitres"] if v.get("unite") != "extrait" else None
    return set(range(int(p[0]), int(p[1]) + 1)) | {p[0]} if p else set()


def par_chapitres(v):
    return v.get("unite") == "chapitre" and not v["tomes"]


def couvre(v, reste, connu, ouvert, unique=None):
    """Les tomes voulus que cette version apporterait."""
    p = _etendue(v)
    if par_chapitres(v) and not ouvert:
        # Un webtoon circule surtout en chapitres : dix chapitres au moins remplissent un volume, à condition de les avoir depuis le début.
        a, b = v["chapitres"]
        return {n for n in reste if n is not None and n * 10 <= b} if a <= 1 else set()
    if ouvert:
        if v.get("en_ligne") and p and min(p) > connu + 1:
            return set()  # il manque le début : on n'ouvre pas une série au chapitre 283
        return {n for n in p if n > connu} or ({connu + 1} if v["integrale"] and not p and not connu else set())
    if p:
        return p & reste
    return set(reste) if v["integrale"] else {unique} & reste if unique is not None and v["tome"] == "exact" else set()


def _proches(d, l, reste, vus, c):
    """Rien sous ce titre exact : une autre édition de la série, un titre voisin du même auteur, ou le même titre sous un autre nom. Trois au plus, jamais pris d'office."""
    o, refus = regles.voulue(d["oeuvre"]), set(d["refus"])
    if o["est_serie"] and d["tomes"] and len(reste) < 0.6 * len(d["tomes"]):
        return []  # tu as déjà commencé la série dans l'édition courante : deux éditions ne se complètent pas
    cc, bons = {**c, "langue": regles.langue_de(d["oeuvre"])}, []
    for v in l:
        q = v.get("doute")
        if not q or (f"edition|{q['dit']}" if q["sorte"] == "edition" else "doute|") in refus or q["sorte"] == "edition" and o["genre"] not in DESSINES:
            continue
        p = v["tomes"]
        if pourquoi_pas({**v, "correspond": True, "note": max(v["note"], 60)}, cc, vus, p[1] - p[0] + 1 if p else 1) is None:
            s = v["sources"] if v["sources"] is not None else 3
            bons.append((("autre auteur", "titre voisin", "titre plus court", "titre plus long").index(q["dit"]) if q["sorte"] != "edition" else 9, (v["integrale"] or bool(p and p[1] - p[0] > 2)) if q["sorte"] == "edition" else True, s, v))
    r = {}
    for *_, v in sorted(bons, key=lambda x: x[:3], reverse=True):
        if v["doute"]["sorte"] == "edition":
            return [{**_dite(v), "edition": v["doute"]["dit"]}]
        x = _autre(o, v)
        if x["cle"] not in r and x["cle"] not in refus and ((q := trouver({**o, **x["livre"], "id": ""})) is None or q["id"] == d["id"]) and not bibliotheque.possede(x["livre"]["titre"], x["livre"]["auteurs"], o["genre"]):
            r[x["cle"]] = {**_dite(v), "doute": v["doute"]["dit"], **x}
    return list(r.values())[:3]


def _dite(v):
    return {"signature": signature(v), "titre": v["titre"], "langue": v["langue"], "direct": bool(v.get("direct")), "indexeur": v["indexeur"], "taille": v["taille"], "sources": v["sources"], "tomes": []}


def _autre(o, v):
    """Le livre que cette version annonce, et le nom sous lequel un refus le reconnaîtra, quel que soit le fichier."""
    titre, qui = autre_livre(o, v["titre"], v["doute"]["dit"])
    return {"livre": {"titre": titre, "auteurs": qui}, "cle": "doute|" + (norm(" ".join(qui)) if v["doute"]["dit"] == "autre auteur" else cle_serie(titre))}


async def _en_audio(d, c):
    """Le texte est introuvable : existe-t-il au moins en livre audio, du même auteur ? À proposer, jamais pris d'office."""
    o = {**d["oeuvre"], "genre": "audio"}
    if d["oeuvre"]["genre"] != "livre" or o["est_serie"] or not o["auteurs"] or "audio|" in d["refus"] or trouver(o) or await asyncio.to_thread(acquis, o):
        return None
    refusee, (l, _) = _refusees(d), await _versions(o)
    bons = [v for v in l if not refusee(v) and set(v["formats"]) & set(EXT_AUDIO) and texte_auteur(o["auteurs"], v["titre"]) and acceptable(v, {**regles.pour("audio"), "langue": regles.langue_de(d["oeuvre"])}, ())]
    if bons:
        return {**_dite(max(bons, key=devant)), "audio": True}
    # le même titre avec un sous-titre en plus ou en moins : « La Communication NonViolente : apaiser petits et grands conflits ». Un titre seulement voisin, dans un autre format, c'est deux fois trop loin.
    entier = lambda t: min(1, max(couverture(o["titre"], t), couverture(t, o["titre"]))) == 1
    bons = [v for v in l if v.get("doute") and v["doute"]["dit"] != "autre auteur" and entier(_autre(o, v)["livre"]["titre"]) and not refusee(v) and set(v["formats"]) & set(EXT_AUDIO) and acceptable({**v, "correspond": True, "note": max(v["note"], 60)}, {**regles.pour("audio"), "langue": regles.langue_de(d["oeuvre"])}, ())]
    if bons:
        v = max(bons, key=lambda v: v["sources"] or 0)
        return {**_dite(v), "audio": True, **_autre(o, v)}
    return None


SAIN = 5  # en dessous, un torrent peut très bien ne jamais venir : ses deux seeds sont peut-être éteints


def fragile(v):
    return v["sources"] is not None and v["sources"] < SAIN


def devant(v):
    """Ce qui passe devant : la source qui a le plus de points, puis la meilleure version."""
    return v.get("points", 0), v.get("rang", v["note"])


def classer(l, reste, connu, ouvert, unique=None, lots=""):
    """La source qui a le plus de points, puis la version qui apporte le plus de tomes d'un coup. Un gros lot à deux seeds passe après les tomes séparés qui en ont vingt, et complète ce qu'ils n'ont pas."""
    def valeur(v):
        n, s = len(couvre(v, reste, connu, ouvert, unique)), v["sources"] if v["sources"] is not None else 3
        return v.get("points", 0), ouvert or lots == "entiers" or not fragile(v), n * (1 if s >= SAIN else 0.85 if s >= 2 else 0.6) * (0.9 if par_chapitres(v) and not ouvert else 1) + v.get("rang", v["note"]) / 150
    return sorted((v for v in l if couvre(v, reste, connu, ouvert, unique)), key=valeur, reverse=True)


async def ailleurs(i, attendus, sauf):
    """Un torrent ne bouge pas : ce qu'il devait apporter existe-t-il en entier dans des versions bien partagées ?"""
    indexeurs.fond.set(True)
    if not (d := lire(i)):
        return False
    o, c, vus, refusee = regles.voulue(d["oeuvre"]), regles.pour(d["oeuvre"]["genre"]), {*d["vus"], sauf}, _refusees(d)
    c = {**c, "langue": d["langue"] or c["langue"]}
    c, reste = {**c, "langue": passes(c["langue"], o, True, False)[0][0]}, {n for n in attendus if n is not None}
    l, _ = await _versions(o)
    l = [v for v in l if v["sources"] is not None and not fragile(v) and not refusee(v)]
    if not reste:
        return any(acceptable(v, c, vus) and note(v, c) >= 60 for v in l)
    for v in l:
        if (n := couvre(v, reste, d["connu"], False)) and acceptable(v, c, vus, len(n)):
            reste -= n
    return not reste


async def essayer(o, numero=None):
    """Ce que tes règles feraient de chaque version trouvée, sans rien télécharger : la meilleure d'abord, et pour les autres la raison."""
    o, c = regles.voulue(o), regles.pour(o["genre"])
    p = passes(c["langue"], o, True, False)
    premiere, seconde = p[0][0], next((x for x, repli, _ in p if repli), None)
    async for e in indexeurs.chercher(o, numero, indexeurs.requetes(o, numero), False):
        if e["type"] != "indexeur":
            yield e
            continue
        l = []
        for v in e["versions"]:
            if not v["correspond"]:
                continue
            n = max(1, round(v["chapitres"][1] / 12) if par_chapitres(v) and v["chapitres"][0] <= 1 else len(_etendue(v)))
            non = pourquoi_pas(v, {**c, "langue": premiere}, (), n)
            secours = bool(non) and bool(seconde) and pourquoi_pas(v, {**c, "langue": seconde, "repli": True}, (), n) is None
            s = v["sources"] if v["sources"] is not None else 3
            apres = 1000 if o["est_serie"] and numero is None and c["lots"] != "entiers" and fragile(v) else 0  # comme pour de vrai : ce qui est bien partagé d'abord
            poids = (0 if not o["est_serie"] or numero is not None else n * (1 if s >= 5 else 0.85 if s >= 2 else 0.6)) + v["rang"] / 150
            avant = o["est_serie"] and numero is None and c["lots"] == "seuls" and len(_etendue(v)) == 1  # « tome par tome » : les lots attendent, même ceux de la meilleure source
            l.append({k: v.get(k) for k in ("titre", "taille", "sources", "indexeur", "logo", "langue", "format", "formats", "direct", "aimes", "evites", "points")} | {"tomes": n, "non": non, "secours": secours, "poids": round(poids - apres + 1e5 * v["points"] + 1e9 * avant, 3)})
        yield {"type": "indexeur", "nom": e["nom"], "erreur": e.get("erreur"), "versions": l}


async def _versions(o, numero=None, texte="", sous_titre="", **plus):
    """Rend (les versions, {site: nom} de ceux qui n'ont pas répondu, même à une seule des questions)."""
    l, pannes = [], {}
    async for e in indexeurs.chercher(regles.voulue(o), numero, texte or indexeurs.requetes(o, numero), False, sous_titre, **plus):
        if e["type"] == "indexeur":
            l += e["versions"]
            pannes.update({e.get("site") or e["nom"]: e["nom"]} if e.get("erreur") or e.get("rate") else {})
    return l, pannes


def _peu_partagees(l, d, reste, connu, ouvert, c):
    """Ce qui existe mais que trop peu de gens partagent encore : tu peux le tenter quand même. Une seule fois chaque tome, la mieux partagée d'abord."""
    o, r = regles.voulue(d["oeuvre"]), {}
    c = {**c, "langue": regles.langue_de(o)}
    for v in sorted((v for v in l if v["sources"] is not None and v["sources"] < max(1, c["sources_min"])), key=lambda v: (-v["sources"], -v.get("rang", v["note"]))):
        eus = couvre(v, reste, connu, ouvert, v.get("pour_tome")) if o["est_serie"] and o["genre"] != "audio" else {None}
        if (neufs := frozenset(eus) - set().union(*r)) and pourquoi_pas({**v, "sources": 99, "note": v["note"] + (0 if v["sources"] else 25)}, c, (), len(eus)) is None:
            r[neufs] = {**_dite(v), "tomes": sorted(n for n in eus if n is not None)}
    return list(r.values())[:6]


def _numero_chemin(nom, serie):
    """Le tome d'un fichier du torrent, d'après son nom ou, pour des images et des pistes, d'après son dossier."""
    p = nom.split("/")
    if p[-1].rsplit(".", 1)[-1].lower() in EXT_IMAGE + EXT_AUDIO:
        return next((n for d in p[-2::-1] if (n := numero_fichier(d, serie)) is not None), None) if len(p) > 1 else None
    return numero_fichier(p[-1], serie)


def _en_chapitres(fichiers, dernier):
    """Des dossiers de chapitres dans un lot de tomes : plus nombreux que les tomes, et qui le disent."""
    l = [float(m[1]) for f in fichiers if (m := RE_CHAP.search(f["nom"].rsplit("/", 1)[0] if "/" in f["nom"] else f["nom"]))]
    return len(l) > 0.6 * len(fichiers) and max(l) > dernier


def _unique(d):
    """Une histoire complète en un seul volume : son nom n'a pas besoin de numéro."""
    return d["oeuvre"]["est_serie"] and d["connu"] <= 1 and len(d["tomes"]) <= 1 and set(d["voulus"]) == {1}


async def choisir(d, v, reste, connu, ouvert):
    """Ouvre le torrent et dit ce que l'on y prendrait : (la version, les tomes, les fichiers ou None pour tous, le tome s'il n'y en a qu'un). None s'il n'y a rien pour cette demande."""
    o = d["oeuvre"]
    vv = await indexeurs.recuperer(v["id"])
    c, fichiers, seul = vv["contenu"], None, None
    prevus = couvre(v, reste, connu, ouvert, next(iter(reste), None) if len(reste) == 1 else None) if o["est_serie"] else {None}
    if not prevus and c["fichiers"] is None:
        return None  # rien ne dit ce qu'elle contient
    if c["fichiers"] is not None:
        voulus = (EXT_AUDIO if o["genre"] == "audio" else EXT_BD + EXT_IMAGE + ("pdf", "epub") if o["genre"] in DESSINES else EXT_LIVRE + ("cbz", "cbr", "zip", "rar"))
        utiles = [f for f in c["fichiers"] if not f["bourrage"] and f["nom"].rsplit(".", 1)[-1].lower() in voulus + ("zip", "rar", "7z")]
        tous, utiles, hors = len(utiles), [f for f in utiles if utile(f["nom"])], {}
        if not utiles or o["genre"] in DESSINES and not par_chapitres(v) and est_roman({**v, "formats": sorted({f["nom"].rsplit(".", 1)[-1].lower() for f in utiles}), "tomes": [1, len(utiles)]}, sum(f.get("taille") or 0 for f in utiles), o["genre"], v.get("titre") or ""):
            return None  # rien à lire, ou le roman du même nom : ses fichiers le disent mieux que son titre
        if o["est_serie"]:
            nums = {f["index"]: _numero_chemin(f["nom"], o["serie"]) for f in utiles}
            if o["genre"] != "webtoon" and v["tomes"] and not _en_chapitres(utiles, v["tomes"][1]):
                nums = {f["index"]: None if est_chapitre(f["nom"].rsplit("/", 1)[-1]) else nums[f["index"]] for f in utiles}  # « v01, 009-090 » : le fichier 009 est le chapitre 9, pas le tome 9
            hors = lots.etrangers({f["index"]: f["nom"] for f in utiles}, nums, o)
            if 1 in reste and not prevus and v["tome"] == "inconnu" and set(nums.values()) == {None} and len({f["nom"].rsplit(".", 1)[0] for f in utiles}) == 1 and (o["genre"] == "livre" or _unique(d)):
                prevus = {1}  # un seul livre, sans numéro : d'un texte en deux tomes, ou d'un récit complet, c'est le premier. Son contenu le confirmera
            if not hors and len(set(nums.values())) == 1 and len(prevus) == 1:  # un seul livre : le titre de la version fait foi
                nums = {k: next(iter(prevus)) for k in nums}
            nums.update(dict.fromkeys(hors))
            if o["genre"] != "audio" and not par_chapitres(v):
                nums = au_titre({f["index"]: (f["nom"].rsplit("/", 1)[-1].rsplit(".", 1)[0], nums[f["index"]]) for f in utiles}, d["tomes"], o["serie"], o["auteurs"])  # ce lot compte-t-il ses tomes comme le catalogue ?
            utiles = [f for f in utiles if f["index"] not in hors or nums[f["index"]] is not None]  # le reste est d'autres séries
            if not utiles:
                return None
            nums = {f["index"]: nums[f["index"]] for f in utiles}
            for k in en_trop([(f["index"], f["nom"], nums[f["index"]]) for f in utiles], regles.pour(o["genre"])["formats"][groupe(o["genre"])]) if o["genre"] != "audio" else ():
                nums[k] = None  # le même tome dans un format moins bon : inutile de le télécharger
            pris = {k: n for k, n in nums.items() if (n is not None and n > connu if ouvert else n in reste)}
            if v["tomes"] and v["tomes"][1] > v["tomes"][0] and _en_chapitres(utiles, v["tomes"][1]):
                pris = nums  # « Tome 1 à Tome 13 », et dedans « Chapitre 1 » à « Chapitre 126 » : le nom dit les tomes, les chapitres les composent
            elif par_chapitres(v) and not ouvert and not (o["genre"] == "webtoon" and not d["tomes"]):
                pris = nums  # tous les chapitres : ce sont eux qui font les volumes
            elif not pris and ouvert and all(n is None for n in nums.values()):
                pris, prevus = nums, {None}
            elif not pris:
                return None
            else:
                prevus = set(pris.values())
            fichiers = sorted(pris) if len(pris) < tous else None
            seul = next(iter(prevus)) if len(prevus) == 1 and not par_chapitres(v) else None
        elif len(utiles) > 1 and o["genre"] != "audio":
            bons = [f for f in utiles if est_ce_livre(o, f["nom"])]
            if not bons and len({f["nom"].rsplit(".", 1)[0] for f in utiles}) > 1:
                return None  # un gros lot où le livre voulu n'apparaît pas
            fichiers = sorted(f["index"] for f in bons) if bons and len(bons) < len(utiles) else None
    return vv, prevus, fichiers, seul


def _relayer(i, fait):
    """Un téléchargement raté n'a plus rien à te demander quand une autre version arrive à sa place. `fait` : ce que l'on en attendait est-il là ou en route ?"""
    for l in base.sql("SELECT id, attendus FROM telechargements WHERE demande=? AND etat='erreur' AND id NOT IN (SELECT telechargement FROM depots)", i):
        if fait(json.loads(l["attendus"])):
            base.executer("DELETE FROM telechargements WHERE id=?", l["id"])


async def prendre(d, v, reste, connu, ouvert, remplace=None):
    """N'en garde que les tomes voulus et l'envoie à qBittorrent. Rend les tomes attendus."""
    if not (x := await choisir(d, v, reste, connu, ouvert)):
        return set()
    (vv, prevus, fichiers, seul), o = x, d["oeuvre"]
    c = vv["contenu"]
    if not base.sql("SELECT 1 FROM demandes WHERE id=?", d["id"]):
        return set()  # retirée pendant qu'on cherchait
    await suivi.lancer(c, fichiers, d["priorite"])
    _relayer(d["id"], lambda attendus: set(attendus) <= prevus)
    suivi.ajouter(c["hash"], o, d["tomes"], seul, {**vv, "sur": v.get("sur")}, fichiers, demande=d["id"], attendus=sorted(prevus, key=lambda n: n or 0), signature=signature(v),
                  remplace={"" if n is None else f"{n:g}": f for n, f in (remplace or {}).items() if n in prevus})
    return prevus


# ---------- traitement ----------
def en_route(i):
    """Les tomes en train d'arriver."""
    r = set()
    for l in base.sql("SELECT attendus FROM telechargements WHERE demande=? AND etat IN ('telechargement','preparation')", i):
        r |= set(json.loads(l["attendus"]))
    return r


def _sort_le(date):
    return f"Sort le {time.strftime('%d/%m/%Y', time.strptime(date, '%Y-%m-%d'))}"


def _suite_txt(l):
    """[1,2,3,7] donne « T1 à T3, T7 »."""
    l, r = sorted(n for n in l if n is not None), []
    for n in l:
        if r and isinstance(n, int) and n == r[-1][1] + 1:
            r[-1][1] = n
        else:
            r.append([n, n])
    t = [f"T{a:g}" if a == b else f"T{a:g} à T{b:g}" for a, b in r]
    return ", ".join(t[:4]) + (f" et {len(t) - 4} autres" if len(t) > 5 else "".join(f", {x}" for x in t[4:]))


def _pas_la_notre(o, tomes):
    """Cette liste de tomes est-elle celle d'une autre édition que la nôtre ? L'épaisseur des volumes rangés le dit."""
    m = bibliotheque.epaisseurs(o)
    return bool(m["pages"]) and sources._autre_edition({t["numero"]: t for t in tomes}, m)


def autre_edition(i, o, tomes):
    """Ce qui vient d'arriver pour cette demande est une autre édition, avec ses propres numéros : elle suit sa liste, et les tomes 7 à 9 de l'ancienne ne manquent plus."""
    if (d := lire(i) if i else None) and d["oeuvre"]["est_serie"]:
        fin = max(t["numero"] for t in tomes)
        maj(i, oeuvre=o, tomes=tomes, connu=fin, voulus=[n for n in d["voulus"] if n is None or n <= fin])


def douter():
    """« Neon Genesis Evangelion » passait pour complet avec sept volumes : sa liste était celle de l'édition double, et l'on a la simple, qui en compte quatorze.
    Une série dont les volumes n'ont pas l'épaisseur annoncée relit sa liste, même terminée."""
    n = 0
    for d in toutes():
        o = d["oeuvre"]
        if o["est_serie"] and o["genre"] in DESSINES and d["pret"] and d["tomes"] and not o.get("mienne") and _pas_la_notre(o, d["tomes"]):
            maj(d["id"], fiche=0, prochain=min(d["prochain"] or math.inf, time.time() + 1 + 30 * n))
            n += 1
    return n


def _dire_a_la_biblio(o, tomes):
    """La bibliothèque garde sa liste de chaque série une semaine : « il en manque 3 » restait écrit sous une série que la demande, relue, savait complète."""
    sortis = [t["numero"] for t in tomes if (t["date"] or "") <= time.strftime("%Y-%m-%d")]
    for c in {f"complet {avoir.famille(o['genre'])} {cle_serie(n)}" for n in avoir.noms_de(o)}:
        if sortis and (v := base.cache_lire(c)) and v["tomes"] != sortis and not homonymes(o, v["oeuvre"]):
            base.cache_ecrire(c, {**v, "tomes": sortis}, 7 * JOUR)


async def _preparer(d):
    """Première lecture de la fiche, puis de temps en temps : la liste des tomes grandit."""
    o, t = d["oeuvre"], time.time()
    muette = _muette(d)
    # suivie, ou sans liste de tomes : elle se relit chaque jour. Pas encore complète : chaque semaine, un tome a pu sortir, un catalogue se corriger
    delai = min(JOUR, attente("serie", d)) * 0.8 if d["suivre"] or muette else 7 * JOUR if d["voulus"] else None
    if not o["est_serie"] or o["genre"] == "audio" or d["pret"] and d["fiche"] and (delai is None or t - d["fiche"] < delai):
        if not d["pret"]:
            maj(d["id"], pret=True)
        return
    neuf, tomes = await sources.fiche(o, frais=d["pret"])
    if not (d := lire(d["id"])):  # des tomes ont pu être ajoutés pendant la lecture
        return
    if neuf.pop("rendue", None):  # elle portait le nom d'une autre, et cherchait ses tomes : tout est à relire
        d = {**d, "pret": 0, "tomes": [], "connu": 0, "voulus": [] if d["choix"] == "tout" else d["voulus"]}
    etrangers = set(neuf.pop("etrangers", ()))  # reconnus comme ceux d'une autre œuvre : leur absence n'est pas une panne
    moins, corrige = d["pret"] and len(tomes) < len(d["tomes"]), not neuf.get("panne") and bool(tomes) and tomes[-1]["numero"] >= max((x["numero"] for x in d["tomes"] if x["numero"] not in etrangers), default=0)
    juste = bool(neuf.get("mienne")) or moins and bool(tomes) and (neuf.get("coupee") or await asyncio.to_thread(lambda: _pas_la_notre(neuf, d["tomes"]) and not _pas_la_notre(neuf, tomes)))
    if moins and not juste and not corrige:
        neuf, tomes = o, d["tomes"]  # un catalogue en panne ne doit pas effacer ce qu'on savait
    nums = [x["numero"] for x in tomes]
    a = await asyncio.to_thread(acquis, neuf, True, tomes)
    k = {"oeuvre": neuf, "tomes": tomes, "fiche": t, "pret": True, "connu": max([0 if d["connu"] in etrangers else d["connu"], *nums])}
    if not d["pret"]:
        if d["choix"] == "tout":
            k["voulus"] = a_prendre(neuf, a, nums, d["voulus"]) if nums or d["voulus"] else []
        elif d["choix"] == "futurs":
            k["voulus"] = []
        if not nums:  # catalogue muet (souvent un webtoon) : on part de ce que tu as déjà
            k["connu"] = max(a, default=0)
    elif muette and nums:  # la liste arrive enfin : on la lit comme au premier jour
        k["voulus"] = a_prendre(neuf, a, nums, d["voulus"])
    else:
        k["voulus"] = sorted({*d["voulus"], *(n for n in nums if n > d["connu"] and n not in a and (d["suivre"] or d["choix"] == "tout"))}, key=lambda n: (n is None, n or 0))
    if juste and "voulus" in k:  # la série est rangée en édition double : les tomes 18 à 32 de l'édition simple ne manquent pas
        m, fin = neuf.get("mienne") or 0, max([*nums, *(n for n in a if n is not None)], default=0)
        k["voulus"], k["connu"] = [n for n in k["voulus"] if n is None or n <= (fin if fin >= int(m) - 1 else math.ceil(m))], fin
    elif d["pret"] and corrige and d["choix"] == "tout" and len(reste := [n for n in k.get("voulus", ()) if n is None or n in nums]) < len(k.get("voulus", ())):
        k["voulus"], k["connu"] = reste, max([*nums, *(n for n in a if n is not None)])  # le 4,5 d'un roman, les tomes 18 et 19 d'une autre série : la liste corrigée ne les connaît plus
    maj(d["id"], **k)
    if moins and (juste or corrige):
        _dire_a_la_biblio(neuf, tomes)
    rassembler()  # ses tomes ont maintenant un titre


async def traiter(i):
    """Un passage. Et un second aussitôt, quand un site interrogé de nouveau avant de conclure « introuvable » a retrouvé la mémoire."""
    with indexeurs.passage() as posees:
        if await _traiter(i, posees):
            await _traiter(i)


async def _traiter(i, posees=None):
    """`posees` : les questions de ce passage, à vérifier avant de conclure. Rend vrai quand il faut recommencer avec de meilleures réponses."""
    d, avant = lire(i), _touches.get(i)
    if not d or _rejoindre(d, True):
        return
    await _preparer(d)
    if not (d := lire(i)):
        return
    await asyncio.to_thread(_alleger, d)
    if not (d := lire(i)):
        return
    o, t = regles.voulue(d["oeuvre"]), time.time()
    c = regles.pour(o["genre"])
    if d["langue"]:
        c = {**c, "langue": d["langue"]}
    refusee = _refusees(d)

    admises = {p.get("signature") for p in d["propose"] if p.get("ok")} - {None}
    # un site s'est tu la dernière fois : lui seul est interrogé, tant que l'heure de tout reprendre n'est pas venue
    seuls = {"seuls": set(d["muets"]["sites"])} if d["muets"].get("sites") and d["prochain"] and t < d["muets"].get("entier", 0) else {}
    muets = {}

    async def versions(*a, **k):
        l, pannes = await _versions(*a, **seuls, **k)
        muets.update(pannes if isinstance(pannes, dict) else {x: x for x in pannes})
        for v in l if _unique(d) and o["genre"] != "audio" else ():
            if v["correspond"] and v["tome"] == "inconnu" and not v["tomes"] and not v["chapitres"]:
                v.update(tomes=[1, 1], tome="seul")
        return [{**v, "correspond": True, "note": max(v["note"], 80), "sur": True} if signature(v) in admises else v for v in l if not refusee(v)]
    remplacements = [p for p in d["propose"] if p.get("mieux")]  # une autre question, traitée à part
    force = bool(d["propose"] and d["propose"][0].get("ok")) and not remplacements
    sorties, loin = _sorties({**d, "oeuvre": o}), _sorties({**d, "oeuvre": o}, AVANCE)
    route = en_route(i)
    # « ouvert » : aucune liste de tomes connue, on prend ce qui dépasse ce que l'on a.
    ouvert = o["est_serie"] and o["genre"] != "audio" and not d["tomes"] and not d["voulus"] and (d["suivre"] or d["choix"] == "tout" and not avoir.reperer(o))
    if ouvert and d["choix"] == "futurs" and not d["essais"] and not d["connu"]:
        l = await versions(o)
        maj(i, connu=max((max(_etendue(v)) for v in l if v["correspond"] and _etendue(v)), default=0), essais=1, prochain=t + attente("serie", d), message="")
        return
    reste = {n for n in d["voulus"] if n not in route and n not in loin}
    if not d["voulus"] and not d["suivre"] and not ouvert or ouvert and route:
        maj(i, prochain=t + attente("serie", d) if route or d["suivre"] else None, message="")
        return
    if not reste and not ouvert and not d["suivre"]:
        avenir = min((loin[n] for n in d["voulus"] if n in loin), default=None)
        maj(i, prochain=max(t + H, _quand(avenir, AVANCE)) if avenir and not route else t + attente("absent", d) if route else None, message=_sort_le(avenir) if avenir and not route else "")
        return

    tomes = {x["numero"]: x for x in d["tomes"]}
    pris, propose, vus, connu = set(), [], set(d["vus"]), d["connu"]
    agir, proposes = c["auto"] or force, set()

    async def tenter(l, cible, unique, c, agir):
        """Prend la meilleure version tant qu'elle apporte quelque chose."""
        nonlocal connu
        cible = set(cible)
        while (cible or ouvert) and len(pris) < 400 and len(propose) + prises[0] < MAX_PRISES:
            choix = next((v for v in classer([v for v in l if acceptable(v, c, vus, len(couvre(v, cible, connu, ouvert, unique)))], cible, connu, ouvert, unique, c["lots"])), None) if o["est_serie"] and o["genre"] != "audio" \
                else max((v for v in l if acceptable(v, c, vus) and note(v, c) >= 60), key=devant, default=None)
            if not choix:
                return cible
            vus.add(signature(choix))
            if not agir:
                eu = couvre(choix, cible, connu, ouvert, unique) if o["est_serie"] else {None}
                proposes.add(signature(choix))
                propose.append({"signature": signature(choix), "titre": choix["titre"], "langue": choix["langue"], "direct": bool(choix.get("direct")), "indexeur": choix["indexeur"], "taille": choix["taille"], "sources": choix["sources"], "tomes": sorted(n for n in eu if n is not None)})
            else:
                try:
                    eu = await prendre(d, choix, cible, connu, ouvert)
                except indexeurs.Erreur as e:
                    journal.info("version écartée (%s) : %s", e, choix["titre"])
                    continue
                if not eu:
                    continue
                prises[0] += 1
            pris.update(eu)
            if ouvert or not o["est_serie"]:
                if ouvert and agir:  # proposer n'est pas avoir : après un non, tout reste à trouver
                    connu = max([connu, *(n for n in eu if n is not None)]) if eu != {None} else max([connu, 1, *_etendue(choix)])
                return set()
            cible -= eu
        return cible

    async def regarder(l, cible, c, agir):
        """Des versions au nom de la série qui ne disent pas ce qu'elles contiennent : la liste de leurs fichiers le dit, et on n'y prend que les tomes voulus."""
        for v in sorted((v for v in l if v["correspond"] and v["tome"] == "inconnu" and not v["tomes"] and not v["chapitres"] and not v.get("direct") and acceptable(v, c, vus)), key=devant, reverse=True)[:3]:
            if not cible or prises[0] >= MAX_PRISES:
                break
            vus.add(signature(v))
            try:
                eu = await prendre(d, v, cible, connu, False) if agir else (await choisir(d, v, cible, connu, False) or (None, set()))[1]
            except indexeurs.Erreur as e:
                journal.info("version écartée (%s) : %s", e, v["titre"])
                continue
            if eu and not agir:
                proposes.add(signature(v))
                propose.append({**_dite(v), "tomes": sorted(n for n in eu if n is not None)})
            elif eu:
                prises[0] += 1
            if eu:
                pris.update(eu)
                cible = cible - eu
        return cible

    async def certain():
        """Avant de proposer autre chose ou de dire « introuvable » : les sites qui n'ont rien rendu ont-ils bien entendu la question ?"""
        nonlocal posees
        if posees is None or pris or propose:
            return True
        l, posees = list(posees), None
        du_neuf, sourds = await indexeurs.verifier(l)
        muets.update(sourds)
        return not du_neuf

    prises = [0]
    l = await versions(o)
    if d["suivre"] and not ouvert and o["est_serie"] and d["tomes"]:
        # Les trackers ont parfois un tome avant les catalogues.
        a = await asyncio.to_thread(acquis, o, True)
        vu = {n for v in l if acceptable(v, {**c, "langue": regles.langue_de(o)}, set()) and v["tomes"] and v["langue"] == regles.langue_de(o) for n in _etendue(v) if isinstance(n, int) and connu < n <= connu + 3 and n not in a}
        if vu:
            reste |= vu
            connu = max(vu)
            maj(i, voulus=sorted({*d["voulus"], *vu}, key=lambda n: (n is None, n or 0)), connu=connu)
            d = lire(i)
    toute, autre, seules = l, None, []
    for langue, repli, prendre_seul in passes(c["langue"], o, agir, force):
        if not reste and not (ouvert and not pris):
            break
        if repli and not await certain():
            return True
        if repli and not pris and not propose and (autre := _proches(d, toute, reste, vus, c)):
            break  # une autre édition en français passe avant l'anglais
        cl = {**c, "langue": langue, "repli": repli}
        un_par_un = c["lots"] == "seuls" and o["est_serie"] and not ouvert  # les intégrales passent après les tomes séparés
        reste = await tenter([v for v in toute if not un_par_un or len(_etendue(v)) == 1], reste, None, cl, prendre_seul)
        if o["est_serie"] and not ouvert:
            for n in sorted(reste)[:MAX_PRISES]:  # tome par tome pour ce qui manque encore
                if len(propose) + prises[0] >= MAX_PRISES:
                    break
                if n not in reste:
                    continue  # un lot trouvé au tome précédent l'apporte déjà
                x = tomes.get(n) or {}
                l = await versions(o, n, sous_titre=x.get("titre") or "")
                if o["genre"] == "livre" and parlants(x.get("titre")) and not any(acceptable(v, cl, vus) and v["tome"] == "exact" for v in l):
                    l2 = await versions({**o, "est_serie": False, "serie": None, "titre": x["titre"]}, None, tome_livre=n, serie_livre=o["serie"])
                    l += [{**v, "tomes": [n, n]} for v in l2 if v["correspond"]]
                seules += [{**v, "pour_tome": n} for v in l]
                reste = await tenter(l if not un_par_un else [v for v in l if len(_etendue(v)) < 2 and not v["integrale"]], reste, n, cl, prendre_seul)
        if un_par_un and reste:
            reste = await tenter(toute, reste, None, cl, prendre_seul)
        if reste and o["est_serie"] and not ouvert and o["genre"] != "audio":
            reste = await regarder(toute, reste, cl, prendre_seul)

    if (reste or ouvert) and not await certain():
        return True
    if not pris and not propose and (reste or ouvert) and (autre := autre or _proches(d, toute, reste, vus, c)):
        propose += autre
        proposes |= {p["signature"] for p in autre}
    if not pris and not propose and reste and not muets and (autre := await _en_audio(d, c)):
        propose.append(autre)
        proposes.add(autre["signature"])
    k = {"vus": sorted(vus - proposes)[-300:] if agir else d["vus"], "propose": propose or remplacements, "connu": connu}
    if ouvert and prises[0] and not d["suivre"]:
        k["choix"] = "liste"  # la série voulue est en route, il n'y a plus rien à guetter. Une version seulement proposée ne compte pas : elle peut être refusée
    essais = 0 if pris else d["essais"] + (not seuls)
    k["muets"], k["faible"] = {}, _peu_partagees([*toute, *seules], d, reste, connu, ouvert, c) if (reste or ouvert and not pris) and not propose else []
    if seuls and (reste or ouvert) and not pris and not propose:  # ce que les autres sites avaient de peu partagé y est toujours
        la = {p["signature"] for p in k["faible"]}
        k["faible"] = [*k["faible"], *(p for p in d["faible"] if p["signature"] not in la and (not p.get("tomes") or reste & set(p["tomes"])))][:6]
    if essais and essais % 5 == 0 and not seuls:
        k["vus"] = []  # après cinq recherches vaines, les versions écartées ont droit à une nouvelle chance
    normal = d["muets"]["entier"] if seuls else t + attente("vieux" if t - d["cree"] > 30 * JOUR else "absent", d)
    if muets and (reste or ouvert) and not pris and not propose:  # un site n'a pas entendu la question : dire « introuvable » serait faux
        noms, n = list(dict.fromkeys(muets.values())), d["muets"].get("fois", 0) if seuls else 0
        delai = min(attente("panne", d) * 2 ** n, max(attente("panne", d), normal - t))  # de moins en moins souvent tant qu'il se tait
        msg, prochain = f"Rien trouvé, mais {' et '.join(noms[:2])} {'ne répond' if len(noms) == 1 else 'ne répondent'} pas : nouvel essai dans {duree_txt(delai)}", t + delai
        k["muets"] = {"sites": sorted(muets), "fois": n + 1, "entier": max(normal, prochain + 1)}
    elif propose:
        msg, prochain = "", t + attente("absent", d)
    elif reste and prises[0] >= MAX_PRISES:
        msg, prochain = "", t + 120
    elif reste:
        fr = f" en {PARLEES[d['langue']]}" if d["langue"] in PARLEES else ""
        dehors = reste - set(sorties)  # ce qui est déjà en librairie, et qu'on devrait donc trouver
        msg = _sort_le(min(sorties[n] for n in reste)) if not dehors else f"Pas encore trouvé{fr}" if None in reste or not o["est_serie"] else f"Pas encore trouvé{fr} : {_suite_txt(dehors)}"
        prochain = t + 300 if pris else normal if dehors else max(t + H, min(normal, _quand(min(sorties[n] for n in reste))))
    else:
        msg, prochain = "", t + attente("serie", d) if d["suivre"] or pris else (normal if ouvert and not connu else None)
        if ouvert and not pris and not connu:
            msg = "Pas encore trouvé"
    if reste and not propose and o["genre"] in ("manga", "webtoon"):  # introuvable : on dira au moins où la lire chez l'éditeur
        with contextlib.suppress(Exception):
            await sources.liens(o["id"])
    if _touches.get(i) != avant:  # tu as répondu pendant la recherche : ta réponse compte, et on repasse tout de suite avec elle
        if not (f := lire(i)):
            return
        non = _refusees(f)
        k["propose"] = [p for p in k["propose"] if not non(p) and not (f["langue"] in PARLEES and p.get("langue") in PARLEES and p["langue"] != f["langue"] and not p.get("mieux"))]
        essais, prochain = 0, 0
    maj(i, essais=essais, message=msg, prochain=prochain, **k)
    _raconter(o, d, [*toute, *seules], c, prises[0], k["propose"], reste, msg or ("à toi de choisir" if k["propose"] else ""), prochain)


def _raconter(o, d, l, c, prises, proposees, reste, dit, prochain):
    """Pour le journal : combien de versions ont été vues, et ce qui a fait écarter les autres."""
    vues = {signature(v): v for v in l}
    raisons = collections.Counter(pourquoi_pas(v, c, set(d["vus"])) or "convenait" for v in vues.values())
    carnet.noter("demande", f"{o['serie'] or o['titre']} : {f'{prises} en route' if prises else f'{len(proposees)} à choisir' if proposees else 'rien de pris'}", demande=d["id"], genre=o["genre"], vues=len(vues), raisons=dict(raisons.most_common(8)),
                 manque=sorted(n for n in reste if n is not None)[:12], dit=dit, essai=d["essais"] + 1, prochain=f"dans {round((prochain - time.time()) / 3600, 1):g} h" if prochain else None)


# ---------- remplacer par mieux ----------
def _ailleurs(f, o, voulu):
    """Ce livre rangé est-il dans une langue que l'on ne voulait pas ?"""
    if voulu["langue"] in PARLEES:
        return (code_langue(f["langue"]) or "") not in ("", regles.mieux_en(o, voulu))
    regle = regles.langues(regles.pour(o["genre"])["langue"])
    return (code_langue(f["langue"]) or "") not in ("", regles.langue_de(o), *regle[:1])


def gagne(v, f, o, voulu, c, ancien=""):
    """Ce que cette version apporte de mieux que le livre rangé `f`, ou None. `ancien` : le titre de la version qui l'avait donné."""
    ordre = c["formats"][groupe(o["genre"])]
    mal = voulu["langue"] and _ailleurs(f, o, voulu)
    veut = regles.mieux_en(o, voulu) if mal else code_langue(f["langue"]) or regles.langue_de(o) if voulu["langue"] in PARLEES else regles.langue_de(o)
    if not dans(v, veut):
        return None  # rien ne remplace un livre par une version étrangère
    la = f["format"]
    avant, apres = rang_format([la], ordre), rang_format(v["formats"], ordre)
    if la in ("cbz", "cbr"):
        avant = 0  # Tomarr en fait la même chose
    if avant is not None and apres is not None and apres > avant and not (la in ("cbz", "cbr") and set(v["formats"]) & {"cbz", "cbr", "cb7"}):
        return None  # ni par un format moins bon
    if f.get("id") in base.lire("abimes", []):
        return "en bon état"
    if mal:
        return f"en {PARLEES[veut]}"
    if voulu["format"] and apres is not None and (avant is None or apres < avant):
        return f"en {ordre[apres].upper()} au lieu de {la.upper()}"
    if voulu["mots"] and ancien and v.get("aimes") and not contient(ancien, c["preferer"]):
        return f"avec « {v['aimes'][0]} »"
    return None


def _origines(i):
    """numéro -> le titre de la version que Tomarr avait prise."""
    r = {}
    for l in base.sql("SELECT version, detail FROM telechargements WHERE demande=? AND detail<>'[]' ORDER BY id", i):
        r.update({x.get("numero"): json.loads(l["version"])["titre"] for x in json.loads(l["detail"])})
    return r


async def ameliorer(i):
    """Cherche mieux que ce qui est déjà rangé : en français plutôt qu'en anglais, dans un meilleur format, ou de l'équipe que tu préfères."""
    d, voulu, avant = lire(i), regles.ameliorer(), _touches.get(i)
    o, force = regles.voulue(d["oeuvre"]), bool(d["propose"] and d["propose"][0].get("ok"))
    if d["langue"] in PARLEES:  # « l'anglais me suffit »
        o = {**o, "langue": d["langue"], "voulue": d["langue"]}
    c = regles.pour(o["genre"])
    k = {"mieux": time.time() + attente("mieux", d)}
    la = await asyncio.to_thread(bibliotheque.exemplaires, o)
    ordre, origines = c["formats"][groupe(o["genre"])], _origines(i)
    pire = {n: f for n, f in la.items() if voulu["langue"] and _ailleurs(f, o, voulu)
            or voulu["format"] and f["format"] not in ("cbz", "cbr") and rang_format([f["format"]], ordre) != 0
            or voulu["mots"] and origines.get(n) and not contient(origines[n], c["preferer"])
            or f.get("id") in base.lire("abimes", [])}
    pire = {n: f for n, f in pire.items() if f"mieux|{n}" not in d["refus"]}  # tu as dit que tu gardais le tien
    if not pire or o["genre"] == "audio":
        return maj(i, propose=[] if force else d["propose"], **k)
    if en_route(i) or d["propose"] and not force:
        return maj(i, mieux=time.time() + JOUR)
    vus, pris, propose, reste, refusee = set(d["vus_mieux"]), [], [], set(pire), _refusees(d)
    if voulu["langue"] in PARLEES and (veut := regles.mieux_en(o, voulu)) != regles.langue_de(o) and any(_ailleurs(f, o, voulu) for f in pire.values()):
        o = {**o, "langue": veut, "voulue": veut}  # tout ce qui choisit une version doit le savoir
    cl = {**c, "langue": regles.langue_de(o)}

    async def essayer(l, unique=None):
        for v in sorted((v for v in l if not refusee(v)), key=devant, reverse=True):
            if not reste or len(pris) + len(propose) >= MAX_PRISES:
                return
            eus = couvre(v, reste, 0, False, unique) if o["est_serie"] else {None}
            mieux = {n: r for n in eus if (r := gagne(v, pire[n], o, voulu, c, origines.get(n, "")))}
            if not mieux or not acceptable(v, cl, vus, len(eus)):
                continue
            vus.add(signature(v))
            if voulu["auto"] or force:
                try:
                    if not await prendre(d, v, set(mieux), 0, False, {n: pire[n]["id"] for n in mieux}):
                        continue
                except indexeurs.Erreur:
                    continue
                pris.append(signature(v))
            else:
                propose.append({"mieux": True, "signature": signature(v), "raison": next(iter(mieux.values())), "titre": v["titre"], "langue": v["langue"], "direct": bool(v.get("direct")), "indexeur": v["indexeur"],
                                "taille": v["taille"], "sources": v["sources"], "tomes": sorted(n for n in mieux if n is not None)})
            reste.difference_update(mieux)
    await essayer((await _versions(o))[0])
    if o["est_serie"]:
        for n in sorted(reste)[:4]:
            await essayer((await _versions(o, n))[0], n)
    if _touches.get(i) != avant:  # une réponse est arrivée pendant la recherche : on repassera avec elle
        propose, k = [], {"mieux": time.time() + H}
    maj(i, propose=propose, vus_mieux=[*d["vus_mieux"], *pris][-300:], **k)


def depose(o, numeros):
    """Appelé quand des fichiers arrivent dans le bookdrop : la demande n'a plus à les chercher."""
    c = cles(o)
    for d in toutes():
        if c & cles(d["oeuvre"]) and not homonymes(o, d["oeuvre"]):
            un = not d["oeuvre"]["est_serie"] or d["oeuvre"]["genre"] == "audio"
            k = {"voulus": [] if un else [n for n in d["voulus"] if n not in numeros]}
            if not un and not d["tomes"]:
                k["connu"] = max([d["connu"], *(n for n in numeros if n is not None)])
            maj(d["id"], **k)
            _relayer(d["id"], lambda attendus: not set(attendus) & set(k["voulus"]))


def echec(i, attendus=()):
    """Un téléchargement n'a pas donné ce qu'on attendait : on cherche une autre version sans tarder."""
    d = lire(i) if i else None
    if d:
        k = {}
        if d["oeuvre"]["est_serie"] and not d["tomes"] and not d["voulus"]:
            k = {"choix": "tout", "connu": min([n for n in attendus if n is not None], default=1) - 1}
        maj(i, prochain=time.time() + 30, muets={}, **k)
        _reveil.set()


# ---------- auteurs ----------
def auteurs():
    return [{**dict(l), "nouveautes": json.loads(l["nouveautes"]), "connus": None, "par": json.loads(l["par"])} for l in base.sql("SELECT * FROM auteurs ORDER BY nom")]


def suivre_auteur(nom, fam, ref=None, par=()):
    c = " ".join(sorted(mots(nom, True)))
    for l in base.sql("SELECT id, nom, famille, par FROM auteurs"):
        if " ".join(sorted(mots(l["nom"], True))) == c and l["famille"] == fam:
            base.executer("UPDATE auteurs SET par=? WHERE id=?", json.dumps(reunir(json.loads(l["par"]), par)), l["id"])
            return l["id"]
    i = base.executer("INSERT INTO auteurs(cree,nom,famille,ref,par) VALUES(?,?,?,?,?)", time.time(), nom.strip()[:120], fam, str(ref) if ref else None, json.dumps(list(par)))
    _reveil.set()
    return i


def _cle_auteur(o):
    return f"{cle_serie(o['serie'] or '')}|{o['numero'] if o['numero'] is not None else ''}|{cle_serie(o['titre'])}"


async def traiter_auteur(a):
    ref, l = await fiches_auteurs.oeuvres(a["nom"], a["famille"], a["ref"])
    if a["famille"] == "dessin" and not l:
        ref, l = await fiches_auteurs.oeuvres(a["nom"], "livre")
    connus, news = set(json.loads(a["connus"])), json.loads(a["nouveautes"])
    if a["pret"]:
        seuil = time.strftime("%Y-%m-%d", time.localtime(a["cree"] - 60 * JOUR))
        for o in l:
            recent = (o["date"] or "") >= seuil if o["date"] else (o["annee"] or 0) >= int(seuil[:4])
            if _cle_auteur(o) in connus or not recent:
                continue  # une réédition d'un vieux livre n'est pas une nouveauté
            creer(o, "tout" if o["est_serie"] else "liste", suivre=o["est_serie"], par=json.loads(a["par"]))
            news.insert(0, {"titre": o["titre"], "image": o["image"], "date": o["date"], "quand": time.time()})
    base.executer("UPDATE auteurs SET ref=?, connus=?, pret=1, prochain=?, nouveautes=?, message=? WHERE id=?", str(ref) if ref else a["ref"],
                  json.dumps(sorted(connus | {_cle_auteur(o) for o in l}), ensure_ascii=False), time.time() + attente("auteur"), json.dumps(news[:12], ensure_ascii=False),
                  "" if l or connus else "Aucun livre trouvé à ce nom", a["id"])


# ---------- boucle ----------
def _peut_ameliorer():
    """Il faut connaître chaque livre rangé, donc être relié à Grimmory."""
    r = regles.ameliorer()
    return bool(r["langue"] or r["format"] or r["mots"] or base.lire("abimes", [])) and bool(bibliotheque._etat.get("exact"))


def en_file(presse=False):
    """Les demandes dont c'est l'heure, dans l'ordre où Tomarr les prendra. `presse` : seulement celles que quelqu'un vient de faire ou de relancer."""
    return [l["id"] for l in base.sql("SELECT id FROM demandes WHERE prochain IS NOT NULL AND prochain<=? ORDER BY priorite DESC, prochain, id", 0 if presse else time.time()) if l["id"] not in _occupes]


async def tour(aide=False, presse=False):
    """Traite une demande ou un auteur en retard. Rend True s'il y avait quelque chose à faire. `aide` : seulement les demandes qui attendent. `presse` : seulement celles que quelqu'un vient de faire."""
    t = time.time()
    l = [{"id": i} for i in en_file(presse)[:1]]
    if aide and not presse and not l:
        return False
    mieux = [] if l or not _peut_ameliorer() else [x for x in base.sql("SELECT id, mieux FROM demandes WHERE pret=1 AND mieux<=? ORDER BY priorite DESC, mieux, id LIMIT ?", 0 if presse else t, PLACES + 2) if x["id"] not in _occupes]
    if l or mieux:
        i = (l or mieux)[0]["id"]
        attendue = presse or (i in en_file(True) if l else not mieux[0]["mieux"])  # quelqu'un vient de la faire, ou de répondre : ses questions passent devant les recherches de fond
        if not base.lire("indexeurs") or not base.lire("qbit").get("url"):
            maj(i, **({"prochain": t + 600, "message": "Relie d'abord tes sources et qBittorrent"} if l else {"mieux": t + H}))
            return True
        _occupes.add(i)
        indexeurs.fond.set(not attendue)
        try:
            await (traiter if l else ameliorer)(i)
        except (qbit.Erreur, indexeurs.Erreur) as e:
            maj(i, **({"prochain": t + 900, "message": str(e)[:1].upper() + str(e)[1:]} if l else {"mieux": t + H}))
        except Exception as e:
            journal.exception("demande %s", i)
            if not l:
                maj(i, mieux=t + JOUR)
            elif lire(i):
                maj(i, prochain=t + H, message=f"Erreur inattendue ({type(e).__name__}), nouvel essai dans une heure")
        finally:
            _occupes.discard(i)
        return True
    if presse:
        return False
    l = base.sql("SELECT * FROM auteurs WHERE prochain<=? ORDER BY prochain LIMIT 1", t)
    if l:
        try:
            await traiter_auteur(dict(l[0]))
        except Exception as e:
            journal.warning("auteur %s : %s", l[0]["nom"], type(e).__name__)
            base.executer("UPDATE auteurs SET prochain=? WHERE id=?", t + H, l[0]["id"])
        return True
    return False


async def boucle():
    indexeurs.partir()
    while not bibliotheque.pret():  # sans savoir ce qui est déjà là, on redemanderait tout
        await asyncio.sleep(1)
    try:
        await asyncio.to_thread(reconcilier)
        if base.lire("moteur") != MOTEUR:
            await asyncio.wait_for(rendre_noms(), 90)
            base.ecrire("moteur", MOTEUR)
            journal.info("la recherche a progressé : %s demandes introuvables sont relancées", await asyncio.to_thread(reveiller))
    except Exception:
        journal.exception("réconciliation")
    await asyncio.gather(_guetter(), *(_ouvrier(k > 0, k == PLACES) for k in range(PLACES + 1)))


async def _ouvrier(aide, presse=False):
    """Plusieurs demandes avancent ensemble : une longue série n'arrête plus toutes les autres, et cent recherches de fond ne font pas attendre celle que tu viens de faire."""
    while True:
        fait = False
        try:
            fait = await tour(aide, presse)
        except Exception:
            journal.exception("demandes")
        _reveil.clear()
        try:
            await asyncio.wait_for(_reveil.wait(), 1 if fait else 20)
        except TimeoutError:
            pass
