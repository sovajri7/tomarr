"""Les visages des auteurs et des lecteurs, tels que Wikipédia les montre."""
import re
import time

from . import auteurs, base, bibliotheque, departements, sources
from .sources import JOUR, client
from .texte import norm

RE_METIER = re.compile(r"[ée]crivain|aut(eur|rice)|romanci|po[èe]te|po[ée]tesse|dramaturge|mangaka|dessinat|sc[ée]nariste|philosophe|journaliste|essayiste|historien|nouvelliste|illustrat|r[ée]alisat|com[ée]dien|act(eur|rice)|sociologue"
                       r"|[ée]conomiste|psycho|bande dessin[ée]e|de lettres|physicien|professeur|chroniqueu|conteu|animateur", re.I)
API = "https://fr.wikipedia.org/w/api.php"


async def chercher(noms):
    """nom -> adresse du portrait, ou rien quand Wikipédia n'en a pas ou parle de quelqu'un d'autre."""
    r = {n: base.cache_lire("portrait " + norm(n)) for n in noms}
    manque = [n for n, v in r.items() if v is None]
    for k in range(0, len(manque), 40):
        lot = manque[k:k + 40]
        try:
            j = (await client().get(API, params={"action": "query", "format": "json", "formatversion": 2, "redirects": 1, "prop": "pageimages|description", "piprop": "thumbnail",
                                                 "pithumbsize": 330, "pilimit": 50, "titles": "|".join(lot)})).json()["query"]
        except Exception:
            continue
        vers = {x["from"]: x["to"] for x in [*(j.get("normalized") or []), *(j.get("redirects") or [])]}
        pages = {p["title"]: p for p in j.get("pages") or []}
        for n in lot:
            t = n
            for _ in range(3):
                t = vers.get(t, t)
            p = pages.get(t) or {}
            u = (p.get("thumbnail") or {}).get("source") or ""
            r[n] = u.split("?")[0] if u.startswith("https://") and RE_METIER.search(p.get("description") or "") else ""
            base.cache_ecrire("portrait " + norm(n), r[n], 30 * JOUR)
    return {n: v or None for n, v in r.items()}


async def dessinateur(nom, ref=None):
    """Mangakas et auteurs de webtoons, que Wikipédia montre rarement : la photo de leur fiche AniList."""
    cle, hote = f"visage {ref or norm(nom)}", "graphql.anilist.co"
    if (v := base.cache_lire(cle)) is None:
        if sources._pause.get(hote, 0) > time.time():
            return None  # AniList souffle un peu : la photo viendra à la prochaine visite
        try:
            j = await sources._json("https://" + hote, JOUR, "POST", json={"query": "query(%s){Page(perPage:6){staff(%s){name{full} image{large} staffMedia(type:MANGA,perPage:1){nodes{id}}}}}" % (("$i:Int", "id:$i") if ref else ("$n:String", "search:$n")), "variables": {"i": int(ref)} if ref else {"n": nom}})
            v = next((u for s in j["data"]["Page"]["staff"] if s["staffMedia"]["nodes"] and (ref or auteurs._meme(nom, s["name"]["full"])) and (u := (s.get("image") or {}).get("large") or "").startswith("https://") and "default" not in u), "")
        except Exception:
            return None
        base.cache_ecrire(cle, v, 30 * JOUR)
    return v or None


async def galerie(genre):
    """Les auteurs d'un onglet : les tiens d'abord, puis les grands noms. Pour l'audio, les grandes voix."""
    famille = "audio" if genre == "audio" else "livre" if genre in ("tout", "livre") else "dessin"
    noms = []
    if famille == "livre":
        a = sorted(bibliotheque.index()["auteurs"].items(), key=lambda x: (-x[1], x[0]))
        noms = [n for n, _ in a if 2 <= len(n.split()) <= 4 and "," not in n and not re.search(r"\d|collectif", n, re.I)][:14]
    vus = set()
    noms = [n for n in noms + departements.GRANDS.get("livre" if genre == "tout" else genre, []) if (k := " ".join(sorted(norm(n).split()))) not in vus and not vus.add(k)]
    p = await chercher(noms)
    return [{"nom": n, "image": p[n], "famille": famille, "voix": genre == "audio"} for n in noms if p[n]]
