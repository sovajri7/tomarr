"""Grimmory : range dans la bibliothèque ce que Tomarr a déposé, et dit exactement ce qu'elle contient."""
import asyncio
import collections
import datetime
import hashlib
import json
import logging
import os
import re
import threading
import time
from pathlib import Path

import httpx

from . import avoir, base, bibliotheque, carnet, classement, couvertures, fichiers, homonymie
from .fichiers import francais
from .texte import DESSINES, EXT_AUDIO, PARLEES, cle_serie, norm, numero_fichier

journal = logging.getLogger("tomarr")
MINUTE = 60
PATIENCE = 12 * MINUTE  # Grimmory cherche en ligne avant de proposer sa fiche : on lui laisse ce temps
ESSAIS = 4
_verrou = threading.RLock()
_session = {"cle": None, "jeton": None, "refus": None}


class Erreur(Exception):
    def __init__(self, texte="", code=0):
        super().__init__(texte)
        self.code = code


class Refus(Erreur):
    """Mauvais identifiants : insister bloquerait le compte un quart d'heure."""


class Absent(Erreur):
    """Il ne répond pas pour l'instant : la même demande passera plus tard."""


class Lent(Absent):
    """Il a reçu la demande et n'a pas répondu à temps : il l'a peut-être faite."""


def actif():
    r = base.lire("grimmory")
    return bool(r["url"] and r["utilisateur"] and r["mdp"])


class Client:
    def __init__(self, reglages=None, session=None):
        self.r = reglages or base.lire("grimmory")
        self.s = _session if session is None else session
        if not (self.r.get("url") and self.r.get("utilisateur") and self.r.get("mdp")):
            raise Erreur("Grimmory n'est pas encore relié")
        self.url = self.r["url"].rstrip("/")
        self.cle = hashlib.sha256(json.dumps([self.url, self.r["utilisateur"], self.r["mdp"]]).encode()).hexdigest()
        self.c = httpx.Client(timeout=30)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.c.close()

    def oublier(self):
        """Pour un essai demandé à la main : on repart d'une vraie connexion."""
        with _verrou:
            self.s.update(cle=None, jeton=None, refus=None)

    def _entrer(self, vieux=None):
        with _verrou:
            if self.s["cle"] == self.cle and self.s["jeton"] != vieux:
                return self.s["jeton"]
            if self.s["refus"] == self.cle:
                raise Refus("Grimmory refuse ces identifiants, corrige-les dans les réglages")
            try:
                r = self.c.post(self.url + "/api/v1/auth/login", json={"username": self.r["utilisateur"], "password": self.r["mdp"]})
            except (httpx.HTTPError, httpx.InvalidURL):
                raise Absent("Grimmory est injoignable, vérifie l'adresse")
            if r.status_code == 429:
                raise Absent("Grimmory bloque la connexion un quart d'heure après trop d'essais")
            if r.status_code in (400, 401, 403):
                self.s["refus"] = self.cle
                raise Refus("identifiants Grimmory refusés")
            try:
                jeton = r.json()["accessToken"] if r.status_code == 200 else None
            except (ValueError, KeyError, TypeError):
                jeton = None
            if not jeton:
                raise Erreur("cette adresse ne répond pas comme Grimmory")
            self.s.update(cle=self.cle, jeton=jeton, refus=None)
            return jeton

    def couverture(self, i):
        """La couverture d'un livre en pleine taille, ou None. Celle d'un livre audio est rangée à part ; la vignette (250 points) ne sert que faute de mieux."""
        for u in ("cover", "audiobook-cover", "thumbnail", "audiobook-thumbnail"):
            try:
                if b := self.appel("GET", f"/media/book/{int(i)}/{u}", brut=True):
                    return b
            except Erreur as e:
                if "404" not in str(e):
                    raise
        return None

    def appel(self, methode, chemin, patience=30, brut=False, **kw):
        jeton = self._entrer()
        for tentative in (1, 2):
            try:
                with carnet.appel("Grimmory") as mesure:
                    r = self.c.request(methode, self.url + "/api/v1" + chemin, timeout=patience, headers={"Authorization": f"Bearer {jeton}"}, **kw)
                    mesure["etat"] = r.status_code
            except httpx.ConnectTimeout:
                raise Absent("Grimmory ne répond plus")
            except httpx.TimeoutException:
                raise Lent("Grimmory met trop de temps à répondre")
            except httpx.HTTPError:
                raise Absent("Grimmory ne répond plus")
            if r.status_code != 401 or tentative == 2:
                break
            jeton = self._entrer(vieux=jeton)  # la session a expiré
        if r.status_code == 403:
            raise Erreur("le compte Grimmory n'a pas ce droit", 403)
        if r.status_code >= 400:
            try:
                detail = str(r.json().get("message") or "")[:200]
            except (ValueError, AttributeError):
                detail = ""
            raise Erreur(f"Grimmory refuse l'opération ({detail or f'erreur {r.status_code}'})", r.status_code)
        if brut:
            return r.content or None
        return r.json() if r.content else None

    def moi(self):
        return self.appel("GET", "/users/me")

    def version(self):
        return (self.appel("GET", "/version") or {}).get("current") or ""

    def bibliotheques(self):
        return [{"id": b["id"], "nom": b["name"], "chemins": [{"id": p["id"], "chemin": p["path"]} for p in b.get("paths") or []],
                 "formats": b.get("allowedFormats") or []} for b in self.appel("GET", "/libraries")]

    def livres(self):
        return self.appel("GET", "/books", patience=120)

    def livre(self, i):
        return self.appel("GET", f"/books/{i}", params={"withDescription": "true"})

    def corriger(self, i, fiche, effacer=()):
        """Ne change que ce qui est donné ; `effacer` vide un champ."""
        return self.appel("PUT", f"/books/{i}/metadata", patience=600, params={"replaceMode": "REPLACE_WHEN_PROVIDED"},
                          json={"metadata": fiche, "clearFlags": {c: True for c in effacer}})

    def relire_depot(self):
        """Fait relire le Bookdrop : ce que Grimmory connaît déjà n'est pas repris."""
        self.appel("POST", "/bookdrop/rescan", patience=60)

    def attente(self):
        """Tout le contenu du dossier de dépôt, page par page."""
        l, page = [], 0
        while True:
            d = self.appel("GET", "/bookdrop/files", patience=60, params={"status": "pending", "page": page, "size": 100})
            l += d.get("content") or []
            page += 1
            if page >= ((d.get("page") or d).get("totalPages") or 1):
                return l

    def finaliser(self, fichier, bib, chemin, fiche):
        d = self.appel("POST", "/bookdrop/imports/finalize", patience=900,
                       json={"selectAll": False, "files": [{"fileId": fichier, "libraryId": bib, "pathId": chemin, "metadata": fiche}]})
        r = (d.get("results") or [{}])[0]
        return bool(d.get("successfullyImported")), r.get("message") or "", r.get("fileName") or ""

    def supprimer(self, livre):
        """Le livre et son fichier."""
        self.appel("DELETE", "/books", patience=60, params={"ids": livre})

    def jeter(self, fichier):
        self.appel("POST", "/bookdrop/files/discard", patience=120, json={"selectAll": False, "selectedIds": [fichier], "excludedIds": []})


# ---------- ce que contient la bibliothèque ----------
def reduire(l):
    """Un livre de Grimmory, réduit à ce qui sert à le reconnaître et à l'ouvrir."""
    m, f = l.get("metadata") or {}, l.get("primaryFile") or {}
    return {"id": l["id"], "bib": l.get("libraryName") or "", "bib_id": l.get("libraryId"), "titre": m.get("title") or "", "sous": m.get("subtitle") or "", "serie": m.get("seriesName") or "", "numero": m.get("seriesNumber"),
            "auteurs": m.get("authors") or [], "isbn": m.get("isbn13") or "", "langue": m.get("language") or "", "genres": m.get("categories") or [], "type": f.get("bookType") or "", "fichier": f.get("fileName") or "",
            "couv": re.sub(r"\D", "", str(m.get("coverUpdatedOn") or m.get("audiobookCoverUpdatedOn") or ""))[:17], "chemin": f.get("filePath") or "", "fid": f.get("id"), "ko": f.get("fileSizeKb"), "ajout": str(l.get("addedOn") or "")[:19],
            "verrou": bool(m.get("coverLocked")), "avis": classement.avis(m), "pages": m.get("pageCount") or 0, "paru": str(m.get("publishedDate") or "")[:10]}


def inventaire(c):
    """Chaque livre de Grimmory. Ceux qui ne font que passer pour être rangés ne comptent pas."""
    return [reduire(l) for l in c.livres() if not ((l.get("primaryFile") or {}).get("fileName") or "").startswith(PASSAGERS)]


# ---------- la fiche donnée à Grimmory ----------
LANGUES = {"fr": ("français", "french", "fr", "fre", "fra"), "en": ("anglais", "english", "en", "eng")}
# un vocabulaire fermé : les fiches d'Amazon rangent « Chainsaw Man » dans « Tronçonneuses » et l'Odyssée dans « Chaussettes classiques homme »
GENRES = [(re.compile(m, re.I), g) for m, g in (
    (r"sh[oōô]u?nen", "Manga shōnen"), (r"seinen", "Manga seinen"), (r"sh[oōô]u?jo", "Manga shōjo"), (r"josei", "Manga josei"),
    (r"^(comics?|bandes? dessin[ée]es?|comics bd|romans? graphiques?)$", "Bande dessinée"), (r"super-?h[ée]ro", "Super-héros"), (r"dark fantasy|fantasy noire", "Dark fantasy"),
    (r"science-?fiction, crime|policier et suspense au|crit|histoire de|histoire des|r[ée]f[ée]rence|courants", ""),  # des rayons, pas des genres
    (r"cyberpunk", "Cyberpunk"), (r"steampunk", "Steampunk"), (r"space opera", "Space opera"), (r"post.?apocaly", "Post-apocalyptique"), (r"dystop", "Dystopie"),
    (r"^zombies?$", "Zombies"), (r"horr(or|eur)|terreur|^gothic$", "Horreur"), (r"\bhumou?r|com[ée]d(y|ie)|satire|humoristique", "Humour"),
    (r"science.?fiction|^sci-?fi$|\bsf\b", "Science-fiction"), (r"fantas(y|tique)", "Fantasy"), (r"supernatural|surnaturel|paranormal", "Surnaturel"),
    (r"arts? martia|martial arts", "Arts martiaux"), (r"tranche de vie|slice of life", "Tranche de vie"), (r"^(manga de )?sports?$", "Sport"),
    (r"mafia", "Mafia"), (r"espion", "Espionnage"), (r"true crime|enqu[êe]te|journalis", "Enquête"), (r"policiers?|polars?|^crime|d[ée]tective|romans? noirs?|fiction criminelle|nordic noir", "Policier"),
    (r"thriller|suspense", "Thriller"), (r"myst(ery|[èe]re)", "Mystère"), (r"^romance|^love$", "Romance"), (r"^dram(a|e)$", "Drame"),
    (r"^aventure|^adventure|mangas? d.aventure", "Aventure"), (r"^action$", "Action"), (r"^(war|guerre)|world war|military", "Guerre"),
    (r"histori(cal|que)s?$", "Historique"), (r"historical (fiction|romance)|(romans?|fiction) historique", "Historique"), (r"^(history|histoire)$|ancient history", "Histoire"),
    (r"^(les )?classi(cs?|ques?)$|classic literature", "Classiques"), (r"^po[ée](sie|try)", "Poésie"), (r"th[ée][âa]tre|^plays$", "Théâtre"), (r"^nouvelles|short stories", "Nouvelles"),
    (r"psycho|psychanal", "Psychologie"), (r"philosoph|^ethics$", "Philosophie"), (r"sagesse|spiritual|religion|mysticisme|tao[ïi]sme|m[ée]ditation", "Spiritualité"),
    (r"^finance|money|monnaie|comptabilit", "Finance"), (r"[ée]conom(y|ie|ics|ique)", "Économie"), (r"entreprise|entrepreneur|business|management|leadership|carri[èe]res", "Entreprise"),
    (r"personal (development|growth)|d[ée]veloppement personnel|self.?help|r[ée]ussite personnelle|productivity", "Développement personnel"),
    (r"vie priv[ée]e|privacy|s[ée]curit[ée] informatique", "Vie privée"), (r"technolog|comput|internet|informatique|hackers", "Technologie"),
    (r"^(popular )?sciences?$|physi(cs|que)|astronom|cosmolog", "Sciences"), (r"^droit|\blaw\b", "Droit"), (r"politi(cs|que|cal)", "Politique"),
    (r"soci(ology|ologie|ety|[ée]t[ée]|al science)|feminis|gender", "Société"), (r"biograph|memoir|m[ée]moires", "Biographie"), (r"^essa(y|i)s?$", "Essais"),
    (r"^musi(c|que)$", "Musique"), (r"^arts?$", "Art"), (r"^(sant[ée]|health)", "Santé"))]


def genres_propres(l, maxi=5):
    """« Mangas d’aventure (Livres) », « Adventure », « 漫画 » : des genres français, sans doublon ni rayon de magasin."""
    r, brut = [], [re.sub(r"^manga : |\s*\((?:livres|boutique kindle)\)\s*$", "", re.sub(r"\s+", " ", g.replace("\xa0", " ").replace("’", "'")).strip(), flags=re.I) for g in l or []]
    for g in brut:
        n = next((n for m, n in GENRES if m.search(g)), None)
        if n and n not in r and not (n.startswith("Manga ") and any(x.startswith("Manga ") for x in r)):
            r.append(n)
    for large, precis in (("Bande dessinée", "Manga "), ("Fantasy", "Dark fantasy"), ("Science-fiction", "Space opera"), ("Science-fiction", "Dystopie")):
        if large in r and any(x.startswith(precis) for x in r) and (large != "Science-fiction" or len(r) > maxi):
            r.remove(large)  # le plus précis suffit
    r.sort(key=lambda g: not g.startswith("Manga "))
    return r[:maxi] or (["Essais"] if any(re.fullmatch(r"non-?fiction", g, re.I) for g in brut) else ["Roman"] if any(re.search(r"^(fiction|novels?|romans?.*|literature|contemporary|literary fiction)$", g, re.I) for g in brut) else [])


def _langue(code, livres):
    """Le mot que la bibliothèque emploie déjà : « Français » partout plutôt que « fr » une fois sur dix."""
    formes = LANGUES.get(code)
    if not formes:
        return None if code in (None, "", "und") else code
    vus = collections.Counter(l["langue"] for l in livres if l["langue"].lower() in formes)
    return vus.most_common(1)[0][0] if vus else formes[0].capitalize()


def _memes(noms, livres, support, o=None):
    """Les livres de la bibliothèque qui appartiennent à cette série, sous l'un de ses noms, et sur le même support. `o` : l'œuvre, pour écarter une autre série du même nom."""
    cles, par = {cle_serie(n) for n in noms if n} - {""}, {}
    for l in livres:
        if support == famille(l) and (c := {cle_serie(l["serie"]), cle_serie(serie_du_titre(l) or "")} & cles):
            par.setdefault(cle_serie(l["serie"]) or min(c), []).append(l)
    if o:
        avec = bibliotheque.signatures()["avec"]
        par = {c: l for c, l in par.items() if not homonymie.autres(o, {"auteurs": [a for x in l for a in x["auteurs"]], "lieu": l[0]["bib"]}, [c], avec)}
    return [x for l in par.values() for x in l]


def est_dessin(l):
    return bool(bibliotheque.RE_DESSIN.search(norm(l["bib"]))) or l["type"] == "CBX"


def famille(l):
    """« 1984 » en BD, en roman et en livre audio : trois livres différents, qui ne se remplacent pas."""
    return "audio" if l["type"] == "AUDIOBOOK" or l["fichier"].rsplit(".", 1)[-1].lower() in EXT_AUDIO or "audio" in norm(l["bib"]) else "dessin" if est_dessin(l) else "texte"


def serie_du_titre(l):
    """« Jujutsu Kaisen T27 », dont la fiche a oublié la série."""
    return bibliotheque.serie_du_fichier(l["titre"] + ".cbz")


def numero(l):
    """Le numéro de la fiche, sinon celui du titre."""
    return l["numero"] if l["numero"] is not None else numero_fichier(l["titre"] + ".cbz", l["serie"]) if l["serie"] or serie_du_titre(l) else None


def _sure(m, entree):
    """La fiche trouvée en ligne par Grimmory parle-t-elle bien de ce livre ? Même ISBN, ou même série et même numéro."""
    t = entree.get("fetchedMetadata") or {}
    if not t:
        return {}
    if m.get("isbn13") and t.get("isbn13") == m["isbn13"]:
        return t
    if m.get("serie") and m.get("numero") is not None:
        return t if t.get("seriesNumber") == m["numero"] and cle_serie(t.get("seriesName") or "") == cle_serie(m["serie"]) and not homonymie.autres(m, {"genre": m.get("genre"), "auteurs": t.get("authors")}, [m["serie"]]) else {}
    return t if not m.get("serie") and norm(t.get("title")) == norm(m["titre_fiche"]) and {x for a in t.get("authors") or [] for x in norm(a).split()} & {x for a in m.get("auteurs") or [] for x in norm(a).split()} else {}


def _graphie(auteurs, autres):
    """« Kouhei Horikoshi » s'écrit « Kohei Horikoshi » sur les livres français : même personne, on garde la graphie du livre."""
    def mots(a):  # « ou », « uu », « oh » : la même voyelle longue, notée autrement
        return {re.sub(r"uu", "u", re.sub(r"ou|oo|oh(?![aeiouy])", "o", w)) for w in norm(a).split() if len(w) > 1}
    return [next((b for b in autres or [] if mots(a) and mots(b) == mots(a)), a) for a in auteurs]


def _casse(s):
    """« TRANSMETROPOLITAN » crie : « Transmetropolitan »."""
    return " ".join(w.capitalize() for w in s.split()) if s and s.isupper() and len(s) > 4 else s


def _du_volume(auteurs, trouves):
    """« Millénium » a trois auteurs, mais chaque tome un seul : la fiche du volume dit lequel."""
    def mots(a):
        return {w for w in norm(a).split() if len(w) > 1}
    vus = [mots(b) for b in trouves or []]
    return [a for a in auteurs if any(mots(a) & v and (mots(a) <= v or v <= mots(a)) for v in vus)] or auteurs


def _nom_propre(a):
    """« Takeru HOKAZONO » : « Takeru Hokazono ». « ONE » ou « NISIO ISIN » signent vraiment ainsi."""
    mots = a.split()
    if len(mots) < 2 or a.isupper():
        return a
    return " ".join("-".join(x.capitalize() for x in w.split("-")) if len(w) > 2 and w.isupper() and "." not in w else w for w in mots)


def _editeur(sien, tous):
    """« Pika », « Pika Edition » et « Pika éditions » sont la même maison : une seule écriture par série, et les tomes sans éditeur prennent celui de leurs frères."""
    cle = lambda e: re.sub(r"\b(editions?|ed)\b", "", norm(e)).strip() or norm(e)
    tous = [e for e in tous if e]
    if not tous:
        return sien
    maison = collections.Counter(map(cle, tous)).most_common(1)[0][0]
    return collections.Counter(e for e in tous if cle(e) == maison).most_common(1)[0][0] if not sien or cle(sien) == maison else sien


RE_ANGLAIS = re.compile(r"\b(the|and|was|that|with|for|his|her|from|this|when|has|will|by|to|of)\b", re.I)
RE_FRANCAIS = re.compile(r"\b(les|des|une|est|dans|que|pour|avec|pas|sur|elle|mais|cette|qui|son|ses|du)\b", re.I)


def _resume(m, t):
    """Pas de résumé plutôt qu'un résumé anglais sur un livre français."""
    d = t.get("description") or ""
    return None if m.get("langue") == "fr" and len(RE_ANGLAIS.findall(d)) > len(RE_FRANCAIS.findall(d)) else d


def composer(m, entree, livres, noms=(), voulue=None):
    """La fiche finale : ce que Tomarr sait du tome, complété par Grimmory quand il parle bien du même livre."""
    t, o = _sure(m, entree), entree.get("originalMetadata") or {}
    if m.get("chapitre"):  # le chapitre 7 n'est pas le tome 7 : ni son ISBN, ni sa date, ni son éditeur
        t, m = {k: t[k] for k in ("authors", "categories") if k in t}, {**m, "editeur": None, "total": None}
    dessin, freres, genres = m.get("genre") in DESSINES, [], None
    serie, numero, titre, sous = m.get("serie"), m.get("numero"), m["titre_fiche"], None
    auteurs = [_nom_propre(a) for a in _graphie(m.get("auteurs") or [], t.get("authors"))]
    if serie and numero is not None:
        freres = [l for l in _memes([serie, *noms], livres, avoir.famille(m.get("genre")), voulue) if l["serie"]]
        if freres:  # la série existe déjà : même nom, mêmes auteurs, donc même dossier
            serie = collections.Counter(l["serie"] for l in freres).most_common(1)[0][0]
            if dessin and (deja := collections.Counter(tuple(l.get("genres") or ()) for l in freres).most_common(1)[0][0]):
                genres = genres_propres(deja)  # les mêmes genres sur toute la série
            vus = collections.Counter(tuple(l["auteurs"]) for l in freres if l["auteurs"]).most_common(1)
            if vus and dessin:
                auteurs = list(vus[0][0])
            elif vus:
                auteurs = _graphie(auteurs, [a for l in freres for a in l["auteurs"]])
        else:
            serie = _casse(serie)
            if voulue and _memes([serie], livres, avoir.famille(m.get("genre"))):  # une autre série porte déjà ce nom : celle-ci dit de quelle année elle est
                serie = avoir.nom_a_part({**voulue, "serie": serie}) or serie
        if dessin:
            n = fichiers.numero_txt(numero, 2)
            nu = re.fullmatch(rf"{re.escape(m['serie'])}\s+T?0*{re.escape(fichiers.numero_txt(numero, 1))}", titre, re.I)
            sous = None if nu or m.get("chapitre") or cle_serie(titre) == cle_serie(m["serie"]) or re.match(r"chapitres? \d", titre, re.I) else titre
            titre = f"{serie} - Chapitre {fichiers.numero_txt(numero, 3)}" if m.get("chapitre") else f"{serie} - Tome {n}"
    if not dessin:
        auteurs = _du_volume(auteurs, t.get("authors"))
    if (m.get("langue") == "fr") != francais(t.get("isbn13")):  # l'édition américaine d'un livre que tu as en français, ou l'inverse
        t = {k: v for k, v in t.items() if k not in ("isbn13", "isbn10", "asin", "publisher", "publishedDate", "pageCount", "amazonRating", "amazonReviewCount")}
    if m.get("genre") == "audio" and not (m.get("asin") and t.get("asin") == m["asin"]):  # ce que Grimmory trouve en ligne décrit le livre en papier
        t = {k: v for k, v in t.items() if k not in ("isbn13", "isbn10", "asin", "publisher", "publishedDate", "pageCount")}
    f = {"title": titre, "subtitle": sous, "authors": auteurs or t.get("authors"), "seriesName": serie, "seriesNumber": numero,
         "publisher": m.get("editeur") or t.get("publisher"), "publishedDate": m.get("date") or t.get("publishedDate"),
         "description": m.get("resume") or _resume(m, t), "isbn13": m.get("isbn13") or t.get("isbn13"), "language": _langue(m.get("langue"), livres),
         "categories": genres or genres_propres((t.get("categories") or []) + (m.get("genres") or [])), "seriesTotal": m.get("total") if serie else None}
    if not f["publishedDate"] and m.get("annee"):
        f["publishedDate"] = f"{m['annee']}-01-01"
    f["pageCount"] = o.get("pageCount") or t.get("pageCount")
    for k in ("asin", "amazonRating", "amazonReviewCount", "goodreadsId", "goodreadsRating", "goodreadsReviewCount", "googleId", "hardcoverId", "hardcoverBookId"):
        f[k] = t.get(k)
    if f["isbn13"] and f["isbn13"].startswith("978") and t.get("isbn13") == f["isbn13"]:
        f["isbn10"] = t.get("isbn10")
    if m.get("genre") != "audio" and t.get("thumbnailUrl") and t.get("isbn13") and t["isbn13"] == m.get("isbn13"):
        f["thumbnailUrl"] = t["thumbnailUrl"]
    return {k: v for k, v in f.items() if v not in (None, "", [])}


# les noms de bibliothèque qui conviennent à chaque genre, du plus juste au moins bon
_MANGA, _BD, _COMIC = r"mangas?|manhwas?", r"bds?|bandes? dessinees?", r"comics?"
RAYONNAGE = {"manga": (_MANGA, _BD, _COMIC), "webtoon": (r"webtoons?", _MANGA, _BD, _COMIC), "bd": (_BD, _COMIC, _MANGA), "comic": (_COMIC, _BD, _MANGA),
             "audio": (r"audio|audiobooks?",), "livre": (r"livres?|books?|romans?|ebooks?",)}


# ---------- décider ----------
def jumeaux(o, m, livres):
    """Les livres que ce fichier répéterait : le même tome de la même série, ou le même livre."""
    support = avoir.famille(o["genre"])
    if m.get("serie") and m.get("numero") is not None:
        return [l for l in _memes([m["serie"], *avoir.noms_de(o)], livres, support, o) if numero(l) == m["numero"]]
    mots = {x for a in m.get("auteurs") or [] for x in norm(a).split() if len(x) > 2}
    return [l for l in livres if famille(l) == support and (m.get("isbn13") and l["isbn"] == m["isbn13"] or norm(l["titre"]) == norm(m["titre_fiche"]) and (not mots or mots & {x for a in l["auteurs"] for x in norm(a).split()}))]


def juger(o, m, livres, nature="tome"):
    """Faut-il ranger ce fichier ? Rend None pour oui, sinon la raison de te laisser choisir."""
    dessin, support = o["genre"] in DESSINES, avoir.famille(o["genre"])
    if nature == "neutre":
        return "Ce livre faisait partie d'un lot et Tomarr ne l'a pas reconnu."
    if nature == "chapitre" and o["genre"] != "webtoon":
        return "C'est un chapitre seul, pas un tome."
    if dessin and o.get("est_serie") and m.get("numero") is None:
        return "Tomarr n'a pas trouvé le numéro de ce tome."
    if m.get("serie") and m.get("numero") is not None:
        noms = [m["serie"], *avoir.noms_de(o)]
        eus = {n for l in _memes(noms, livres, support, o) if (n := numero(l)) is not None}
        if m["numero"] in eus:
            return "Tu as déjà ce tome dans Grimmory."
        total = o.get("total") if o.get("etat") == "Terminée" else None  # en un seul volume au Japon, « The Ghost in the Shell » en compte plusieurs en France
        if (total or 0) > 1 and m["numero"] > total and set(range(1, int(total) + 1)) <= eus:
            return f"Ta série est déjà complète en {int(total)} tomes, c'est une autre édition."
        return None
    return "Tu as déjà ce livre dans Grimmory." if jumeaux(o, m, livres) else None


def _destination(o, bibs, r):
    """La bibliothèque choisie dans les réglages, sinon celle dont le nom convient : un comic va dans « Comics », à défaut avec les BD, à défaut avec les mangas."""
    g = o["genre"]
    b = next((b for b in bibs if b["id"] == r["ranger"].get(g)), None)
    for mot in () if b else RAYONNAGE[g]:
        if b := next((b for b in bibs if re.search(rf"\b({mot})\b", norm(b["nom"])) and (g == "audio" or "audio" not in norm(b["nom"]))), None):
            break
    if not b or not b["chemins"]:
        raise Erreur("choisis dans les réglages où ranger les " + {"livre": "livres", "bd": "BD", "comic": "comics", "manga": "mangas", "webtoon": "webtoons", "audio": "livres audio"}[g])
    return b


_categories = {"cle": None, "l": {}}


def categorie(bib, nom):
    """La catégorie qu'abrite une bibliothèque : celle choisie dans les réglages, sinon celle que dit son nom. None si rien ne le dit."""
    if _categories["cle"] != (v := base.version("reglages")):
        _categories.update(l={}, cle=v)
    l = _categories["l"]
    if (bib, nom) not in l:
        l[bib, nom] = _categorie(bib, nom)
    return l[bib, nom]


def _categorie(bib, nom):
    choisis = [g for g, b in ((base.lire("grimmory") or {}).get("ranger") or {}).items() if b and str(b) == str(bib)]
    return next(iter(choisis), None) or next((g for g, mots in RAYONNAGE.items() if re.search(rf"\b({mots[0]})\b", norm(nom or "")) and (g == "audio" or "audio" not in norm(nom or ""))), None)


# ---------- suivi des dépôts ----------
DITS = {"attente": "en attente de Grimmory", "parti": "n'est plus dans le dossier de dépôt", "range": "rangé", "choix": "attend une réponse", "erreur": "n'a pas pu être rangé", "jete": "écarté"}


def noter(telechargement, d, etat="attente"):
    """Un fichier vient d'arriver dans le dossier de dépôt. `doute` : il attend ta réponse avant d'être rangé."""
    if d.get("doute"):
        etat = "choix"
    t = time.time()
    base.executer("INSERT INTO depots(nom,telechargement,numero,nature,cree,maj,etat,message) VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(nom) DO UPDATE SET "
                  "telechargement=excluded.telechargement, numero=excluded.numero, nature=excluded.nature, cree=excluded.cree, maj=excluded.maj, etat=excluded.etat, message=excluded.message, essais=0, livre=NULL",
                  d["nom"], telechargement, d["numero"], "neutre" if d.get("neutre") else ("chapitre voulu" if d.get("voulu") else "chapitre") if d.get("chapitre") else "tome", t, t, etat, f"{A_VERIFIER} : {d['doute']}." if d.get("doute") else "")


def _maj(nom, **k):
    if k.get("etat"):
        carnet.noter("fichier", f"{nom} : {DITS.get(k['etat'], k['etat'])}", dit=k.get("message"), livre=k.get("livre"))
    k["maj"] = time.time()
    base.executer(f"UPDATE depots SET {','.join(c + '=?' for c in k)} WHERE nom=?", *k.values(), nom)


def par_telechargement():
    r = collections.defaultdict(list)
    for l in base.sql("SELECT nom, telechargement, etat, message, numero FROM depots ORDER BY telechargement, numero, nom"):
        r[l["telechargement"]].append({"nom": l["nom"], "etat": l["etat"], "message": l["message"], "numero": l["numero"]})
    return r


def recue(l):
    """L'œuvre et les tomes d'un téléchargement, tels que la version reçue les donne : le catalogue dit « français », le webtoon pris en anglais ne l'est pas ;
    il dit « lu par Bernard Métraux, Gallimard », l'enregistrement d'Audiocité est celui d'un bénévole."""
    d, v = json.loads(l["oeuvre"]), json.loads(l["version"])
    if v.get("langue") in PARLEES:
        d["oeuvre"].update(langue=v["langue"], voulue=v["langue"])
    if v.get("source") == "libre" and d["oeuvre"]["genre"] == "audio":
        d["oeuvre"].update(lecteurs=[], editeur=v.get("indexeur"), isbn13=None, asin=None, pages=None, date=None, annee=None)
    return d


def fiche_du_depot(l, d):
    """Ce que Tomarr croit que ce fichier est. `l` : sa ligne dans « depots », `d` : l'œuvre et les tomes de son téléchargement."""
    n = l["numero"]  # SQLite rend 7.0 : c'est le tome 7
    m = fichiers.infos_pour(d["oeuvre"], d["tomes"], int(n) if n is not None and n == int(n) else n, l["nature"].startswith("chapitre"), l["nom"])
    m["chapitre"] = l["nature"].startswith("chapitre")
    return m


MEME_NOM = "Un fichier du même nom est déjà dans Grimmory."
MEME_LOT = "Deux fichiers de ce lot portent le même numéro, et l'autre est déjà rangé."
REPETE = ("Tu as déjà", "Deux fichiers de ce lot", MEME_NOM)  # les questions où deux exemplaires se comparent
RE_TIRAGE = re.compile(r"[(\[{](?!\d{1,2}[)\]}])[^)\]}]*[)\]}]|\b(?:19|20)\d\d\b")  # ce qui dit l'édition : « (1930-2017) (Moulinsart) »


def _meme_titre(a, b):
    """« 01 - Tintin au pays des Soviets (1930) » et « (1930-2017) (Moulinsart) » : le même tome dans deux tirages."""
    c = [norm(RE_TIRAGE.sub(" ", Path(x).stem)) for x in (a, b)]
    return c[0] == c[1] and bool(re.search("[a-z]{3}", c[0]))


def _couverture(tomes, n, fiche, nom, o=None):
    """La couverture du tome dans la même édition que ses frères. Au moindre souci, celle que Grimmory a trouvée."""
    from . import soin
    try:
        t = next((x for x in tomes if x["numero"] == n), {})
        return couvertures.choisir(t.get("image"), fiche.get("thumbnailUrl"), base.BOOKDROP / nom,
                                   lambda: soin.temoins((o or {}).get("serie") or "", (o or {}).get("auteurs"), n, (t.get("isbn13"), fiche.get("isbn13"))))
    except Exception as x:  # une couverture ne doit jamais empêcher un livre d'être rangé
        journal.warning("couverture de %s : %r", nom, x)
        return fiche.get("thumbnailUrl")


def _face(fiche, nom, o):
    """Un livre numérisé se présente parfois par sa page de titre, du noir sur du blanc : la couverture de cette édition la remplace, quand un catalogue l'a. None : Grimmory garde celle du fichier."""
    from . import lecture, sources
    u = fiche.get("thumbnailUrl")
    try:
        b = couvertures.prendre(u) if u else lecture.face(base.BOOKDROP / nom, lecture.sorte(fichiers.ext(nom)))
        if not b or couvertures.planche(b):
            for v in (*sources.images_isbn(fiche.get("isbn13")), o.get("image") and couvertures.taille(o["image"], True)):
                if couvertures.nette(b := couvertures.prendre(v)) and not couvertures.planche(b):
                    return v
    except Exception as x:  # une couverture ne doit jamais empêcher un livre d'être rangé
        journal.warning("couverture de %s : %r", nom, x)
    return u


_relu, _absents = {"quand": 0}, {}
DEJA, A_VERIFIER = "Tu as déjà", "À vérifier"


def passer():
    """Range tout ce qui peut l'être. Rend le nombre de livres rangés."""
    r = base.lire("grimmory")
    if not actif():
        return 0
    for l in base.sql("SELECT nom, message FROM depots WHERE etat='choix'"):
        if not (base.BOOKDROP / l["nom"]).exists():  # rangé juste avant un redémarrage, ou réglé dans Grimmory : plus rien à décider
            _maj(l["nom"], etat="range" if l["message"] == MEME_NOM else "parti", message="")
    voulus = [dict(l) for l in base.sql("SELECT d.*, t.oeuvre, t.version, t.remplace, t.demande, t.signature FROM depots d JOIN telechargements t ON t.id=d.telechargement WHERE d.etat IN ('attente','force') OR d.etat='erreur' AND d.essais<? AND d.maj<?",
                                        ESSAIS, time.time() - 10 * MINUTE)]
    voulus = [l for l in voulus if r["auto"] or l["etat"] == "force"]
    if not voulus:
        return 0
    faits = 0
    with Client(r) as c:
        entrees = {e["fileName"]: e for e in c.attente()}
        prets, rates, sortis = [], 0, []
        for l in voulus:
            e = entrees.get(l["nom"])
            if not e:
                if not (base.BOOKDROP / l["nom"]).exists():
                    sortis.append(l)
                    continue
                _absents[l["nom"]] = time.time()
                rates += time.time() - l["cree"] > 3 * MINUTE
                if time.time() - l["cree"] > 30 * MINUTE and not l["message"]:
                    _maj(l["nom"], message="Grimmory n'a pas encore vu ce fichier.")
                continue
            if e.get("fetchedMetadata") or time.time() - max(l["cree"], _absents.get(l["nom"], 0)) > PATIENCE:  # on compte depuis que Grimmory l'a vu
                prets.append((l, e))
        if rates and time.time() - _relu["quand"] > 10 * MINUTE:  # pendant qu'il range un livre, Grimmory ne surveille plus le dépôt et rate ceux qui arrivent
            _relu["quand"] = time.time()
            try:
                c.relire_depot()
                journal.info("%s fichiers que Grimmory n'avait pas vus : le dépôt est relu", rates)
            except Erreur as x:
                journal.warning("dépôt non relu : %s", x)
        if not prets and not sortis:
            return 0
        livres, bibs = inventaire(c), c.bibliotheques()
        for l in sortis:  # rangé par Grimmory ou par toi, ou retiré : la bibliothèque le dit
            o = (d := recue(l))["oeuvre"]
            la = str(juger(o, fiche_du_depot(l, d), livres, l["nature"]) or "").startswith(DEJA)
            _maj(l["nom"], etat="range" if la else "parti", message="")
        for l, e in prets:
            d = recue(l)
            o = d["oeuvre"]
            try:
                n, m = l["numero"], fiche_du_depot(l, d)
                if o["genre"] in DESSINES:
                    m["editeur"] = _editeur(m.get("editeur"), [t.get("editeur") for t in d["tomes"] if m["langue"] == "fr" or not francais(t.get("isbn13"))])
                if o.get("etat") != "Terminée" or o.get("total") == 1:
                    m["total"] = None  # le compte d'une série en cours change tous les trois mois
                vieux = json.loads(l["remplace"]).get("" if n is None else f"{n:g}") or l["livre"]  # la version que celle-ci remplace, choisie par Tomarr ou par toi
                raison = None if l["etat"] == "force" else juger(o, m, [x for x in livres if x["id"] != vieux] if vieux else livres, l["nature"])
                if raison:
                    freres = base.sql("SELECT nom FROM depots WHERE telechargement=? AND numero=? AND nom<>? AND etat='range'", l["telechargement"], n, l["nom"]) if raison.startswith(DEJA) and n is not None else []
                    if freres:
                        from .comparer import moins_bon
                        tirage = any(_meme_titre(l["nom"], x["nom"]) for x in freres)
                        if tirage or moins_bon(base.BOOKDROP / l["nom"], jumeaux(o, m, livres), o["genre"]):  # le même livre, dans un autre tirage ou un format moins bon : il n'y a rien à te demander
                            c.jeter(e["id"])
                            _maj(l["nom"], etat="jete", message="")
                            journal.info("%s : %s, ce fichier est retiré du dépôt", l["nom"], "un autre tirage de ce tome est déjà rangé" if tirage else "le même texte est déjà rangé dans un meilleur format")
                            continue
                        raison = MEME_LOT  # une deuxième partie, une édition spéciale : à toi de voir
                    elif raison.startswith(DEJA) and l["demande"] and l["signature"]:  # Tomarr l'a pris tout seul, et pour rien : il n'y a rien à te demander
                        c.jeter(e["id"])
                        _maj(l["nom"], etat="jete", message="")
                        journal.info("%s : déjà rangé, cette copie en trop est retirée du dépôt", l["nom"])
                        continue
                    _maj(l["nom"], etat="choix", message=raison)
                    continue
                fiche = composer(m, e, livres, avoir.noms_de(o), o) if l["nature"] != "neutre" else {k: v for k, v in (e.get("fetchedMetadata") or e.get("originalMetadata") or {}).items() if v is not None and not k.endswith("Locked")}
                if o["genre"] != "audio" and l["nature"] != "neutre" and not l["nature"].startswith("chapitre"):
                    u = _couverture(d["tomes"], n, fiche, l["nom"], o) if o["genre"] in DESSINES and n is not None and l["nature"] == "tome" else _face(fiche, l["nom"], o)
                    fiche = {**{k: v for k, v in fiche.items() if k != "thumbnailUrl"}, **({"thumbnailUrl": u} if u else {})}
                bib = _destination(o, bibs, r)
                bon, message, _ = c.finaliser(e["id"], bib["id"], bib["chemins"][0]["id"], fiche)
                if vieux and "already exists" in message:  # le remplaçant porte le même nom : l'ancien lui laisse la place, le nouveau attend en sûreté dans le dépôt
                    c.supprimer(vieux)
                    vieux, (bon, message, _) = None, c.finaliser(e["id"], bib["id"], bib["chemins"][0]["id"], fiche)
            except Refus:
                raise
            except Erreur as x:
                bon, message = False, str(x)
            if bon:
                faits += 1
                _maj(l["nom"], etat="range", message=_relever(c, vieux, m, livres) if vieux else "")
                livres.append({"id": None, "bib": bib["nom"], "bib_id": bib["id"], "titre": fiche.get("title") or "", "serie": fiche.get("seriesName") or "", "numero": fiche.get("seriesNumber"), "auteurs": fiche.get("authors") or [],
                               "isbn": fiche.get("isbn13") or "", "langue": fiche.get("language") or "", "genres": fiche.get("categories") or [], "type": "CBX" if o["genre"] in DESSINES else "EPUB", "fichier": ""})
            elif "already exists" in message:
                _maj(l["nom"], etat="choix", message=MEME_NOM)
            else:
                journal.warning("Grimmory n'a pas rangé %s : %s", l["nom"], message)
                _maj(l["nom"], etat="erreur", essais=l["essais"] + 1, message=(message or "Grimmory n'a pas pu ranger ce fichier")[:300])
    if faits:
        bibliotheque.rafraichir()
    return faits


def _relever(c, vieux, m, avant):
    """Le remplaçant est rangé : l'ancien s'en va, une fois le nouveau vu dans la bibliothèque."""
    connus_, support = {x["id"] for x in avant}, avoir.famille(m.get("genre"))
    try:
        for _ in range(6):
            neufs = [x for x in inventaire(c) if x["id"] not in connus_]
            if any(numero(x) == m["numero"] and x in _memes([m["serie"]], neufs, support) if m.get("serie") and m.get("numero") is not None else famille(x) == support and norm(x["titre"]) == norm(m["titre_fiche"]) for x in neufs):
                c.supprimer(vieux)
                avant[:] = [x for x in avant if x["id"] != vieux]
                return "Remplace l'exemplaire d'avant."
            time.sleep(2)
    except Erreur as e:
        journal.warning("ancien exemplaire %s gardé : %s", vieux, e)
    return "Rangé, mais l'exemplaire d'avant est encore là : supprime-le dans Grimmory."


def trancher(nom, geste, livre=None, numero=None):
    """Ta décision sur un fichier laissé de côté : le ranger quand même, le ranger à la place du tien (`livre`), ou le supprimer du dépôt. `numero` : le tome que Tomarr n'avait pas su lire."""
    if not base.sql("SELECT 1 FROM depots WHERE nom=? AND etat IN ('choix','erreur')", nom):
        raise Erreur("ce fichier n'attend plus de décision")
    if geste in ("ranger", "remplacer"):
        return _maj(nom, etat="force", essais=0, message="", livre=livre if geste == "remplacer" else None, **({"numero": numero, "nature": "tome"} if numero is not None else {}))
    with Client() as c:
        e = next((e for e in c.attente() if e["fileName"] == nom), None)
        if e:
            c.jeter(e["id"])
    _maj(nom, etat="jete", message="")
    bibliotheque.rafraichir()


def rejuger():
    """« Tu l'as déjà », dit avec les règles et la bibliothèque d'hier : au démarrage, on repose la question."""
    base.sql("UPDATE depots SET etat='attente' WHERE etat='choix' AND (message LIKE ? OR message=?)", DEJA + "%", MEME_LOT)


_boucle = {"la": None, "reveil": None}


def reveiller():
    """Appelable de n'importe quel fil : un dépôt vient d'arriver, inutile d'attendre."""
    if _boucle["la"]:
        _boucle["la"].call_soon_threadsafe(_boucle["reveil"].set)


PASSAGERS = (".cbx_edit_", ".pdfBackup-")  # les brouillons de Grimmory quand il réécrit un livre


def balayer(c):
    """Grimmory prend parfois ses propres brouillons pour des livres. On retire ces fiches une fois le brouillon disparu du disque, jamais avant."""
    if not any(os.scandir(base.BIBLIOTHEQUE)) if base.BIBLIOTHEQUE.is_dir() else True:
        return []  # sans la bibliothèque sous les yeux, on ne juge pas
    heure = (datetime.datetime.now(datetime.UTC) - datetime.timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%S")
    faux = {l["id"]: l["primaryFile"]["fileName"] for l in c.livres() if ((l.get("primaryFile") or {}).get("fileName") or "").startswith(PASSAGERS) and str(l.get("addedOn") or "9") < heure}
    if faux:
        la = {f for _, _, fichiers in os.walk(base.BIBLIOTHEQUE) for f in fichiers if f.startswith(PASSAGERS)}
        faux = {i: n for i, n in faux.items() if n not in la}
    for i, n in faux.items():
        c.supprimer(i)
        journal.info("faux livre retiré de Grimmory : %s", n)
    return list(faux)


def _balayer():
    if actif():
        with Client() as c:
            balayer(c)


async def boucle():
    from . import suivi
    souci, balai = None, 0
    rejuger()
    _boucle.update(la=asyncio.get_running_loop(), reveil=asyncio.Event())
    try:
        await suivi.reprendre_lots()
    except Exception:
        journal.exception("lots à reconnaître")
    while True:
        try:
            if await asyncio.to_thread(passer):
                from . import soin
                soin.reveiller()  # un nouveau livre : sa couverture d'abord
            souci = None
            if time.time() - balai > 3600:
                balai = time.time()
                await asyncio.to_thread(_balayer)
        except Erreur as e:
            if str(e) != souci:
                journal.warning("%s", souci := str(e))
        except Exception:
            journal.exception("rangement dans Grimmory")
        _boucle["reveil"].clear()
        try:
            await asyncio.wait_for(_boucle["reveil"].wait(), 45)
        except TimeoutError:
            pass
