"""Les lots qui réunissent plusieurs séries : à laquelle appartient chaque fichier, d'après le nom écrit devant son numéro."""
import re

from .texte import EXT_AUDIO, EXT_IMAGE, HABILLAGE, RE_CHAP, RE_TOME, TECHNIQUES, VIDES, _lettre, apostrophes, cle_serie, nettoyer, norm, numero_du_nom

SEPARENT = {"integrale", "integrales", "integral", "roman", "romans", "nouvelle", "nouvelles", "couleur", "color"}  # sans importance dans le nom d'une version, mais entre deux fichiers du même lot, c'est une autre édition
RE_DEVANT = re.compile(r"\W*(?:(?:[A-Za-z]{0,3}\d+[A-Za-z]?\s*[-_]\s*)+(?=\D)|(?:t|tome|vol(?:ume)?|n°|#)?\s*0*\d{1,3}(?:\.\d)?(?:[\s_.)–-]+|$))", re.I)  # « An4010-2-LanfeustdesEtoiles », « 01. L'ivoire du Magohamoth » : l'ordre de lecture, ou le tome
RE_NU = re.compile(r"(?<![\w.])0*\d{1,3}(?:\.\d)?(?![\w.])")
RE_LIAISON = re.compile(r"(?<=[a-zà-öø-ÿ]{3})(des|du|de|les|la|le|et)(?=[A-ZÀ-ÖØ-Þ])")
CACHE = 0xE000  # un chiffre qui fait partie du nom de la série est mis de côté dans cette plage, puis remis


def cles(nom):
    """De quoi reconnaître une série quelle que soit la façon de l'écrire : « TrollsdeTroy », « Rick & Morty »."""
    l = norm(nom).split()
    return {"".join(l), "".join(m for m in l if m not in VIDES), cle_serie(nom).replace(" ", "")} - {""}


class _Serie:
    """Une série, et de quoi reconnaître son nom dans celui d'un fichier."""
    def __init__(self, noms, auteurs):
        noms = [n for n in noms if n]
        siens = {m for n in noms for m in norm(n).split()}
        self.nom, self.auteurs = noms[0] if noms else "", list(auteurs or [])
        self.ecarter = VIDES | (TECHNIQUES - SEPARENT | {m for a in self.auteurs for m in norm(a).split()}) - siens
        self.colles = {"".join(l) for n in noms for l in (self.mots(n), [m for m in norm(n).split() if not re.search(r"\d", m)]) if l}
        self.chiffres = [re.compile(r"[\W_]+".join(map(re.escape, re.findall(r"\w+", n))), re.I) for n in noms if re.search(r"\d", n)]

    def mots(self, texte):
        return [m for m in norm(texte).split() if m not in self.ecarter and not re.search(r"\d", m)]

    def rang(self, texte):
        """0 : c'est elle. 1 : elle, dans une édition particulière. 2 : son nom et d'autres mots, une série dérivée. 3 : un autre nom. Avec les mots qui le disent."""
        l = self.mots(texte)
        i, j = max(((i, j) for i in range(len(l)) for j in range(i + 1, len(l) + 1) if "".join(l[i:j]) in self.colles), key=lambda x: (x[1] - x[0], -x[0]), default=(0, 0))
        if not j:
            return 3, tuple(l)
        plus = [m for m in l[:i] + l[j:] if len(m) > 1] + ([l[j]] if _lettre(l[j:], self.auteurs) else [])
        return (2 if set(plus) - HABILLAGE - SEPARENT else 1 if plus else 0), tuple(plus)

    def lire(self, nom):
        """(ce qui précède le numéro, ce qui le suit quand il est écrit en tête), dans un nom de fichier ou de dossier."""
        s = nettoyer(re.sub(r"^\s*(\[[^\]]*\]\s*)+(?=\S)", "", numero_du_nom(apostrophes(nom), [self.nom])))
        for r in self.chiffres:  # « 7 Seeds » : ce chiffre-là n'est pas un tome
            s = r.sub(lambda m: re.sub(r"\S*\d\S*", lambda x: "".join(chr(CACHE + ord(c)) for c in x[0]), m[0]), s)
        t = RE_DEVANT.match(s)
        reste = s[t.end():] if t else s
        m = RE_TOME.search(reste) or RE_CHAP.search(reste) or RE_NU.search(reste)
        return ("", reste) if t and not m else (reste[:m.start()] if m else reste, "")

    def situer(self, chemin):
        """(son rang, les mots qui le disent, le nom que porte ce fichier). À défaut d'un nom, c'est celui de son dossier. Sans l'un ni l'autre, il parle pour le lot entier."""
        p, titre = _parties(chemin), ""
        for x in p:
            avant, apres = self.lire(x)
            if self.mots(avant):
                return *self.rang(avant), avant
            if self.mots(apres):
                if self.rang(apres)[0] == 0:  # « 01 - Lanfeust de Troy »
                    return 0, (), apres
                titre = titre or apres  # « 01 - L'ivoire du Magohamoth » : le titre d'un tome, le dossier dit de quelle série
        return (*r, titre) if titre and (r := self.rang(titre))[0] < 3 else (1, (None,), titre or p[0])

    def suivre(self, chemin, groupes):
        """Un fichier sans numéro : celui de ces groupes dont il porte le nom, « LégendesdeTroy- Voyage aux Ombres », ou dont c'est le dossier."""
        for x in _parties(chemin):
            rang, plus = self.rang("".join(self.lire(x)))
            if rang < 2:
                return None
            if c := next((c for c in groupes if c[0] == rang and c[1] == plus[:len(c[1])]), None):
                return c


def _parties(chemin):
    """Le nom d'un fichier, puis ses dossiers, du plus près au plus loin. Une image ou une piste n'a pas de nom à elle."""
    *dossiers, nom = chemin.split("/")
    nom, _, e = nom.rpartition(".")
    return dossiers[::-1] if e.lower() in EXT_IMAGE + EXT_AUDIO and dossiers else [nom or e, *reversed(dossiers)]


def _lisible(nom):
    """« TrollsdeTroy- » se lit « Trolls de Troy »."""
    s = "".join(chr(ord(c) - CACHE) if CACHE <= ord(c) < CACHE + 0x1000 else c for c in nom).strip(" -–_")
    return s if " " in s else re.sub(r"(?<=[a-zà-öø-ÿ])(?=[A-ZÀ-ÖØ-Þ])", " ", RE_LIAISON.sub(r" \1", s))


def etrangers(chemins, nums, o):
    """Les fichiers d'un lot qui sont d'une autre série : {clé: le nom de cette série}. Dans « Lanfeust Univers de Troy », « TrollsdeTroy-T10 » n'est pas le tome 10 de Lanfeust.
    `chemins` et `nums` : {clé: chemin dans le lot}, {clé: numéro}. Un autre nom ne suffit pas : il faut que ses numéros répètent ceux de la série. Ses hors-séries, sans numéro, suivent."""
    s, par = _Serie([o.get("serie") or o.get("titre"), *(o.get("alias") or [])], o.get("auteurs")), {}
    if not s.colles:
        return {}
    if len({c.split("/")[0] for c in chemins.values()}) == 1 and all("/" in c for c in chemins.values()):
        chemins = {k: c.split("/", 1)[1] for k, c in chemins.items()}  # le dossier du lot lui-même ne distingue personne
    for k, n in nums.items():
        if n is not None:
            rang, plus, nom = s.situer(chemins[k])
            par.setdefault((rang, plus), []).append((k, n, nom))
    if len(par) < 2:
        return {}
    mieux, tomes = min(c[0] for c in par), {c: {n for _, n, _ in l} for c, l in par.items()}
    siens = {0} | {n for c in par if c[0] == mieux <= 1 for n in tomes[c]}
    autres = [c for c in par if (c[0] > mieux and tomes[c] & siens if mieux <= 1 else any(tomes[c] & tomes[x] for x in par if x != c))]
    noms = {c: _lisible(par[c][0][2]) for c in autres}
    r = {k: noms[c] for c in autres for k, _, _ in par[c]}
    return r | {k: noms[c] for k, n in nums.items() if n is None and (c := s.suivre(chemins[k], noms))}
