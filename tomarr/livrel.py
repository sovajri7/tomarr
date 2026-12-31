"""Un livre taillé pour une liseuse : des pages à la mesure de l'écran, en gris quand elles le sont déjà, dans un fichier qui passe partout.
L'original n'est jamais touché."""
import io
import re
import threading
import uuid
import zipfile
import zlib
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from html import escape

from PIL import Image

from . import allege, bornes, lecture

NIVEAUX = ((1680, 74), (1448, 64), (1264, 54), (1100, 46))  # hauteur de page et qualité, du plus beau au plus léger
PARTIES, PIXELS, GRANDE, PAGES, BANDES = 6, 80_000_000, 25_000_000, 3000, 120
POIDS = 700_000_000  # un livre taillé pour une liseuse n'atteint jamais ça
FORMATS = ("JPEG", "PNG", "WEBP", "GIF")
_une_grande = threading.Lock()


class Erreur(Exception):
    pass


def _coupes(im):
    """Où couper une longue bande : dans un blanc entre deux cases si possible, jamais plus haut qu'un écran."""
    l, h = im.size
    pas, r, y = int(l * 1.4), [], 0
    b = im.convert("L").resize((24, h), Image.BOX).tobytes()
    plat = lambda k: max(b[k * 24:k * 24 + 24]) - min(b[k * 24:k * 24 + 24])
    while h - y > pas:
        zone = range(y + pas, y + pas * 6 // 10, -4)
        k = next((k for k in zone if plat(min(k, h - 1)) < 8), y + pas)
        r.append((y, k))
        y = k
    return (r + [(y, h)])[:BANDES]


def tailler(o, haut, qualite):
    """[(octets, largeur, hauteur)] : la page à la taille de l'écran, ou plusieurs quand c'est une bande de webtoon."""
    with Image.open(io.BytesIO(o), formats=FORMATS) as i:
        n = i.width * i.height
        if n > PIXELS or i.width < 100 or i.height > i.width * 120:  # vérifié avant de rien ouvrir : une page piégée remplirait la mémoire
            raise Erreur("Une page de ce livre est trop grande.")
    with _une_grande if n > GRANDE else nullcontext():  # les très grandes passent une par une
        return _tailler(o, haut, qualite)


def _tailler(o, haut, qualite):
    with Image.open(io.BytesIO(o), formats=FORMATS) as i:
        if i.format == "JPEG" and i.height < i.width * 2.2:
            i.draft("RGB" if i.mode != "L" else "L", (haut, haut))
        if i.mode in ("RGBA", "LA", "PA") or i.mode == "P" and "transparency" in i.info:
            i = i.convert("RGBA")
            f = Image.new("RGB", i.size, "white")
            f.paste(i, mask=i.getchannel("A"))
            i = f
        i = i.convert("L" if i.mode in ("L", "1", "I;16") or allege.gris(i) else "RGB")
        r = []
        for y, k in _coupes(i) if i.height > i.width * 2.2 else [(0, i.height)]:
            p = i.crop((0, y, i.width, k)) if (y, k) != (0, i.height) else i
            e = min(1, haut / p.height, haut * (1.5 if p.width > p.height * 1.1 else .8) / p.width)
            if e < 1:
                p = p.resize((max(1, round(p.width * e)), max(1, round(p.height * e))), Image.LANCZOS)
            s = io.BytesIO()
            p.save(s, "JPEG", quality=qualite, optimize=True)
            r.append((s.getvalue(), *p.size))
    return r


def _taillees(f, nums, haut, qualite):
    """Les pages taillées, dans l'ordre, quatre à la fois. Une page abîmée n'empêche pas de lire les autres."""
    def une(n):
        try:
            return tailler(lecture.page(f, n, 1700 if lecture.genre(f) == "pdf" else 0)[1], haut, qualite)
        except (Erreur, lecture.Erreur, OSError, ValueError, SyntaxError, Image.DecompressionBombError):
            return []
    with ThreadPoolExecutor(4) as ex:
        for k in range(0, len(nums), 8):  # par petits lots : jamais tout le livre en mémoire
            for l in ex.map(une, nums[k:k + 8]):
                yield from l


def _niveau(f, n, limite):
    """Le plus beau niveau qui tient dans la limite, et en combien de parties."""
    if not limite:
        return NIVEAUX[0], 1
    echantillon = sorted({1 + round(k * (n - 1) / 7) for k in range(8)})
    r = []
    for niveau in NIVEAUX[:3]:
        poids = sum(len(p[0]) + 900 for p in _taillees(f, echantillon, *niveau)) / len(echantillon) * n * 1.1
        r.append((int(poids // limite) + 1, niveau))
        if poids <= limite:
            break
    parties = min(p for p, _ in r)  # le moins de morceaux possible, puis les plus belles pages qui y tiennent
    return next(v for p, v in r if p == parties), min(PARTIES, parties)


def _compter(pages, maxi):
    """Laisse passer les pages tant que le livre garde un poids de livre."""
    n = 0
    for p in pages:
        n += len(p[0])
        if n > maxi:
            raise Erreur("Ce livre est trop lourd pour une liseuse.")
        yield p


def en_cbz(f, dest):
    n = min(lecture.pages(f), PAGES)
    k = 0
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_STORED, allowZip64=True) as z:
        for k, (o, _, _) in enumerate(_compter(_taillees(f, range(1, n + 1), *NIVEAUX[0]), POIDS), 1):
            z.writestr(f"{k:04}.jpg", o)
    if not k:
        raise Erreur("Aucune page de ce livre ne s'ouvre.")
    return [(dest, "")]


def en_epub(f, dest, titre, auteurs, langue="fr", rtl=False, limite=0):
    """Un EPUB à pages fixes, que Kindle et les autres liseuses lisent comme une BD. Rend [(fichier, « 1 sur 2 » ou rien)]."""
    n = min(lecture.pages(f), PAGES)
    niveau, parties = _niveau(f, n, limite)
    r = []
    for p in range(parties):
        nums = range(1 + n * p // parties, 1 + n * (p + 1) // parties)
        sortie = dest.with_name(f"{dest.stem}-{p + 1}{dest.suffix}") if parties > 1 else dest
        suite = f"{p + 1} sur {parties}" if parties > 1 else ""
        _ecrire(sortie, _compter(_taillees(f, nums, *niveau), min(limite * 1.3, POIDS) if limite else POIDS), f"{titre} ({suite})" if suite else titre, auteurs, langue, rtl)
        if limite and sortie.stat().st_size > limite:
            raise Erreur("Ce livre est trop lourd pour un e-mail, même allégé.")
        r.append((sortie, suite))
    return r


def _ecrire(dest, pages, titre, auteurs, langue, rtl):
    ident, l = f"urn:uuid:{uuid.uuid4()}", []
    titre, langue = escape(titre), langue if re.fullmatch(r"[a-z]{2,3}", langue or "") else "fr"
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_STORED) as z:
        z.writestr("mimetype", "application/epub+zip")
        z.writestr("META-INF/container.xml", '<?xml version="1.0"?><container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles></container>')
        for k, (o, w, h) in enumerate(pages, 1):
            l.append((k, w, h))
            z.writestr(f"OEBPS/i/{k:04}.jpg", o)
            z.writestr(f"OEBPS/p/{k:04}.xhtml", f'<?xml version="1.0" encoding="UTF-8"?><!DOCTYPE html><html xmlns="http://www.w3.org/1999/xhtml"><head><title>{k}</title><meta name="viewport" content="width={w}, height={h}"/><style>html,body{{margin:0;padding:0}}img{{display:block;width:{w}px;height:{h}px}}</style></head><body><div><img src="../i/{k:04}.jpg" alt=""/></div></body></html>')
        if not l:
            raise Erreur("Aucune page de ce livre ne s'ouvre.")
        larges = [(w, h) for _, w, h in l if h > w] or [l[0][1:]]
        w, h = max(set(larges), key=larges.count)
        z.writestr("OEBPS/nav.xhtml", f'<?xml version="1.0" encoding="UTF-8"?><!DOCTYPE html><html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops"><head><title>{titre}</title></head><body><nav epub:type="toc"><ol><li><a href="p/0001.xhtml">{titre}</a></li></ol></nav></body></html>')
        z.writestr("OEBPS/toc.ncx", f'<?xml version="1.0" encoding="UTF-8"?><ncx version="2005-1" xmlns="http://www.daisy.org/z3986/2005/ncx/"><head><meta name="dtb:uid" content="{ident}"/></head><docTitle><text>{titre}</text></docTitle><navMap><navPoint id="n1" playOrder="1"><navLabel><text>{titre}</text></navLabel><content src="p/0001.xhtml"/></navPoint></navMap></ncx>')
        z.writestr("OEBPS/content.opf", f'''<?xml version="1.0" encoding="UTF-8"?>
<package version="3.0" unique-identifier="id" xmlns="http://www.idpf.org/2007/opf" prefix="rendition: http://www.idpf.org/vocab/rendition/#"><metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
<dc:identifier id="id">{ident}</dc:identifier><dc:title>{titre}</dc:title><dc:language>{langue}</dc:language>{"".join(f"<dc:creator>{escape(a)}</dc:creator>" for a in auteurs)}
<meta property="dcterms:modified">2026-01-01T00:00:00Z</meta><meta name="cover" content="i1"/><meta name="fixed-layout" content="true"/><meta name="original-resolution" content="{w}x{h}"/><meta name="book-type" content="comic"/><meta name="primary-writing-mode" content="horizontal-{'rl' if rtl else 'lr'}"/><meta name="zero-gutter" content="true"/><meta name="zero-margin" content="true"/>
<meta property="rendition:layout">pre-paginated</meta><meta property="rendition:orientation">auto</meta><meta property="rendition:spread">landscape</meta></metadata>
<manifest><item id="nav" href="nav.xhtml" properties="nav" media-type="application/xhtml+xml"/><item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>{"".join(f'<item id="i{k}" href="i/{k:04}.jpg" media-type="image/jpeg"{" properties=" + chr(34) + "cover-image" + chr(34) if k == 1 else ""}/><item id="p{k}" href="p/{k:04}.xhtml" media-type="application/xhtml+xml"/>' for k, _, _ in l)}</manifest>
<spine toc="ncx" page-progression-direction="{'rtl' if rtl else 'ltr'}">{"".join(f'<itemref idref="p{k}"/>' for k, _, _ in l)}</spine></package>''')


def maigrir(p, dest, limite):
    """Un EPUB illustré dont on réduit seulement les images, pour qu'il passe par e-mail. Le texte ne change pas."""
    try:
        with bornes.ouvrir(p) as z, zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as s:
            noms = [i for i in z.infolist() if not i.is_dir()]
            if sum(i.file_size for i in noms) > 1_500_000_000 or len(noms) > 20_000:
                raise Erreur("Ce livre est trop lourd pour un e-mail.")
            for i in sorted(noms, key=lambda i: i.filename != "mimetype"):
                if i.file_size > 80_000_000:
                    raise Erreur("Ce livre est trop lourd pour un e-mail.")
                o, e = bornes.lire(z, i), i.filename.lower().rsplit(".", 1)[-1]
                if e in ("jpg", "jpeg") and len(o) > 60_000:
                    try:
                        t = tailler(o, 1448, 62)
                        o = t[0][0] if len(t) == 1 and len(t[0][0]) < len(o) else o
                    except (Erreur, OSError, ValueError, SyntaxError, Image.DecompressionBombError):
                        pass
                elif e == "png" and len(o) > 60_000:
                    try:
                        with Image.open(io.BytesIO(o), formats=FORMATS) as im:
                            if im.width * im.height <= GRANDE and im.mode in ("RGB", "L", "P") and "transparency" not in im.info:
                                im = im.convert("L" if im.mode == "L" or allege.gris(im) else "RGB")
                                im.thumbnail((1264, 1448), Image.LANCZOS)
                                b = io.BytesIO()
                                im.quantize(16 if im.mode == "L" else 96).save(b, "PNG", optimize=True)
                                o = b.getvalue() if b.tell() < len(o) else o
                    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
                        pass
                s.writestr(i.filename, o, zipfile.ZIP_STORED if i.filename == "mimetype" or e in ("jpg", "jpeg", "png") else zipfile.ZIP_DEFLATED)
    except (zipfile.BadZipFile, zlib.error, OSError, RuntimeError, NotImplementedError, EOFError):
        raise Erreur("Ce livre est abîmé.")
    if dest.stat().st_size > limite:
        raise Erreur("Ce livre est trop lourd pour un e-mail, même allégé.")
    return [(dest, "")]
