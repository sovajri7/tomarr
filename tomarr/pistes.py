"""Un lot de livres audio, pris à la main : quels livres il contient, un par dossier, et le tome de chacun."""
import re
from pathlib import Path

from .texte import RE_ANNEE, RE_COUPE, RE_TOME, TECHNIQUES, apostrophes, cle_serie, nettoyer, norm, nombre, sans_et

RE_DISQUE = re.compile(r"^(?:(?:cd|dis[ck]|disque|dvd|k7|face|piste|track) ?\d*|(?:parties?|part) ?(?:\d+|[ivx]+)\b.*|(?:premiere|deuxieme|seconde|troisieme|quatrieme|cinquieme|sixieme|\d{1,2}(?:e|er|ere|eme)) partie\b.*|livre (?:premier|second|deuxieme|troisieme|quatrieme)\b.*)$")
RE_SEPARE = re.compile(r"\s+[-–—|]\s+|\s*:\s+|,\s+")


def _chiffre(nom, serie):
    """Le numéro qu'un nom de dossier peut donner, de quatre façons, de la plus sûre à la moins sûre."""
    s, n = nettoyer(nom), norm(nettoyer(RE_ANNEE.sub(" ", nom)))
    sigle, cle = "".join(m[0] for m in norm(serie).split()), cle_serie(serie)
    m = RE_TOME.search(s)
    tete = re.match(r"0*(\d{1,3})\b", n)
    abrege = re.search(rf"\b{re.escape(sigle)} ?0*(\d{{1,3}})\b", n) if len(sigle) > 1 else None
    apres = re.search(rf"\b{re.escape(cle)} 0*(\d{{1,3}})\b", sans_et(n)) if cle else None
    return [nombre(x[1]) if x else None for x in (m, tete, abrege, apres)]


def _numeros(noms, serie, plage):
    """Le tome de chaque livre du lot. Une façon de compter ne vaut que si elle les distingue presque tous : « 12 hommes en colère » n'est pas le tome 12."""
    par = [_chiffre(n, serie) for n in noms]
    for k in range(4):
        l = [x[k] for x in par]
        dits = [n for n in l if n is not None]
        if len(dits) == len(set(dits)) and len(dits) > len(noms) * .6:
            return l
    ans = [int(m[1]) if (m := RE_ANNEE.search(n)) else None for n in noms]
    if plage and round(plage[1] - plage[0]) + 1 == len(noms) == len({a for a in ans if a}):  # « (1997) … », « (1998) … », et le lot annonce les tomes 1 à 7
        return [plage[0] + sorted(ans).index(a) for a in ans]
    return [None] * len(noms)


def titre(nom, serie="", auteurs=()):
    """Le titre d'un livre d'après son dossier : « T1 - Harry Potter - L_Ecole des Sorciers [mp3 64kbps] » donne « L'Ecole des Sorciers »."""
    s = re.sub(r"(?<![^\W\d_])([dlnsj]|qu)_(?=[^\W\d_])", r"\1'", apostrophes(nom), flags=re.I)
    s = re.sub(r"\[[^\]]*\]|\([^)]*\)|\{[^}]*\}", " ", s).replace("_", " ")
    s = re.sub(r"\.(?=\S)", " ", s).strip()
    s = s[:min((m.start() for x in (RE_ANNEE, RE_COUPE) if (m := x.search(s)) and m.start() > 1), default=len(s))]
    plumes = {m for a in auteurs or () for m in norm(a).split()} | {"".join(m for m in norm(a).split() if len(m) == 1) for a in auteurs or ()}
    sigle, cle, r = "".join(m[0] for m in norm(serie).split()), cle_serie(serie), []
    for x in RE_SEPARE.split(s):
        x = re.sub(rf"^\W*(?:(?:tomes?|volumes?|vol|livre|t|v|n°{'|' + re.escape(sigle) if len(sigle) > 1 else ''})\s*)?0*\d{{1,3}}(?!\d)\s*[-.)]*\s*(?=\D|$)", "", x.strip(), flags=re.I)
        x = re.sub(rf"(?<=\w)\s+(?:(?:tomes?|volumes?|vol|t|v|n°)\s*0*\d{{1,3}}(?!\d){'|(?<=' + re.escape(serie) + r' )0*\d{1,3}(?!\d)' if serie else ''})", " ", x, flags=re.I)
        x = re.sub(r"\s+", " ", x).strip(" .-–'")
        while (m := norm(x).split()) and len(m) > 1 and m[-1] in plumes and " " in x:  # « … des secrets J K Rowling » : l'auteur ferme la marche
            x = x.rsplit(" ", 1)[0].strip(" .-–'")
        c = cle_serie(x)
        nu = re.sub(r" ?\d+$", "", c)
        if m and not set(m) <= plumes | TECHNIQUES and nu != cle and not (nu != c and set(nu.split()) <= set(norm(serie).split())):  # « Fondation 03 - Seconde Fondation », dans « Le Cycle de Fondation »
            r.append(x)
    return r[0] if r else ""


def livres(noms, serie="", plage=None, auteurs=()):
    """Les livres de ce lot : [{titre, numero, rangs}]. Vide quand rien ne dit qu'il y en a plusieurs : une première partie, un second disque restent le même livre."""
    l, par = [Path(n) for n in noms], {}
    if len({p.parent for p in l}) < 2:
        if any(p.suffix.lower() != ".m4b" for p in l):
            return []
        for k, p in enumerate(l):  # un fichier par livre, sauf « … part 1 », « … part 2 »
            par.setdefault(re.sub(r"\b(?:cd|dis[ck]|disque|partie|part|pt)\s*\d+\b", " ", norm(p.stem)).strip(), (p.stem, []))[1].append(k)
    else:
        for k, p in enumerate(l):
            d = next((d for d in p.parents if d.name and not RE_DISQUE.match(norm(d.name))), p.parent)
            par.setdefault(d, (d.name, []))[1].append(k)
    if len(par) < 2:
        return []
    dossiers = [n for n, _ in par.values()]
    return [{"titre": titre(n, serie, auteurs), "numero": x, "rangs": rangs} for (n, rangs), x in zip(par.values(), _numeros(dossiers, serie, plage))]
