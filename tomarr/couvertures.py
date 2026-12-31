"""Quelle couverture donner à un tome qu'on range ? Le catalogue se trompe parfois d'édition, Grimmory rapporte parfois le coffret
et la première page du fichier n'est pas toujours la couverture : deux images qui se ressemblent ont raison."""
import io
import logging
import re
import zipfile

import httpx
from PIL import Image

from . import fichiers
from .logos import nature
from .sources import IMAGES as CATALOGUES

journal = logging.getLogger("uvicorn.error")
NETTE = 450  # points de large : en dessous, une couverture est floue sur un écran d'aujourd'hui
PAREIL = 0.6  # relevé sur mille tomes : le même dessin dépasse 0,6 même avec un autre logo, deux dessins différents restent sous 0,4


def dimensions(b):
    try:
        return Image.open(io.BytesIO(b or b"")).size
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        return 0, 0


def nette(b):
    """Assez grande, et de la forme d'une couverture : ni bandeau, ni bout de bande verticale."""
    l, h = dimensions(b)
    return l >= NETTE and 1.15 * l <= h <= 1.85 * l


def reduire(b, large, leger=250_000):
    """La même image, pas plus large que l'écran ne la montre. Rendue telle quelle si elle est déjà légère."""
    try:
        i = Image.open(io.BytesIO(b))
        if i.size[0] <= large * 1.1 and len(b) < leger:
            return b
        i.draft("RGB", (large, large * 2))
        i = i.convert("RGB")
        i.thumbnail((large, large * 3), Image.LANCZOS)
        s = io.BytesIO()
        i.save(s, "WEBP", quality=84, method=4)
        return s.getvalue()
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        return b


def lisible(b):
    """L'image si tout le monde sait la lire, sinon la même en JPEG. None : ce n'est pas une image."""
    if nature(b or b"") in ("image/jpeg", "image/png", "image/webp"):
        return b
    try:
        s = io.BytesIO()
        Image.open(io.BytesIO(b or b"")).convert("RGB").save(s, "JPEG", quality=92)
        return s.getvalue()
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        return None


def empreinte(b, mini=120):
    """L'allure générale d'une image, ou None si ce n'est pas une couverture. Les bords ne comptent pas : ils changent d'un tirage à l'autre.
    Chaque couleur est ramenée à sa moyenne : deux couvertures rouges ne sont pas la même couverture."""
    try:
        i = Image.open(io.BytesIO(b or b""))
        i.draft("RGB", (300, 450))
        l, h = i.size
        if min(l, h) < mini or l > h * 1.15:
            return None
        i = i.convert("RGB")
        l, h = i.size
        v = i.crop((int(l * .04), int(h * .04), int(l * .96), int(h * .96))).resize((12, 18), Image.LANCZOS).tobytes()
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        return None
    m = [sum(v[k::3]) * 3 / len(v) for k in range(3)]
    v = [x - m[k % 3] for k, x in enumerate(v)]
    e = (sum(x * x for x in v) / len(v)) ** 0.5
    return [x / e for x in v] if e > 4 else None  # une page blanche ne ressemble à rien


def ressemblance(a, b):
    """De 0, rien à voir, à 1, la même image."""
    return sum(x * y for x, y in zip(a, b)) / len(a) if a and b else 0


def pareilles(a, b):
    return ressemblance(a, b) >= PAREIL


def taille(u, large):
    """La même image en petit pour comparer, ou en grand pour la garder."""
    u = re.sub(r"/\d+x\d+bb", "/1200x1800bb" if large else "/300x450bb", u)
    return u.replace("_SCLZZZZZZZ_", "_SL1500_") if large else u


def prendre(u):
    if not u or not u.startswith("https://") or not ("." + httpx.URL(u).host).endswith(CATALOGUES):
        return None
    for _ in range(2):
        try:
            r = httpx.get(u, timeout=12, follow_redirects=True, headers=entetes(u))
            if r.status_code == 200:
                return r.content
        except httpx.HTTPError:
            pass
    return None


def entetes(u):
    """MangaDex veut savoir qui demande, WEBTOON veut savoir de quelle page on vient."""
    h = "." + (httpx.URL(u).host or "")
    return {"User-Agent": "Tomarr/1.0", **({"Referer": "https://www.webtoons.com/"} if h.endswith(".pstatic.net") else {})} if h.endswith((".pstatic.net", ".mangadex.org")) else {}


def pages(p, combien=1):
    """Les premières pages d'un volume. La couverture y est presque toujours, parfois après une page de garde."""
    try:
        with zipfile.ZipFile(p) as z:
            l = sorted((n for n in z.namelist() if fichiers.utile(n) and fichiers.ext(n) in fichiers.EXT_IMAGE), key=fichiers.ordre)
            return [z.read(n) for n in l[:combien] if z.getinfo(n).file_size < fichiers.PAGE]
    except (OSError, zipfile.BadZipFile, NotImplementedError, RuntimeError):
        return []


def premiere_page(p):
    return next(iter(pages(p)), None)


def choisir(catalogue, trouvee, fichier):
    """L'adresse de la couverture à donner à Grimmory, ou None pour lui laisser la première page du fichier. Une miniature, même juste, ne vaut pas l'image nette du fichier."""
    cb, tb, pb = prendre(taille(catalogue, True)) if catalogue else None, prendre(trouvee) if trouvee else None, premiere_page(fichier)
    c, t, p = empreinte(cb, 60), empreinte(tb, 60), empreinte(pb)
    catalogue = taille(catalogue, True) if c else None
    if pareilles(c, p) or pareilles(c, t):
        if nette(cb):
            return catalogue
        if pareilles(c, t) and nette(tb):
            return trouvee
        if pareilles(c, p) and nette(pb):
            return None
    elif pareilles(t, p) and (nette(tb) or nette(pb)):
        return trouvee if nette(tb) else None
    elif c and nette(cb):
        return catalogue
    elif t and not p and nette(tb):
        return trouvee
    if p and nette(pb):
        return None
    return max(((dimensions(b)[0], u) for b, u, e in ((cb, catalogue, c), (tb, trouvee, t), (pb, None, p)) if e), key=lambda x: x[0], default=(0, None))[1]
