"""Le journal, relu : la page de l'admin, ses filtres, le fichier à emporter. Et ce que les écrans racontent : leurs erreurs, leurs lenteurs."""
import collections
import json
import re
import time

from fastapi import APIRouter, Body, Depends, Request
from fastapi.responses import StreamingResponse

from . import carnet, comptes
from .comptes import connecte

routes = APIRouter(dependencies=[Depends(connecte)])
RE_SORTE = re.compile(r'"sorte": "(\w+)"')
GROUPES = {"erreur": ("erreur",), "lent": ("lent", "ecran"), "recherche": ("recherche",), "demande": ("demande",), "fichier": ("fichier",), "site": ("site",), "note": ("note",)}
RACONTES = 90  # par personne et par heure : un écran qui s'emballe ne noie pas le reste
_racontes = collections.defaultdict(collections.deque)


def _lignes(sortes=(), mot="", avant=0.0):
    """Les lignes, de la plus récente à la plus ancienne."""
    for p in carnet.fichiers():
        try:
            l = p.read_text("utf-8", "replace").splitlines()
        except OSError:
            continue
        for x in reversed(l):
            if sortes and (m := RE_SORTE.search(x)) and m[1] not in sortes or mot and mot not in x.lower():
                continue
            try:
                d = json.loads(x)
            except ValueError:  # la ligne en train de s'écrire
                continue
            if not avant or d["t"] < avant:
                yield d


@routes.get("/api/journal")
def relire(sorte: str = "", q: str = "", avant: float = 0, combien: int = 120):
    """Une page du journal, et combien de lignes de chaque sorte depuis hier."""
    l, mot = [], json.dumps(q.strip().lower()[:80], ensure_ascii=False)[1:-1]
    for d in _lignes(GROUPES.get(sorte, ()), mot, avant):
        l.append(d)
        if len(l) >= max(1, min(combien, 400)):
            break
    n = collections.Counter()
    if not avant:
        for d in _lignes():
            if d["t"] < time.time() - 86400:
                break
            n[next(g for g, s in GROUPES.items() if d["sorte"] in s)] += 1
    return {"lignes": l, "compte": n, "suite": len(l) >= max(1, min(combien, 400))}


def _dire(d):
    """Une ligne lisible par tout le monde."""
    plus = ", ".join(f"{k} : {json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v}" for k, v in d.items() if k not in ("t", "sorte", "quoi", "trace"))
    return f"{time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(d['t']))}  {d['sorte']:<9}  {d['quoi']}{'  (' + plus + ')' if plus else ''}\n" + ("".join(f"    {x}\n" for x in d["trace"].splitlines()) if d.get("trace") else "")


@routes.get("/api/journal/fichier")
def emporter():
    """Tout le journal, du plus ancien au plus récent, en texte simple."""
    def lire():
        for p in reversed(carnet.fichiers()):
            with p.open(encoding="utf-8", errors="replace") as f:
                for x in f:
                    try:
                        yield _dire(json.loads(x))
                    except (ValueError, KeyError, TypeError):
                        continue
    return StreamingResponse(lire(), media_type="text/plain; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="tomarr-journal-{time.strftime("%Y-%m-%d")}.txt"', "Cache-Control": "no-store"})


def _appareil(req):
    a = req.headers.get("user-agent", "")
    qui = next((n for m, n in (("Edg/", "Edge"), ("Firefox/", "Firefox"), ("Chrome/", "Chrome"), ("CriOS", "Chrome"), ("Safari/", "Safari")) if m in a), "autre navigateur")
    return f"{qui}, {'téléphone' if re.search(r'iPhone|Android.+Mobile', a) else 'tablette' if re.search(r'iPad|Android', a) else 'ordinateur'}"


@routes.post("/api/journal")
def raconter(req: Request, lignes: list[dict] = Body(embed=True)):
    """Ce qu'un écran a vécu. Rien n'est cru sur parole : des mots courts, des nombres, et pas plus de quatre-vingt-dix lignes par heure."""
    t, l = time.time(), _racontes[comptes.moi()["id"]]
    while l and l[0] < t - 3600:
        l.popleft()
    for x in lignes[:20]:
        if len(l) >= RACONTES:
            break
        quoi, sorte = str(x.get("quoi") or "")[:300], x.get("sorte")
        if not quoi or sorte not in ("erreur", "ecran"):
            continue
        l.append(t)
        plus = {str(k)[:20]: v if isinstance(v, (int, float)) and not isinstance(v, bool) else [str(y)[:160] for y in v[:8]] if isinstance(v, list) else str(v)[:1200] for k, v in list(x.items())[:12] if k not in ("quoi", "sorte", "t", "sur") and v is not None}
        carnet.noter(sorte, quoi, sur=_appareil(req), **plus)
    return {"ok": True}
