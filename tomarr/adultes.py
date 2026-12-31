"""Le contenu X : comment on le reconnaît, quand on le montre, et ce qui n'est jamais montré."""
import re

from . import base, comptes
from .texte import cle_serie

RE_ADULTE = re.compile(r"\b([ée]roti\w*|orgies?|porno\w*|hentai|pin-?up|(public|adultes?) averti\w*|r[ée]serv[ée]e?s? aux adultes|pour adultes|sadomaso\w*|bdsm|libertin\w*)\b|🔞", re.I)
RE_VERSION = re.compile(r"\b(xxx|porno?\w*|hentai|[ée]roti(que|ca?)s?|eroge|ero-?manga|adult only)\b|🔞|\b18\+", re.I)
RE_JAMAIS = re.compile(r"\b(loli(con)?s?|lolycon|shota(con)?s?)\b", re.I)
ETIQUETTES_JAMAIS = {"Loli", "Shota", "Primarily Child Cast", "Primarily Teen Cast"}


def ouvert():
    """La personne connectée a-t-elle droit au contenu X ? L'admin le décide pour chacun. Tomarr, seul, ne le montre jamais."""
    u = comptes.moi()
    return bool(u and u["adulte"])


def retenir(o):
    """Cette œuvre pour adultes entre dans la bibliothèque : ceux qui n'y ont pas droit ne l'y verront pas."""
    c = cle_serie(o.get("serie") or o.get("titre") or "") if o.get("adulte") else ""
    if c and c not in (l := base.lire("reserves", [])):
        base.ecrire("reserves", [*l, c][-5000:])


def reserve(f):
    """Ce livre rangé est-il de ceux-là ?"""
    l = base.lire("reserves", [])
    return bool(l) and not {f["serie"], cle_serie(f.get("nom") or ""), cle_serie(f.get("titre") or "")}.isdisjoint(l)


def cacher(f):
    """À la personne connectée. Tomarr, seul, voit tout."""
    u = comptes.moi()
    return bool(u and not u["adulte"] and reserve(f))


def visible(o, x=None):
    if not o.get("adulte"):
        return True
    return (ouvert() if x is None else x) and not RE_JAMAIS.search(f"{o['titre']} {o['serie'] or ''} {o['resume']}")


def media_visible(m):
    """Une série AniList pour adultes dont les personnages sont mineurs n'est jamais montrée, même contenu X activé."""
    return not (m.get("isAdult") and ETIQUETTES_JAMAIS & {t["name"] for t in m.get("tags") or []})


def version_visible(titre, voulu, x):
    if re.search(r"\b(lolicon|lolycon|shotacon)\b", titre, re.I):
        return False
    m = RE_VERSION.search(titre)
    if m and RE_JAMAIS.search(titre):
        return False
    return not m or x or bool(voulu.get("adulte")) or m[0].lower() in f"{voulu.get('titre')} {voulu.get('serie')}".lower()
