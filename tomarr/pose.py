"""Une couverture choisie se voit tout de suite partout. Grimmory l'enregistre ensuite, parfois jusque dans le fichier du livre : ce travail se fait ici, sans personne devant."""
import datetime
import logging
import re
import threading
import time

import httpx

from . import base, bibliotheque, grimmory, logos, soin

journal = logging.getLogger("uvicorn.error")
DOSSIER = base.CONFIG / "couvertures-en-route"
RE_NOM = re.compile(r"(\d+)-(\d{17})(r?)")
PATIENCE = httpx.Timeout(900, connect=10)  # une archive de 200 Mo se réécrit en entier
PAUSES = (4, 15, 60, 300, 900, 3600)
_l, _soucis = {}, {}  # livre -> celle qui attend ; livre -> pourquoi Grimmory n'en a pas voulu
_v, _reveil, _fil = threading.RLock(), threading.Event(), [None]


def _fichier(i, x):
    return DOSSIER / f"{i}-{x['v']}{'r' if x['rendre'] else ''}"


def version(i):
    """Le numéro de la couverture qui attend pour ce livre, ou None."""
    x = _l.get(i)
    return x and x["v"]


def image(i):
    x = _l.get(i)
    try:
        return x and _fichier(i, x).read_bytes() or None
    except OSError:  # enregistrée à l'instant
        return None


def souci(i):
    return _soucis.get(i, "")


def confier(i, b=None, rendre=False):
    """`b` devient la couverture du livre. `rendre` : Grimmory refait celle du fichier, et `b` est ce que l'on montre en attendant."""
    x = {"v": datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d%H%M%S%f")[:17], "rendre": rendre, "essais": 0, "quand": 0}
    DOSSIER.mkdir(exist_ok=True)
    p = _fichier(i, x)
    t = p.with_name(p.name + ".tmp")
    t.write_bytes(b or b"")
    t.replace(p)
    with _v:
        vieille, _l[i] = _l.get(i), x
        _soucis.pop(i, None)
        if vieille:
            _fichier(i, vieille).unlink(missing_ok=True)
        bibliotheque.habiller(i, x["v"] if b else None)
    _partir()


def reprendre():
    """Au démarrage : celles qui attendaient quand Tomarr s'est arrêté."""
    for p in sorted(DOSSIER.iterdir()) if DOSSIER.is_dir() else ():
        m = RE_NOM.fullmatch(p.name)
        if not m:
            p.unlink(missing_ok=True)
            continue
        i, x = int(m[1]), {"v": m[2], "rendre": bool(m[3]), "essais": 0, "quand": 0}
        with _v:
            if i in _l:  # la plus récente a remplacé l'autre
                _fichier(i, _l[i]).unlink(missing_ok=True)
            _l[i] = x
            if p.stat().st_size:
                bibliotheque.habiller(i, x["v"])
    if _l:
        _partir()


def _partir():
    with _v:
        if not _fil[0]:
            _fil[0] = threading.Thread(target=_porter, daemon=True, name="couvertures")
            _fil[0].start()
    _reveil.set()


def _porter():
    """Une à la fois : chacune peut faire réécrire une grosse archive au serveur."""
    while True:
        with _v:
            _reveil.clear()
            if not _l:
                _fil[0] = None
                return
            i, x = min(_l.items(), key=lambda k: k[1]["quand"])
        if (reste := x["quand"] - time.time()) > 0:
            _reveil.wait(reste)
        else:
            _envoyer(i, x)


def _envoyer(i, x):
    """Si Grimmory ne répond pas, on recommence plus tard. S'il refuse, l'ancienne revient et on dit pourquoi."""
    try:
        with grimmory.Client() as c:
            r = grimmory.reduire(c.livre(i))
            x.setdefault("avant", r["couv"])
            if not x.get("partie") or r["couv"] == x["avant"]:  # il a pu finir après avoir fait attendre trop longtemps
                son = "audiobook-" if r["type"] == "AUDIOBOOK" else ""
                if x["rendre"]:
                    c.appel("POST", f"/books/{i}/regenerate-{son}cover", patience=PATIENCE)
                else:
                    b = _fichier(i, x).read_bytes()
                    t = logos.nature(b)
                    c.appel("POST", f"/books/{i}/metadata/{son}cover/upload", patience=PATIENCE, files={"file": ("couverture." + t[6:].replace("jpeg", "jpg"), b, t)})
            n = c.livre(i)
    except grimmory.Erreur as e:
        x["essais"], x["partie"] = x["essais"] + 1, isinstance(e, grimmory.Lent)
        if isinstance(e, grimmory.Absent) or e.code not in (403, 404) and not isinstance(e, grimmory.Refus) and x["essais"] < 3:
            x["quand"] = time.time() + PAUSES[min(x["essais"], len(PAUSES)) - 1]
            return
        journal.warning("couverture du livre %s refusée : %s", i, e)
        return _finir(i, x, str(e))
    except Exception as e:  # le fichier vient d'être remplacé par un autre choix, ou n'est plus lisible
        if _l.get(i) is x:
            journal.warning("couverture du livre %s : %r", i, e)
            _finir(i, x, "l'image ne se relit pas")
        return
    _finir(i, x, None, n)


def _finir(i, x, dit, brut=None):
    with _v:
        if _l.get(i) is not x:  # une autre a été choisie entre-temps : c'est elle qui compte
            return
        del _l[i]
        _fichier(i, x).unlink(missing_ok=True)
        if dit is None:
            bibliotheque.habits.pop(i, None)
        else:
            _soucis[i] = dit
            bibliotheque.habiller(i)
    if brut:
        bibliotheque.remettre(brut)
        soin.choisie(i)
    else:
        bibliotheque.rafraichir()
