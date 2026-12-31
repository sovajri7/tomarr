"""Le titre d'un livre dans sa langue d'origine : « Le secret des secrets » circule aussi sous « The Secret of Secrets ». Wikipédia relie les deux pages en une question."""
import asyncio
import logging
import re
import time

import httpx

from . import base
from .texte import mots, norm, ordonner

journal = logging.getLogger("tomarr")
API = "https://fr.wikipedia.org/w/api.php"
JOUR = 86400
_place = asyncio.Semaphore(1)
_pause = [0.0]  # si Wikipédia refuse, dix minutes de silence


def _nu(t):
    """« V pour Vendetta (comics) » : le mot entre parenthèses n'est pas dans le titre."""
    return re.sub(r"\s*\([^)]*\)$", "", t or "").strip()


def trier(pages, titre, auteurs):
    """Les autres titres donnés par les pages qui portent exactement ce titre et qui nomment l'auteur."""
    famille, ref, r = norm((mots(auteurs[0], True) or [""])[-1]), " ".join(mots(titre)), []
    for p in sorted(pages, key=lambda p: p.get("index", 99)):
        if " ".join(mots(_nu(p["title"]))) != ref or famille not in norm(p.get("extract") or "").split() or re.search(r"\b(film|téléfilm|chanson|album de|jeu vidéo)\b", (p.get("description") or "").lower()):
            continue
        r += [_nu(x.get("title") or x.get("*") or "") for x in p.get("langlinks") or []]
        r += [_nu(m) for m in re.findall(r"titre original\s*+(?::\s*+)?([^,;)(\n]{3,80})", p.get("extract") or "", re.I)]
    vus = {norm(titre)}
    r = [t for t in r if "«" not in t and not re.match(r"(?:se|est|signifie|qui|traduit)\b", t, re.I)]  # « titre original : se traduit par… » est une phrase, pas un titre
    return [t for t in r if norm(t) and norm(t) not in vus and not vus.add(norm(t))][:3]


async def titres(client, o):
    """Gardés un mois ; une panne n'est retenue qu'une heure."""
    titre = o.get("serie") or _nu(re.split(r"\s+[-–:]\s+", o.get("titre") or "")[0])
    if not titre or not o.get("auteurs"):
        return []
    auteur = ordonner(o["auteurs"], o.get("resume") or "")[0]
    cle = f"autrenom {norm(titre)} {norm(auteur)}"
    if (v := base.cache_lire(cle)) is not None:
        return v
    if time.monotonic() < _pause[0]:
        return []
    try:
        async with _place:
            r = await client.get(API, timeout=10, params={"action": "query", "format": "json", "formatversion": 2, "generator": "search", "gsrsearch": f'intitle:"{titre[:120]}" {auteur[:60]}'.replace("«", "").replace("»", ""),
                                                          "gsrlimit": 6, "prop": "langlinks|description|extracts", "lllang": "en", "lllimit": 10, "exintro": 1, "explaintext": 1, "exlimit": 6})
        if r.status_code == 429:
            _pause[0] = time.monotonic() + 600
        r.raise_for_status()
        v = trier((r.json().get("query") or {}).get("pages") or [], titre, [auteur])
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as e:
        journal.info("autres titres de %s : %s", titre, type(e).__name__)
        base.cache_ecrire(cle, [], 3600)
        return []
    base.cache_ecrire(cle, v, (30 if v else 7) * JOUR)
    return v
