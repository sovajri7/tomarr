<p align="center"><img src="images/logo/banniere.svg" alt="Tomarr"></p>

> **Merci, Anna's Archive.**
>
> Pour l'étudiant fauché, pour la gamine qui n'a pas de bibliothèque, pour les livres que plus personne n'imprime et que toi, tu gardais quand même. Tu demandais rien et tu donnais tout.
>
> Meta, Anthropic et OpenAI se sont gavés de livres que tu partageais pour nourrir leurs machines et nous sortir des prompts cramés à la poudre d'IA. Ils pèsent des milliards et on les appelle des génies. Spotify a démarré avec des MP3 pirates et ils t'ont réclamé 322 millions. Toi, tu partageais. Ils t'ont flinguée. Honte à eux.
>
> Les livres sont encore là, on en prend soin. Repose en paix, Anna.

<p align="center">Cherche, télécharge, range et lis tes livres, BD, comics, mangas, webtoons et livres audio.<br>Comme Sonarr et Radarr, pour tout ce qui se lit.</p>
<p align="center"><b>Français</b> | <a href="README.en.md">English</a></p>

![L'accueil de Tomarr](images/accueil.jpg)

## Installer

Il te faut une machine avec [Docker](https://docs.docker.com/get-docker/), 4 Go de disque et 2 Go de mémoire.

**1.** Lance cette commande dans un terminal :

```bash
curl -fsSL https://raw.githubusercontent.com/sovajri7/tomarr/main/installer.sh | sh
```

**2.** Choisis ta langue, ce que tu installes et le dossier de tes livres.

| Choix | Ce qui est installé | Pour qui |
| --- | --- | --- |
| **1** (conseillé) | Tomarr, Grimmory, qBittorrent et Prowlarr, déjà reliés | tu pars de zéro |
| **2** | Tomarr et Grimmory | sans torrents, ou avec un qBittorrent sur une autre machine |
| **3** | Tomarr seul | tu relies tout toi-même |

**3.** Ouvre l'adresse affichée, par exemple `http://192.168.1.10:7979`, et choisis ton mot de passe.

> [!IMPORTANT]
> Fais-le tout de suite : la première personne qui ouvre Tomarr en devient propriétaire.

**4.** Suis les quatre étapes à l'écran. Une étape cochée est déjà faite.

![Les premiers pas](images/premiers-pas.jpg)

| Étape | Ce que tu fais |
| --- | --- |
| **Ta bibliothèque** | choisis un nom et un mot de passe pour [Grimmory](https://github.com/grimmory-tools/grimmory), qui range tes livres |
| **Les téléchargements** | donne l'adresse et les identifiants de qBittorrent |
| **Tes sources** | ajoute les sites où chercher |
| **Ce que tu préfères** | choisis un réglage tout prêt et ta langue |

Pour y revenir plus tard : **Réglages > Connexions > Premiers pas**.

## Sommaire

* [S'en servir](#sen-servir) : chercher, demander, lire, liseuses, inviter, communauté
* [Les réglages](#les-réglages)
* [Les autres façons d'installer](#les-autres-façons-dinstaller) : Portainer, NAS, Windows, Mac, à la main
* [Mettre à jour et sauvegarder](#mettre-à-jour-et-sauvegarder)
* [L'ouvrir depuis l'extérieur](#louvrir-depuis-lextérieur)
* [En cas de souci](#en-cas-de-souci)
* [Le code](#le-code)

## S'en servir

![La bibliothèque](images/bibliotheque.jpg)

### Chercher

Tape dans la barre du haut :

| Tu tapes | Tu obtiens |
| --- | --- |
| un titre ou une série | le livre, ou la série avec tous ses tomes |
| un auteur | sa page et ses livres |
| un ISBN ou le code-barres (EAN) au dos du livre | ce livre exact |
| l'adresse d'une page, d'un torrent ou un lien magnet | ce qu'on peut y prendre |

Depuis **Bibliothèque**, elle cherche dans tes livres. Partout ailleurs, dans les catalogues.

### Demander un livre

1. Ouvre un livre ou une série, puis touche **Demander**.
2. Pour une série, choisis les tomes : tous, quelques-uns, ou aussi ceux à venir.
3. Suis l'avancement dans **Demandes**.

Tomarr cherche jusqu'à trouver, vérifie le fichier et le range avec sa fiche et sa couverture. Il ouvre aussi, un par un, les livres déjà rangés : page abîmée, mauvais tome, chapitre en double, il te le montre et tu décides. Si deux séries portent le même nom et que rien ne prouve que c'est la bonne, il te montre les deux couvertures et te demande. S'il n'existe rien d'exact, il te propose une autre édition. Si tu refuses, il ne la propose plus.

![La fiche d'un livre](images/fiche.jpg)

**Ce n'est pas le bon livre ?** Un admin ouvre **Plus > Gérer ce livre > Ce n'est pas le bon livre**. Le fichier part, et Tomarr en cherche un autre.

### Ajouter tes fichiers

Ouvre **Bibliothèque > Déposer un livre** et glisse tes fichiers : epub, pdf, mobi, azw3, cbz, cbr, zip, rar, 7z, m4b ou mp3. Vérifie ce que Tomarr a reconnu, il range.

### Lire

<p align="center"><img src="images/telephone.webp" width="720" alt="Tomarr sur un téléphone : l'accueil, une fiche et la lecture"></p>

Ouvre un livre et touche **Lire**. Ta page te suit d'un appareil à l'autre.

* **Que lire ?**, sur l'accueil, propose un livre selon ton envie et ton temps.
* **Télécharger** garde un livre dans Tomarr, pour lire sans réseau. Tu le retrouves dans **Téléchargés**.
* **Enregistrer le fichier** le copie dans tes documents.
* Un manga avance de droite à gauche. Pour l'autre sens : le bouton des réglages, en haut de la page de lecture.

### Sur ton téléphone

Il faut une adresse en `https` : voir [l'ouvrir depuis l'extérieur](#louvrir-depuis-lextérieur).

* **iPhone et iPad** : dans Safari, touche **Partager**, puis **Sur l'écran d'accueil**.
* **Android** : dans Chrome, touche les trois points, puis **Ajouter à l'écran d'accueil**.

### Sur ta liseuse

Ouvre **Réglages > Liseuses** et choisis la tienne.

| Liseuse | Comment elle reçoit tes livres |
| --- | --- |
| **Kindle** | par e-mail |
| **Kobo** | par son navigateur, ou toute seule à chaque synchronisation |
| **PocketBook, Vivlio, Tolino, Boox** | par leur navigateur : ouvre `/liseuse` à l'adresse de Tomarr et recopie le code |

### Dans une application de lecture (OPDS)

KOReader, Moon+ Reader, Librera, Panels et les autres applications OPDS ouvrent toute ta bibliothèque.

1. Dans l'application, ajoute un catalogue OPDS.
2. Adresse : celle de Tomarr, suivie de `/opds`. Par exemple `http://192.168.1.10:7979/opds`.
3. Nom et mot de passe : ceux de ton compte Tomarr.

**Réglages > Liseuses** donne l'adresse à copier et le chemin exact dans chaque application.

### Inviter des proches

1. Ouvre **Réglages > Personnes** et touche **Inviter**.
2. Choisis son rôle et envoie le lien. Il sert une fois, pendant 7 jours.

| Rôle | Ce qu'il peut faire |
| --- | --- |
| **Lecteur** | lire, et demander des livres |
| **Modérateur** | en plus, accepter les demandes et corriger les fiches |
| **Admin** | tout |

Au même endroit, tu décides si l'on peut s'inscrire sans invitation, et combien de demandes chacun peut faire.

### La communauté

La page **Communauté** montre ce qui se lit sur ton serveur : les lectures du moment, les plus lus, les mieux notés, les coups de cœur.

* À sa première visite, chacun choisit : montrer ses lectures, ou les garder pour soi. Rien n'est coché d'avance, et ça se change dans **Réglages > Mon compte > Lectures publiques**.
* La page d'un livre dit qui l'a lu ici, celle de quelqu'un montre ce que vous avez en commun, et l'accueil propose ce qui se lit autour de toi.
* Un livre lu par une seule personne privée n'y paraît pas. À partir de deux, il compte dans un total, sans nom. Sa note, elle, ne compte nulle part.
* Pour cacher un livre : la croix sur ta page, ou **Plus** sur sa fiche.

## Les réglages

Tout est dans **Réglages** et s'enregistre dès que tu y touches. Un champ de recherche mène au bon réglage. Rien n'est obligatoire.

![Les réglages](images/reglages.jpg)

### Toi

| Partie | Ce que tu y règles |
| --- | --- |
| **Mon compte** | nom, photo, mot de passe, lectures publiques |
| **Apparence** | thème, couleur, taille des couvertures, français ou anglais |
| **Accueil et menu** | l'ordre et les entrées du menu, tes propres liens, les sections de l'accueil |
| **Mes goûts** | ce que tu lis, ce que tu écartes, la langue des livres cherchés |
| **Lecture** | texte, police, fond, sens de lecture |
| **Liseuses** | tes liseuses et tes applications |

**Ajouter un lien au menu** : **Accueil et menu > Ajouter un lien**, un nom, une adresse, un dessin. Un admin peut le mettre dans le menu de tout le monde.

### Serveur

Seul un admin voit ces parties.

<details>
<summary><b>Ce que Tomarr prend</b> : la langue, le format, la qualité</summary>

Pars d'un réglage tout prêt, puis change ce que tu veux, pour tout ou pour un seul genre.

| Départ | Ce qu'il fait |
| --- | --- |
| **Équilibré** | prend la meilleure version |
| **Belle qualité** | préfère les scans les plus fins, même lourds |
| **Léger** | préfère les petits fichiers |
| **Je choisis** | attend ton accord à chaque fois |

| Réglage | À quoi il sert |
| --- | --- |
| **Langue recherchée** | une des six langues, et celle que tu acceptes à défaut |
| **Qualité** | légère, normale ou belle, pour les livres dessinés |
| **Taille d'un tome** | écarte les fichiers trop gros ou trop petits |
| **Seeds au minimum** | écarte les torrents que trop peu de monde partage |
| **Pour une série** | de gros lots, ou tome par tome |
| **Formats** | leur ordre de préférence |
| **Mots** | dans le nom d'une version : obligatoire, préféré, à éviter ou interdit |

**Essaie tes règles** montre ce que Tomarr prendrait pour un titre, sans rien télécharger.

</details>

<details>
<summary><b>Recherche automatique</b> : quand chercher, quand remplacer</summary>

| Réglage | Au départ |
| --- | --- |
| Chercher à nouveau ce qui est introuvable | tous les jours, puis toutes les semaines après un mois |
| Guetter les nouveaux tomes d'une série suivie | tous les 2 jours |
| Remplacer un torrent sans seed | après 24 heures |
| Laisser tranquille un site en panne | 3 heures |

**Remplacer un livre déjà rangé** quand mieux arrive :

| Réglage | Exemple |
| --- | --- |
| **Pour l'avoir dans cette langue** | tu choisis « Français » : un tome anglais est remplacé quand le français sort |
| **Pour un meilleur format** | un pdf est remplacé par un epub, selon ton ordre de préférence |
| **Pour une version avec un mot que je préfère** | active-le, tape « couleur » et touche **Ajouter** : une version dont le nom contient ce mot remplace l'ancienne |

Au départ, Tomarr te demande avant de remplacer.

</details>

<details>
<summary><b>Sources</b> : où chercher</summary>

Touche **Ajouter une source** :

| Source | Ce qu'il te faut |
| --- | --- |
| **Un site** | son adresse. Si Tomarr ne trouve pas comment y chercher, colle l'adresse d'une page de résultats et remplace le mot cherché par `{recherche}` |
| **Prowlarr** | son adresse et sa clé API. Avec l'installation complète, touche seulement **Ajouter un site** |
| **Jackett** | son adresse et sa clé API |
| **Torznab** | l'adresse d'un site de torrents |
| **Catalogue OPDS** | l'adresse d'une bibliothèque |
| **Flux** | l'adresse d'un flux RSS |

MangaDex, WEBTOON et onze bibliothèques libres sont déjà dans la liste. Chaque source peut être mise en pause, préférée ou gardée en secours.

**FlareSolverr** ouvre les sites protégés par Cloudflare : `./installer.sh flaresolverr`.

**Fiches et couvertures** montre l'état des catalogues : Apple Books, AniList, Audible, BnF, MangaDex et Open Library. Si l'un tombe, un autre prend le relais.

</details>

<details>
<summary><b>Rangement, Grimmory, Connexions</b></summary>

**Rangement**

* **Ranger tout seul**, ou attendre que tu valides dans Grimmory.
* **Alléger les volumes trop lourds**, au-delà de 1 Mo par page.
* **Soigner les couvertures** : images nettes, même édition pour toute une série.
* **Chaque genre dans sa bibliothèque**.

**Grimmory** : ses réglages les plus utiles, sans quitter Tomarr.

**Connexions**

* **qBittorrent** : son adresse et ses identifiants. S'il nomme autrement le dossier de téléchargement, indique les deux noms, par exemple `/downloads` chez lui et `/telechargements` chez Tomarr.
* **Grimmory** : son adresse et un compte administrateur.
* **E-mails** : le compte qui envoie vers les Kindle et rend les mots de passe oubliés. Avec Gmail, crée un [mot de passe d'application](https://myaccount.google.com/apppasswords).
* **Adresse de Tomarr** : celle qui figure dans les invitations.

Pour une application dans un autre conteneur, écris l'adresse de la machine (`http://192.168.1.10:8080`), pas `localhost`.

</details>

## Les autres façons d'installer

<details>
<summary><b>Portainer, Dockge, CasaOS ou un NAS</b></summary>

1. Copie [`portainer.yml`](portainer.yml) dans une nouvelle pile (« stack »).
2. Remplace `/chemin` par ton dossier, et les deux mots de passe d'exemple.
3. Démarre la pile.

</details>

<details>
<summary><b>Windows et Mac</b></summary>

1. Installe [Docker Desktop](https://docs.docker.com/get-docker/) et démarre-le.
2. Lance la commande d'installation : dans le Terminal sur Mac, dans Ubuntu ([WSL](https://learn.microsoft.com/fr-fr/windows/wsl/install)) sur Windows.

</details>

<details>
<summary><b>Tu as déjà Grimmory, qBittorrent, Prowlarr ou Jackett</b></summary>

Lance la même commande. Ceux qui tournent sur la machine sont reconnus :

* **Grimmory** : à la première étape, touche « J'ai déjà un compte » et donne un compte administrateur.
* **qBittorrent** : à la deuxième étape, donne ses identifiants.
* **Prowlarr ou Jackett** : à la troisième étape, donne sa clé API.

Sur une autre machine, partage les dossiers entre les deux et indique-les dans `.env`, comme ci-dessous.

</details>

<details>
<summary><b>À la main</b></summary>

1. Prends les fichiers :

```bash
git clone https://github.com/sovajri7/tomarr.git && cd tomarr && cp .env.example .env
```

2. Ouvre `.env` et règle ce qui te concerne :

| Réglage | Ce qu'il faut mettre |
| --- | --- |
| `COMPOSE_FILE` | les fichiers à démarrer, séparés par `:`, par exemple `compose.yml:compose.grimmory.yml` |
| `PUID` et `PGID` | le propriétaire de tes dossiers (commande `id`), le même que pour Grimmory |
| `LIVRES` | le dossier de tes bibliothèques |
| `BOOKDROP` | le dossier de dépôt, le même que `/bookdrop` dans Grimmory |
| `TELECHARGEMENTS` | le dossier où qBittorrent télécharge |
| `QBITTORRENT_DOSSIER` | le nom de ce dossier chez un qBittorrent déjà installé |
| `TOMARR_PORT`, `GRIMMORY_PORT`… | les ports, si l'un d'eux est pris |
| `GRIMMORY_BASE_MDP`, `GRIMMORY_BASE_MDP_ROOT` | deux mots de passe de ton choix, avec `compose.grimmory.yml` |
| `QBITTORRENT_MDP`, `PROWLARR_CLE` | laisse `./installer.sh` les choisir |

3. Démarre :

```bash
docker compose up -d
```

Si tes bibliothèques sont dans plusieurs dossiers, monte chacune sous le nom qu'elle a dans Grimmory, par exemple `/disque2/Mangas:/bibliotheque/Mangas:ro`.

</details>

<details>
<summary><b>Ajouter une application plus tard</b></summary>

Depuis le dossier de Tomarr, sans perdre tes réglages :

| Commande | Ce qu'elle ajoute |
| --- | --- |
| `./installer.sh grimmory` | Grimmory, la bibliothèque |
| `./installer.sh qbittorrent` | qBittorrent, pour les torrents |
| `./installer.sh prowlarr` | Prowlarr, des centaines de sites |
| `./installer.sh flaresolverr` | FlareSolverr, pour les sites protégés par Cloudflare |
| `./installer.sh module` | un lien Tomarr dans Grimmory, et des mangas qui s'ouvrent plus vite ([détail](grimmory/README.md)) |

</details>

## Mettre à jour et sauvegarder

Depuis le dossier de Tomarr :

| Tu veux | Commande |
| --- | --- |
| mettre à jour | `./installer.sh maj` |
| sauvegarder réglages, comptes et lectures | `./installer.sh sauvegarde` |
| arrêter | `docker compose stop` |
| désinstaller | `docker compose down` |

La sauvegarde arrive dans `sauvegardes`. Elle contient tes mots de passe, garde-la pour toi. Tes livres n'y sont pas : ils restent dans leur dossier, `donnees/livres` par défaut.

**Changer de machine**

1. Prends Tomarr dans un dossier neuf :

```bash
git clone https://github.com/sovajri7/tomarr.git && cd tomarr
```

2. Déballe ta sauvegarde et relance l'installateur :

```bash
sudo tar xzpf /chemin/vers/ta-sauvegarde.tgz && sudo ./installer.sh
```

## L'ouvrir depuis l'extérieur

1. Choisis d'abord ton mot de passe dans Tomarr.
2. Place un proxy en `https` devant le port 7979 : Caddy, Traefik, Nginx Proxy Manager ou un tunnel Cloudflare. Avec Caddy :

```
tomarr.exemple.fr {
    reverse_proxy 192.168.1.10:7979
}
```

3. Écris cette adresse dans **Réglages > Connexions > Adresse de Tomarr**.

N'ouvre ni qBittorrent ni Prowlarr sur Internet, Tomarr n'en a pas besoin.

## En cas de souci

Commence par le journal :

```bash
docker logs --tail 50 tomarr
```

| Ce que tu vois | Quoi faire |
| --- | --- |
| « Tomarr ne peut pas écrire dans son dossier » | `sudo chown -R 1000:1000 donnees/tomarr`, avec tes `PUID` et `PGID` |
| « Connecté, mais Tomarr ne voit pas … » avec qBittorrent | corrige les deux noms du dossier dans **Connexions**, ou `TELECHARGEMENTS` dans `.env` |
| « Tomarr ne trouve pas le fichier de ce livre » | `LIVRES` doit être le dossier des bibliothèques de Grimmory |
| Un livre reste « à ranger » plus de 12 minutes | vérifie que Tomarr et Grimmory ont le même dossier de dépôt, et une bibliothèque pour ce genre |
| Une application OPDS refuse d'entrer | l'adresse finit par `/opds`, le nom et le mot de passe sont ceux de Tomarr |
| Un site demande de prouver que tu es humain | `./installer.sh flaresolverr` |
| Mot de passe oublié | touche **Mot de passe oublié ?** en entrant |
| L'admin a perdu le sien | `docker exec tomarr python -m tomarr.secours` donne un lien valable une heure |
| Le mot de passe de qBittorrent | dans `.env`, ligne `QBITTORRENT_MDP`, utilisateur `admin` |
| Un port est déjà pris | relance `./installer.sh` |

Toujours bloqué ? [Ouvre un ticket](https://github.com/sovajri7/tomarr/issues) avec le journal, sans y laisser de mot de passe, de clé ni d'adresse personnelle.

## Le code

Python 3.13, FastAPI, SQLite, et du JavaScript sans étape de construction. Modifie un fichier, lance `docker compose up -d --build`, c'est en place.

| Dossier | Contenu |
| --- | --- |
| `tomarr/` | le serveur |
| `tomarr/static/` | l'interface, en français, et sa version anglaise dans `en.json` |
| `grimmory/` | le module facultatif pour Grimmory |
| `images/logo/` | le logo, avec et sans fond, et les bannières |
| `donnees/` | tes données, créées chez toi et jamais envoyées ici |

Le conteneur tourne sans droits d'administrateur et ne peut pas modifier ta bibliothèque. Les mots de passe des comptes sont hachés.

Tomarr ne fournit aucun contenu : il interroge les sources que tu ajoutes. À toi de t'assurer que tu as le droit de télécharger ce que tu demandes.

## Licence

Copyright (C) 2026 sovajri7, sous [licence AGPL-3.0](LICENSE). Tu peux utiliser, modifier et partager Tomarr. Si tu distribues une version modifiée ou l'ouvres à d'autres sur un réseau, partage aussi son code. Sans garantie.

`grimmory/` contient du code dérivé de [Grimmory](https://github.com/grimmory-tools/grimmory), sous la même licence. La police Bricolage Grotesque est sous [licence OFL](tomarr/static/OFL.txt).
