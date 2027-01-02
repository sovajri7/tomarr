"""Quelle couverture donner à un tome qu'on range ? Le catalogue se trompe parfois d'édition, Grimmory rapporte parfois le coffret
et la première page du fichier n'est pas toujours la couverture : deux images qui se ressemblent ont raison."""
import io
import logging
import re
import zipfile
import zlib

import httpx
from PIL import Image, ImageChops, ImageFilter, ImageStat

from . import bornes, fichiers, reseau
from .logos import nature
from .sources import IMAGES as CATALOGUES

journal = logging.getLogger("uvicorn.error")
NETTE = 450  # points de large : en dessous, une couverture est floue sur un écran d'aujourd'hui
DESSIN = 0.4  # deux éditions du même tome, avec un autre titre écrit autrement
PAREIL = 0.6  # relevé sur mille tomes : le même dessin dépasse 0,6 même avec un autre logo, deux dessins différents restent sous 0,4


def dimensions(b):
    try:
        return bornes.image(b).size
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        return 0, 0


def forme(b):
    """La hauteur pour une largeur de un. 0 : ce n'est pas une image."""
    l, h = dimensions(b)
    return h / l if l else 0


def nette(b):
    """Assez grande, et de la forme d'une couverture : ni bandeau, ni bout de bande verticale, ni photo d'un coffret."""
    l, h = dimensions(b)
    return l >= NETTE and 1.15 * l <= h <= 1.85 * l and not objet(b)


# ---------- des bords propres ----------
MARGE = .032  # d'un bord de papier autour de l'image, en part de la largeur


def _ligne(i, cote, k):
    l, h = i.size
    return i.crop({"g": (k, 0, k + 1, h), "d": (l - 1 - k, 0, l - k, h), "h": (0, k, l, k + 1), "b": (0, h - 1 - k, l, h - k)}[cote])


def _plein(i, cote, k):
    """Derrière la bande de ce bord, l'image occupe toute la longueur : quelques lettres sur un fond blanc ne suffisent pas."""
    r, v, b = ImageChops.difference(_ligne(i, cote, 0), _ligne(i, cote, k + 2)).split()
    return ImageStat.Stat(ImageChops.lighter(ImageChops.lighter(r, v), b).point(lambda x: 255 * (x > 12))).mean[0] > 150  # six points sur dix


def _bande(i, cote, maxi):
    """L'épaisseur, en points, d'une bande unie collée à ce bord. 0 : aucune, ou bien trop large pour être un défaut."""
    l, h = i.size
    long = l if cote in "gd" else h
    voir = lambda k: ((s := ImageStat.Stat(_ligne(i, cote, k))).mean, max(s.stddev))
    teinte, ecart = voir(0)
    if ecart > 9 or not (min(teinte) > 232 or max(teinte) < 22):
        return 0
    for k in range(1, int(long * maxi) + 3):
        m, e = voir(k)
        if e > 9 or max(abs(a - b) for a, b in zip(m, teinte)) > 7:
            return k if k <= long * maxi else 0
    return 0


def _filet(i, cote):
    """(épaisseur, teinte) du reste de recadrage collé à ce bord : quelques points tout blancs ou tout noirs, puis l'image sur toute la longueur. Épaisseur -1 : c'est le fond ou le cadre de la couverture, plus large ou repris plus loin."""
    l, h = i.size
    maxi = max(2, round((l if cote in "gd" else h) * .012))

    def ton(k):
        s = ImageStat.Stat(_ligne(i, cote, k))
        m, e = s.mean, max(s.stddev)
        return "noir" if max(m) < 62 and e < 34 else "blanc" if min(m) > 228 and e < 24 else ""

    def part(k):
        r, v, b = ImageChops.difference(_ligne(i, cote, 0), _ligne(i, cote, k)).split()
        return ImageStat.Stat(ImageChops.lighter(ImageChops.lighter(r, v), b).point(lambda x: 255 * (x > 40))).mean[0] / 255
    if not (t := ton(0)):
        return 0, ""
    k = 1
    while k <= maxi and ton(k) == t:
        k += 1
    return (k if k <= maxi and part(k + 1) > .66 and min(part(k + 4), part(k + 9), part(k + 16)) > .55 else -1), t


def _sans_filets(i):
    (l, h), f = i.size, [_filet(i, c) for c in "gdhb"]
    fond = {t for e, t in f if e < 0}  # une couverture blanche ou noire garde ses bords de cette teinte, sauf un trait d'un point ou deux
    g, d, a, b = (e + 1 if 0 < e < 3 or e > 0 and t not in fond else 0 for e, t in f)
    return i.crop((g, a, l - d, h - b)) if g or d or a or b else i


def sans_bandes(i):
    """La couverture sans ce qui traîne sur ses bords : les bandes face à face, puis le filet d'un seul côté."""
    return _sans_filets(_sans_paires(i)) if i.size[0] >= 200 and i.size[1] >= 250 else i


def _sans_paires(i):
    """Deux fines bandes unies face à face, blanches ou noires : le reste d'une image recadrée de travers. Sur quatre côtés, c'est la marge du scan si elle est partout la même et si l'image commence juste derrière."""
    l, h = i.size
    g, d, a, b = (_bande(i, c, MARGE if c in "gd" else MARGE * l / h) for c in "gdhb")
    if g and d and a and b:
        if max(g, d, a, b) - min(g, d, a, b) > max(3, l * .007) or not all(_plein(i, c, k) for c, k in zip("gdhb", (g, d, a, b))):
            return i  # un cadre dessiné, ou une couverture au fond blanc
        return i.crop((g + 1, a + 1, l - d - 1, h - b - 1))
    if g and d and not a and not b and l * .003 <= min(g, d) and max(g, d) <= l * .017 and abs(g - d) <= max(2, l * .004):
        return i.crop((g + 1, 0, l - d - 1, h))
    if a and b and not g and not d and h * .003 <= min(a, b) and max(a, b) <= h * .017 and abs(a - b) <= max(2, h * .004):
        return i.crop((0, a + 1, l, h - b - 1))
    return i


def propre(b):
    """La même couverture sans ces bandes. Rendue telle quelle quand il n'y a rien à ôter."""
    try:
        i = bornes.image(b, bornes.PIXELS).convert("RGB")
        r = sans_bandes(i)
        if r is i:
            return b
        s = io.BytesIO()
        r.save(s, "JPEG", quality=94, subsampling=0)
        return s.getvalue()
    except (OSError, ValueError, SyntaxError, TypeError, Image.DecompressionBombError):
        return b


def _petite(b):
    try:
        i = bornes.image(b)
        i.draft("RGB", (120, 180))
        return bornes.tenable(i).convert("RGB").resize((48, 72), Image.BOX)
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        return None


def objet(b):
    """La photo d'un coffret posé sur du blanc : rien sur le dixième du haut, ni sur celui du bas, et une masse pleine entre les deux. « Une femme entre nous », toute blanche, n'a que des lettres et un visage."""
    if not (i := _petite(b)):
        return False
    v, bord = i.tobytes(), 48 * 3 * 7
    if min(v[:bord]) <= 245 or min(v[-bord:]) <= 245 or min(v) >= 200:
        return False
    m = [min(v[k:k + 3]) < 235 for k in range(0, len(v), 3)]
    haut, large = [y for y in range(72) if any(m[48 * y:48 * y + 48])], [x for x in range(48) if any(m[x::48])]
    return sum(m) > .6 * (haut[-1] - haut[0] + 1) * (large[-1] - large[0] + 1)


def planche(b):
    """Une page de l'histoire plutôt qu'une couverture : du noir sur du blanc, sans couleur."""
    if not (i := _petite(b)):
        return False
    v = i.tobytes()
    blancs = sum(min(v[k:k + 3]) > 235 for k in range(0, len(v), 3)) * 3 / len(v)
    return blancs > .25 and ImageStat.Stat(i.convert("HSV")).mean[1] < 14


def reduire(b, large, leger=250_000, qualite=82):
    """La même image, pas plus large que l'écran ne la montre, et sans bandes sur les bords. Rendue telle quelle si elle est déjà légère et propre."""
    try:
        i = bornes.image(b)
        petite = i.size[0] <= large * 1.1 and len(b) < leger
        i.draft("RGB", (large, large * 2))
        i = bornes.tenable(i).convert("RGB")
        r = sans_bandes(i)
        if petite and r is i:
            return b
        r.thumbnail((large, large * 3), Image.LANCZOS)
        s = io.BytesIO()
        r.save(s, "WEBP", quality=qualite, method=4)
        return s.getvalue()
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        return b


def lisible(b):
    """L'image si tout le monde sait la lire, sinon la même en JPEG. None : ce n'est pas une image."""
    if nature(b or b"") in ("image/jpeg", "image/png", "image/webp"):
        return b
    try:
        s = io.BytesIO()
        bornes.image(b, bornes.PIXELS).convert("RGB").save(s, "JPEG", quality=92)
        return s.getvalue()
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        return None


def empreinte(b, mini=120):
    """L'allure générale d'une image, ou None si ce n'est pas une couverture. Les bords ne comptent pas : ils changent d'un tirage à l'autre.
    Chaque couleur est ramenée à sa moyenne : deux couvertures rouges ne sont pas la même couverture."""
    try:
        i = bornes.image(b)
        i.draft("RGB", (300, 450))
        l, h = bornes.tenable(i).size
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


def teinte(b):
    """Sa couleur moyenne. Les vingt et une couvertures d'« Assassination Classroom » montrent le même visage, chacune dans la sienne."""
    i = _petite(b)
    return tuple(ImageStat.Stat(i).mean) if i else None


def unie(b):
    """Presque d'une seule couleur, avec quelques mots : « Bonne nuit Punpun » sans son dessin verni. Une telle image ne remplace pas une vraie couverture."""
    i = _petite(b)
    return not i or max(ImageStat.Stat(i).stddev) < 14


def meme_image(a, b):
    """La même image à peu de chose près, couleurs comprises. `a`, `b` : (empreinte, teinte)."""
    return bool(a[0] and b[0]) and ressemblance(a[0], b[0]) >= .95 and max(abs(x - y) for x, y in zip(a[1], b[1])) < 14


def ressemblance(a, b):
    """De 0, rien à voir, à 1, la même image."""
    return sum(x * y for x, y in zip(a, b)) / len(a) if a and b else 0


def pareilles(a, b):
    return ressemblance(a, b) >= PAREIL


def _eclat(i):
    """La force des couleurs, plus l'écart entre ce qu'il y a de plus sombre et de plus clair."""
    g = i.convert("L").histogram()
    bout = lambda l: next(k for k in range(256) if sum(l[:k + 1]) > sum(l) / 50)
    return ImageStat.Stat(i.convert("HSV")).mean[1] + 255 - bout(g[::-1]) - bout(g)


def _accorder(i, j):
    """`i` sous la lumière de `j`, ton par ton : deux prises de la même image n'ont jamais la même."""
    r = []
    for a, b in zip(i.split(), j.split()):
        ha, hb, t, k, ca, cb = a.histogram(), b.histogram(), [], 0, 0, b.histogram()[0]
        for x in ha:
            ca += x
            while cb < ca - x / 2 and k < 255:
                k += 1
                cb += hb[k]
            t.append(k)
        r.append(a.point(t))
    return Image.merge("RGB", r)


def plus_franche(page, autre):
    """La page du fichier montre-t-elle la même couverture, en plus franc ? Le catalogue n'en a parfois qu'une photo grise. Carreau par carreau, à quelques points près :
    un titre resté en japonais ou l'étiquette d'une bibliothèque n'occupent qu'un coin, et ce n'est plus la même. Relevé sur 2 468 tomes : 121 oui, tous justes."""
    try:
        p, a = (bornes.image(x, bornes.PIXELS).convert("RGB") for x in (propre(page), autre))
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        return False
    if p.width < min(700, a.width):
        return False
    p, a = (i.resize((160, 240), Image.BOX) for i in (p, a))
    if _eclat(p) - _eclat(a) < 20:
        return False
    a, ecart = a.filter(ImageFilter.BoxBlur(1)), None
    p = _accorder(p.filter(ImageFilter.BoxBlur(1)), a)
    for x in range(-5, 6):
        for y in range(-5, 6):
            d = ImageChops.difference(a, ImageChops.offset(p, x, y)).resize((16, 24), Image.BOX)
            ecart = d if ecart is None else ImageChops.darker(ecart, d)
    r, v, b = ecart.split()
    ecart = ImageChops.lighter(ImageChops.lighter(r, v), b)
    return max(ecart.crop((1, 1, 15, 23)).tobytes()) <= 22 and max(ecart.tobytes()) <= 26


def taille(u, large):
    """La même image en petit pour comparer, ou en grand pour la garder."""
    u = re.sub(r"/\d+x\d+bb", "/1200x1800bb" if large else "/300x450bb", u)
    return u.replace("_SCLZZZZZZZ_", "_SL1500_") if large else u


def prendre(u):
    if not u or not u.startswith("https://") or not ("." + httpx.URL(u).host).endswith(CATALOGUES):
        return None
    for _ in range(2):
        try:
            etat, _, b = reseau.prendre(u, headers=entetes(u))
            if etat == 200:
                return b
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
        with bornes.ouvrir(p) as z:
            l = sorted((n for n in z.namelist() if fichiers.utile(n) and fichiers.ext(n) in fichiers.EXT_IMAGE), key=fichiers.ordre)
            return [bornes.lire(z, n) for n in l[:combien] if z.getinfo(n).file_size < fichiers.PAGE]
    except (OSError, zipfile.BadZipFile, zlib.error, NotImplementedError, RuntimeError):
        return []


def premiere_page(p):
    return next(iter(pages(p)), None)


def etrangere(u):
    """L'image vient-elle d'une édition étrangère ? L'ISBN écrit dans l'adresse le dit : 978-2 et 979-10 sont français."""
    m = re.search(r"/(97[89]\d{10})[^/]*/\d+x\d+", u or "")
    return bool(m) and not m[1].startswith(("9782", "97910"))


def confirmee(page, temoins):
    """La première page du fichier est-elle bien la couverture de ce tome ? Il faut qu'une image venue d'ailleurs montre le même dessin."""
    return nette(page) and not planche(page) and bool(e := empreinte(page)) and any(pareilles(e, empreinte(b, 60)) for b in temoins)


def choisir(catalogue, trouvee, fichier, temoins=lambda: ()):
    """L'adresse de la couverture à donner à Grimmory, ou None pour lui laisser la première page du fichier. Une miniature, même juste, ne vaut pas l'image nette du fichier.
    `temoins` : d'autres images du même tome, prises seulement quand le catalogue et le fichier se contredisent. Celle que le fichier porte a raison dès qu'une seule la confirme."""
    dedans = pages(fichier, 4)
    cb, tb, pb = prendre(taille(catalogue, True)) if catalogue else None, prendre(trouvee) if trouvee else None, dedans[0] if dedans else None
    c, t, p = empreinte(cb, 60), empreinte(tb, 60), empreinte(pb)
    vues = [e for b in dedans if (e := empreinte(b))]
    portee = lambda e: any(pareilles(e, x) for x in vues)
    ternie = lambda b: nette(pb) and plus_franche(pb, b)
    if etrangere(catalogue) and ressemblance(c, p) >= DESSIN and nette(pb):
        return None  # le même dessin, avec le titre français
    catalogue = taille(catalogue, True) if c else None
    if portee(c):
        if nette(cb):
            return None if ternie(cb) else catalogue
        if pareilles(c, t) and nette(tb):
            return None if ternie(tb) else trouvee
        if pareilles(c, p) and nette(pb):
            return None
    elif portee(t) and (nette(tb) or pareilles(t, p) and nette(pb)):
        return trouvee if nette(tb) and not ternie(tb) else None
    elif (c or t) and p and nette(pb) and not planche(pb) and confirmee(pb, temoins()):
        return None  # deux séries du même nom, une réédition : le fichier porte la sienne
    elif pareilles(c, t) and (nette(cb) or nette(tb)):
        return catalogue if nette(cb) else trouvee
    elif c and nette(cb):
        return catalogue
    elif t and not p and nette(tb):
        return trouvee
    if p and nette(pb):
        return None
    return max(((dimensions(b)[0], u) for b, u, e in ((cb, catalogue, c), (tb, trouvee, t), (pb, None, p)) if e), key=lambda x: x[0], default=(0, None))[1]
