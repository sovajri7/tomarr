"""Le dernier regard avant de ranger : ce fichier est-il bien le livre demandé ? Un nom de fichier peut mentir, et une page d'annonce peut porter un numéro de tome.
On ne refuse que ce qui est sûr : dans le doute, le livre passe."""
import re
import zipfile

from . import regles
from .texte import DESSINES, EXT_IMAGE, _d_affilee, _son, langue_de, mots, norm, parlants, titre_court

PAGES = {"manga": 40, "bd": 16, "comic": 10}  # moins que cela : un extrait, un chapitre ou une annonce, pas un tome
RE_EXTRAIT = re.compile(r"\bextraits?\b|\bsample\b|\bpreview\b", re.I)
RE_MUET = re.compile(r"^(?:unknown|inconnue?|untitled|sans titre|titre|title|calibre|ebook|epub|livre|document\d*|[\W\d_]*)$", re.I)


def _noms(o, tomes, m):
    n = m.get("numero")
    return [x for x in [o.get("titre"), o.get("serie"), *(o.get("alias") or []), m.get("titre_fiche"), *(t.get("titre") for t in tomes or [] if n is None or t.get("numero") == n)] if x]


def _proches(a, b):
    return any(x == y or len(x) > 4 and len(y) > 4 and _son(x) == _son(y) for x in a for y in b)


def _autre_livre(f, o, tomes, m):
    """Le titre et l'auteur écrits dans le livre n'ont rien à voir, ni l'un ni l'autre, avec ce qu'on cherchait."""
    titre, auteurs = (f.get("titre") or "").strip(), [a for a in f.get("auteurs") or [] if a and not RE_MUET.match(a)]
    voulus = [*(o.get("auteurs") or []), *(m.get("auteurs") or [])]
    if not auteurs or not voulus or RE_MUET.match(titre) or not parlants(titre):
        return None
    if _proches({x for a in auteurs for x in mots(a, True) if len(x) > 2}, {x for a in voulus for x in mots(a, True) if len(x) > 2}):
        return None
    dits = {x for n in _noms(o, tomes, m) for x in parlants(n)}
    if _proches(set(parlants(titre)) | set(parlants(f.get("serie") or "")), dits):
        return None
    if {norm(x) for x in auteurs} & {norm(x) for x in _noms(o, tomes, m)}:
        return None
    return f"c'est un autre livre, « {titre[:80]} » de {', '.join(auteurs[:2])[:80]}"


DIT = {"en": "anglais", "es": "espagnol", "it": "italien", "de": "allemand", "pt": "portugais"}
DEBUT = 60000  # les premières pages : la page de titre y est, avec le nom de l'auteur


def _debut_epub(z):
    """Les premières pages d'un EPUB, et un morceau du milieu pour la langue."""
    l = sorted((i for i in z.infolist() if i.filename.rsplit(".", 1)[-1].lower() in ("xhtml", "html", "htm") and i.file_size < 5e6), key=lambda i: i.filename)
    lire = lambda i: re.sub(r"<[^>]+>|&\w+;", " ", re.sub(r"(?is)<(style|script|head).*?</\1>", " ", z.read(i).decode("utf8", "replace")))
    t, k = "", 0
    while k < len(l) and k < 40 and len(t) < DEBUT:
        t += " " + lire(l[k])
        k += 1
    return t[:DEBUT], lire(max(l, key=lambda i: i.file_size))[:20000] if l else ""


def _debut_pdf(p):
    import pypdfium2 as pdfium
    from .lecture import _pdfium
    with _pdfium:
        d = pdfium.PdfDocument(str(p))
        try:
            n = len(d)
            lire = lambda l: " ".join(d[k].get_textpage().get_text_range() for k in l)
            return lire(range(min(12, n)))[:DEBUT], lire(range(n // 2, min(n, n // 2 + 6)))[:20000]
        finally:
            d.close()


def _autre_contenu(f, debut, milieu, o, tomes, m, muet=False):
    """Ce que disent les pages elles-mêmes : la langue, puis le titre et l'auteur. `muet` : la fiche du fichier ne vaut rien, seules les pages parlent."""
    langue = langue_de(milieu) or langue_de(debut)
    if langue in DIT and (regles.voulue(o).get("langue") or "fr") == "fr" and regles.pour(o["genre"])["langue"] != "toutes":
        return f"il est en {DIT[langue]}, pas en français"
    if langue == "fr" and regles.pour(o["genre"])["langue"] == "en":
        return "il est en français, pas en anglais"
    voulus = [x for a in [*(o.get("auteurs") or []), *(m.get("auteurs") or [])] for x in mots(a, True)[-1:] if len(x) > 2]
    if not voulus or not langue or o["genre"] in DESSINES:  # rien de lisible : on ne juge pas
        return None
    t = set(norm(debut).split())
    if _proches(voulus, t):
        return None  # l'auteur est nommé dans les premières pages
    qui = [a for a in f.get("auteurs") or [] if a and not RE_MUET.match(a)]
    noms = _noms(o, tomes, m)
    if not muet and qui and not _proches({x for a in qui for x in mots(a, True) if len(x) > 2}, {x for a in [*(o.get("auteurs") or []), *(m.get("auteurs") or [])] for x in mots(a, True) if len(x) > 2}) and not {norm(a) for a in qui} & {norm(n) for n in noms}:
        return f"il est signé {', '.join(qui[:2])[:80]}, pas {(o.get('auteurs') or m.get('auteurs'))[0]}"
    if muet and not _d_affilee([titre_court(n) for n in noms], debut) and not _proches(set(parlants(f.get("titre") or "")), {x for n in noms for x in parlants(n)}):
        return "ni le titre ni l'auteur n'y sont écrits"
    return None


def _trop_court(n, o, m, chapitre):
    if not n or chapitre or o["genre"] not in DESSINES or o["genre"] == "webtoon" and n > 1:  # vide ou illisible : la suite du rangement le dira mieux
        return None
    mini = PAGES.get(o["genre"], 4) if o.get("est_serie") and m.get("numero") is not None else 4
    return None if n >= mini else f"il n'a que {n} page{'s' if n > 1 else ''}, ce n'est pas un tome entier"


def refus(src, e, o, tomes, m, chapitre=False):
    """Ce qui ne va pas dans ce fichier, en quelques mots, ou None. `src` : le fichier, ou ses images."""
    from . import fichiers
    try:
        if e == "images":
            return _trop_court(len(src), o, m, chapitre)
        p = src[0]
        if e in fichiers.ARCHIVES:
            from .apports import _de_archive
            f = _de_archive(p)
            return _trop_court(sum(fichiers.utile(n) and fichiers.ext(n) in EXT_IMAGE for n in fichiers.sommaire(p)), o, m, chapitre) or _autre_livre({**f, "titre": f.get("serie") or f.get("titre")}, o, tomes, m)
        if e == "audio":
            from .apports import _de_audio
            f = _de_audio(p)
            if len(src) < 4 and (s := sum(fichiers.sonde(x)["duree"] for x in src)) < 180:
                return f"il ne dure que {round(s)} secondes"
            return _autre_livre(f, {**o, "auteurs": [*(o.get("auteurs") or []), *(o.get("lecteurs") or [])]}, tomes, m) if len(parlants(f.get("titre") or "")) > 1 else None
        if e == "pdf":
            import pikepdf
            with pikepdf.open(p) as d:
                n = len(d.pages)
            if (dit := _trop_court(n, o, m, chapitre)) or o["genre"] in DESSINES:
                return dit
            from .apports import _de_pdf
            return _autre_contenu(_de_pdf(p), *_debut_pdf(p), o, tomes, m, muet=True)
        if e == "epub":
            from .apports import _de_epub
            f = _de_epub(p)
            if dit := _autre_livre(f, o, tomes, m):
                return dit
            with zipfile.ZipFile(p) as z:
                images = sum(fichiers.ext(n) in EXT_IMAGE for n in z.namelist())
                texte = sum(i.file_size for i in z.infolist() if fichiers.ext(i.filename) in ("xhtml", "html", "htm", "xml"))
                debut = _debut_epub(z)
            if images < 4 and texte < 6000:
                return "il est presque vide"
            if RE_EXTRAIT.search(f.get("titre") or "") and not any(RE_EXTRAIT.search(n) for n in _noms(o, tomes, m)):
                return "ce n'est qu'un extrait"
            return _autre_contenu(f, *debut, o, tomes, m)
    except Exception:  # un fichier que l'on ne sait pas lire : la suite du rangement dira ce qu'il en est
        return None
    return None
