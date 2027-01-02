"""Ce qui se lit vraiment en ce moment. Les ventes en librairie viennent d'Edistat, celles des BD de BDGest, les webtoons du classement français de Webtoon,
et les ventes numériques d'Apple passent au tamis : un genre n'y montre que ses propres livres, chez de vrais éditeurs.

Chaque site est relu deux fois par jour au plus, à découvert (« Tomarr/1.0 »), et tout est retrouvé ensuite dans les catalogues, sans se presser."""
import asyncio
import functools
import html
import json
import logging
import re
import time
from pathlib import Path

from . import base, fonds, regles
from .sources import JOUR, _apple, _json, _recopie, _sru, apple, calme, client, ici, images_isbn, isbn13, oeuvre
from .texte import cle_serie, couverture, mots, norm

journal = logging.getLogger("tomarr")
SITES = {"edistat": "https://www.edistat.com/palmares.php", "bdgest": "https://www.bdgest.com/top/ventes", "canalbd": "https://www.canalbd.net/",
         "webtoon": "https://www.webtoons.com/fr/ranking/trending", "webtoon-aimes": "https://www.webtoons.com/fr/ranking/popular", "webtoon-titres": "https://www.webtoons.com/fr/originals"}
TOUS_LES = {"webtoon-titres": 7 * JOUR}
_repos = 2.2  # secondes entre deux livres à retrouver

# Qui met les livres en vente chez Apple : ces diffuseurs-là portent toute l'édition française. Le reste, ce sont surtout des textes recopiés ou écrits à la chaîne.
MAISONS = re.compile(r"interforum|hachette livre|flammarion|albin michel|media diffusion|gallimard|actes sud|tintinimaginatio|eyrolles|harpercollins france|odile jacob|centre de diffusion|\bxo [ée]d|pottermore|bragelonne|de marque|numilog|[ée]cole des loisirs|susanna lea"
                     r"|harmonia mundi|max milo|auzou|belles lettres|fenixx|soci[ée]t[ée] fran[cç]aise d.?[ée]dition|harmattan|delcourt|gl[ée]nat|dargaud|dupuis|m[ée]dia.?participations|bayard|milan|fleurus|panini|humano[iï]des|bamboo|casterman|presses universitaires|cairn|dunod|lizzie|editis|madrigall", re.I)
RE_COMPILATION = re.compile(r"[œo]euvres? (?:compl[èe]te|majeure|int[ée]grale|essentielle)|\b(?:tous|toutes) les (?:contes|romans|nouvelles|[œo]euvres)|int[ée]grale des|\bcoffret\b|\bextraits?\b|\bgratuit|\((?:annot[ée]|illustr[ée])e?\)|\b\d+ (?:livres|romans|[œo]euvres) en (?:un|1)\b|texte int[ée]gral et|avec (?:biographie|r[ée]sum[ée])", re.I)


def serieux(entree, r):
    """Un livre du palmarès d'Apple que l'on a le droit de conseiller : vendu, publié par une vraie maison, ou lu par beaucoup de monde."""
    qui, prix, notes = entree["im:vendorName"]["label"], r.get("price") or 0, r.get("userRatingCount") or 0
    if prix <= 0 or RE_COMPILATION.search(r.get("trackName") or "") or _recopie(prix, r.get("artworkUrl100")):
        return False
    return bool(MAISONS.search(qui)) or notes >= 25 or "immateriel" in qui.lower() and (prix >= 5.99 or notes >= 5)


@functools.lru_cache(1)
def _arbre():
    try:
        return json.loads((Path(__file__).parent / "data" / "genres.json").read_text("utf-8"))
    except (OSError, ValueError):
        return {}


def lignee(g):
    """Un genre et tous ceux qui le contiennent, sans la racine « Livres »."""
    r, g = [], str(g)
    while g in _arbre() and g != "38":
        r.append(g)
        g = _arbre()[g][0]
    return r


def enfants(g):
    """Les genres plus précis rangés sous celui-ci."""
    return [k for k in _arbre() if k != str(g) and str(g) in lignee(k)]


def du_genre(sien, voulu):
    """Le genre principal d'un livre fait-il de lui un livre de ce rayon ? « Le Fantôme de l'Opéra », rangé aussi dans Musique, reste un roman."""
    voulu = str(voulu)
    haut = lignee(voulu)
    return str(sien) in haut or voulu in lignee(sien)


async def ventes(genre=None):
    """Les cent meilleures ventes numériques d'un genre, passées au tamis."""
    j = await _json(f"https://itunes.apple.com/{ici()['country']}/rss/topebooks/limit=100" + (f"/genre={genre}" if genre else "") + "/json", JOUR / 2)
    e = j["feed"].get("entry") or []
    e = {x["id"]["attributes"]["im:id"]: x for x in (e if isinstance(e, list) else [e])}
    if not e:
        return []
    d = await _json("https://itunes.apple.com/lookup", params={"id": ",".join(e), **ici()})
    return await asyncio.to_thread(_au_tamis, e, {str(r.get("trackId")): r for r in d["results"]}, genre)


def _au_tamis(e, par, genre):
    l = [(x["category"]["attributes"]["im:id"], o) for i, x in e.items() if i in par and serieux(x, par[i]) and (o := _apple(par[i]))["langue"] == regles.maison() and not o["adulte"] and o["image"]]
    fonds.retenir([o for _, o in l])
    return [o for g, o in l if not genre or du_genre(g, genre)]


# ---------- lire les palmarès ----------
def _texte(t):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", t or ""))).strip()


def _nom(a):
    """« Mélenchon, jean-luc » redevient « Jean-Luc Mélenchon »."""
    nom, _, prenom = a.partition(",")
    return re.sub(r"(^|[\s'’-])(\w)", lambda m: m[1] + m[2].upper(), f"{prenom.strip()} {nom.strip()}".strip())


def lire_edistat(t):
    r = []
    for l in re.findall(r'<tr role="row" class="(?:odd|even)">(.*?)</tr>', t, re.S):
        c = re.findall(r"<td[^>]*>(.*?)</td>", l, re.S)
        if len(c) < 9 or not (i := isbn13((re.search(r"\b97[89]\d{10}\b", c[4]) or [""])[0])):
            continue
        titre = _texte(re.split(r"<br", c[4])[0])
        jour = re.search(r"(\d\d)/(\d\d)/(\d{4})", c[8])
        r.append({"titre": titre[:1].upper() + titre[1:], "isbn13": i, "auteurs": [n for a in _texte(c[5]).split(";") if (n := _nom(a.strip()))][:3], "rayon": _texte(c[6]), "editeur": _texte(c[7]),
                  "date": f"{jour[3]}-{jour[2]}-{jour[1]}" if jour else None, "image": f"https://images.epagine.fr/{i[-3:]}/{i}_1_75.jpg"})
    return r


def lire_bdgest(t):
    r = []
    for l in re.findall(r"<li>(.*?)</li>", t, re.S):
        m = re.search(r"<h3>\s*<a[^>]*>(.*?)</a>(?:\s*<small>(.*?)</small>)?", l, re.S)
        if not m or "bdt-img" not in l:
            continue
        n = re.search(r"<em>\s*+(?:#\s*+)?(\d+)", m[1])
        titre = _texte(re.sub(r"<em>.*?</em>", "", m[1], flags=re.S))
        r.append({"serie": titre if n else None, "numero": int(n[1]) if n else None, "titre": _texte(m[2]) or titre, "nom": titre, "auteurs": [], "rayon": "BD"})
    return r


def lire_webtoon(t):
    r, vus = [], set()
    for lien, bloc in re.findall(r'<a href="https://www\.webtoons\.com/fr/([^"]+?title_no=\d+)"[^>]*>(.*?)</a>', t, re.S):
        m, titre = re.match(r"[^/]+/([^/]+)/list\?title_no=(\d+)", lien), re.search(r'<strong class="title">(.*?)</strong>', bloc, re.S)
        if m and titre and m[2] not in vus:
            vus.add(m[2])
            r.append({"titre": _texte(titre[1]), "nom": m[1].replace("-", " "), "auteurs": [], "rayon": "Webtoon"})
    return r


RAYONS_CANAL = {"bd": "BD", "manga": "Manga", "comics": "Comics"}
RE_TIRAGE = re.compile(r"\s*\((?:[ÉE]dition|Coffret|100 ?%|\d{4}\))[^)]*\)?", re.I)  # « (Édition Collector) », « (2024) (100% Marvel) » : le même livre


def lire_canalbd(t):
    """Une page « Top ventes » des libraires de Canal BD : trois BD, trois mangas et trois comics."""
    r = []
    for bloc in re.split(r'<h2 class="block-title">', t)[1:]:
        m = re.search(r"Les meilleures ventes (\w+)", _texte(bloc[:bloc.find("</h2>")]))
        if not m or not (rayon := RAYONS_CANAL.get(m[1].lower())):
            continue
        for a in re.findall(r'<article class="card-book".*?</article>', bloc, re.S):
            titre, sous = (RE_TIRAGE.sub("", _texte((re.search(rf'<span class="{c}">(.*?)</span>', a, re.S) or ("", ""))[1])) for c in ("title", "subtitle"))
            n, jour = re.match(r"Tome\s+(\d+)\s*(?:[-–:]\s*(.*))?$", sous), re.search(r"Paru le\s*<strong>(\d\d)/(\d\d)/(\d\d)<", a)
            if titre:
                r.append({"serie": titre if n else None, "numero": int(n[1]) if n else None, "titre": n and n[2] or titre, "nom": titre, "auteurs": [_texte(x) for x in re.findall(r'/personnes/[^"]*">(.*?)</a>', a, re.S)][:3],
                          "rayon": rayon, "date": f"20{jour[3]}-{jour[2]}-{jour[1]}" if jour else None, "lien": (re.search(r'href="(/articles/[a-z0-9-]+/)"', a) or ("", ""))[1],
                          "image": (re.search(r'src="(https://canalbd\.b-cdn\.net/[^"]+)"', a) or ("", ""))[1]})
    return r


async def _article(x):
    """La page du livre chez le libraire, lue une seule fois : elle dit son ISBN, son éditeur et de quoi il parle."""
    rep = await client().get("https://www.canalbd.net" + x["lien"])
    t = rep.text if rep.status_code == 200 else ""
    dit = lambda m: _texte((re.search(m, t, re.S) or ("", ""))[1])
    if not (i := isbn13(dit(r"EAN13\s*:\s*<span>(.*?)</span>"))):
        return x
    return {**x, "isbn13": i, "editeur": dit(r"[ÉE]diteur\s*:\s*<span>(.*?)</span>"), "resume": html.unescape(dit(r'"description"\s*:\s*"((?:[^"\\]|\\.)*)"')).replace('\\"', '"').replace("**", "")[:4000], "image": await asyncio.to_thread(_la_plus_nette, i, x["image"])}


def _la_plus_nette(i, secours):
    """La couverture de cette édition en grand, sinon la petite du libraire."""
    from . import couvertures as c
    return next((u for u in images_isbn(i) if c.nette(c.prendre(u))), secours)


async def _pages_canalbd(accueil, pages):
    """Une page par semaine, liée depuis l'accueil. Chacune n'est lue qu'une fois, et un an reste en mémoire : la plus récente d'abord."""
    neuves = {}
    for u in dict.fromkeys(re.findall(r"/pages/[a-z0-9-]*top-ventes[a-z0-9-]*/", accueil)):
        if u not in pages:
            await asyncio.sleep(1)
            rep = await client().get("https://www.canalbd.net" + u)
            if rep.status_code == 200 and (l := lire_canalbd(rep.text)):
                neuves[u] = l
    return dict([*neuves.items(), *pages.items()][:60])


LIRE = {"edistat": lire_edistat, "bdgest": lire_bdgest, "webtoon": lire_webtoon, "webtoon-aimes": lire_webtoon, "webtoon-titres": lire_webtoon}


def lu(site):
    return (base.cache_lire("palmarès " + site) or {}).get("liste") or []


async def relever(site):
    """Relit un palmarès s'il date. Un site qui ne répond pas, ou dont la page a changé, garde sa dernière liste."""
    v = base.cache_lire("palmarès " + site) or {"quand": 0, "liste": []}
    if time.time() - v["quand"] < TOUS_LES.get(site, JOUR / 2):
        return False
    v["quand"] = time.time() - TOUS_LES.get(site, JOUR / 2) + 7200  # en cas d'échec, on retente dans deux heures
    try:
        rep = await client().get(SITES[site])
        pages = await _pages_canalbd(rep.text, v.get("pages") or {}) if site == "canalbd" and rep.status_code == 200 else {}
        l = [x for p in pages.values() for x in p] if site == "canalbd" else LIRE[site](rep.text) if rep.status_code == 200 else []
        if len(l) >= 5:
            v = {"quand": time.time(), "liste": l, **({"pages": pages} if pages else {})}
        else:
            journal.warning("palmarès %s : %s, %d titres", site, rep.status_code, len(l))
    except Exception as e:
        journal.warning("palmarès %s : %s", site, type(e).__name__)
    base.cache_ecrire("palmarès " + site, v, 45 * JOUR)
    return True


# ---------- retrouver chaque titre dans les catalogues ----------
MANGA = re.compile(r"manga|kana\b|ki.?oon|pika|kurokawa|crunchyroll|kaz[ée]|tonkam|doki|meian|mangetsu|akata|noeve|nobi|vega", re.I)
RE_FIN_TITRE = re.compile(r"(?:(?<!\s)\s++)?(?:[-–:,(]\s*+)?(?<![^\W\d_])(?:tome|t\.?|vol\.?|volume)\s*+0*(\d{1,3})\b\)?", re.I)


def _cle(x):
    return "retrouvé " + (x.get("isbn13") or norm(f"{x.get('serie') or ''} {x.get('numero') or ''} {x['titre']} {x['rayon']}"))


def _convient(x, o):
    """La fiche d'Apple parle-t-elle du même livre ? Le titre doit y être, l'auteur aussi quand on le connaît."""
    if x["auteurs"] and not any(set(mots(a)[-1:]) & {m for b in o["auteurs"] for m in norm(b).split()} for a in x["auteurs"]):
        return 0
    if x.get("serie"):
        return 3 if o["serie"] and cle_serie(o["serie"]) == cle_serie(x["serie"]) and o["numero"] == x["numero"] else 0
    entier = f"{o['serie'] or ''} {o['titre']}"
    court = re.split(r"\s*[:(]\s*|\s+[-–]\s+", x["titre"])[0]
    if not mots(court):
        return 0
    if norm(o["titre"]) == norm(x["titre"]) or o["serie"] and cle_serie(o["serie"]) == cle_serie(RE_FIN_TITRE.split(x["titre"])[0]):
        return 3
    return 2 if couverture(x["titre"], entier) == 1 else 1 if couverture(court, o["titre"]) == 1 and len(mots(court)) > 1 else 0


def _majuscule(t):
    return t[:1].upper() + t[1:]


def _accents(t, modele):
    """Le palmarès des libraires s'écrit sans accents : on rend aux mots l'orthographe qu'ils ont au catalogue de la BnF."""
    d = {norm(m): m for m in re.findall(r"\w+", modele)}
    return re.sub(r"\w+", lambda m: d.get(norm(m[0]), m[0]), t)


async def _de_la_bnf(isbn):
    try:
        return next((f"{f['serie'] or ''} {f['titre'] or ''}" for f in (await _sru(f'bib.isbn any "{isbn}"', 1, 5))[1]), "")
    except Exception:
        return ""  # pas encore déposé, ou catalogue fermé : le titre reste tel quel


RE_DESSIN = re.compile(r"BD|Manga|Comics|dessin")


async def _retrouver(x):
    q = f"{x['serie']} tome {x['numero']}" if x.get("serie") else " ".join([re.split(r"\s*[:(]\s*", x["titre"])[0], *(mots(x["auteurs"][0])[-1:] if x["auteurs"] else [])])
    l = [(c, (o["genre"] != "livre") == bool(RE_DESSIN.search(x["rayon"])), o) for o in await apple(q[:120], limite=40) if o["langue"] == regles.maison() and not o["adulte"] and (c := _convient(x, o))]
    if l:
        o = max(l, key=lambda y: y[:2] + (bool(y[2]["image"]),))[2]
        return {**o, "image": o["image"] or x.get("image"), "isbn13": o["isbn13"] or x.get("isbn13")} if o["image"] or x.get("image") else {}
    if not x.get("isbn13") and x.get("lien"):
        x = await _article(x)
    if not x.get("isbn13"):
        return {}
    # Pas de version numérique : la librairie en sait assez pour le montrer.
    if x.get("lien"):
        return oeuvre(id="isbn:" + x["isbn13"], source="Librairie", genre={"Comics": "comic", "Manga": "manga"}.get(x["rayon"], "bd"), titre=x["titre"], serie=x["serie"], numero=x["numero"], auteurs=x["auteurs"], editeur=x["editeur"],
                      resume=x["resume"], date=x["date"], annee=int(x["date"][:4]) if x["date"] else None, isbn13=x["isbn13"], image=x["image"] or None)
    dessin = bool(RE_DESSIN.search(x["rayon"]))
    titre = _accents(x["titre"], await _de_la_bnf(x["isbn13"]))
    n = RE_FIN_TITRE.search(titre)
    serie = _majuscule(titre[:n.start()].strip(" -–:;,")) if n and n.start() > 1 else None
    return oeuvre(id="isbn:" + x["isbn13"], source="Librairie", genre=("manga" if MANGA.search(x["editeur"]) else "bd") if dessin else "livre", titre=_majuscule(titre[n.end():].strip(" -–:;,") or titre) if serie else _majuscule(titre), serie=serie, numero=int(n[1]) if serie else None,
                  auteurs=x["auteurs"], editeur=x["editeur"], date=x["date"], annee=int(x["date"][:4]) if x["date"] else None, isbn13=x["isbn13"], image=x["image"], genres=[] if dessin else [x["rayon"].split("(")[0].strip()])


async def retrouver(limite=40):
    """Met une fiche sur les titres des palmarès, quelques-uns à la fois. Rend combien il en restait à faire."""
    a_faire = [x for site in ("canalbd", "edistat", "bdgest") for x in lu(site) if base.cache_lire(_cle(x)) is None]
    for x in a_faire[:limite]:
        try:
            await calme()
            o = await _retrouver(x)
            if o and x["rayon"] == "Comics":
                o = {**o, "genre": "comic"}  # le libraire sait mieux que le catalogue dans quel rayon il range ce livre
        except Exception as e:
            journal.info("palmarès, %s : %s", x["titre"], type(e).__name__)
            break  # Apple demande qu'on patiente
        base.cache_ecrire(_cle(x), o, (45 if o else 10) * JOUR)
        await asyncio.sleep(_repos)
    return len(a_faire)


VENDEURS = {"livre": ("edistat",), "manga": ("edistat", "canalbd"), "bd": ("bdgest", "canalbd", "edistat"), "comic": ("canalbd", "bdgest", "edistat")}


def vendus(genre):
    """Les plus vendus de la semaine en France pour une catégorie, le premier d'abord."""
    listes = [[o for x in lu(site) if (o := base.cache_lire(_cle(x))) and o["genre"] == genre] for site in VENDEURS.get(genre, ("bdgest", "edistat"))]
    return meler(listes)


def tomes(noms):
    """{numéro: tome} de ce que les libraires de BD ont vendu d'une série. Le tome 3 en rayon veut dire que le 1 et le 2 existent."""
    cles, r = {cle_serie(n) for n in noms}, {}
    for x in lu("canalbd"):
        if x["serie"] and x["numero"] and cle_serie(x["serie"]) in cles:
            o = base.cache_lire(_cle(x)) or {}
            r.setdefault(x["numero"], {"titre": x["titre"] if cle_serie(x["titre"]) not in cles else "", "isbn13": o.get("isbn13"), "editeur": o.get("editeur"), "date": x["date"], "annee": int(x["date"][:4]) if x["date"] else None,
                                       "resume": o.get("resume") or "", "image": o.get("image") or x["image"]})
    return {n: r.get(n) or {} for n in range(1, max(r, default=0) + 1)} if max(r, default=0) <= 60 else r


def du_rayon(genre):
    """Les plus vendus en librairie qui relèvent d'un genre d'Apple."""
    return [o for o in vendus("livre") if o.get("rayon") and du_genre(o["rayon"], genre)]


def meler(listes):
    """Un titre de chaque liste à tour de rôle, sans doublon."""
    r, vus = [], set()
    for k in range(max(map(len, listes), default=0)):
        for l in listes:
            if k < len(l) and (c := (l[k]["genre"], cle_serie(l[k]["serie"] or l[k]["titre"]))) not in vus:
                vus.add(c)
                r.append(l[k])
    return r


# ---------- webtoons ----------
def titres_webtoon():
    """{nom d'origine écrit simplement: titre français} : la même série porte deux noms, et tes sources emploient tantôt l'un, tantôt l'autre."""
    return {cle_serie(x["nom"]): x["titre"] for site in ("webtoon-titres", "webtoon-aimes", "webtoon") for x in lu(site)}


def nom_francais(noms):
    t = titres_webtoon()
    return next((t[c] for n in noms if n and (c := cle_serie(n)) in t), None)


async def preparer():
    """Relit ce qui date, puis met une fiche sur les nouveaux titres. Rend vrai quand les palmarès ont changé."""
    neuf = False
    for site in SITES:
        neuf |= await relever(site)
        await asyncio.sleep(1)
    return bool(await retrouver()) or neuf
