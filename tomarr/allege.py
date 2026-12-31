"""Des volumes qui s'ouvrent vite : pages trop lourdes recompressées, mangas en EPUB ou PDF d'images changés en CBZ."""
import contextlib
import io
import os
import posixpath
import re
import threading
import urllib.parse
import zipfile
import zlib
from concurrent.futures import ThreadPoolExecutor

from lxml import etree
from PIL import Image, ImageChops

from . import base, bornes

LOURD, PETITE = 1_000_000, 350_000   # moyenne par page au-delà de laquelle on allège ; page qu'on laisse toujours tranquille
HAUT, QUALITE = 2200, 82
XML = etree.XMLParser(resolve_entities=False, no_network=True, recover=True, huge_tree=False)
PIXELS = 60_000_000  # une page plus grande reste telle quelle : ouverte, elle remplirait la mémoire
Image.MAX_IMAGE_PIXELS = bornes.GRANDE
_grande = threading.Lock()


def voulu(tailles):
    return bool(tailles) and base.lire("confort")["alleger"] and sum(tailles) / len(tailles) > LOURD


def gris(i):
    """Une page en noir et blanc enregistrée en couleurs : l'écart entre ses canaux est nul ou presque."""
    r, v, b = i.convert("RGB").resize((160, 220)).split()
    return max(ImageChops.difference(r, v).getextrema()[1], ImageChops.difference(v, b).getextrema()[1]) <= 10


def page(nom, o):
    """(nom, octets) allégés, ou l'original si on n'y gagne pas ou si l'image ne se lit pas."""
    if len(o) < PETITE:
        return nom, o
    garde = contextlib.nullcontext()
    try:
        with bornes.image(o) as i:
            if i.width * i.height > PIXELS or getattr(i, "n_frames", 1) > 1:
                return nom, o
            if i.width * i.height > 25_000_000:
                garde = _grande  # les très grandes passent une par une
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        return nom, o
    with garde:
        return _reduite(nom, o)


def _reduite(nom, o):
    try:
        with bornes.image(o, PIXELS) as i:
            i.load()
            icc = i.info.get("icc_profile")
            if i.mode in ("RGBA", "LA", "PA") or i.mode == "P" and "transparency" in i.info:
                i = i.convert("RGBA")
                f = Image.new("RGB", i.size, "white")
                f.paste(i, mask=i.getchannel("A"))
                i = f
            nb = i.mode in ("L", "1", "I;16") or gris(i)
            i = i.convert("L" if nb else "RGB")
            if i.height > i.width * 2.5:
                pass  # une bande de webtoon garde sa taille
            elif i.height > HAUT and i.width < i.height * 1.2:
                i = i.resize((round(i.width * HAUT / i.height), HAUT), Image.LANCZOS)
            elif i.width > HAUT * 1.45 and i.width >= i.height * 1.2:  # double page
                i = i.resize((round(HAUT * 1.45), round(i.height * HAUT * 1.45 / i.width)), Image.LANCZOS)
            s = io.BytesIO()
            i.save(s, "JPEG", quality=QUALITE, optimize=True, subsampling=-1 if nb else 0, **({"icc_profile": icc} if icc and not nb else {}))
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        return nom, o
    n = s.getvalue()
    return (re.sub(r"\.\w+$", ".jpg", nom), n) if len(n) < len(o) * 0.8 else (nom, o)


def pages(suite, alleger=True):
    """Passe [(nom, octets)] en revue, quatre pages à la fois, sans jamais donner deux fois le même nom."""
    noms, lot = set(), []

    def rendre(lot):
        for (nom, o), (nn, x) in zip(lot, ex.map(lambda p: page(*p), lot) if alleger else lot):
            while nn.lower() in noms:
                nn = re.sub(r"(\.\w+)?$", r"_\1", nn, count=1)
            noms.add(nn.lower())
            yield nn, x
    with ThreadPoolExecutor(4) as ex:
        for p in suite:
            lot.append(p)
            if len(lot) == 8:
                yield from rendre(lot)
                lot = []
        yield from rendre(lot)


# ---------- EPUB et PDF faits d'images ----------
def _epub(p):
    """Les images d'un EPUB sans texte, dans l'ordre de lecture ; None si c'est un vrai texte."""
    with bornes.ouvrir(p) as z:
        noms = set(z.namelist())
        petit = lambda n: bornes.lire(z, n) if z.getinfo(n).file_size < 5_000_000 else b""
        x = lambda n: etree.fromstring(petit(n), XML)
        opf = next(e.get("full-path") for e in x("META-INF/container.xml").iter() if str(e.tag).endswith("}rootfile"))
        r, dossier = x(opf), posixpath.dirname(opf)
        ids = {e.get("id"): urllib.parse.unquote(e.get("href") or "") for e in r.iter() if str(e.tag).endswith("}item")}
        l, texte, vus = [], 0, set()
        for e in r.iter():
            if not str(e.tag).endswith("}itemref") or not (h := ids.get(e.get("idref"))):
                continue
            d = posixpath.normpath(posixpath.join(dossier, h))
            if d not in noms:
                return None
            doc = etree.fromstring(petit(d), etree.HTMLParser(no_network=True, recover=True))
            if doc is None:
                continue
            corps = doc.find(".//body")
            texte += len(re.sub(r"\s+", "", "".join(corps.itertext()))) if corps is not None else 0
            for i in doc.iter("img", "image"):
                s = i.get("src") or i.get("href") or i.get("xlink:href") or i.get("{http://www.w3.org/1999/xlink}href")
                n = s and posixpath.normpath(posixpath.join(posixpath.dirname(d), urllib.parse.unquote(s)))
                if n in noms and n not in vus:
                    vus.add(n)
                    l.append(n)
        if len(l) < 10 or texte > 60 * len(l):
            return None
        tailles = [(n, z.getinfo(n).file_size) for n in l]
        if max(t for _, t in tailles) > 80_000_000:
            return None
    ouvert = bornes.ouvrir(p)
    return tailles, lambda n: bornes.lire(ouvert, n)


def _pdf(p):
    """Un PDF dont chaque page n'est qu'une image pleine page, sans texte par-dessus ; None sinon."""
    import pikepdf
    d = pikepdf.open(p)
    l = []
    for k, g in enumerate(d.pages):
        im = list(g.get_images().values()) if hasattr(g, "get_images") else list(g.images.values())
        r = g.obj.get("/Resources") or {}
        if len(im) != 1 or r.get("/Font") or int(g.obj.get("/Rotate") or 0) % 360:
            d.close()
            return None
        if int(im[0].Width) * int(im[0].Height) > PIXELS:
            d.close()
            return None
        x0, y0, x1, y1 = (float(v) for v in g.mediabox)
        if abs((x1 - x0) / (y1 - y0) / (int(im[0].Width) / int(im[0].Height)) - 1) > 0.04:
            d.close()
            return None
        l.append((k, im[0]))
    if len(l) < 10:
        d.close()
        return None

    def lire(k):
        i, _ = l[k][1], d  # sans « d » ici, le PDF serait refermé avant qu'on lise ses images
        im, m = pikepdf.PdfImage(i).as_pil_image(), i.get("/SMask")
        if m is not None:
            m = pikepdf.PdfImage(m).as_pil_image().convert("L").resize(im.size)
            m = None if m.getextrema() == (255, 255) else m
        if m is None and re.fullmatch(r"\W*/DCTDecode\W*", str(i.get("/Filter")).replace("pikepdf.Array", "")) and im.mode in ("L", "RGB"):
            return i.read_raw_bytes()  # l'image est déjà un JPEG : inutile de l'abîmer
        if m is not None:
            f = Image.new("RGB", im.size, "white")
            f.paste(im.convert("RGB"), mask=m)
            im = f
        s = io.BytesIO()
        im = im.convert("L" if im.mode in ("1", "L") or gris(im) else "RGB")
        im.save(s, "JPEG", quality=90, optimize=True, subsampling=0 if im.mode == "RGB" else -1)
        return s.getvalue()
    return [(k, len(i.read_raw_bytes())) for k, i in l], lire


def en_cbz(source, dest, info):
    """Écrit le CBZ si ce livre n'est fait que d'images. `info(n)` rend le ComicInfo. Rend le nombre de pages, ou 0."""
    try:
        r = (_epub if str(source).lower().endswith(".epub") else _pdf)(source)
    except Exception:  # un fichier bancal suit le chemin habituel
        return 0
    if not r:
        return 0
    l, lire = r
    def suite():
        for k, (n, _) in enumerate(l, 1):
            o = lire(n)
            with bornes.image(o) as i:
                e = {"JPEG": "jpg", "MPO": "jpg", "PNG": "png", "WEBP": "webp", "GIF": "gif"}[i.format]
            yield f"{k:03}.{e}", o
    try:
        with zipfile.ZipFile(dest, "w", zipfile.ZIP_STORED, allowZip64=True) as z:
            for n, o in pages(suite(), voulu([t for _, t in l])):
                z.writestr(n, o)
            z.writestr("ComicInfo.xml", info(len(l)))
    except (KeyError, OSError, ValueError, RuntimeError, zlib.error, zipfile.BadZipFile):
        if os.path.exists(dest):
            os.unlink(dest)
        return 0
    return len(l)
