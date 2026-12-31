"""Ce qu'un fichier venu d'ailleurs a le droit de coûter : une page qui annonce cent kilo-octets et en rend deux milliards, une image plus grande que la mémoire, un nom qui n'en finit pas."""
import io
import zipfile

from PIL import Image

SURES = (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)  # les autres compressions se déplient d'un bloc, rien ne les arrête en route
TABLE = 16_000_000  # la liste des fichiers d'une archive : deux cent mille noms, une BD en a cent
FORMATS = ("JPEG", "PNG", "WEBP", "GIF", "AVIF", "BMP")
GRANDE, PIXELS = 120_000_000, 40_000_000  # ce que l'on ouvre, et ce que l'on dessine en entier : un JPEG s'ouvre déjà réduit


def ouvrir(p):
    """L'archive, sans lire une table démesurée."""
    with open(p, "rb") as f:
        fin = zipfile._EndRecData(f)
    if fin and fin[zipfile._ECD_SIZE] > TABLE:
        raise zipfile.BadZipFile("trop de fichiers dans cette archive")
    return zipfile.ZipFile(p)


def lire(z, i, maxi=80_000_000):
    """Un fichier de l'archive, jamais plus gros que ce qu'il annonce."""
    i = i if isinstance(i, zipfile.ZipInfo) else z.getinfo(i)
    if i.file_size > maxi:
        raise zipfile.BadZipFile("fichier trop gros")
    if i.compress_type not in SURES:
        raise NotImplementedError("compression inhabituelle")
    with z.open(i) as f:
        return f.read(i.file_size + 1)


def parcourir(z, i):
    """Le lire en entier par morceaux, pour savoir s'il est intact, sans rien garder."""
    if i.compress_type not in SURES:
        raise NotImplementedError("compression inhabituelle")
    with z.open(i) as f:
        while f.read(1 << 20):
            pass


def image(b, maxi=GRANDE):
    """L'image, pas encore dessinée."""
    i = Image.open(io.BytesIO(b or b""), formats=FORMATS)
    if i.width * i.height > maxi:
        raise ValueError("image trop grande")
    return i


def tenable(i):
    """Après l'avoir réduite à l'ouverture quand c'est possible : tient-elle en mémoire, dessinée en entier ?"""
    if i.width * i.height > PIXELS:
        raise ValueError("image trop grande")
    return i
