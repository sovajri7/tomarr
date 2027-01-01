"""Le plan du magasin : les départements de chaque onglet, et les rayons de chacun."""

# rayon -> (titre, numéro du genre chez Apple) : ses cent meilleures ventes en France
_VENTES = {
    "contemporain": ("Romans d'aujourd'hui", 10049), "nouvelles": ("Nouvelles", 10065), "contes": ("Contes, mythes et légendes", 11049), "essais-lit": ("Essais littéraires", 11044),
    "polar-enquete": ("Enquêtes et détectives", 10054), "polar-noir": ("Romans noirs", 10050), "polar-cosy": ("Enquêtes douces", 11259), "polar-histoire": ("Enquêtes historiques", 10051), "polar-police": ("Sur les pas de la police", 10052),
    "fantomes": ("Fantômes et maisons hantées", 10046), "romance-actuelle": ("Romance contemporaine", 10057), "romance-comedie": ("Comédies romantiques", 11042), "romance-histoire": ("Romance historique", 10059),
    "romance-paranormale": ("Romance paranormale", 10058), "romance-suspense": ("Romance et suspense", 10061), "romance-ados": ("Romance pour ados", 11040), "ados-romans": ("Romans pour ados", 11177),
    "enfants-histoires": ("Histoires à lire", 11112), "enfants-animaux": ("Animaux", 11087), "enfants-sciences": ("Premières sciences", 11160), "poesie": ("Poésie", 10093), "theatre": ("Théâtre", 11047),
    "bio-ecrivains": ("Vies d'écrivains", 11032), "bio-histoire": ("Figures de l'histoire", 11031), "bio-politique": ("Femmes et hommes politiques", 11035), "bio-arts": ("Musiciens, acteurs, artistes", 11027),
    "antiquite": ("Antiquité", 10072), "histoire-europe": ("Histoire de l'Europe", 10075), "histoire-guerre": ("Guerres et armées", 10078), "histoire-monde": ("Histoire du monde", 10080),
    "philosophie": ("Philosophie", 10091), "politique": ("Politique et actualité", 9034), "religion": ("Religions", 9018),
    "psychologie": ("Psychologie", 10094), "spiritualite": ("Spiritualité", 10004), "sante": ("Santé et bien-être", 9025), "forme": ("Forme et alimentation", 10069),
    "astronomie": ("Astronomie", 10111), "maths": ("Mathématiques", 10085), "nature": ("Nature", 10088), "physique": ("Physique", 10117), "informatique": ("Informatique", 9027), "programmation": ("Programmation", 10023),
    "finances": ("Finances personnelles", 10008), "investir": ("Investir", 10012), "entreprendre": ("Entreprendre", 10007), "management": ("Diriger une équipe", 10014), "marketing": ("Vendre et convaincre", 10006),
    "recettes": ("Livres de recettes", 10027), "cuisine-monde": ("Cuisines du monde", 10032), "boissons": ("Vins et boissons", 10026), "musique": ("Musique", 10087), "cinema": ("Cinéma", 11021), "photo": ("Photographie", 10092),
    "voyages": ("Guides et voyages", 9004), "recits-voyage": ("Récits de voyage", 10145), "voyage-afrique": ("En Afrique", 10139), "voyage-europe": ("En Europe", 10146), "voyage-asie": ("En Asie", 10140), "voyage-usa": ("Aux États-Unis", 10148),
    "sociologie": ("Sociologie", 11327), "societe-vie": ("Société", 11076), "societe": ("Sciences sociales", 10120), "anthropologie": ("Anthropologie", 11070), "archeologie": ("Archéologie", 11071), "criminologie": ("Affaires criminelles", 10149), "droit": ("Droit et justice", 10083),
    "economie": ("Économie", 10011), "finance": ("Finance", 10013), "carriere": ("Travail et carrière", 10010), "science-po": ("Science politique", 11264), "geopolitique": ("Géopolitique", 11261), "monde-affaires": ("Affaires du monde", 11266), "philo-politique": ("Philosophie politique", 11317),
    "education": ("Éducation", 10037), "dictionnaires": ("Dictionnaires", 10099), "encyclopedies": ("Encyclopédies", 10100), "atlas": ("Atlas et cartes", 10096), "medecine": ("Médecine", 10086), "psychiatrie": ("Psychiatrie", 11310), "neurosciences": ("Le cerveau", 11302), "nutrition": ("Nutrition", 11062),
    "aventure": ("Action et aventure", 10039), "familles": ("Histoires de famille", 11050), "lgbt": ("Romans LGBT+", 10045), "romance-lgbt": ("Romances LGBT+", 11043), "critique": ("Critique littéraire", 10084), "romance-noel": ("Romances de Noël", 11231), "romance-epicee": ("Romances épicées", 10056),
    "fantasy-epique": ("Grandes sagas", 11002), "fantasy-paranormale": ("Loups, vampires et sorcières", 11004), "fantasy-actuelle": ("Magie d'aujourd'hui", 11001), "polar-nouvelles": ("Nouvelles policières", 10053), "polar-femmes": ("Enquêtrices", 10055),
    "histoire-afrique": ("Afrique", 10070), "histoire-asie": ("Asie", 10073), "histoire-orient": ("Moyen-Orient", 10077), "histoire-ameriques": ("Amériques", 10071), "histoire-usa": ("États-Unis", 10079), "histoire-latine": ("Amérique latine", 10076),
    "christianisme": ("Christianisme", 10107), "islam": ("Islam", 10109), "judaisme": ("Judaïsme", 10110), "bouddhisme": ("Bouddhisme", 10106), "hindouisme": ("Hindouisme et yoga", 10108), "religions": ("Religions comparées", 11247), "bible": ("La Bible", 10003),
    "biologie": ("Biologie", 11065), "chimie": ("Chimie", 10112), "terre": ("Climat et planète", 10113), "ecologie": ("Écologie", 11066), "histoire-sciences": ("Histoire des sciences", 10115),
    "histoire-art": ("Histoire de l'art", 11234), "architecture": ("Art et architecture", 10002), "dessin": ("Dessin et peinture", 11026), "danse": ("Danse", 11019), "mode": ("Mode et design", 10035),
    "bio-femmes": ("Vies de femmes", 11039), "bio-soldats": ("Soldats et agents", 11034), "bio-savants": ("Scientifiques et inventeurs", 11037), "bio-foi": ("Vies spirituelles", 11036),
    "jeux": ("Jeux et stratégie", 10067), "animaux": ("Chiens, chats et compagnie", 10090), "cheval": ("Équitation", 11057), "football": ("Football", 10132), "entrainement": ("Entraînement", 10133), "velo": ("Cyclisme", 11056), "basket": ("Basket", 10122), "mer": ("Mer et natation", 10134), "montagne": ("Montagne", 10128),
    "couple": ("Vie de couple", 11274), "relations": ("Famille et relations", 10038), "cuisine-legere": ("Cuisine légère", 10028), "cuisine-fetes": ("Repas de fête", 10029), "cuisine-modes": ("Au four, à la poêle", 10030), "cuisine-produits": ("Par ingrédient", 10033),
    "bilingues": ("Lectures bilingues", 11277), "espagnol": ("Espagnol", 11293), "italien": ("Italien", 11286), "allemand": ("Allemand", 11283), "japonais": ("Japonais", 11287), "anglais": ("Anglais", 11281), "francais-langue": ("Langue française", 11009),
    "enfants-aventure": ("Aventure", 11113), "enfants-classiques": ("Les classiques", 11115), "enfants-magie": ("Magie et fantasy", 11119), "enfants-mysteres": ("Mystères", 11125), "enfants-contes": ("Contes et mythes", 11120), "enfants-jeux": ("Jeux et activités", 11132), "enfants-histoire": ("Histoire", 11135), "enfants-lecture": ("Apprendre à lire", 11154),
    "maison": ("Maison et loisirs", 9024), "jardin": ("Jardinage", 10068), "bricolage": ("Bricolage et loisirs créatifs", 10034), "famille": ("Parents et famille", 9030), "sport": ("Sports et plein air", 9035), "langues": ("Apprendre une langue", 10066),
}
RAYONS = {k: (t, "ventes", n) for k, (t, n) in _VENTES.items()}

# les listes de référence, préparées une fois pour toutes dans data/selections.json
RAYONS |= {k: (t, "liste", k) for k, t in {
    "cent": "Les cent livres du siècle, selon Le Monde et la Fnac", "ideale": "Les cent meilleurs livres de tous les temps", "francais": "Les grands classiques français", "goncourt": "Prix Goncourt", "libraires": "Prix des Libraires",
    "policier-prix": "Grand prix de littérature policière", "hugo": "Prix Hugo", "angouleme": "Primés à Angoulême", "audio-francais": "Les grands classiques à écouter", "audio-cent": "Les cent livres du siècle, à écouter",
    "bd-essentielles": "Les BD à avoir lues", "bd-classiques": "Les grands classiques", "bd-fantasy": "Fantasy", "bd-western": "Western", "bd-espionnage": "Espionnage et complots", "bd-horreur": "Horreur et fantastique", "bd-guerre": "Les guerres du vingtième siècle", "bd-antiquite": "Antiquité et mythes",
    "bd-reportage": "Reportages dessinés", "bd-societe": "Société et idées", "bd-sciences": "Sciences en images", "bd-biographies": "Vies dessinées", "bd-vie": "Récits de vie", "bd-romans": "Romans adaptés en BD", "bd-amour": "Histoires d'amour",
    "comics-fantasy": "Fantasy", "comics-cultes": "Séries cultes", "comics-heroines": "Héroïnes", "comics-antiheros": "Antihéros", "comics-ecrans": "Films, séries et jeux vidéo", "comics-vrai": "Histoires vraies",
    "audio-ideale": "La bibliothèque idéale, à écouter", "audio-goncourt": "Prix Goncourt à écouter", "audio-libraires": "Prix des Libraires à écouter", "audio-policier-prix": "Polars primés à écouter",
}.items()}

# Les comics : par maison, par héros, puis par humeur
RAYONS |= {
    "comics-essentiels": ("Les indispensables", "liste", "comics-essentiels"), "comics-ventes": ("Comics les plus vendus", "comics", None),
    "comics-marvel": ("Marvel en ce moment", "comics", ("marvel panini", "marvel must-have", "marvel deluxe")), "comics-spiderman": ("Spider-Man", "comics", ("spider-man", "miles morales")),
    "comics-xmen": ("X-Men", "comics", ("x-men", "wolverine")), "comics-avengers": ("Avengers", "comics", ("avengers marvel", "iron man", "captain america", "thor marvel", "hulk marvel")),
    "comics-rue": ("Les héros de la rue", "comics", ("daredevil", "punisher marvel", "moon knight", "jessica jones")),
    "comics-dc": ("DC en ce moment", "comics", ("dc comics urban", "justice league", "wonder woman", "green lantern", "suicide squad")), "comics-batman": ("Batman", "comics", ("batman", "joker batman", "nightwing")), "comics-superman": ("Superman", "comics", ("superman", "supergirl")),
    "comics-inde": ("Loin des super-héros", "comics", ("robert kirkman", "brian k. vaughan", "jeff lemire", "rick remender", "matt kindt", "urban indies")), "comics-horreur": ("Horreur", "comics", ("walking dead", "hellboy mignola", "locke key", "james tynion", "steve niles")),
    "comics-sf": ("Science-fiction", "comics", ("transmetropolitan", "black science", "descender lemire", "judge dredd", "east of west", "saga vaughan")), "comics-starwars": ("Star Wars", "comics", ("star wars panini", "star wars dark vador", "star wars delcourt")),
    "comics-noir": ("Polars", "comics", ("ed brubaker", "sin city", "100 bullets", "greg rucka", "azzarello")), "comics-moore": ("Alan Moore", "comics", ("alan moore",)), "comics-miller": ("Frank Miller", "comics", ("frank miller",)),
    "comics-jeunesse": ("Pour les plus jeunes", "comics", ("tortues ninja", "marvel action", "bone jeff smith", "batman jeunesse urban kids")),
}

# Audible, passé au tamis : une vraie voix, et un éditeur reconnu ou beaucoup de bonnes notes
RAYONS |= {
    "audio": ("Les plus écoutés en ce moment", "audible", {}), "audio-neuf": ("Livres audio tout juste sortis", "audible", {"neuf": True}),
    "audio-classiques": ("D'autres classiques", "audible", {"categorie": "21229007031"}), "audio-antique": ("Antiquité et Moyen Âge", "audible", {"categorie": "21229014031"}),
    "audio-theatre": ("Théâtre", "audible", {"categorie": "21229017031"}), "audio-poesie": ("Poésie", "audible", {"categorie": "21229008031"}), "audio-romans": ("Romans français", "audible", {"categorie": "21230553031"}), "audio-monde": ("Romans du monde", "audible", {"categorie": "21229018031"}),
    "audio-policier": ("Policiers", "audible", {"categorie": "21228905031"}), "audio-thriller": ("Thrillers", "audible", {"categorie": "21228906031"}), "audio-science-fiction": ("Science-fiction", "audible", {"categorie": "21229020031"}), "audio-fantasy": ("Fantasy", "audible", {"categorie": "21229021031"}),
    "audio-horreur": ("Horreur", "audible", {"categorie": "21229011031"}), "audio-histoire": ("Histoire", "audible", {"categorie": "21228890031"}), "audio-philo": ("Philosophie", "audible", {"categorie": "21228928031"}), "audio-bio": ("Vies et mémoires", "audible", {"categorie": "21228881031"}),
    "audio-sciences": ("Sciences", "audible", {"categorie": "21228897031"}), "audio-jeunesse": ("Pour les enfants", "audible", {"categorie": "21228877031"}), "audio-contes": ("Contes", "audible", {"categorie": "21228912031"}), "audio-ados": ("Pour les ados", "audible", {"categorie": "21228895031"}),
    "audio-romance": ("Romance", "audible", {"categorie": "21228893031"}), "audio-mieux": ("Développement personnel", "audible", {"categorie": "21228892031"}),
    **{"audio-" + i: (t, "audible", {"categorie": str(n)}) for i, t, n in (
        ("sociologie", "Sociologie", 21228931031), ("societe", "Sciences sociales", 21228930031), ("anthropologie", "Anthropologie", 21228934031), ("politique", "Politique", 21228929031), ("economie", "Économie", 21229035031), ("argent", "Argent", 21229033031), ("management", "Diriger", 21228992031), ("reussite", "Réussir", 21228993031),
        ("psycho", "Psychologie", 21229049031), ("medecine", "Médecine", 21229048031), ("forme", "Corps et forme", 21229055031), ("humour", "Humour", 34003928031), ("crimes", "Affaires criminelles", 21228980031), ("roman-histoire", "Romans historiques", 21229010031), ("aventure", "Aventure", 21229016031), ("nouvelles", "Nouvelles", 21229005031),
        ("spiritualite", "Spiritualité", 21228973031), ("bouddhisme", "Bouddhisme", 21228977031), ("christianisme", "Christianisme", 21228976031), ("voyage", "Récits de voyage", 21229073031), ("arts", "Arts", 21228886031), ("musique", "Musique", 21229024031), ("nature", "Nature", 21228945031), ("sport", "Sportifs", 21228989031),
        ("france", "Histoire de France", 21229922031), ("europe", "Histoire de l'Europe", 21229067031), ("guerre", "Guerres", 21229059031), ("femmes", "Vies de femmes", 21228981031), ("ecrivains", "Vies d'écrivains", 21228987031), ("politiques", "Femmes et hommes politiques", 21228988031), ("lgbt", "LGBT+", 21228883031), ("parents", "Parents", 21229083031), ("relations", "Couple et relations", 21229084031),
        ("enfants-romans", "Romans pour enfants", 21228924031), ("enfants-magie", "Magie et science-fiction", 21228926031), ("ados-magie", "Magie et science-fiction pour ados", 21229103031), ("ados-romans", "Romans pour ados", 21229110031), ("comedie", "Comédies romantiques", 21229087031), ("romance-histoire", "Romances historiques", 21229093031), ("romance-magie", "Romances fantastiques", 21229095031))},
    "audio-voix1": ("", "voix", 0), "audio-voix2": ("", "voix", 1), "audio-voix3": ("", "voix", 2), "audio-gratuits": ("Classiques gratuits, lus par des bénévoles", "librivox", None),
    "bd-libres": ("Offertes par leurs auteurs", "libre", "bd"), "manga-libres": ("Créations françaises, à lire gratuitement", "originaux", None),
}
VOIX = ["Denis Podalydès", "Guillaume Gallienne", "André Dussollier", "Fabrice Luchini", "Michael Lonsdale", "Robin Renucci", "Daniel Mesguich", "Jacques Gamblin", "Isabelle Carré", "Thibault de Montalembert", "Loïc Corbery", "Dominique Blanc",
        "Lambert Wilson", "Fanny Ardant", "Eric Caravaca", "Marie-Christine Barrault", "Jean-Louis Trintignant", "Pierre Arditi", "Clara Brajtman", "Michel Vuillermoz", "Christian Gonon", "Karin Viard"]

# Mangas et webtoons : le public visé d'abord, comme en librairie, puis les thèmes (étiquettes d'AniList)
for _p, _tag in (("shonen", "Shounen"), ("seinen", "Seinen"), ("shojo", "Shoujo"), ("josei", "Josei")):
    _b = {"countryOfOrigin": "JP", "tag": _tag}
    RAYONS |= {_p: ("En ce moment", "anilist", {**_b, "sort": "TRENDING_DESC"}), _p + "-lus": ("Les incontournables", "anilist", {**_b, "sort": "POPULARITY_DESC"}), _p + "-notes": ("Les mieux notés", "anilist", {**_b, "sort": "SCORE_DESC"}),
               _p + "-finis": ("Séries terminées", "anilist", {**_b, "sort": "POPULARITY_DESC", "status": "FINISHED", "volumes_lesser": 21})}
    for _g, _t in (("Action", "Action"), ("Romance", "Romance"), ("Comedy", "Comédie"), ("Drama", "Drame"), ("Fantasy", "Fantastique"), ("Psychological", "Psychologique"), ("Slice of Life", "Tranches de vie")):
        RAYONS[f"{_p}-{_g.lower().replace(' ', '-')}"] = (_t, "anilist", {**_b, "sort": "POPULARITY_DESC", "genre": _g})
for _i, _t, _tag in (("isekai", "Isekai : projetés dans un autre monde", "Isekai"), ("histo", "Mangas historiques", "Historical"), ("samourai", "Samouraïs", "Samurai"), ("miam", "Mangas gourmands", "Food"), ("musicaux", "Mangas musicaux", "Band"), ("post-apo", "Après la fin du monde", "Post-Apocalyptic"),
                     ("survie", "Jeux mortels", "Death Game"), ("cyberpunk", "Cyberpunk", "Cyberpunk"), ("vampires", "Vampires", "Vampire"), ("mafia", "Yakuzas", "Yakuza")):
    RAYONS["m-" + _i] = (_t, "anilist", {"countryOfOrigin": "JP", "sort": "POPULARITY_DESC", "tag": _tag})
for _i, _t, _tag in (("systeme", "Chasseurs et donjons", "Dungeon"), ("reincarnation", "Réincarnations", "Reincarnation"), ("retour", "Retour dans le passé", "Time Manipulation"), ("vilaine", "La vilaine de l'histoire", "Villainess"), ("arts-martiaux", "Arts martiaux", "Martial Arts"), ("ecole", "À l'école", "School")):
    RAYONS["w-" + _i] = (_t, "anilist", {"countryOfOrigin": "KR", "sort": "POPULARITY_DESC", "tag": _tag})


# Les thèmes ne gardent que les séries dont c'est vraiment le sujet : sans ce seuil, les mêmes géants reviennent partout.
RAYONS |= {"m-" + i: (t, "anilist", {"countryOfOrigin": "JP", "sort": "POPULARITY_DESC", "minimumTagRank": 75, "tag": g}) for i, t, g in (
    ("combat", "Arts martiaux", "Martial Arts"), ("pouvoirs", "Superpouvoirs", "Super Power"), ("demons", "Démons", "Demons"), ("ninjas", "Ninjas", "Ninja"), ("sabre", "Combats au sabre", "Swordplay"), ("espions", "Espionnage", "Espionage"), ("detectives", "Détectives", "Detective"), ("police", "Police", "Police"), ("crime", "Crime", "Crime"),
    ("gangs", "Gangs", "Gangs"), ("voyous", "Voyous", "Delinquents"), ("medecine", "Médecine", "Medicine"), ("animaux", "Animaux", "Animals"), ("guerre", "Guerre", "War"), ("armee", "Armée", "Military"), ("politique", "Politique", "Politics"), ("philo", "Grandes questions", "Philosophy"), ("voyage", "Voyages", "Travel"),
    ("bl", "Boys' love", "Boys' Love"), ("gl", "Girls' love", "Yuri"), ("football", "Football", "Football"), ("basket", "Basket", "Basketball"), ("boxe", "Boxe", "Boxing"), ("volley", "Volley", "Volleyball"), ("baseball", "Baseball", "Baseball"), ("tennis", "Tennis", "Tennis"), ("velo", "Vélo", "Cycling"),
    ("paris", "Jeux d'argent", "Gambling"), ("jeux-video", "Jeux vidéo", "Video Games"), ("cartes", "Jeux de cartes", "Card Battle"), ("ecrire", "Écrire", "Writing"), ("dessiner", "Dessiner", "Drawing"), ("mode", "Mode", "Fashion"), ("idoles", "Idoles", "Idol"), ("scene", "Acteurs et scène", "Acting"),
    ("mythes", "Mythologie", "Mythology"), ("yokai", "Yōkai", "Youkai"), ("revenants", "Fantômes", "Ghost"), ("zombies", "Zombies", "Zombie"), ("robots", "Robots", "Robots"), ("espace", "Espace", "Space"), ("temps", "Voyages dans le temps", "Time Manipulation"), ("dystopie", "Dystopies", "Dystopian"),
    ("vecu", "Récits vécus", "Autobiographical"), ("grandir", "Grandir", "Coming of Age"), ("familles", "En famille", "Family Life"), ("doux", "Tout en douceur", "Iyashikei"), ("enfants", "Pour les enfants", "Kids"), ("bureau", "Vie de bureau", "Office"), ("travail", "Métiers", "Work"),
    ("dragons", "Dragons", "Dragons"), ("sorcieres", "Sorcières", "Witch"), ("pirates", "Pirates", "Pirates"), ("vengeance", "Vengeance", "Revenge"), ("heros", "Super-héros", "Superhero"), ("ecole", "Au lycée", "School"), ("magie", "Magie", "Magic"))}
RAYONS |= {"m-" + i: (t, "anilist", {"countryOfOrigin": "JP", "sort": "POPULARITY_DESC", "genre": g}) for i, t, g in (("mecha", "Robots géants", "Mecha"), ("magiques", "Filles magiques", "Mahou Shoujo"), ("musique", "Musique", "Music"), ("surnaturel", "Surnaturel", "Supernatural"), ("frisson", "Suspense", "Thriller"))}
RAYONS |= {"m-anciens": ("Avant 1990", "anilist", {"countryOfOrigin": "JP", "sort": "POPULARITY_DESC", "startDate_lesser": 19900101}), "m-90": ("Les années 90", "anilist", {"countryOfOrigin": "JP", "sort": "POPULARITY_DESC", "startDate_greater": 19891231, "startDate_lesser": 20000101}),
           "m-2000": ("Les années 2000", "anilist", {"countryOfOrigin": "JP", "sort": "POPULARITY_DESC", "startDate_greater": 19991231, "startDate_lesser": 20100101})}
RAYONS |= {"w-" + i: (t, "anilist", {"countryOfOrigin": "KR", "sort": "POPULARITY_DESC", "minimumTagRank": 65, "tag": g}) for i, t, g in (
    ("isekai", "Dans un autre monde", "Isekai"), ("vengeance", "Vengeance", "Revenge"), ("pouvoirs", "Superpouvoirs", "Super Power"), ("magie", "Magie", "Magic"), ("bureau", "Amours de bureau", "Office"), ("cour", "Rois et duchesses", "Royal Affairs"), ("jeux-video", "Dans un jeu vidéo", "Video Games"), ("armee", "Armée", "Military"),
    ("vampires", "Vampires", "Vampire"), ("zombies", "Zombies", "Zombie"), ("survie", "Survie", "Survival"), ("histo", "Historique", "Historical"), ("bl", "Boys' love", "Boys' Love"), ("gl", "Girls' love", "Yuri"), ("demons", "Démons", "Demons"), ("dieux", "Dieux", "Gods"), ("cuisine", "Cuisine", "Food"), ("medecine", "Médecine", "Medicine"),
    ("scene", "Acteurs et idoles", "Acting"), ("metiers", "Métiers", "Work"), ("voyous", "Voyous", "Delinquents"), ("sabre", "Combats au sabre", "Swordplay"), ("familles", "En famille", "Family Life"), ("mariage", "Mariages arrangés", "Marriage"), ("murim", "Murim", "Wuxia"), ("detectives", "Détectives", "Detective"), ("crime", "Crime", "Crime"), ("fin", "Après la fin du monde", "Post-Apocalyptic"))}
RAYONS |= {"w-" + i: (t, "anilist", {"countryOfOrigin": "KR", "sort": "POPULARITY_DESC", "genre": g}) for i, t, g in (("surnaturel", "Surnaturel", "Supernatural"), ("frisson", "Suspense", "Thriller"))}


# Le bout de chaque rayon : tout le fonds de la librairie dans ce genre, du plus lu au moins connu.
FONDS_BD = {"action": "aventure", "sf": "sf", "policier": "policier", "histoire": "histoire", "humour": "humour", "jeunesse": "jeunesse", "western": "western", "fantasy": "fantasy", "espionnage": "espionnage", "horreur": "horreur", "guerre": "guerre", "antiquite": "antiquite", "reportage": "reportage", "societe": "societe",
            "sciences": "sciences", "biographies": "biographies", "vie": "vie", "romans": "romans", "amour": "amour"}
RAYONS |= {"fonds-bd-" + i: ("Tout le rayon", "fonds", {"genre": "bd", "theme": t}) for i, t in FONDS_BD.items()} | {"fonds-" + g: ("Tout le rayon", "fonds", {"genre": g}) for g in ("livre", "bd", "comic")}
RAYONS |= {k: (t, "liste", k) for k, t in {"bd-action": "Action et aventure", "bd-sf": "Science-fiction et fantastique", "bd-policier": "Polars en images", "bd-histoire": "L'histoire en BD", "bd-humour": "Pour rire", "bd-jeunesse": "BD jeunesse"}.items()}


# onglet -> [(id, nom, icône, rayons, famille)]. Les familles se suivent, comme les allées d'une librairie.
DEPARTEMENTS = {
    "livre": [
        ("d-litterature", "Littérature", "plume", "litterature contemporain goncourt libraires familles nouvelles contes", "Romans"),
        ("d-classiques", "Classiques", "colonne", "francais cent ideale classiques", "Romans"),
        ("d-policier", "Policier et thriller", "enquete", "policier policier-prix polar-enquete polar-noir polar-histoire polar-cosy polar-police polar-femmes polar-nouvelles", "Romans"),
        ("d-sf", "Science-fiction", "planete", "sf hugo", "Romans"),
        ("d-fantasy", "Fantasy", "epee", "fantasy fantasy-epique fantasy-paranormale fantasy-actuelle", "Romans"),
        ("d-horreur", "Horreur", "fantome", "horreur fantomes", "Romans"),
        ("d-aventure", "Aventure", "carte", "aventure", "Romans"),
        ("d-historique", "Romans historiques", "couronne", "historique", "Romans"),
        ("d-romance", "Romance", "coeur", "romance romance-actuelle romance-comedie romance-histoire romance-paranormale romance-suspense romance-noel romance-epicee", "Romans"),
        ("d-lgbt", "LGBT+", "arc", "lgbt romance-lgbt", "Romans"),
        ("d-theatre", "Poésie et théâtre", "masque", "poesie theatre", "Romans"),
        ("d-humour", "Humour", "sourire", "humour", "Romans"),
        ("d-enfants", "Enfants", "ourson", "enfants enfants-histoires enfants-aventure enfants-magie enfants-mysteres enfants-classiques enfants-contes enfants-animaux enfants-sciences enfants-histoire enfants-jeux enfants-lecture", "Jeunesse"),
        ("d-ados", "Ados", "eclair", "ados ados-romans romance-ados", "Jeunesse"),
        ("d-histoire", "Histoire", "sablier", "histoire histoire-monde histoire-europe antiquite histoire-guerre histoire-afrique histoire-asie histoire-orient histoire-ameriques histoire-usa histoire-latine", "Savoirs"),
        ("d-sociologie", "Sociologie", "foule", "sociologie societe-vie societe essais", "Savoirs"),
        ("d-anthropologie", "Anthropologie", "amphore", "anthropologie archeologie", "Savoirs"),
        ("d-philosophie", "Philosophie", "tete", "philosophie philo-politique essais-lit", "Savoirs"),
        ("d-politique", "Politique", "tribune", "politique science-po geopolitique monde-affaires", "Savoirs"),
        ("d-economie", "Économie", "pieces", "economie finance", "Savoirs"),
        ("d-droit", "Droit et justice", "balance", "droit criminologie", "Savoirs"),
        ("d-psychologie", "Psychologie", "bulle", "psychologie psychiatrie neurosciences", "Savoirs"),
        ("d-religion", "Religions", "bougie", "religion religions christianisme bible islam judaisme bouddhisme hindouisme", "Savoirs"),
        ("d-sciences", "Sciences", "atome", "sciences astronomie physique maths biologie chimie histoire-sciences", "Savoirs"),
        ("d-nature", "Nature et écologie", "feuille", "nature ecologie terre", "Savoirs"),
        ("d-informatique", "Informatique", "ecran", "informatique programmation", "Savoirs"),
        ("d-education", "École et dictionnaires", "crayon", "education dictionnaires encyclopedies francais-langue", "Savoirs"),
        ("d-bio", "Biographies", "portrait", "bio bio-ecrivains bio-histoire bio-politique bio-arts bio-femmes bio-savants bio-soldats bio-foi", "Arts et vies"),
        ("d-arts", "Arts", "palette", "histoire-art dessin architecture photo mode danse", "Arts et vies"),
        ("d-musique", "Musique et cinéma", "note", "musique cinema", "Arts et vies"),
        ("d-critique", "Autour des livres", "livre", "critique bio-ecrivains", "Arts et vies"),
        ("d-mieux", "Développement personnel", "soleil", "developpement spiritualite", "Vie pratique"),
        ("d-sante", "Santé", "pouls", "sante forme nutrition medecine", "Vie pratique"),
        ("d-cuisine", "Cuisine", "marmite", "cuisine recettes cuisine-monde cuisine-legere cuisine-modes cuisine-produits cuisine-fetes boissons", "Vie pratique"),
        ("d-famille", "Parents et couple", "berceau", "famille relations couple", "Vie pratique"),
        ("d-loisirs", "Maison et jardin", "maison", "maison jardin bricolage", "Vie pratique"),
        ("d-animaux", "Animaux", "patte", "animaux cheval", "Vie pratique"),
        ("d-sport", "Sport", "ballon", "sport entrainement football velo basket mer montagne", "Vie pratique"),
        ("d-jeux", "Jeux", "de", "jeux", "Vie pratique"),
        ("d-voyages", "Voyages", "boussole", "voyages recits-voyage voyage-europe voyage-asie voyage-afrique voyage-usa atlas", "Vie pratique"),
        ("d-langues", "Langues", "langues", "langues bilingues anglais espagnol italien allemand japonais", "Vie pratique"),
        ("d-argent", "Argent et entreprise", "courbe", "business finances investir entreprendre management marketing carriere", "Vie pratique"),
    ],
    "bd": [
        ("d-bd-essentielles", "À avoir lues", "etoile", "bd-essentielles", "Pour commencer"), ("d-bd-classiques", "Classiques", "colonne", "bd-classiques", "Pour commencer"), ("d-bd-prix", "Primées", "medaille", "angouleme", "Pour commencer"), ("d-bd-romans", "Romans graphiques", "plume", "romans-graphiques", "Pour commencer"), ("d-bd-autres", "À découvrir", "cadeau", "bd-autres", "Pour commencer"),
        ("d-bd-action", "Aventure", "carte", "bd-action", "Aventure"), ("d-bd-western", "Western", "chapeau", "bd-western", "Aventure"), ("d-bd-fantasy", "Fantasy", "epee", "bd-fantasy", "Aventure"), ("d-bd-sf", "Science-fiction", "planete", "bd-sf", "Aventure"),
        ("d-bd-policier", "Polar", "enquete", "bd-policier", "Frissons"), ("d-bd-espionnage", "Espionnage", "lunettes", "bd-espionnage", "Frissons"), ("d-bd-horreur", "Horreur", "fantome", "bd-horreur", "Frissons"),
        ("d-bd-histoire", "Histoire", "sablier", "bd-histoire", "Le monde vrai"), ("d-bd-guerre", "Guerres", "casque", "bd-guerre", "Le monde vrai"), ("d-bd-antiquite", "Antiquité", "amphore", "bd-antiquite", "Le monde vrai"), ("d-bd-reportage", "Reportages", "micro", "bd-reportage", "Le monde vrai"),
        ("d-bd-societe", "Société et idées", "foule", "bd-societe", "Le monde vrai"), ("d-bd-sciences", "Sciences", "atome", "bd-sciences", "Le monde vrai"), ("d-bd-biographies", "Biographies", "portrait", "bd-biographies", "Le monde vrai"),
        ("d-bd-vie", "Récits de vie", "bulle", "bd-vie", "Cœur et rire"), ("d-bd-amour", "Amour", "coeur", "bd-amour", "Cœur et rire"), ("d-bd-adaptes", "Romans adaptés", "livre", "bd-romans", "Cœur et rire"), ("d-bd-humour", "Humour", "sourire", "bd-humour", "Cœur et rire"), ("d-bd-jeunesse", "Jeunesse", "ourson", "bd-jeunesse", "Cœur et rire"),
    ],
    "comic": [
        ("d-c-indispensables", "Indispensables", "etoile", "comics-essentiels", "Pour commencer"), ("d-c-cultes", "Séries cultes", "couronne", "comics-cultes", "Pour commencer"), ("d-c-inde", "Indépendants", "plume", "comics-inde comics-moore comics-miller", "Pour commencer"),
        ("d-c-marvel", "Marvel", "eclair", "comics-marvel comics-spiderman comics-xmen comics-avengers comics-rue", "Super-héros"), ("d-c-dc", "DC", "bouclier", "comics-dc comics-batman comics-superman", "Super-héros"), ("d-c-heroines", "Héroïnes", "cape", "comics-heroines", "Super-héros"), ("d-c-antiheros", "Antihéros", "crane", "comics-antiheros", "Super-héros"),
        ("d-c-sf", "Science-fiction", "planete", "comics-sf", "Genres"), ("d-c-starwars", "Star Wars", "epee", "comics-starwars", "Genres"), ("d-c-fantasy", "Fantasy", "sorcier", "comics-fantasy", "Genres"), ("d-c-horreur", "Horreur", "fantome", "comics-horreur", "Genres"), ("d-c-noir", "Polar", "enquete", "comics-noir", "Genres"),
        ("d-c-vrai", "Histoires vraies", "portrait", "comics-vrai", "Genres"), ("d-c-ecrans", "Films et jeux vidéo", "ecran", "comics-ecrans", "Genres"), ("d-c-jeunesse", "Jeunesse", "ourson", "comics-jeunesse", "Genres"),
    ],
    "manga": [
        ("d-shonen", "Shōnen", "eclair", "shonen shonen-lus shonen-notes shonen-finis shonen-action shonen-fantasy shonen-comedy shonen-romance shonen-drama", "Pour qui"),
        ("d-seinen", "Seinen", "lunettes", "seinen seinen-lus seinen-notes seinen-finis seinen-psychological seinen-action seinen-drama seinen-fantasy seinen-slice-of-life", "Pour qui"),
        ("d-shojo", "Shōjo", "coeur", "shojo shojo-lus shojo-notes shojo-finis shojo-romance shojo-fantasy shojo-comedy shojo-drama", "Pour qui"),
        ("d-josei", "Josei", "rose", "josei josei-lus josei-notes josei-romance josei-drama josei-slice-of-life", "Pour qui"),
        ("d-m-enfants", "Enfants", "ourson", "m-enfants", "Pour qui"), ("d-m-anciens", "Classiques", "colonne", "m-anciens m-90 m-2000", "Pour qui"),
        ("d-m-combat", "Combat", "poing", "m-combat m-pouvoirs m-heros m-action", "Aventure"), ("d-m-fantasy", "Fantasy", "epee", "m-fantasy m-dragons m-pirates", "Aventure"), ("d-m-isekai", "Isekai", "porte", "m-isekai", "Aventure"), ("d-m-magie", "Magie", "sorcier", "m-magie m-sorcieres m-magiques", "Aventure"),
        ("d-m-sf", "Science-fiction", "planete", "m-sci-fi m-espace m-temps m-cyberpunk m-dystopie m-post-apo", "Aventure"), ("d-m-robots", "Robots", "robot", "m-mecha m-robots", "Aventure"), ("d-m-samourai", "Samouraïs et ninjas", "sabre", "m-samourai m-ninjas m-sabre", "Aventure"), ("d-m-histoire", "Historique", "sablier", "m-histo", "Aventure"), ("d-m-guerre", "Guerre", "casque", "m-guerre m-armee", "Aventure"),
        ("d-m-horreur", "Horreur", "fantome", "m-horror m-zombies m-revenants", "Frissons"), ("d-m-survie", "Jeux mortels", "crane", "m-survie", "Frissons"), ("d-m-demons", "Vampires et démons", "chauvesouris", "m-vampires m-demons m-surnaturel", "Frissons"), ("d-m-yokai", "Yōkai et légendes", "bougie", "m-yokai m-mythes", "Frissons"),
        ("d-m-psycho", "Psychologique", "tete", "m-psychological m-frisson m-vengeance", "Frissons"), ("d-m-mystere", "Enquêtes", "enquete", "m-mystery m-detectives m-police", "Frissons"), ("d-m-mafia", "Yakuzas et voyous", "de", "m-mafia m-gangs m-voyous m-crime", "Frissons"), ("d-m-espions", "Espionnage", "loupe", "m-espions", "Frissons"),
        ("d-m-romance", "Romance", "coeur", "m-romance m-drama", "Cœur et quotidien"), ("d-m-lgbt", "Boys' love et girls' love", "arc", "m-bl m-gl", "Cœur et quotidien"), ("d-m-ecole", "Au lycée", "crayon", "m-ecole m-grandir", "Cœur et quotidien"), ("d-m-vie", "Vie quotidienne", "maison", "m-slice-of-life m-doux m-familles", "Cœur et quotidien"), ("d-m-humour", "Humour", "sourire", "m-comedy", "Cœur et quotidien"), ("d-m-vecu", "Récits vécus", "portrait", "m-vecu", "Cœur et quotidien"),
        ("d-m-sport", "Sport", "ballon", "m-sports m-football m-basket m-volley m-boxe m-baseball m-tennis m-velo", "Passions"), ("d-m-jeux", "Jeux", "manette", "m-jeux-video m-paris m-cartes", "Passions"), ("d-m-musique", "Musique et scène", "note", "m-musique m-musicaux m-idoles m-scene", "Passions"), ("d-m-arts", "Dessin, écriture, mode", "palette", "m-dessiner m-ecrire m-mode", "Passions"),
        ("d-m-miam", "Cuisine", "marmite", "m-miam", "Passions"), ("d-m-medecine", "Médecine", "pouls", "m-medecine", "Passions"), ("d-m-travail", "Travail", "mallette", "m-bureau m-travail", "Passions"), ("d-m-animaux", "Animaux", "patte", "m-animaux", "Passions"), ("d-m-voyage", "Voyages", "boussole", "m-voyage", "Passions"), ("d-m-idees", "Grandes idées", "bulle", "m-philo m-politique", "Passions"),
    ],
    "webtoon": [
        ("d-w-action", "Action", "eclair", "w-action w-pouvoirs", "Aventure"), ("d-w-murim", "Arts martiaux", "poing", "w-arts-martiaux w-murim w-sabre", "Aventure"), ("d-w-fantasy", "Fantasy", "epee", "w-fantasy w-magie w-dieux", "Aventure"), ("d-w-donjons", "Donjons et chasseurs", "porte", "w-systeme w-jeux-video", "Aventure"), ("d-w-isekai", "Autre monde", "planete", "w-isekai w-sci-fi", "Aventure"),
        ("d-w-retour", "Seconde vie", "sablier", "w-reincarnation w-retour w-vengeance", "Aventure"), ("d-w-armee", "Armée", "casque", "w-armee", "Aventure"), ("d-w-sport", "Sport", "ballon", "w-sports", "Aventure"),
        ("d-w-romance", "Romance", "coeur", "w-romance w-mariage", "Cœur et quotidien"), ("d-w-cour", "Rois et duchesses", "couronne", "w-cour w-vilaine w-histo", "Cœur et quotidien"), ("d-w-bureau", "Au bureau", "mallette", "w-bureau w-metiers", "Cœur et quotidien"), ("d-w-lgbt", "Boys' love et girls' love", "arc", "w-bl w-gl", "Cœur et quotidien"),
        ("d-w-drama", "Drame", "masque", "w-drama", "Cœur et quotidien"), ("d-w-ecole", "À l'école", "crayon", "w-ecole w-voyous", "Cœur et quotidien"), ("d-w-familles", "En famille", "maison", "w-familles w-slice-of-life", "Cœur et quotidien"), ("d-w-comedy", "Humour", "sourire", "w-comedy", "Cœur et quotidien"), ("d-w-scene", "Acteurs et idoles", "note", "w-scene", "Cœur et quotidien"),
        ("d-w-cuisine", "Cuisine et médecine", "marmite", "w-cuisine w-medecine", "Cœur et quotidien"),
        ("d-w-horror", "Horreur", "fantome", "w-horror w-zombies", "Frissons"), ("d-w-vampires", "Vampires et démons", "chauvesouris", "w-vampires w-demons w-surnaturel", "Frissons"), ("d-w-survie", "Survie", "crane", "w-survie w-fin", "Frissons"), ("d-w-mystery", "Mystère et crime", "enquete", "w-mystery w-detectives w-crime", "Frissons"), ("d-w-psycho", "Psychologique", "tete", "w-psychological w-frisson", "Frissons"),
    ],
    "audio": [
        ("d-a-classiques", "Classiques", "colonne", "audio-francais audio-cent audio-ideale audio-classiques audio-antique", "Romans"), ("d-a-romans", "Romans et prix", "plume", "audio-goncourt audio-libraires audio-romans audio-monde audio-nouvelles", "Romans"), ("d-a-gratuits", "Gratuits", "cadeau", "audio-gratuits", "Romans"),
        ("d-a-theatre", "Théâtre et poésie", "masque", "audio-theatre audio-poesie", "Romans"), ("d-a-policier", "Policier et thriller", "enquete", "audio-policier-prix audio-policier audio-thriller", "Romans"), ("d-a-sf", "Science-fiction", "planete", "audio-science-fiction", "Romans"), ("d-a-fantasy", "Fantasy", "epee", "audio-fantasy", "Romans"),
        ("d-a-horreur", "Horreur", "fantome", "audio-horreur", "Romans"), ("d-a-aventure", "Aventure", "carte", "audio-aventure", "Romans"), ("d-a-historique", "Romans historiques", "couronne", "audio-roman-histoire", "Romans"), ("d-a-romance", "Romance", "coeur", "audio-romance audio-comedie audio-romance-histoire audio-romance-magie", "Romans"), ("d-a-lgbt", "LGBT+", "arc", "audio-lgbt", "Romans"), ("d-a-humour", "Humour", "sourire", "audio-humour", "Romans"),
        ("d-a-jeunesse", "Enfants", "ourson", "audio-jeunesse audio-contes audio-enfants-romans audio-enfants-magie", "Jeunesse"), ("d-a-ados", "Ados", "eclair", "audio-ados audio-ados-romans audio-ados-magie", "Jeunesse"),
        ("d-a-histoire", "Histoire", "sablier", "audio-histoire audio-france audio-europe audio-guerre", "Savoirs"), ("d-a-bio", "Vies et mémoires", "portrait", "audio-bio audio-ecrivains audio-femmes audio-politiques audio-sport", "Savoirs"), ("d-a-sociologie", "Sociologie", "foule", "audio-sociologie audio-societe audio-anthropologie", "Savoirs"), ("d-a-philo", "Philosophie", "tete", "audio-philo", "Savoirs"),
        ("d-a-politique", "Politique et économie", "tribune", "audio-politique audio-economie", "Savoirs"), ("d-a-crimes", "Affaires criminelles", "balance", "audio-crimes", "Savoirs"), ("d-a-sciences", "Sciences et nature", "atome", "audio-sciences audio-nature", "Savoirs"), ("d-a-psycho", "Psychologie", "bulle", "audio-psycho audio-medecine", "Savoirs"), ("d-a-arts", "Arts et musique", "palette", "audio-arts audio-musique", "Savoirs"),
        ("d-a-mieux", "Développement personnel", "soleil", "audio-mieux audio-reussite", "Vie pratique"), ("d-a-spirituel", "Spiritualité", "bougie", "audio-spiritualite audio-bouddhisme audio-christianisme", "Vie pratique"), ("d-a-relations", "Parents et couple", "berceau", "audio-relations audio-parents", "Vie pratique"), ("d-a-forme", "Corps et forme", "pouls", "audio-forme", "Vie pratique"),
        ("d-a-argent", "Argent et entreprise", "courbe", "audio-argent audio-management", "Vie pratique"), ("d-a-voyage", "Voyages", "boussole", "audio-voyage", "Vie pratique"),
    ],
}

DEPARTEMENTS["bd"] = [(i, nom, icone, f"{l} fonds-{l}" if "fonds-" + l in RAYONS else l, famille) for i, nom, icone, l, famille in DEPARTEMENTS["bd"]]

# Sur l'accueil, chaque liste mêle plusieurs rayons, un titre de chacun à tour de rôle.
MELANGES = {
    "mix-toi": ("Pour toi", "pourtoi"),
    "mix-moment": ("En ce moment", "mangas livres webtoons comics-ventes bd audio"),
    "mix-neufs": ("Nouveautés", "frais mangas-neufs webtoons-neufs audio-neuf"),
    "mix-reperes": ("À lire absolument", "cent mangas-notes comics-essentiels francais webtoons-notes ideale audio-francais"),
    "mix-primes": ("Primés", "goncourt angouleme hugo libraires policier-prix audio-goncourt"),
}
# Et ses genres traversent toutes les catégories : un polar peut être un roman, une BD, un manga ou un livre à écouter.
COMMUNS = [
    ("g-policier", "Policier", "enquete", "policier m-mystery bd-policier comics-noir audio-policier w-mystery"), ("g-sf", "Science-fiction", "planete", "sf m-sci-fi bd-sf comics-sf audio-science-fiction w-isekai"), ("g-fantasy", "Fantasy", "epee", "fantasy m-fantasy bd-fantasy comics-fantasy audio-fantasy w-fantasy"),
    ("g-horreur", "Horreur", "fantome", "horreur m-horror bd-horreur comics-horreur audio-horreur w-horror"), ("g-aventure", "Aventure", "carte", "m-action aventure bd-action comics-marvel audio-aventure w-action"), ("g-romance", "Romance", "coeur", "romance m-romance bd-amour w-romance audio-romance"), ("g-humour", "Humour", "sourire", "bd-humour m-comedy humour audio-humour w-comedy"),
    ("g-histoire", "Histoire", "sablier", "bd-histoire histoire m-histo audio-histoire historique bd-guerre"), ("g-societe", "Société et idées", "foule", "sociologie bd-societe audio-sociologie philosophie bd-reportage m-philo politique"), ("g-vies", "Vies et mémoires", "portrait", "bio bd-biographies audio-bio m-vecu bd-vie comics-vrai"), ("g-sciences", "Sciences", "atome", "sciences bd-sciences audio-sciences nature"),
    ("g-psycho", "Psychologie", "tete", "psychologie m-psychological audio-psycho w-psychological developpement"), ("g-arts", "Arts et musique", "palette", "histoire-art m-musique audio-arts m-dessiner musique photo"), ("g-cuisine", "Cuisine", "marmite", "cuisine m-miam cuisine-monde w-cuisine"), ("g-sport", "Sport", "ballon", "m-sports sport audio-sport w-sports football"),
    ("g-jeunesse", "Jeunesse", "ourson", "enfants bd-jeunesse m-enfants audio-jeunesse comics-jeunesse"), ("g-ados", "Ados", "eclair", "ados shonen audio-ados shojo"), ("g-lgbt", "LGBT+", "arc", "lgbt m-bl bd-amour m-gl w-bl audio-lgbt"), ("g-classiques", "Classiques", "colonne", "francais bd-classiques m-anciens comics-cultes audio-francais ideale"),
]
MELANGES |= {i: (nom, l) for i, nom, _, l in COMMUNS}
# Les listes d'une catégorie entière, avec un nom qui tient sur un onglet. « visages » n'est pas une liste de livres mais d'auteurs.
LISTES = {
    "livre": [("livres", "Meilleures ventes"), ("pourtoi-livre", "Pour toi"), ("auteurs", "De tes auteurs"), ("frais-livre", "Arrivages"), ("cent", "Les cent du siècle"), ("goncourt", "Goncourt"), ("fonds-livre", "Tout le rayon"), ("visages", "Auteurs")],
    "bd": [("bd", "Meilleures ventes"), ("pourtoi-bd", "Pour toi"), ("bd-essentielles", "À avoir lues"), ("angouleme", "Primées à Angoulême"), ("romans-graphiques", "Romans graphiques"), ("frais-bd", "Arrivages"), ("fonds-bd", "Tout le rayon"), ("bd-libres", "Gratuites"), ("visages", "Auteurs")],
    "comic": [("comics-ventes", "Meilleures ventes"), ("pourtoi-comic", "Pour toi"), ("comics-essentiels", "Les indispensables"), ("comics-cultes", "Séries cultes"), ("frais-comic", "Arrivages"), ("fonds-comic", "Tout le rayon"), ("visages", "Auteurs")],
    "manga": [("mangas", "En ce moment"), ("pourtoi-manga", "Pour toi"), ("mangas-neufs", "Nouvelles séries"), ("mangas-notes", "Les mieux notés"), ("mangas-finis", "Séries terminées"), ("manga-ventes", "Meilleures ventes"), ("frais-manga", "Arrivages"), ("manga-libres", "Créations gratuites"), ("visages", "Auteurs")],
    "webtoon": [("webtoons", "En ce moment"), ("pourtoi-webtoon", "Pour toi"), ("webtoons-neufs", "Nouveautés"), ("webtoons-notes", "Les mieux notés"), ("webtoons-finis", "Terminés"), ("manhuas", "Venus de Chine")],
    "audio": [("audio-francais", "Grands classiques"), ("pourtoi-audio", "Pour toi"), ("audio", "Les plus écoutés"), ("audio-neuf", "Nouveautés"), ("audio-goncourt", "Prix Goncourt"), ("audio-gratuits", "Gratuits"), ("visages", "Grandes voix")],
}
# Dans un genre, le titre du rayon suffit, sauf quand il est trop long pour un onglet.
COURTS = {"cent": "Les cent du siècle", "ideale": "Cent chefs-d'œuvre", "francais": "Classiques français", "policier-prix": "Grand prix policier", "litterature": "Romans", "romance": "Meilleures ventes", "policier": "Meilleures ventes",
          "audio-francais": "Grands classiques", "audio-cent": "Les cent du siècle", "audio-ideale": "Cent chefs-d'œuvre", "audio-goncourt": "Prix Goncourt", "audio-libraires": "Prix des Libraires", "audio-policier-prix": "Polars primés", "audio-gratuits": "Classiques gratuits",
          "m-isekai": "Isekai", "polar-police": "Police", "angouleme": "Angoulême", "bd-essentielles": "À avoir lues", "bd-guerre": "Guerres", "comics-ecrans": "Films et jeux vidéo", "histoire-monde": "Monde", "histoire-europe": "Europe", "bio-politique": "Politiques", "bio-arts": "Artistes", "audio-politiques": "Politiques", "audio-ados-magie": "Magie et science-fiction",
          "sf": "Meilleures ventes", "fantasy": "Meilleures ventes", "horreur": "Meilleures ventes", "enfants": "Meilleures ventes", "ados": "Meilleures ventes", "business": "Meilleures ventes", "cuisine": "Meilleures ventes", "essais": "Essais", "enfants-animaux": "Animaux", "audio-france": "France", "audio-europe": "Europe", "m-histo": "Historique", "m-miam": "Cuisine"}
# les visages du rayon « Auteurs », complétés par ceux de ta bibliothèque
GRANDS = {
    "livre": ["Victor Hugo", "Albert Camus", "Agatha Christie", "George Orwell", "Émile Zola", "Stephen King", "Marguerite Yourcenar", "Fiodor Dostoïevski", "Jules Verne", "Simone de Beauvoir", "Franz Kafka", "Alexandre Dumas", "Jane Austen", "Gustave Flaubert", "Virginia Woolf", "Isaac Asimov",
              "Honoré de Balzac", "Stefan Zweig", "J. R. R. Tolkien", "Marcel Proust", "Ernest Hemingway", "Frank Herbert", "Marguerite Duras", "Romain Gary", "John Steinbeck", "Annie Ernaux", "Philip K. Dick", "Patrick Modiano", "Georges Simenon", "Charles Baudelaire"],
    "bd": ["René Goscinny", "Hergé", "André Franquin", "Moebius", "Hugo Pratt", "Enki Bilal", "Jacques Tardi", "Marjane Satrapi", "Riad Sattouf", "Joann Sfar", "Art Spiegelman", "Manu Larcenet", "Pénélope Bagieu", "Jean Van Hamme", "Milo Manara"],
    "comic": ["Alan Moore", "Stan Lee", "Frank Miller", "Jack Kirby", "Mike Mignola", "Grant Morrison", "Robert Kirkman", "Brian K. Vaughan", "Garth Ennis", "Will Eisner", "Mark Millar", "Jim Lee", "Todd McFarlane", "Warren Ellis", "Jeff Lemire", "Ed Brubaker", "Brian Michael Bendis", "Scott Snyder", "Gail Simone", "Steve Ditko"],
    "manga": ["Osamu Tezuka", "Akira Toriyama", "Naoki Urasawa", "Katsuhiro Otomo", "Kentarō Miura", "Takehiko Inoue", "Junji Itō", "Rumiko Takahashi", "Hiromu Arakawa", "Eiichirō Oda", "Hayao Miyazaki", "Jirō Taniguchi", "Hajime Isayama", "Tatsuki Fujimoto", "Yoshihiro Togashi", "Ai Yazawa"],
    "audio": VOIX,
}
