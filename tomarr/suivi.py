"""Suit les téléchargements et range ce qui est terminé."""
import asyncio
import functools
import json
import logging
import os
import shutil
import time
from pathlib import Path

import httpx

from . import adultes, base, bibliotheque, carnet, controle, fichiers, grimmory, indexeurs, libres, planches, qbit, soin
from .texte import DESSINES

journal = logging.getLogger("tomarr")
_en_cours = set()
_places = asyncio.Semaphore(2)  # deux préparations à la fois, pour ménager le serveur
_longs = asyncio.Semaphore(2)  # deux séries lues en ligne à la fois : l'une peut durer une heure, et ne doit pas retenir les livres
_brefs = asyncio.Semaphore(1)  # un ou deux chapitres qui manquent ne font pas la queue derrière une série de trente tomes
BREF = 2
_directs = asyncio.Semaphore(3)  # trois livres reçus en direct à la fois ; un site très lent ne retient jamais les préparations
PAUSES = (10, 60, 300, 900)  # quand un site ne répond plus : on attend, de plus en plus longtemps, avant de renoncer
LOT = 5  # chapitres rangés ensemble : on peut lire les premiers pendant que les suivants arrivent


async def lancer(contenu, indices=None, priorite=1):
    """Confie un torrent à qBittorrent. Un livre en téléchargement direct, Tomarr le prend lui-même."""
    if "direct" in contenu:
        return True
    async with qbit.Client() as q:
        neuf = await q.ajouter(contenu, indices)
        await q.rang(contenu["hash"], priorite)
        return neuf


def ajouter(h, o, tomes, numero, version, indices, demande=None, attendus=(), signature="", remplace=None):
    v = {k: version.get(k) for k in ("titre", "indexeur", "taille", "langue")}
    if version.get("sur"):
        v["sur"] = True  # quelqu'un a dit oui à cette version : elle ne sera pas écartée après coup
    if version.get("choisie"):
        v["choisie"] = True  # prise à la main dans une liste
    if version.get("direct"):
        c = version["contenu"]
        v.update(direct=c["direct"], nom=c["fichiers"][0]["nom"], source=(version.get("source") or {}).get("id"), page=version.get("page"))
    soin.noter_sorte(o)
    ident = base.executer("INSERT INTO telechargements(cree,maj,hash,etat,oeuvre,version,fichiers,demande,attendus,signature,bouge,remplace) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                          time.time(), time.time(), h, "telechargement",
                          json.dumps({"oeuvre": o, "tomes": tomes, "numero": numero}, ensure_ascii=False),
                          json.dumps(v, ensure_ascii=False), json.dumps(indices) if indices is not None else None, demande, json.dumps(list(attendus)), signature, time.time(), json.dumps(remplace or {}))
    if version.get("direct") and (l := version["contenu"].get("colis")):
        with base.ensemble():
            for k, p in enumerate(l):
                if indices is None or k in indices:
                    base.executer("INSERT INTO colis(telechargement,rang,nom,piece) VALUES(?,?,?,?)", ident, k, p["nom"], json.dumps(p, ensure_ascii=False))
    return ident


DITS = {"telechargement": "en route", "preparation": "arrivé, en préparation", "termine": "terminé", "erreur": "en échec"}


def maj(i, **k):
    if k.get("etat"):
        v = base.sql("SELECT json_extract(version, '$.titre') t, json_extract(oeuvre, '$.oeuvre.titre') o, cree FROM telechargements WHERE id=?", i)
        if v:
            carnet.noter("fichier", f"{v[0]['t'] or v[0]['o']} : {DITS.get(k['etat'], k['etat'])}", pour=v[0]["o"], dit=k.get("message"), depuis=f"{round((time.time() - v[0]['cree']) / 60)} min", telechargement=i)
    k["maj"] = time.time()
    base.executer(f"UPDATE telechargements SET {','.join(c + '=?' for c in k)} WHERE id=?", *k.values(), i)


def oublier(i):
    """Retire un téléchargement de la liste. Ce qu'il a rangé garde son origine : sans elle, on ne saurait plus quelle version refuser le jour où le livre se révèle faux."""
    l = base.sql("SELECT oeuvre FROM telechargements WHERE id=? AND etat='termine'", i)
    with base.ensemble():
        base.executer("DELETE FROM depots WHERE telechargement=? AND (etat<>'range' OR ?)", i, not l)
        if l and base.sql("SELECT 1 FROM depots WHERE telechargement=? LIMIT 1", i):
            o = json.loads(l[0]["oeuvre"])
            maj(i, vide=1, oeuvre=json.dumps({**o, "tomes": [{"numero": t.get("numero"), "titre": t.get("titre") or ""} for t in o["tomes"]]}, ensure_ascii=False))
        else:
            base.executer("DELETE FROM telechargements WHERE id=?", i)


def _image(l, o, t, arrives):
    """Arrivé : la couverture du livre rangé, celle que tu vois partout ailleurs. En route : celle du premier tome attendu."""
    from . import avoir, parcourir
    x, rangs = o["oeuvre"], sorted({d["numero"] for d in arrives if d["etat"] == "range"} - {None}) or sorted({*json.loads(l["attendus"])} - {None})
    if l["etat"] == "termine":
        if x.get("est_serie"):
            sienne = next((u for n in rangs[:1] if (u := avoir.visage(x, n))), None)
        else:
            f = bibliotheque.exemplaires(x, attendre=False).get(None) if x.get("titre") and x.get("auteurs") is not None else None
            sienne = parcourir.image(f) if f and f.get("couv") else None
        if sienne:
            return sienne
    par = {y.get("numero"): y.get("image") for y in o["tomes"]}
    return next((par[n] for n in rangs if par.get(n)), None) or t.get("image") or x.get("image")


@functools.lru_cache(600)
def livree(texte):
    """L'œuvre et les tomes d'un téléchargement, tels qu'ils sont écrits. À lire seulement : tout le monde se les partage."""
    return json.loads(texte)


_liste = {"cle": None, "r": []}


def liste():
    """Les téléchargements, tels que la page et l'accueil les montrent. À lire seulement : la même liste sert à tous tant que rien n'a bougé."""
    from . import comparer, parcourir
    cle = (*base.version("telechargements", "depots", "colis"), parcourir.etat_collection(), comparer.prets())
    if _liste["cle"] != cle:
        _liste.update(r=_lister(), cle=cle)
    return _liste["r"]


def _lister():
    from . import comparer
    r, depots = [], grimmory.par_telechargement()
    manque = {l["telechargement"]: l["n"] for l in base.sql("SELECT telechargement, count(*) n FROM colis WHERE fait=0 GROUP BY telechargement")}
    for l in base.sql("SELECT * FROM telechargements WHERE NOT vide ORDER BY id DESC LIMIT 200"):
        o = livree(l["oeuvre"])
        t = next((t for t in o["tomes"] if t.get("numero") == o["numero"]), {}) if o["numero"] is not None else {}
        v = json.loads(l["version"])
        v["direct"] = bool(v.pop("direct", None))  # une adresse de flux peut porter une clé : elle reste ici
        r.append({"id": l["id"], "cree": l["cree"], "etat": l["etat"], "progres": l["progres"], "message": l["message"],
                  **({"oeuvre": {k: o["oeuvre"].get(k) for k in ("id", "source", "genre", "titre", "serie", "est_serie", "auteurs", "image", "refs", "numero")}} if l["etat"] == "termine" else {}), "titre": o["oeuvre"]["titre"], "serie": o["oeuvre"].get("serie"), "genre": o["oeuvre"]["genre"], "numero": o["numero"],
                  "image": _image(l, o, t, depots.get(l["id"], [])), "version": v, "sortie": json.loads(l["sortie"]), "demande": l["demande"], "depots": comparer.tien(depots.get(l["id"], []), o),
                  "attendus": json.loads(l["attendus"]), "muet": bool(l["muet"]), "remplace": l["remplace"] != "{}", "maj": l["maj"], "manque": manque.get(l["id"], 0) if l["etat"] == "termine" else 0})
    return r


def local(chemin):
    """Traduit un chemin vu par qBittorrent en chemin vu par Tomarr."""
    for c in sorted(base.lire("chemins"), key=lambda c: -len(c["distant"])):
        d = c["distant"].rstrip("/")
        if chemin == d or chemin.startswith(d + "/"):
            return c["local"].rstrip("/") + chemin[len(d):]
    return chemin


def _rate(l):
    """La demande cherche une autre version. Un remplacement manqué ne coûte rien : le livre d'avant est toujours là."""
    from . import demandes
    if l["remplace"] == "{}":
        demandes.echec(l["demande"], json.loads(l["attendus"]))


def _juge(l, v, torts):
    """Qui décide quand un fichier n'a pas l'air d'être le bon : ce que Tomarr a choisi seul est écarté, ce que tu as choisi toi-même est rangé avec un mot, ce que tu as déposé n'est pas discuté."""
    if l["hash"].startswith("depot-"):
        return None

    def juge(tort):
        if l["demande"] and not v.get("sur") and not v.get("choisie"):
            torts.append(tort)
            return True
        return False
    return juge


def _exigeant(l, v, o):
    """Ce qu'il faut prouver avant de ranger : rien pour ce que tu as choisi, davantage quand le nom de la version peut désigner une autre œuvre."""
    if not l["demande"] or not l["signature"] or v.get("sur") or v.get("depot"):
        return 0
    return 1 if v.get("en_ligne") or not controle.ambigu(o, v.get("titre") or "") else 2


def _oublier_faux(l, v, torts):
    """Cette version ne reviendra pas. Une série lue en ligne garde sa chance : c'est toujours la même version, qui grandit."""
    from . import demandes
    if torts and l["signature"] and (source(v.get("source")) or {}).get("type") != "ligne":
        demandes.refuser_version(l["demande"], l["signature"])
    if torts and not base.sql("SELECT 1 FROM depots WHERE telechargement=? LIMIT 1", l["id"]):  # rien de bon dedans : la demande continue seule, il n'y a rien à décider
        journal.info("écarté : %s", " ; ".join(torts)[:300])
        base.executer("DELETE FROM telechargements WHERE id=?", l["id"])


def _dedans(dossier, nom):
    """Ce fichier du dossier de réception, jamais ailleurs."""
    p = dossier / nom
    if Path(os.path.normpath(p)).parent != Path(os.path.normpath(dossier)):
        raise ValueError("ce nom de fichier est refusé")
    return p


def _a_nous(p, racine):
    """Un torrent peut contenir un lien vers un autre fichier du serveur. Il ne passe que s'il mène à un livre du même format, jamais dans les réglages de Tomarr."""
    try:
        vrai, chez = p.resolve(), racine.resolve()
    except (OSError, RuntimeError):
        return False
    return vrai.is_relative_to(chez) or vrai.suffix.lower() == p.suffix.lower() and not vrai.is_relative_to(base.CONFIG.resolve())


async def _en_roman(l, o):
    """Pris depuis la page d'un manga, mais ce sont les fichiers du roman : ils sont rangés comme tels, et le manga reste demandé."""
    from . import demandes, manuel
    neuve = await manuel.roman_de(o["oeuvre"])
    o, d = {"oeuvre": neuve, "tomes": [], "numero": o["numero"]}, demandes.trouver(neuve)
    demandes.echec(l["demande"], json.loads(l["attendus"]))
    l = {**dict(l), "demande": d["id"] if d else None, "attendus": "[]"}
    base.executer("UPDATE telechargements SET oeuvre=?, demande=?, attendus='[]' WHERE id=?", json.dumps(o, ensure_ascii=False), l["demande"], l["id"])
    return l, o


async def _suite(o, noms, v):
    """La série dont ces fichiers sont les tomes, ou None. Un catalogue en panne ne retient pas un rangement."""
    from . import manuel
    try:
        return await asyncio.wait_for(manuel.suite_du_lot(o, noms, v.get("titre") or ""), 60)
    except Exception as e:
        journal.info("lot de « %s » : %s", o["titre"], type(e).__name__)


async def _edition(o, tomes, pages):
    """(l'œuvre, ses tomes) quand ces volumes sont d'une autre édition que celle qu'on attendait, avec ses propres numéros : six livres de quatre cents pages au lieu de neuf tomes de deux cent cinquante. Sinon None."""
    from . import sources
    m = {"pages": pages, "sur": False}
    try:
        if bibliotheque.epaisseurs(o)["pages"] or not sources._autre_edition({t["numero"]: t for t in tomes}, m):  # ceux que l'on a déjà décident, s'il y en a
            return None
        neuf, l = await asyncio.wait_for(sources.fiche(o, miens=m), 60)
        return (neuf, l) if neuf.get("mienne") and set(pages) <= {t["numero"] for t in l} else None
    except Exception as e:
        journal.info("édition de « %s » : %s", o["titre"], type(e).__name__)


def _en_serie(i, x, detail=None):
    """Ce téléchargement était celui d'un album : c'est celui de sa série. Rend l'œuvre telle que la version reçue la donne."""
    base.executer("UPDATE telechargements SET oeuvre=? WHERE id=?", json.dumps({"oeuvre": x[0], "tomes": x[1], "numero": None}, ensure_ascii=False), i)
    if detail is not None:
        base.executer("UPDATE telechargements SET detail=? WHERE id=?", json.dumps(detail, ensure_ascii=False), i)
    return grimmory.recue(base.sql("SELECT * FROM telechargements WHERE id=?", i)[0])


async def reprendre_lots():
    """Au démarrage : des fichiers que Tomarr n'avait pas su reconnaître attendent une réponse. Ce qu'il a appris depuis évite peut-être de te la demander."""
    from . import manuel
    for l in base.sql("SELECT * FROM telechargements WHERE id IN (SELECT telechargement FROM depots WHERE nature='neutre' AND etat IN ('attente','choix','erreur'))"):
        detail = json.loads(l["detail"])
        if not (x := await _suite(grimmory.recue(l)["oeuvre"], [d["source"] for d in detail], json.loads(l["version"]))):
            continue
        for k, n in manuel.numeros([d["source"] for d in detail], x[0], x[1]).items():
            d = detail[k]
            if n is not None and d.get("neutre"):
                base.executer("UPDATE depots SET numero=?, nature='tome', etat='attente', message='', essais=0, maj=? WHERE nom=? AND telechargement=? AND etat IN ('attente','choix','erreur')", n, time.time(), d["nom"], l["id"])
                d.update(numero=n)
                del d["neutre"]
        _en_serie(l["id"], x, detail)
        journal.info("« %s » : %s fichiers reconnus, ce sont les tomes de « %s »", json.loads(l["oeuvre"])["oeuvre"]["titre"], sum(not d.get("neutre") for d in detail), x[0]["titre"])


async def ranger(l, torrent, liste_fichiers):
    from . import demandes
    i, o, reussi, v, torts = l["id"], grimmory.recue(l), False, json.loads(l["version"]), []
    detail, demande = json.loads(l["detail"]), o["oeuvre"]
    boucle = asyncio.get_running_loop()
    adultes.retenir(o["oeuvre"])

    def depose(d):  # noté tout de suite : si la suite échoue, on ne refera pas ce livre
        detail.append(d)
        base.executer("UPDATE telechargements SET detail=? WHERE id=?", json.dumps(detail, ensure_ascii=False), i)
        grimmory.noter(i, d)
    try:
        maj(i, etat="preparation", progres=0, message="")
        racine = Path(os.path.normpath(local(torrent["save_path"])))
        voulus = json.loads(l["fichiers"]) if l["fichiers"] else None
        chemins = []
        for k, f in enumerate(liste_fichiers):
            if (f.get("index", k) in voulus) if voulus is not None else f.get("priority", 1):
                p = Path(os.path.normpath(racine / f["name"]))
                if racine in p.parents:
                    chemins.append(p)
        manquants = await asyncio.to_thread(lambda: [p for p in chemins if not p.is_file()])
        if not manquants and await asyncio.to_thread(lambda: any(not _a_nous(p, racine) for p in chemins)):
            raise fichiers.Erreur("ce téléchargement contient un lien vers un autre dossier du serveur : il est refusé")
        if manquants:
            raise fichiers.Erreur(f"fichier introuvable : {manquants[0]}. Vérifie les dossiers dans les réglages.")

        def avance(f, nom):
            boucle.call_soon_threadsafe(lambda: maj(i, progres=round(f, 3), message=nom))
        if v.get("choisie") and o["oeuvre"]["genre"] in DESSINES and await asyncio.to_thread(controle.du_texte, chemins):
            l, o = await _en_roman(l, o)

        def suite(noms):  # appelé du fil qui prépare, une fois les archives ouvertes : c'est là qu'on voit vingt-quatre tomes à la place d'un
            nonlocal o
            if x := asyncio.run_coroutine_threadsafe(_suite(o["oeuvre"], noms, v), boucle).result():
                o = _en_serie(i, x)
            return x

        def edition(pages):
            nonlocal o
            if x := asyncio.run_coroutine_threadsafe(_edition(o["oeuvre"], o["tomes"], pages), boucle).result():
                o = _en_serie(i, x)
                demandes.autre_edition(l["demande"], *x)
            return x
        async with _places:
            faits, soucis = await asyncio.to_thread(fichiers.preparer, chemins, o["oeuvre"], o["tomes"], o["numero"], avance, list(detail), depose, _juge(l, v, torts), _exigeant(l, v, o["oeuvre"]),
                                                    suite if o["oeuvre"]["genre"] in DESSINES and not o["oeuvre"].get("est_serie") else None, edition if o["oeuvre"]["genre"] in DESSINES else None)
        await asyncio.sleep(0)
        attendus = json.loads(l["attendus"])
        reussi = not attendus or set(attendus) <= {d["numero"] for d in detail} or attendus == [None]
        maj(i, etat="termine", progres=1, message="\n".join(soucis), sortie=json.dumps(faits, ensure_ascii=False))
        bibliotheque.rafraichir()
        grimmory.reveiller()
    except fichiers.Erreur as e:
        maj(i, etat="erreur", message=str(e))
    except Exception as e:
        journal.exception("rangement %s", i)
        maj(i, etat="erreur", message=f"erreur inattendue : {type(e).__name__} {str(e)[:150]}")
    finally:
        _en_cours.discard(i)
        try:
            _oublier_faux(l, v, torts)
            if detail:
                demandes.depose(o["oeuvre"], {d["numero"] for d in detail})
                if o["oeuvre"].get("est_serie") and not demande.get("est_serie"):  # demandé comme un seul album, arrivé en vingt-quatre tomes : c'est fait
                    demandes.depose(demande, {None})
            if not reussi:
                _rate(l)
        except Exception:
            journal.exception("demande liée à %s", i)


LIEN = {"id": "lien", "type": "site", "url": "https://lien.invalid", "clair": True}  # une adresse collée : partout sur internet, jamais sur le réseau de la maison


LIEN_SIMPLE = {**LIEN, "id": "lien-simple", "sans_navigateur": True}  # collée par quelqu'un d'autre qu'un admin : ton FlareSolverr n'y va pas


def source(ident):
    return next((s for s in (LIEN, LIEN_SIMPLE) if s["id"] == ident), None) or next((s for s in base.lire("indexeurs") if s["id"] == ident), None)


async def recevoir_colis(l):
    """Une série prise pièce par pièce. Chaque lot est rangé dès qu'il est complet, et un redémarrage reprend où l'on en était."""
    from . import demandes
    i, o, v = l["id"], grimmory.recue(l), json.loads(l["version"])
    detail, sortie, soucis, torts = json.loads(l["detail"]), json.loads(l["sortie"]), [], []
    dossier, boucle, dernier, suite = fichiers.dossier_temp() / f"direct-{i}", asyncio.get_running_loop(), [0.0], 0
    vivant = lambda: bool(base.sql("SELECT 1 FROM telechargements WHERE id=? AND etat='telechargement'", i))

    adultes.retenir(o["oeuvre"])

    def depose(d):
        d["voulu"] = True  # un chapitre choisi exprès se range, même pour un manga
        detail.append(d)
        base.executer("UPDATE telechargements SET detail=? WHERE id=?", json.dumps(detail, ensure_ascii=False), i)
        grimmory.noter(i, d)

    async def ranger_lot(lot):
        async with _places:
            faits, maux = await asyncio.to_thread(fichiers.preparer, [_dedans(dossier, c["nom"]) for c in lot], o["oeuvre"], o["tomes"], o["numero"] if len(tout) == 1 else None, lambda f, t: None, list(detail), lambda d: boucle.call_soon_threadsafe(depose, d), _juge(l, v, torts), _exigeant(l, v, o["oeuvre"]))
        await asyncio.sleep(0)
        sortie.extend(faits)
        soucis.extend(maux)
        for c in lot:
            base.executer("UPDATE colis SET fait=1 WHERE telechargement=? AND rang=?", i, c["rang"])
            _dedans(dossier, c["nom"]).unlink(missing_ok=True)
        maj(i, sortie=json.dumps(sortie, ensure_ascii=False))
        bibliotheque.rafraichir()
        grimmory.reveiller()
    reussi = False
    try:
        if not (src := source(v.get("source"))):
            raise ValueError("cette source n'existe plus")
        tout = base.sql("SELECT * FROM colis WHERE telechargement=? ORDER BY rang", i)
        async with _brefs if len(tout) > BREF >= sum(not c["fait"] for c in tout) else _longs:
            await asyncio.to_thread(dossier.mkdir, parents=True, exist_ok=True)
            reste, lot = [c for c in tout if not c["fait"]], []
            essais, coupures = {}, 0
            while reste:
                c, k = reste.pop(0), len(tout) - len(reste)  # la k-ième des pièces
                if not vivant():
                    return
                ou = f"{c['nom'].rsplit('.', 1)[0].replace('Ch. ', 'Chapitre ')}, {k} sur {len(tout)}" if len(tout) > 1 else ""

                def avance(part, octets):
                    if time.monotonic() - dernier[0] > 1.5:
                        dernier[0] = time.monotonic()
                        maj(i, progres=round(min((k - 1 + min(part, 1)) / len(tout), 0.999), 4), message=ou or (f"{octets / 1e6:.0f} Mo reçus" if octets > 5e6 else ""))
                avance(0, 0)
                try:
                    if not _dedans(dossier, c["nom"]).is_file():
                        await planches.prendre(indexeurs.client(), src, json.loads(c["piece"]), _dedans(dossier, c["nom"]), avance)
                    lot.append(c)
                    suite = coupures = 0
                except (httpx.HTTPError, ValueError) as e:
                    passager = isinstance(e, (httpx.HTTPError, planches.Coupure))
                    dit = f"{c['nom'].rsplit('.', 1)[0]} : {e if isinstance(e, ValueError) else 'le site ne répond pas'}"
                    essais[c["rang"]] = essais.get(c["rang"], 0) + 1
                    if passager and essais[c["rang"]] < 3:
                        reste.insert(0, c)
                    else:
                        soucis.append(dit)
                        suite += 1
                    coupures += passager
                    if suite >= 3 or coupures > len(PAUSES):  # le site ne veut plus : inutile d'insister sur les cent suivants
                        n = base.sql("SELECT count(*) n FROM colis WHERE telechargement=? AND fait=1", i)[0]["n"] + len(lot)
                        if lot and vivant():
                            await ranger_lot(lot)
                        raise ValueError(f"{dit}. Arrêté après {n} sur {len(tout)}, « Réessayer » reprendra là" if len(tout) > 1 else dit)
                if lot and (len(lot) >= LOT or not reste or suite or coupures) and vivant():
                    await ranger_lot(lot)
                    lot = []
                if coupures:
                    p = PAUSES[coupures - 1]
                    if p >= 60:
                        maj(i, message=f"Le site ne répond plus, nouvel essai à {time.strftime('%H h %M', time.localtime(time.time() + p))}")
                    fin = time.monotonic() + p
                    while vivant() and (r := fin - time.monotonic()) > 0:
                        await asyncio.sleep(min(r, 5))
        if not detail:
            raise fichiers.Erreur(soucis[0] if soucis else "rien à ranger")
        attendus = json.loads(l["attendus"])
        reussi = not soucis or not attendus or set(attendus) <= {d["numero"] for d in detail}
        maj(i, etat="termine", progres=1, message="\n".join(soucis[:12] + ([f"et {len(soucis) - 12} autres"] if len(soucis) > 12 else [])))
    except (fichiers.Erreur, ValueError, OSError) as e:
        maj(i, etat="erreur", message=str(e) if not isinstance(e, OSError) else f"écriture impossible : {e.strerror or e}")
    except Exception as e:
        journal.exception("série en ligne %s", i)
        maj(i, etat="erreur", message=f"erreur inattendue : {type(e).__name__} {str(e)[:150]}")
    finally:
        _en_cours.discard(i)
        if not vivant():  # terminé, raté ou retiré ; un arrêt de Tomarr, lui, garde ce qui est déjà là
            shutil.rmtree(dossier, ignore_errors=True)
            try:
                _oublier_faux(l, v, torts)
                if detail:
                    demandes.depose(o["oeuvre"], {d["numero"] for d in detail})
                if not reussi:
                    _rate(l)
            except Exception:
                journal.exception("demande liée à %s", i)


async def ranger_depot(l):
    """Des fichiers que tu as déposés toi-même : ils sont déjà là. En cas d'échec ils restent, pour réessayer."""
    dossier = fichiers.dossier_temp() / l["hash"]
    l_ = await asyncio.to_thread(lambda: sorted(str(p.relative_to(dossier)) for p in dossier.rglob("*") if p.is_file()))
    if not l_:
        maj(l["id"], etat="erreur", message="Les fichiers déposés ne sont plus là. Dépose-les à nouveau.")
        return _en_cours.discard(l["id"])
    await ranger(l, {"save_path": str(dossier)}, [{"name": n} for n in l_])
    if base.sql("SELECT 1 FROM telechargements WHERE id=? AND etat='termine'", l["id"]):
        await asyncio.to_thread(shutil.rmtree, dossier, True)


async def recevoir(l):
    """Un livre d'une bibliothèque libre : téléchargement, puis le même rangement que les autres."""
    if l["hash"].startswith("depot-"):
        return await ranger_depot(l)
    if base.sql("SELECT 1 FROM colis WHERE telechargement=? LIMIT 1", l["id"]):
        return await recevoir_colis(l)
    i, v = l["id"], json.loads(l["version"])
    dossier, dernier, recu, garder = fichiers.dossier_temp() / f"direct-{i}", [0.0], [0], False

    def avance(n, total):
        recu[0] = n
        if time.monotonic() - dernier[0] > 1:
            dernier[0] = time.monotonic()
            maj(i, progres=round(min(n / total, 0.999), 3) if total else 0, message=f"{n / 1e6:.0f} Mo reçus" if n > 5e6 else "")
    try:
        dossier.mkdir(parents=True, exist_ok=True)  # ce qui est déjà reçu reste : une source lente met des heures, un redémarrage n'efface rien
        async with _directs:
            src = source(v.get("source"))
            while True:
                avant = recu[0]
                try:
                    await libres.telecharger(indexeurs.client(), v["direct"], _dedans(dossier, v["nom"]), avance, src)
                    break
                except httpx.TransportError:
                    if recu[0] - avant < 5e6:  # coupé sans presque rien donner : inutile d'insister
                        raise
                    await asyncio.sleep(5)
        await ranger(l, {"save_path": str(dossier)}, [{"name": v["nom"]}])
    except (httpx.HTTPError, ValueError, OSError) as e:
        maj(i, etat="erreur", message=f"{v['indexeur']} n'a pas donné le fichier ({e if isinstance(e, ValueError) else type(e).__name__})")
        _rate(l)
    except asyncio.CancelledError:  # Tomarr s'arrête : la suite au prochain démarrage
        garder = True
        raise
    finally:
        if not garder:
            shutil.rmtree(dossier, ignore_errors=True)
        _en_cours.discard(i)


JAMAIS, SURSIS = 3 * 3600, 1200  # pas un octet en trois heures : il n'y a personne au bout. Et vingt minutes sous nos yeux au moins, au cas où c'est internet qui revient
DOUTE, REGARD = 1200, 180  # après vingt minutes sans un octet, dont trois sous nos yeux, on regarde si mieux existe ailleurs
_silences, _regardes, _mieux = {}, set(), set()


async def _regarder(l):
    """Les mêmes tomes, bien partagés, chez un autre : inutile d'attendre trois heures."""
    from . import demandes
    try:
        if await demandes.ailleurs(l["demande"], json.loads(l["attendus"]), l["signature"]):
            _mieux.add(l["id"])
    except Exception as e:
        journal.info("regarder ailleurs : %s", type(e).__name__)


async def _abandonner(q, l, choix):
    """Plus rien n'arrive depuis trop longtemps. Les tomes complets sont gardés, le torrent rend sa place dans qBittorrent, et la demande cherche une autre version."""
    from . import demandes
    finis = [k for k, x in choix if x["progress"] >= 1]
    if finis:
        await q.priorite(l["hash"], [k for k, x in choix if x["progress"] < 1], 0)
        return maj(l["id"], fichiers=json.dumps(finis), message="")  # au prochain passage il sera complet, et rangé
    d, v = demandes.lire(l["demande"]) if l["demande"] else None, json.loads(l["version"])
    if not d:  # une version choisie à la main : elle attend au bout de la file, sans retenir les autres
        await q.rang(l["hash"], 0)
        return maj(l["id"], muet=1)
    journal.info("aucune source, abandonné : %s", v.get("titre"))
    if base.sql("SELECT 1 FROM telechargements WHERE hash=? AND id<>?", l["hash"], l["id"]):  # le même torrent a donné d'autres tomes
        await q.priorite(l["hash"], [k for k, _ in choix], 0)
    else:
        await q.retirer(l["hash"])
    base.executer("DELETE FROM telechargements WHERE id=?", l["id"])
    if d["voulus"] or not d["tomes"]:
        demandes.maj(d["id"], vus=[*d["vus"], l["signature"] or demandes.signature({"titre": v.get("titre"), "taille": v.get("taille")})][-300:])
        demandes.echec(d["id"], json.loads(l["attendus"]))


_taches = set()


async def tour():
    from . import demandes
    actifs = [l for l in base.sql("SELECT * FROM telechargements WHERE etat='telechargement'") if l["id"] not in _en_cours]
    for l in [l for l in actifs if l["hash"].startswith(("direct-", "depot-"))]:
        actifs.remove(l)
        _en_cours.add(l["id"])
        _taches.add(t := asyncio.create_task(recevoir(l)))
        t.add_done_callback(_taches.discard)
    if not actifs:
        return
    patience = base.lire("rythme")["muet"] * 3600
    async with qbit.Client() as q:
        infos = await q.infos(*{l["hash"] for l in actifs})
        for l in actifs:
            t = infos.get(l["hash"])
            if not t:
                if time.time() - l["cree"] > 90:
                    maj(l["id"], etat="erreur", message="ce torrent n'est plus dans qBittorrent")
                    _rate(l)
                continue
            if t["state"] in ("error", "missingFiles"):
                maj(l["id"], etat="erreur", message="qBittorrent signale une erreur sur ce torrent")
                _rate(l)
                continue
            f = await q.fichiers(l["hash"])
            voulus = json.loads(l["fichiers"]) if l["fichiers"] else None
            avec = [(x.get("index", k), x) for k, x in enumerate(f) if (x.get("index", k) in voulus if voulus is not None else x.get("priority", 1))]
            choix = [x for _, x in avec]
            taille = sum(x["size"] for x in choix)
            p = sum(x["size"] * x["progress"] for x in choix) / taille if taille else 0
            if choix and all(x["progress"] >= 1 for x in choix) and t["state"] in qbit.FINIS:
                _en_cours.add(l["id"])
                asyncio.create_task(ranger(l, t, f))
                continue
            attente = {"metaDL": "Lecture du torrent", "stalledDL": "Aucun seed ne répond pour l'instant", "queuedDL": "En file d'attente",
                       "stoppedDL": "En pause dans qBittorrent", "pausedDL": "En pause dans qBittorrent", "moving": "Déplacement"}.get(t["state"], "")
            vit, ici = t.get("dlspeed") or 0, time.time()
            avance = p > l["progres"] + 5e-5 or t["state"] not in ("stalledDL", "metaDL", "downloading", "forcedDL", "forcedMetaDL")  # en file ou en pause, ce n'est pas la faute des sources
            depuis, vierge = ici - (l["bouge"] or l["cree"]), l["progres"] <= 5e-4 and bool(l["signature"])
            if avance:
                _silences.pop(l["id"], None)
                _mieux.discard(l["id"])
            elif not l["muet"]:
                debut = _silences.setdefault(l["id"], time.monotonic())
                observe = time.monotonic() - debut
                if l["id"] in _mieux or depuis > (min(patience, JAMAIS) if vierge else patience) and observe >= SURSIS:
                    _mieux.discard(l["id"])
                    await _abandonner(q, l, avec)
                    continue
                if vierge and l["demande"] and l["remplace"] == "{}" and depuis > DOUTE and observe >= REGARD and l["id"] not in _regardes:
                    _regardes.add(l["id"])
                    _taches.add(t2 := asyncio.create_task(_regarder(l)))
                    t2.add_done_callback(_taches.discard)
            if l["muet"] and not avance:
                attente = f"Aucun seed depuis {demandes.duree_txt(depuis)}"
            maj(l["id"], progres=round(min(p, 0.999), 4), message=attente or (f"{vit / 1e6:.1f} Mo/s" if vit > 5e4 else ""), **({"bouge": ici, "muet": 0} if avance else {}))


async def boucle():
    for l in base.sql("SELECT id FROM telechargements WHERE etat='preparation'"):
        n = base.sql("SELECT chutes FROM telechargements WHERE id=?", l["id"])[0]["chutes"] + 1
        maj(l["id"], chutes=n, **({"etat": "telechargement"} if n < 3 else {"etat": "erreur", "message": "Ce fichier fait tomber Tomarr quand il le prépare. Essaie une autre version."}))  # coupé pendant le rangement : on recommence, mais pas sans fin
    base.executer("DELETE FROM colis WHERE telechargement NOT IN (SELECT id FROM telechargements)")
    encore = {f"direct-{l['id']}" for l in base.sql("SELECT id FROM telechargements WHERE etat='telechargement' AND hash LIKE 'direct-%'")}

    def menage():
        for p in fichiers.dossier_temp().glob("direct-*"):
            if p.name not in encore:
                shutil.rmtree(p, ignore_errors=True)
        for p in base.BOOKDROP.glob(".tomarr-*.part"):
            p.unlink(missing_ok=True)
    from . import apports
    await asyncio.to_thread(menage)
    propre = 0
    while True:
        try:
            await tour()
            if time.monotonic() > propre:
                propre = time.monotonic() + 3600
                await asyncio.to_thread(apports.menage)
        except qbit.Erreur as e:
            journal.warning("%s", e)
        except Exception:
            journal.exception("suivi")
        await asyncio.sleep(4)
