"""La langue des pages que le serveur écrit lui-même : le navigateur d'une liseuse, un catalogue OPDS, un e-mail. Même dictionnaire que le site (static/en.json)."""
import functools
import html
import json
import re
from pathlib import Path

ICI = Path(__file__).parent / "static"
MOIS = "janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split()
MONTHS = "January February March April May June July August September October November December".split()


@functools.lru_cache(4)
def _dico(langue):
    f = ICI / f"{langue}.json"
    if langue not in ("en",) or not f.exists():
        return None
    d = json.loads(f.read_text("utf-8"))
    l = []
    for a, b in d["mots"].items():
        if re.search(r"\{n?\}", a):
            r = "".join("(.+?)" if p == "{}" else r"(\d[\d., \u202f\u00a0]*)" if p == "{n}" else re.escape(p) for p in re.split(r"(\{n?\})", a))
            l.append((re.compile(r + r"\Z", re.I | re.S), b, "{}" in a and "{n}" not in a and len(re.sub(r"\{n?\}|[\W\d_]", "", a)) < 12))
    l.sort(key=lambda e: -len(e[0].pattern))  # le plus précis d'abord
    return {**d["rayons"], **d["mots"]}, l


@functools.lru_cache(4000)
def tr(t, langue="en", titre=False):
    """Le texte dans cette langue, ou tel quel quand on ne le connaît pas. `titre` : ce peut être le nom d'un livre, on ne touche qu'à ce qui n'en est pas un."""
    d = _dico(langue)
    if not d or not (c := t.strip()):
        return t
    r = d[0].get(c)
    if r is None:
        for bas, haut in ((c[:1].lower() + c[1:], str.upper), (c[:1].upper() + c[1:], str.lower)):
            if bas in d[0]:
                r = haut(d[0][bas][:1]) + d[0][bas][1:]
                break
    if r is None:
        for e, b, faible in d[1]:
            if (m := e.match(c)) and not (titre and faible):
                k = iter(m.groups())
                r = re.sub(r"\{(\d?)\}", lambda x: tr(m[int(x[1])] if x[1] else next(k), langue, True), b)
                r = r[:1].upper() + r[1:] if c[:1].isupper() else r  # « C'est le tome 1, pas le 2 » en tête d'une carte
                break
    if r is None and (m := re.fullmatch(r"(\d{1,2}|1er) (\w+)( \d{4})?", c)) and m[2] in MOIS:
        r = f"{m[1].replace('er', '')} {MONTHS[MOIS.index(m[2])]}{m[3] or ''}"
    if r is None and ". " in c and len(c) < 600:
        r = ". ".join(tr(x, langue, titre) for x in c.split(". "))
    if r is None and c[-1:] in ".:…" and (x := tr(c[:-1].rstrip(), langue, titre)) != c[:-1].rstrip():
        r = x + c[-1]
    return t if r is None else t.replace(c, r)


def page(texte, langue):
    """Une page entière : seulement ce qui se lit, jamais les balises."""
    if not _dico(langue):
        return texte
    texte = re.sub(r"(<(\w+)[^>]*>)([^<]+)(?=<)", lambda m: m[0] if m[2] == "style" else m[1] + html.escape(tr(html.unescape(m[3]), langue, m[2] == "b"), quote=False), texte)
    texte = re.sub(r"(</\w+>)([^<]+)(?=<)", lambda m: m[1] + html.escape(tr(html.unescape(m[2]), langue), quote=False), texte)
    return re.sub(r'aria-label="([^"]+)"', lambda m: f'aria-label="{html.escape(tr(html.unescape(m[1]), langue))}"', texte).replace('<html lang="fr"', f'<html lang="{langue}"')


def de(u, req=None):
    """La langue de cette personne ; avant de la connaître, celle de son appareil."""
    if u and (l := (u.get("prefs") or {}).get("langue")):
        return l
    a = (req.headers.get("accept-language") or "fr").lower() if req is not None else "fr"
    return "fr" if re.search(r"(^|[,;\s])fr\b", a) or not a.startswith("en") else "en"
