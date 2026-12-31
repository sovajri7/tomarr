"""Lecture minimale d'un .torrent ou d'un lien magnet."""
import base64
import hashlib
import re
from urllib.parse import parse_qs, urlparse


def _lire(b, i, prof=0):
    if prof > 60:
        raise ValueError("torrent illisible")
    c = b[i:i + 1]
    if c == b"i":
        f = b.index(b"e", i)
        return int(b[i + 1:f]), f + 1
    if c == b"l":
        i, r = i + 1, []
        while b[i:i + 1] != b"e":
            v, i = _lire(b, i, prof + 1)
            r.append(v)
        return r, i + 1
    if c == b"d":
        i, r = i + 1, {}
        while b[i:i + 1] != b"e":
            k, i = _lire(b, i, prof + 1)
            d = i
            r[k], i = _lire(b, i, prof + 1)
            if k == b"info" and prof == 0:
                r[b"__info"] = b[d:i]
        return r, i + 1
    if c.isdigit():
        p = b.index(b":", i)
        n = int(b[i:p])
        if p + 1 + n > len(b):
            raise ValueError("torrent tronqué")
        return b[p + 1:p + 1 + n], p + 1 + n
    raise ValueError("torrent illisible")


def _txt(x):
    return x.decode("utf-8", "replace") if isinstance(x, bytes) else str(x)


def lire(octets):
    d, _ = _lire(octets, 0)
    info = d[b"info"]
    brut = d[b"__info"]
    if b"pieces" in info:
        h = hashlib.sha1(brut).hexdigest()
    else:
        h = hashlib.sha256(brut).hexdigest()[:40]
    nom = _txt(info.get(b"name.utf-8") or info[b"name"])
    if b"files" in info:
        fichiers = [{"index": i, "nom": "/".join([nom] + [_txt(p) for p in (f.get(b"path.utf-8") or f[b"path"])]),
                     "taille": f[b"length"], "bourrage": b"p" in (f.get(b"attr") or b"")}
                    for i, f in enumerate(info[b"files"])]
    elif b"length" in info:
        fichiers = [{"index": 0, "nom": nom, "taille": info[b"length"], "bourrage": False}]
    else:
        fichiers = []
    if len(fichiers) > 60_000 or any(not isinstance(f["taille"], int) or f["taille"] < 0 or any(len(m) > 500 for m in f["nom"].split("/")) for f in fichiers):
        raise ValueError("torrent illisible")  # aucun disque n'accepte un nom pareil
    return {"hash": h, "nom": nom, "fichiers": fichiers}


def hash_magnet(lien):
    if re.search(r"[\s\x00-\x1f\x7f]", lien) or len(lien) > 8000:
        raise ValueError("lien magnet illisible")
    for x in parse_qs(urlparse(lien).query).get("xt", []):
        if m := re.fullmatch(r"urn:btih:([0-9a-fA-F]{40})", x):
            return m[1].lower()
        if m := re.fullmatch(r"urn:btih:([A-Za-z2-7]{32})", x):
            return base64.b32decode(m[1].upper()).hex()
    raise ValueError("lien magnet sans identifiant")
