"""Infos et couvertures : Apple Books, Audible, AniList et la BnF. Aucune clé nécessaire."""
import asyncio
import bisect
import collections
import contextlib
import contextvars
import html
import re
import time
from urllib.parse import quote, urlsplit

import httpx
from defusedxml import ElementTree

from . import adultes, base, comics, connus, homonymie, regles, releve, reseau
from .texte import DESSINES, RE_AILLEURS, RE_ANNEE, RE_CHAP, RE_FACTICE, cle_serie, couverture, dos as propre, memes_plumes, mots, nombre, norm, ordonner, parlants, sans_cris, sans_reclame

JOUR = 86400
_client = None
_bnf_places, _bnf_fond = asyncio.Semaphore(4), asyncio.Semaphore(2)  # le travail de fond n'en prend que deux : il reste toujours une place pour qui attend devant son écran
_pause, _reste = {}, {}  # AniList n'accepte que 30 demandes par minute : on s'arrête quand il le dit


async def doucement(hote="graphql.anilist.co", garder=14):
    """Pour le travail de fond : laisse de la place aux pages que quelqu'un est en train de regarder."""
    n, quand = _reste.get(hote, (99, 0))
    if n < garder and time.time() - quand < 60:
        await asyncio.sleep(60 - (time.time() - quand))


_places = {"graphql.anilist.co": asyncio.Semaphore(2), "itunes.apple.com": asyncio.Semaphore(4)}
tiede = contextvars.ContextVar("tiede", default=None)  # une liste : une réponse d'hier tout de suite vaut mieux que celle du jour dans trois secondes. Elle reçoit le nom des questions à reposer
rythme = contextvars.ContextVar("rythme", default="")  # « attendu » : quelqu'un est devant son écran. « fond » : rien ne presse


class TropVite(httpx.HTTPError):
    """Ce catalogue demande une pause, et quelqu'un attend : mieux vaut le lui dire que le faire patienter une minute."""
    response = None

    def __init__(self, hote, secondes):
        super().__init__(f"{hote} demande une pause")
        self.secondes = secondes


def client():
    global _client
    if _client is None:
        _client = reseau.Client(timeout=httpx.Timeout(20, connect=5), headers={"User-Agent": "Tomarr/1.0"}, follow_redirects=True)
    return _client


_recents = collections.defaultdict(collections.deque)  # nos dernières questions, catalogue par catalogue


async def calme(hote="itunes.apple.com", maxi=12):
    """Apple accepte une vingtaine de questions par minute. Le travail de fond n'en prend que douze et passe son tour dès que quelqu'un cherche."""
    while True:
        l = _recents[hote]
        while l and l[0] < time.time() - 60:
            l.popleft()
        if len(l) < maxi and time.time() >= _pause.get(hote, 0):
            return
        await asyncio.sleep(2)


def _presser(hote):
    if (s := _pause.get(hote, 0) - time.time()) > 3:
        raise TropVite(hote, s)


async def _d_hier(cle):
    if (a_revoir := tiede.get()) is None or not (v := await asyncio.to_thread(base.cache_lire, cle, True)):
        return None
    a_revoir.append(cle)
    return v


async def _json(url, duree=JOUR, methode="GET", **kw):
    cle = f"{methode} {url} {kw}"  # tout ce qui s'ouvre et se range ici le fait à côté : une réponse de deux cents livres figeait le serveur une seconde
    if (v := await asyncio.to_thread(base.cache_lire, cle)) is not None or (v := await _d_hier(cle)) is not None:
        return v
    try:
        v = await _demander(url, methode, **kw)
    except (httpx.HTTPError, ValueError) as x:
        if not isinstance(x, TropVite) and not releve.panne(x) and getattr(getattr(x, "response", None), "status_code", 0) != 429 or (v := await asyncio.to_thread(base.cache_lire, cle, True)) is None:
            raise
        return v  # un peu vieille, mais elle vaut mieux que rien
    await asyncio.to_thread(base.cache_ecrire, cle, v, duree)
    return v


async def _demander(url, methode="GET", **kw):
    hote = httpx.URL(url).host
    releve.verifier(hote)
    try:
        r = await _patiemment(hote, methode, url, **kw)
        r.raise_for_status()
        v = await asyncio.to_thread(r.json)
    except TropVite:
        raise
    except (httpx.HTTPError, ValueError) as x:
        if releve.panne(x):
            releve.noter(hote, False)
        raise
    releve.noter(hote, True)
    return v


async def _patiemment(hote, methode, url, **kw):
    r = rythme.get()
    if r == "attendu":
        _presser(hote)
    elif r == "fond" and hote in _places:
        await (doucement if "anilist" in hote else calme)(hote)
    async with _places.get(hote) or contextlib.nullcontext():
        for essai in range(3):
            if r == "attendu":
                _presser(hote)
            await asyncio.sleep(max(0, _pause.get(hote, 0) - time.time()))
            _recents[hote].append(time.time())
            try:
                r = await client().request(methode, url, **kw)
            except (httpx.ReadError, httpx.RemoteProtocolError):  # coupé en route : on redemande avant de parler de panne
                if essai == 2:
                    raise
                continue
            _reste[hote] = int(r.headers.get("x-ratelimit-remaining") or 99), time.time()
            if r.status_code not in (429, 503) and not (r.status_code == 403 and "apple" in hote) or essai == 2:  # Apple dit 403 quand on va trop vite
                break
            _pause[hote] = time.time() + min(61, int(re.sub(r"\D", "", r.headers.get("retry-after") or "") or 5) + 1)
    return r


# ---------- ISBN ----------
def isbn13(s):
    s = re.sub(r"[^0-9Xx]", "", s or "").upper()
    if len(s) == 10:
        c = "978" + s[:9]
        return c + str(-sum(int(x) * (1 + 2 * (i % 2)) for i, x in enumerate(c)) % 10)
    if len(s) == 13 and s[:3] in ("978", "979") and s.isdigit():
        if sum(int(x) * (1 + 2 * (i % 2)) for i, x in enumerate(s)) % 10 == 0:
            return s
    return None


def _isbn10_juste(s):
    return bool(re.fullmatch(r"\d{9}[\dX]", s)) and sum((10 - n) * (10 if c == "X" else int(c)) for n, c in enumerate(s)) % 11 == 0


def _ean_juste(s):
    return len(s) == 13 and s.isdigit() and sum(int(x) * (1 + 2 * (i % 2)) for i, x in enumerate(s)) % 10 == 0


RE_ISBN_DIT = re.compile(r"^\W*+(?:isbn|ean|gtin|code[- ]barres?)?(?:[- ]?1[03](?=\W))?\W*+([\dXx][\d\s.\-‐‑–]{7,28}[\dXx])\W*+$", re.I)
RE_FICHES = ((re.compile(r"(?:anilist\.co/manga/|^anilist\s*[: ]\s*)(\d{1,9})\b", re.I), "anilist"), (re.compile(r"books\.apple\.com/.*?\bid(\d{5,14})\b", re.I), "apple"),
             (re.compile(r"(?:audible\.[a-z.]+/.*?|amazon\.[a-z.]+/.*?(?:dp|gp/product|product)/|^(?:asin\s*[: ]\s*)?)\b(B0[0-9A-Z]{8})\b", re.I), "asin"))


def identifiant(q):
    """(sorte, numéro) quand on cherche un livre par son numéro : ISBN à 10 ou 13 chiffres, avec ou sans tirets, code Audible, ou l'adresse d'une fiche chez un libraire. Sinon None."""
    q = (q or "").strip()
    for motif, sorte in RE_FICHES:
        if m := motif.search(q):
            return sorte, m[1].upper()
    if m := RE_ISBN_DIT.match(q):
        n = re.sub(r"[^\dX]", "", m[1].upper())
        if len(n) in (15, 18) and isbn13(n[:13]):  # les deux ou cinq petits chiffres à droite du code-barres
            n = n[:13]
        if len(n) == 13 and n.isdigit() and n[:3] not in ("978", "979") and _ean_juste(n):
            return "ean", n
        if len(n) == 13 and n[:3] in ("978", "979") or len(n) == 10 and _isbn10_juste(n):
            return "isbn", isbn13(n) or ""
        return None
    if re.match(r"https?://", q, re.I):  # la page d'une librairie : le numéro du livre est presque toujours dans son adresse
        if i := next((i for x in re.findall(r"(?<!\d)97[89]\d{10}(?!\d)", q) if (i := isbn13(x))), None):
            return "isbn", i
        if (m := re.search(r"amazon\.[a-z.]+/.*?(?:dp|gp/product|product)/(\d{9}[\dX])\b", q, re.I)) and _isbn10_juste(m[1].upper()):
            return "isbn", isbn13(m[1])
    return None


def isbn10(i):
    if not i or not i.startswith("978"):
        return None
    b = i[3:12]
    k = -sum((10 - n) * int(c) for n, c in enumerate(b)) % 11
    return b + ("X" if k == 10 else str(k))


def image_isbn(i):
    """La couverture de cette édition. Un numéro en 979 n'a pas de forme courte : Amazon ne le connaît pas sous cette adresse, le catalogue des librairies si."""
    dix = isbn10(i)
    return f"https://m.media-amazon.com/images/P/{dix}.08._SCLZZZZZZZ_.jpg" if dix else _epagine(i) if i and re.fullmatch(r"979\d{10}", i) else None


def _epagine(i):
    return f"https://images.epagine.fr/{i[-3:]}/{i}_1_75.jpg"


def autres_images(u):
    """Où la même édition a aussi sa couverture, quand cette adresse n'a rien : le numéro du livre est écrit dedans."""
    if m := re.search(r"\.media-amazon\.com/images/P/(\d{9}[\dX])\.", u):
        return [_epagine(i)] if (i := isbn13(m[1])) else []
    if m := re.search(r"\.epagine\.fr/\d{3}/(978\d{10})_", u):
        return [f"https://m.media-amazon.com/images/P/{isbn10(m[1])}.08._SCLZZZZZZZ_.jpg"]
    return []


def images_isbn(i):
    """Les adresses où cette édition précise a sa couverture en grand, la plus grande d'abord."""
    i, dix = re.sub(r"\D", "", i or ""), isbn10(i)
    return [*([f"https://m.media-amazon.com/images/P/{dix}.01._SCRM_.jpg"] if dix else []), *([f"https://images.epagine.fr/{i[-3:]}/{i}_1_75.jpg", f"https://covers.openlibrary.org/b/isbn/{i}-L.jpg?default=false"] if len(i) == 13 else [])]


# ---------- outils ----------
def oeuvre(**k):
    d = dict(id="", source="", genre="livre", serie=None, numero=None, titre="", auteurs=[], lecteurs=[], annee=None,
             editeur=None, resume="", image=None, banniere=None, isbn13=None, asin=None, date=None, pages=None,
             duree=None, langue="fr", etat=None, total=None, est_serie=False, alias=[], genres=[], sens=None, refs={}, adulte=False, avis=0, note=None)
    d.update(k)
    return d


IMAGES = (".mzstatic.com", ".anilist.co", ".media-amazon.com", ".openlibrary.org", ".archive.org", ".mangadex.org", ".peppercarrot.com", ".framabook.org", ".epagine.fr", ".pstatic.net", ".canalbd.b-cdn.net")
LONGS = {"titre": 300, "serie": 300, "resume": 8000, "editeur": 160, "id": 200, "source": 80, "genre": 20, "langue": 20, "etat": 60, "sens": 20, "date": 30, "isbn13": 20, "asin": 20}


def _court(v, maxi):
    return " ".join(v[:maxi * 4].split())[:maxi] if isinstance(v, str) else None


def nombre_vrai(v, bas=0, haut=10_000_000):
    """Un vrai nombre, ou None : ni « NaN », ni infini, ni texte."""
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) and bas <= v <= haut else None


def image_sure(u):
    """Une couverture ne vient que d'ici ou des catalogues : ailleurs, elle dirait à un inconnu qui la regarde."""
    if not isinstance(u, str) or len(u) > 900:
        return None
    if u.startswith("/"):  # « /api/couverture/../../ailleurs » ferait demander autre chose au navigateur de qui la regarde
        from . import relais
        return u if re.fullmatch(r"/api/couverture/\d{1,12}(\?v=[\w.-]{1,40})?", u) or relais.notre(u) else None
    try:
        p = urlsplit(u)
        return u if p.scheme == "https" and not p.username and ("." + (p.hostname or "")).endswith(IMAGES) else None
    except ValueError:
        return None


def nom_appris(o):
    """La même œuvre, sous le nom qu'elle porte en France quand Tomarr l'a appris en ouvrant sa fiche."""
    if o["source"] == "AniList" and (nom := base.cache_lire("nom fr " + o["id"])) and nom != o["serie"]:
        return {**o, "alias": [o["serie"], *o["alias"]], "serie": nom, "titre": nom}
    return o


def nettoyer(o):
    """L'œuvre telle que le navigateur la renvoie, ramenée à ce qu'une œuvre peut être : rien de trop long, rien d'étranger."""
    if not isinstance(o, dict):
        o = {}
    r = oeuvre()
    for k, vide in r.items():
        v = o.get(k)
        if v is None:
            continue
        if k == "resume":
            r[k] = v[:LONGS[k]] if isinstance(v, str) else ""
        elif k in LONGS:
            r[k] = _court(v, LONGS[k]) if isinstance(v, str) else str(v) if k in ("date", "id") and nombre_vrai(v) is not None else vide
        elif k in ("image", "banniere"):
            r[k] = image_sure(v)
        elif isinstance(vide, bool):
            r[k] = v is True
        elif isinstance(vide, list):
            r[k] = [x for x in (_court(x, 200) for x in v[:40]) if x] if isinstance(v, list) else []
        elif isinstance(vide, dict):
            r[k] = {_court(a, 200): b if isinstance(b, bool) or nombre_vrai(b, 0, 1e15) is not None else _court(b, 200) for a, b in list(v.items())[:40] if isinstance(b, (str, int, float))} if isinstance(v, dict) else {}
        else:
            r[k] = _court(v, 40) if isinstance(v, str) and k != "numero" else nombre_vrai(v)
    r["avis"] = nombre_vrai(r["avis"]) or 0
    return r


RE_TOME_TITRE = re.compile(
    r"^(?P<s>.+?)(?<![\s,:(–-])[\s,:(–-]++(?:(?:tome|volume|vol\.?|t\.?|livre)\s*0*(?P<n>\d{1,3})\)?(?:\s*(?:[-–:.]\s*)+(?P<t>.*))?|(?:tome|volume)\s*0*(?P<n2>\d{1,3})\s+(?P<t2>\D.*)|t0*(?P<n3>\d{1,2})\s+(?P<t3>[^\W\d].*))$", re.I)
RE_ROMAIN = re.compile(r"^(?P<s>.+?)(?<![\s,:(–-])[\s,:(–-]++(?:tome|volume|livre)\s++(?P<n>[IVX]{1,5})\b\)?(?:\s*+[-–:.]++\s*+(?P<t>.*))?$", re.I)  # « Les misérables Tome IV »
RE_NUMERO_FIN = re.compile(r"^(?=.*\s[-–]\s+n[°º]\s*\d+$)(?P<s>.+?)\s+[-–]\s+(?P<t>.+?)\s+[-–]\s+n[°º]\s*0*(?P<n>\d{1,3})$", re.I)  # « Astérix - Astérix le Gaulois - n°1 »
RE_AVENTURES = re.compile(r"^les aventures d[e'’]\s*([^:–-]+?)\s*[:–-]\s*(?=\1)", re.I)  # « Les aventures de Tintin : Tintin au Tibet »
ROMAINS = {n: i for i, n in enumerate("I II III IV V VI VII VIII IX X XI XII XIII XIV XV XVI XVII XVIII XIX XX".split(), 1)}


RE_ORIGINALE = re.compile(r"(?:(?<![\s–:,(-])[\s–:,(-]++)?\b[ée]dition originale\b\)?\s*+$", re.I)  # le nom que Glénat donne à l'édition ordinaire de One Piece
RE_ENTRE_PARENTHESES = re.compile(r"^(?P<t>[^()]+?)\s*\((?P<s>[^()]{2,60}?)[\s,:–—-]+(?:tome|volume|vol\.?|t|livre)\s*0*(?P<n>\d{1,3})(?:\s*,[^()]*)?\)$", re.I)  # « Invasion (The Walking Dead, Tome 6) »
RE_VARIANTE = re.compile(r"(?:(?<!\s)\s++)?[-–:,(]\s*+(?:enhanced edition|édition enrichie|version (?:française|intégrale)|texte intégral|nouvelle (?:édition|traduction)|français|édition \d{4}|édition (?:française|illustrée|collector|spéciale|limitée|augmentée|revue et augmentée))(?: \d{4})?\)?\s*$", re.I)
RE_NUMERO_NU = re.compile(r"^(?P<s>\D{3,60}?)\s+(?P<n>\d{1,2})\s*(?:[-–:]\s+)(?P<t>\D.*)$")


EN_LETTRES = {"two": 2, "deux": 2, "three": 3, "trois": 3, "four": 4, "quatre": 4, "five": 5, "cinq": 5, "six": 6}


def numeroter(l):
    """« Millénium 1 - Les hommes qui n'aimaient pas les femmes » : le mot « tome » manque, mais trois numéros du même nom font une série."""
    vus, deja = collections.defaultdict(dict), collections.defaultdict(set)
    for o in l:
        if o["serie"] and o["numero"] is not None:
            deja[cle_serie(o["serie"])].add(o["numero"])
        if not o["serie"] and (m := RE_NUMERO_NU.match(o["titre"])):
            vus[cle_serie(m["s"])].setdefault(int(m["n"]), []).append((o, m))
    for k, numeros in vus.items():
        if len(deja[k] | set(numeros)) >= 3:
            nom = collections.Counter(m["s"].strip() for x in numeros.values() for _, m in x).most_common(1)[0][0]
            for n, x in numeros.items():
                for o, m in x:
                    o.update(serie=nom, numero=n, titre=m["t"].strip())
    for o in l:
        if o["genre"] == "livre" and o["serie"] and (n := EN_LETTRES.get(norm(o["serie"]).split(" ")[-1])) and n == o["numero"] and deja[cle_serie(o["serie"])] == {n}:
            o.update(titre=o["serie"], serie=None, numero=None)  # « Ready Player Two - Tome 2 » : c'est le nom du livre, aucun tome 1 ne le porte
    return l


def couper_titre(titre):
    """« Blacksad - Tome 5 - Amarillo » donne (Blacksad, 5, Amarillo)."""
    t = re.sub(r"\s*\((?:comic|novel|light novel|manga|manhwa|english edition)\)$", "", re.sub(r"\s+", " ", titre).strip(), flags=re.I)
    t = RE_AVENTURES.sub("", t)
    if m := RE_NUMERO_FIN.match(t):
        return m["s"].strip(), int(m["n"]), m["t"].strip()
    if (m := RE_ROMAIN.match(t)) and m["n"].upper() in ROMAINS:
        return m["s"].strip(" -–:,("), ROMAINS[m["n"].upper()], (m["t"] or "").strip()
    if m := RE_ENTRE_PARENTHESES.match(t):
        return m["s"].strip(" -–—:,"), int(m["n"]), m["t"]
    if m := RE_TOME_TITRE.match(t):
        s = m["s"].strip(" -–:,(")
        s = RE_ORIGINALE.sub("", s) or s
        st = (m["t"] or m["t2"] or m["t3"] or "").strip()
        if norm(st) == norm(s) or RE_TOME_TITRE.match("x " + st):
            st = ""
        if len(st) > 60 and st[0].islower():  # « Série : Vrai titre - Tome 6: une aventure de… Saga de… » : ce qui suit le numéro est une réclame
            s, _, st = s.partition(" : ")
        return s, int(m["n"] or m["n2"] or m["n3"]), st
    return None, None, RE_VARIANTE.sub("", t) or t


# ---------- le pays des catalogues : celui de la langue où l'on lit ici ----------
PAYS = {"fr": ("fr", "fr_fr", "fr"), "en": ("us", "en_us", "com"), "es": ("es", "es_es", "es"), "de": ("de", "de_de", "de"), "it": ("it", "it_it", "it"), "pt": ("br", "pt_br", "com.br")}


def ici():
    pays, langue, _ = PAYS[regles.maison()]
    return {"country": pays, "lang": langue}


# ---------- Apple Books ----------
RE_CHAPITRE_SEUL = re.compile(r"\b(?:chapitre|chapter|chap\.)\s*\d{1,4}(?:\.\d)?\b(?!\s*(?:[àa&-]|et|to)\s*\d)", re.I)


def _apple(r, audio=False):
    titre = sans_reclame(html.unescape(r.get("trackName") or r.get("collectionName") or ""))
    genres = [g for g in r.get("genres") or [r.get("primaryGenreName")] if g and g not in ("Livres", "Livres audio", "Books", "Audiobooks", "Libros", "Audiolibros", "Bücher", "Hörbücher", "Libri", "Audiolibri", "Livros", "Audiolivros")]
    g = " ".join(genres).lower()
    genre = "audio" if audio else "manga" if "manga :" in g.replace("\xa0", " ") or "Manga" in genres \
        else "bd" if re.search(r"\bbd\b|bandes? dessin|c[oó]mic|romans graphiques|graphic novel|novelas? gráfica|fumett|quadrinhos", g) else "livre"
    s, n, t = couper_titre(titre := sans_cris(titre))
    if genre == "bd" and comics.est_comic(titre, re.split(r"\s*(?:,|&| et )\s*", r.get("artistName") or ""), propre(r.get("description"))):
        genre = "comic"
    img = (r.get("artworkUrl100") or "").replace("100x100bb", "600x900bb")
    m = re.search(r"/(97[89]\d{10})[^/]*/", img)
    auteurs = [a.strip() for a in re.split(r"\s*(?:,|&| et )\s*", r.get("artistName") or "") if a.strip()]
    return oeuvre(**({"copie": True} if genre == "livre" and _recopie(r.get("price"), img) else {}), id=f"apple:{r.get('trackId') or r.get('collectionId')}", source="Apple Books", refs={auteurs[0]: r["artistId"]} if auteurs and r.get("artistId") else {}, genre=genre, serie=s,
                  numero=n, titre=t or f"{s} - Tome {n}", auteurs=ordonner(auteurs, r.get("description")), annee=int((r.get("releaseDate") or "0")[:4]) or None,
                  date=(r.get("releaseDate") or "")[:10] or None, resume=propre(r.get("description")), image=None if not img or RE_FACTICE.search(img) else img,
                  isbn13=isbn13(m[1]) if m else None, genres=genres[:3], avis=r.get("userRatingCount") or 0, rayon=next((g for g in r.get("genreIds") or [] if g != "38"), None), gratuit=r.get("price") == 0,
                  adulte="érotisme" in g or bool(adultes.RE_ADULTE.search(titre + (" " + propre(r.get("description")) if genre in DESSINES else ""))),
                  langue="autre" if len(RE_AILLEURS.findall(titre)) > 2 else _du_pays(isbn13(m[1]) if m else None, langue_de(titre + " " + (r.get("description") or ""))))


RE_ISBN_IMAGE = re.compile(r"/97[89]\d{10}")


def _recopie(prix, image):
    """Un texte libre de droits remis en vente pour un euro, sans ISBN : sa couverture est presque toujours un portrait de l'auteur, pris n'importe où."""
    return 0 < (prix or 0) < 2.5 and not RE_ISBN_IMAGE.search(image or "")


def _du_pays(isbn, langue):
    """978-2 et 979-10 : l'édition francophone. Un livre imprimé en Italie ou en Espagne n'est pas en français, même quand sa fiche l'est."""
    return "autre" if langue == "fr" and isbn and not isbn.startswith(("9782", "97910", "9780", "9781", "9798")) else langue


async def apple(q, media="ebook", limite=50):
    j = await _json("https://itunes.apple.com/search", params={**ici(), "media": media,
                                                              "limit": limite, "term": q})
    return await asyncio.to_thread(_lire_apple, j["results"], media == "audiobook")


def _lire_apple(res, audio):
    l = [o for r in res if not ((o := _apple(r, audio))["genre"] in DESSINES and RE_CHAPITRE_SEUL.search(o["titre"]))]
    return l if audio else numeroter(l)


# ---------- Audible ----------
RE_ICI = re.compile(r"\s*[(\[](?:french|english|german|spanish|italian|portuguese) edition[)\]]", re.I)  # « Fourth Wing (French Edition) » : la page le dit déjà


RE_MOITIE = re.compile(r"(?:volume|tome|partie|livre|part) (\d+)", re.I)


def _audible(p):
    s = next(iter(p.get("series") or []), None)
    if not s and (m := RE_MOITIE.fullmatch((p.get("subtitle") or "").strip())):
        s = {"title": p.get("title") or "", "sequence": m[1]}  # écrit sous le titre seulement : les deux moitiés d'un roman portaient le même nom
    n = re.match(r"\d+(\.\d+)?", (s or {}).get("sequence") or "")
    img = (p.get("product_images") or {}).get("500")
    avis = (p.get("rating") or {}).get("overall_distribution") or {}
    return oeuvre(id=f"audible:{p['asin']}", source="Audible", genre="audio", asin=p["asin"],
                  serie=RE_ICI.sub("", s["title"]) if s else None, numero=nombre(n[0]) if n else None, titre=RE_ICI.sub("", p.get("title") or ""),
                  auteurs=[a["name"] for a in p.get("authors") or [] if " — " not in a["name"] and " - " not in a["name"]],
                  lecteurs=[a["name"] for a in p.get("narrators") or []], date=p.get("release_date"),
                  annee=int((p.get("release_date") or "0")[:4]) or None, editeur=p.get("publisher_name"),
                  resume=propre(p.get("publisher_summary") or p.get("merchandising_summary")), image=img,
                  adulte=bool(p.get("is_adult_product")) or bool(adultes.RE_ADULTE.search(p.get("title") or "")),
                  avis=avis.get("num_ratings") or 0, note=round(float(avis.get("average_rating") or 0), 1) or None, duree=p.get("runtime_length_min"), langue={"french": "fr", "english": "en"}.get(p.get("language"), p.get("language")))


# Les voix de synthèse et les fiches de lecture vendues comme des livres : jamais, nulle part.
RE_ROBOT = re.compile(r"virtual voice|voix virtuelle|voix de synth|hidden voices|digital voice|narrated by ai|lepetitlitt|petit litt[ée]raire|brightsummaries|50 ?minutes|instaread|shortform|quickread|speedy", re.I)
# Les programmes vendus au kilomètre : on ne les montre que si un vrai éditeur les signe.
RE_SERIE_B = re.compile(r"hypnose|maigrir|perte de poids|perdre du poids|m[ée]ditations? guid|affirmations? (positives?|quotidiennes?)|loi de l['’]attraction|subliminal|reprogramm|programme (?:r[ée]volutionnaire|audio)|bruits? blancs?|sons? relaxants?|en \d+ (jours|minutes|semaines|[ée]tapes)|revenus? passifs?|dropshipping|crypto|bitcoin|manuel complet|guide (complet|ultime)|pour d[ée]butants", re.I)
EDITEURS = re.compile(r"gallimard|[ée]coutez lire|audiolib|fr[ée]meaux|th[ée]l[èe]me|sixtrid|lizzie|livre qui parle|audible studios|actes sud|seuil|albin michel|grasset|des femmes|compagnie du savoir|[ée]ponymes|radio france|france culture|voolume|kampus|de vive voix|l'[ée]cole des loisirs|livraphone|livrior|bayard|didier jeunesse|naxos|la dispute|minuit|p\.?o\.?l|robert laffont|plon|stock|fayard|flammarion|isis", re.I)


def digne(o, neuf=False):
    """Un livre audio qui mérite d'être conseillé : un éditeur reconnu, ou beaucoup de bonnes notes."""
    if not o["image"] or not o["lecteurs"] or o["adulte"] or (o["note"] or 5) < 3.7:
        return False
    connu = bool(EDITEURS.search(o["editeur"] or ""))
    if not connu and RE_SERIE_B.search(o["titre"]):
        return False
    return connu and (neuf or o["avis"] >= 3) or o["avis"] >= 250 and (o["note"] or 0) >= 4.4


PARLE = {"fr": "french", "en": "english", "es": "spanish", "de": "german", "it": "italian", "pt": "portuguese"}  # comme Audible les nomme


def _a_ecouter(x):
    """Un vrai livre, lu par quelqu'un : ni podcast, ni voix de synthèse, ni fiche de vingt minutes."""
    return bool(x.get("title")) and not RE_ROBOT.search(f"{x.get('publisher_name')} {[n.get('name') for n in x.get('narrators') or []]}") and "podcast" not in f"{x.get('content_type')} {x.get('content_delivery_type')}".lower() and (x.get("runtime_length_min") or 0) > 45


async def audible(q=None, limite=20, tri=None, categorie=None, page=1, auteur=None, langues=None, voix=None):
    langues = langues or (None, "french" if categorie else PARLE[regles.maison()])  # ses rayons sont ceux de la France
    p = {"num_results": limite, "response_groups": "contributors,media,product_attrs,product_desc,product_extended_attrs,series,rating", "image_sizes": "500",
         "products_sort_by": tri or ("Relevance" if q else "BestSellers")}
    if q:
        p["keywords"] = q
    if auteur:
        p["author"] = auteur
    if voix:
        p["narrator"] = voix
    if categorie:
        p["category_id"] = categorie
    if page > 1:
        p["page"] = page
    j = await _json(f"https://api.audible.{'fr' if categorie else PAYS[regles.maison()][2]}/1.0/catalog/products", params=p)
    return await asyncio.to_thread(lambda: [_audible(x) for x in j.get("products") or [] if _a_ecouter(x) and x.get("language") in langues])


async def audible_proches(asin):
    """Ce que les auditeurs de ce livre ont aussi écouté."""
    j = await _json(f"https://api.audible.{PAYS[regles.maison()][2]}/1.0/catalog/products/{asin}/sims", 7 * JOUR, params={"similarity_type": "RawSimilarities", "num_results": 30, "image_sizes": "500",
                    "response_groups": "contributors,media,product_attrs,product_desc,product_extended_attrs,series,rating"})
    return [o for x in j.get("similar_products") or [] if _a_ecouter(x) and x.get("language") in (None, PARLE[regles.maison()]) and digne(o := _audible(x), True)]


# ---------- lire chez l'éditeur ----------
# Les plateformes officielles que l'on sait nommer, et celles où l'on lit sans payer. Un lien vers un autre site n'est jamais montré.
LISEURS = {"webtoons.com": ("WEBTOON", True), "mangaplus.shueisha.co.jp": ("MANGA Plus", True), "mangadex.org": ("MangaDex", True), "delitoon.com": ("Delitoon", False), "ono.live": ("ONO", False), "mangas.io": ("Mangas.io", False),
           "tapas.io": ("Tapas", False), "tappytoon.com": ("Tappytoon", False), "lezhin.com": ("Lezhin", False), "lezhinus.com": ("Lezhin", False), "manta.net": ("Manta", False), "viz.com": ("VIZ", False), "kmanga.kodansha.com": ("K MANGA", False), "comikey.com": ("Comikey", False)}
_liens = {}


def _liseur(url):
    m = re.match(r"https://([\w.-]+)/", url or "")
    return next((v for h, v in LISEURS.items() if m and ("." + m[1].lower()).endswith("." + h)), None)


async def liens(ident):
    """Où cette œuvre se lit officiellement, en français d'abord, gratuitement d'abord."""
    if m := re.fullmatch(r"mangadex:([0-9a-f-]{36})", ident or ""):
        return [{"site": "MangaDex", "langue": "fr", "gratuit": True, "url": f"https://mangadex.org/title/{m[1]}"}]
    if not (m := re.fullmatch(r"anilist:(\d{1,9})", ident or "")):
        return []
    if ident not in _liens:
        j = await _json("https://graphql.anilist.co", 14 * JOUR, "POST", json={"query": "query($i:Int){Media(id:$i){externalLinks{site language type url isDisabled}}}", "variables": {"i": int(m[1])}})
        r = []
        for x in ((j.get("data") or {}).get("Media") or {}).get("externalLinks") or []:
            u = re.sub(r"^http:", "https:", x.get("url") or "")
            if (s := _liseur(u)) and x.get("type") == "STREAMING" and not x.get("isDisabled") and x.get("language") in ("French", "English") and len(u) < 500:
                r.append({"site": s[0], "langue": "fr" if x["language"] == "French" else "en", "gratuit": s[1], "url": u})
        r.sort(key=lambda x: (x["langue"] != "fr", not x["gratuit"]))
        _liens[ident] = r[:4]
    return _liens[ident]


def liens_connus(ident):
    """Ce que l'on sait déjà, sans rien demander."""
    return _liens.get(ident) or []


async def originaux():
    """Les mangas écrits en français et publiés gratuitement par leurs propres auteurs sur MangaDex. Seulement ceux-là : ni traductions d'amateurs, ni parodies."""
    j = await _json("https://api.mangadex.org/manga", 3 * JOUR, params=[("limit", 100), ("originalLanguage[]", "fr"), ("availableTranslatedLanguage[]", "fr"), ("includedTags[]", "891cf039-b895-47f0-9229-bef4c96eccd4"),
                    ("excludedTags[]", "b13b2a48-c720-44a9-9c77-39c9979373fb"), ("contentRating[]", "safe"), ("contentRating[]", "suggestive"), ("includes[]", "cover_art"), ("includes[]", "author"), ("order[followedCount]", "desc")])
    l = []
    for m in j.get("data") or []:
        a = m["attributes"]
        noms = [t for x in [a["title"], *a.get("altTitles", [])] for t in x.values()]
        t = next((x["fr"] for x in [a["title"], *a.get("altTitles", [])] if x.get("fr")), noms[0]).split(" // ")[0].strip()
        f = next((x["attributes"]["fileName"] for x in m["relationships"] if x["type"] == "cover_art" and x.get("attributes")), None)
        l.append(oeuvre(id="mangadex:" + m["id"], source="MangaDex", genre="manga", serie=t, titre=t, est_serie=True, auteurs=[x["attributes"]["name"] for x in m["relationships"] if x["type"] == "author" and x.get("attributes")][:2],
                        annee=a.get("year"), resume=propre((a.get("description") or {}).get("fr") or (a.get("description") or {}).get("en") or "")[:1500], etat={"ongoing": "En cours", "completed": "Terminée", "hiatus": "En pause"}.get(a.get("status")),
                        genres=[x["attributes"]["name"]["en"] for x in a["tags"] if x["attributes"]["group"] == "genre"][:3], image="/api/image?u=" + quote(f"https://uploads.mangadex.org/covers/{m['id']}/{f}.512.jpg", safe="") if f else None))
    return l


# ---------- AniList ----------
_CHAMPS = """id title{romaji english} synonyms description(asHtml:false) coverImage{extraLarge} bannerImage startDate{year} isAdult tags{name}
 volumes chapters status genres countryOfOrigin format staff(sort:RELEVANCE,perPage:6){edges{role node{id name{full}}}}"""
_ETATS = {"RELEASING": "En cours", "FINISHED": "Terminée", "HIATUS": "En pause", "CANCELLED": "Arrêtée"}


RE_NOM_FR = re.compile(r"\b(les|des|du|une|aux|et|est|dans|pour|avec|sur|le)\b|\b[ldjnsqc]['’]", re.I)
RE_LETTRE_AUTRE = re.compile(r"[^\W\d_a-zàâäçéèêëîïôöùûüÿœæ]", re.I)  # « Áng phù du mùa hạ » a beau contenir « du »
RE_NOM_AUTRE = re.compile(r"\b\w{3,}(ato|ata|etto|zione)\b|\b(el|los|las|del|y|il|gli|della|di|e|dei|che|con|o|os|um|uma|do|da|dos|em|não|der|das|und|the|of|na|no|ni|wo|san|kun|chan|delle|dello|degli|nel|nella|in|cui|è|mie|mia|mio|ultimo|amore|aprile|immortale|bist|ist|ich|sie|wenn|warum|riechst|so|gut|geun)\b", re.I)


def _latin(n):
    """« FAIRY TAIL魔導少年 » se lirait « Fairy Tail », une autre série."""
    return re.search(r"[A-Za-z]", n) and all(c <= "\u024f" for c in n if c.isalpha())


def _signent(m):
    """Ceux qui signent une œuvre du catalogue, le scénario d'abord."""
    return [e for e in sorted(m["staff"]["edges"], key=lambda e: "story" not in (e["role"] or "").lower())
            if re.search(r"story|art|creator|original", e["role"] or "", re.I) and not re.search(r"assist|touch.?up|letter|trans?lat|edi|background|superv", e["role"], re.I)]  # « Touch-up Art » : la personne qui remet les bulles en français


def _anilist(m):
    pays = m.get("countryOfOrigin")
    noms = [n for n in (m["title"].get("english"), m["title"].get("romaji")) if n]
    francais = next((s for s in m.get("synonyms") or [] if RE_NOM_FR.search(s) and not RE_NOM_AUTRE.search(s) and not RE_LETTRE_AUTRE.search(s) and s.isprintable() and len(s) < 70), None)
    noms = list(dict.fromkeys(([francais] if francais else []) + noms))
    staff = _signent(m)
    auteurs = [e["node"]["name"]["full"] for e in staff]
    return oeuvre(id=f"anilist:{m['id']}", source="AniList", genre="manga" if pays == "JP" else "webtoon", serie=noms[0],
                  titre=noms[0], auteurs=list(dict.fromkeys(auteurs))[:3], annee=(m.get("startDate") or {}).get("year"),
                  resume=propre(m.get("description")), image=m["coverImage"]["extraLarge"], banniere=m.get("bannerImage"),
                  etat=_ETATS.get(m.get("status")), total=m.get("volumes"), est_serie=True, genres=(m.get("genres") or [])[:3],
                  alias=list(dict.fromkeys([re.sub(r"\b(\w{2,3})\W\1\b", r"\1\1", noms[0], flags=re.I)] + noms[1:] + [n for n in m.get("synonyms") or [] if _latin(n)]))[:12],
                  adulte=bool(m.get("isAdult")), sens="droite" if pays == "JP" else None, refs={e["node"]["name"]["full"]: e["node"].get("id") for e in staff})


def _series(l, x=None):
    """Les séries d'une réponse AniList que l'on a le droit de montrer."""
    return [o for m in l if adultes.media_visible(m) and adultes.visible(o := _anilist(m), x)]


async def anilist(q=None, pays=None, limite=24):
    parente = " popularity relations{edges{relationType(version:2) node{id type}}}" if q else ""
    filtre = "type:MANGA," + ("" if adultes.ouvert() else "isAdult:false,") + "format_in:[MANGA,ONE_SHOT]"
    filtre += ",search:$q" if q else ",sort:TRENDING_DESC"
    filtre += f",countryOfOrigin:{pays}" if pays else ""
    tete = "query($q:String)" if q else "query"
    corps = {"query": f"{tete}{{Page(perPage:{limite}){{media({filtre}){{{_CHAMPS}{parente}}}}}}}", "variables": {"q": q} if q else {}}
    j = await _json("https://graphql.anilist.co", methode="POST", json=corps)
    l = _series(j["data"]["Page"]["media"])
    homonymie.apprendre(l)
    liens = {f"anilist:{m['id']}": m for m in j["data"]["Page"]["media"]}
    for o in l:
        m = liens[o["id"]]
        o["_lu"] = m.get("popularity") or 0
        o["_court"] = m.get("format") == "ONE_SHOT" or not m.get("volumes") and m.get("status") == "FINISHED" and (m.get("chapters") or 99) < 12
        o["_parents"] = {f"anilist:{e['node']['id']}" for e in (m.get("relations") or {}).get("edges") or [] if e["node"].get("type") == "MANGA" and e["relationType"] in ("PARENT", "SOURCE")}
        o["_voisins"] = {f"anilist:{e['node']['id']}" for e in (m.get("relations") or {}).get("edges") or [] if e["node"].get("type") == "MANGA"}
    return l


# ---------- BnF ----------
def _dessin_de(f, nom, noms):
    """Manga, webtoon, comic ou BD ? La langue d'origine le dit, quand la notice la donne."""
    return {"jpn": "manga", "kor": "webtoon", "chi": "webtoon"}.get(f.get("origine")) or ("comic" if comics.est_comic(nom + " " + (f["titre"] or ""), noms, f["resume"] or "") else "bd")


RE_CLASSEMENT = re.compile("[\x88\x89\x98\x9c]")  # invisibles, autour des mots que la BnF ne classe pas : « Une », « Les »


def _fiche_bnf(rec):
    d = collections.defaultdict(list)
    for f in rec:
        if f.tag.endswith("}datafield"):
            d[f.get("tag")].append([(s.get("code"), RE_CLASSEMENT.sub("", s.text or "")) for s in f])
    un = lambda t, c: next((v.strip() for f in d.get(t, []) for k, v in f if k == c and v.strip()), None)
    serie, num = un("461", "t"), un("461", "v") or un("200", "h")
    a, i = un("200", "a") or "", un("200", "i")
    m = re.search(r"\d+(?:[.,]5(?!\d))?", num or "")  # la BnF écrit « 1,5 »
    n = nombre(m[0].replace(",", ".")) if m and float(m[0].replace(",", ".")) < 1000 else None
    if serie:
        titre = i or (a if cle_serie(a) != cle_serie(serie) else "")
    else:
        serie, titre = a, i or ""
        if n is None:
            serie, titre = None, a
    an = RE_ANNEE.search(un("210", "d") or un("214", "d") or "")
    p = re.search(r"(?<!\d)(\d++)\s*+p", un("215", "a") or "")
    # 070 auteur, 440 dessinateur, 100 auteur adapté… le traducteur (730), le préfacier ou le lettreur n'ont pas écrit le livre
    noms = [", ".join(v for k, v in f if k in "ab") for t in ("700", "701", "702") for f in d.get(t, [])
            if (r := {v for k, v in f if k == "4"}) & {"070", "440", "100", "010", "205", "410", "705"} or not r and t != "702"]
    # nature : bande dessinée (cadre 805) ou roman (803). « Boruto » existe dans les deux, avec les mêmes numéros
    cadre = {v for f in d.get("686", []) for k, v in f if k == "a"}
    bd = True if "805" in cadre or any(k == "a" and "t" in v[4:8] for f in d.get("105", []) for k, v in f) else False if "803" in cadre else None
    return {"bd": bd, "serie": serie, "numero": n, "titre": titre, "isbn13": next((x for f in d.get("010", []) for k, v in f if k == "a" and (x := isbn13(v))), None),
            "editeur": un("210", "c") or un("214", "c"), "annee": int(an[1]) if an else None, "langue": un("101", "a"), "origine": un("101", "c"),
            "pages": int(p[1]) if p else None, "resume": propre(un("330", "a")), "auteurs": noms,
            "mention": " ".join(v for f in d.get("205", []) for k, v in f) + " " + (un("200", "e") or ""), "support": un("200", "b") or ""}


async def _sru(cql, debut, n):
    releve.verifier("catalogue.bnf.fr")
    try:
        async with _bnf_fond if rythme.get() == "fond" else contextlib.nullcontext(), _bnf_places:
            r = await client().get("https://catalogue.bnf.fr/api/SRU", timeout=45, params={
                "version": "1.2", "operation": "searchRetrieve", "recordSchema": "unimarcXchange",
                "maximumRecords": n, "startRecord": debut, "query": cql})
        r.raise_for_status()
        v = await asyncio.to_thread(_lire_bnf, r.content)
    except (httpx.HTTPError, ElementTree.ParseError):
        releve.noter("catalogue.bnf.fr", False)
        raise
    releve.noter("catalogue.bnf.fr", True)
    return v


def _lire_bnf(b):
    x = ElementTree.fromstring(b)
    return next((int(e.text) for e in x.iter() if e.tag.endswith("numberOfRecords")), 0), [_fiche_bnf(e) for e in x.iter() if e.tag.endswith("}record") and any(c.tag.endswith("}datafield") for c in e)]


_vols = {}  # ce que la BnF est déjà en train de chercher


async def _ensemble(cle, faire):
    """Deux pages qui posent la même question au même moment attendent la même réponse."""
    t = _vols.get(cle)
    if t is None or t.done() or t.get_loop() is not asyncio.get_running_loop():
        t = _vols[cle] = asyncio.create_task(faire())
        t.add_done_callback(lambda t: (_vols.pop(cle, None) if _vols.get(cle) is t else None, t.cancelled() or t.exception()))
    return await asyncio.shield(t)


def _parmi(champ, l):
    l = [f'bib.{champ} all "{x}"' for x in dict.fromkeys(l)]
    return l[0] if len(l) == 1 else f"({' or '.join(l)})"


async def bnf(titre, auteur=None, maxi=450, duree=7 * JOUR, champ="title"):
    """`titre`, `auteur` : un nom, ou plusieurs dont un seul suffit. Elle met plusieurs secondes à répondre, quelle que soit la question : mieux vaut tout demander d'un coup."""
    cql = _parmi(champ, [" ".join(mots(t)) for t in ([titre] if isinstance(titre, str) else titre)]) + ' and bib.doctype any "a"'
    if auteur:
        cql += " and " + _parmi("author", [norm(a) for a in ([auteur] if isinstance(auteur, str) else auteur)])
    cle = "bnf 4 " + cql
    if (v := await asyncio.to_thread(base.cache_lire, cle)) is not None:
        return v
    if not duree:
        return await asyncio.to_thread(base.cache_lire, cle, True) or []  # ce qu'elle disait la dernière fois, sans la déranger
    if v := await _d_hier(cle):
        return v
    return await _ensemble(cle, lambda: _bnf(cql, cle, maxi, duree))


async def _bnf(cql, cle, maxi, duree):
    try:
        total, l = await _sru(cql, 1, 50)
    except (httpx.HTTPError, ElementTree.ParseError):
        if (v := base.cache_lire(cle, True)) is None:
            raise
        return v
    suites = await asyncio.gather(*(_sru(cql, d, 50) for d in range(51, min(total, maxi) + 1, 50)), return_exceptions=True)
    entier = True
    for s in suites:
        if isinstance(s, Exception):
            entier = False
        else:
            l += s[1]
    if not l:  # certaines nuits, la BnF répond « aucune notice » pour des séries qu'elle décrit : ce zéro-là n'efface rien, et se vérifie le lendemain
        l, duree = base.cache_lire(cle, True) or [], min(duree, JOUR)
    await asyncio.to_thread(base.cache_ecrire, cle, l, duree if entier else 600)
    return l


RE_EDITION_NOMMEE = re.compile(r"(?:\b(?!(?:nouv\w*|grande?|petite?|premi\S+|deuxi\S+|seconde?|la|une?|cette|notre|\d\w*)\b)\w[\w'’.-]*\s+)[ée]d(?:\.|itions?\b)|\b[ée]d(?:\.|itions?)\]?\s+(?:star|perfect|deluxe|de luxe|pilier|prestige|ultimate|double)\b", re.I)
RE_SPECIALE = re.compile(r"luxe|collector|coffret|sp[ée]ciale|limit[ée]e|colossale|grimoire|double|perfect|deluxe|colou?r|int[ée]grale|(?:black|dark|hokage) [ée]d|[ée]d\S* (?:black|dark|hokage)|anime|\bfilm|roman|quiz|recueil|tomes? \d+\W+\d", re.I)
RE_TIRAGE = re.compile(r"(?:\b\w[\w'’.-]*\s+)?(?:\b[ée]d(?:itions?\b|\.)|\bcoll\b|\btrad\b).*", re.I)  # « 2e éd. », « coll. Shônen », « trad. du japonais » : rien du nom


def _autre_nom(f):
    """« Shaman king 0 », rangé comme le premier tome de « Shaman king » : le titre est celui d'une autre série."""
    m = re.fullmatch(rf"{re.escape(norm(f['serie'] or ''))} (\d{{1,2}})", norm(f["titre"] or ""))
    return bool(m) and int(m[1]) != f["numero"]


def _rapport(f, miens, habituelle=None):
    """L'épaisseur de ce tome au catalogue, pour celle du volume que l'on a. `habituelle` : celle qui sert quand on n'a pas ce numéro. None : l'une des deux manque."""
    a = (miens or {}).get("pages", {}).get(f["numero"]) or habituelle
    return f["pages"] / a if a and (f["pages"] or 0) > 20 else None


def _a_part(f):
    """Un tirage qui dit son nom : édition de luxe, coffret, anime comics, roman tiré du film."""
    return bool(RE_EDITION_NOMMEE.search(f["mention"] or "") or RE_SPECIALE.search(f["mention"] or ""))


def _meme_epaisseur(r):
    return bool(r) and .8 < r < 1.25


def _ecart_median(tomes, miens):
    """L'épaisseur des tomes choisis rapportée à celle des volumes que l'on a. None : rien à comparer."""
    e = sorted(r for f in tomes.values() if (r := _rapport(f, miens)))
    return e[len(e) // 2] if e else None


def _loin(r, miens):
    """Cette épaisseur-là n'est pas la nôtre. Deux fois trop épais ne prouve rien tant qu'on n'a pas vérifié que nos images montrent une page chacune."""
    return r is not None and (r <= .7 or r >= 1.4 and miens["sur"])


def _autre_edition(tomes, miens):
    """Ces tomes-là n'ont pas l'épaisseur des nôtres."""
    return _loin(_ecart_median(tomes, miens), miens)


def _venues_d_ailleurs(l, miens):
    """Les notices d'une autre édition, reconnue à l'épaisseur de ses volumes : sous le même nom que « The Adventure of Dai » en quinze tomes épais, « Dragon Quest » en compte trente-sept minces."""
    r = set()
    for cle in (lambda f: cle_serie(f["serie"]), lambda f: norm(f["editeur"])):
        par = collections.defaultdict(list)
        for f in l:
            if x := _rapport(f, miens):
                par[cle(f)].append(x)
        loin = {k for k, e in par.items() if len(e) > 2 and _loin(sorted(e)[len(e) // 2], miens)}
        r |= {id(f) for f in l if cle(f) in loin}
    return r


def _la_mienne(l, tomes, miens):
    """Les notices de l'édition que l'on possède, reconnue à l'épaisseur de ses volumes : « Shaman King » compte 32 tomes de 190 pages, ou 17 de 380. None : celle qu'on avait choisie est la bonne, ou rien ne permet de le dire."""
    pages, rapport, bon, milieu = miens["pages"], lambda f: _rapport(f, miens), _meme_epaisseur, _ecart_median(tomes, miens)
    if milieu is None:
        return None
    justes = {f["numero"] for f in l if bon(rapport(f))}
    assez = len(justes) >= max(2, .6 * sum(rapport(f) is not None for f in tomes.values()))
    if not _autre_edition(tomes, miens):  # la bonne édition : seuls des numéros pris dans une autre, plus épaisse ou plus mince, sont à revoir
        ailleurs, habituelle, courante = _venues_d_ailleurs(l, miens) if assez else (), sorted(pages.values())[len(pages) // 2], max((f["numero"] for f in l if not _a_part(f)), default=0)
        # « Naruto, édition Hokage » en volumes doubles n'est pas notre tome 20, même quand la BnF a perdu le vrai ; le tout dernier, lui, n'existe parfois qu'en tirage limité
        luxe = lambda f: f["numero"] < courante and _a_part(f) and (r := _rapport(f, miens, habituelle)) is not None and not bon(r)
        reste = [f for f in l if id(f) not in ailleurs and not luxe(f) and (f["numero"] not in justes or (r := rapport(f)) is None or .6 < r < 1.6)]
        fin = max((f["numero"] for f in reste), default=0)
        return [{**f, "coupee": max(tomes) > fin} for f in reste] if len(reste) < len(l) else None
    if not assez:
        return None  # aucune édition de cette épaisseur
    nom = lambda f: (norm(f["editeur"]), norm(f["mention"]))
    sienne, autre = collections.Counter(nom(f) for f in l if bon(rapport(f))).most_common(1)[0][0], collections.Counter(nom(f) for f in tomes.values()).most_common(1)[0][0]
    habituelle, attendus = sorted(pages.values())[len(pages) // 2], round(max(tomes) * milieu, 1)  # 32 tomes de 190 pages tiennent en seize de 380

    def garde(f):
        if r := rapport(f):
            return bon(r)
        return .7 < f["pages"] / habituelle < 1.6 if (f["pages"] or 0) > 20 else nom(f) == sienne != autre
    return [{**f, "mienne": attendus} for f in l if garde(f)]


def _choisir_tomes(fiches, noms, dessin=None, auteurs=None, miens=None):
    """{numéro: notice}, une par tome. `miens` : l'épaisseur des volumes que l'on a déjà, pour suivre la même édition."""
    cles, siens = {cle_serie(n) for n in noms if n}, [m for a in auteurs or [] if (m := {x for x in mots(a, True) if len(x) > 2})]
    l = [f for f in fiches if f["numero"] and f["serie"] and cle_serie(f["serie"]) in cles and f["langue"] in (None, "fre")
         and "multimédia" not in f["support"].lower()
         and not (dessin and f.get("bd") is False and f["titre"]) and not (dessin is False and f.get("bd"))]  # un roman dérivé a toujours son titre ; sans titre, c'est un manga mal classé
    if dessin and len(surs := sorted(f["pages"] for f in l if f.get("bd") and (f["pages"] or 0) > 60)) > 2:  # « Les carnets de l'apothicaire » : le roman porte le nom et les numéros du manga, en deux fois plus épais
        l = [f for f in l if f.get("bd") or not f["pages"] or f["pages"] < 1.7 * surs[len(surs) // 2] or _meme_epaisseur(_rapport(f, miens))]
    t = _par_edition(l, noms, dessin, siens)
    return _par_edition(_la_mienne(l, t, miens) or l, noms, dessin, siens, miens) if miens and miens["pages"] else t


def _par_edition(l, noms, dessin, siens, miens=None):
    edit = collections.Counter(norm(f["editeur"]) for f in l if f["isbn13"])
    # la même série existe souvent en volumes doubles, en coffrets ou en couleur, avec d'autres titres sous les mêmes numéros :
    # l'édition courante est celle dont l'épaisseur est habituelle et dont le titre revient d'un tirage à l'autre
    pages = sorted(f["pages"] for f in l if (f["pages"] or 0) > 60)
    milieu = pages[len(pages) // 2] if pages else 0
    titres = collections.Counter((f["numero"], norm(f["editeur"]), norm(f["titre"])) for f in l if f["titre"])
    # « Junior high school » ou « before the fall », rangés sous le nom et les numéros de la série mère : ce sont d'autres séries
    connus = {m for n in noms if n for m in norm(n).split()}
    en_plus = lambda f: frozenset(m for m in norm(RE_TIRAGE.sub("", f["mention"] or "")).split() if len(m) > 2 and m not in connus)
    # mais les vingt-trois « Demon slayer » sont tous sous-titrés « Kimetsu no yaiba », et seuls six albums tirés du film ne le sont pas : la série, c'est la longue
    lignes = collections.defaultdict(set)
    for f in l:
        if cle_serie(f["serie"]) == cle_serie(noms[0]) and not _a_part(f) and not _autre_nom(f):  # sous le nom demandé : « Dragon Quest, la quête de Dai » n'est qu'un cousin de « The Adventure of Dai »
            lignes[en_plus(f)].add(f["numero"])
    sous, nums = max(lignes.items(), key=lambda x: len(x[1]), default=(frozenset(), ()))
    if (nus := lignes.get(frozenset())) and len(nums) > 2 * len(nus):  # sans aucun volume à ce seul nom, rien ne dit laquelle de deux lignes est la grande : les auteurs décident
        connus |= sous
    derive = lambda f: _autre_nom(f) or bool(en_plus(f))
    # l'édition courante réserve ses ISBN d'avance : ceux de deux tomes voisins se suivent, pas celui d'un coffret
    rang = lambda f: int(f["isbn13"][:12]) if re.fullmatch(r"\d{13}", f["isbn13"] or "") else None
    pris = collections.defaultdict(list)
    for f in l:
        if r := rang(f):
            pris[f["numero"]].append(r)
    # « Akame ga kill ! » et « Akame ga kill ! Zero » s'appellent toutes deux « Red eyes sword » : la bonne est celle que signent les mêmes personnes
    signe = lambda f: sum(any(m & set(mots(a, True)) for a in f.get("auteurs") or []) for m in siens)
    mentions = collections.Counter(norm(f["mention"]) for f in l)
    suit = lambda f: bool(r := rang(f)) and any(abs(r - v) <= 3 for d in (-1, 1) for v in pris.get(f["numero"] + d, ()))
    # « A letter from Keisuke Baji » porte à la BnF le nom et les numéros de « Tokyo Revengers », en un tiers moins épais : ce n'est pas le volume que l'on a
    habituelle = sorted(miens["pages"].values())[len(miens["pages"]) // 2] if miens else None
    etranger = lambda f: bool(miens) and _loin(_rapport(f, miens, habituelle), miens)
    # « La menace universelle » est le tome 16 de « Blake et Mortimer » ; un tirage de club en a fait son tome 1. Une histoire en deux parties, elle, se suit
    ou = collections.defaultdict(collections.Counter)
    for f in l:
        if f["titre"]:
            ou[norm(f["titre"])][f["numero"]] += 1
    deplace = lambda f: bool(f["titre"]) and len(p := ou[norm(f["titre"])]) == 2 and abs(min(p) - max(p)) > 1 and p[f["numero"]] < max(p.values())
    tomes = {}
    for f in l:
        poids = (bool(f["isbn13"]), not derive(f), not _a_part(f), not etranger(f),
                 not dessin or f.get("bd") is True,  # une notice qui dit « bande dessinée » passe avant celle qui n'en dit rien
                 not deplace(f), signe(f), "loisirs" not in norm(f["editeur"]), edit[norm(f["editeur"])], not f["pages"] or not milieu or 0.55 < f["pages"] / milieu < 1.5,
                 dessin is None or f.get("bd") in (None, dessin),  # « Solo Leveling » existe aussi en roman, sous le même nom et les mêmes numéros
                 titres[f["numero"], norm(f["editeur"]), norm(f["titre"])], bool(f["pages"]), suit(f), mentions[norm(f["mention"])] if siens else 0, f["annee"] or 0)
        if f["numero"] not in tomes or poids > tomes[f["numero"]][0]:
            tomes[f["numero"]] = (poids, f)
    # « Les carnets de l'apothicaire : enquêtes à la cour » continue après le dernier tome des « Carnets » : ses numéros à elle ne manquent pas aux nôtres
    plus, moins = (collections.Counter(norm(f["editeur"]) for f in l if derive(f) == d) for d in (True, False))
    a_cote = lambda f: derive(f) or plus[e := norm(f["editeur"])] > 3 * moins[e] > 0
    nets = [n for n, (_, f) in tomes.items() if not a_cote(f)]
    # une notice ne dit pas toujours l'épaisseur du volume : un autre tirage de la même maison la donne. C'est elle qui distingue « Preacher » en neuf tomes de « Preacher » en six gros livres
    nom = lambda f: (f["numero"], norm(f["editeur"]), norm(f["titre"]), en_plus(f), f["titre"] or f.get("bd"))  # sans titre, le roman tiré de la série porte les mêmes nom et numéro
    epais = {nom(f): f["pages"] for f in l if (f["pages"] or 0) > 20 and not _a_part(f)}
    return {n: f if f["pages"] or nom(f) not in epais else {**f, "pages": epais[nom(f)]} for n, (_, f) in tomes.items() if len(nets) < .6 * len(tomes) or n <= max(nets) or not a_cote(f)}


def noms_famille(auteurs):
    """« Eiichiro Oda » : la BnF classe par nom, mais l'ordre varie selon les sources. On essaie les deux."""
    l = [[x for x in norm(a).split() if len(x) > 2] for a in auteurs or []]
    return list(dict.fromkeys([m[-1] for m in l if m] + [m[0] for m in l if m]))


def _du_meme(f, auteurs, dessin):
    """Trouvé sans l'auteur, un tome peut venir d'un homonyme : « Player », le webtoon, et « The Player », la romance."""
    return bool(dessin and f.get("bd")) or bool(f.get("auteurs")) and _memes_auteurs(f, {"auteurs": auteurs or []})


ORIGINES = {"manga": {"jpn"}, "webtoon": {"kor", "chi"}}


def _pseudonyme(l, o):
    """« Vampeerz » est signé Shou Higashiyama sur AniList, et Akiri chez son éditeur français. Le même nom, le même pays, une édition qui ne précède pas l'original : c'est la même œuvre.
    Sauf quand on sait que ce nom sert deux fois, comme « Wind Breaker », ou que ce n'est qu'un de ses autres noms : « Next to You » d'Atsuko Nanba n'est pas « Tonari ni »."""
    nom = cle_serie((o or {}).get("serie") or "")
    if not nom or o["genre"] not in ORIGINES or homonymie.partage(nom):
        return False
    d_ou = {f["origine"] for f in l if f.get("origine")} if any("origine" in f for f in l) else {"jpn" if f.get("genre") == "manga" and o["genre"] == "manga" else "kor" if f.get("genre") in ("manga", "webtoon") else "" for f in l}
    return bool(d_ou) and d_ou <= ORIGINES[o["genre"]] and all(cle_serie(f.get("serie") or "") == nom and (f.get("annee") or 9999) >= (o.get("annee") or 0) for f in l)


def _d_un_autre(l, auteurs, qui=None):
    """Tous signés, et jamais par les nôtres : une autre œuvre du même nom. « Babylon » est un manga de Mado Nozaki, et une BD de Laurent Galandon.
    Un long nom ne se partage pas : « The Player Who Can't Level Up » de Gabinji, que son éditeur français écrit GaVinGe, est bien le même."""
    signes = [f for f in l if f.get("auteurs") and len(set(parlants(f.get("serie") or ""))) < 3]
    return bool(auteurs and signes) and not any(_memes_auteurs(f, {"auteurs": auteurs}) for f in signes) and not _pseudonyme(signes, qui)


def questions(noms, maxi=5):
    """Les noms à demander, le moins possible : « Frieren » trouve aussi « Frieren: Beyond Journey's End », et « Bucket List of the Dead » trouve « Zom 100: Bucket List of the Dead »."""
    l = [(n, set(mots(n))) for n in noms if norm(n) and mots(n)]
    r = []
    for n, m in l:
        court = min((x for x in l if x[1] <= m), key=lambda x: len(x[1]))[0]
        if court not in r:
            r.append(court)
    return r[:maxi]


RE_COUPEE = re.compile(r"\b(?:integrales?|perfect|deluxe|luxe|collector|double|ultimate|prestige|kanzenban|omnibus|edition|coffret|black label)\b")  # « Rick & Morty : L'Intégrale » ne se numérote pas comme « Rick & Morty »
RE_ANNEXE = re.compile(r"\s(?:side[ -]story|another[ -]story|gaiden)\s*(?=[:–-]\s*\w)", re.I)  # « Goblin Slayer Side Story: Year One » est vendu sous le nom « Goblin Slayer: Year One »


def _parts(noms):
    """[(morceau, nom entier)] d'un long nom : « Frieren: Beyond Journey's End » est vendu en France sous le nom « Frieren », « Zom 100: Bucket List of the Dead » sous le nom « 100 bucket list of the dead »."""
    return list(dict.fromkeys((p.strip(), n) for n in noms if ":" in n and not RE_COUPEE.search(norm(n)) for p in n.split(":") if len(norm(p)) > 3 and mots(p)))[:4]


def _du_nom(l, part, nom):
    """Les notices dont la série ne dit rien de plus que ce nom-là, et rien de moins que ce morceau."""
    court, long = set(mots(part)), set(mots(nom))
    return [{**f, "serie": part} for f in l if f["serie"] and court <= set(mots(f["serie"])) <= long]


def _a_une_autre(court, o, l, lue=0):
    """« Death Note: a-Kira » n'est pas « Death Note » : ce nom court est celui d'une autre œuvre de la même main, ou d'une autre plus lue qui commence pareil. « Frieren: Beyond Journey's End », elle, est bien seule à s'appeler « Frieren ».
    `l` : ce que le catalogue répond à ce nom. `lue` : par combien de gens la nôtre est lue."""
    k, debut_, pareilles = cle_serie(court), norm(court).split(), [0]
    miens = {cle_serie(n) for n in [o.get("serie") or o["titre"], *(o.get("alias") or [])] if n} - {k}
    for m in l:
        noms, mains = [n for n in (m["title"].get("romaji"), m["title"].get("english")) if n], [e["node"]["name"]["full"] for e in _signent(m)]
        cles = {cle_serie(n) for n in noms}
        if f"anilist:{m['id']}" == o["id"] or cles & miens:  # elle, ou le roman dont elle est tirée
            lue = max(lue, m.get("popularity") or 0)
        elif o["auteurs"] and mains and memes_plumes(o["auteurs"], mains):
            if k in cles:
                return True
            if any(norm(n).split()[:len(debut_)] == debut_ for n in noms):
                pareilles.append(m.get("popularity") or 0)
    return max(pareilles) * 1.5 > lue


async def _noms_a_elle(courts, o, pannes=None):
    """Parmi ces noms raccourcis, ceux qui désignent bien cette œuvre. Le catalogue se tait : aucun, on y reviendra."""
    courts = list(dict.fromkeys(courts))[:6]
    if not courts or not o or o["genre"] not in ("manga", "webtoon"):  # les autres viennent de catalogues français, sous leur nom d'ici
        return courts
    m = re.fullmatch(r"anilist:(\d+)", o.get("id") or "")
    quoi = "{id popularity title{romaji english} staff(sort:RELEVANCE,perPage:8){edges{role node{id name{full}}}}}"
    q = "query(" + ",".join(f"$q{i}:String" for i in range(len(courts))) + "){" + (f"moi:Media(id:{m[1]}){{popularity}}" if m else "") + "".join(
        f"a{i}:Page(perPage:12){{media(search:$q{i},type:MANGA){quoi}}} b{i}:Page(perPage:12){{media(search:$q{i},type:MANGA,sort:POPULARITY_DESC){quoi}}}" for i in range(len(courts))) + "}"  # les plus ressemblantes, et les plus lues
    try:
        j = (await _json("https://graphql.anilist.co", 90 * JOUR, "POST", json={"query": q, "variables": {f"q{i}": c for i, c in enumerate(courts)}}))["data"]
        return [c for i, c in enumerate(courts) if not _a_une_autre(c, o, j[f"a{i}"]["media"] + j[f"b{i}"]["media"], (j.get("moi") or {}).get("popularity") or 0)]
    except (httpx.HTTPError, KeyError, ValueError, TypeError):
        if pannes is not None:
            pannes.add("AniList")
        return []


def _bout(nom, o):
    """La BnF range « Kaguya-sama: Love is War » sous « Love is war », « Neon Genesis Evangelion » sous « Evangelion » : la fin d'un titre connu ne prend pas la place du nom."""
    c, s = cle_serie(nom), cle_serie(o["serie"]) + " "
    return o["source"] == "AniList" and any(f" {k} ".find(f" {c} ") > 0 for k in map(cle_serie, [o["serie"], *(o.get("alias") or [])]) if f"{k} ".startswith(s))


async def rendre_nom(o):
    """Une fiche qui avait pris le nom court d'une autre retrouve le sien : « Sword Art Online: Alicization Lycoris » cherchait les tomes du roman « Sword Art Online ». None si elle le porte déjà."""
    court, alias, pannes = cle_serie(o.get("serie") or ""), o.get("alias") or [], set()
    if o["source"] != "AniList" or not court or court in {cle_serie(a) for a in alias}:
        return None
    long, m = next((a for a in alias if court in {cle_serie(p) for p, _ in _parts([a])}), None), re.fullmatch(r"anilist:(\d+)", o.get("id") or "")
    if not long or not m or await _noms_a_elle([o["serie"]], {**o, "serie": long}, pannes) or pannes:
        return None
    try:  # sa couverture et son résumé étaient aussi ceux de l'autre
        vraie = _anilist((await _json("https://graphql.anilist.co", methode="POST", json={"query": f"query($i:Int){{Media(id:$i,type:MANGA){{{_CHAMPS}}}}}", "variables": {"i": int(m[1])}}))["data"]["Media"])
    except (httpx.HTTPError, KeyError, ValueError, TypeError):
        return None
    return {**o, **{k: vraie[k] for k in ("serie", "alias", "total", "auteurs", *(("titre", "image", "banniere", "resume") if o["est_serie"] else ()))}}


def _au_plus(x, total):
    """Une série de trois tomes n'a pas de onzième. Un numéro perdu s'écarte (« Mobile Suit Gundam 0079 »), et s'ils sont nombreux à dépasser, c'est une autre série."""
    y = {n: f for n, f in x.items() if not total or n <= total + 1}
    return y if len(y) >= .75 * len(x) else {}


async def tomes_serie(noms, auteurs, duree=7 * JOUR, total=None, dessin=None, miens=None, pannes=None, qui=None):
    """Tous les tomes français d'une série, avec ISBN, titre et résumé. `total` : ce qu'une série terminée devrait compter. `miens` : l'épaisseur des volumes que l'on a. `pannes` : reçoit le nom du catalogue s'il n'a pas répondu."""
    noms, fam = [n for n in dict.fromkeys([*noms, *(RE_ANNEXE.sub("", n) for n in noms if n)]) if n and mots(n)], noms_famille((auteurs or [])[:3])[:4]

    async def lire(titres, de=()):
        try:
            return [situee(f, noms) for f in await bnf(titres, de, duree=duree)] if titres else []
        except (httpx.HTTPError, ElementTree.ParseError):
            if pannes is not None:
                pannes.add("BnF")
            return []
    t = _choisir_tomes(await lire(questions(noms), fam), noms, dessin, auteurs, miens) if fam else {}
    if not t:  # le nom de l'auteur s'écrit parfois autrement : on le vérifie nous-mêmes, un nom de série après l'autre
        longs = [n for n in questions(noms) if len(mots(n)) > 1 or len(norm(n)) > 5]
        l = await lire(longs)
        if len(l) >= 450 and len(longs) > 1:  # trop de réponses pour tenir dans une seule
            l = [f for n in longs for f in await lire([n])]
        for lot in (*([f for f in l if cle_serie(f["serie"] or "") == cle_serie(n)] for n in longs), l):
            x = _choisir_tomes(lot, noms, dessin, auteurs, miens)
            if _d_un_autre(x.values(), auteurs, qui):
                continue
            chez = {norm(f["editeur"]) for f in x.values() if _du_meme(f, auteurs, dessin)}
            if t := {k: f for k, f in x.items() if norm(f["editeur"]) in chez}:
                break
    # « Dragon Quest: The Adventure of Dai » compte quinze tomes épais ; sous le nom « Dragon Quest », trente-sept minces, qui ne sont pas les nôtres
    convient = lambda x: not t or not miens or not _autre_edition(x, miens) or _autre_edition(t, miens)
    ici = {cle_serie(n) for n in noms}
    courts = list(dict.fromkeys(c for n in noms if ":" in n and mots(c := n.split(":")[0].strip()) and cle_serie(c) not in ici))[:2] if total and len(t) < total * 0.6 and fam else []  # « Demon Slayer: Kimetsu no Yaiba » est vendu en France sous le nom « Demon Slayer »
    parts = _parts(noms) if fam and total != 1 and len(t) < .6 * max(1, len((miens or {}).get("pages") or ())) else []  # « Dômu: Rêves d'enfants » tient en un volume : les trois cahiers de 1991 ne sont pas ses tomes
    siens = set(await _noms_a_elle([c for c in (*courts, *(p for p, _ in parts)) if cle_serie(c) not in ici], qui, pannes)) if courts or parts else ()
    if courts := [c for c in courts if c in siens]:
        l = await lire(courts, fam)
        t = max((x for c in courts if len(t) < len(x := _au_plus(_choisir_tomes(l, [c], dessin, auteurs, miens), total)) and convient(x)), key=len, default=t)
    if (parts := [(p, n) for p, n in parts if p in siens or cle_serie(p) in ici]) and len(t) < .6 * max(1, len((miens or {}).get("pages") or ())):
        l = await lire(list(dict.fromkeys(p for p, _ in parts)), fam)
        t = max([t, *(x for p, n in parts if convient(x := _au_plus(_choisir_tomes(_du_nom(l, p, n), [p], dessin, auteurs, miens), total)))], key=len)
    if t and miens and fam and _autre_edition(t, miens):  # « Neon Genesis Evangelion », vendu d'abord sous le nom « Evangelion » en volumes deux fois plus minces
        l, attendus = await lire(questions(noms), fam), round(max(t) * _ecart_median(t, miens), 1)
        longs = [set(mots(n)) for n in noms]
        for s in {cle_serie(f["serie"]): f["serie"] for f in l if f["serie"] and cle_serie(f["serie"]) not in {cle_serie(n) for n in noms} and any(set(mots(f["serie"])) < m for m in longs)}.values():
            x = _choisir_tomes(l, [s], dessin, auteurs, miens)
            if len(x) > 1 and _ecart_median(x, miens) and not _autre_edition(x, miens):
                return {n: {**f, "mienne": attendus} for n, f in x.items()}
    return t


_fonds = set()


RE_TITRE_TOME = re.compile(r"^(.*\w)\W+tome\W*(\d{1,3})$", re.I)


def situee(f, noms):
    """Une notice qui range mal sa série : « L'Avant poste - Tome 1 » dans le titre, ou « Bungô stray dogs » dans un champ et « Beast » dans un autre."""
    if not f["serie"] and f["numero"] is None and (m := RE_TITRE_TOME.match(f["titre"] or "")):
        return {**f, "serie": m[1], "numero": int(m[2]), "titre": ""}
    if f["serie"] and f["mention"].strip() and cle_serie(f["serie"]) not in (cles := {cle_serie(n): n for n in noms}) and (n := cles.get(cle_serie(f"{f['serie']} {f['mention']}"))):
        return {**f, "serie": n, "mention": ""}
    return f


def trous(nums):
    """Les numéros sautés par les catalogues : entre le 16 et le 18, il y a un 17. Rien après le dernier connu, ni avant un numéro perdu loin des autres."""
    l, r, avant = sorted({int(n) for n in nums if n and n >= 1 and n == int(n)}), [], 0
    for n in l:
        if n - avant <= 3:
            r += range(avant + 1, n)
        avant = n
    return r


def tome(n):
    """Un tome dont on ne sait rien que le numéro."""
    return {"numero": n, "titre": "", "isbn13": None, "editeur": None, "annee": None, "date": None, "pages": None, "resume": "", "image": None}


RE_HABILLEE = re.compile(r"collector|coffret|grimoire|colossale|\b[ée]d(?:ition|\.) (?!originale|fran[çc]aise)\w+", re.I)


def _par_numero(l, cles, langues):
    """Un tome par numéro, l'édition courante d'abord : « Édition Grimoire » porte aussi le numéro 1."""
    r = {}
    for a in sorted(l, key=lambda a: bool(RE_HABILLEE.search(a["titre"] or ""))):
        if a["numero"] is not None and a["serie"] and cle_serie(a["serie"]) in cles and a["langue"] in langues:
            r.setdefault(a["numero"], a)
    return r


RE_FIN = re.compile(r"""[.!?…»"”)\]]\s*$""")


async def situer(o):
    """« NEBULAR Recueil 5: Panique dans la Galaxie », ouvert depuis un rayon : personne n'a dit que c'est le cinquième d'une série. Ses voisins du catalogue, si."""
    if o["serie"] or o["genre"] == "audio" or not (m := RE_NUMERO_NU.match(o["titre"])):
        return
    try:
        l = await apple(m["s"].strip(), limite=200)
    except (httpx.HTTPError, KeyError, ValueError):
        return
    x = next((x for x in l if x["serie"] and x["numero"] == int(m["n"]) and cle_serie(x["serie"]) == cle_serie(m["s"]) and _memes_auteurs(x, o)), None)
    if x:
        o.update(serie=x["serie"], numero=x["numero"], titre=m["t"].strip())


async def resume_entier(o):
    """Les listes gardent un résumé raccourci : la fiche va chercher la suite chez celui qui l'a écrit."""
    r = o["resume"] or ""
    if len(r) < 190 or RE_FIN.search(r) and not r.endswith("…") and len(r) not in (240, 500, 600):  # ces longueurs : les listes d'avant la version 33 coupaient net
        return
    try:
        if m := re.fullmatch(r"(?:serie:)?apple:(\d+)", o["id"] or ""):
            j = await _json("https://itunes.apple.com/lookup", 7 * JOUR, params={"id": m[1], **ici()})
            t = propre(next((x.get("description") for x in j["results"]), ""))
        elif m := re.fullmatch(r"anilist:(\d+)", o["id"] or ""):
            j = await _json("https://graphql.anilist.co", 7 * JOUR, "POST", json={"query": "query($i:Int){Media(id:$i){description(asHtml:false)}}", "variables": {"i": int(m[1])}})
            t = propre(j["data"]["Media"]["description"])
        else:
            t = ""
    except (httpx.HTTPError, KeyError, ValueError, TypeError):
        return
    if len(t) > len(r):
        o["resume"] = t


async def fiche(o, frais=False, patience=None, miens=None):
    """Complète une œuvre : tomes pour une série, ISBN et résumé pour un titre seul. `frais` : on guette un nouveau tome. `miens` : l'épaisseur de volumes qui viennent d'arriver, à la place de ceux de la bibliothèque.
    `patience` : au bout de ce délai on rend ce que l'on sait déjà (o["partiel"]) et la BnF finit de répondre dans son coin."""
    o = {**oeuvre(), **o, "partiel": False}
    if o["genre"] == "audio":
        return o, []
    if not o["serie"]:
        if o["langue"] not in ("fr", None):
            return o, []  # la BnF ne décrit que l'édition française
        long = asyncio.create_task(bnf(re.split(r"\s+[-–:(]\s*", o["titre"])[0] if len(mots(o["titre"])) > 7 else o["titre"], (noms_famille(o["auteurs"]) or [None])[0], 100))
        _fonds.add(long)
        long.add_done_callback(lambda t: (_fonds.discard(t), t.cancelled() or t.exception()))
        await asyncio.wait({long}, timeout=patience)
        o["partiel"] = not long.done()
        try:
            l = long.result() if long.done() else []
        except (httpx.HTTPError, ElementTree.ParseError):
            l = []
        l = [f for f in l if f["isbn13"] and f["langue"] in (None, "fre") and "sonore" not in f["support"].lower()
             and max(couverture(o["titre"], f["titre"] or ""), couverture(f["titre"] or f["serie"] or "", o["titre"])) >= 0.8]
        if l:
            edit = collections.Counter(norm(f["editeur"]) for f in l)
            f = max(l, key=lambda f: (norm(f["titre"]) == norm(o["titre"]), bool(o["isbn13"]) and f["isbn13"] == o["isbn13"],
                                      not re.search(r"gros caract|texte int[ée]gral|dossier|classiques? (et|&)|loisirs", (f["mention"] or "") + (f["editeur"] or ""), re.I),
                                      edit[norm(f["editeur"])], f["annee"] or 0))
            o["isbn13"] = f["isbn13"]
            for k in ("editeur", "pages"):
                o[k] = o[k] or f[k]
            if len(o["resume"]) < 80:
                o["resume"] = f["resume"] or o["resume"]
        return o, []

    if rendue := await rendre_nom(o):
        o = {**rendue, "rendue": True}
    noms = [o["serie"]] + (o["alias"] or [])
    anglais = o["langue"] == "en"
    from . import bibliotheque
    miens = miens or bibliotheque.epaisseurs(o) if o["genre"] in DESSINES and not anglais else None
    pannes = set()  # un catalogue muet : ce qu'on en tire est à revoir bientôt
    long = asyncio.create_task(tomes_serie([] if anglais else noms, o["auteurs"], JOUR if frais else 7 * JOUR, o["total"], o["genre"] in DESSINES, miens, pannes, o))
    _fonds.add(long)
    long.add_done_callback(_fonds.discard)
    debut = time.time()
    ap = (await asyncio.gather(apple(o["serie"], limite=200), return_exceptions=True))[0]
    ap = pannes.add("Apple") or [] if isinstance(ap, Exception) else ap
    cles = {cle_serie(n) for n in noms}

    def ranger(l, langues=("fr",)):  # un roman du même nom ne donne ni sa couverture ni son résumé à une série dessinée
        l = [a for a in l if a["serie"] and cle_serie(a["serie"]) in cles and a["langue"] in langues and (a["genre"] != "livre" and o["genre"] in DESSINES or _memes_auteurs(a, o))]
        if o["genre"] in DESSINES and any(a["genre"] != "livre" for a in l):
            l = [a for a in l if a["genre"] != "livre"]  # « Overlord » est aussi un roman, du même auteur
        return {} if _d_un_autre(l, o["auteurs"], o) else _par_numero(sorted(l, key=lambda a: not _memes_auteurs(a, o)), cles, langues)  # « Hunter x Hunter » 1 et 2 existent aussi sous la plume d'un critique
    parnum = ranger(ap, ("en",) if anglais else (regles.maison(),))
    assez = parnum and len(parnum) >= (o["total"] or 0) * 0.6
    fini, _ = await asyncio.wait({long}, timeout=max(0, patience * (1 if assez else 1.4) - time.time() + debut) if patience else None)
    o["partiel"] = not fini
    bn = long.result() if fini and not long.exception() else {} if fini else await tomes_serie([] if anglais else noms, o["auteurs"], 0, o["total"], o["genre"] in DESSINES, miens, qui=o)
    nom_fr = next((f["serie"] for f in bn.values() if f["serie"]), None)
    if nom_fr and cle_serie(nom_fr) != cle_serie(o["serie"]):
        cles.add(cle_serie(nom_fr))
        nom_fr = next((c for n in noms for c in (n, n.split(":")[0].strip()) if cle_serie(c) == cle_serie(nom_fr)), nom_fr)  # la BnF écrit « Demon slayer »
        if len(parnum) < len(bn):
            ap = (await asyncio.gather(apple(nom_fr, limite=200), return_exceptions=True))[0]
            parnum = {**({} if isinstance(ap, Exception) and not pannes.add("Apple") else ranger(ap, (regles.maison(),))), **parnum}
        if o["est_serie"] and o["source"] == "AniList" and not _bout(nom_fr, o):
            if connus.connait(o):  # le nom vaut pour tout le monde : il ne s'apprend que d'une œuvre venue des catalogues
                base.cache_ecrire("nom fr " + o["id"], nom_fr, 90 * JOUR)
    if not parnum and not bn and not isinstance(ap, Exception):
        parnum = ranger(ap, ("en",))  # jamais sortie en France : au moins les numéros
        if o["partiel"]:  # la BnF cherche encore : rien ne dit que les couvertures anglaises soient les bonnes
            parnum = {n: {**a, "image": None, "resume": "", "titre": "", "isbn13": None} for n, a in parnum.items()}
    from . import palmares
    rayon = palmares.tomes(noms) if o["genre"] in DESSINES and not anglais else {}
    o["panne"], o["mienne"] = bool(pannes), next((f["mienne"] for f in bn.values() if f.get("mienne")), None)
    if o["mienne"]:  # une édition double : les marchands de numérique et les sites japonais numérotent l'autre
        siens, court = {f["isbn13"] for f in bn.values() if f["isbn13"]}, max(bn) < o["mienne"] - 1  # court : la BnF n'a pas encore reçu les derniers tomes de cette édition
        parnum, rayon = ({n: a for n, a in d.items() if a.get("isbn13") in siens or court and n not in bn and max(d) <= o["mienne"] + 1} for d in (parnum, rayon))
    o["coupee"] = any(f.get("coupee") for f in bn.values())
    if o["mienne"] or o["coupee"]:
        o["total"] = None  # le total connu est celui de l'autre édition
    tomes = []
    for n in sorted(set(bn) | set(parnum) | set(rayon)):
        b, a = bn.get(n) or {}, parnum.get(n) or rayon.get(n) or {}
        ta = a.get("titre") or ""
        ta = "" if re.search(r"- Tome \d+$", ta) else ta
        tomes.append({"numero": n, "titre": b.get("titre") or ta, "isbn13": b.get("isbn13") or a.get("isbn13"),
                      "editeur": b.get("editeur") or a.get("editeur"), "annee": b.get("annee") or a.get("annee"),
                      # Apple donne la sortie numérique : on ne la garde que si elle tombe l'année du livre papier.
                      "date": a.get("date") if b.get("annee") in (None, a.get("annee")) else None,
                      "pages": b.get("pages"), "resume": a.get("resume") or b.get("resume") or "",
                      "image": a.get("image") or image_isbn(b.get("isbn13"))})
    if o["etat"] == "Terminée" and (o["total"] or 0) > 1 and sum(t["numero"] <= o["total"] for t in tomes) >= o["total"] * 0.6:
        tomes = [t for t in tomes if t["numero"] <= o["total"]]  # « Akira » en couleur compte 14 tomes, « Akira » en compte 6
    if o["mienne"] or o["coupee"]:  # « Hellsing » en cinq volumes doubles, dont la BnF n'a reçu que trois
        tomes += [tome(int(n)) for n in miens["pages"] if n == int(n) and n not in {t["numero"] for t in tomes}]
    if o["genre"] not in DESSINES and len(tomes) > 3:  # « Overlord » compte sept romans, et le seizième, chez un autre éditeur, est un manga
        maison = collections.Counter(norm(t["editeur"]) for t in tomes if t["editeur"]).most_common(1)
        siens = [t for i, t in enumerate(tomes) if not i or t["numero"] - tomes[i - 1]["numero"] <= 3 or not maison or norm(t["editeur"]) == maison[0][0]]
        o["etrangers"], tomes = [t["numero"] for t in tomes if t not in siens], siens
    tomes = sorted([*tomes, *map(tome, trous(t["numero"] for t in tomes))], key=lambda t: t["numero"])
    jour = time.strftime("%Y-%m-%d")
    dernier = max((t["numero"] for t in tomes if t["date"] and t["date"] <= jour), default=0)
    for t in tomes:  # une réédition annoncée ne rend pas « à venir » un tome sorti depuis longtemps
        if t["date"] and t["date"] > jour and t["numero"] < dernier:
            t["date"] = None
    if o["est_serie"]:
        if o["source"] == "AniList" and tomes and "mzstatic" in (tomes[0]["image"] or ""):
            o["image"] = tomes[0]["image"]  # la couverture française plutôt que la japonaise
        premier = next((t["resume"] for t in tomes if t["resume"]), "")
        if premier and o["source"] == "AniList":
            o["resume"] = premier
        if nom_fr and _bout(nom_fr, o):
            o["alias"] += [nom_fr] * (f" {cle_serie(nom_fr)} " in f" {cle_serie(o['serie'])} " and cle_serie(nom_fr) not in map(cle_serie, [o["serie"], *o["alias"]]))  # « Evangelion T08 » reste reconnu
        elif nom_fr and cle_serie(nom_fr) != cle_serie(o["serie"]):
            o["alias"] = [o["serie"]] + o["alias"]
            o["serie"] = o["titre"] = nom_fr
    else:
        t = next((t for t in tomes if t["numero"] == o["numero"]), None)
        if t:
            o["isbn13"] = t["isbn13"] or o["isbn13"]
            o["editeur"] = o["editeur"] or t["editeur"]
            o["pages"] = o["pages"] or t["pages"]
    return o, tomes


# ---------- recherche ----------
RE_NUM_REQUETE = re.compile(r"(?<!\s)\s++(?:(?:tome|volume|vol\.?|t|#)\s*+)?0*(\d{1,3})\s*+$", re.I)


def _regrouper(l, q, num):
    """Les tomes d'une même série deviennent une seule fiche."""
    series, r = collections.OrderedDict(), []
    for o in l:
        if o["genre"] != "audio" and o["serie"] and o["numero"] is not None:
            series.setdefault((cle_serie(o["serie"]), o["genre"] == "livre"), []).append(o)
        else:
            r.append(o)
    for tomes in series.values():
        un_genre(tomes)
        tomes.sort(key=lambda t: (t["langue"] not in (regles.maison(), None), t["numero"] != num, t["numero"]))
        t = tomes[0]
        aut = collections.Counter(a for x in tomes for a in x["auteurs"])
        r.append({**t, "est_serie": True, "adulte": sum(x["adulte"] for x in tomes) * 4 >= len(tomes), "titre": t["serie"], "auteurs": [a for a, _ in aut.most_common(3)], "isbn13": None, "avis": sum(x["avis"] for x in tomes),
                  "total": None, "id": "serie:" + t["id"], "numero": None})
    # « Blue Lock Full Color Selection 3: Michael Kaiser » est un tome de la série du même nom, pas une série
    noms = {cle_serie(o["serie"]) for o in r if o["est_serie"]}
    return [o for o in r if not (o["est_serie"] and (m := re.match(r"(.+?)\s\d{1,3}\s*:", o["serie"])) and cle_serie(m[1]) in noms)]


def un_genre(tomes):
    """Un tome dont le résumé ne dit rien suit l'avis des autres : la série entière est un comic, ou aucun tome ne l'est."""
    if {t["genre"] for t in tomes} == {"bd", "comic"}:
        g = "comic" if sum(t["genre"] == "comic" for t in tomes) * 3 >= len(tomes) else "bd"
        for t in tomes:
            t["genre"] = g


_MOTS = {"fr": "le la les des une est dans qui pour avec et du son sa ses au aux ce cette elle il que de un en a se ne pas par sur plus ont sont leur leurs mais ou si on nous vous lui cet comme tout d l s n qu c j", "en": "the and of to in is with his her for that from on",
         "es": "el los las del una por con para que y su sus como mas pero la de en se un es al lo ha esta este sin entre cuando", "it": "il la le lo si un gli fra tra dell all della delle dello dei del che una per con sono di nel nella anche piu alla dal da non e i",
         "ca": "el la de un els les una amb per que del dels i es seu seva aquest aquesta no en han com molt", "de": "der die das und ein eine mit ist von den dem nicht",
         "pt": "o a os as um uma do da dos das de se no na nao com para por que e em seu sua mais", "nl": "de het een en van is met voor niet op zijn haar",
         "ro": "si de la cu pentru nu este din care sa mai un o pe sau cum prin", "cs": "a v na se ze je do ktery jeho pro pri jako ale byl si to jsou po", "eu": "eta da bat ere du dira baina zuen izan den dute zen bere", "ast": "el los les una por con pa que y ye nun so como na dende tolos cola", "no": "og det en av som er til pa med han den ikke et fra har de", "sv": "och att det som ar av pa med den inte till en ett", "fi": "ja on ei se han oli etta kun mutta",
         "hu": "a az es egy nem hogy is meg volt ez de", "tr": "ve bir bu icin ile de da olan cok", "pl": "i w z na nie sie to jest ktory jak do od przez"}
_MOTS = {k: set(v.split()) for k, v in _MOTS.items()}
# deux langues voisines partagent « la », « il », « que » : seuls comptent les mots que l'autre n'a pas
_PROPRES = {k: (v - _MOTS["fr"], _MOTS["fr"] - v) for k, v in _MOTS.items() if k != "fr"}
_CONNUS = frozenset().union(*_MOTS.values())
RE_LOIN = re.compile("[^\x00-\u024f]")


def langue_de(texte):
    loin = sum(map(str.isalpha, RE_LOIN.findall(texte)))
    if loin and loin > sum(map(str.isalpha, texte)) * 0.3:
        return "autre"  # grec, russe, japonais…
    m = norm(texte).split()
    vus = collections.Counter(filter(_CONNUS.__contains__, m))
    n = {k: tuple(sum(vus[x] for x in mots_ if x in vus) for mots_ in siens) for k, siens in _PROPRES.items()}
    k = max(n, key=lambda k: n[k][0] - n[k][1])
    if n[k][0] > n[k][1] and n[k][0] > 2:
        return k
    return "autre" if len(m) > 13 and sum(c for x, c in vus.items() if x in _MOTS["fr"]) < max(2, len(m) * 0.12) else "fr"


RE_ETUDE = re.compile(r"\"|\bfiches? de lecture|\banalyse|\bétude (sur|de)|\bcommentaire|\bdissertation|\brésumé|\bprofil d|\bbac\b|lepetitlittéraire", re.I)


RE_ORGANISME = re.compile(r"(?:la |le |les |l )?(?:fondation|editions?|collectif|institut|musee|association|societe|universite|ministere|centre)\b")  # « Fondation » cherche Asimov, pas les livres de la fondation Copernic
RE_ENTIER = re.compile(r"(?:(?<!\s)\s++)?(?:[-–:,(]\s*+(?:l['’])?(?:int[ée]grale|[ée]dition int[ée]grale)\b.*|\(tomes?\b.*)$", re.I)  # « Les Misérables - L'intégrale » reste Les Misérables


def _classer(l, q):
    """Le vrai livre avant ceux qui parlent de lui, une seule fiche par œuvre."""
    qm = mots(q)
    lues = regles.langues(base.lire("choix")["langue"]) or ["fr"]
    mienne = lues[0]
    fin = qm[-1] if qm and len(qm[-1]) > 1 else None  # le dernier mot est peut-être encore en train d'être tapé

    def vu(m, titre):
        return m in titre or m == fin and any(t.startswith(fin) for t in titre)

    def rang(o):
        titre = set(norm((o["serie"] or "") + " " + o["titre"]).split())
        aut = {x for a in o["auteurs"][:3] if not RE_ORGANISME.match(norm(a)) and (m := norm(a).split()) for x in (m[0], m[-1])}  # nom ou prénom, dans les deux ordres
        aut_vu = any(m in aut for m in qm)
        reste = [m for m in qm if m not in aut]
        exces = len([m for m in mots(o["serie"] if o["est_serie"] else o["titre"]) if m not in qm and not (fin and m.startswith(fin))]) if reste else 0
        couv = sum(vu(m, titre) or m in aut for m in qm) / max(1, len(qm))
        # Le titre exact d'abord : en français, puis en anglais. Ensuite seulement ceux qui contiennent les mots.
        juste = o["langue"] in (mienne, "en", None) and norm(q) in (norm(o["titre"]), norm(o["serie"] if o["est_serie"] else ""))
        lu = max(bisect.bisect((3, 30, 300), o["avis"]), bisect.bisect((500, 5000, 50000), o.get("_lu") or 0))  # le roman que tout le monde a lu passe devant les essais qui parlent de lui
        return (bool(RE_ETUDE.search(o["titre"])) and not RE_ETUDE.search(q), not juste, -round(couv, 1), not aut_vu, exces > 0, 0 if o["langue"] in (mienne, None) else 1 if o["langue"] == "en" else 2, -lu, exces,
                o["genre"] in DESSINES and not o["est_serie"], norm(o["titre"]) != norm(q), not o["image"])
    r = []
    series = {cle_serie(o["serie"]) for o in l if o["est_serie"]}
    for o in sorted(l, key=rang):
        if not o["est_serie"] and (m := RE_CHAP.search(o["titre"])) and cle_serie(o["titre"][:m.start()]) in series:
            continue  # chapitres vendus un par un : la fiche de la série suffit
        nom = o["serie"] if o["est_serie"] else o["titre"]
        c, a = cle_serie(RE_ENTIER.sub("", nom) or nom if o["genre"] == "livre" else nom), set(norm(" ".join(o["auteurs"])).split())
        fr = o["langue"] in (mienne, None)
        double = next((x for x in r if x["_c"] == c and (x["langue"] in (mienne, None)) == fr and (not a or not x["_a"] or a & x["_a"])), None) if o["genre"] != "audio" else None
        if double:
            double["image"] = double["image"] or o["image"]
            if not double["est_serie"] and not o["est_serie"]:
                double["isbn13"] = double["isbn13"] or o["isbn13"]
            continue
        r.append({**o, "_c": c, "_a": a})
    exact = lambda o: qm and all(vu(m, norm((o["serie"] or "") + " " + o["titre"]).split()) for m in qm) and not rang(o)[4]
    r = [o for o in r if o["langue"] in (*lues, "en", None) or o["langue"] == "autre" and exact(o)]  # rien dans une langue que personne ne lit ici ; langue incertaine, seulement le titre exact
    return rang(r[0])[:7] if r else None, [{k: v for k, v in o.items() if k[0] != "_"} for o in r]


async def _du_fonds(q, genre):
    from . import fonds
    return await asyncio.to_thread(fonds.trouver, q, genre)


async def rechercher(q, genre="tout"):
    """La recherche entière, quand on peut attendre tous les catalogues."""
    r = None
    async for r in chercher(q, genre):
        pass
    return r


def _fini(t):
    _fonds.discard(t)
    t.cancelled() or t.exception()


async def chercher(q, genre="tout"):
    """Rend l'état de la recherche chaque fois qu'un catalogue répond : le plus lent ne retient plus les autres."""
    q = re.sub(r"\s+", " ", q).strip()
    num, qs = None, q
    if ident := identifiant(q):
        async for r in _chercher_numero(*ident):
            yield r
        return
    if re.fullmatch(r"[\d\s-]{8,}[xX]?", q) and len(re.sub(r"\D", "", q)) > 6:  # un ISBN que l'on est en train de taper
        yield {"rayons": {}, "numero": None, "pannes": [], "reste": 0, "identifiant": "isbn", "court": True}
        return
    if m := RE_NUM_REQUETE.search(q):
        if mots(q[:m.start()]):
            num, qs = int(m[1]), q[:m.start()]
    taches, large = {}, 50 if genre == "tout" else 200  # une seule catégorie : on va chercher bien plus loin
    if genre in ("tout", "livre", *DESSINES):
        taches["apple"] = apple(q, limite=large)
        if num is not None:
            taches["apple2"] = apple(qs, limite=large)
        elif genre == "comic":  # « Saga » seul ramène des romances : le mot « comics » vise le bon rayon
            taches["apple2"] = apple(q + " comics", limite=large)
        taches["fonds"] = _du_fonds(qs, genre)
    if genre in ("tout", "manga", "webtoon"):
        taches["anilist"] = anilist(qs, limite=24 if genre == "tout" else 50)
        if len(mots(qs)) > 1 or len(qs) > 5:
            taches["enligne"] = _en_ligne(qs)
    if genre in ("tout", "audio"):
        taches["audible"] = audible(q, 20 if genre == "tout" else 50, langues=(None, "french", "english"))
        taches["applea"] = apple(q, "audiobook", 25 if genre == "tout" else 200)
    if genre in ("livre", "bd", "comic"):
        taches["bnf"] = bnf(qs, None, 50)
    en = {asyncio.create_task(c): nom for nom, c in taches.items()}
    for t in en:  # une recherche abandonnée en route finit quand même, et sert à la suivante
        _fonds.add(t)
        t.add_done_callback(_fini)
    rep, pannes, attente, secours = {}, [], set(en), False
    while attente:
        finis, attente = await asyncio.wait(attente, return_when=asyncio.FIRST_COMPLETED)
        if attente:  # deux réponses presque simultanées ne font qu'un affichage
            plus, attente = await asyncio.wait(attente, timeout=0.05)
            finis |= plus
        for t in finis:
            if t.exception():
                pannes.append(en[t])
                for nom, c in _releves(en[t], qs, genre, en.values()):
                    s = asyncio.create_task(c)
                    en[s] = nom
                    attente.add(s)
                    _fonds.add(s)
                    s.add_done_callback(_fini)
            else:
                rep[en[t]] = rep.get(en[t], []) + t.result()
        if attente and {en[t] for t in finis} == {"fonds"} and not rep.get("fonds"):
            continue  # rien de plus à montrer
        r = _assembler(qs, num, genre, rep, not attente)
        if not attente and not secours and (c := _dernier_recours(r, qs, genre, en.values())):
            secours, s = True, asyncio.create_task(c[1])
            en[s] = c[0]
            attente.add(s)
            _fonds.add(s)
            s.add_done_callback(_fini)
            r = _assembler(qs, num, genre, rep, False)
        if attente and genre == "tout" and "apple" not in rep and "apple" not in pannes and not set(r) - {"audio"}:
            continue  # les livres audio seuls ne disent rien de ce qu'on cherche : on attend le catalogue des livres
        yield {"rayons": r, "numero": num, "pannes": pannes, "reste": len(attente)}


def _releves(nom, q, genre, deja):
    """Qui répond à la place d'un catalogue en panne."""
    if nom == "anilist":
        return [("releve", releve.mangas(q))]
    if nom == "apple":
        return [("livres", releve.livres(q))] + ([("bnf", bnf(q, None, 50))] if "bnf" not in deja and regles.maison() == "fr" else [])
    return []


def _dernier_recours(rayons, q, genre, deja):
    """Aucun livre ne porte tous les mots demandés, ou ceux qui les portent parlent de quelqu'un sans être de lui : le catalogue le plus complet,
    trop lent pour être interrogé à chaque fois, connaît aussi les petits éditeurs, les livres épuisés et ceux qui n'existent qu'en papier."""
    if genre not in ("tout", "livre", "bd", "comic") or len(q) < 4:
        return None
    vu = [o for g, l in rayons.items() if g != "audio" for o in l if couverture(q, " ".join([o["titre"], o["serie"] or "", *o["auteurs"], *o["alias"]])) >= 1]
    if regles.maison() == "fr":
        if not vu:
            return "bnf", asyncio.wait_for(_bnf_large(q), 12)
        juste = any(norm(q) in map(norm, [o["titre"], o["serie"] or "", *o["alias"]]) or set(norm(q).split()) & set(norm(" ".join(o["auteurs"])).split()) for o in vu)  # c'est son titre, ou son auteur est dans la question
        return ("bnf", asyncio.wait_for(_bnf_plume(q), 8)) if _un_nom(q) and not juste else None
    return ("livres", asyncio.wait_for(releve.livres(q), 12)) if not vu and "livres" not in deja else None


def _un_nom(q):
    """Ce que l'on cherche pourrait être le nom de quelqu'un."""
    return len(norm(q).split()) <= 3 and not re.search(r"\d", q)


def _signe(q, nom):
    """Ce nom est celui que l'on cherche. Un seul mot : un nom de plume ou de famille, pas un prénom."""
    m, l = norm(q).split(), norm(nom).split()
    return l in (m, m[::-1]) or bool(l) and (m[0] in (l[-1], norm(nom.split(", ")[0])) if len(m) == 1 else set(m) <= set(l))


async def _bnf_plume(q):
    """Ce qu'a écrit cette personne : « Squeezie » n'est dans le titre d'aucun de ses albums."""
    return [f for f in await bnf(q, None, 50, champ="author") if any(_signe(q, a) for a in f["auteurs"])] if _un_nom(q) else []


async def _bnf_large(q):
    """Par le titre et par l'auteur, sinon par tous les mots de la notice : « obsolescence homme anders » mêle les deux."""
    titres, plume = await asyncio.gather(bnf(q, None, 50), _bnf_plume(q))
    return titres + plume or (await bnf(q, None, 50, champ="anywhere") if len(mots(q)) > 1 else [])


async def _en_ligne(q):
    """WEBTOON et MangaDex, sans les attendre plus de quelques secondes."""
    from . import enligne, indexeurs
    cle = "enligne " + norm(q)
    if (l := base.cache_lire(cle)) is None:
        l = await asyncio.wait_for(enligne.oeuvres(indexeurs.client(), q), 9)
        base.cache_ecrire(cle, l, JOUR)
    return l


def _memes_auteurs(a, b):
    """« Ryoji Hirano » et « Ryouji Hirano » : chaque catalogue écrit les noms japonais à sa façon."""
    return memes_plumes(a["auteurs"], b["auteurs"])


def _premier_auteur(a, b):
    return bool(a["auteurs"] and b["auteurs"]) and (_memes_auteurs({"auteurs": a["auteurs"][:1]}, b) or _memes_auteurs(a, {"auteurs": b["auteurs"][:1]}))


def _famille(an, ap, q):
    """Un manga décrit par deux catalogues ne fait qu'une fiche : celle d'AniList, plus complète, avec le nom français et la couverture d'Apple.
    Ses histoires dérivées restent, sous leur propre nom ; celles qui n'ont jamais fait un livre s'effacent. Retire de `ap` ce qui a trouvé sa place."""
    cles = lambda o: {cle_serie(n) for n in [o["serie"], *o["alias"]] if n}
    par = {o["id"]: o for o in an}
    for a in sorted((a for a in ap if a["genre"] == "manga"), key=lambda a: (not a["est_serie"], a["langue"] not in (regles.maison(), None))):
        nom = cle_serie(a["serie"] if a["est_serie"] else a["titre"])
        if not nom:
            continue
        m = next((o for o in an if nom in cles(o) and _memes_auteurs(a, o)), None)
        if not m and a["est_serie"]:  # « Demon Slayer » en librairie, « Demon Slayer: Kimetsu no Yaiba » chez AniList
            m = max((o for o in an if not o.get("_parents") and _memes_auteurs(a, o) and any(c.startswith(nom + " ") for c in cles(o))), key=lambda o: o.get("_lu") or 0, default=None)
        if not m and not a["est_serie"]:  # « Demon Slayer Spin-off » : le seul volume dérivé signé du même auteur
            l = [o for o in an if o["total"] == 1 and o.get("_parents") and _premier_auteur(a, o) and any(nom.split()[0] in {c.split()[0] for c in cles(par[p]) if c} for p in o["_parents"] if p in par)]
            m = l[0] if len(l) == 1 else None
        if not m:
            continue
        ap.remove(a)
        if a["langue"] in (regles.maison(), None):
            if a["est_serie"] and cle_serie(m["serie"]) != nom:
                m["alias"] = [m["serie"], *m["alias"]]
                m["serie"] = m["titre"] = a["serie"]
            if not m.get("_fr"):
                m["image"], m["_fr"] = a["image"] or m["image"], True
    r = []
    for o in an:
        mere = next((par[p] for p in o.get("_parents") or () if p in par), None) or max((x for x in an if x is not o and any(re.match(re.escape(n) + r"\s*[:–-]\s", o["titre"], re.I) for n in {x["serie"], *(x["alias"] if _memes_auteurs(o, x) else [])} if len(n) > 3)), key=lambda x: x.get("_lu") or 0, default=None)
        if o.get("_court") and norm(q) not in {norm(n) for n in [o["titre"], *o["alias"]]} and any(p in par and not par[p].get("_court") for p in o.get("_voisins") or ()):
            continue
        if mere:
            for n in sorted({mere["serie"], *mere["alias"]}, key=len, reverse=True):
                if len(n) > 3 and norm(o["titre"]).startswith(norm(n) + " ") and (t := re.sub(r"^[\s:–-]+", "", o["titre"][len(n):])) and o["titre"][:len(n)].lower() == n.lower():
                    o["court"], o["autour"] = t.capitalize() if t.isupper() else t[0].upper() + t[1:], mere["serie"]
                    break
        r.append(o)
    # « Renge to Naruto! » : un titre confidentiel, sans lien avec la série cherchée, n'a rien à faire à côté d'elle
    if chef := max((o for o in r if norm(q) in {norm(n) for n in [o["titre"], *o["alias"]]}), key=lambda o: o.get("_lu") or 0, default=None):
        lien = lambda o: o is chef or o.get("autour") or chef["id"] in (o.get("_parents") or set()) | (o.get("_voisins") or set()) or _memes_auteurs(o, chef)
        r = [o for o in r if lien(o) or (o.get("_lu") or 0) * 50 >= (chef.get("_lu") or 0)]
    return r


def _sans_traductions(l, q):
    """Quand une œuvre existe en français, sa traduction anglaise ne fait pas une fiche de plus : la série française la propose déjà parmi ses versions."""
    if (mienne := regles.maison()) == "en":
        return l
    par = collections.defaultdict(list)
    for o in l:
        if o["langue"] in (mienne, None):
            for n in {o["serie"] if o["est_serie"] else o["titre"], *o["alias"]}:
                par[cle_serie(n)].append(o)
    meme = lambda o, x: (o["genre"] in DESSINES) == (x["genre"] in DESSINES)
    etranger = lambda o: not any(norm(a) for a in o["auteurs"])  # « 鳥山明 » : le même auteur, dans son écriture

    def double(o):
        nom = cle_serie(o["serie"] if o["est_serie"] else o["titre"])
        if any(meme(o, x) and (_memes_auteurs(o, x) or etranger(o) or o["genre"] in DESSINES and " " in nom) for x in par.get(nom, ())):
            return True
        return any(n and nom.startswith(n + " ") and not set(mots(q)) - set(n.split()) and any(x["est_serie"] and meme(o, x) and o["auteurs"] and _memes_auteurs(o, x) for x in y) for n, y in par.items())
    return [o for o in l if o["langue"] != "en" or not double(o)]


RE_FASCICULE = re.compile(r"\s#\s?\d+\s*$")  # « Saga #6 » : un fascicule américain de 22 pages, vendu à l'unité


def _assembler(qs, num, genre, rep, fini):
    """Réunit ce que les catalogues ont répondu jusqu'ici."""
    rep, x = {k: [{**o} for o in l] for k, l in rep.items()}, adultes.ouvert()

    def pertinent(o, seuil=0.7):
        return couverture(qs, " ".join([o["titre"], o["serie"] or "", *o["auteurs"], *o["alias"]])) >= seuil

    ap = _regrouper([o for o in numeroter(list({o["id"]: o for o in rep.get("fonds", []) + rep.get("apple", []) + rep.get("apple2", []) + rep.get("livres", [])}.values())) if pertinent(o) and not (o["genre"] == "comic" and RE_FASCICULE.search(o["titre"]))], qs, num)
    an = _famille([o for o in rep.get("anilist", []) + rep.get("releve", []) if pertinent(o, 0.5)], ap, qs)
    noms = {cle_serie(n) for o in an + ap if o["genre"] in DESSINES for n in [o["serie"] or o["titre"], *o["alias"]]}
    for o in rep.get("enligne", []):  # ce que personne d'autre ne connaît sous ce nom
        if not noms & (n := {cle_serie(x) for x in [o["serie"], *o["alias"]]}):
            noms |= n
            an.append(o)
    audio, vus = [], set()
    for o in rep.get("audible", []) + rep.get("applea", []):
        k = (cle_serie(re.split(r" - |: ", o["titre"])[0]), min(map(norm, o["auteurs"]), default=""))
        if pertinent(o) and k not in vus and (digne(o, True) or not RE_SERIE_B.search(o["titre"]) and couverture(qs, " ".join([o["titre"], *o["auteurs"]])) >= 1):
            vus.add(k)
            audio.append(o)
    if rep.get("bnf"):
        vus, premiers = {cle_serie(o["serie"] or o["titre"]) for o in ap}, {}
        for f in rep["bnf"]:
            if f["langue"] not in (None, "fre") or "imprimé" not in f["support"].lower() and f["support"] or not f["isbn13"]:
                continue
            k = cle_serie(f["serie"] or f["titre"])
            if k not in premiers or f["serie"] and premiers[k]["serie"] and (f["numero"] or 999) < (premiers[k]["numero"] or 999):  # une série se montre par son premier tome
                premiers[k] = f
        for f in premiers.values():
            nom = f["serie"] or f["titre"]
            if cle_serie(nom) in vus or couverture(qs, nom + " " + " ".join(f["auteurs"])) < 0.7:
                continue
            vus.add(cle_serie(nom))
            noms = [" ".join(reversed(a.split(", "))) for a in f["auteurs"]]
            g = "livre" if genre == "livre" or genre == "tout" and not f.get("bd") else _dessin_de(f, nom, noms)
            if f.get("bd") if g == "livre" else g not in ("livre", "comic") and not f.get("bd"):  # « La Saga des Orcadiens » n'est pas une BD, « Blacksad » n'est pas un roman
                continue
            ap.append(oeuvre(id="bnf:" + f["isbn13"], source="BnF", genre=g, serie=f["serie"], titre=nom, est_serie=bool(f["serie"]),
                             auteurs=[" ".join(reversed(a.split(", "))) for a in f["auteurs"][:2]], annee=f["annee"], editeur=f["editeur"],
                             resume=f["resume"], isbn13=None if f["serie"] else f["isbn13"], image=image_isbn(f["isbn13"])))

    gardes = {id(o) for o in _sans_traductions(an + ap, qs)}
    an, ap = [o for o in an if id(o) in gardes], [o for o in ap if id(o) in gardes]
    r = {"livre": [o for o in ap if o["genre"] == "livre"], "bd": [o for o in ap if o["genre"] == "bd"], "comic": [o for o in ap if o["genre"] == "comic"],
         "manga": [o for o in an if o["genre"] == "manga"] + [o for o in ap if o["genre"] == "manga"],
         "webtoon": [o for o in an if o["genre"] == "webtoon"], "audio": audio}
    r = {k: l for k, l in ((k, [o for o in l if adultes.visible(o, x)]) for k, l in r.items()) if l}
    r = {k: _classer(l, qs) for k, l in r.items()}
    r = {k: l[:40 if genre == "tout" else 200] for k, (_, l) in sorted(((k, x) for k, x in r.items() if x[1]), key=lambda x: (x[1][0], num is not None and x[0] not in DESSINES, not x[1][1][0]["est_serie"]))}  # le rayon qui répond le mieux en premier
    if genre != "tout" and (r.get(genre) or not fini):
        r = {k: r[k] for k in (genre, *({"manga", "webtoon"} - {genre} if genre in ("manga", "webtoon") else ())) if r.get(k)}  # les deux se confondent souvent : l'autre rayon suit
    return r


async def _isbn_bnf(i, champ="isbn"):
    total, l = await _sru(f'bib.{champ} any "{i}"', 1, 5)
    for f in l[:1]:
        i = f["isbn13"] or i
        aut = [" ".join(reversed(a.split(", "))) for a in f["auteurs"][:2]]
        return oeuvre(id="bnf:" + i, source="BnF", genre=_dessin_de(f, f["serie"] or f["titre"] or "", aut) if f["bd"] else "livre", serie=f["serie"], numero=f["numero"], titre=f["titre"] or (f"{f['serie']} - Tome {f['numero']}" if f["numero"] is not None else f["serie"] or ""),
                      auteurs=aut, annee=f["annee"], editeur=f["editeur"], resume=f["resume"], isbn13=isbn13(i), pages=f["pages"], image=image_isbn(i), langue={"fre": "fr", "eng": "en", None: "fr"}.get(f["langue"], "autre"))
    return None


async def _isbn_apple(i):
    j = await _json("https://itunes.apple.com/lookup", params={"isbn": i, **ici()})
    return next((o for x in j["results"] if x.get("trackName") and adultes.visible(o := _apple(x))), None)


async def _isbn_ailleurs(i):
    """Une édition étrangère, que ni la BnF ni Apple France ne connaissent."""
    j = await _json("https://openlibrary.org/search.json", params={"isbn": i, "limit": 1, "fields": "key,title,author_name,first_publish_year,cover_i,language"})
    for d in (j.get("docs") or [])[:1]:
        if d.get("title"):
            return oeuvre(id="isbn:" + i, source="Open Library", titre=d["title"], auteurs=(d.get("author_name") or [])[:3], annee=d.get("first_publish_year"), isbn13=i,
                          image=f"https://covers.openlibrary.org/b/id/{d['cover_i']}-L.jpg" if d.get("cover_i") else image_isbn(i), langue="fr" if (d.get("language") or ["eng"]) == ["fre"] else "en")
    return None


async def _sans_panne(t, delai=12):
    """Ce que répond ce catalogue, ou rien : (réponse, en panne)."""
    try:
        return await asyncio.wait_for(t, delai), False
    except (httpx.HTTPError, ElementTree.ParseError, TimeoutError, ValueError, KeyError, TypeError):
        return None, True


def _dans_sa_serie(o, rayons):
    """La fiche complète de l'œuvre dont ce numéro désigne un volume : le bon genre, la série entière, la bonne couverture."""
    noms = {cle_serie(n) for n in (o["serie"], None if o["serie"] else o["titre"], None if o["serie"] else re.split(r"\s*[:(]|\s-\s", o["titre"])[0]) if n}
    for l in rayons.values():
        for x in l:
            if x["genre"] != "audio" and noms & {cle_serie(n) for n in [x["serie"] or x["titre"], x["titre"], *x["alias"]] if n} and _memes_auteurs(o, x) and (x["est_serie"] or not o["serie"] or o["numero"] is None):
                return x
    return None


async def _chercher_numero(sorte, i):
    """L'état de la recherche d'un livre par son numéro : d'abord le livre, puis la même œuvre avec toute sa série."""
    dire = lambda o, reste, pannes=(), numero=None: {"rayons": {o["genre"]: [o]} if o and adultes.visible(o) else {}, "numero": numero, "pannes": list(pannes), "reste": reste, "identifiant": sorte}
    if sorte == "isbn" and not i:
        yield {**dire(None, 0), "faux": True}  # un chiffre de travers : le dernier sert de contrôle
        return
    if sorte not in ("isbn", "ean"):
        async def lire():
            if sorte == "anilist":
                j = await _json("https://graphql.anilist.co", methode="POST", json={"query": f"query($i:Int){{Media(id:$i,type:MANGA){{{_CHAMPS}}}}}", "variables": {"i": int(i)}})
                return next(iter(_series([j["data"]["Media"]])), None)
            if sorte == "asin":
                j = await _json(f"https://api.audible.fr/1.0/catalog/products/{i}", params={"response_groups": "contributors,media,product_attrs,product_desc,product_extended_attrs,series,rating", "image_sizes": "500"})
                return _audible(j["product"]) if (j.get("product") or {}).get("title") else None
            j = await _json("https://itunes.apple.com/lookup", params={"id": i, **ici()})
            return next((_apple(x) for x in j["results"] if x.get("trackName")), None)
        o, panne = await _sans_panne(lire())
        yield dire(o, 0, ["catalogue"] if panne else ())
        return
    # les trois ensemble : la BnF connaît tout mais met parfois vingt secondes, les deux autres répondent aussitôt
    taches = {"bnf": asyncio.create_task(_sans_panne(_isbn_bnf(i, sorte), 22))}
    if sorte == "isbn":
        taches |= {"apple": asyncio.create_task(_sans_panne(_isbn_apple(i))), "ailleurs": asyncio.create_task(_sans_panne(_isbn_ailleurs(i)))}
    o, restent = None, set(taches.values())
    try:
        while restent:
            _, restent = await asyncio.wait(restent, return_when=asyncio.FIRST_COMPLETED)
            r = {n: t.result()[0] for n, t in taches.items() if t.done()}
            if x := r.get("bnf") or r.get("apple") or r.get("ailleurs"):
                if not o or x["source"] != o["source"]:
                    o = x
                    yield dire(o, 1, numero=o["numero"])
                if o["source"] != "Open Library":  # une édition française bien décrite : inutile d'attendre les autres
                    break
    finally:
        for t in taches.values():
            t.cancel()
    if not o:
        yield dire(None, 0, ["catalogue"] if taches["bnf"].result()[1] else ())
        return
    entier = None
    with contextlib.suppress(TimeoutError):
        async with asyncio.timeout(15):
            async for r in chercher(" ".join([o["serie"] or o["titre"], *([] if o["serie"] else [n.split()[-1] for n in o["auteurs"][:1] if n.split()])])):
                if entier := _dans_sa_serie(o, r["rayons"]):
                    break
    if entier and not entier["est_serie"]:  # la même œuvre, dans l'édition de ce numéro
        entier = {**entier, "isbn13": isbn13(i) or o["isbn13"], "image": entier["image"] or o["image"]}
    yield dire(entier or o, 0, numero=o["numero"])
