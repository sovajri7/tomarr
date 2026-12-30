"""Les genres de ta bibliothèque. Les fiches en connaissent soixante-dix, écrits de toutes les façons ; il en reste une trentaine, rangés comme dans Découvrir."""
import functools
import re

from .texte import norm

# (id, nom, icône, famille, ce qui y mène une fois les accents retirés)
RAYONS = [
    ("shonen", "Shōnen", "eclair", "Pour qui", r"shonen"),
    ("seinen", "Seinen", "lunettes", "Pour qui", r"seinen"),
    ("shojo", "Shōjo", "rose", "Pour qui", r"shojo|josei"),
    ("jeunesse", "Jeunesse", "ourson", "Pour qui", r"enfants?|jeunesse|adolescents?|jeunes adultes|parascolaires?|^kids|children|^premiers? "),
    ("classiques", "Classiques", "colonne", "Romans", r"classiques?|classics?"),
    ("romans", "Romans et nouvelles", "livre", "Romans", r"^romans?$|nouvelles|litterature|litteraire|literary|^fiction$|contemporain"),
    ("poesie", "Poésie et théâtre", "plume", "Romans", r"poesie|theatre|poetry"),
    ("policier", "Policier et thriller", "enquete", "Genres", r"policier|thriller|enquete|mystere|mystery|suspense|crime|mafia|espionnage|detective"),
    ("sf", "Science-fiction", "planete", "Genres", r"science fiction|sci fi|dystopie|cyberpunk|steampunk|post apocalyptique|space opera|mecha"),
    ("fantasy", "Fantasy", "epee", "Genres", r"fantasy|isekai|mythologi"),
    ("surnaturel", "Surnaturel", "fantome", "Genres", r"surnaturel|supernatural|fantastique|paranormal"),
    ("horreur", "Horreur", "crane", "Genres", r"horreur|horror|zombies?|vampires?|epouvante"),
    ("action", "Action et combat", "poing", "Genres", r"\baction\b|arts martiaux|super heros"),
    ("aventure", "Aventure", "carte", "Genres", r"aventures?|adventure"),
    ("historique", "Historique", "sablier", "Genres", r"^historiques?$|romans? historiques?|western"),
    ("guerre", "Guerre", "bouclier", "Genres", r"guerres?|militaire|^war$"),
    ("romance", "Romance", "coeur", "Genres", r"romances?|romantique|amour"),
    ("drame", "Drame", "masque", "Genres", r"drames?|drama"),
    ("quotidien", "Vie quotidienne", "maison", "Genres", r"tranche de vie|slice of life|quotidien"),
    ("humour", "Humour", "sourire", "Genres", r"humour|comedie|comedy|satire"),
    ("sport", "Sport", "ballon", "Genres", r"\bsports?\b"),
    ("lgbt", "LGBT+", "arc", "Genres", r"lgbt|yaoi|yuri|boys love|girls love"),
    ("histoire", "Histoire", "colonne", "Savoirs", r"^histoire$|^history$|archeologie|histoire d"),
    ("biographie", "Biographies", "portrait", "Savoirs", r"biograph|memoires|temoignage"),
    ("societe", "Société", "foule", "Savoirs", r"societe|sociolog|ethnolog|anthropolog|sciences sociales|vie privee|essais"),
    ("politique", "Politique et droit", "tribune", "Savoirs", r"politique|\bdroit\b|actualite|geopolitique"),
    ("philosophie", "Philosophie", "amphore", "Savoirs", r"philosoph"),
    ("psychologie", "Psychologie", "tete", "Savoirs", r"psycholog"),
    ("sciences", "Sciences", "atome", "Savoirs", r"^sciences?$|science et nature|astronomie|physique|mathemat"),
    ("technologie", "Technologie", "ecran", "Savoirs", r"technolog|informatique|internet"),
    ("economie", "Économie et entreprise", "pieces", "Savoirs", r"economi|finance|entreprise|business|management"),
    ("arts", "Arts et musique", "palette", "Savoirs", r"^arts?$|musique|cinema|photograph|arts et"),
    ("mieux", "Développement personnel", "soleil", "Vie pratique", r"developpement personnel"),
    ("sante", "Santé", "pouls", "Vie pratique", r"^sante|bien etre|forme"),
    ("spirituel", "Spiritualité", "bougie", "Vie pratique", r"spiritualite|religions?"),
    ("cuisine", "Cuisine", "marmite", "Vie pratique", r"cuisine|recettes"),
    ("voyages", "Voyages", "boussole", "Vie pratique", r"voyages?"),
]
_MOTIFS = [(i, re.compile(r[4])) for i, r in enumerate(RAYONS)]
IDS = {r[0]: i for i, r in enumerate(RAYONS)}
NOMS = {i: r[1] for i, r in enumerate(RAYONS)}


@functools.lru_cache(4000)
def _un(g):
    n = norm(g)
    return tuple(i for i, m in _MOTIFS if m.search(n))


def ranger(genres):
    """Les genres de Tomarr pour ceux de la fiche : [numéros], dans l'ordre du plan."""
    return sorted({i for g in genres or [] for i in _un(g)})


def plan():
    return [{"id": i, "nom": nom, "icone": icone, "famille": famille} for i, nom, icone, famille, _ in RAYONS]


def avis(m):
    """(la note sur 5, combien de lecteurs l'ont donnée). Celle d'Amazon quand assez de monde a voté, sinon celle de Goodreads et de Hardcover : les mélanger donnerait un ordre que personne ne comprendrait. (0, 0) sans avis."""
    a, n = float(m.get("amazonRating") or 0), int(m.get("amazonReviewCount") or 1)
    autres = [(float(m[k + "Rating"]), int(m.get(k + "ReviewCount") or 1)) for k in ("goodreads", "hardcover") if m.get(k + "Rating")]
    if a and (n >= 20 or not autres):
        return round(a, 1), n
    n = sum(k for _, k in autres)
    return (round(sum(r * k for r, k in autres) / n, 1), n) if n else (0, 0)
