"""Ce qui va sortir : tes séries d'abord, tes auteurs ensuite, puis ce qui ressemble à ce que tu lis.

Aucun catalogue ne publie le calendrier des libraires. Mais Apple Books annonce les livres en précommande : Tomarr relève, doucement et tous les deux jours,
ceux des éditeurs français et ceux des auteurs de la bibliothèque. Les tomes de tes séries viennent de leur propre fiche."""
import asyncio
import datetime
import logging
import re
import time

from . import adultes, avoir, base, bibliotheque, classement, comptes, connus, demandes, fonds, gouts, parcourir, regles
from .sources import JOUR, apple, calme, audible, digne
from .texte import cle_serie, debut, norm

journal = logging.getLogger("tomarr")
PAR_MOIS, AVANT, APRES = 10, 45, 240  # jours gardés derrière nous, et devant
EDITEURS = [
    "glénat manga", "ki-oon", "pika édition", "kana manga", "kurokawa", "crunchyroll manga", "delcourt tonkam", "panini manga", "doki doki", "soleil manga", "meian", "mangetsu", "akata", "noeve grafx", "nobi nobi", "vega manga",
    "dargaud", "dupuis", "casterman bd", "le lombard", "glénat bd", "delcourt bd", "soleil bd", "bamboo édition", "futuropolis", "rue de sèvres", "ankama", "urban comics", "panini comics",
    "albin michel", "gallimard", "grasset", "actes sud", "flammarion", "robert laffont", "calmann-lévy", "jc lattès", "éditions du seuil", "stock éditions", "plon", "michel lafon", "fleuve éditions", "bragelonne", "le livre de poche", "pocket roman",
    "10-18", "sonatine", "gallmeister", "l'atalante", "au diable vauvert", "folio gallimard", "belfond", "presses de la cité", "hugo roman", "les arènes", "la découverte",
]
RE_NON = re.compile(r"\b(extrait|gratuit|coloriage|chapitre|cahier de vacances|agenda|calendrier \d{4}|coffret|pack|bundle)\b", re.I)
_repos = 4  # secondes entre deux questions au même catalogue


def _date(j):
    return (datetime.date.today() + datetime.timedelta(days=j)).isoformat()


def _garder(l):
    """Ajoute ces parutions à celles que l'on connaît, et oublie ce qui est loin derrière. Une date qui change remplace l'ancienne."""
    p = {o["id"]: o for o in (base.cache_lire("parutions") or []) if (o["date"] or "") >= _date(-AVANT)}
    neufs = 0
    for o in l:
        if _date(-AVANT) <= (o["date"] or "") <= _date(APRES) and o["langue"] == regles.maison() and (o["image"] or o["serie"]) and not RE_NON.search(o["titre"]):
            neufs += o["id"] not in p
            p[o["id"]] = {**o, "resume": debut(o["resume"], 600)}
    if neufs or l:
        base.cache_ecrire("parutions", list(p.values()), 60 * JOUR)
    return neufs


async def preparer(limite=None):
    """Un peu de travail à chaque passage : quelques éditeurs, puis quelques auteurs, les plus anciennement relevés d'abord. Si un catalogue refuse, on reprendra plus tard."""
    releves, t = base.cache_lire("parutions relevés") or {}, time.time()
    a_voir = [("e", e, 2) for e in EDITEURS] + [("a", nom, 8) for nom in _auteurs()] + [("x", "audio", 2)] + [("f", e, 21) for e in fonds.EDITEURS if e not in EDITEURS]
    limite = limite or (56 if await asyncio.to_thread(fonds.nombre) < 3000 else 14)  # les tout premiers jours, on remplit les rayons
    a_voir = sorted((x for x in a_voir if releves.get(f"{x[0]} {x[1]}", 0) < t - x[2] * JOUR), key=lambda x: releves.get(f"{x[0]} {x[1]}", 0))[:limite]
    for sorte, nom, _ in a_voir:
        try:
            if sorte == "x":
                l = [o for lot in [await audible(limite=50, tri="-ReleaseDate", page=p) for p in (1, 2, 3)] for o in lot if digne(o, True)]
            else:
                await calme()
                l = await apple(nom, limite=200)
                if sorte == "a":
                    n = set(norm(nom).split())
                    l = [o for o in l if any(n <= set(norm(a).split()) for a in o["auteurs"])]
        except Exception as e:
            journal.info("parutions, %s : %s", nom, type(e).__name__)
            break
        fonds.retenir(l)
        _garder([o for o in l if not o["adulte"]])
        releves[f"{sorte} {nom}"] = time.time()
        await asyncio.sleep(_repos)
    if a_voir:
        base.cache_ecrire("parutions relevés", {k: v for k, v in releves.items() if v > t - 60 * JOUR}, 90 * JOUR)
    return len(a_voir)


def _auteurs():
    """Ceux que quelqu'un lit ou aime, puis ceux de la bibliothèque."""
    r = {}
    for u in comptes.toutes():
        if u["actif"]:
            for k, (nom, mot) in gouts.auteurs(u).items():
                if k not in r or mot and not r[k][1]:
                    r[k] = (nom, mot)
    return [n for n, m in sorted(r.values(), key=lambda x: not x[1]) if 2 <= len(n.split()) <= 4][:260]


def _series(u):
    """Les tomes datés de tes séries : celles de la bibliothèque, celles que l'on suit, celles qu'on aime ou qu'on veut lire."""
    r, vus = [], set()
    lues = {(x["sorte"], cle_serie(x["nom"])): x["mot"] for x in gouts.graines(u) if x["poids"] > 0}
    for s in parcourir.collection()["series"]:
        if not s["oeuvre"]:
            continue
        f = avoir.famille(s["genre"])
        v = base.cache_lire(f"complet {f} {s['cle']}") or {}
        d = demandes.lire(s["demande"]["id"]) if s["demande"] else None
        dates = {x["numero"]: x for x in [*(v.get("dates") or []), *((d or {}).get("tomes") or [])] if x.get("date")}
        vus |= {(f, cle_serie(n)) for n in avoir.noms_de(s["oeuvre"])}
        r += [(s["oeuvre"], x, "Tu lis cette série" if lues.get((f, s["cle"])) == "lis" else "Tu aimes cette série" if lues.get((f, s["cle"])) == "aimes" else "Tu as cette série", s["nom"], n in s["eus"], s.get("image")) for n, x in dates.items()]
    for d in demandes.partagees():
        o = d["oeuvre"]
        if o["est_serie"] and not {(avoir.famille(o["genre"]), cle_serie(n)) for n in avoir.noms_de(o)} & vus:
            r += [(o, x, "Série demandée", o["titre"], False, None) for x in d["tomes"] or [] if x.get("date")]
        elif not o["est_serie"] and o.get("date") and d["voulus"]:
            r.append((o, {"numero": None, "date": o["date"], "titre": o["titre"], "image": o["image"]}, "Livre demandé", o["titre"], False, None))
    return r


def _calculer(u):
    """Tout ce qui sort, du plus proche au plus lointain, avec la raison d'être là : [{…, sorte: serie | auteur | gout | autre}]."""
    debut, fin, r, vus = _date(-AVANT), _date(APRES), [], set()
    ouvert = adultes.ouvert()
    brut = parcourir.sans_ecartes([o for o in base.cache_lire("parutions") or [] if debut <= (o["date"] or "") <= fin and adultes.visible(o, ouvert)])
    faces = {(avoir.famille(o["genre"]), cle_serie(o["serie"]), o["numero"]): o["image"] for o in brut if o["serie"]}  # l'éditeur a souvent la couverture avant les autres
    for o, t, mot, nom, eu, face in _series(u):
        if debut <= t["date"] <= fin and (c := (avoir.famille(o["genre"]), cle_serie(nom), t["numero"])) not in vus:
            vus |= {(c[0], cle_serie(n), t["numero"]) for n in [nom, *avoir.noms_de(o)]}
            r.append({"sorte": "serie", "mot": mot, "date": t["date"], "numero": t["numero"], "titre": nom, "image": t.get("image") or next((faces[k] for n in [nom, *avoir.noms_de(o)] if (k := (c[0], cle_serie(n), t["numero"])) in faces), None) or face or o["image"], "eu": eu, "oeuvre": {**o, "resume": ""}})
    visages = {(avoir.famille(s["genre"]), c): s.get("image") for s in parcourir.collection()["series"] for c in {s["cle"], *([cle_serie(n) for n in avoir.noms_de(s["oeuvre"])] if s["oeuvre"] else [])}}
    miennes = {(f, c): set(s["eus"]) for s in parcourir.collection()["series"] for f in (avoir.famille(s["genre"]),) for c in {s["cle"], *([cle_serie(n) for n in avoir.noms_de(s["oeuvre"])] if s["oeuvre"] else [])}}
    lots = {}  # une série mise en vente d'un coup (« T1 à T38 ») tient en une ligne
    for o in brut:
        if o["serie"] and o["numero"] is not None:
            lots.setdefault((avoir.famille(o["genre"]), cle_serie(o["serie"]), o["date"]), []).append(o["numero"])
    aut, penchants, voisines = gouts.auteurs(u), gouts.penchants(u), gouts.voisines(u)
    autres = []
    for o in brut:
        f, nom = avoir.famille(o["genre"]), o["serie"] or o["titre"]
        c = (f, cle_serie(nom), o["numero"])
        if c in vus:
            continue
        lot = lots.get((f, c[1], o["date"]), []) if o["serie"] else []
        if len(lot) > 2 and o["numero"] != min(lot) or o["numero"] in miennes.get(c[:2], ()):
            continue
        vus.add(c)
        x = {**({"fin": max(lot)} if len(lot) > 2 else {}), "date": o["date"], "numero": o["numero"] if o["serie"] else None, "titre": nom, "image": o["image"], "eu": False, "oeuvre": o}
        qui = next((aut[k] for a in o["auteurs"] if (k := norm(a)) in aut), None)
        if o["serie"] and (f, cle_serie(nom)) in miennes:
            r.append({**x, "image": x["image"] or visages.get((f, cle_serie(nom))), "sorte": "serie", "mot": "Tu as cette série"})
        elif not o["image"]:
            continue  # l'éditeur n'a pas encore montré la couverture : le livre reviendra avec elle
        elif (f, cle_serie(nom)) in voisines:
            autres.append((9, None, {**x, "mot": f"Proche de {voisines[f, cle_serie(nom)][0]}"}))
        elif qui:
            r.append({**x, "sorte": "auteur", "mot": f"Tu {qui[1]} {qui[0]}" if qui[1] and qui[1] != "veux lire" else f"De {qui[0]}, que tu as déjà"})
        else:
            autres.append((*gouts.score(o, penchants), x))
    # « Dans tes goûts » : les PAR_MOIS meilleures de chaque mois, sans que le même genre prenne toute la place
    pris = {}
    for s, g, x in sorted(autres, key=lambda a: -a[0]):
        mois = pris.setdefault(x["date"][:7], [])
        if s >= .35 and len(mois) < PAR_MOIS and mois.count(g) < (PAR_MOIS if g is None else 4):
            mois.append(g); r.append({"mot": classement.NOMS[g] if g is not None else "", **x, "sorte": "gout"})
        else:
            r.append({**x, "sorte": "autre", "mot": ""})
    sans = comptes.sans()
    r = [x for x in r if x["oeuvre"]["genre"] not in sans]
    r.sort(key=lambda x: (x["date"], ("serie", "auteur", "gout", "autre").index(x["sorte"]), norm(x["titre"])))
    return r


def pour_toi(l):
    return [x for x in l if x["sorte"] != "autre"]


_memo = {}


async def pour(u, garder=None):
    """`garder` : ce que l'on en montrera. Marquer mille sorties pour n'en montrer que huit prenait l'essentiel du temps."""
    v = (await asyncio.to_thread(demandes.etat), base.version("complet"), bibliotheque.etat(bibliotheque.index()), _date(0), await asyncio.to_thread(gouts.signature, u), len(base.cache_lire("parutions relevés") or {}), int(time.time() // 900))
    if _memo.get(u["id"], (None,))[0] != v:
        _memo[u["id"]] = (v, await asyncio.to_thread(_calculer, u))
    l = [{**x, "oeuvre": {**x["oeuvre"]}} for x in (garder(_memo[u["id"]][1]) if garder else _memo[u["id"]][1])]
    from .main import _leger
    connus.retenir([x["oeuvre"] for x in l if x["sorte"] != "serie"])  # celles des séries viennent parfois d'une demande
    marquees = await asyncio.to_thread(_leger, [x["oeuvre"] for x in l], False)
    for x, o in zip(l, marquees):
        x["oeuvre"] = {**o, "resume": ""}  # le calendrier n'en montre pas, et la fiche rend le texte entier
    autres, jour = {}, _date(0)
    for x in _memo[u["id"]][1] if garder is pour_toi else ():
        if x["sorte"] == "autre" and x["date"] >= jour:
            autres[x["oeuvre"]["genre"]] = autres.get(x["oeuvre"]["genre"], 0) + 1
    return {"sorties": l, "autres": autres, "releve": bool(base.cache_lire("parutions relevés"))}
