"""Reconnaître un comic au milieu des BD : les catalogues français rangent Batman et Astérix dans le même rayon."""
import re

from .texte import norm

# les héros et les séries qu'on ne confond avec rien d'autre, cherchés dans le titre
_TITRES = r"""batman|superman|supergirl|superboy|batgirl|batwoman|spider ?man|spider ?gwen|spider ?verse|x men|x force|new mutants|avengers|wolverine|deadpool|iron ?man|captain america|captain marvel|ms marvel
|hulk|daredevil|punisher|fantastic four|les quatre fantastiques|gardiens de la galaxie|marvels|justice league|wonder woman|green lantern|green arrow|aquaman|harley quinn|joker|nightwing|catwoman|suicide squad|teen titans
|watchmen|sandman|v pour vendetta|hellblazer|constantine|preacher|transmetropolitan|walking dead|hellboy|b p r d|bprd|sin city|tortues ninja|teenage mutant|judge dredd|locke (and |et )?key|y le dernier homme
|kick ass|black science|east of west|paper girls|monstress|sweet tooth|umbrella academy|scott pilgrim|swamp thing|doom patrol|invincible iron|venom|carnage|doctor strange|docteur strange|moon knight|black panther
|silver surfer|thanos|secret wars|civil war|house of x|age of ultron|marvel|dc comics|dc infinite|dceased|injustice|flashpoint|shazam|black adam|star wars|aliens?|predator|spawn|witchblade|the boys|astro city|bone
|miles morales|gwen stacy|she hulk|loki|thor|jessica jones|luke cage|iron fist|ghost rider|eternals|les eternels|inhumans|star lord|rocket raccoon|groot|ant man|black widow|hawkeye|deathstroke|red hood|robin
|lucifer|the authority|planetary|criminal|the flash|flash|stray bullets|southern bastards|something is killing|descender|ascender|gideon falls|black hammer|saga of the|usagi yojimbo|vampirella|red sonja|savage dragon"""
RE_TITRE = re.compile(r"\b(" + re.sub(r"\s*\n", "", _TITRES) + r")\b")
# courts ou ambigus : ils ne comptent que si le texte ou l'auteur le confirme
_FAIBLES = {"flash", "robin", "bone", "criminal", "lucifer", "thor", "loki", "groot", "alien", "aliens", "predator", "joker", "carnage", "civil war", "eternals", "les eternels", "injustice", "constantine", "invincible iron"}
_AUTEURS = {norm(a) for a in """Alan Moore, Frank Miller, Grant Morrison, Garth Ennis, Warren Ellis, Mark Millar, Brian Michael Bendis, Brian K. Vaughan, Robert Kirkman, Mike Mignola, Scott Snyder, Geoff Johns, Jeph Loeb, Tim Sale,
Stan Lee, Jack Kirby, Ed Brubaker, Jonathan Hickman, Jason Aaron, Rick Remender, Jeff Lemire, Tom King, Matt Fraction, Kelly Sue DeConnick, Gail Simone, Chris Claremont, John Byrne, Todd McFarlane, Jim Lee, Greg Rucka, Kurt Busiek, Mark Waid,
Peter David, Dan Slott, Ed Piskor, Chip Zdarsky, Charles Soule, Donny Cates, James Tynion IV, Sean Murphy, Sean Gordon Murphy, Bryan Lee O'Malley, Jeff Smith, Terry Moore, Joe Hill, Joe Kelly, Fiona Staples, Cullen Bunn, Joshua Williamson,
Tom Taylor, G. Willow Wilson, Brian Azzarello, Darwyn Cooke, David Mazzucchelli, Bill Sienkiewicz, Dave Gibbons, Peter Milligan, Jamie Delano, Steve Niles, Ben Templesmith, Eric Powell, Matt Kindt, Skottie Young, Marjorie Liu, Kieron Gillen,
Jamie McKelvie, Al Ewing, Nick Spencer, Chuck Dixon, Dennis O'Neil, Neal Adams, Marv Wolfman, George Pérez, Len Wein, Bernie Wrightson, Steve Ditko, John Romita Jr, John Romita, Ron Marz, Bill Willingham, Tim Seeley, Robert Venditti, Dan Jurgens,
Dan Abnett, Andy Lanning, Ram V, Jed MacKay, Gerry Duggan, Benjamin Percy, Christopher Priest, Jim Starlin, J. Michael Straczynski, Joe Michael Straczynski, Paul Dini, Mariko Tamaki, Stephanie Phillips, Phillip Kennedy Johnson, Kevin Eastman,
Peter Laird, Tom Waltz, Stan Sakai, Mike Carey, Neil Gaiman, Gerard Way, John Wagner, Pat Mills, Daniel Warren Johnson, Kyle Higgins, Saladin Ahmed, Greg Pak, Fabian Nicieza, Rob Liefeld, Roy Thomas, Marc Guggenheim, Chris Roberson, John Arcudi""".replace("\n", " ").split(",")}
RE_TEXTE = re.compile(r"cet album contient|contient\s*:?\s.{0,90}#\s?\d|\bcomics?[ -]?books?\b|\bcomics\b|super-?\s?h[ée]ros|\bmarvel\b|\bdc comics\b|\burban comics\b|\bpanini comics\b|\bissues? #?\d|\bcollect(s|ing)\b.{0,80}#\s?\d|eisner award|prix eisner|univers dc\b|\bgotham\b", re.I)
RE_NUMERO_US = re.compile(r"\(\d{4}(-\d{0,4})?\)\s*(#|t)\s?\d|#\d+\b", re.I)


# des BD européennes que leurs éditions américaines, bardées de prix Eisner, font passer pour des comics
RE_EUROPE = re.compile(r"(blacksad|corto maltese|thorgal|xiii|largo winch|lanfeust|asterix|tintin|les schtroumpfs|smurfs|lucky luke|valerian|l incal|the incal|la caste des meta barons|metabarons|the metabarons|persepolis|les cites obscures|beautiful darkness|jolies tenebres|le scorpion|sillage|aldebaran|okko|donjon|dungeon|spirou|gaston|blueberry|blake et mortimer|murena|djinn|le chat du rabbin|the rabbi s cat|snowpiercer|le transperceneige|moebius|arzach|ralph azham)\b")


def est_comic(titre, auteurs=(), texte=""):
    """Un héros connu, un auteur de comics, ou un texte qui le dit. Un seul indice faible ne suffit pas."""
    t = norm(titre)
    if RE_EUROPE.match(t):
        return False
    m = RE_TITRE.search(t)
    if m and m[0] not in _FAIBLES:
        return True
    auteur = any(norm(a) in _AUTEURS for a in auteurs or [])
    dit = bool(RE_TEXTE.search(texte or ""))
    return auteur or bool(RE_NUMERO_US.search(titre or "")) or dit and (bool(m) or len({m[0].lower() for m in RE_TEXTE.finditer(texte)}) > 1 or bool(re.search(r"cet album contient|contient\s*:?\s.{0,90}#\s?\d", texte, re.I)))
