"""Le dernier regard avant de ranger : ce fichier est-il bien le livre demandé ? Un nom de fichier peut mentir, et une page d'annonce peut porter un numéro de tome.
On ne refuse que ce qui est sûr : dans le doute, le livre passe."""
import re
import zipfile

from .texte import DESSINES, EXT_IMAGE, _son, mots, norm, parlants

PAGES = {"manga": 40, "bd": 16, "comic": 10}  # moins que cela : un extrait, un chapitre ou une annonce, pas un tome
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
            return _trop_court(sum(fichiers.utile(n) and fichiers.ext(n) in EXT_IMAGE for n in fichiers.sommaire(p)), o, m, chapitre)
        if e == "pdf":
            import pikepdf
            with pikepdf.open(p) as d:
                return _trop_court(len(d.pages), o, m, chapitre)
        if e == "epub":
            from .apports import _de_epub
            f = _de_epub(p)
            if dit := _autre_livre(f, o, tomes, m):
                return dit
            with zipfile.ZipFile(p) as z:
                images = sum(fichiers.ext(n) in EXT_IMAGE for n in z.namelist())
                texte = sum(i.file_size for i in z.infolist() if fichiers.ext(i.filename) in ("xhtml", "html", "htm", "xml"))
            if images < 4 and texte < 6000:
                return "il est presque vide"
    except Exception:  # un fichier que l'on ne sait pas lire : la suite du rangement dira ce qu'il en est
        return None
    return None
