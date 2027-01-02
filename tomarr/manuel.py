"""La recherche à la main : tes mots sur toutes tes sources, et pour chaque version trouvée l'œuvre qu'elle contient vraiment."""
import asyncio
import collections
import contextlib
import logging
import re
import secrets

from . import adultes, avoir, bibliotheque, demandes, homonymie, indexeurs, lots, pistes, regles, sources
from .fichiers import ext, utile
from .texte import au_titre, titres_propres, tome_nomme, DESSINES, EXT_AUDIO, EXT_BD, EXT_LIVRE, ILLUSTRE, TEXTE_SEUL, cle_serie, couverture, est_chapitre, est_roman, lire_version, memes_plumes, mots, nom_probable, nombre, norm, noter, numero_fichier, titre_court

journal = logging.getLogger("tomarr")
RE_TOME_FIN = re.compile(r"(?<!\s)\s++(?P<mot>(?:tomes?|volumes?|vol\.?|t|#|n[°º])\s*+)?0*(?P<n>\d{1,3}(?:[.,]5)?)\s*+$", re.I)
RE_AUDIO = re.compile(r"\b(?:livres? audio|audio ?books?|audio ?livres?|lu par|read by|unabridged|\d+ ?kbps|mp3|m4b|flac)\b", re.I)
RE_DESSIN = re.compile(r"\b(?:mangas?|manhwas?|manhuas?|scans?|bds?|bandes? dessin[ée]es?|comics?|webtoons?)\b", re.I)
RE_ROMAN = re.compile(r"\b(?:romans?|(?:light ?)?novels?|LNs?)\b", re.I)
RE_HORS_SERIE = re.compile(r"(?<![a-z])(?:t?hs ?\d*|hors[ ._-]*s[ée]ries?|art ?books?|guide ?books?|fan ?books?)(?![a-z])", re.I)
RE_CHAPITRE_NU = re.compile(r"[\s–-]+(?!(?:19|20)\d\d\b)0*\d{2,4}(?:\.\d)?$")
RE_SORTE = re.compile(rf"{RE_AUDIO.pattern}|{RE_DESSIN.pattern}|{RE_ROMAN.pattern}|\bvols?\b|\be-?books?\b|[(){{}}\[\]]", re.I)


def decouper(texte):
    """« Overlord T5 » : le nom à demander aux sites, le tome voulu, et la question exacte quand un site coupe sa liste.
    Le numéro ne fait pas partie de la question : sur un site, le tome 5 se trouve souvent dans « T01 à T18 »."""
    t = " ".join((texte or "").split())[:200]
    m = RE_TOME_FIN.search(t)
    if not m or not mots(t[:m.start()]):
        return t, None, None
    nom, n = t[:m.start()].strip(" ,:-"), nombre(m["n"].replace(",", "."))
    return nom, n, f"{nom} T{n:02}" if m["mot"] and isinstance(n, int) else t


def genres_de(titre, v, taille, cats=()):
    """Ce que cette version peut être, du plus probable au moins probable : un CBR n'est pas un roman, et trois mégaoctets d'EPUB ne sont pas un manga."""
    f, p = set(v["formats"]), v["tomes"] or v["chapitres"]
    if f and f <= set(EXT_AUDIO) or RE_AUDIO.search(titre) or cats and all(3000 <= c < 4000 for c in cats):
        return ("audio",)
    if f & {"cbz", "cbr", "cb7"}:
        return DESSINES
    if est_roman(v, taille):
        return ("livre",)
    chapitre = not v["tomes"] and (v["chapitres"] or not f and RE_CHAPITRE_NU.search(nom_probable(titre)))  # « Berserk 364 »
    leger = taille and not chapitre and taille / (max(1, round(p[1] - p[0]) + 1) if p else 1) < (ILLUSTRE if f and f <= {"epub", "azw3", "azw", "mobi", "fb2"} else TEXTE_SEUL)
    if not RE_DESSIN.search(titre) and (leger or RE_ROMAN.search(titre)):
        return ("livre", *DESSINES)
    return (*DESSINES, "livre")


def ressemble(nom, o):
    """À quel point cette œuvre porte ce nom : 3 le même, 2 un autre de ses noms, moins quand il n'en est qu'une partie."""
    c, noms = cle_serie(nom), [n for n in (o.get("serie"), o.get("titre"), titre_court(o.get("titre"))) if n]
    if c in {cle_serie(n) for n in noms}:
        return 3
    if c in {cle_serie(n) for n in o.get("alias") or []}:
        return 2
    return max((min(couverture(nom, n), couverture(n, nom)) + couverture(n, nom) / 4 for n in [*noms, *(o.get("alias") or [])]), default=0)


def _cle(o):
    seul = o["genre"] in ("livre", "audio") and not o.get("est_serie")
    return o["genre"], cle_serie(o.get("serie") if o.get("est_serie") else o["titre"]), " ".join(sorted(norm(o["auteurs"][0]).split())) if seul and o.get("auteurs") else ""


def a_juger(o):
    """L'œuvre telle qu'on la confronte au nom d'une version."""
    return {**regles.voulue(o), "numero": o["numero"] if o["genre"] == "audio" else None, "sous_titre": ""}


def placer(b, oeuvres, gouts, epinglee=None, demandees=()):
    """L'œuvre que contient cette version, et comment elle s'y range : {oeuvre, …ce qu'en dit noter}. None quand aucune ne convient."""
    v, mieux = lire_version(b["titre"]), None
    ordre, lot = genres_de(b["titre"], v, b["taille"], b.get("cats") or ()), bool(v["tomes"] or v["chapitres"] or v["integrale"])
    nu = RE_SORTE.sub(" ", nom_probable(b["titre"])).strip()
    nus = {cle_serie(nu), cle_serie(RE_CHAPITRE_NU.sub("", nu))} - {""}
    for rang, (k, o) in enumerate(oeuvres):
        if o["genre"] not in ordre or b.get("fiche") and homonymie.autres(o, b["fiche"], [o.get("serie") or o["titre"], *(o.get("alias") or [])]):
            continue
        audio = o["genre"] == "audio"
        nomme = audio and len(mots(o["titre"])) > 2 and couverture(titre_court(o["titre"]), b["titre"]) == 1
        if audio and v["tomes"] and not nomme and (o["numero"] is None or couverture(o["serie"] or "", b["titre"]) < 0.75):
            continue  # « Overlord Volume 01 (Audiobook) » n'est pas le livre seul qui s'appelle « Overlord »
        r = noter(b["titre"], b["sources"], b["taille"], {**o, "serie": None, "numero": None} if audio and (nomme or not v["tomes"]) else o, b.get("langue_site"), gouts(o["genre"]))
        sien = avoir.famille(o["genre"]) == avoir.famille(ordre[0])
        if not r["correspond"] and sien and not audio and nus & {cle_serie(n) for n in [o.get("serie") or o["titre"], *(o.get("alias") or [])]}:
            r["correspond"], r["doute"] = True, None  # « [Grunbeld] Overlord v01-16 (Manga) » : sans le nom de l'équipe ni celui du rayon, c'est bien elle
        if not r["correspond"] and not r["doute"] and sien and not audio and v["tomes"] and o.get("est_serie") and " - " in nu and couverture((o.get("auteurs") or [""])[0], b["titre"]) == 1 \
                and cle_serie(nu.split(" - ")[0]) in {cle_serie(n) for n in [o.get("serie") or o["titre"], *(o.get("alias") or [])]}:
            r["correspond"] = True  # « Overlord - Le Roi Mort-Vivant - T01 - Kugane Maruyama » : la série, puis le titre du tome, et l'auteur le confirme
        if not r["correspond"] and not r["doute"]:
            continue
        cle = (r["correspond"], sien, k == epinglee, bool(o.get("est_serie") or audio and o.get("serie")) or not lot, round(couverture(o.get("serie") or titre_court(o["titre"]), b["titre"]), 1), k in demandees, r["note"], -rang)
        if mieux is None or cle > mieux[0]:
            mieux = cle, k, r
    return mieux and (mieux[0], {"oeuvre": mieux[1], **{x: mieux[2][x] for x in ("correspond", "doute", "tomes", "chapitres", "langue", "integrale", "formats", "note", "rang", "ecarte")}})


def nom_commun(nom, titre):
    """Le début de ce titre, quand c'est ce nom : « Harry Potter », dans « Harry Potter à l'école des sorciers »."""
    m = (titre or "").split()
    return next((" ".join(m[:k]).strip(" :,.-–") for k in range(1, len(m) + 1) if norm(" ".join(m[:k])) == norm(nom)), None) if nom else None


def suite_de(nom, o):
    """Des romans qu'un catalogue vend un par un sans dire qu'ils se suivent : leur série porte leur nom commun."""
    return {**o, "id": "serie:" + o["id"].removeprefix("serie:"), "titre": nom, "serie": nom, "est_serie": True, "numero": None, "isbn13": None, "asin": None, "resume": "", "pages": None, "date": None}


async def _catalogue(nom, genre):
    async for r in sources.chercher(nom, genre or "tout"):
        yield [o for l in r["rayons"].values() for o in l]


async def chercher(texte, genre="", oeuvre=None):
    """Rend au fil de l'eau ce que trouvent les sites, et l'œuvre de chaque version à mesure que les catalogues répondent."""
    nom, numero, precis = decouper(texte)
    if sources.identifiant(texte):  # un ISBN ne se cherche pas sur un site : le titre du livre, si
        with contextlib.suppress(Exception):
            async for r in sources.chercher(texte):
                if l := [o for g in r["rayons"].values() for o in g]:
                    oeuvre = oeuvre or l[0]
                    nom, numero, precis = l[0]["serie"] or titre_court(l[0]["titre"]), l[0]["numero"], None
                    break
    yield {"type": "question", "nom": nom, "numero": numero}
    boite, regle, x = asyncio.Queue(), {}, adultes.ouvert()
    gouts = lambda g: regle.setdefault(g, regles.pour(g))
    connues, jugees, brutes, places, dites, epinglee, demandees = {}, [], {}, {}, set(), None, set()

    def ajouter(l):
        """Les œuvres que l'on ne connaissait pas encore. Un tome seul compte pour sa série."""
        neuves = []
        for o in l:
            if not adultes.visible(o, x) or genre and o["genre"] != genre:
                continue
            o = demandes.en_serie(sources.nom_appris(o))[0]
            c = _cle(o)
            if c in connues:
                if o["image"] and not connues[c][1]["image"]:
                    connues[c][1]["image"] = o["image"]
                continue
            connues[c] = (f"o{len(connues)}", o)
            neuves.append((connues[c][0], a_juger(o)))
        jugees.extend(neuves)
        return neuves

    def situer(ids, oeuvres):
        """Confronte ces versions à ces œuvres. Rend celles qui changent de place."""
        r = {}
        for i in ids:
            p = placer(brutes[i], oeuvres, gouts, epinglee, demandees)
            if p and (i not in places or p[0][:-1] > places[i][0][:-1]):
                places[i] = p
                r[i] = p[1]
        return r

    def suites(changees):
        """Les œuvres dont le navigateur n'a pas encore la fiche."""
        neuves = {p["oeuvre"] for p in changees.values()} - dites
        dites.update(neuves)
        par = dict(connues.values())
        for i, p in changees.items():
            if i in indexeurs.VERSIONS:
                indexeurs.VERSIONS[i].update({k: p[k] for k in ("tomes", "chapitres", "langue", "integrale", "formats")}, pour=par[p["oeuvre"]])
        return {k: {**par[k], "ressemble": round(ressemble(nom, par[k]), 2)} for k in neuves}

    async def deduire():
        """Ce que les catalogues ne disent pas : le roman d'un manga du même nom, et une suite de romans qu'ils vendent un par un."""
        par, romans, lot, tomes = dict(connues.values()), collections.Counter(), False, {}
        voix = {cle_serie(o["serie"]): o for o in par.values() if o["genre"] == "audio" and o.get("serie") and o["numero"] is not None}
        dessinees = [(k, o) for k, o in par.items() if o["genre"] in DESSINES and o.get("est_serie")]
        seuls = [o for o in par.values() if o["genre"] == "livre" and not o.get("est_serie") and nom_commun(nom, o["titre"]) and o["auteurs"]]
        for i, b in brutes.items():
            v, p = lire_version(b["titre"]), places.get(i)
            sorte = genres_de(b["titre"], v, b["taille"], b.get("cats") or ())[0]
            if sorte == "audio" and not p and (b["taille"] or 0) > 30e6 and (f := voix.get(cle_serie(nom))) and couverture(nom, b["titre"]) == 1 and (not v["tomes"] or v["tomes"][0] == v["tomes"][1]):
                t = pistes.titre(b["titre"], f["serie"], f["auteurs"])  # le tome 6 en audio, que les catalogues n'ont pas cité parmi les vingt premiers
                if t or v["tomes"]:
                    tomes.setdefault((norm(t), v["tomes"] and v["tomes"][0], v["langue"] if v["langue"] in ("fr", "en") else None), (f, t, b["titre"]))
            if sorte != "livre":
                continue
            o = par[p[1]["oeuvre"]] if p else None
            if o and o["genre"] == "livre":
                lot |= not o.get("est_serie") and bool(v["tomes"] or v["integrale"]) and couverture(nom, b["titre"]) == 1
            elif k := p[1]["oeuvre"] if o and o.get("est_serie") else next((k for k, o in dessinees if ressemble(nom_probable(b["titre"]), o) >= 2), None):
                romans[k] += 1
        r = [await roman_de(par[k]) for k, _ in romans.most_common(2)] if genre in ("", "livre") else []
        if lot and seuls:
            auteur = collections.Counter(norm(o["auteurs"][0]) for o in seuls).most_common(1)[0][0]
            o = max((o for o in seuls if norm(o["auteurs"][0]) == auteur), key=lambda o: bool(o["image"]))
            r.append(suite_de(nom_commun(nom, o["titre"]), o))
        place = asyncio.Semaphore(4)

        async def tome(n, langue, f, t, version):
            if o := await _fiche_audio(t, n, f["serie"], (f["auteurs"] or [""])[0], langue, version, place):
                n = n if n is not None else o["numero"]
                return {**o, "serie": f["serie"], "numero": n} if n is not None and (couverture(f["serie"], o["titre"]) == 1 or cle_serie(o["serie"] or "") == cle_serie(f["serie"])) else o
        return r + [o for o in await asyncio.gather(*(tome(n, langue, *x) for (_, n, langue), x in list(tomes.items())[:16])) if o]

    async def ecouter(quoi, flux):
        try:
            async for e in flux:
                await boite.put((quoi, e))
        except Exception as e:
            journal.warning("recherche à la main, %s : %s", quoi, type(e).__name__)
        await boite.put((quoi, None))

    if oeuvre:
        ajouter([oeuvre])
        epinglee = next(iter(connues.values()))[0] if connues else None
    demandees.update(k for k, _ in ajouter([{**d["oeuvre"]} for d in demandes.partagees() if ressemble(nom, d["oeuvre"]) >= 1]))
    question = indexeurs.requetes({"serie": nom}, None) or nom
    taches = [asyncio.create_task(ecouter("sites", indexeurs.fouiller(question, precis, genre))), asyncio.create_task(ecouter("catalogues", _catalogue(nom, genre)))]
    try:
        reste = len(taches)
        while reste:
            quoi, e = await boite.get()
            if e is None:
                reste -= 1
                continue
            if quoi == "catalogues":
                neuves = ajouter(e)
                changees = await asyncio.to_thread(situer, list(brutes), neuves) if neuves and brutes else {}
                if changees:
                    if o := suites(changees):
                        yield {"type": "oeuvres", "oeuvres": o}
                    yield {"type": "places", "places": changees}
                continue
            if "total" in e:
                yield {"type": "debut", "total": e["total"]}
                continue
            l = {}
            for b in e["versions"]:
                if b["lien"] and adultes.version_visible(b["titre"], {}, x):
                    l[secrets.token_urlsafe(9)] = b
            brutes.update(l)
            changees = await asyncio.to_thread(situer, list(l), list(jugees)) if l else {}
            dehors = [indexeurs.presenter(i, b, e["source"], e["site"]) for i, b in l.items()]
            if o := suites(changees):
                yield {"type": "oeuvres", "oeuvres": o}
            yield {"type": "indexeur", "nom": e["nom"], "erreur": e.get("erreur"), "versions": [{**v, **changees.get(v["id"], {})} for v in dehors]}
        if neuves := ajouter(await deduire()):
            changees = await asyncio.to_thread(situer, list(brutes), neuves)
            if o := suites(changees):
                yield {"type": "oeuvres", "oeuvres": o}
            if changees:
                yield {"type": "places", "places": changees}
    finally:
        for t in taches:  # la page est fermée : inutile de continuer à questionner les sites
            t.cancel()


# ---------- ce que l'on prend ----------
def _livres(v, indices=None):
    """Les fichiers de cette version qui sont des livres, parmi ceux que l'on garde."""
    return [f for f in v["contenu"]["fichiers"] or [] if not f["bourrage"] and utile(f["nom"]) and ext(f["nom"]) in (*EXT_BD, *EXT_LIVRE) and (indices is None or f["index"] in indices)]


def _du_roman(v, o, indices=None):
    """Ses fichiers sont-ils ceux d'un roman ? Leur format et leur poids passent avant ce que dit son nom : « Overlord v01-16 [Yen Press] » tait que ce sont des EPUB."""
    l = _livres(v, indices)
    x = {"formats": sorted({ext(f["nom"]) for f in l}), "tomes": [1, len(l)], "chapitres": None} if l else v
    return est_roman(x, sum(f["taille"] for f in l) if l else v.get("taille"), o["genre"], v.get("titre") or "")


def numeros(l, o, tomes=()):
    """Le tome de chacun de ces fichiers : {rang: numéro ou None}. Comme au rangement, un titre reconnu passe avant un numéro."""
    serie, l = o.get("serie") or o["titre"], [n.split("/")[-1] for n in l]
    r = {k: (n.rsplit(".", 1)[0], numero_fichier(n, serie, o["genre"])) for k, n in enumerate(l) if o["genre"] == "webtoon" or not est_chapitre(n)}
    return {**dict.fromkeys(range(len(l))), **(au_titre(r, tomes, serie, o.get("auteurs") or ()) if tomes else {k: n for k, (_, n) in r.items()})}


def portee(v, o, numero=None, indices=None, tomes=()):
    """Ce qu'apporte une version choisie à la main : (le numéro à donner à un fichier seul, les tomes qu'elle contient).
    Son nom et ceux de ses fichiers passent avant la page d'où on l'a prise : « Overlord T1 à T18 », prise depuis le tome 5, n'est pas le tome 5."""
    if not o.get("est_serie") or o["genre"] == "audio":
        return numero, set()
    webtoon = o["genre"] == "webtoon"
    dit = v.get("tomes") or (v.get("chapitres") if webtoon else None)
    noms = [f["nom"].split("/")[-1] for f in _livres(v, indices)]
    if len(noms) > 1:
        return None, {n for n in numeros(noms, o, tomes).values() if n is not None}
    if noms and not webtoon and est_chapitre(noms[0]):
        return None, set()  # le chapitre d'un manga n'est pas un tome
    dedans = lire_version(noms[0].rsplit(".", 1)[0])["tomes"] if noms else None
    if dit and dit[0] == dit[1]:
        n = dit[0]
    elif dedans and dedans[1] > dedans[0]:  # « Overlord vol 01-19.rar » : dix-neuf tomes dans une seule archive, pas le premier
        return None, set(range(int(dedans[0]), int(dedans[1]) + 1))
    elif noms and (n := numeros(noms, o, tomes)[0]) is not None:
        pass
    elif dit:  # un seul fichier pour plusieurs tomes, ou un contenu que l'on ne voit pas encore
        return None, set() if noms else set(range(int(dit[0]), int(dit[1]) + 1))
    elif v.get("integrale") or v.get("chapitres") or RE_HORS_SERIE.search(f"{v.get('titre') or ''} {noms[0] if noms else ''}"):
        return None, set()
    else:
        n = numero  # rien ne dit lequel : la page ouverte est la seule indication
    return n, set() if n is None else {n}


def sans_fiche(v, titre, genre):
    """L'œuvre telle que tu la nommes, quand aucun catalogue ne la connaît."""
    titre = " ".join((titre or "").split())[:200]
    serie = genre != "audio" and bool(v.get("tomes") or v.get("chapitres") or v.get("integrale"))
    return sources.oeuvre(id="main:" + secrets.token_hex(6), source="Lien", genre=genre, titre=titre, serie=titre if serie else None, est_serie=serie)


async def roman_de(o):
    """Le roman qui porte le nom de cette série dessinée : « Overlord » existe sous les deux formes. À défaut d'une fiche, le même nom, chez les livres."""
    nom, l = o.get("serie") or o["titre"], []
    with contextlib.suppress(Exception):
        async with asyncio.timeout(9):
            async for r in sources.chercher(nom, "livre"):
                l = r["rayons"].get("livre") or l
    cles, auteurs = {cle_serie(n) for n in [nom, *(o.get("alias") or [])]}, {frozenset(norm(a).split()) for a in o.get("auteurs") or []}
    for x in l:
        x = demandes.en_serie(x)[0]
        if cle_serie(x["serie"] or x["titre"]) in cles and (not auteurs or not x["auteurs"] or auteurs & {frozenset(norm(a).split()) for a in x["auteurs"]}):
            return x
    return sources.oeuvre(id="roman:" + (o.get("id") or secrets.token_hex(6)), source="Tomarr", genre="livre", **{k: o.get(k) for k in ("titre", "serie", "est_serie")}, auteurs=(o.get("auteurs") or [])[:1], alias=o.get("alias") or [], langue=o.get("langue") or "fr")


def _rangees(genre):
    """Les séries que tu ranges déjà : {clé: (nom, auteurs)}."""
    f, r = avoir.famille(genre), {}
    for x in bibliotheque.index().get("fiches") or []:
        if x["sorte"] == f and x.get("nom_serie"):
            for c in lots.cles(x["nom_serie"]):
                r.setdefault(c, (x["nom_serie"], x["auteurs"]))
    return r


def ailleurs(v, o, tomes=()):
    """Les fichiers d'une autre série, quand ce lot en réunit plusieurs : {index: le nom de cette série}. Un titre reconnu dans la liste des tomes passe avant."""
    o = o and demandes.en_serie(o)[0]
    if not o or not o.get("est_serie") or o["genre"] == "audio" or not (l := {f["index"]: f["nom"] for f in _livres(v)}):
        return {}
    serie, nus = o.get("serie") or o["titre"], {k: n.split("/")[-1] for k, n in l.items()}
    hors = lots.etrangers(l, {k: numero_fichier(n, serie, "livre") for k, n in nus.items() if o["genre"] == "webtoon" or not est_chapitre(n)}, o)
    dits = au_titre({k: (nus[k].rsplit(".", 1)[0], None) for k in hors}, tomes, serie, o.get("auteurs") or ()) if hors and tomes else {}
    chez = _rangees(o["genre"]) if hors else {}
    return {k: next((chez[c][0] for c in lots.cles(n) if c in chez), n) for k, n in hors.items() if dits.get(k) is None}


async def _serie_nommee(nom, o, place):
    """L'œuvre d'une autre série du lot : celle que tu demandes déjà, celle d'un catalogue, à défaut le nom qu'écrit le fichier."""
    nom = " ".join(RE_SORTE.sub(" ", nom).split()).strip(" -–:") or nom
    if lots.cles(nom) & lots.cles(o.get("serie") or o["titre"]):
        return o  # « Overlord light novel », à côté du manga
    return await _serie_connue(nom, o, place)


async def _serie_connue(nom, o, place, attente=8):
    c, f = lots.cles(nom), avoir.famille(o["genre"])
    est = lambda x: x.get("est_serie") and avoir.famille(x["genre"]) == f and c & lots.cles(x.get("serie") or x["titre"])
    if d := next((d for d in demandes.partagees() if est(d["oeuvre"])), None):
        return dict(d["oeuvre"])
    chez = next((x for k, x in _rangees(o["genre"]).items() if k in c), None)
    with contextlib.suppress(Exception):
        async with place, asyncio.timeout(attente):
            async for l in _catalogue(nom, o["genre"]):
                if x := next((y for y in (demandes.en_serie(sources.nom_appris(x))[0] for x in l) if est(y)), None):
                    return {**x, "alias": [*(x.get("alias") or []), chez[0]]} if chez and chez[0] not in (x.get("alias") or []) else x
    nom, auteurs = chez or (nom, [])
    return sources.oeuvre(id="lot:" + norm(nom), source="Tomarr", genre=o["genre"], titre=nom, serie=nom, est_serie=True, auteurs=auteurs, langue=o.get("langue"))


async def suite_du_lot(o, noms, version=""):
    """« Les aventures de Tintin - L'intégrale », prise depuis la page d'un seul album, arrive en vingt-quatre fichiers numérotés : ce sont les tomes de sa série.
    `noms` : leurs chemins dans le lot. Rend (la série, ses tomes), ou None si rien ne le prouve : il faut son nom dans chaque chemin, des numéros qui se suivent sous son nom, ou des titres que le catalogue connaît."""
    if o["genre"] not in DESSINES or o.get("est_serie") or o.get("serie") or len(noms) < 2:
        return None
    for nom in dict.fromkeys(n for n in (sources.RE_ENTIER.sub("", o["titre"]).strip(), nom_probable(version)) if cle_serie(n)):
        nums = [n for n in numeros(noms, {**o, "serie": nom}).values() if n is not None]
        if len(set(nums)) < 2 or len(nums) < .8 * len(noms):
            continue
        s = await _serie_connue(nom, o, asyncio.Semaphore(1), 25)
        if s["id"].startswith("lot:"):  # aucun catalogue ne la connaît : elle garde la signature et le visage de l'album
            s = suite_de(s["serie"], {**o, "auteurs": s["auteurs"] or o["auteurs"]})
        if not memes_plumes(o["auteurs"], s["auteurs"]):
            continue
        tomes = await tomes_de(s, 30)
        titres = titres_propres(tomes, s["serie"] or s["titre"], s["auteurs"])
        dits = numeros(noms, s, tomes)
        justes = sum(dits[k] is not None and dits[k] == tome_nomme(n.split("/")[-1].rsplit(".", 1)[0], tomes, s["serie"] or s["titre"], s["auteurs"], titres) for k, n in enumerate(noms)) if titres else 0
        if all(couverture(nom, n) == 1 for n in noms) or couverture(nom, version) == 1 and sorted(nums) == list(range(1, len(nums) + 1)) or justes > 1 and 2 * justes >= len(noms):
            return s, tomes
    return None


async def _partager(v, o, indices, tomes):
    """Ce que l'on prend, série par série : [(œuvre, ses fichiers)]. Une seule part, le cas ordinaire, n'est pas triée."""
    serie = demandes.en_serie(o)[0]
    if not v["contenu"]["fichiers"] or not (hors := await asyncio.to_thread(ailleurs, v, serie, tomes)):
        return [(o, indices)]
    if not tomes:
        hors = await asyncio.to_thread(ailleurs, v, serie, await tomes_de(serie))
    pris, par = [f["index"] for f in v["contenu"]["fichiers"] if indices is None or f["index"] in indices], {}
    for i in pris:
        if i in hors:
            par.setdefault(hors[i], []).append(i)
    if not par:
        return [(o, indices)]
    siens, place = [i for i in pris if i not in hors], asyncio.Semaphore(4)
    autres = await asyncio.gather(*(_serie_nommee(n, serie, place) for n in par))
    return [*([(o, siens)] if _livres(v, siens) else []), *zip(autres, par.values())]


async def viser(v, o, numero, indices=None, tomes=()):
    """Sous quelle œuvre et sous quels tomes ranger ce que tu prends : (œuvre, numéro d'un fichier seul, tomes apportés, liste des tomes connus)."""
    if o["genre"] in DESSINES and _du_roman(v, o, indices):
        o, numero, tomes = await roman_de(o), None, ()
    if o["genre"] == "livre" and not o.get("est_serie") and not o.get("serie") and len(_livres(v, indices)) > 1:  # sept romans pris depuis la page d'un seul
        noms = [nom_probable(v.get("titre") or v["contenu"]["nom"])]
        if n := next((n for x in [*noms, *noms[0].split(" - ")] if (n := nom_commun(x, o["titre"]))), None):
            o, numero, tomes = suite_de(n, o), None, ()
    serie, seul = demandes.en_serie(o)
    tomes = tomes or await tomes_de(serie)
    if seul:  # la page d'un seul tome : la version peut en contenir d'autres
        n, dedans = portee(v, serie, seul[0], indices, tomes)
        if dedans == {seul[0]}:
            return o, seul[0], dedans, tomes
        o, numero = serie, n
    else:
        numero, dedans = portee(v, o, numero, indices, tomes)
    return o, numero, dedans, list(tomes)


async def parts(v, o, numero=None, indices=None, tomes=()):
    """Tout ce que l'on prend, chaque série à son nom : [(ce qu'en dit `viser`, ses fichiers)]. Dans « Lanfeust Univers de Troy », les Trolls vont chez les Trolls."""
    place = asyncio.Semaphore(4)

    async def une(x, i):
        async with place:
            return await viser(v, x, numero if x is o else None, i, tomes if x is o else ()), i
    return await asyncio.gather(*(une(*x) for x in await _partager(v, o, indices, tomes)))


def attendus(d, numero, dedans):
    """Les tomes demandés que cette version doit apporter."""
    if not d:
        return []
    return sorted({n for n in d["voulus"] if n in dedans} | ({numero} if numero is not None else set()))


async def tomes_de(o, attente=6):
    """Les tomes qu'un catalogue donne à cette série, s'il répond dans ce temps : leur titre dit parfois mieux que leur numéro quel tome c'est."""
    if o and o.get("est_serie") and o["genre"] != "audio":
        with contextlib.suppress(Exception):
            return (await asyncio.wait_for(sources.fiche(o, patience=attente / 2), attente))[1]
    return []


async def cible(v):
    """L'œuvre sous laquelle cette version sera rangée : la même que celle de `viser`, avant d'avoir choisi ses fichiers."""
    o = v.get("pour")
    return await roman_de(o) if o and o["genre"] in DESSINES and _du_roman(v, o) else o


# ---------- les lots de livres audio ----------
def _du_lot(v, o):
    """(les fichiers audio de cette version, le nom de la série qu'ils forment, ses livres : [{titre, numero, index}])."""
    l = [f for f in v["contenu"]["fichiers"] or [] if not f["bourrage"] and utile(f["nom"]) and ext(f["nom"]) in EXT_AUDIO]
    auteurs = o.get("auteurs") or []
    plumes = {m for a in auteurs for m in norm(a).split()} | {"".join(m for m in norm(a).split() if len(m) == 1) for a in auteurs}
    serie = o.get("serie") or " ".join(m for m in RE_SORTE.sub(" ", nom_probable(v.get("titre") or "")).split() if not norm(m) or norm(m) not in plumes).strip(" -–,")
    r = pistes.livres([f["nom"] for f in l], serie, v.get("tomes"), auteurs)
    return l, serie, [{"titre": x["titre"], "numero": x["numero"], "index": [l[k]["index"] for k in x["rangs"]], "taille": sum(l[k]["taille"] for k in x["rangs"])} for x in r]


def _le_meme(o, x):
    """Ce livre du lot est-il celui de la page ouverte ? Le même numéro ne suffit pas : « The Philosopher's Stone » n'est pas « L'École des sorciers »."""
    dit = [couverture(o["titre"], x["titre"]), couverture(x["titre"], titre_court(o["titre"]))] if x["titre"] else []
    return bool(dit) and min(dit) >= .99 or x["numero"] is not None and x["numero"] == o.get("numero") and (not dit or max(dit) >= .99)


async def _fiche_audio(titre, numero, serie, auteur, langue, version, place):
    """La fiche d'un livre audio que seuls son dossier ou son numéro nomment. À titre égal, la bonne langue, puis la voix que dit la version."""
    voulus, complet = set(norm(auteur).split()), f"{serie} {titre}"

    def bon(y):
        if voulus and not voulus <= {m for a in y["auteurs"] for m in norm(a).split()}:
            return False
        return titre and min(couverture(titre, y["titre"]), couverture(titre_court(y["titre"]), complet)) >= .99 or numero is not None and y["numero"] == numero and cle_serie(y["serie"] or "") == cle_serie(serie)
    for nom in dict.fromkeys(x for x in (titre, f"{serie} {numero:g}" if numero is not None else "") if x):
        l = []
        with contextlib.suppress(Exception):
            async with place:
                l = await asyncio.wait_for(sources.audible(f"{nom} {auteur}", 20, langues=(None, "french", "english")), 6)
        if bons := [y for y in l if bon(y)]:
            return max(bons, key=lambda y: (langue is None or y["langue"] == langue, any(couverture(n, version) == 1 for n in y["lecteurs"]), cle_serie(y["serie"] or "") == cle_serie(serie), -len(mots(y["titre"]))))
    return None


async def livres_audio(v, o, indices=None):
    """Ce que l'on prend d'un lot de livres audio : (la série, [(la fiche d'un livre, ses fichiers)]). Rien quand la version n'est qu'un livre : le cas ordinaire."""
    _, serie, tous = _du_lot(v, o)
    pris = [{**x, "index": y} for x in tous if (y := sorted(i for i in x["index"] if indices is None or i in indices))]
    if not pris:
        return serie, []
    place, auteur, langue = asyncio.Semaphore(4), (o.get("auteurs") or [""])[0], v.get("langue") if v.get("langue") in ("fr", "en") else None

    async def fiche(x, k):
        if _le_meme(o, x) and not o.get("est_serie"):
            return {**o, "serie": o.get("serie") or (serie if x["numero"] is not None else None), "numero": o["numero"] if o.get("numero") is not None else x["numero"]}
        nom = x["titre"] or (f"{serie} T{x['numero']:g}" if x["numero"] is not None else o["titre"])
        y = await _fiche_audio(x["titre"], x["numero"], serie, auteur, langue, v.get("titre") or "", place) if k < 12 else None
        y = y or sources.oeuvre(id=f"audio:{norm(nom)}", source="Tomarr", genre="audio", titre=nom, auteurs=o.get("auteurs") or [], langue=langue or o.get("langue"))
        return {**y, **({"serie": serie, "numero": x["numero"]} if x["numero"] is not None else {})}
    return serie, list(zip(await asyncio.gather(*(fiche(x, k) for k, x in enumerate(pris))), [x["index"] for x in pris]))


def contenu(v, serie="", tomes=(), o=None):
    """Les fichiers d'une version, le tome de chacun, ce que tu as déjà, et sous quelle œuvre ils iront."""
    c, o = v["contenu"], o or v.get("pour")
    ou = {"oeuvre": {k: o[k] for k in ("titre", "serie", "genre")} if o else None}
    if c["fichiers"] is None:
        return {"nom": c["nom"], "fichiers": None, **ou}
    if o and o["genre"] == "audio" and (l := _du_lot(v, o)[2]):  # un livre par ligne, pas ses deux cents pistes
        return {"nom": c["nom"], "fichiers": [{"index": x["index"], "nom": " - ".join(y for y in (f"T{x['numero']:g}" if x["numero"] is not None else "", x["titre"]) if y) or c["nom"], "titre": "", "taille": x["taille"], "chapitre": False, "numero": x["numero"], "tomes": None,
                                               "eu": bool(x["titre"]) and bibliotheque.possede(x["titre"], o.get("auteurs"), "audio"), "voulu": False} for x in sorted(l, key=lambda x: (x["numero"] is None, x["numero"] or 0))], **ou}
    a, d = (demandes.acquis(o), demandes.trouver(o)) if o and o.get("est_serie") else (set(), None)
    serie, r = serie or (o or {}).get("serie") or "", []
    l, hors = [f for f in c["fichiers"] if not f["bourrage"]], ailleurs(v, o, tomes)
    siens = [f for f in l if f["index"] not in hors]
    lus = dict(zip([f["index"] for f in siens], numeros([f["nom"] for f in siens], {**o, "serie": serie or o["titre"]}, tomes).values())) if o and o.get("est_serie") else {}
    eus = {n: demandes.acquis({"genre": o["genre"], "serie": n, "titre": n, "est_serie": True, "auteurs": [], "alias": []}) for n in set(hors.values())}
    for f in l:
        nom, autre = f["nom"].split("/")[-1], hors.get(f["index"])
        n, chap = lus.get(f["index"]), est_chapitre(nom)
        n = numero_fichier(nom, serie, (o or {}).get("genre") or "manga") if n is None and (chap or f["index"] not in lus) else n
        p = lire_version(nom.rsplit(".", 1)[0])["tomes"]
        dedans = {n} if not p or p[0] == p[1] or chap else set(range(int(p[0]), int(p[1]) + 1))  # « Overlord vol 01-19.rar » : dix-neuf tomes dans une seule archive
        r.append({"index": f["index"], "nom": f["nom"], "titre": f.get("titre") or "", "taille": f["taille"], "chapitre": chap, "numero": n if len(dedans) == 1 else None, "tomes": [min(dedans), max(dedans)] if len(dedans) > 1 else None, "serie": autre,
                  "eu": dedans <= (eus[autre] if autre else a) and (not chap or o["genre"] == "webtoon"), "voulu": bool(d and not autre and dedans & set(d["voulus"]))})
    return {"nom": c["nom"], "fichiers": r, **ou}
