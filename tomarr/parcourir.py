"""Comment on se promène dans Tomarr : une catégorie, ses genres, et pour chacun quelques listes à feuilleter.
Et ta collection : chaque série que tu as commencée, avec ce qui lui manque."""
import asyncio
import base64
import datetime
import re
import threading
import time

from . import adultes, avoir, base, bibliotheque, comptes, couvertures, demandes, envies, fonds, grimmory, logos, pose, rayons, soin, souhaits, sources
from .departements import COMMUNS, COURTS, DEPARTEMENTS, LISTES, MELANGES
from .texte import cle_serie, norm


def _garni(ident):
    """Les arrivages n'existent que si tes sources en ont, les suggestions que si ta bibliothèque n'est pas vide."""
    source, r = rayons.RAYONS[ident][1:]
    if source == "frais":
        return any(not r or o["genre"] in r for o in base.cache_lire("rayon frais") or [])
    if source == "fonds":
        return fonds.nombre() > 0
    return source not in ("toi", "parceque", "auteurs") or bool(bibliotheque.index()["nombre"])


def carte(genre):
    """Ce qu'on peut feuilleter dans une catégorie : ses listes, puis ses genres avec les leurs. Sur l'accueil, les listes mêlées."""
    if genre not in LISTES:
        return {"listes": [{"id": i, "nom": n} for i, (n, l) in MELANGES.items() if i.startswith("mix-") and any(_garni(x) for x in l.split())],
                "coins": [{"id": i, "nom": nom, "icone": icone, "famille": "", "listes": [{"id": i, "nom": nom}]} for i, nom, icone, _ in COMMUNS]}
    listes = [{"id": i, "nom": n} for i, n in LISTES[genre] if i == "visages" or _garni(i)]
    if genre in rayons.X and adultes.ouvert():
        listes.append({"id": rayons.X[genre], "nom": "Pour adultes"})
    return {"listes": listes, "coins": [{"id": i, "nom": nom, "icone": icone, "famille": famille, "listes": [{"id": x, "nom": COURTS.get(x) or rayons.RAYONS[x][0]} for x in l.split()]} for i, nom, icone, l, famille in DEPARTEMENTS[genre]]}


_retard = {}  # (liste, page) : les rayons que cette page n'a pas attendus


async def melange(ident, page=1, patience=6, presse=1.5):
    """Plusieurs rayons en un. Une suite déjà garnie part sans attendre les lents : leurs livres viennent avec la page d'après."""
    nom, l = MELANGES[ident]
    taches = {asyncio.create_task(rayons.rayon(i, p)): (i, p) for i, p in [*((i, page) for i in l.split() if page == 1 or rayons.RAYONS[i][1] not in ("parceque", "frais")), *_retard.get((ident, page - 1), ())]}
    bonne, lentes, debut = lambda t: t.done() and not t.cancelled() and not t.exception(), set(taches), time.monotonic()
    while lentes:
        garnie = page > 1 and sum(len(t.result()["oeuvres"]) for t in taches if bonne(t)) >= 20
        reste = (presse if garnie else patience) - (time.monotonic() - debut)
        if reste <= 0:
            break
        _, lentes = await asyncio.wait(lentes, timeout=reste, return_when=asyncio.FIRST_COMPLETED)
    for t in lentes:
        rayons._taches.add(t)
        t.add_done_callback(lambda t: (rayons._taches.discard(t), t.cancelled() or t.exception()))
    _retard[ident, page] = [taches[t] for t in lentes]
    lots, suite = [], bool(lentes)
    for t in taches:
        if bonne(t):
            r = t.result()
            suite |= bool(r["suite"])
            comme = m[1] if (m := re.match(r"Parce que tu (?:as lu|as|lis|aimes|veux lire) (.+)", r["titre"])) else None
            lots.append([{**o, "comme": comme} if comme else o for o in r["oeuvres"]])
    r, vus = [], {}
    for k in range(max(map(len, lots), default=0)):
        for lot in lots:
            if k < len(lot):
                c = (cle_serie(lot[k]["serie"] or lot[k]["titre"]), lot[k]["genre"] == "audio")
                if c not in vus:
                    vus[c] = len(r)
                    r.append(lot[k])
                elif r[vus[c]]["total"] in (None, 1) and (lot[k]["total"] or 1) > 1 and r[vus[c]]["id"] != lot[k]["id"]:
                    r[vus[c]] = lot[k]  # la série plutôt que l'histoire courte dont elle est née
    return {"id": ident, "titre": nom, "oeuvres": r, "suite": suite}


# ---------- ta collection ----------
lire = bibliotheque.lire


def rangement(f):
    """La catégorie que donne sa bibliothèque dans Grimmory, ou None. Un webtoon reste un webtoon, même rangé avec les mangas."""
    g = grimmory.categorie(f.get("bib"), f.get("lieu"))
    return "webtoon" if g == "manga" and f.get("serie") in soin.webtoons() else g


def categorie(f):
    return rangement(f) or ("manga" if f["dessin"] else "livre")


def image(f):
    """Sa couverture dans Grimmory. Le numéro change avec elle, pour ne jamais montrer l'ancienne."""
    return f"/api/couverture/{f['id']}?v={f.get('couv') or 0}"


# ---------- ce que tu as écarté ne revient pas ----------
def cle_ecart(sorte, genre, nom):
    return f"{sorte}|{'audio' if genre == 'audio' else 'livre' if genre == 'livre' else 'dessin'}|{cle_serie((nom or '')[:300])}"


def ecarter(sorte, genre, nom, oui=True):
    """« Pas pour moi », « je ne complète pas cette série » : dit une fois, retenu pour toujours, et on peut revenir dessus."""
    c = cle_ecart(sorte, genre, nom)
    comptes.choisir(ecartes=lambda l: dict(list({**{k: v for k, v in l.items() if k != c}, **({c: nom[:200]} if oui else {})}.items())[-3000:]))


def sans_ecartes(oeuvres):
    l, sans = comptes.pref("ecartes"), comptes.sans()
    if sans and len({o["genre"] for o in oeuvres}) > 1:  # une rangée d'une seule catégorie a été ouverte exprès
        oeuvres = [o for o in oeuvres if o["genre"] not in sans]
    return [o for o in oeuvres if cle_ecart("idee", o["genre"], o.get("serie") or o["titre"]) not in l] if l else oeuvres


_habitudes = {"v": None, "n": {}}


def habitudes():
    """Les catégories, la plus fournie de ta bibliothèque d'abord : c'est l'ordre des rangées de l'accueil."""
    i, w = bibliotheque.index(), soin.webtoons()
    v = (i.get("quand"), i.get("retouche"), w, base.version("reglages"))
    if not v[0] or _habitudes["v"] != v:
        n = dict.fromkeys(("livre", "bd", "comic", "manga", "webtoon", "audio"), 0)
        for f in i.get("fiches") or []:
            g = rangement(f)
            if g in n:
                n[g] += 1
        _habitudes.update(v=v, n=n)
    n, sans = _habitudes["n"], comptes.sans()
    return sorted((g for g in n if g not in sans), key=lambda g: -n[g])


def range_le(f):
    """Quand ce livre est entré dans la bibliothèque, en secondes."""
    try:
        return datetime.datetime.fromisoformat(f"{f.get('ajout')}+00:00").timestamp()
    except ValueError:
        return 0


def depuis_visite(i):
    """(combien de livres sont arrivés, depuis quand) : depuis la dernière visite de cette personne, une semaine au plus. À la première, il n'y a rien à comparer."""
    t, cle = time.time(), f"visite {i}"
    v = base.cache_lire(cle) or {"avant": t, "vu": 0}
    if t - v["vu"] > 600:  # quatre heures d'absence font une nouvelle visite
        v = {"avant": v["vu"] if v["vu"] and t - v["vu"] > 4 * 3600 else v["avant"], "vu": t}
        base.cache_ecrire(cle, v, 365 * sources.JOUR)
    depuis = max(v["avant"], t - 7 * sources.JOUR)
    return sum(range_le(f) > depuis for f in bibliotheque.index().get("fiches") or []), "visite" if v["avant"] > t - 7 * sources.JOUR else "semaine"


def neufs(sauf=(), combien=12):
    """Ce qui vient d'entrer dans ta bibliothèque, une carte par série, ouverte sur le premier des nouveaux tomes."""
    l = sorted((f for f in bibliotheque.index().get("fiches") or [] if lire(f)), key=lambda f: -f["id"])[:1600]
    lots = {}
    for f in l:
        lots.setdefault((f["sorte"], f["serie"]) if f["serie"] and f["numero"] is not None else f["id"], []).append(f)
    r = []
    for lot in lots.values():
        f = min(lot, key=lambda f: f["numero"] if f["numero"] is not None else 0)
        if any(x["id"] in sauf for x in lot):
            continue
        nums = sorted(x["numero"] for x in lot if x["numero"] is not None)
        r.append({"id": f["id"], "cle": f["serie"], "dessin": envies.CODES[f["sorte"]], "frais": any(range_le(x) > time.time() - 14 * sources.JOUR for x in lot), "titre": f["titre"], "serie": f.get("nom_serie") if nums else None, "numero": f["numero"], "nums": nums, "auteur": ", ".join(f["auteurs"][:2]), "image": image(f), "lire": lire(f), "genre": categorie(f), "ajout": f.get("ajout") or ""})
        if len(r) == combien:
            break
    return r


def en_main(i, edition=""):
    return _couvertures.get((i, edition))


def _entiere(i, edition):
    """L'image de départ : celle que l'on vient de choisir, sinon celle de Grimmory."""
    if edition == pose.version(i) and (b := pose.image(i)):
        return b
    with grimmory.Client() as c:
        return c.couverture(i) or b""


def couverture(i, edition="", grande=False):
    """(type, contenu) de la couverture d'un de tes livres, demandée à Grimmory puis gardée un mois. `grande` : pour la page du livre, sans la garder."""
    if grande:
        try:
            b = couvertures.reduire(_entiere(i, edition), 1000)
        except grimmory.Erreur:
            return None
        return (t, b) if (t := logos.nature(b)) else None
    if x := en_main(i, edition):
        return x
    v = base.cache_lire(f"couverture2 {i} {edition}")
    if v is None:
        try:
            b = couvertures.reduire(_entiere(i, edition), 480)
        except grimmory.Erreur:
            return None  # Grimmory redémarre : on redemandera
        t = logos.nature(b)
        v = {"type": t, "image": base64.b64encode(b).decode() if t else ""}
        base.cache_ecrire(f"couverture2 {i} {edition}", v, (30 if t else 1) * sources.JOUR)
    if not v["type"]:
        return None
    x = _couvertures[i, edition] = (v["type"], base64.b64decode(v["image"]))
    while len(_couvertures) > 1500:
        _couvertures.pop(next(iter(_couvertures)), None)
    return x


_couvertures = {}  # les dernières montrées, en mémoire : un mur de couvertures n'attend pas la base
_collection, _calcul = {"cle": None, "r": None}, threading.Lock()


def etat_collection():
    """Change dès que quelque chose peut changer dans la collection."""
    demandes._relire_depots()
    e = bibliotheque.index()
    return (e["quand"], e.get("retouche"), id(e.get("fiches")), len(e.get("fiches") or []), demandes._depots["cle"], soin.webtoons(), base.version("demandes", "complet", "reglages"), time.strftime("%Y-%m-%d"), int(time.time() // 900))


def collection():
    """La même pour tous, calculée une fois ; seules changent les séries que chacun a choisi de laisser incomplètes."""
    with _calcul:
        cle = etat_collection()
        if _collection["cle"] != cle:
            _collection.update(r=_faire_collection(), cle=cle)
        c = _collection["r"]
    laisses, u = comptes.pref("ecartes"), comptes.moi()
    if u and not u["direct"] and (l := souhaits.promis(u["id"])):
        c = {**c, "series": [_promise(s, l) if s["manque"] and s["oeuvre"] else s for s in c["series"]]}
    if not laisses:
        return c
    return {**c, "series": [{**s, "manque": [], "laisse": s["manque"]} if s["manque"] and cle_ecart("serie", s["genre"], s["nom"]) in laisses else s for s in c["series"]]}


def _promise(s, l):
    """Pour qui attend un accord : ce qu'il a déjà demandé n'est plus à demander."""
    pris, c = [x for x in l if x["cles"] & demandes.cles(s["oeuvre"])], s["demande"]
    if not pris:
        return s
    reste = [n for n in (c["reste"] if c else s["manque"]) if not any(x["choix"] == "tout" and not x["numeros"] or n in x["numeros"] for x in pris)]
    return {**s, "demande": {**(c or {"id": None, "suivre": False, "priorite": 1}), "attend": True, "accord": True, "reste": reste}}


def _faire_collection():
    """Tes séries : les tomes que tu as, ceux qui sont sortis, ceux qui te manquent. None quand Tomarr ne connaît pas encore la série."""
    i, jour = bibliotheque.index(), time.strftime("%Y-%m-%d")
    r, vus, premiers, rangs, montres = [], set(), {}, {}, set()
    for f in sorted(i.get("fiches") or [], key=lambda f: (f["numero"] is not None, -(f["numero"] or 0))):
        premiers[f["sorte"], f["serie"]] = f  # le premier tome de chaque série prête sa couverture
        if f["numero"] is not None and lire(f):
            rangs.setdefault((f["sorte"], f["serie"]), {})[f["numero"]] = lire(f)
    for famille in ("dessin", "texte", "audio"):
        for nom, auteur, eus in rayons.mes_series(famille):
            v = base.cache_lire(f"complet {famille} {cle_serie(nom)}")
            o = v["oeuvre"] if v else None
            if o and o["id"] and o["id"] in vus:  # « Dragon Ball Z » reconnue comme « Dragon Ball » : ses tomes à elle ne se comptent pas pareil
                o = None
            if o and o["id"]:
                vus.add(o["id"])
            s = {"cle": cle_serie(nom), "dessin": envies.CODES[famille], "nom": nom, "auteur": auteur, "genre": o["genre"] if o else {"dessin": "manga", "texte": "livre"}.get(famille, "audio"), "eus": sorted(eus), "manque": None, "etat": None, "image": None, "oeuvre": None, "demande": None, "prochain": None}
            if o:
                o = {**o, "alias": list(dict.fromkeys([nom, *o["alias"]]))}
                a = avoir.eus(o, "manga" if famille == "dessin" else "livre") | demandes.deposes(o) | eus
                d = demandes.trouver(o)
                venir = [x for x in (d["tomes"] if d else v.get("dates") or []) if (x.get("date") or "") > jour and x["numero"] not in a]
                manque = avoir.manquants(o, a, v["tomes"])
                s.update(eus=sorted(a), manque=manque, etat=o["etat"], image=o["image"], oeuvre={k: x for k, x in o.items() if k != "resume"} | {"resume": ""},
                         demande={"id": d["id"], "suivre": bool(d["suivre"]), "attend": bool(d["voulus"]) or not d["pret"], "priorite": d["priorite"], "reste": [n for n in manque or [] if d["pret"] and n not in d["voulus"]]} if d else None, prochain={"numero": venir[0]["numero"], "date": venir[0]["date"]} if venir else None)
            if p := premiers.get((famille, cle_serie(nom))):
                s["image"] = image(p)  # la tienne, plutôt que celle du catalogue japonais
                s["tomes"] = rangs.get((famille, cle_serie(nom))) or {}
                montres.add((famille, cle_serie(nom)))
                g = rangement(p)  # « 20th Century Boys » est rangé avec tes mangas : c'est donc un manga
                if o and g in ("bd", "comic") and o["genre"] in ("manga", "webtoon") and not sources._memes_auteurs({"auteurs": p["auteurs"]}, o):  # « Game over » de Midam n'est pas le manga du même nom
                    s.update(eus=sorted(eus), manque=None, etat=None, oeuvre=None, demande=None, prochain=None)
                if g and (s["genre"], g) != ("webtoon", "manga"):  # ces deux-là partagent souvent la même bibliothèque
                    s["genre"] = g
            r.append(s)
    seuls = [{"id": f["id"], "titre": f["titre"], "auteur": ", ".join(f["auteurs"][:2]), "genre": categorie(f), "image": image(f), "lire": lire(f)}
             for f in i.get("fiches") or [] if f["numero"] is None or (f["sorte"], f["serie"]) not in montres]
    return {"series": r, "volumes": i["nombre"], "seuls": sorted(seuls, key=lambda x: norm(x["titre"])), "pret": bibliotheque.pret()}
