"""Les couvertures de tes livres, prêtes d'avance sur le disque : un mur de couvertures n'attend ni Grimmory, ni un calcul.
Une image de 360 points suffit à une étagère, sur l'écran le plus fin d'un téléphone ; elle pèse deux à trois fois moins que l'original réduit pour un grand écran."""
import asyncio
import logging
import os
import re
import secrets
import time

from . import base, bibliotheque, couvertures, grimmory, logos, pose, relais

journal = logging.getLogger("uvicorn.error")
DOSSIER = base.CONFIG / "miniatures"
LARGES = {0: 360, 2: 600, 1: 1000}  # l'étagère, la carte en grand, la page du livre
RE_NOM = re.compile(r"(\d+)-(\d*)-(\d+)")
_main, _sans = {}, {}  # les dernières montrées, et les livres sans couverture


def _chemin(i, edition, g):
    return DOSSIER / f"{i % 100:02d}" / f"{i}-{edition}-{LARGES[g]}"


def adresse(i, edition):
    return f"/api/couverture/{i}?v={edition or 0}"


def _mesurer(i, edition, b):
    """La page connaît sa forme avant de la montrer."""
    l, h = couvertures.dimensions(b)
    if l and relais.aspect(adresse(i, edition)) is None:
        relais._retenir_forme(adresse(i, edition), h / l)


def _entiere(i, edition, c=None):
    """L'image de départ : celle que l'on vient de choisir, sinon celle de Grimmory."""
    if edition and edition == pose.version(i) and (b := pose.image(i)):
        return b
    if c:
        return c.couverture(i) or b""
    with grimmory.Client() as c:
        return c.couverture(i) or b""


def en_main(i, edition, g=0):
    return _main.get((i, edition, g))


def _retenir(cle, r):
    _main[cle] = r
    while len(_main) > 1500:
        _main.pop(next(iter(_main)), None)
    return r


def _garder(p, b, i, g):
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        x = p.with_name(f"{p.name}.{secrets.token_hex(4)}")  # deux personnes devant la même : chacune écrit la sienne, la dernière gagne
        x.write_bytes(b)
        x.replace(p)
        for v in p.parent.glob(f"{i}-*-{LARGES[g]}"):  # l'ancienne couverture du même livre ne resservira pas
            if v != p:
                v.unlink(missing_ok=True)
    except OSError as e:  # disque plein : l'image se montre quand même
        journal.warning("miniature non gardée : %s", type(e).__name__)


def prendre(i, edition="", g=0, c=None):
    """(type, contenu), ou None. `c` : une connexion à Grimmory déjà ouverte."""
    g = g if g in LARGES else 0
    if r := en_main(i, edition, g):
        return r
    if time.time() - _sans.get((i, edition), 0) < 3600:
        return None
    p = _chemin(i, edition, g)
    try:
        b = p.read_bytes()
    except OSError:
        b = None
    if not b:
        try:
            b = couvertures.reduire(_entiere(i, edition, c), LARGES[g], (60_000, 250_000, 110_000)[g], 80 if g else 74)
        except grimmory.Erreur:
            return None  # Grimmory redémarre : on redemandera
        if not logos.nature(b):
            _sans[i, edition] = time.time()
            return None
        _garder(p, b, i, g)
    if not g:
        _mesurer(i, edition, b)
    return _retenir((i, edition, g), (logos.nature(b), b)) if g != 1 else (logos.nature(b), b)


def _a_faire():
    """Les livres dont la miniature manque, les derniers arrivés d'abord."""
    la = {e.name for d in (os.scandir(DOSSIER) if DOSSIER.is_dir() else ()) if d.is_dir() for e in os.scandir(d.path)}
    l = [(f["id"], str(f.get("couv") or 0)) for f in bibliotheque.index().get("fiches") or []]
    vivants = {i for i, _ in l}
    if len(vivants) > 20:  # la bibliothèque est lue : ce qui n'y est plus s'en va
        for n in la:
            if (m := RE_NOM.match(n)) and int(m[1]) not in vivants:
                (DOSSIER / f"{int(m[1]) % 100:02d}" / n).unlink(missing_ok=True)
    return sorted((x for x in l if f"{x[0]}-{x[1]}-{LARGES[0]}" not in la or relais.aspect(adresse(*x)) is None), reverse=True)


def _faire(l):
    """Une minute de travail au plus. Rend ce qui reste."""
    fin = time.time() + 60
    with grimmory.Client() as c:
        for k, (i, v) in enumerate(l):
            if time.time() > fin:
                return len(l) - k
            b = prendre(i, v, 0, c)
            _main.pop((i, v, 0), None)
            time.sleep(.01 if b else .05)  # qui regarde passe devant
    return 0


async def boucle():
    await asyncio.sleep(20)
    while True:
        attente = 300
        try:
            if (base.lire("grimmory") or {}).get("url") and grimmory.actif() and (l := await asyncio.to_thread(_a_faire)):
                attente = 2 if await asyncio.to_thread(_faire, l) else 300
        except grimmory.Erreur:
            pass
        except Exception as e:
            journal.warning("miniatures : %r", e)
        await asyncio.sleep(attente)
