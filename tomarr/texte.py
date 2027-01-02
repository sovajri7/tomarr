"""Lecture des titres : tomes, langue, format, et note de correspondance."""
import difflib
import functools
import html
import math
import re
import unicodedata

GENRES = ("livre", "bd", "comic", "manga", "webtoon", "audio")
DESSINES = ("bd", "comic", "manga", "webtoon")
EXT_BD = ("cbz", "cbr", "cb7", "zip", "rar", "7z")
EXT_LIVRE = ("epub", "azw3", "azw", "mobi", "fb2", "pdf")
EXT_AUDIO = ("m4b", "m4a", "mp3", "flac", "ogg", "opus", "aac", "wma", "wav")
JUMEAUX = {"cb7": "cbr", "azw": "azw3", "m4a": "m4b"}  # même famille de format, un seul nom dans les réglages
EXT_IMAGE = ("jpg", "jpeg", "png", "webp", "gif", "avif", "bmp")

VIDES = {"le", "la", "les", "l", "un", "une", "des", "du", "de", "d", "et", "a", "au", "aux", "en",
         "the", "of", "and", "tome", "tomes", "volume", "vol", "t", "n", "qu", "s", "c", "j", "ne", "sur"}
TECHNIQUES = set("""french vf vff vfi truefrench fr fra francais multi english en eng vostfr epub pdf cbz cbr cb7 mobi azw3 azw
    fb2 m4b m4a mp3 flac ebook ebooks livre livres bd bds manga mangas scan scans webtoon webtoons comic comics audiobook
    audiobooks audio lu par ok hd web digital retail repack proper complet complete integrale integral serie series pack
    collection edition editions kbps kb s go mo ed team notag tag chapitre chapitres chap chaps chp ch naver liseuse rip webrip x264 1080p
    unabridged abridged numerique roman romans version couleur color noir blanc oneshot en cours fini termine
    scantrad fansub officiel intégrales integrales aventures aventure roman poche nouvelle nouvelles repost v2 v3 hq hd lunii tonie
    glenat glénat kana pika kurokawa meian ki oon panini delcourt tonkam soleil dargaud dupuis lombard casterman kaze
    crunchyroll gallimard folio hachette audiolib lizzie audible flammarion actes sud""".split())


@functools.lru_cache(40000)
def norm(s):
    s = (s or "").replace("œ", "oe").replace("Œ", "Oe").replace("æ", "ae").replace("ß", "ss")
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    return re.sub(r"\bone shot\b", "oneshot", re.sub(r"[^a-z0-9]+", " ", s).strip())  # « one » seul est un vrai mot : « Player One » n'est pas « Player »


def mots(s, garder_vides=False):
    l = norm(s).split()
    utiles = [m for m in l if m not in VIDES]
    return l if garder_vides or not utiles else utiles


PETITS = set("a à au aux de des du en et l la le les ou par pour sur un une d dans of the and to in".split())


def sans_cris(t):
    """« WARREN ELLIS PRÉSENTE HELLBALZER » se lit mieux « Warren Ellis Présente Hellbalzer ». Un sigle, un nombre romain ou un nom de quatre lettres restent comme ils sont."""
    if not t or not t.isupper() or len(re.findall(r"[^\W\d_]", t)) < 6:
        return t
    romain = re.compile(r"[IVXLC]+")
    return re.sub(r"[^\W\d_]+", lambda m: m[0] if romain.fullmatch(m[0]) and len(m[0]) > 1 else m[0].lower() if m[0].lower() in PETITS and m.start() and t[m.start() - 1] in " '’" else m[0].capitalize(), t)


def couverture(attendu, texte):
    a = mots(attendu)
    if not a:
        return 0.0
    t = set(norm(texte).split())
    return sum(m in t for m in a) / len(a)


@functools.lru_cache(40000)
def sans_et(t):
    """« Blake & Mortimer », « Blake et Mortimer », « Rick and Morty » : le petit mot du milieu ne distingue personne. Sur un nom déjà passé par `norm`."""
    return re.sub(r"(?<=[a-z0-9]) (?:et|and) (?=[a-z0-9])", " ", t)


@functools.lru_cache(80000)
def cle_serie(s):
    s = norm(s)
    s = re.sub(r"^(?:une?|les) aventures? (?:des?|du|d) ", "", s)  # « Une aventure des Spectaculaires », écrit la BnF
    return re.sub(r"^(le|la|les|l|the) ", "", sans_et(s))


RE_HABIT = re.compile(r"^biblio ?(?:college|lycee) (?=\w)| (?:l |en )?(?:edition |version )?integrales?\b.*$"
                      r"| (?:classiques? (?:patrimoine|compagnie)|parcours associe|livres? (?:i|1) (?:a )?[ivx\d]+|(?:textes?|editions?|versions?) (?:abregee?s?|integral|integraux|illustree?s?|annotee?s?|enrichie?s?|critiques?|scolaires?|prescrites?))\b.*$")


def sans_habit(cle):
    """« Locke & Key - Intégrale Master » est Locke & Key relié autrement, « Moby Dick - Texte abrégé » reste Moby Dick. Sur un nom déjà passé par `cle_serie`."""
    nu = RE_HABIT.sub("", cle)
    return cle if nu == cle else cle_serie(nu) or cle


_T = r"(?:tomes?|volumes?|vols?|livre|t|v|n°|n|#)"
_SEP = r"\s*(?:-|–|à|a|au|to|~|>|et|&)\s*"
RE_PLAGE = re.compile(rf"(?<![a-z0-9])(?:{_T}|livres)\s*0*(\d{{1,3}}){_SEP}(?:{_T}\s*)?0*(\d{{1,3}})(?![\d])", re.I)
RE_PLAGE_COLLEE = re.compile(r"(?<![a-z0-9])t0*(\d{1,3})\s+t0*(\d{1,3})(?!\d)", re.I)  # « [T1.T41] »
RE_PLAGE_NUE = re.compile(r"(?<![\d.])0*(\d{1,3})\s*(?:-|–|à|to)\s*0*(\d{1,3})(?![\d.])", re.I)
RE_TOME = re.compile(rf"(?<![a-z0-9]){_T}\s*0*(\d{{1,3}}(?:\.5)?)(?![\d])", re.I)
_C = r"(?:chapitres?|chapters?|chaps?|chp|ch|episodes?|eps?)"
RE_CHAP_PLAGE = re.compile(rf"(?<![a-z0-9]){_C}\s*0*(\d{{1,4}}){_SEP}(?:{_C}\s*)?0*(\d{{1,4}})(?!\d)", re.I)
RE_CHAP = re.compile(rf"(?<![a-z0-9]){_C}\s*0*(\d{{1,4}}(?:\.\d)?)(?!\d)", re.I)
RE_ANNEE = re.compile(r"(?<!\d)(19[5-9]\d|20[0-4]\d)(?!\d)")
# « Kagurabachi v01-07,066-120 (2024-2026) (Digital) », « Alya 001-051 (2024) (Digital) » : sans « v », trois chiffres devant l'année comptent des chapitres
_NU = r"(?:\d{3}|1[0-8]\d\d)(?:\.\d)?"
RE_NUS = re.compile(rf"(?<=[\w)\]!?.’'\"…])([ ,+&]+)({_NU}(?:\s?-\s?{_NU})?)(?=\s*(?:\((?:19|20)\d\d(?:-(?:19|20)\d\d)?\)\s*\((?!-)|\(Digital\b(?!-Comp)))", re.I)
RE_FR = re.compile(r"(?<![a-z])(french|truefrench|vff|vfi|vf|fran[cç]ais|fra|fre|fr)(?![a-z])", re.I)
RE_MULTI = re.compile(r"(?<![a-z])multi(?![a-z])", re.I)
# « Anglais » ne compte qu'entre crochets ou en étiquette : « Le Patient anglais » est un livre français
# « L'Avenir en commun », « Le tour du monde EN 80 jours » : « en » n'est une langue qu'entre crochets, ou en capitales devant un format ou à la fin
RE_EN = re.compile(r"(?<![a-z])(?:english|eng)(?![a-z])|[\[(](?:[^\[\]()]*[ /,+|-])?en[\])]|[-–|/]\s*en\s*$|(?-i:(?<![A-Za-z])EN)(?=\s*$|\s*[\[\](){}|/+]|[\s._-]+(?:epub|pdf|cb[zr7]|azw3?|mobi|mp3|m4[ab]|ebook|digital|scan)|-[A-Za-z0-9]+$)|[\[(][^\[\]()]*(?<![a-z])anglais(?![a-z])[^\])]*[\])]|(?<![a-z])(?:version|vo)[ ._-]anglaise?(?![a-z])|[.]anglais(?![a-z])", re.I)
RE_AILLEURS_PARLEES = {k: re.compile(rf"(?<![a-z])(?:{m})(?![a-z])|[\[(](?:{c})[\])]", re.I) for k, m, c in (
    ("es", "spanish|espa[nñ]ol|castellano", "es|esp|spa"), ("de", "german|deutsch", "de|ger|deu"), ("it", "italian|italiano|ita", "it"), ("pt", "pt-?br|brazilian|portugu[eê]s|portuguese", "pt|por"))}
RE_AUTRE = re.compile(r"(?<![a-z])(?:polish|rus|russian|chinese|chinois|japanese|japonais|jpn|korean|cor[ée]en|vietnamese|thai|indonesian|arabic|turkish|ukrainian|czech|hungarian)(?![a-z])|(?<![a-z])raws?(?![a-z])(?=.*[\u3040-\u30ff\u4e00-\u9fff])|^\s*[\[(]raws?[\])]|第\s*\d+(?:\s*[-~〜]\s*\d+)?\s*[巻話]", re.I)  # « 第01-25巻 » : des tomes en japonais
PARLEES = {"fr": "français", "en": "anglais", "es": "espagnol", "de": "allemand", "it": "italien", "pt": "portugais"}  # les langues que l'on peut choisir pour ses livres
CODES = {m: k for k, l in {"fr": "français french fr fre fra", "en": "anglais english en eng", "es": "espagnol spanish español es spa esp", "de": "allemand german deutsch de ger deu", "it": "italien italian italiano it ita",
                           "pt": "portugais portuguese português pt por pt-br"}.items() for m in l.split()}  # comme les écrivent les fiches


def code_langue(nom):
    """« French », « fre » ou « français » : fr. Rien quand cette langue n'est pas de celles que l'on choisit."""
    return CODES.get((nom or "").strip().lower()) or CODES.get((nom or "").strip().lower()[:2] if "-" in (nom or "") else "")


def dans(v, langue, repli=False):
    """Cette version est-elle dans cette langue ? Quand son nom n'en dit rien, c'est le site qui le dit."""
    if v["langue"] is None:
        return bool(v.get("fr")) if langue == "fr" else not v.get("fr") and not repli if langue == "en" else v.get("chez") == langue
    return v["langue"] == langue or langue == "fr" and v["langue"] == "multi"

RE_FORMAT = re.compile(r"(?<![a-z0-9])(epub|azw3|azw|mobi|fb2|pdf|cbz|cbr|cb7|m4b|m4a|mp3|flac|opus)(?![a-z0-9])", re.I)


RE_BIS = re.compile(r"\s*bis(?![a-z0-9])", re.I)


RE_TO = re.compile(r"(?<![A-Za-z])TO(?=\d{1,2}(?!\d))")  # « INTEGRALE.TO1 » : la lettre O tapée pour un zéro
RE_NUMEROTE = re.compile(r"^(.*?\w)\W+(?:n[°ºo]?\.?|nr\.?|#)\s*(\d{1,3})\s*$", re.I)


def numero_du_nom(s, noms):
    """« Kaiju No.8 » porte un numéro qui n'est pas un tome, et chacun l'écrit à sa façon : « Kaiju.N8.T14 », « Kaiju n°8 - Tome 3 »."""
    if not (vrai := RE_NUMEROTE.match(noms[0] or "")) if noms else True:
        return s
    for m in filter(None, map(RE_NUMEROTE.match, dict.fromkeys(n for n in noms if n))):
        debut = r"[\W_]+".join(map(re.escape, re.findall(r"\w+", m[1])))
        s = re.sub(rf"(?<![^\W_]){debut}[\W_]+(?:n[°ºo]?|nr|\#)?[\W_]*0*{m[2]}(?!\d)", lambda _: f"{vrai[1]} No {vrai[2]}", s, flags=re.I)
    return s


# « repos.Mise en congé » : deux paragraphes que la page d'origine séparait, et que rien ne sépare plus
RE_COLLE = re.compile(r"(?:(?<=[\da-zà-öø-ÿœ»”)])|(?<=[\da-zà-öø-ÿœ»”)] ))([.!?…]+(?:\s?[»”)])?)(?=[«“]|[A-ZÀ-ÖØ-ÞŒ][a-zà-öø-ÿœ'’ ])")


def decoller(s):
    return RE_COLLE.sub(r"\1 ", s or "")


def dos(s):
    """Le résumé d'un livre sans ses balises, un paragraphe par ligne."""
    s = html.unescape(re.sub(r"<br\s*/?>|</(?:p|div|li|h\d)>", "\n", (s or "")[:60000], flags=re.I))
    s = re.sub(r"[ \t\xa0]+", " ", decoller(re.sub(r"<[^<>]+>", "", s)))
    return re.sub(r"\n{3,}", "\n\n", re.sub(r" ?\n ?", "\n", s)).strip()


def debut(s, n):
    """Le début d'un texte, coupé entre deux mots."""
    if len(s or "") <= n:
        return s or ""
    t = s[:n].rsplit(None, 1)[0]
    return (t if len(t) > n - 40 else s[:n]).rstrip(" ,;:.…") + "…"


# « L_39_aube_de_Fondation » : l'apostrophe d'une page web (&#39;) dont il ne reste que le code. Ce n'est pas le tome 39.
RE_ENTITE = re.compile(r"(?<![^\W_])(l|d|j|m|s|qu|jusqu|lorsqu|puisqu|aujourd)_0?39_(?=[^\W\d_])|(?<=[^\W\d_])_821[67]_(?=[^\W\d_])", re.I)


def apostrophes(s):
    return RE_ENTITE.sub(lambda m: (m[1] or "") + "'", s or "")


_ROMAINS = {r: k for k, r in enumerate("I II III IV V VI VII VIII IX X XI XII XIII XIV XV XVI XVII XVIII XIX XX".split(), 1)}
RE_ROMAIN = re.compile(r"(?<![^\W_])((?i:tomes?|livres?|volumes?|vols?|parties?|books?|parts?)[\s._]+)([IVX]{1,5})(?:(\s*(?:à|a|au|et|-|–|&)\s*)([IVX]{1,5}))?(?![^\W_])")


def arabes(s):
    """« Tome IV » vaut « Tome 4 », « livres I à III » vaut « livres 1 à 3 »."""
    def un(m):
        a, b = _ROMAINS.get(m[2]), _ROMAINS.get(m[4])
        return m[0] if not a or m[4] and not b else f"{m[1]}{a}{m[3] or ''}{b or ''}"
    return RE_ROMAIN.sub(un, s or "")


RE_TOME_ECRIT = re.compile(r"^(.{2,}?)(?:[\s,:;.(\[–-]+(?:livre|tome|volume|vol\.?|partie|t\.?)\s*0*(\d{1,2})(?!\w)|(?:\s*[,:]\s+|\s+[–-]\s+)(\d{1,2}|(?-i:[IVX]{1,5}))\s*$)[\s,:;.)\]–-]*(.*)$", re.I)


@functools.lru_cache(4000)
def tome_ecrit(titre):
    """(nom, numéro, suite) d'un livre dont le titre porte le tome : « 1Q84 - Livre 2 Juillet-Septembre », « Le deuxième sexe, II ». None sinon."""
    if not (m := RE_TOME_ECRIT.match(arabes(titre))):
        return None
    n = int(m[2] or 0) or _ROMAINS.get(m[3]) or int(m[3] if (m[3] or "").isdigit() else 0)
    nom = m[1].strip(" ,:;.(-–")
    return (nom, n, m[4].strip()) if n and any(x not in VIDES for x in mots(nom)) else None


def nettoyer(s):
    s = re.sub(r"(?<=\d)\.(?=5\b)", "§", RE_TO.sub("T0", arabes(apostrophes(s))))
    s = re.sub(r"[_.+\[\](){}|,;!?\"«»]+", " ", s).replace("§", ".")
    return re.sub(r"\s+", " ", s).strip()


def nombre(v):
    f = float(v)
    return int(f) if f == int(f) else f


RE_PLUSIEURS = re.compile(r"(?<![\da-z.])0*\d{1,3}\s*(?:à|a|to)\s*0*\d{1,3}(?![\d.])", re.I)


def _tome(m):
    """« T13 bis » n'est pas le tome 13 : c'est un autre album, rangé juste après."""
    n = nombre(m[1])
    return n + 0.5 if n == int(n) and RE_BIS.match(m.string, m.end()) else n


# « 2. La Station Geumho (Chp16-26) » : le deuxième tome d'un webtoon, pas le chapitre 16
RE_TOME_CHAPITRES = re.compile(rf"\s*0*(\d{{1,3}})\s*[.)–-](?=\D)\s*+(.*?)(?:(?<!\s)\s++)?(?:[\[(]\s*+)?{_C}[\s.]*+0*\d{{1,4}}{_SEP}(?:{_C}[\s.]*+)?0*\d{{1,4}}(?!\d)", re.I)


def titre_du_fichier(nom):
    """Ce que le nom du fichier dit après le numéro : « XIII T13 bis L'enquête Deuxième partie » donne « L'enquête, deuxième partie »."""
    if m := RE_TOME_CHAPITRES.match(nom):
        return re.sub(r"\s+", " ", m[2]).strip(" -–'")
    s = nettoyer(re.sub(r"\.[a-z0-9]{2,4}$", "", nom, flags=re.I))
    if not (m := RE_TOME.search(s)):
        return ""
    k = b.end() if (b := RE_BIS.match(s, m.end())) else m.end()
    s = RE_COUPE.sub(" ", RE_FORMAT.sub(" ", RE_ANNEE.sub(" ", s[k:])))
    s = re.sub(r"\s+", " ", s).strip(" -–'")
    s = re.sub(r"(?<!\s)\s++(?:[-–]\s*+)?((?:premi[èe]re|deuxi[èe]me|seconde|troisi[èe]me) partie)$", lambda x: ", " + x[1].lower(), s, flags=re.I)
    return s if len(mots(s)) > 1 or len(s) > 5 else ""


# « Cycle de Fondation, pack de 7 ebooks » : toute la série, sans un seul numéro de tome
RE_LOT = re.compile(r"(?<![a-z])(?:pack|cycle|saga|trilogie|t[ée]tralogie|quadrilogie|pentalogie|hexalogie|heptalogie)(?![a-z])|(?<![a-z])lot (?:de )?\d|(?<![\w.])(?:[2-9]|[1-9]\d) (?:e-?books?|livres|romans|tomes|volumes|albums)(?![a-z])", re.I)


RE_DEBIT = re.compile(r"\b(?:(mp3|m4b|m4a|aac|ogg|opus|flac)\s*(?:à|a|@|[-–:])?\s*)?\d{2,3}\s*k(?:b|bits?|bps|o)?(?:\s*/\s*s|ps)?(?![a-z0-9])", re.I)  # « [MP3 à 192 kb/s] », « [mp3-64K] » : pas les tomes 3 à 192


RE_COMBIEN = re.compile(r"(?<![\w.°])(?<!\bno )(?<!\bn )0*(\d{1,3})\s*(?:tomes|volumes|vols|albums)(?![a-z0-9])", re.I)
RE_COMBIEN_ET = re.compile(r"(?<!\w)(\d{1,3})\s*(tomes|volumes|vols|albums)\s*[+&]\s*(?=\d)", re.I)  # « 7 Tomes + 3 nouvelles » n'est pas le tome 3


def _chapitres_dits(nom):
    """Le même nom, où les chapitres qui ne se disent pas sont annoncés. En français, trois chiffres peuvent être un tome : « One Piece 105 »."""
    return nom if RE_FR.search(nom) else RE_NUS.sub(r"\1ch \2", nom)


def lire_version(titre):
    """Ce que dit le nom d'une version : tomes, chapitres, langue, formats, année."""
    titre = _chapitres_dits(titre or "")
    s = nettoyer(RE_COMBIEN_ET.sub(r"\1 \2 plus ", RE_DEBIT.sub(lambda m: f" {m[1] or ''} ", titre or "")))
    r = {"tomes": None, "chapitres": None, "integrale": bool(re.search(r"int[eé]gral|complet|collection", s, re.I)),
         "langue": None, "formats": [], "annee": None}
    if m := RE_ANNEE.search(s):
        r["annee"] = int(m[1])
    if m := RE_CHAP_PLAGE.search(s):
        r["chapitres"] = [int(m[1]), int(m[2])]
    elif m := RE_CHAP.search(s):
        r["chapitres"] = [nombre(m[1])] * 2
    if m := RE_PLAGE.search(s) or RE_PLAGE_COLLEE.search(s):
        a, b = int(m[1]), int(m[2])
        r["tomes"] = [a, b] if a < b else [a, a]
    elif m := RE_TOME.search(s):
        r["tomes"] = [_tome(m)] * 2
    elif not r["chapitres"] and (m := RE_PLAGE_NUE.search(s)) and int(m[1]) < int(m[2]):
        r["tomes"] = [int(m[1]), int(m[2])]
    elif not r["chapitres"] and (m := RE_COMBIEN.search(s)) and int(m[1]) > 1:  # « Harry Potter, 7 tomes »
        r["tomes"] = [1, int(m[1])]
    if RE_FR.search(s):
        r["langue"] = "fr"
    elif RE_MULTI.search(s):
        r["langue"] = "multi"
    elif k := next((k for k, m in RE_AILLEURS_PARLEES.items() if m.search(s) or m.search(titre or "")), None):
        r["langue"] = k
    elif RE_AUTRE.search(s) or RE_AUTRE.search(titre or ""):
        r["langue"] = "autre"
    elif RE_EN.search(s) or RE_EN.search(titre or ""):
        r["langue"] = "en"
    r["formats"] = list(dict.fromkeys(f.lower() for f in RE_FORMAT.findall(s)))
    return r


FORMATS = {"dessin": ["cbz", "cbr", "epub", "pdf"], "livre": ["epub", "azw3", "mobi", "pdf"], "audio": ["m4b", "mp3"]}
RE_COUPE = re.compile(r"(?<![a-z])(int[ée]grale?|french|truefrench|vff|ebook|epub|pdf|cbz|cbr|fr|fre|s[ée]rie compl[èe]te|m4b|mp3)(?![a-z])", re.I)


FORMES = {"cbz": "images", "cbr": "images", "cb7": "images", "zip": "images", "rar": "images", "7z": "images", "azw": "mobi", "azw3": "mobi"}
RE_A_PART = re.compile(r"\b(?:partie|part|bonus|annexes?|guide|artbook|art book|livret|cahier|carte|extraits?|special|speciale|collector|couleurs?|color|noir et blanc|n b|hors serie|coffret)\b")


def en_trop(l, ordre):
    """`l` : (clé, nom, numéro) des fichiers d'un même lot. Rend les clés de ceux qui répètent un tome dans un format moins bon : « Fondation 1.epub » et « Asimov, T1.pdf » sont le même livre.
    Deux fichiers du même format ne sont jamais pris l'un pour l'autre : une suite, une édition spéciale, on ne sait pas."""
    par, r = {}, set()
    for cle, nom, n in l:
        if n is not None and not RE_A_PART.search(norm(nom.rsplit("/", 1)[-1].rsplit(".", 1)[0])):
            e = nom.rsplit(".", 1)[-1].lower()
            par.setdefault((n, est_chapitre(nom.rsplit("/", 1)[-1])), {}).setdefault(FORMES.get(e, e), []).append((cle, e))
    rang = lambda g: min((ordre.index(e) if e in ordre else 99) for _, e in g)
    for g in par.values():
        mieux = min(g, key=lambda k: rang(g[k]))
        r |= {cle for k, x in g.items() if k != mieux and len(x) <= len(g[mieux]) for cle, _ in x}
    return r


def nom_probable(titre):
    """Le nom de l'œuvre, sans tome, année, langue ni format : « Dr.Walker.T05.Le.Secret.FR.[EPUB] » donne « Dr Walker »."""
    s = nettoyer(re.sub(r"^\s*(\[[^\]]*\]\s*)+", "", titre or ""))
    fins = [m.start() for r in (RE_PLAGE, RE_PLAGE_COLLEE, RE_TOME, RE_CHAP, RE_ANNEE, RE_COUPE) if (m := r.search(s)) and m.start() > 1]
    return re.sub(r"\s+", " ", s[:min(fins, default=len(s))]).strip(" -–")


RE_ROMAN_TIRE = re.compile(r"(?<![a-z])(?:romans?|(?:light ?)?novels?|ln)\s+(?:t|tomes?|vol(?:umes?)?|v)\s*\d", re.I)


def numero_fichier(nom, serie="", genre="manga"):
    """Numéro de tome (ou de chapitre) d'après un nom de fichier ou de dossier."""
    if m := RE_TOME_CHAPITRES.match(nom):
        return int(m[1])
    nom = numero_du_nom(apostrophes(nom), [serie])
    s = nettoyer(re.sub(r"\.[a-z0-9]{2,4}$", "", nom, flags=re.I))
    if genre in DESSINES and RE_ROMAN_TIRE.search(s):
        return None  # « Berserk - Roman T01 », au milieu des hors-séries : ce n'est pas le tome 1 du manga
    if m := RE_TOME.search(s):
        return _tome(m)
    if m := RE_CHAP.search(s):
        return nombre(m[1])
    if RE_PLUSIEURS.search(s):
        return None  # « 01 à 04 » : plusieurs tomes dans un seul fichier
    if m := re.search(r"(?<![\d.])0*(\d{1,3}\.5)(?![\d.])", nom):
        return float(m[1])
    s2 = norm(s)
    if serie:
        s2 = re.sub(rf"\b{re.escape(re.sub(r'^(?:the|le|la|les|l) ', '', norm(serie)))}\b", " ", s2)
    s2 = RE_ANNEE.sub(" ", s2)
    s2 = re.sub(r"\b\d{3,4}p\b|\b\d{4,}\b", " ", s2)
    sigle = "".join(m[0] for m in norm(serie).split())
    n = re.findall(r"(?<![a-z0-9])0*(\d{1,3})(?![a-z0-9])", s2) or re.findall(rf"(?<![a-z0-9])(?:fr|vf|en|vo{'|' + re.escape(sigle) if len(sigle) > 1 else ''})0*(\d{{1,3}})(?![a-z0-9])", s2)  # « FR01 », ou « HP1 » pour Harry Potter
    return int(n[0]) if n else None


def est_ce_livre(o, nom, assez=0.99):
    """Dans un lot, ce fichier est-il le livre seul que l'on cherche ? « 1Q84 Livre 2.epub » l'est pour « 1Q84 - Livre 2 Juillet-Septembre »."""
    nom = re.sub(r"\.[a-z0-9]{2,4}$", "", nom.split("/")[-1], flags=re.I)
    if not (e := tome_ecrit(o["titre"])):
        return couverture(o["titre"], nom) >= assez
    n = numero_fichier(nom, e[0], "livre") if couverture(e[0], nom) >= assez else None
    return n == e[1] if n is not None else bool(parlants(e[2])) and couverture(e[2], nom) >= assez


def est_chapitre(nom):
    if RE_TOME_CHAPITRES.match(nom):
        return False
    s = nettoyer(_chapitres_dits(nom))
    return bool(RE_CHAP.search(s)) and not RE_TOME.search(s)


def _lettre(suite, auteurs):
    """« Gantz.G », « Gantz E T04 » : une lettre seule collée au nom annonce une autre série. Pas « l'intégrale », ni un tome II ou V, ni l'initiale de l'auteur."""
    return bool(suite) and suite[0] in set("befghkmopqruwyz") - {m[0] for a in auteurs or [] for m in mots(a, True)} and not (len(suite) > 1 and len(suite[1]) == 1)


def _autre_oeuvre(ref, titre, connus, auteurs):
    """Un mot étranger collé au titre annonce une autre œuvre : « Kingdom Hearts », « La femme de ménage se marie »."""
    t, r = norm(titre).split(), mots(ref)
    if not r:
        return False
    proches = [m for a in auteurs for m in mots(a, True)]
    proches += ["".join(m for m in mots(a, True) if len(m) == 1) for a in auteurs]  # « J.K. » écrit « JK »

    def etranger(m):
        return not (m in connus or len(m) < 2 or re.fullmatch(r"(?:[a-z]{0,2}|chp|chap|tome|tomes|vol|eps?)\d+[a-z]?", m) or difflib.get_close_matches(m, proches, 1, 0.8))
    seul_ok = False
    for i in range(len(t)):
        j, k = i, 0
        while j < len(t) and k < len(r) and (t[j] == r[k] or k and t[j] in VIDES):
            k += t[j] == r[k]
            j += 1
        if k < len(r):
            continue
        avant = next((m for m in reversed(t[:i]) if m not in VIDES), None)
        apres = next((m for m in t[j:] if m not in VIDES and m not in r), None)  # « … Shadow Side Story » : un mot du titre répété ne cache pas la suite
        # Après un numéro de tome, ce qui suit est le titre du tome, pas celui d'une autre œuvre.
        if not (avant and etranger(avant)) and not (apres and etranger(apres)) and not _lettre(t[j:], auteurs):
            seul_ok = True
        elif seul_ok is False:
            seul_ok = None
    return seul_ok is None


# ---------- le même titre, écrit autrement ----------
# Ces mots changent le découpage d'une série : dix-huit tomes au lieu de trente-sept. Pour un livre seul, c'est le même livre.
RE_SIGNE = re.compile(r"\s[-–]\s([A-ZÀ-Ý][\w'’.-]+(?:\s[A-ZÀ-Ý][\w'’.-]+){1,3})\s*(?:[\[(].*)?$")  # « … - Prénom Nom [epub] »
EDITIONS = {"perfect": "Perfect Edition", "deluxe": "Deluxe", "luxe": "Édition de luxe", "kanzenban": "Kanzenban", "ultimate": "Ultimate", "prestige": "Prestige", "double": "Édition double", "omnibus": "Omnibus",
            "star": "Star Edition", "collector": "Édition collector", "colossale": "Édition colossale", "master": "Master Edition", "triple": "Édition triple", "integral": "Intégrale"}
_COUPE = "perfect|deluxe|ultimate|double|star|colossale|master|triple"
RE_COUPE_DITE = re.compile(rf"\b(?:({_COUPE}) edition|edition (?:de )?({_COUPE}|luxe)|(kanzenban|omnibus))\b")


def edition_dite(titre, noms=()):
    """« Hellsing T04 Perfect Edition » : une édition au découpage différent, annoncée n'importe où dans le nom, et que l'on n'a pas demandée."""
    m = RE_COUPE_DITE.search(norm(titre))
    e = m and next(x for x in m.groups() if x)
    return e if e and not any(e in norm(n).split() for n in noms if n) else None


HABILLAGE = set("collector deluxe luxe prestige illustree illustre annotee augmentee revue corrigee speciale limitee anniversaire grand format broche relie enrichie definitive texte inedit".split()) | set(EDITIONS)
DEBUTS = set("comment pourquoi ou essai enquete manuel guide recit memoires histoire quand".split())  # par quoi commence un sous-titre
ELIDES = {"l", "d", "j", "c", "s", "n", "m", "t", "qu"}


@functools.lru_cache(20000)
def _son(m):
    """« Kamuy » et « Kamui », « Ootomo » et « Otomo », « Endou » et « Endo » : le japonais s'écrit de plusieurs façons."""
    m = re.sub(r"ou|oo|oh(?=[^aeiouy]|$)", "o", m).replace("uu", "u")
    return re.sub(r"y$", "i", m)


def courant(nom):
    """« Ootomo », comme l'écrit le catalogue, se cherche « Otomo »."""
    return _son(norm(nom))


@functools.lru_cache(20000)
def _nombre_a_part(m):
    return re.sub(r"(?:s|x)$", "", m) if len(m) > 3 else m


def ecart(a, b):
    """0 : le même mot. 1 : au pluriel, ou avec une lettre de travers. None : un autre mot."""
    if a == b:
        return 0
    if min(len(a), len(b)) < 4 or re.search(r"\d", a + b):
        return None
    if _son(a) == _son(b):
        return 0 if min(len(a), len(b)) > 4 else 1  # « Domu » et « Doumu » : si l'auteur le confirme
    if _nombre_a_part(a) == _nombre_a_part(b):
        return 1
    return 1 if min(len(a), len(b)) > 5 and a[0] == b[0] and abs(len(a) - len(b)) < 3 and difflib.SequenceMatcher(None, a, b).ratio() >= 0.86 else None


def _fenetre(t, i, r, colles):
    """Le nom `r` commence-t-il au mot `i` ? Rend (fin, écarts), même quand des mots sont collés (« Spiderman », « LAutre ») ou séparés (« Dan Da Dan »)."""
    j, k, e, justes = i, 0, 0, 0
    while k < len(r):
        if j >= len(t):
            return None
        if (x := ecart(t[j], r[k])) == 0 or t[j] in colles.get(k, ()):
            j, k, justes = j + 1, k + 1, justes + 1
            continue
        for n in (2, 3):
            if k + n <= len(r) and t[j] == "".join(r[k:k + n]):
                j, k, justes = j + 1, k + n, justes + n
                break
            if len(r[k]) > 4 and j + n <= len(t) and "".join(t[j:j + n]) == r[k]:
                j, k, justes = j + n, k + 1, justes + 1
                break
        else:
            if x == 1:
                j, k, e = j + 1, k + 1, e + 1
            elif k and t[j] in VIDES:
                j += 1
            else:
                return None
    return j, e, justes


@functools.lru_cache(4000)
def _nom_pret(nom):
    """(mots utiles, {rang: formes collées}) : « L'Autre moi » donne ([autre, moi], {0: {lautre}})."""
    tous, r, colles = norm(nom).split(), mots(nom), {}
    if r != tous:
        k = 0
        for x, m in enumerate(tous):
            if k < len(r) and m == r[k]:
                if x and tous[x - 1] in ELIDES:
                    colles[k] = {tous[x - 1] + m}
                if x + 1 < len(tous) and tous[x + 1] == "s":
                    colles.setdefault(k, set()).add(m + "s")  # « Ender's » écrit « Enders »
                k += 1
    return r, colles


def _vrai_nom(n):
    r = mots(n)
    return len(r) > 1 or bool(r) and len(r[0]) > 4


def titre_court(t):
    """Le titre sans son sous-titre : « L'Avenir en commun. Le programme de la France insoumise… » donne « L'Avenir en commun »."""
    t = re.split(r"\s+[-–:(]\s*|\s*:\s+", t or "")[0]
    c = re.split(r"(?<=[a-zà-ÿ]{3})\.\s+(?=[A-ZÀ-Ý])", t)[0]
    return c if len(mots(c)) > 1 else t


def aligner(titre, noms, auteur=False, serie=True):
    """Réécrit le titre d'une version avec les mots exacts du premier nom, partout où l'un des noms y figure à une variante près.

    « Golden Kamuy (Golden Kamui) | T01 » devient « golden kamui t01 », « LAutre.Moi.Franck.Thilliez » devient « l autre moi franck thilliez »."""
    t, ref = norm(titre).split(), norm(noms[0]).split()
    if not ref:
        return " ".join(t)
    vus, marque = set(), "\0"
    for n in sorted(dict.fromkeys(n for n in noms if n), key=lambda n: (-len(mots(n)), n != noms[0])):
        r, colles = _nom_pret(n)
        if not r or tuple(r) in vus or n != noms[0] and not _vrai_nom(n):
            continue
        vus.add(tuple(r))
        i = 0
        while i < len(t):
            f = _fenetre(t, i, r, colles) if t[i] != marque else None
            if f and f[1]:  # une lettre de travers ne passe que si le reste du titre, ou l'auteur, confirme
                sur = auteur or serie and f[2] and any(len(m) > 5 for m in r) and f[1] <= max(1, len(r) // 3)
                f = f if sur and f[1] <= max(1, len(r) // 2) else None
            if f:
                while i and t[i - 1] in VIDES and t[i - 1] in norm(n).split():
                    i -= 1  # l'article du nom part avec lui
                t[i:f[0]] = [marque]
            i += 1
    r = []
    for m in t:
        if m != marque or not r or r[-1] != marque:  # le nom français puis le nom japonais : un seul nom
            r.append(m)
    return " ".join(x for m in r for x in (ref if m == marque else [m]))


def _derriere(ref, titre):
    """Les mots utiles qui suivent le nom, jusqu'au premier mot technique, chiffre ou bout de ligne."""
    t, r = norm(titre).split(), mots(ref)
    for i in range(len(t)):
        if f := _fenetre(t, i, r, {}):
            if any(m not in VIDES and m not in TECHNIQUES for m in t[:i]):
                return None
            return t[f[0]:]
    return None


def groupe(genre):
    """Les trois familles de réglages : les formats d'un manga ne sont pas ceux d'un roman."""
    return "audio" if genre == "audio" else "dessin" if genre in DESSINES else "livre"


def rang_format(formats, ordre):
    """La place du meilleur de ces formats dans l'ordre voulu : 0 pour le préféré, None si aucun n'y est."""
    return min((ordre.index(f) for f in (JUMEAUX.get(x, x) for x in formats) if f in ordre), default=None)


def _forme(x):
    x = JUMEAUX.get(x, x)
    return "son" if x in EXT_AUDIO else FORMES.get(x, x)


def prefere(formats, ordre):
    """Ce fichier est-il de la sorte préférée ? Un CBR se lit comme un CBZ, un MP3 comme un M4B, et ce que le nom ne dit pas ne lui est pas reproché."""
    return not formats or not ordre or _forme(ordre[0]) in map(_forme, formats)


def contient(titre, mots_voulus):
    """Lesquels de ces mots, séparés par des virgules, sont dans le titre."""
    t = f" {norm(titre)} "
    return [m.strip() for m in (mots_voulus or "").split(",") if norm(m) and f" {norm(m)} " in t]


RE_AILLEURS = re.compile("[ığşĞŞİłńśźżřěůőűțș]")  # trois de ces lettres dans un titre : il n'est pas en français
VEDETTES = {}  # nom -> à quel point c'est un auteur : seul sur ses couvertures, ou nommé dans les résumés (fonds.vedettes)


def nommes(auteurs, texte):
    """Ceux que le résumé nomme, sauf « traduit de l'anglais par … »."""
    t = " " + norm(re.sub(r"tradui\w{0,12}+[^.\n]{0,60}?\bpar\b[^.\n]{0,80}", " ", texte or "", flags=re.I)) + " "
    return [a for a in auteurs if (m := norm(a).split()) and len(m[-1]) > 2 and f" {m[-1]} " in t]


def ordonner(auteurs, texte):
    """Apple range les auteurs par ordre alphabétique, traducteur compris : « François Lasquin, Stephen King ». Celui qui a écrit le livre passe devant."""
    if len(auteurs) < 2:
        return auteurs
    devant = nommes(auteurs, texte)
    if not devant and not VEDETTES.get(norm(auteurs[0])):
        m = max(auteurs, key=lambda a: VEDETTES.get(norm(a), 0))
        devant = [m] if VEDETTES.get(norm(m), 0) >= 0.3 else []
    return devant + [a for a in auteurs if a not in devant]


def _numero_colle(serie, titre):
    """« [Nebular Recueil-01] La base de Triton (Episodes ndeg 1 - 5) » : le numéro qui suit le nom de la série est celui du tome. Pas « One Piece 1-98 », qui est une plage."""
    m = re.search(rf"\b{re.escape(cle_serie(serie))}\s+0*(\d{{1,3}})\b(?!\s+(?:a\s+|to\s+|et\s+)?\d)", sans_et(norm(titre))) if mots(serie) else None
    return int(m[1]) if m else None


def genre_de(voulu):
    return voulu.get("genre") or "livre"


RE_FANZINE = re.compile(r"\s*\(C\d{2,3}\)")
RE_REVUE = re.compile(r"\b(?:magazine|fanzine|mensuel|hebdo)\b")  # « Player.One.magazine » : un journal, pas la série du même nom


RE_A_COTE = re.compile(r"^(.*?\w)\W*\s(?:side|another|gaiden)[ -]story\s*[:–-]\s*(.*\w.*)$", re.I)  # « Goblin Slayer Side Story: Year One » circule sous « Goblin Slayer Year One »


def noms_surs(voulu):
    """Les noms sous lesquels une version peut circuler, le sien d'abord. Un nom plus long que le sien n'est gardé que s'il est officiel : « Gantz/Osaka » n'est pas « Gantz »."""
    ref = voulu.get("serie") or voulu.get("titre") or ""
    if not voulu.get("serie"):
        return [ref, titre_court(ref), *(voulu.get("alias") or [])]
    a, r = [*{norm(n): n for n in reversed(voulu.get("alias") or []) if n}.values()][::-1], set(mots(ref))
    a = [*dict.fromkeys(f"{m[1]} {m[2]}" for n in [ref, *a] if (m := RE_A_COTE.match(n))), *a]
    seuls = [set(mots(n)) for n in a if not set(mots(n)) >= r]
    bouts = set(mots(ref)[1:])  # « BEAST » pour « Bungo Stray Dogs BEAST » : ce mot seul peut être le nom de n'importe quoi
    return [ref, *(n for k, n in enumerate(a) if (not (e := set(mots(n))) > r or k < 2 or any(e - r <= x for x in seuls)) and not (len(e) == 1 and e <= bouts))]


def _auteur_vu(auteurs, titre, nom=""):
    """`nom` : celui de l'œuvre. « ONE » ne se reconnaît pas dans « One-Punch Man »."""
    siens = norm(nom).split()
    t = [m for m in norm(titre).split() if m not in siens]
    return any(m and any(x == m or len(m) > 3 and len(x) > 3 and _son(x) == _son(m) for x in t) for m in ((mots(a)[-1:] or [""])[0] for a in auteurs or []))


def sans_auteur(l):
    return not any(norm(a) not in ("anonyme", "anonymous", "collectif", "inconnu", "divers", "") for a in l or [])


RE_PERSONNE = re.compile(r"^(?:anonymes?|anonymous|collectifs?|divers|various(?: artists| authors)?|inconnu|unknown|auteurs? divers|)$")


@functools.lru_cache(20000)
def _plume(a):
    """Un nom, à la façon dont tous les catalogues finissent par l'écrire : « Ryouji » et « Ryoji », « Chu-Gong » et « Chugong », « Sou Yayoi » et « Yayoisō », « Teku Rin » et « Rinteku »."""
    a = norm(a)
    if RE_PERSONNE.match(a):
        return frozenset()
    l = [re.sub(r"(.)\1", r"\1", re.sub(r"ou|oh(?![aeiou])", "o", m)) for m in (*a.split(), a.replace(" ", "")) if len(m) > 2]
    return frozenset([*l, *(["=" + "".join(sorted(l[-1]))] if l and len(l[-1]) > 6 else [])])  # les mêmes lettres, quel que soit leur ordre


RE_SANS_NOM = re.compile(r"\W*(?:anonymes?|anonymous|collectifs?|(?:auteurs?|artistes?) (?:divers|inconnus?|anonymes?|multiples?)|divers|inconnus?|unknown(?: author)?|various(?: authors)?)\W*", re.I)


def signataires(auteurs):
    """Les vraies personnes. « Anonyme » et « Collectif » ne signent rien : aucun site n'écrit « Gilgamesh Anonyme »."""
    return [a for a in auteurs or [] if a and not RE_SANS_NOM.fullmatch(a)]


def plumes(l):
    return set().union(*map(_plume, l or ()))


def memes_plumes(a, b):
    """Quelqu'un signe-t-il des deux côtés ? Vrai aussi quand on ne sait pas : sans auteur connu, le nom de la série décide seul."""
    x, y = plumes(a), plumes(b)
    return not x or not y or bool(x & y)


SUITES = {"de", "du", "des", "d", "et", "en", "au", "aux", "a", "dans", "pour", "sur", "sous", "par", "chez", "avec", "sans", "of", "and", "for", "in", "to"}


def _ou_est(noms, brut):
    """Où l'un de ces titres se lit en entier : (les mots avant, les mots après), tels qu'ils sont écrits. None s'il n'y est pas."""
    l = re.findall(r"[^\W_]+", re.sub(r"(?<=[\])\w])-[A-Za-z0-9]{2,15}$", "", re.sub(r"\.(?:epub|pdf|mobi|azw3|cbz|cbr)$", "", brut.strip(), flags=re.I)))
    t = [norm(m) for m in l]
    for n in noms:
        r = mots(n)
        for i in range(len(t)) if len(parlants(n)) > 1 else ():
            if f := _fenetre(t, i, r, {}):
                while i and t[i - 1] in VIDES:  # « La psychologie » : l'article part avec le titre
                    i -= 1
                return l[:i], l[f[0]:]
    return None


COURANTS = {"livre", "livres", "roman", "romans", "aventure", "aventures", "couleur", "color", "noir", "blanc", "nouvelle", "nouvelles", "complet", "complete", "version", "web", "fini", "poche", "audio", "one", "shot", "en", "cours"}


# des mots que l'on rencontre à chaque ligne, et dans une seule de ces langues
FREQUENTS = {"fr": "les est une dans que qui pas pour avec elle ce cette mais nous vous était sont ses leur être fait comme plus au aux du", "en": "the and of to was that his with for you had not is be but she they have this from were which there",
             "es": "el los las una por con para como pero su del al y más muy está fue sus ha cuando sin sobre también", "it": "il che di non per una sono con gli della ma anche era nel alla del dei delle questo più suo aveva",
             "de": "der die und das nicht ist ein ich zu den mit sie auf dem war eine sich von auch wie aber noch nur", "pt": "não uma os as para com mais como mas foi ele dos seu do da em na no ao pela isso você muito"}
FREQUENTS = {k: {norm(m) for m in v.split()} for k, v in FREQUENTS.items()}


def langue_de(texte):
    """La langue dans laquelle ce texte est écrit, ou None quand il est trop court ou illisible."""
    l = norm(texte).split()
    if len(l) < 300:
        return None
    n = {k: sum(m in v and not any(m in w for x, w in FREQUENTS.items() if x != k) for m in l) / len(l) for k, v in FREQUENTS.items()}
    a, b = sorted(n, key=n.get, reverse=True)[:2]
    return a if n[a] > 0.07 and n[a] > 2 * n[b] else None


def _nets(l, titre=False):
    """Jusqu'au premier mot technique ou à la première année. Dans un titre, « noir » ou « roman » sont des mots comme les autres."""
    r = []
    for m in l:
        if re.search(r"\d{3}" if titre else r"\d", m) or norm(m) in TECHNIQUES - (COURANTS if titre else set()):
            break
        r.append(m)
    return r


def _bien_ecrit(l, nom=False):
    """Des mots pris dans un nom de fichier, remis en forme : « La.Psychologie.De.L.Argent » devient « La psychologie de l'argent »."""
    t = " ".join(l)
    if nom:
        t = t.title() if t.islower() or t.isupper() else t
    else:
        t = t[:1].upper() + t[1:].lower() if sum(m[:1].isupper() for m in l) > len(l) / 2 else t[:1].upper() + t[1:]
    return re.sub(r"\b([ldjcnsmt]|qu) (?=[aeiouyhàâéèêëîïôùûœ])", r"\1'", t, flags=re.I)


def autre_livre(voulu, brut, dit):
    """Le livre qu'annonce ce nom de fichier, quand ce n'est pas celui que l'on cherchait : (titre, auteurs)."""
    ref, siens = voulu.get("titre") or "", {m for a in voulu.get("auteurs") or [] for m in norm(a).split()}
    if dit == "autre auteur":
        avant, apres = _ou_est([ref, titre_court(ref)], brut) or ([], [])
        apres = _nets(apres)
        qui = avant if 1 < len(avant) < 4 else apres if len(apres) < 4 else apres[-2:]
        return ref, [_bien_ecrit(qui, True)] if qui else []
    l = re.findall(r"[^\W_]+", re.sub(r"(?<=[\])\w])-[A-Za-z0-9]{2,15}$", "", brut.strip()))
    vus = {k for k, m in enumerate(l) if len(m) > 2 and norm(m) in siens}
    vus |= {k for k, m in enumerate(l) if norm(m) in siens and {k - 1, k + 1} & vus}
    l = _nets(l[next((k for k in range(len(l)) if k not in vus), 0):] if vus and min(vus) < 2 else l[:min(vus)] if vus else l, True)
    return _bien_ecrit(l) or ref, voulu.get("auteurs") or []


def _a_verifier(voulu, titre, v, auteur_vu, brut=""):
    """Une version écartée qui pourrait quand même être la bonne : {"sorte", "dit"}. Tomarr ne la prend jamais seul, il la propose."""
    ref = voulu.get("serie") or voulu.get("titre") or ""
    if voulu.get("serie"):
        suite = [m for m in _jusqu_au_numero(_derriere(ref, titre) or []) if m not in VIDES and m not in TECHNIQUES]
        if suite and all(m in EDITIONS for m in suite):
            return {"sorte": "edition", "dit": EDITIONS[suite[0]]}
        return None
    f = set(v["formats"])
    if voulu.get("genre") != "audio" and f and f <= set(EXT_AUDIO):
        return None
    if not auteur_vu and plumes(voulu.get("auteurs")):
        return None  # « La psychologie de l'argent » de Morgan Housel n'est pas celle de Georg Simmel : rien à demander
    if not auteur_vu:  # le même titre, mot pour mot, sous un autre nom : « La psychologie de l'argent » de Simmel, ou de Housel ?
        ou = _ou_est([ref, *([titre_court(ref)] if len(parlants(titre_court(ref))) > 2 else [])], brut or titre) if f and voulu.get("genre") == "livre" else None
        if not ou or len(ou[0]) == 1 or len(ou[0]) > 3 or any(re.search(r"\d", m) for m in ou[0]) or ou[1] and norm(ou[1][0]) in SUITES or not _nets(ou[1]) and not ou[0]:
            return None  # un mot devant, ou « … du participe passé » derrière : ce n'est pas le même titre
        return {"sorte": "titre", "dit": "autre auteur"}
    propres = {m for a in voulu.get("auteurs") or [] for m in mots(a, True)}
    t = _jusqu_au_numero([m for m in norm(titre).split() if m not in propres])
    u, r = [m for m in t if m not in VIDES], mots(ref)
    if 1 < len(u) < len(r) and all(ecart(a, b) == 0 for a, b in zip(u, r)):
        return {"sorte": "titre", "dit": "titre plus court"}
    if (suite := _derriere(ref, titre)) and not any(couverture(f, titre) == 1 for f in voulu.get("freres") or []):
        return {"sorte": "titre", "dit": "titre plus long"} if _jusqu_au_numero(suite) else None
    communs = [m for m in parlants(ref) if m in norm(titre).split()]
    if len(communs) > 1 and len(communs) >= 0.6 * len(parlants(ref)):  # « 4 heures pour un corps d'enfer » de l'auteur de « 4 heures pour hacker son corps »
        return {"sorte": "titre", "dit": "titre voisin"}
    return None


def parlants(s):
    """Les mots d'un titre qui le font reconnaître : ni article, ni lettre seule. « A à L » n'en a aucun."""
    return [m for m in mots(s) if len(m) > 2 and m not in VIDES and m not in TECHNIQUES]


RE_MORCEAUX = re.compile(r"[\[\](){}|,;:«»\"]+|\s[-–—]++\s?|(?<![-–—])[-–—]++\s")
RE_BORD = re.compile(r"\d+|(?:t|v|vol|tome|n)\d*|tomes|volumes?|livre|no|part|partie")


def _morceaux(nom, serie, auteurs):
    """Les morceaux d'un nom de fichier qui peuvent être un titre : [(ses mots, ceux qui le distinguent dans la série, porte-t-il un numéro)]."""
    plumes, siens, r = {m for a in auteurs or [] for m in norm(a).split()}, {_son(m) for m in norm(serie).split()} | {"cycle", "saga", "serie", "trilogie"}, []
    for x in RE_MORCEAUX.split(re.sub(r"_|\.(?!\d)|(?<!\d)\.", " ", apostrophes(nom))):
        tout = l = norm(x).split()
        while l and (RE_BORD.fullmatch(l[0]) or l[0] in plumes):
            l = l[1:]
        while l and (RE_BORD.fullmatch(l[-1]) or l[-1] in TECHNIQUES or l[-1] in plumes or l[-1] == "ocr"):
            l = l[:-1]
        if l and (len(l) > 1 or l[0] not in VIDES):
            r.append(([_son(m) for m in l], [_son(m) for m in l if _son(m) not in siens and m not in VIDES and m not in plumes and not RE_BORD.fullmatch(m)], any(m[-1].isdigit() for m in tout)))
    return r


def titres_propres(tomes, serie, auteurs):
    """{numéro: (les mots du titre, ceux qui le distinguent)} des tomes qui ont un vrai titre, à eux seuls."""
    r = {}
    for t in tomes or []:
        if t.get("numero") is not None and (l := _morceaux(" ".join(re.split(r"\s*:\s*|\s+-\s+", t.get("titre") or "")), serie, auteurs)):
            r[t["numero"]] = l[0][:2]
    vus = [tuple(a) for a, _ in r.values()]
    return {n: x for n, x in r.items() if vus.count(tuple(x[0])) == 1}


def tome_nomme(nom, tomes, serie, auteurs=(), titres=None):
    """Le tome dont ce fichier porte le titre, ou None. « [Fondation-4] Fondation et Empire » nomme le tome 2, quoi qu'en dise son numéro."""
    titres = titres_propres(tomes, serie, auteurs) if titres is None else titres
    m = _morceaux(nom, serie, auteurs) if titres else []
    l, colles = {tuple(b) for _, b, _ in m if b}, {"".join(a) for a, _, _ in m}  # « lordre du Phénix » : l'apostrophe s'est perdue en route
    bons = [n for n, (a, b) in titres.items() if b and (tuple(b) in l or "".join(a) in colles)]
    return bons[0] if len(bons) == 1 else None


def au_titre(l, tomes, serie, auteurs=()):
    """Un lot compte parfois ses livres autrement que le catalogue, par exemple dans l'ordre de l'histoire. Quand les titres écrits dans les noms contredisent les numéros, les titres ont raison.
    `l` : {clé: (nom, numéro)}. Rend {clé: numéro}, None pour un livre que le catalogue ne connaît pas."""
    r, titres = {k: n for k, (_, n) in l.items()}, titres_propres(tomes, serie, auteurs)
    dits = {k: tome_nomme(nom, tomes, serie, auteurs, titres) for k, (nom, _) in l.items()} if titres else {}
    contre, pour = {k for k, n in dits.items() if n is not None and r[k] is not None and n != r[k]}, {k for k, n in dits.items() if n is not None and n == r[k]}
    r.update({k: n for k, n in dits.items() if n is not None and r[k] is None})
    if len({dits[k] for k in contre}) > len({dits[k] for k in pour}):  # tout le lot est décalé : ses numéros ne valent rien, seuls les titres comptent
        for k, (nom, n) in l.items():
            if n is not None:
                m = _morceaux(nom, serie, auteurs)
                nus = [t for t, (a, b) in titres.items() if not b and any(x == a and not porte for x, _, porte in m)] if any(porte and not b for _, b, porte in m) else []  # « [Fondation-3] Fondation » : le tome qui a le nom de la série
                r[k] = dits[k] if dits[k] is not None else nus[0] if len(nus) == 1 else None
    else:
        pris = {n for k, n in r.items() if k not in contre}
        r.update({k: dits[k] for k in contre if dits[k] not in pris})
    if len({n for n in dits.values() if n is not None}) > 1:  # au milieu de tomes nommés par leur titre, « Fondation » tout court est celui qui porte le nom de la série
        for k, (nom, _) in l.items():
            if r[k] is None and len(nus := [t for t, (a, b) in titres.items() if not b and any(x == a and not porte for x, _, porte in _morceaux(nom, serie, auteurs))]) == 1 and nus[0] not in r.values():
                r[k] = nus[0]
    return r


def _d_affilee(noms, titre):
    """Les mots d'un de ces noms se suivent-ils quelque part dans le titre ?"""
    t = norm(titre).split()
    return any((r := mots(n)) and any(_fenetre(t, i, r, {}) for i in range(len(t))) for n in noms if n)


def _jusqu_au_numero(l):
    """Ce qui précède le premier numéro, la première année ou le premier mot technique."""
    r = []
    for m in l:
        if re.search(r"\d", m) or m in TECHNIQUES and m not in ("edition", "editions", "en"):
            break
        r.append(m)
    return r


# Un film, une série ou un jeu du même nom : « Ego.2022.MULTI.VFF.1080p », « Kid.Paddle.S01E03 », « [FitGirl Repack] »
RE_LU = re.compile(r"(?<![a-z])(?:audio ?-?books?|audio-?livres?|livres? audio|audible|lu par|read by|narrated by|unabridged)(?![a-z])", re.I)
RE_ECRAN = re.compile(r"(?<![a-z0-9])(?:(?:480|576|720|1080|1440|2160|4320)[pi]|[xh]\.?26[456]|hevc|xvid|divx|b[dr]-?rip|dvd-?rip|hd-?rip|web-?rip|web-?dl|hdlight|4klight|hdtv|remux|truehd|ddp?[257]\.[01]|vostfr|subfrench|s\d{2}e\d{2,3}|fitgirl|skidrow|nsp|xci)(?![a-z0-9])", re.I)


def autre_chose(titre, formats, genre, rayon=None):
    """Ce nom est-il celui d'autre chose qu'un livre de ce genre ? `rayon` : là où le site le range, « ecran » ou « audio »."""
    f = set(formats or ())
    lisible = f & {*EXT_LIVRE, *EXT_BD}
    return rayon == "ecran" or genre != "audio" and (rayon == "audio" or bool(RE_LU.search(nettoyer(titre))) and not lisible) or bool(RE_ECRAN.search(titre)) and not lisible


TEXTE_SEUL = 9_000_000  # octets par tome : des planches pèsent davantage, un roman presque jamais
ILLUSTRE = 22_000_000  # un EPUB japonais entre les deux est un roman illustré : un manga numérique en pèse le triple
RE_PLANCHES = re.compile(r"\b(?:mangas?|manhwas?|manhuas?|scans?|webtoons?)\b", re.I)


# Le nommage de Nyaa : « v01-09 [Yen Press] [Stick] » est un roman, « v01-02 (2025) (Digital) (1r0n) » un manga. Relevé sur 284 noms : quinze mégaoctets par tome et jamais plus de quarante ; les rares mangas nommés ainsi en pèsent quatre-vingts.
RE_EDITEUR = re.compile(r"\[(?:Yen (?:Press|On)|Seven Seas|Airship|Cross Infinite World|CIW|Vertical|Kodansha|VIZ|One Peace|Square Enix|Tentai|Hanashi|Sol Press|Dark Horse|Kobo|Kindle|BookWalker)\b[^\]]*\]", re.I)
ROMAN_NOMME = 45_000_000
RE_ROMAN_DIT = re.compile(r"[\[(](?:novels?|J-?Novel(?: Club)?)[\])]|(?<![a-z])(?:light|web)[ ._-]?novels?(?![a-z])|[\[(]LN(?: [^\[\]()]*)?[\])]", re.I)


def est_roman(v, taille, genre="", titre=""):
    """Un livre électronique trop léger pour contenir des planches. « Overlord » existe en manga et en roman, sous le même nom, le même auteur et les mêmes numéros."""
    f = set(v["formats"])
    if (m := RE_ROMAN_DIT.search(titre)) and not re.search(r"\bmangas?\b", titre[m.end():m.end() + 25], re.I):
        return True
    nomme = bool(genre in ("manga", "webtoon") and RE_EDITEUR.search(titre)) and not re.search(r"\(digital", titre, re.I)
    if not taille or f and not f <= {"epub", "azw3", "azw", "mobi", "fb2"} or not f and (not v["tomes"] and not (nomme and not v["chapitres"]) or v["langue"] in ("fr", "multi", None) and not nomme or genre not in ("manga", "webtoon")):
        return False  # « Overlord v01-16 [Yen Press] » ne dit pas son format : en anglais, quinze mégaoctets par tome sont un roman
    p = v["tomes"] or v["chapitres"]
    if nomme and not p and not f:
        return taille < ROMAN_NOMME  # « Scarlet [Yen Press] [Stick] »
    return taille / (max(1, round(p[1] - p[0]) + 1) if p else 1) < (TEXTE_SEUL if genre not in ("manga", "webtoon") or RE_PLANCHES.search(titre) else ROMAN_NOMME if nomme else ILLUSTRE)


RE_GROUPE = re.compile(r"^\s*(?:\[[^\[\]]{1,40}\]\s*)+(?=\S)")  # « [Unpaid Ferryman] Dai Dark v01-07 » : l'équipe d'abord
RE_IMAGES = re.compile(r"(?<![a-z0-9])(?:jpe?g|digital-\d{3,4}|scans?|mangas?|webtoons?|manhwas?)(?![a-z0-9])", re.I)


def _sous_titre_ecrit(voulu, brut):
    """« Sapiens : Une brève histoire de l'humanité » : après les deux points vient le sous-titre du même livre."""
    g, _, d = brut.partition(":")
    siens = {m for a in voulu.get("auteurs") or [] for m in mots(a, True)}
    return bool(mots(d)) and [m for m in mots(g) if m not in siens] == mots(voulu.get("titre") or "") and not any(couverture(f, brut) == 1 for f in voulu.get("freres") or [])


def _entre_parentheses(ref, brut):
    """« Un caillou sur la tête (Trolls de Troy) (T24) » : le nom de la série, seul entre parenthèses."""
    return any(mots(re.sub(r"\W(?:t|tome|vol|v|n|no|n°)?\s*\d+\s*$", "", m)) == mots(ref) for m in re.findall(r"[\[(]([^\[\]()]+)[\])]", brut))


def _meme_livre(voulu, titre, v):
    """Le même auteur, le même titre, puis un sous-titre que le catalogue n'a pas : « Technopolitique : comment la technologie… ». Pas « La femme de ménage se marie »."""
    ref = voulu.get("titre") or ""
    suite = _jusqu_au_numero([m for m in _derriere(ref, titre) or []])
    if not suite or any(couverture(f, titre) == 1 for f in voulu.get("freres") or []):
        return False
    return suite[0] in DEBUTS or bool(v["annee"]) and v["annee"] == voulu.get("annee")


RE_KANJI = re.compile("[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7a3]")
RE_LATIN = re.compile(r"[\[(]([A-Za-z][^\[\]()]*?\s(?:vols?|v|tomes?|ch)\b\.?\s*\d[^\[\]()]*)[\])]", re.I)


@functools.lru_cache(4000)
def _mots_de_langue(nom):
    return tuple(m for m in re.findall(r"[^\W\d_]+", nom) if len(m) > 2 and lire_version(f"x {m} x")["langue"])


def _langues_du_titre(voulu):
    return {m.lower() for n in [voulu.get("titre"), voulu.get("serie"), voulu.get("serie_livre"), *(voulu.get("alias") or [])] if n for m in _mots_de_langue(n)}


def _manque_la_fin(ref, titre):
    """« Sword Art Online v01-27 » quand on cherche « Sword Art Online Progressive » : il manque justement le mot qui fait la différence."""
    r, t = mots(ref), set(norm(titre).split())
    return len(r) > 1 and r[-1] not in t and all(m in t for m in r[:-1])


RE_TOUT_DE_LUI = re.compile(r"\b(?:collections?|packs?|lots?|integrales?|oeuvres?|ebooks?|livres|bibliographie|complete?s?|anthologie)\b")


def _eponyme(ref, auteurs):
    """Une œuvre qui porte le nom de son auteur, « Hayao Miyazaki » : ce nom est écrit sur tous ses autres livres."""
    m = set(mots(ref))
    return bool(m) and any(m <= set(mots(a)) for a in auteurs or [])


def noter(titre, sources, taille, voulu, langue=None, gouts=None, rayon=None):
    """Note une version par rapport à l'œuvre voulue. `voulu` : genre, titre, serie, numero, auteurs.

    `langue` : celle qu'annonce le site quand le titre n'en dit rien. `rayon` : là où le site la range, quand ce n'est pas avec les livres.
    `gouts` : la règle de ce genre (regles.pour) : ses formats, ses mots, le poids voulu. `rang` sert à trier, `ecarte` dit pourquoi Tomarr n'y touchera pas."""
    ecrit = None if voulu.get("serie") else tome_ecrit(voulu.get("titre"))
    if ecrit:  # « Les Misérables, tome II » se reconnaît à son nom, et son numéro se compare à part
        voulu = {**voulu, "titre": " - ".join(filter(None, (ecrit[0], ecrit[2]))), **({"serie_livre": ecrit[0], "tome_livre": ecrit[1]} if voulu.get("tome_livre") is None else {})}
    titre = numero_du_nom(RE_TO.sub("T0", arabes(titre)), [voulu.get("serie") or "", *(voulu.get("alias") or [])])
    v, entier = lire_version(titre), titre
    if v["langue"] and (dits := _langues_du_titre(voulu)):  # « Alya Sometimes Hides Her Feelings in Russian » n'est pas en russe
        v["langue"] = lire_version(re.sub("|".join(rf"(?<![^\W_]){re.escape(m)}(?![^\W_])" for m in dits), " ", titre, flags=re.I))["langue"]
    v["langue"] = v["langue"] or langue
    auteur_vu = _auteur_vu(voulu.get("auteurs"), titre, voulu.get("serie") or voulu.get("titre") or "")
    brut = titre
    if RE_KANJI.search(titre) and (m := RE_LATIN.search(titre)):
        titre = m[1]  # « 東京 BABYLON 第01-07巻 [Tokyo Babylon vol 01-07] » : le nom entier est entre crochets
    nom = voulu.get("serie") or voulu.get("titre") or ""
    if (m := RE_GROUPE.match(titre)) and couverture(nom, titre[m.end():]) >= couverture(nom, titre):
        titre = titre[m.end():]
    titre = aligner(re.sub(r"(?<=[\])\w])-[A-Za-z0-9]{2,15}$", "", titre.strip()), noms_surs(voulu), auteur_vu, bool(voulu.get("serie")))  # « -NOTAG » : le nom de l'équipe
    if voulu.get("serie") and not v["tomes"] and not v["chapitres"] and genre_de(voulu) != "webtoon" and re.search(r"\d", nettoyer(voulu["serie"])) is None and re.search(rf"\b{re.escape(cle_serie(voulu['serie']))}\s+0*[1-9]\d?\s+\D", sans_et(norm(titre)) + " ") and (n := _numero_colle(voulu["serie"], titre)):
        v["tomes"] = [n, n]  # « Nebular Recueil 05 - Panique dans la galaxie »
    if voulu.get("serie") and v["tomes"] and v["tomes"][0] != v["tomes"][1] and not RE_PLAGE.search(nettoyer(brut)) and not RE_PLAGE_COLLEE.search(nettoyer(brut)) and (n := _numero_colle(voulu["serie"], titre)) is not None:
        v["tomes"] = [n, n]
    if voulu.get("genre") == "webtoon" and v["tomes"] and not v["chapitres"] and v["tomes"][1] > 40:
        v["chapitres"], v["tomes"] = v["tomes"], None  # « 000-216 », « Tome 46 à 70 » : aucun webtoon n'a tant de volumes, ce sont des chapitres
    genre = voulu.get("genre") or "livre"
    serie, num = voulu.get("serie") or "", voulu.get("numero")
    lot = RE_LOT.search(nettoyer(entier)) if (serie or ecrit and not RE_LOT.search(voulu["titre"])) and not v["tomes"] and not v["chapitres"] else None
    if lot:
        v["integrale"] = True
    ref = serie or voulu.get("titre") or ""
    principal = titre_court(ref) if not serie else ref
    taux = max(couverture(ref, titre), couverture(principal, titre) * (0.98 if len(mots(principal)) > 1 else 0.8))
    if serie and taux < 1 and _manque_la_fin(ref, titre) and not any(couverture(n, titre) == 1 for n in noms_surs(voulu)[1:] if len(mots(n)) > 1 or len(n) > 4):
        taux = min(taux, 0.6)
    if serie and voulu.get("titre") and not taux >= 0.75:
        taux = max(taux, couverture(voulu["titre"], titre) * 0.95)
    note = 45 * taux
    ok = taux >= 0.75

    connus = set(mots(ref, True)) | set(mots(voulu.get("titre") or "", True)) | TECHNIQUES | VIDES | {"originale"}  # « One Piece Édition originale » : c'est l'édition courante
    for a in [*(voulu.get("auteurs") or []), *(voulu.get("alias") or [] if genre == "webtoon" else [])]:
        connus |= set(mots(a, True))
    if voulu.get("serie_livre"):
        connus |= set(mots(voulu["serie_livre"], True)) | (set(norm(lot[0]).split()) if lot else set())
    if not serie:
        connus |= HABILLAGE  # « édition de poche », « illustrée » : pour un livre seul, c'est le même livre
    en_trop = [m for m in norm(titre).split() if m not in connus and not re.fullmatch(r"(?:[a-z]?|chp?|chap|tomes?|vol|eps?)\d+[a-z]?", m)]
    note -= min(4, len(en_trop)) * 4
    st = voulu.get("sous_titre") or ""
    st_vu = bool(parlants(st)) and couverture(st, titre) == 1
    plage0, a_lui = v["tomes"], voulu.get("tome_livre")
    hors = autre_chose(brut, v["formats"], genre, rayon)
    # son titre à lui, que la série n'a pas : « Un palais de colère et de brume » se reconnaît quel que soit le numéro qu'on lui donne
    nomme = bool(auteur_vu and not serie and a_lui is not None and couverture(ref, titre) == 1 and set(parlants(ref)) - set(mots(voulu.get("serie_livre") or "")))
    if RE_FANZINE.match(brut) or genre in DESSINES and RE_REVUE.search(norm(titre)) and not RE_REVUE.search(norm(f"{ref} {voulu.get('titre') or ''}")):
        ok = False  # « (C83) [TEX-MEX] R of Black Lagoon » : un fanzine vendu au Comiket, pas la série
    elif _eponyme(ref, voulu.get("auteurs")) and not st_vu and (any(not m.isdigit() for m in en_trop) or v["integrale"] or RE_TOUT_DE_LUI.search(norm(titre)) and not RE_TOUT_DE_LUI.search(norm(ref))):
        ok, note = False, note - 30  # « Nausicaä T01 Hayao Miyazaki » n'est pas « Hayao Miyazaki » : un autre mot que son nom, et c'est un autre livre
    elif genre not in ("manga", "webtoon") and re.search(r"\banime comics?\b", norm(brut)) and "anime comic" not in norm(f"{ref} {voulu.get('titre') or ''}"):
        ok, note = False, note - 30  # les images du film en bande dessinée, quand on cherche l'album
    elif taux >= 0.75 and not ("+" in brut and serie and any(couverture(ref, b) == 1 and not _autre_oeuvre(ref, b, connus, voulu.get("auteurs") or []) for b in brut.split("+"))) and _autre_oeuvre(principal if not serie and couverture(ref, titre) < 1 else ref, titre, connus | set(mots(st, True)), voulu.get("auteurs") or []):
        if not auteur_vu or not (_entre_parentheses(ref, brut) if serie else _meme_livre(voulu, titre, v) or _sous_titre_ecrit(voulu, brut)):
            ok, note = False, note - 30
    elif not serie and plage0 and plage0[0] == plage0[1] and (plage0[0] > 1 or a_lui is not None) and plage0[0] != a_lui and not nomme:
        ok, note = False, note - 30  # « La femme de ménage T3 » quand on cherche le premier livre
    elif ecrit and ecrit[1] > 1 and not plage0 and not v["integrale"] and not (parlants(ecrit[2]) and couverture(ecrit[2], titre) == 1):
        ok, note = False, note - 30  # « 1Q84 - Haruki Murakami » quand on cherche le livre 2 : c'est presque toujours le premier
    elif genre == "audio" and not serie and plage0 and plage0[0] != plage0[1]:
        ok, note = False, note - 30  # toute une série lue, quand on n'en voulait qu'un livre
    elif serie and taux == 1 and len(mots(ref)) > 1 and not _d_affilee(noms_surs(voulu), titre) and not _d_affilee(noms_surs(voulu), RE_TOME.sub(" ", titre)):
        ok, note = False, note - 30  # « Call the Name of the Night », « The Demon Lord Took a Slave Elf » : les mêmes mots, pas le même titre
    elif serie and plage0 and plage0 != [0, 0] and re.search(rf"\b{re.escape(norm(ref))} 0 ", norm(titre) + " "):
        ok, note = False, note - 30  # « Shaman King - 0 (01-02) » : une autre série, qui s'appelle « 0 »
    elif serie and len(mots(serie)) == 1 and len(en_trop) > 2 and not auteur_vu and not plage0 and not st_vu:
        ok = False
    elif serie and genre in DESSINES and en_trop and not auteur_vu and v["formats"] and not set(v["formats"]) & {"cbz", "cbr", "cb7", "pdf", "zip", "rar"} and (not plage0 or (m := RE_SIGNE.search(brut)) and not set(mots(m[1], True)) & connus):
        ok, note = False, note - 30  # « Instinct (L'Intégrale) - Mary Matthews (epub) », « Dr. Stone (T1 à T5) - Alicia Nichols [epub] » : des romans du même nom
    roman = genre in DESSINES and est_roman(v, taille, genre, brut)
    if roman or hors:
        ok, note = False, note - 30
    if ok and not serie and not auteur_vu:
        if voulu.get("tome_livre") is not None:  # le titre d'un tome, cherché seul : « Pistolets et revolvers » peut être le livre de n'importe qui
            sur = couverture(voulu.get("serie_livre") or "", titre) == 1 or len(parlants(ref)) > 2
        else:
            sur = bool(parlants(ref))  # « A à L » se lit dans « Jusqu'à l'aube »
        if not sur or not _d_affilee([ref, principal], titre):
            ok, note = False, note - 30
        elif genre == "livre" and voulu.get("tome_livre") is None and voulu.get("auteurs") and sum(m.isalpha() and len(m) > 2 for m in en_trop) > 1:
            ok, note = False, note - 30  # « Secrets et mensonges - Charlotte Byrd » quand on cherche celui de Georg Simmel
    if auteur_vu:
        note += 10
    coupe = edition_dite(brut, [ref, voulu.get("titre"), *(voulu.get("alias") or [])]) if ok and serie and genre in DESSINES else None
    if coupe:
        ok, note = False, note - 30

    plage = v["tomes"] or (v["chapitres"] if genre == "webtoon" else None)
    tome = "inconnu"
    if num is not None:
        if plage and plage[0] == plage[1]:
            tome = "exact" if plage[0] == num else "autre"
        elif plage:
            tome = "pack" if plage[0] <= num <= plage[1] else "autre"
        elif st_vu:
            tome = "exact"  # « Blacksad - Amarillo » : le titre du tome vaut son numéro
        elif v["integrale"]:
            tome = "pack"
        note += {"exact": 30, "pack": 22, "autre": -40, "inconnu": 0}[tome]
        ok = ok and tome != "autre"
    elif plage and plage[0] != plage[1] or v["integrale"]:
        tome = "pack"
        note += 20 if serie else -10
    elif plage and serie:
        tome = "seul"
        note += 5
    else:
        note += 15

    mienne = voulu.get("langue") if voulu.get("langue") in PARLEES else "fr"  # une fiche anglaise appelle la version anglaise
    note += 14 if v["langue"] == mienne else {"multi": 8, None: 6 if mienne == "en" else 0, "fr": 0 if mienne == "en" else -20, "en": -20}.get(v["langue"], -20 if v["langue"] in (voulu.get("aussi") or ()) else -40)
    f, planches = set(v["formats"]), False
    if genre == "audio":
        ok = ok and not (f and not f & set(EXT_AUDIO))
    else:
        if f and f <= set(EXT_AUDIO):
            ok, note = False, note - 40
        if planches := genre == "livre" and bool(f and f <= {"cbz", "cbr", "cb7"} or not f & set(EXT_LIVRE) and RE_IMAGES.search(entier) and not RE_IMAGES.search(nom)):
            ok, note = False, note - 25  # des planches, quand on cherche un texte
    ordre, ecarte = ((gouts or {}).get("formats") or FORMATS)[groupe(genre)], None
    if f:
        r = rang_format(f, ordre)
        if r is not None:
            note += (8, 5, 0, -4)[min(r, 3)]
        elif any(JUMEAUX.get(x, x) in FORMATS[groupe(genre)] for x in f):
            ecarte, note = "format refusé", note - 12
    if sources is not None:
        note += min(8, 3 * math.log10(sources + 1)) if sources else -25
    g = gouts or {}
    aimes, bannis, evites = (contient(entier, g.get(k)) for k in ("preferer", "refuser", "eviter"))
    if g.get("exiger") and not contient(entier, g["exiger"]):
        ecarte = "sans le mot obligatoire " + " ou ".join(m.strip() for m in g["exiger"].split(",")[:3])
    if bannis:
        ecarte, note = f"mot refusé : {bannis[0]}", note - 40
    rang = note + min(20, 12 * len(aimes)) - min(24, 12 * len(evites))
    nombre = max(1, round(plage[1] - plage[0]) + 1) if plage else 1
    if g.get("poids") and taille:  # à côté de ce que pèse d'habitude un tome
        ecart = max(-10, min(10, 5 * math.log2(taille / nombre / {"dessin": 70e6, "livre": 3e6, "audio": 350e6}[groupe(genre)])))
        rang += ecart if g["poids"] == "beau" else -ecart
    if g.get("lots") and serie:
        rang += (12 if tome == "pack" else -6) if g["lots"] == "entiers" else (-15 if tome == "pack" else 6)
    v["unite"] = "tome" if v["tomes"] else ("chapitre" if genre == "webtoon" else "extrait") if v["chapitres"] else None
    doute = None if ok or roman or planches or hors or f and bool(f & set(EXT_AUDIO)) != (genre == "audio") or v["langue"] not in (None, "multi", "fr", "en", mienne) else {"sorte": "edition", "dit": EDITIONS[coupe]} if coupe else _a_verifier(voulu, titre, v, auteur_vu, brut)
    return {**v, "doute": doute, "note": max(0, min(100, round(note))), "rang": round(rang, 1), "correspond": ok, "tome": tome, "ecarte": ecarte, "aimes": aimes, "evites": evites}


# L'éditeur n'a pas donné de couverture : Apple peint un aplat de couleur avec le titre dessus. Ce n'est pas celle du livre.
RE_FACTICE = re.compile(r"/(?:coverArt\.[0-9a-f]{6}|default_2x)\.(?:png|jpe?g)\b")

# « Le Palais - Prix Renaudot 2026 », « Morsures - Le nouveau roman » : la réclame collée derrière un titre n'en fait pas partie.
_PRIX = r"goncourt|renaudot|f[ée]mina|m[ée]dicis|interalli[ée]|nobel|pulitzer|booker|des libraires|des lecteurs|de la bd|landerneau|d[ée]cembre|du quai|de flore|elle\b|rtl|litt[ée]raire"
RE_RECLAME = re.compile(rf"(?:(?<!\s)\s++)?(?:[-–:]\s++|\(\s*+)(?:(?:le |un )?nouveau (?:roman|livre|thriller|polar|best-?seller)\b[^()]*|nouveaut[ée]s?\b[^()]*|(?:grand |laur[ée]at (?:du )?|finaliste (?:du )?|s[ée]lection )?prix (?:{_PRIX})[^()]*|prix [^()]*20\d\d|s[ée]lection [^()]*prix[^()]*"
                        r"|rentr[ée]e litt[ée]raire[^()]*|album illustr[ée]|\d+(?:e|[èe]me) [ée]dition|[ée]dition 20\d\d)\)?\s*$", re.I)


RE_NUMERIQUE = re.compile(r"\s*[(\[]\s*e-?books?(?: enrichis?)?\s*[)\]]|\s+[-–]\s+e-?books?(?: enrichis?| epub)?\s*$", re.I)  # « Yellowface (e-book) » : la librairie le dit, le titre non


def sans_reclame(t):
    return RE_RECLAME.sub("", RE_NUMERIQUE.sub("", t)).strip() or t
