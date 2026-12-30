<p align="center"><img src="tomarr/static/icone.svg" width="112" alt=""></p>
<h1 align="center">Tomarr</h1>

> **Merci, Anna's Archive.**
>
> Pour l'étudiant fauché, pour la gamine qui n'a pas de bibliothèque, pour les livres que plus personne n'imprime et que toi, tu gardais quand même. Tu demandais rien et tu donnais tout.
>
> Meta, Anthropic et OpenAI se sont gavés de livres que tu partageais pour nourrir leurs machines et nous sortir des prompts cramés à la poudre d'IA. Ils pèsent des milliards et on les appelle des génies. Spotify a démarré avec des MP3 pirates et ils t'ont réclamé 322 millions. Toi, tu partageais. Ils t'ont flinguée. Honte à eux.
>
> Les livres sont encore là, on en prend soin. Repose en paix, Anna.

<p align="center">Cherche, télécharge, range et lis tes livres, BD, comics, mangas, webtoons et livres audio.<br>Comme Sonarr et Radarr, mais pour tout ce qui se lit.</p>
<p align="center"><b>Français</b> | <a href="README.en.md">English</a></p>

![L'accueil de Tomarr](images/accueil.jpg)

Tu cherches un titre et tu le demandes. Tomarr le trouve dans tes sources, prend la bonne version, la prépare et la range dans [Grimmory](https://github.com/grimmory-tools/grimmory) avec sa couverture et sa fiche. Il ne reste qu'à lire, sur ton ordinateur, ton téléphone ou ta liseuse.

L'interface existe en français et en anglais. Tomarr tourne chez toi, dans Docker.

## Installer en une commande

Il te faut une machine avec [Docker](https://docs.docker.com/get-docker/) : un serveur Linux, un mini PC, un NAS. L'installation complète prend environ 4 Go de disque et 2 Go de mémoire, sans compter tes livres. Dans un terminal :

```bash
curl -fsSL https://raw.githubusercontent.com/sovajri7/tomarr/main/installer.sh | sh
```

L'installateur te demande ta langue, ce que tu veux et où garder tes livres :

| Choix | Ce qui est installé | Pour qui |
| --- | --- | --- |
| **1** (conseillé) | Tomarr, Grimmory, qBittorrent et Prowlarr, déjà reliés entre eux | tu pars de zéro |
| **2** | Tomarr et Grimmory | tu ne veux pas de torrents, ou qBittorrent est sur une autre machine |
| **3** | Tomarr seul | tu veux tout relier toi-même |

Il s'occupe du reste : il crée les dossiers, choisit des mots de passe au hasard, évite les ports déjà pris et reprend Grimmory ou qBittorrent s'ils tournent déjà sur la machine. À la fin, il affiche l'adresse à ouvrir, par exemple `http://192.168.1.10:7979`.

> [!IMPORTANT]
> Ouvre cette adresse tout de suite et choisis ton mot de passe : la première personne qui ouvre Tomarr en devient propriétaire.

## Les premiers pas

Au premier démarrage, Tomarr t'accompagne en quatre étapes. Une étape cochée est déjà faite, tu n'as rien à y changer.

![Les premiers pas](images/premiers-pas.jpg)

1. **Ta bibliothèque.** Choisis un nom et un mot de passe pour Grimmory, puis touche « Tout préparer ». Tomarr crée le compte, une bibliothèque par genre, et s'y relie.
2. **Les téléchargements.** Déjà coché avec l'installation complète. Sinon, donne l'adresse et les identifiants de ton qBittorrent.
3. **Tes sources.** Tomarr cherche déjà dans une douzaine de sites sans aucun réglage. Ajoute les tiens ici.
4. **Ce que tu préfères.** Un réglage tout prêt et une langue. Rien d'obligatoire.

Tu peux t'arrêter en route et y revenir par **Réglages > Connexions > Premiers pas**.

## Sommaire

* [Ce que Tomarr sait faire](#ce-que-tomarr-sait-faire)
* [Les autres façons d'installer](#les-autres-façons-dinstaller) : Portainer et NAS, Windows et Mac, avec tes applications, à la main
* [S'en servir](#sen-servir) : chercher, lire, télécharger, liseuses, inviter
* [Tous les réglages](#tous-les-réglages)
* [Mettre à jour, sauvegarder, déménager](#mettre-à-jour-sauvegarder-déménager)
* [L'ouvrir depuis l'extérieur](#louvrir-depuis-lextérieur)
* [En cas de souci](#en-cas-de-souci)
* [Comment c'est fait](#comment-cest-fait)
* [Licence](#licence)

## Ce que Tomarr sait faire

| | |
| --- | --- |
| **Trouver quoi lire** | Des conseils d'après ce que tu lis, finis, notes et aimes, dans ta bibliothèque comme ailleurs. Ils changent à chaque visite, et un bouton en propose d'autres. |
| **Découvrir** | Des rayons par genre, les tendances, les prix littéraires et un calendrier des sorties. |
| **Un accueil à toi** | Chacun choisit ses sections, les range dans son ordre et en ajoute. |
| **Demander** | Un tome, une série entière, ou la suite dès qu'elle sort. Tomarr continue de chercher tant qu'il n'a pas trouvé, et te propose une autre édition ou le livre audio quand il n'y a rien d'autre. |
| **Chercher** | Par titre, par série, par auteur ou par ISBN, dans ta bibliothèque comme dans les catalogues. |
| **Choisir la bonne version** | Langue, format, qualité, taille, mots à préférer ou à interdire. Une règle pour tout, et une autre par genre si tu veux. |
| **Vérifier** | Chaque fichier est ouvert avant d'être rangé. Un tome d'une page, un autre livre sous un faux nom ou un texte dans la mauvaise langue est écarté, et la recherche continue. |
| **Ranger** | Le livre arrive dans Grimmory avec sa fiche, sa couverture et son numéro de tome. Les volumes trop lourds sont allégés. |
| **Lire** | BD, mangas, webtoons, romans, PDF et livres audio, dans le navigateur. Ta page te suit d'un appareil à l'autre. |
| **Télécharger** | Tes livres restent dans Tomarr, sur ton téléphone ou ton ordinateur, pour le train ou l'avion. |
| **Liseuses** | Kindle, Kobo, PocketBook, et toute application qui lit un catalogue OPDS. |
| **Déposer** | Glisse tes propres fichiers dans la page : ils sont reconnus, complétés et rangés comme les autres. |
| **Partager** | Un lien d'invitation, ou une inscription que tu acceptes, et chacun a son compte, ses lectures et ses droits. |

![La bibliothèque](images/bibliotheque.jpg)

![La fiche d'un livre](images/fiche.jpg)

## Les autres façons d'installer

### Portainer, Dockge, CasaOS ou un NAS

Copie le contenu de [`portainer.yml`](portainer.yml) dans une nouvelle pile (« stack »). Il contient Tomarr, Grimmory et sa base de données. Remplace `/chemin` par ton dossier et les deux mots de passe d'exemple, comme indiqué en haut du fichier, puis démarre.

### Windows et Mac

Installe [Docker Desktop](https://docs.docker.com/get-docker/) et démarre-le. Sur Mac, ouvre ensuite le Terminal et lance la commande d'installation. Sur Windows, lance-la depuis Ubuntu ([WSL](https://learn.microsoft.com/fr-fr/windows/wsl/install)), pas depuis PowerShell.

### Tu as déjà Grimmory, qBittorrent, Prowlarr ou Jackett

La même commande convient. Sur la même machine, l'installateur les reconnaît :

* **Grimmory** : Tomarr reprend ses dossiers de livres, en lecture seule, et son dossier de dépôt. À la première étape, touche « J'ai déjà un compte » et donne un compte **administrateur**.
* **qBittorrent** : Tomarr reprend son dossier de téléchargement. À la deuxième étape, donne ses identifiants.
* **Prowlarr ou Jackett** : relie-le à la troisième étape avec sa clé API.

S'ils sont sur une autre machine, les dossiers doivent être partagés entre les deux. Indique-les dans `.env` avant de démarrer, comme ci-dessous.

### À la main

```bash
git clone https://github.com/sovajri7/tomarr.git && cd tomarr && cp .env.example .env
```

Ouvre `.env`, règle ce qui te concerne, puis lance `docker compose up -d`.

| Réglage | Ce qu'il faut mettre |
| --- | --- |
| `COMPOSE_FILE` | les fichiers à démarrer, séparés par `:`, par exemple `compose.yml:compose.grimmory.yml` |
| `PUID` et `PGID` | le propriétaire de tes dossiers (commande `id`), le même que pour Grimmory |
| `LIVRES` | le dossier qui contient tes bibliothèques |
| `BOOKDROP` | le dossier de dépôt : **le même** que celui monté sur `/bookdrop` dans Grimmory |
| `TELECHARGEMENTS` | le dossier où qBittorrent télécharge |
| `QBITTORRENT_DOSSIER` | pour un qBittorrent déjà installé : le nom de ce dossier chez lui, par exemple `/downloads` |
| `TOMARR_PORT`, `GRIMMORY_PORT`… | les ports, si l'un d'eux est déjà pris |
| `GRIMMORY_BASE_MDP`, `GRIMMORY_BASE_MDP_ROOT` | avec `compose.grimmory.yml` : deux mots de passe de ton choix |
| `QBITTORRENT_MDP`, `PROWLARR_CLE` | avec `compose.qbittorrent.yml` et `compose.prowlarr.yml` : laisse `./installer.sh` les choisir |

Si tes bibliothèques sont dans plusieurs dossiers, monte chacune sous le nom qu'elle a dans Grimmory : `/disque2/Mangas:/bibliotheque/Mangas:ro` pour un dossier que Grimmory appelle `/Mangas`.

### Ajouter quelque chose plus tard

Depuis le dossier de Tomarr, sans rien perdre de tes réglages :

| Commande | Ce qu'elle ajoute |
| --- | --- |
| `./installer.sh grimmory` | Grimmory, la bibliothèque |
| `./installer.sh qbittorrent` | qBittorrent, pour les torrents |
| `./installer.sh prowlarr` | Prowlarr, des centaines de sites |
| `./installer.sh flaresolverr` | FlareSolverr, pour les sites protégés par Cloudflare |
| `./installer.sh module` | un lien « Tomarr » dans le menu de Grimmory, et des mangas qui s'ouvrent plus vite ([le détail](grimmory/README.md)) |

## S'en servir

### Chercher

La même barre comprend plusieurs choses :

| Tu tapes | Tu obtiens |
| --- | --- |
| un titre ou une série | le livre ou la série, avec tous ses tomes |
| un auteur | sa page, et ses livres dans les résultats dès que son nom est complet |
| un ISBN, avec ou sans tirets | le livre exact, et la série dont il fait partie |
| l'adresse d'une fiche AniList, Apple Books ou Audible, ou d'une librairie qui y met l'ISBN | le livre de cette fiche |

Depuis **Bibliothèque**, la recherche regarde ce que tu as déjà. Depuis **Découvrir**, elle cherche ce que tu peux ajouter.

### Trouver quoi lire

Sur l'accueil, **Que lire ?** range tes livres par envie : frissonner, rire, t'évader, apprendre. Touche un bac, et précise si tu veux le temps que tu as. Plus bas, **Autre chose** renouvelle les conseils, sans remontrer les mêmes. Une croix écarte un livre pour de bon.

Ton accueil se range dans **Réglages > Accueil et menu** : monte, descends, masque ou ajoute des sections. Tu ne lis pas de comics ? Dis-le dans **Réglages > Mes goûts**, et ils ne te sont plus proposés.

### Demander un livre

Ouvre un livre ou une série, puis touche **Demander**. Pour une série, choisis les tomes : tous, quelques-uns, ou aussi ceux à venir. L'avancement se suit dans **Demandes**. Si rien ne convient, Tomarr te propose ce qui existe, une autre édition ou une version anglaise. Un refus est définitif, il ne te le proposera plus.

Un livre du même titre, mais signé par quelqu'un d'autre ? Touche **Pas lui, mais je le prends** : il arrive sous son propre nom, et la recherche du livre demandé continue.

### Prendre un livre à une adresse

Colle dans la recherche l'adresse d'une page, d'un torrent ou un lien magnet. Tomarr l'ouvre, montre ce qu'on peut y prendre et te laisse choisir. Pour une série publiée chapitre par chapitre, il peut surveiller la page et prendre les suivants.

### Ce n'est pas le bon livre

Sur la page d'un livre arrivé par Tomarr, l'admin peut toucher **Plus**, **Gérer ce livre**, puis **Ce n'est pas le bon livre**. Il est supprimé, cette version ne revient plus, et Tomarr en cherche une autre.

### Déposer tes fichiers

**Bibliothèque > Déposer un livre.** Formats acceptés : epub, pdf, mobi, azw3, cbz, cbr, zip, rar, 7z, m4b, mp3. Vérifie ce que Tomarr a reconnu, corrige si besoin, il range.

### Lire

<p align="center"><img src="images/telephone.webp" width="720" alt="Tomarr sur un téléphone : l'accueil, une fiche et la lecture"></p>

Ouvre un livre et touche **Lire**. Les flèches ou un glissement tournent les pages, `f` met en plein écran, `m` cache les barres. Les webtoons défilent, les mangas se lisent de droite à gauche, et le tome suivant s'enchaîne.

### Télécharger, pour lire sans réseau

Sur la page d'un livre ou d'une série, touche **Télécharger**. Le livre reste dans Tomarr, et tu le retrouves dans **Téléchargements**, même en mode avion. Les navigateurs exigent pour cela une adresse en `https` : voir [l'ouvrir depuis l'extérieur](#louvrir-depuis-lextérieur). Sur téléphone, ajoute Tomarr à l'écran d'accueil, il s'ouvre alors comme une application. Pour une copie dans tes fichiers, touche plutôt **Enregistrer le fichier**.

### Sur le téléphone, comme une application

Tomarr s'installe sans passer par un magasin d'applications. Il lui faut une adresse en `https`.

* **iPhone et iPad** : ouvre Tomarr dans Safari, touche **Partager**, puis **Sur l'écran d'accueil**.
* **Android** : ouvre Tomarr dans Chrome, touche les trois points, puis **Ajouter à l'écran d'accueil**.

Il s'ouvre alors en plein écran, avec son icône, et garde tes livres téléchargés pour lire sans réseau. Si le réseau coupe pendant un téléchargement, les pages déjà reçues sont gardées et la suite reprend toute seule.

### Les liseuses

Chacun relie la sienne depuis **Réglages > Liseuses**.

| Liseuse | Comment ça marche |
| --- | --- |
| **Kindle** | Les livres arrivent par e-mail. L'admin règle une fois le compte qui envoie. |
| **Kobo** | Par son navigateur, prêt en une minute, ou toute seule à chaque synchronisation après un branchement au câble. |
| **PocketBook, Vivlio, Tolino, Boox** | Par leur navigateur : ouvre `/liseuse` à l'adresse de Tomarr et recopie le code affiché. |
| **KOReader, Moon+ Reader, Librera, Panels** | Par le catalogue OPDS. Tomarr donne l'adresse, le nom et un mot de passe à recopier. KOReader garde aussi ta page : dans ses menus, touche la loupe, **Catalogue OPDS**, les trois traits en haut à gauche, puis **Ajouter un catalogue**. |

### Changer de langue

**Réglages > Apparence > Langue de Tomarr.** Français ou anglais, chacun a la sienne. Au départ, c'est celle du navigateur.

**Réglages > Mes goûts > Langue de recherche** choisit les éditions que Tomarr cherche pour toi : français, anglais, espagnol, allemand, italien ou portugais. Rien n'est traduit : Tomarr cherche un livre déjà paru dans cette langue. Elle peut être différente de celle de la maison.

### Inviter des proches

**Réglages > Personnes > Inviter.** Le lien sert une fois, pendant 7 jours.

On peut aussi s'inscrire depuis la page d'entrée. Dans **Réglages > Personnes > Inscription**, tu choisis : sur invitation seulement, avec ton accord (le réglage de départ), ou ouverte à tous.

| Rôle | Ce qu'il peut faire |
| --- | --- |
| **Lecteur** | tout lire, et faire des demandes |
| **Modérateur** | en plus, accepter les demandes, choisir les versions et corriger les fiches |
| **Admin** | tout, y compris les réglages et les comptes |

Pour un lecteur, tu décides si ses demandes attendent un accord, combien il peut en faire par semaine, et s'il voit le contenu pour adultes.

## Tous les réglages

Tout se règle dans la page **Réglages**, et s'enregistre dès que tu y touches. Un champ de recherche mène droit au bon réglage. Les valeurs de départ conviennent à la plupart des gens.

![Les réglages](images/reglages.jpg)

### À ton goût

Chacun a les siens, les autres n'en voient rien :

| Partie | Ce qu'elle change |
| --- | --- |
| **Mon compte** | ton nom, ta photo, ton mot de passe, les livres gardés sur l'appareil |
| **Apparence** | teinte sombre, noire, claire ou comme l'appareil, couleur, taille des couvertures et texte dessous, langue de Tomarr |
| **Accueil et menu** | la page de départ, les entrées du menu, les sections de l'accueil et leur ordre |
| **Mes goûts** | ce que tu lis, ce que tu aimes, ce que tu as écarté, la langue des éditions cherchées |
| **Lecture** | la taille du texte, la police, le fond, et le sens de lecture des mangas, BD, comics et webtoons |
| **Liseuses** | les tiennes, et les adresses à recopier dessus |

Les parties suivantes sont celles de la maison. Seul un admin les voit.

### Ce que Tomarr prend

Pars d'un réglage tout prêt :

| Départ | Ce qu'il fait |
| --- | --- |
| **Équilibré** | la meilleure version, sans se poser de question |
| **Belle qualité** | les scans les plus fins, même lourds |
| **Léger** | des fichiers légers |
| **Je choisis** | Tomarr propose, rien ne part sans ton accord |

Puis change ce que tu veux, pour tout ou pour un seul genre. Les derniers sont sous **Plus de règles** :

| Réglage | À quoi il sert |
| --- | --- |
| **Quand une version convient** | la prendre tout de suite, ou te demander |
| **Langue recherchée** | la tienne parmi six, et celle que tu acceptes à défaut, seulement après ton accord. Ou toutes |
| **Qualité** | légère, normale ou belle, pour les livres dessinés |
| **Taille d'un tome** | un maximum et un minimum, pour écarter les fichiers énormes ou suspects |
| **Seeds au minimum** | combien de personnes doivent partager un torrent, 2 au départ. En dessous, Tomarr n'y touche pas |
| **Pour une série** | de gros lots d'abord, tome par tome, ou ce qui se présente de mieux |
| **Formats** | leur ordre de préférence. La croix en refuse un |
| **Mots** | dans le nom de la version : obligatoire, préféré, à éviter ou interdit |

**Essaie tes règles** montre, pour un titre de ton choix, ce que Tomarr prendrait et pourquoi il écarte le reste, sans rien télécharger.

### Meilleures versions

Un livre déjà rangé peut être remplacé quand mieux arrive : dans ta langue si tu ne l'avais que dans une autre, dans un format que tu préfères, ou avec un mot que tu aimes. Au départ, Tomarr regarde toutes les deux semaines et te demande. L'ancien exemplaire ne part qu'une fois le nouveau en place.

### Recherche automatique

| Réglage | Au départ |
| --- | --- |
| Ce qui est introuvable est cherché à nouveau | tous les jours |
| Après un mois sans succès | toutes les semaines |
| Une série suivie, pour attraper chaque nouveau tome | tous les 2 jours |
| Un auteur suivi | toutes les semaines |
| Un torrent sans seed est abandonné, puis remplacé | après 24 heures |
| Un site en panne est laissé tranquille | 3 heures |

Une demande en priorité haute est cherchée deux fois plus souvent.

### Rangement

* **Ranger tout seul** : sinon les livres attendent dans le dossier de dépôt de Grimmory, et tu les valides là-bas.
* **Alléger les volumes trop lourds** : au-delà de 1 Mo par page. Les pages et leur ordre ne changent pas.
* **Soigner les couvertures** : une image floue est remplacée par la même en net, et les tomes d'une série portent la même édition. Celles que tu choisis ne bougent plus.
* **Chaque genre dans sa bibliothèque** : Tomarr la devine d'après son nom. Change-la ici si les tiennes s'appellent autrement.

### Sources

C'est là que Tomarr cherche. Certaines sont déjà en place :

* **Bibliothèques libres** : Ebooks libres et gratuits, Wikisource, Bibliothèque numérique romande, ÉFÉLÉ, Gloubik, Framabook, Pepper et Carrot, Audiocité, Internet Archive, Projet Gutenberg, LibriVox.
* **Lecture en ligne** : MangaDex et WEBTOON.

Pour en ajouter, touche **Ajouter une source** :

| Source | Ce qu'il te faut |
| --- | --- |
| **Un site** | son adresse. Tomarr trouve comment y chercher. S'il n'y arrive pas, colle l'adresse d'une page de résultats en remplaçant le mot cherché par `{recherche}` |
| **Prowlarr** | son adresse et sa clé API (Settings, General). Avec l'installation complète, c'est déjà fait : touche **Ajouter un site** et choisis dans la liste |
| **Jackett** | son adresse et sa clé API, affichée en haut de sa page |
| **Torznab** | l'adresse d'un seul site de torrents |
| **Catalogue OPDS** | l'adresse d'une bibliothèque en ligne ou chez toi |
| **Flux** | l'adresse d'un flux RSS de torrents ou de livres |

Chaque site peut être mis en pause, préféré ou gardé en secours. En bas de la page, **FlareSolverr** ouvre les sites protégés par Cloudflare. Il doit tourner sur la même machine que Tomarr.

### Dans Grimmory

Les réglages de Grimmory les plus utiles, sans quitter Tomarr : où il cherche les fiches, ce qu'il fait des nouveaux livres, le format des couvertures, les options Kobo et le catalogue compatible Komga.

### E-mails et liseuses

**Connexions > E-mails** règle le compte qui envoie les livres vers les Kindle et les liens des mots de passe oubliés. Avec Gmail, il faut un [mot de passe d'application](https://myaccount.google.com/apppasswords), pas celui de ton compte.

### Connexions

**qBittorrent.** Son adresse et ses identifiants. S'il ne donne pas au dossier de téléchargement le même nom que Tomarr, remplis aussi :

| Champ | Exemple |
| --- | --- |
| Dossier vu par qBittorrent | `/downloads` |
| Le même vu par Tomarr | `/telechargements` |

**Grimmory.** Son adresse et un compte administrateur. « Son adresse dans ton navigateur » sert aux liens qui l'ouvrent.

Si ces applications sont dans d'autres conteneurs, utilise l'adresse de la machine (`http://192.168.1.10:8080`) et non `localhost`, qui désigne Tomarr lui-même.

## Mettre à jour, sauvegarder, déménager

Toutes ces commandes se lancent depuis le dossier de Tomarr.

**Mettre à jour**, tes réglages restent :

```bash
./installer.sh maj
```

**Sauvegarder** les réglages, les comptes et les lectures dans le dossier `sauvegardes`. Tout s'arrête le temps de la copie :

```bash
./installer.sh sauvegarde
```

Ce fichier contient tes mots de passe : garde-le pour toi. Tes livres n'y sont pas, copie leur dossier à part.

**Restaurer ou changer de machine** : télécharge Tomarr dans un dossier neuf, déballe la sauvegarde dedans, puis relance l'installateur.

```bash
git clone https://github.com/sovajri7/tomarr.git && cd tomarr
```

```bash
sudo tar xzpf /chemin/vers/ta-sauvegarde.tgz && sudo ./installer.sh
```

**Arrêter** : `docker compose stop`. **Désinstaller** : `docker compose down`, puis supprime le dossier si tu ne veux rien garder. Par défaut, tes livres sont dedans, dans `donnees/livres`.

## L'ouvrir depuis l'extérieur

Place Tomarr derrière un proxy qui fournit le `https` (Caddy, Traefik, Nginx Proxy Manager, tunnel Cloudflare), vers le port 7979, et seulement après avoir choisi ton mot de passe. Avec Caddy, trois lignes suffisent :

```
tomarr.exemple.fr {
    reverse_proxy 192.168.1.10:7979
}
```

Le proxy doit transmettre l'en-tête `X-Forwarded-Proto`, ce que ceux-ci font déjà. Indique ensuite cette adresse dans **Réglages > Connexions > Adresse de Tomarr** : c'est elle qui figure dans les invitations et les e-mails. N'ouvre pas qBittorrent ni Prowlarr sur Internet, Tomarr n'en a pas besoin.

## En cas de souci

Commence par le journal :

```bash
docker logs --tail 50 tomarr
```

| Ce que tu vois | Quoi faire |
| --- | --- |
| « Tomarr ne peut pas écrire dans son dossier » | `sudo chown -R 1000:1000 donnees/tomarr`, avec tes propres `PUID` et `PGID` |
| « Connecté, mais Tomarr ne voit pas … » en reliant qBittorrent | les deux champs de dossier ne correspondent pas, ou `TELECHARGEMENTS` n'est pas le bon dossier |
| « Tomarr ne trouve pas le fichier de ce livre » | `LIVRES` n'est pas le dossier qui contient les bibliothèques de Grimmory |
| Un livre reste « à ranger » | Tomarr laisse 12 minutes à Grimmory pour trouver une fiche. Au-delà, vérifie que les deux voient le même dossier de dépôt et qu'une bibliothèque existe pour ce genre |
| « Aucun seed ne répond pour l'instant » | personne ne partage ce torrent. Tomarr en prend un autre après 24 heures |
| Un site répond qu'il faut prouver être humain | `./installer.sh flaresolverr` |
| Mot de passe oublié | touche **Mot de passe oublié ?** en entrant. Un lien part par e-mail si ton compte a une adresse, sinon l'admin est prévenu et t'en donne un |
| L'admin a perdu le sien | `docker exec tomarr python -m tomarr.secours` affiche un lien valable une heure |
| Le mot de passe de qBittorrent ou de Prowlarr | celui de qBittorrent est dans `.env`, ligne `QBITTORRENT_MDP`, avec l'utilisateur `admin`. Prowlarr te fait choisir le sien quand tu l'ouvres |
| Un port est déjà pris | relance `./installer.sh`, ou change le port dans `.env` puis `docker compose up -d` |

Toujours bloqué ? [Ouvre un ticket](https://github.com/sovajri7/tomarr/issues) avec ce que tu as fait et ce que dit le journal. Relis-le avant de le coller : n'y laisse ni mot de passe, ni clé, ni adresse personnelle.

## Comment c'est fait

Python 3.13, FastAPI et SQLite côté serveur, JavaScript sans étape de construction côté navigateur. Tu modifies un fichier, tu lances `docker compose up -d --build`, c'est en place.

| Dossier | Contenu |
| --- | --- |
| `tomarr/` | le serveur, et `tomarr/static/` l'interface. La version anglaise est dans `tomarr/static/en.json` |
| `grimmory/` | le module facultatif pour Grimmory |
| `compose.*.yml` | un fichier par application, choisis dans `.env` |
| `donnees/` | tes données, créées à l'installation et jamais envoyées ici |

Côté sécurité : le conteneur tourne sans droits d'administrateur, ta bibliothèque lui est montée en lecture seule, et les mots de passe des comptes ne sont gardés que sous forme hachée. Ceux des applications reliées sont dans `donnees/tomarr`, à garder pour toi.

## Bon à savoir

Tomarr ne fournit aucun contenu. Il interroge les sources que tu ajoutes : à toi de t'assurer que tu as le droit de télécharger ce que tu demandes.

## Licence

Copyright (C) 2026 sovajri7. Tomarr est un logiciel libre, sous [licence AGPL-3.0](LICENSE) : tu peux l'utiliser, le modifier et le partager. Si tu distribues une version modifiée, ou si tu l'ouvres à d'autres sur un réseau, son code doit leur être accessible sous la même licence. Il est fourni sans garantie.

Le dossier `grimmory/` contient du code dérivé de [Grimmory](https://github.com/grimmory-tools/grimmory), sous la même licence. La police Bricolage Grotesque est sous [licence OFL](tomarr/static/OFL.txt).
