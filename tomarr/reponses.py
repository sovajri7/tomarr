"""Des réponses qui ne coûtent rien quand rien n'a changé : gardées toutes prêtes, et pas même renvoyées à qui les a déjà."""
import gzip
import hashlib
import json

from fastapi import Response
from fastapi.responses import JSONResponse

from . import relais

_pretes = {}


def _corps(d):
    b = json.dumps(relais.avec_aspects(d), ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()
    return f'W/"{hashlib.sha1(b).hexdigest()[:20]}"', b


class Reponse(JSONResponse):
    """Celle de toutes les routes : les couvertures y disent leur forme."""

    def render(self, content):
        return super().render(relais.avec_aspects(content))


def repondre(req, d, entetes=None):
    e, b = _corps(d)
    h = {"ETag": e, "Cache-Control": "private, no-cache", **(entetes or {})}
    return Response(status_code=304, headers=h) if req.headers.get("if-none-match") == e else Response(b, media_type="application/json", headers=h)


def garder(req, nom, cle, calculer):
    """`cle` change dès que la réponse pourrait changer. Tant qu'elle tient, `calculer` n'est pas rappelé."""
    x = _pretes.get(nom)
    if not x or x[0] != cle:
        e, b = _corps(calculer())
        x = _pretes[nom] = (cle, e, b, gzip.compress(b, 5))
    h = {"ETag": x[1], "Cache-Control": "private, no-cache", "Vary": "Accept-Encoding"}
    if req.headers.get("if-none-match") == x[1]:
        return Response(status_code=304, headers=h)
    if "gzip" in req.headers.get("accept-encoding", ""):
        return Response(x[3], media_type="application/json", headers={**h, "Content-Encoding": "gzip"})
    return Response(x[2], media_type="application/json", headers=h)
