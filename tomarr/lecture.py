"""Ouvre un livre de la bibliothèque : les pages d'une BD, le texte d'un roman, les pistes d'un livre audio. Rien n'est jamais modifié."""
import collections
import hashlib
import html
import html.entities
import io
import json
import mimetypes
import os
import posixpath
import re
import shutil
import subprocess
import threading
import zipfile
import zlib
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote, unquote

from lxml import etree
from lxml import html as lhtml

from . import adultes, base, bibliotheque, bornes, fichiers, grimmory
from .logos import nature

IMAGES = (".jpg", ".jpeg", ".png", ".webp", ".avif", ".heic", ".gif", ".bmp")
SONS = (".m4b", ".m4a", ".mp3", ".flac", ".ogg", ".opus", ".aac", ".wav")
MAXI = 80_000_000  # une seule page ne pèse jamais autant : au-delà c'est une archive piégée
DEPLIES = 3_000_000_000
NOTICE, CHAPITRE = 10_000_000, 20_000_000


class Erreur(Exception):
    pass


def naturel(s):
    return [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", s.lower())]


# ---------- trouver le fichier ----------
def fiche(i):
    f = next((f for f in bibliotheque.index().get("fiches") or [] if f["id"] == i), None)
    if not f:  # rangé à l'instant, pas encore dans l'inventaire
        try:
            with grimmory.Client() as c:
                l = grimmory.reduire(c.livre(i))
        except grimmory.Erreur:
            l = None
        f = bibliotheque.fiche(l) if l else None
    if not f or adultes.cacher(f):
        raise Erreur("Ce livre n'est plus dans la bibliothèque.")
    return f


def chemin(f):
    """Le fichier sur le disque. Jamais ailleurs que dans la bibliothèque."""
    racine = base.BIBLIOTHEQUE.resolve()
    morceaux = [m for m in (f.get("chemin") or "").split("/") if m]
    for k in range(min(len(morceaux), 4)):  # Grimmory dit « /books/Romans/x.epub », et Tomarr voit peut-être le même dossier sans « books »
        p = racine.joinpath(*morceaux[k:]).resolve()
        if p != racine and p.is_relative_to(racine) and p.exists():
            return p
    raise Erreur("Tomarr ne trouve pas le fichier de ce livre.")


def genre(f):
    """Comment ce livre se lit : page, pdf, texte ou son."""
    return "son" if f.get("type") == "AUDIOBOOK" else sorte((f.get("chemin") or "").rsplit(".", 1)[-1].lower())


def sorte(e):
    """La même chose, d'après la seule extension du fichier."""
    return "son" if "." + e in SONS else {"cbz": "page", "zip": "page", "cbr": "page", "rar": "page", "cb7": "page", "7z": "page", "cbt": "page", "pdf": "pdf", "epub": "texte"}.get(e)


# ---------- des archives gardées ouvertes ----------
class _Garde:
    """Quelques livres restent ouverts : tourner la page ne relit pas toute la table des matières du fichier."""
    def __init__(self, ouvrir, fermer, maxi):
        self.ouvrir, self.fermer, self.maxi, self.l, self.v = ouvrir, fermer, maxi, collections.OrderedDict(), threading.Lock()

    def prendre(self, p):
        s = os.stat(p)
        cle = (str(p), s.st_mtime_ns, s.st_size)
        with self.v:
            if cle in self.l:
                self.l.move_to_end(cle)
                return self.l[cle]
            x = self.l[cle] = {"v": threading.Lock(), "o": None}
            vieux = [self.l.popitem(last=False)[1] for _ in range(len(self.l) - self.maxi)]
        for y in vieux:
            with y["v"]:
                if y["o"] is not None:
                    self.fermer(y["o"])
                    y["o"] = None
        return x

    def avec(self, p, f):
        while True:
            x = self.prendre(p)
            with x["v"]:
                if x["o"] is None:
                    x["o"] = self.ouvrir(p)
                return f(x["o"])


def _ouvrir_zip(p):
    try:
        z = bornes.ouvrir(p)
    except (zipfile.BadZipFile, OSError):
        raise Erreur("Ce fichier est abîmé, il ne s'ouvre pas.")
    return z, sorted((n for n in z.namelist() if n.lower().endswith(IMAGES) and not n.endswith("/") and "__MACOSX" not in n and not n.rsplit("/", 1)[-1].startswith(".")), key=naturel)


_zips = _Garde(_ouvrir_zip, lambda o: o[0].close(), 12)


def _extraire(z, n, maxi=MAXI):
    try:
        if z.getinfo(n).file_size > maxi:
            raise Erreur("Cette page est trop lourde.")
        return bornes.lire(z, n, maxi)
    except (KeyError, zipfile.BadZipFile, zlib.error, OSError, RuntimeError, NotImplementedError, EOFError):
        raise Erreur("Cette page est abîmée.")


def _deplier(p):
    """Un CBR ne s'ouvre pas page par page : on le déplie une fois dans un dossier de passage, vidé quand il grossit trop."""
    s, base_ = os.stat(p), base.CONFIG / "lecture"
    d = base_ / hashlib.sha1(f"{p} {s.st_mtime_ns} {s.st_size}".encode()).hexdigest()[:20]
    base_.mkdir(exist_ok=True)
    if not (d / ".pret").exists():
        shutil.rmtree(d, ignore_errors=True)
        tailles = sorted(((x.stat().st_mtime, x, sum(y.stat().st_size for y in x.rglob("*") if y.is_file())) for x in base_.iterdir() if x.is_dir()), reverse=True)
        total = s.st_size
        for _, x, n in tailles:
            total += n
            if total > DEPLIES:
                shutil.rmtree(x, ignore_errors=True)
        d.mkdir()
        try:
            rate = fichiers.deplier(p, d, DEPLIES, 180)
        except fichiers.Erreur as e:
            shutil.rmtree(d, ignore_errors=True)
            raise Erreur(str(e)[:1].upper() + str(e)[1:] + ".")
        if rate and not any(d.rglob("*.*")):
            shutil.rmtree(d, ignore_errors=True)
            raise Erreur("Ce fichier est abîmé, il ne s'ouvre pas.")
        (d / ".pret").touch()
    os.utime(d)
    l = sorted((str(x.relative_to(d)) for x in d.rglob("*") if x.is_file() and not x.is_symlink() and x.name.lower().endswith(IMAGES) and "__MACOSX" not in x.parts and not x.name.startswith(".")), key=naturel)
    return d, l


_dossiers = _Garde(_deplier, lambda o: None, 6)
_pdfium = threading.Lock()  # sa bibliothèque ne sait faire qu'une chose à la fois


def _ouvrir_pdf(p):
    import pypdfium2
    with _pdfium:
        try:
            return pypdfium2.PdfDocument(str(p))
        except pypdfium2.PdfiumError:
            raise Erreur("Ce PDF est abîmé ou protégé par un mot de passe.")


def _fermer_pdf(d):
    with _pdfium:
        d.close()


_pdfs = _Garde(_ouvrir_pdf, _fermer_pdf, 4)


# ---------- les pages dessinées ----------
def pages(f):
    return compter(chemin(f), genre(f))


def compter(p, g):
    if g == "pdf":
        def compter(d):
            with _pdfium:
                return len(d)
        n = _pdfs.avec(p, compter)
    elif p.suffix.lower() in (".cbz", ".zip"):
        n = _zips.avec(p, lambda o: len(o[1]))
    else:
        n = _dossiers.avec(p, lambda o: len(o[1]))
    if not n:
        raise Erreur("Il n'y a aucune page dans ce fichier.")
    return n


def page(f, n, large=0):
    """(type, octets) de la page n, la première étant 1. `large` : la largeur utile de l'écran, pour ne pas envoyer dix fois trop."""
    return montrer(chemin(f), genre(f), n, large)


def montrer(p, g, n, large=0):
    if g == "pdf":
        def rendre(d):
            with _pdfium:
                if not 1 <= n <= len(d):
                    raise Erreur("Cette page n'existe pas.")
                q = d[n - 1]
                l, h = q.get_size()
                e = min((large or 1600) / max(l, 1), 4000 / max(h, 1), 6)
                b = q.render(scale=e)
                im = b.to_pil().convert("RGB")
                b.close()
                q.close()
            return im
        s = io.BytesIO()
        _pdfs.avec(p, rendre).save(s, "JPEG", quality=85, optimize=False)
        return "image/jpeg", s.getvalue()

    def nommer(l):
        if not 1 <= n <= len(l):
            raise Erreur("Cette page n'existe pas.")
        return l[n - 1]
    if p.suffix.lower() in (".cbz", ".zip"):
        b = _zips.avec(p, lambda o: _extraire(o[0], nommer(o[1])))
    else:
        d, l = _dossiers.avec(p, lambda o: o)
        try:
            b = (d / nommer(l)).read_bytes()
        except OSError:
            raise Erreur("Cette page est abîmée.")
    t = nature(b)
    if t in ("image/jpeg", "image/png", "image/webp") and not (large and len(b) > 500_000):
        return t, b
    return _reduire(b, t, large)


def _reduire(b, t, large):
    from PIL import Image
    try:
        im = bornes.image(b)
        if t and (getattr(im, "is_animated", False) or not large or im.width <= large * 1.15):
            return t, b
        if im.format == "JPEG":
            im.draft("RGB" if im.mode != "L" else "L", (large, large))
        im = bornes.tenable(im).convert("L" if im.mode in ("L", "1") else "RGB")
        if large and im.width > large:
            im = im.resize((large, max(1, round(im.height * large / im.width))), Image.LANCZOS)
        s = io.BytesIO()
        im.save(s, "JPEG", quality=84)
    except (OSError, ValueError, Image.DecompressionBombError):
        if t:
            return t, b
        raise Erreur("Cette page est abîmée.")
    return "image/jpeg", s.getvalue()


# ---------- quelles pages se font face ----------
BLANC = [255 if x > 235 else 0 for x in range(256)]
_reliures, _une = {}, threading.Semaphore(2)


def _cote(b):
    """De quel côté est la marge de la reliure : g, d, = pour une double page d'un seul tenant, . quand rien ne le dit."""
    from PIL import Image
    try:
        im = bornes.image(b)
        l, h = im.size
        if l > h * 1.05:
            return "="
        im.draft("L", (200, 300))
        c = bornes.tenable(im).convert("L").resize((200, 300)).crop((0, 15, 200, 285)).point(BLANC).resize((200, 1), Image.BOX).tobytes()
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        return "."
    g = next((k for k, x in enumerate(c) if x < 247), 200)
    d = next((k for k, x in enumerate(reversed(c)) if x < 247), 200)
    return "." if g == 200 else "g" if g > d + 3 else "d" if d > g + 3 else "."


def apparier(s, droite):
    """La première page de chaque double page. Un livre imprimé garde plus de blanc du côté de la reliure : deux pages qui se font face ont ce blanc au milieu.
    Sans rien pour le dire, la couverture est seule, puis les pages vont par deux. `droite` : la première des deux est à droite, comme dans un manga."""
    n, a, b = len(s), *(("g", "d") if droite else ("d", "g"))

    def accord(k, x):
        return 0 if s[k - 1] not in "gd" else 1 if s[k - 1] == x else -1

    def large(k):
        return 1 <= k <= n and s[k - 1] == "="
    mieux, pas = [0.0] * (n + 3), [1] * (n + 3)
    for k in range(n, 0, -1):  # une page de publicité ou un oubli décale tout : on accepte une page seule quand la suite y gagne
        seule = mieux[k + 1] - (0 if k in (1, n) or large(k) else .4 if large(k - 1) or large(k + 1) else 1.6)
        deux = mieux[k + 2] + accord(k, a) + accord(k + 1, b) + .01 if 1 < k < n and not large(k) and not large(k + 1) else -1e9
        mieux[k], pas[k] = (deux, 2) if deux >= seule else (seule, 1)
    r, k = [], 1
    while k <= n:
        if pas[k] == 2:
            r.append(k)
        k += pas[k]
    return r


def _cotes(f):
    p = chemin(f)
    if p.suffix.lower() in (".cbz", ".zip"):
        noms = _zips.avec(p, lambda o: list(o[1]))

        def octets(n):
            return _zips.avec(p, lambda o: _extraire(o[0], n))
    else:
        d, noms = _dossiers.avec(p, lambda o: o)

        def octets(n):
            return (d / n).read_bytes()

    def un(n):
        try:
            return _cote(octets(n))
        except (Erreur, OSError):
            return "."
    if not 3 < len(noms) <= 900:
        return ""
    with ThreadPoolExecutor(4) as x:
        return "".join(x.map(un, noms))


def doubles(f, droite, attendre=True):
    """Les doubles pages de ce livre, mesurées une fois et retenues. None quand on ne le sait pas, ou pas encore."""
    if genre(f) != "page":
        return None
    cle = f"reliure {f['id']} {f.get('fid') or 0}-{f.get('ko') or 0}"
    if (s := base.cache_lire(cle)) is None:
        if not attendre:
            return None
        with _reliures.setdefault(f["id"], threading.Lock()):
            if (s := base.cache_lire(cle)) is None:
                with _une:
                    s = _cotes(f)
                base.cache_ecrire(cle, s, 400 * 86400)
        _reliures.pop(f["id"], None)
    return apparier(s, droite) if s else None


# ---------- le texte ----------
DOUX = {"p", "h1", "h2", "h3", "h4", "h5", "h6", "div", "span", "em", "i", "b", "strong", "u", "s", "small", "sub", "sup", "br", "hr", "blockquote", "q", "cite", "ul", "ol", "li", "dl", "dt", "dd", "table", "thead", "tbody", "tfoot",
        "tr", "td", "th", "caption", "figure", "figcaption", "img", "a", "section", "article", "aside", "header", "footer", "pre", "code", "ruby", "rt", "rp", "abbr", "center", "dfn", "kbd", "var", "del", "ins"}
JETES = {"script", "style", "link", "meta", "iframe", "object", "embed", "form", "input", "button", "select", "textarea", "audio", "video", "noscript", "template", "base", "applet", "frame", "frameset", "head", "title"}
STYLES = {"text-align", "text-indent", "font-style", "font-weight", "font-variant", "text-decoration", "text-transform", "vertical-align", "list-style-type", "margin-left", "margin-right", "margin-top", "margin-bottom", "margin", "float", "white-space", "letter-spacing", "border-bottom", "border-top"}
RE_VALEUR = re.compile(r"^[\w\s.%#+-]{1,60}$")
RE_SELECTEUR = re.compile(r"^[\w.\s>,-]{1,200}$")
_xml = etree.XMLParser(recover=True, resolve_entities=False, no_network=True, load_dtd=False, huge_tree=False, remove_pis=True)


def _local(e):
    return etree.QName(e).localname.lower() if isinstance(e.tag, str) else ""


def _arbre(b):
    s = re.sub(rb"&([A-Za-z][A-Za-z0-9]{1,30});", lambda m: m[0] if m[1] in (b"amp", b"lt", b"gt", b"quot", b"apos") else "".join(f"&#{ord(c)};" for c in html.entities.html5.get(m[1].decode() + ";", "")).encode() or m[0], b)
    try:
        r = etree.fromstring(s, _xml)
    except (etree.XMLSyntaxError, ValueError):
        r = None
    if r is None or not any(_local(e) == "body" for e in r):
        try:
            r = lhtml.document_fromstring(b)
        except (etree.ParserError, etree.XMLSyntaxError, ValueError):
            raise Erreur("Ce chapitre est abîmé.")
    return r


def _ouvrir_epub(p):
    z = _ouvrir_zip(p)[0]
    try:
        noms = {n.lower(): n for n in z.namelist()}
        c = etree.fromstring(_extraire(z, noms.get("meta-inf/container.xml", "META-INF/container.xml"), NOTICE), _xml)
        opf = next(e.get("full-path") for e in c.iter() if _local(e) == "rootfile")
        o = etree.fromstring(_extraire(z, noms.get(opf.lower(), opf), NOTICE), _xml)
    except (Erreur, StopIteration, etree.XMLSyntaxError, AttributeError):
        z.close()
        raise Erreur("Cet EPUB est abîmé, il ne s'ouvre pas.")
    racine = posixpath.dirname(opf)
    vers = lambda h, d=racine: posixpath.normpath(posixpath.join(d, unquote((h or "").split("#")[0]))).lstrip("/")
    pieces, spine, ncx = {}, [], None
    for e in o.iter():
        if _local(e) == "item":
            pieces[e.get("id")] = {"nom": noms.get(vers(e.get("href")).lower(), vers(e.get("href"))), "href": e.get("href") or "", "type": e.get("media-type") or "", "props": e.get("properties") or ""}
        elif _local(e) == "spine":
            ncx = e.get("toc")
            spine = [x.get("idref") for x in e if _local(x) == "itemref"]
    rang = [pieces[i] | {"id": i} for i in spine if i in pieces]
    tailles = [z.getinfo(x["nom"]).file_size if x["nom"] in z.NameToInfo else 0 for x in rang]
    ou = {x["nom"]: k for k, x in enumerate(rang)}
    somm = _sommaire(z, noms, pieces, ncx, ou)
    css, vus = [], 0
    for x in pieces.values():
        if x["type"] == "text/css" and x["nom"] in z.NameToInfo and vus + z.getinfo(x["nom"]).file_size < 600_000:
            t = _extraire(z, x["nom"])
            vus += len(t)
            css.append(_feuille(t.decode("utf-8", "replace")))
    dite = next((e.get("content") for e in o.iter() if _local(e) == "meta" and (e.get("name") or "").lower() == "cover"), None)
    images = {i: x for i, x in pieces.items() if x["type"].startswith("image/") and "svg" not in x["type"]}
    face = next((x["nom"] for x in images.values() if "cover-image" in x["props"].split()), None) or images.get(dite, {}).get("nom") or next((x["nom"] for i, x in images.items() if re.search(r"cover|couv", f"{i} {x['nom'].rsplit('/', 1)[-1]}", re.I)), None)
    return {"face": face, "z": z, "noms": noms, "rang": rang, "tailles": tailles, "ou": ou, "sommaire": somm, "css": "\n".join(css)}


def _sommaire(z, noms, pieces, ncx, ou):
    r = []

    def ajouter(titre, h, d, niveau):
        if not h or len(r) >= 2000:
            return
        n = posixpath.normpath(posixpath.join(d, unquote(h.split("#")[0]))).lstrip("/")
        k = ou.get(noms.get(n.lower(), n))
        titre = " ".join((titre or "").split())[:200]
        if k is not None and titre:
            r.append({"titre": titre, "k": k, "a": h.split("#", 1)[1] if "#" in h else None, "niveau": min(niveau, 3)})
    nav = next((x for x in pieces.values() if "nav" in x["props"].split()), None)
    try:
        if nav:
            a, d = _arbre(_extraire(z, nav["nom"], NOTICE)), posixpath.dirname(nav["nom"])
            t = next((e for e in a.iter() if _local(e) == "nav" and "toc" in " ".join(str(v) for v in e.attrib.values())), None)
            for e in t.iter() if t is not None else ():
                if _local(e) == "a":
                    ajouter("".join(e.itertext()), e.get("href"), d, sum(_local(x) == "ol" for x in e.iterancestors()) - 1)
        if not r and ncx in pieces:
            a, d = etree.fromstring(_extraire(z, pieces[ncx]["nom"], NOTICE), _xml), posixpath.dirname(pieces[ncx]["nom"])
            for e in a.iter():
                if _local(e) == "navpoint":
                    titre = next(("".join(x.itertext()) for x in e if _local(x) == "navlabel"), "")
                    ajouter(titre, next((x.get("src") for x in e if _local(x) == "content"), None), d, sum(_local(x) == "navpoint" for x in e.iterancestors()))
    except (Erreur, etree.XMLSyntaxError, AttributeError):
        pass
    return r


_epubs = _Garde(_ouvrir_epub, lambda o: o["z"].close(), 8)


def face(p, g):
    """La couverture que montre le fichier lui-même, ou None."""
    if g == "texte":
        return _epubs.avec(p, lambda o: _extraire(o["z"], o["face"]) if o["face"] in o["z"].NameToInfo else None)
    return montrer(p, g, 1, 800)[1] if g in ("page", "pdf") else None


BLOCS = {"p", "div", "h1", "h2", "h3", "h4", "h5", "h6", "li", "blockquote", "br", "tr", "section", "article", "td", "dd", "dt"}


def paroles(p, g):
    """Le texte d'un EPUB ou d'un PDF, dans l'ordre de lecture, un morceau après l'autre."""
    if g == "texte":
        for x in _epubs.avec(p, lambda o: [x["nom"] for x in o["rang"] if x["nom"] in o["z"].NameToInfo]):
            try:
                a = _arbre(_epubs.avec(p, lambda o: _extraire(o["z"], x, 5_000_000)))
            except Erreur:
                continue
            a = next((e for e in a.iter() if _local(e) == "body"), a)
            for e in a.iter():
                if _local(e) in ("style", "script"):
                    e.text = ""
                elif _local(e) in BLOCS:
                    e.tail = "\n" + (e.tail or "")
            yield "".join(a.itertext())
    elif g == "pdf":
        def lire(d, k):
            with _pdfium:  # une page à la fois : personne n'attend la fin du livre pour tourner la sienne
                q = d[k]
                t = q.get_textpage()
                s = t.get_text_range()
                t.close()
                q.close()
            return re.sub(r"[-\u00ad\ufffe\x02]\s*\n\s*", "", s)
        for k in range(min(compter(p, g), 3000)):
            yield _pdfs.avec(p, lambda d: lire(d, k))


def _declarations(s):
    r = []
    for d in s.split(";"):
        p, _, v = d.partition(":")
        p, v = p.strip().lower(), v.replace("!important", "").strip()
        if p in STYLES and RE_VALEUR.match(v) and not (p.startswith(("margin", "text-indent")) and re.search(r"\d{3,}|-\d", v)):
            r.append(f"{p}:{v}")
    return ";".join(r)


def _feuille(s):
    """La mise en page du livre, réduite à l'italique, aux retraits et aux alignements : ni couleur, ni police, ni adresse."""
    r = []
    s = "".join(x if not k else x.partition("*/")[2] for k, x in enumerate(s.split("/*")))  # sans commentaires ; tout se lit en un seul passage, même une feuille piégée
    for bloc in s.split("}"):
        m = bloc.split("{")
        if len(m) < 2:
            continue
        sel, corps = " ".join(m[-2].rsplit(";", 1)[-1].split()), m[-1]
        if RE_SELECTEUR.match(sel) and (d := _declarations(corps)):
            sel = ",".join(x.strip() for x in sel.split(",") if x.strip() and not re.fullmatch(r"(html|body)", x.strip()))
            if sel:
                r.append(f"{sel}{{{d}}}")
    return "\n".join(r)[:200_000]


def texte(f):
    """De quoi feuilleter un EPUB : ses chapitres, leur poids, son sommaire."""
    def lire(o):
        return {"chapitres": len(o["rang"]), "poids": o["tailles"], "sommaire": o["sommaire"], "css": o["css"], "hrefs": [x["href"] for x in o["rang"]]}
    r = _epubs.avec(chemin(f), lire)
    if not r["chapitres"]:
        raise Erreur("Cet EPUB est vide.")
    return r


def chapitre(f, k):
    """Le texte d'un chapitre, nettoyé : rien ne s'y exécute, rien n'en sort. `data-c` garde la place de chaque morceau pour Grimmory."""
    def lire(o):
        if not 0 <= k < len(o["rang"]):
            raise Erreur("Ce chapitre n'existe pas.")
        return _extraire(o["z"], o["rang"][k]["nom"], CHAPITRE), o["rang"][k]["nom"], o["ou"], o["noms"]
    b, nom, ou, noms = _epubs.avec(chemin(f), lire)
    dossier, sortie = posixpath.dirname(nom), []
    vers = lambda h: posixpath.normpath(posixpath.join(dossier, unquote(h.split("#")[0]))).lstrip("/") if h.split("#")[0] else nom

    def lien(h):
        if re.match(r"https?://", h):
            return f' href="{html.escape(h)}" target="_blank" rel="noopener noreferrer"'
        if re.match(r"[a-z][\w+.-]*:", h, re.I):
            return ""
        n = vers(h)
        c = ou.get(noms.get(n.lower(), n))
        return f' href="#" data-k="{c}"' + (f' data-a="{html.escape(unquote(h.split("#", 1)[1]))}"' if "#" in h else "") if c is not None else ""

    def image(e):
        h = next((v for a, v in e.attrib.items() if a.split("}")[-1] in ("src", "href")), "")
        if not h or re.match(r"[a-z][\w+.-]*:", h, re.I):
            return ""
        if not (n := noms.get(vers(h).lower())):  # une image qui n'est pas dans le livre ne se demande pas : son nom pourrait mener ailleurs
            return ""
        return f'<img src="/api/livre/{f["id"]}/piece/{quote(n)}" alt="{html.escape(e.get("alt") or "")}" loading="lazy"'

    def ecrire(e, place, profondeur):
        t = _local(e)
        if not t or t in JETES or profondeur > 120:
            return
        garde = t in DOUX
        if t in ("img", "image"):
            if s := image(e):
                sortie.append(s + f' data-c="{place}">')
            return
        if garde:
            a = f' data-c="{place}"'
            if e.get("id"):
                a += f' id="{html.escape(e.get("id"))}"'
            if e.get("class"):
                a += f' class="{html.escape(e.get("class"))}"'
            if e.get("style") and (d := _declarations(e.get("style"))):
                a += f' style="{html.escape(d)}"'
            if t == "a" and e.get("href"):
                a += lien(e.get("href"))
            for c in ("colspan", "rowspan"):
                if (e.get(c) or "").isdigit():
                    a += f' {c}="{min(int(e.get(c)), 50)}"'
            sortie.append(f"<{t}{a}>")
            if t in ("br", "hr"):
                return
        elif e.get("id"):
            sortie.append(f'<span id="{html.escape(e.get("id"))}"></span>')
        if e.text:
            sortie.append(html.escape(e.text, quote=False))
        n = 0
        for x in e:
            if isinstance(x.tag, str):
                n += 2
                ecrire(x, f"{place}/{n}", profondeur + 1)
            if x.tail:
                sortie.append(html.escape(x.tail, quote=False))
        if garde:
            sortie.append(f"</{t}>")
    r, n = _arbre(b), 0
    for x in r:
        if isinstance(x.tag, str):
            n += 2
            if _local(x) == "body":
                if x.text:
                    sortie.append(html.escape(x.text, quote=False))
                m = 0
                for y in x:
                    if isinstance(y.tag, str):
                        m += 2
                        ecrire(y, f"/{n}/{m}", 0)
                    if y.tail:
                        sortie.append(html.escape(y.tail, quote=False))
    return {"html": "".join(sortie)}


def piece(f, nom):
    """Une image du livre. Une image vectorielle est rendue sans rien pouvoir exécuter (voir la route)."""
    def lire(o):
        n = o["noms"].get(nom.lower())
        if not n:
            raise Erreur("Cette image n'existe pas.")
        return _extraire(o["z"], n)
    b = _epubs.avec(chemin(f), lire)
    t = nature(b) or ("image/svg+xml" if nom.lower().endswith(".svg") else None)
    if not t:
        raise Erreur("Ce n'est pas une image.")
    return t, b


# ---------- le son ----------
def _sonder(p):
    r = subprocess.run(["ffprobe", *fichiers.SONS, "-v", "error", "-print_format", "json", "-show_chapters", "-show_format", str(p)], capture_output=True, timeout=60, stdin=subprocess.DEVNULL)
    try:
        return json.loads(r.stdout or b"{}")
    except ValueError:
        return {}


def pistes(f):
    p = chemin(f)
    return sorted((x for x in p.rglob("*") if x.is_file() and x.suffix.lower() in SONS and not x.name.startswith(".")), key=lambda x: naturel(str(x.relative_to(p)))) if p.is_dir() else [p]


def son(f):
    """Ses pistes et ses chapitres, retenus une fois lus : le fichier pèse souvent un gigaoctet."""
    l = pistes(f)
    if not l:
        raise Erreur("Il n'y a rien à écouter dans ce dossier.")
    cle = f"son {f['id']} {len(l)} {int(l[0].stat().st_mtime)} {l[0].stat().st_size}"
    if r := base.cache_lire(cle):
        return r
    r, chapitres = [], []
    for k, p in enumerate(l):
        d = _sonder(p)
        duree = float((d.get("format") or {}).get("duration") or 0)
        noms = {a.lower(): b for a, b in ((d.get("format") or {}).get("tags") or {}).items()}
        r.append({"titre": noms.get("title") or p.stem, "duree": round(duree, 1)})
        for n, c in enumerate(d.get("chapters") or [], 1):
            chapitres.append({"titre": (c.get("tags") or {}).get("title") or f"Chapitre {n}", "piste": k, "debut": round(float(c.get("start_time") or 0), 1)})
    if len(l) > 1:
        chapitres = [{"titre": x["titre"], "piste": k, "debut": 0} for k, x in enumerate(r)]
    r = {"pistes": r, "chapitres": chapitres, "duree": round(sum(x["duree"] for x in r), 1)}
    base.cache_ecrire(cle, r, 365 * 86400)
    return r


def piste(f, k):
    l = pistes(f)
    if not 0 <= k < len(l):
        raise Erreur("Cette piste n'existe pas.")
    return l[k], {".m4b": "audio/mp4", ".m4a": "audio/mp4", ".mp3": "audio/mpeg", ".flac": "audio/flac", ".opus": "audio/ogg", ".ogg": "audio/ogg"}.get(l[k].suffix.lower()) or mimetypes.guess_type(l[k].name)[0] or "application/octet-stream"
