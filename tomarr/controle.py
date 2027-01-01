"""Le dernier regard avant de ranger : ce fichier est-il bien le livre demandé ? Un nom de fichier peut mentir, et une page d'annonce peut porter un numéro de tome.
On ne refuse que ce qui est sûr : dans le doute, le livre passe."""
import collections
import re
import time

from . import bornes, homonymie, regles
from .texte import DESSINES, EXT_IMAGE, PARLEES, EDITIONS, TECHNIQUES, VIDES, _auteur_vu, _autre_oeuvre, _d_affilee, _son, arabes, couverture, edition_dite, langue_de, mots, norm, parlants, titre_court, titres_propres, tome_ecrit, tome_nomme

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


RE_LISTE = re.compile(r"\b(?:meme (?:auteur|serie|collection|editeur)|deja parus?|a paraitre)\b")


def _autre_partie(titre, debut, o, m, tout=lambda: ""):
    """« 1Q84, livre 1 » quand on attend le livre 2 : le tome que le livre dit de lui-même. Sa page de titre passe avant sa fiche, que n'importe qui a pu réécrire."""
    if o.get("est_serie") or not (e := tome_ecrit(o.get("titre")) or (o.get("serie") and o.get("numero") and (o["serie"], o["numero"], ""))):
        return None
    nom, n = e[0], e[1]
    texte, dit = norm(arabes(debut[:6000])), r"(?:livre|tome|volume|partie) (\d{1,2})\b"
    vus = [(int(x[1]), bool(RE_LISTE.search(texte[max(0, x.start() - 400):x.start()]))) for x in re.finditer(rf"\b{re.escape(norm(nom))}\b.{{0,80}}?\b{dit}", texte)]
    if any(x == n for x, _ in vus):
        return None
    k = next((x for x, liste in vus if not liste), None)
    if k is None and (lu := tome_ecrit(titre)) and min(couverture(nom, lu[0]), couverture(lu[0], nom)) >= 0.9:
        k = lu[1]
    if k in (None, n) or re.search(rf"\b(?:livre|tome|volume|partie) {n:g}\b", norm(arabes(tout()))):
        return None  # il en parle plus loin : c'est l'intégrale
    return f"c'est le tome {k:g}, pas le {n:g}"


DEBUT = 60000  # les premières pages : la page de titre y est, avec le nom de l'auteur


def _chapitres(z):
    """Les pages d'un EPUB, dans l'ordre. Certains éditeurs les nomment en .xml."""
    return sorted((i for i in z.infolist() if i.filename.rsplit(".", 1)[-1].lower() in ("xhtml", "html", "htm", "xml") and not i.filename.upper().startswith("META-INF/") and i.file_size < 5e6), key=lambda i: i.filename)


RE_CACHE = re.compile(r"<(/?)(style|script|head)\b", re.I)


def _nu(z, i):
    """Le texte d'une page. Ce qui est entre <style>, <script> ou <head> et leur fin n'est pas à lire."""
    t, r, k, ouvert = bornes.lire(z, i, 5_000_000).decode("utf8", "replace"), [], 0, None
    for m in RE_CACHE.finditer(t):
        if ouvert is None and not m[1]:
            r.append(t[k:m.start()])
            ouvert, k = m[2].lower(), m.start()
        elif ouvert == m[2].lower() and m[1]:
            ouvert, k = None, t.find(">", m.end()) + 1 or len(t)
    r.append(t[k:])
    return re.sub(r"<[^<>]+>|&\w{1,12};", " ", " ".join(r))


def _debut_epub(z):
    """Les premières pages d'un EPUB, et un morceau du milieu pour la langue."""
    l, t, k = _chapitres(z), "", 0
    while k < len(l) and k < 40 and len(t) < DEBUT:
        t += " " + _nu(z, l[k])
        k += 1
    return t[:DEBUT], _nu(z, max(l, key=lambda i: i.file_size))[:20000] if l else ""


def _lire_tout(p):
    with bornes.ouvrir(p) as z:
        return " ".join(_nu(z, i) for i in _chapitres(z))


def que_du_texte(p):
    """Un EPUB fait de texte et non de planches. « Overlord » est un manga et un roman du même nom : c'est le contenu qui tranche."""
    with bornes.ouvrir(p) as z:
        images = sum(n.rsplit(".", 1)[-1].lower() in EXT_IMAGE for n in z.namelist())
        return sum(len(re.sub(r"\s+", "", _nu(z, i))) for i in _chapitres(z)) > max(40_000, 1500 * images)


def du_texte(chemins):
    """Ces fichiers sont-ils ceux d'un roman ? On en lit trois au plus."""
    l = [p for p in chemins if str(p).lower().endswith(".epub")]
    try:
        return bool(l) and len(l) == sum(str(p).lower().endswith((".epub", ".cbz", ".cbr", ".pdf")) for p in chemins) and all(que_du_texte(p) for p in l[:3])
    except Exception:
        return False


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


def _autre_contenu(f, debut, milieu, o, tomes, m, muet=False, tout=None):
    """Ce que disent les pages elles-mêmes : la langue, puis le titre et l'auteur. `muet` : la fiche du fichier ne vaut rien, seules les pages parlent.
    `tout` : de quoi lire le livre entier, quand ses premières pages ne nomment pas l'auteur. Une fiche peut dire un livre et les pages en être un autre."""
    langue = langue_de(milieu) or langue_de(debut)
    regle = regles.langues(regles.pour(o["genre"])["langue"])
    if langue in PARLEES and regle and langue not in (regles.langue_de(o), regle[0] if not o.get("voulue") else ""):
        return f"il est en {PARLEES[langue]}, pas en {PARLEES[regles.langue_de(o)]}"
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
        return NI
    if tout and len(e := set(norm(texte := tout()).split())) > 1500 and not _proches(voulus, e) and not _d_affilee([titre_court(n) for n in noms], texte):
        return NI
    return None


NI = "ni le titre ni l'auteur n'y sont écrits"


def _trop_court(n, o, m, chapitre):
    if not n or chapitre or o["genre"] not in DESSINES or o["genre"] == "webtoon" and n > 1:  # vide ou illisible : la suite du rangement le dira mieux
        return None
    mini = PAGES.get(o["genre"], 4) if o.get("est_serie") and m.get("numero") is not None else 4
    return None if n >= mini else f"il n'a que {n} page{'s' if n > 1 else ''}, ce n'est pas un tome entier"


def titre_dedans(p, e):
    """Le titre écrit dans un livre, ou rien."""
    from . import apports
    try:
        return ((apports._de_epub if e == "epub" else apports._de_pdf)(p).get("titre") or "").strip() if e in ("epub", "pdf") else ""
    except Exception:  # un livre sans fiche se juge sur son nom
        return ""


def autre_tome(p, e, o, tomes, m):
    """Le titre écrit dans ce livre est celui d'un autre tome de la série : de quoi te poser la question. Un nom de fichier qui confirme le tome suffit."""
    s, a, n = o.get("serie") or "", o.get("auteurs"), m.get("numero")
    if n is None or not o.get("est_serie") or not titres_propres(tomes, s, a) or tome_nomme(p.stem, tomes, s, a) == n:
        return ""
    k = tome_nomme(t := titre_dedans(p, e), tomes, s, a)
    return "" if k in (None, n) else f"son titre est « {t[:80]} », celui du tome {k:g}"


# ---------- les preuves d'un volume dessiné ----------
RE_PAGE = re.compile(r"(?:(?<![\s._\-–(\[])[\s._\-–(\[]++)?(?:(?:pages?|pag|pg|p|scan|img|image|planche)[\s._\-–]*+)?\d{1,5}[a-z]?(?:[\s._\-–]*+\d{1,5})?[)\]]*+\s*+$", re.I)
SUR, FAUX, LOIN = 0.6, 0.85, 0.4  # relevé sur six cents tomes : sa couverture dépasse 0,6 neuf fois sur dix, celle d'un autre tome jamais 0,85 sans que ce soit lui


def etiquettes(noms):
    """Ce que disent les noms des pages : leur dossier, ou le début commun des fichiers."""
    c = collections.Counter()
    for n in noms:
        p = n.replace("\\", "/").split("/")
        for x in [*p[:-1], RE_PAGE.sub("", p[-1].rsplit(".", 1)[0])]:
            if len(re.findall(r"[^\W\d_]", x)) > 2:
                c[x] += 1
    return [x for x, n in c.most_common(6) if n >= max(2, len(noms) * 0.6)]


def _dit_par_les_pages(noms, o):
    """« oui » quand les pages portent le nom de la série, « non » quand un mot étranger y est collé (« Player One »), sinon None. Et le nom lu."""
    siens = [n for n in dict.fromkeys([o.get("serie") or o["titre"], *(o.get("alias") or [])]) if n and parlants(n)]
    connus = {m for n in [*siens, *(o.get("auteurs") or [])] for m in mots(n, True)} | TECHNIQUES | VIDES | {"originale"}
    non = None
    for e in (re.sub(r"\[[^\]]*\]", " ", e) for e in etiquettes(noms)):
        for n in siens:
            if couverture(n, e) < 0.99:
                continue
            if not _autre_oeuvre(n, e, connus, o.get("auteurs") or []):
                return "oui", e
            non = non or e
    return ("non", non) if non else (None, "")


def ambigu(o, titre=""):
    """« Player », « Eden », « Monster » : un nom d'un seul mot, ou porté par plusieurs œuvres, sans l'auteur à côté. Le nom du fichier ne prouve alors rien."""
    s = o.get("serie") or o["titre"]
    return o["genre"] in DESSINES and (len(parlants(s)) < 2 or homonymie.partage(s)) and not _auteur_vu(o.get("auteurs"), titre)


_muet = [0, 0.0]  # catalogues qui ne donnent plus d'images : combien de suite, et depuis quand


def _image(u):
    from . import couvertures as c
    if _muet[0] >= 3 and time.time() - _muet[1] < 600:
        return None
    b = c.prendre(c.taille(u, False))
    _muet[:] = [0, 0.0] if b else [_muet[0] + 1, time.time()]
    return c.empreinte(b, 60)


def _par_la_couverture(p, tomes, n):
    """La couverture du catalogue est-elle dans les premières pages ? ("oui", …), ("non", l'autre tome) ou (None, …)."""
    from . import couvertures as c
    images = {t["numero"]: t["image"] for t in tomes or [] if t.get("image") and t.get("numero") is not None}
    vues = [x for b in c.pages(p, 5) if (x := c.empreinte(b))] if n in images else []
    note = lambda k: max((c.ressemblance(e, x) for x in vues), default=0) if (e := _image(images[k])) else None
    if not vues or (sien := note(n)) is None:
        return None, None
    if sien >= SUR:
        return "oui", None
    if sien < LOIN:
        proches = sorted((k for k in images if k != n), key=lambda k: abs(k - n))[:30]
        l = [k for k in proches if (note(k) or 0) >= FAUX]
        if len(l) == 1:
            return "non", l[0]
    return None, None


def _colore(b):
    """Une page en couleur. Un papier jauni donne partout la même teinte : ce n'est pas de la couleur."""
    from PIL import ImageChops, ImageStat
    i = bornes.image(b)
    l, h = i.size
    i.draft("RGB", (80, 120))
    r, v, b = bornes.tenable(i).convert("RGB").resize((40, 60)).split()
    ecart = lambda x, y: ImageStat.Stat(ImageChops.subtract(x, y, 2, 128)).stddev[0]
    return max(ecart(r, b), ecart(r, v), ecart(v, b)) > 7, h / l


def _album(p):
    """Des pages en couleur au format d'un album : une BD, pas un manga. C'est ainsi qu'un « Eden » s'était rangé dans un autre."""
    from . import fichiers
    with bornes.ouvrir(p) as z:
        l = sorted((n for n in z.namelist() if fichiers.utile(n) and fichiers.ext(n) in EXT_IMAGE), key=fichiers.ordre)
        if len(l) < 20:
            return False
        vues = [_colore(bornes.lire(z, l[len(l) * k // 10])) for k in (3, 4, 5, 6, 7)]
    formes = sorted(f for _, f in vues)
    return sum(c for c, _ in vues) >= 4 and 1.1 < formes[2] < 1.34


def preuve(src, e, o, tomes, m, chapitre=False):
    """Ce volume est-il le bon ? ("oui" | "non" | "doute" | None, pourquoi). On ne dit non que sur pièces."""
    from . import fichiers
    n = m.get("numero")
    try:
        noms = [f"{p.parent.name}/{p.name}" for p in src] if e == "images" else [x for x in fichiers.sommaire(src[0]) if fichiers.utile(x) and fichiers.ext(x) in EXT_IMAGE] if e in fichiers.ARCHIVES else []
        if e != "images" and e in fichiers.ARCHIVES and not chapitre and n is not None:
            vu, autre = _par_la_couverture(src[0], tomes, n)
            if vu == "non":
                return "non", f"sa couverture est celle du tome {autre:g}, pas du {n:g}"
            if vu:
                return "oui", ""  # la couverture du catalogue : rien ne prouve mieux
        if noms and not chapitre and o.get("est_serie") and (x := next((x for y in etiquettes(noms) if (x := edition_dite(y, _noms(o, None, {})))), None)):
            return "doute", f"c'est une autre édition, « {EDITIONS[x]} »"
        if o["genre"] == "manga" and e != "images" and noms and not chapitre and _album(src[0]):
            return "doute", "ses pages sont en couleur et au format d'un album : c'est plutôt une BD"
        dit, lu = _dit_par_les_pages(noms, o) if noms else (None, "")
        if dit == "non":  # « Dragon Ball Full Color » est bien Dragon Ball, « Player One » n'est pas Player
            return ("non", f"ses pages portent un autre nom, « {re.sub(r'[_.]+', ' ', lu).strip()[:80]} »") if ambigu(o) else (None, "")
        return dit, ""
    except Exception:  # une preuve qu'on n'arrive pas à lire n'en est pas une
        return None, ""


def refus(src, e, o, tomes, m, chapitre=False):
    """Ce qui ne va pas dans ce fichier, en quelques mots, ou None. `src` : le fichier, ou ses images."""
    from . import fichiers
    try:
        if not chapitre and m.get("numero") is not None and o.get("est_serie") and (n := tome_nomme(src[0].parent.name if e in ("images", "audio") else src[0].stem, tomes, o.get("serie") or "", o.get("auteurs"))) not in (None, m["numero"]):
            return f"c'est le tome {n:g}, « {next(t['titre'] for t in tomes if t.get('numero') == n)} », pas le {m['numero']:g}"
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
            f, debut = _de_pdf(p), _debut_pdf(p)
            return _autre_partie(f.get("titre"), debut[0] or "", o, m) or _autre_contenu(f, *debut, o, tomes, m, muet=True)
        if e == "epub":
            from .apports import _de_epub
            f = _de_epub(p)
            if dit := _autre_livre(f, o, tomes, m):
                return dit
            with bornes.ouvrir(p) as z:
                images = sum(fichiers.ext(n) in EXT_IMAGE for n in z.namelist())
                texte = sum(i.file_size for i in z.infolist() if fichiers.ext(i.filename) in ("xhtml", "html", "htm", "xml"))
                debut, tout = _debut_epub(z), lambda: _lire_tout(p)
            if images < 4 and texte < 6000:
                return "il est presque vide"
            if o["genre"] in DESSINES and texte > 40_000 and que_du_texte(p):
                return "c'est un roman, pas " + {"manga": "un manga", "webtoon": "un webtoon", "comic": "un comics"}.get(o["genre"], "une BD")
            if RE_EXTRAIT.search(f.get("titre") or "") and not any(RE_EXTRAIT.search(n) for n in _noms(o, tomes, m)):
                return "ce n'est qu'un extrait"
            return _autre_partie(f.get("titre"), debut[0] or "", o, m, tout) or _autre_contenu(f, *debut, o, tomes, m, tout=tout)
    except Exception:  # un fichier que l'on ne sait pas lire : la suite du rangement dira ce qu'il en est
        return None
    return None
