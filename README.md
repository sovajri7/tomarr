<p align="center"><img src="images/logo/banniere.svg" alt="Tomarr"></p>

> **Merci, Anna's Archive.**
>
> Pour l'étudiant fauché, pour la gamine qui n'a pas de bibliothèque, pour les livres que plus personne n'imprime et que toi, tu gardais quand même. Tu demandais rien et tu donnais tout.
>
> Meta, Anthropic et OpenAI se sont gavés de livres que tu partageais pour nourrir leurs machines et nous sortir des prompts cramés à la poudre d'IA. Ils pèsent des milliards et on les appelle des génies. Spotify a démarré avec des MP3 pirates et ils t'ont réclamé 322 millions. Toi, tu partageais. Ils t'ont flinguée. Honte à eux.
>
> Les livres sont encore là, on en prend soin. Repose en paix, Anna.

<p align="center">Gestionnaire de livres, BD, comics, mangas, webtoons et livres audio : recherche, téléchargement, rangement et lecture.<br>L'équivalent de Sonarr et Radarr pour tout ce qui se lit.</p>
<p align="center">
<a href="https://github.com/sovajri7/tomarr/actions/workflows/image.yml"><img src="https://img.shields.io/github/actions/workflow/status/sovajri7/tomarr/image.yml?style=flat-square&labelColor=232a40&label=image" alt="État de la construction"></a>
<a href="https://github.com/sovajri7/tomarr/pkgs/container/tomarr"><img src="https://img.shields.io/badge/docker-ghcr.io%2Fsovajri7%2Ftomarr-4fb4f5?style=flat-square&labelColor=232a40" alt="Image Docker : ghcr.io/sovajri7/tomarr"></a>
<img src="https://img.shields.io/badge/plateformes-amd64%20%7C%20arm64-ab97f5?style=flat-square&labelColor=232a40" alt="Plateformes : amd64 et arm64">
<a href="LICENSE"><img src="https://img.shields.io/badge/licence-AGPL--3.0-f486ba?style=flat-square&labelColor=232a40" alt="Licence : AGPL-3.0"></a>
</p>
<p align="center"><b>Français</b> | <a href="README.en.md">English</a></p>

![Accueil](images/accueil.jpg)

<p align="center"><a href="#installation">Installation</a> | <a href="#configuration">Configuration</a> | <a href="#utilisation">Utilisation</a> | <a href="#mise-à-jour">Mise à jour</a> | <a href="#proxy-inverse">Proxy inverse</a> | <a href="#dépannage">Dépannage</a></p>

## Fonctionnalités

* **Recherche** par titre, série, auteur, ISBN, EAN ou lien. Fiches : Apple Books, AniList, Audible, BnF, MangaDex, Open Library. Ajout à la main d'un livre absent des catalogues.
* **Découverte** par catégorie et par genre : meilleures ventes, nouveautés, mieux notés, prix littéraires.
* **Téléchargement** par torrent (qBittorrent avec Prowlarr, Jackett ou Torznab), catalogue OPDS, flux RSS ou site web.
* **Choix de la version** selon la langue, le format, la qualité, la taille, les seeds, des mots-clés et les points donnés à chaque source. Remplacement possible par une meilleure version.
* **Recherche manuelle** : versions disponibles sur toutes les sources, contenu de chaque lot, choix des tomes à télécharger.
* **Suivi** des séries et des auteurs, calendrier des sorties.
* **Suggestions** d'après les lectures, les notes et les coups de cœur de chacun, livres audio compris.
* **Contrôle** des fichiers avant rangement : mauvais tome, page abîmée, doublon. En cas de doute, comparaison côte à côte.
* **Rangement** dans [Grimmory](https://github.com/grimmory-tools/grimmory), avec fiche et couverture.
* **Lecture** dans le navigateur, sur ordinateur et téléphone, y compris hors connexion. Position synchronisée entre les appareils.
* **Liseuses** : Kindle, Kobo, PocketBook, Vivlio, Tolino, Boox. Catalogue OPDS pour les autres applications.
* **Comptes** : trois rôles, invitations, demandes avec validation, limite par personne.
* **Listes de lecture** : privées ou partagées avec le serveur.
* **Communauté** : profils, lectures, notes et classements du serveur. Chacun choisit d'y paraître ou non.
* **Journal** : erreurs, lenteurs, recherches, téléchargements et réponses de chaque site.
* **Interface** en français et en anglais.

## Prérequis

| Élément | Minimum |
| --- | --- |
| Docker | [Docker Engine](https://docs.docker.com/engine/install/) avec Docker Compose v2 |
| Processeur | amd64 ou arm64 |
| Mémoire | 2 Go |
| Disque | 4 Go, sans compter les livres |

| Application | Rôle | Nécessaire |
| --- | --- | --- |
| [Grimmory](https://github.com/grimmory-tools/grimmory) | Bibliothèque | Oui |
| [qBittorrent](https://www.qbittorrent.org) | Client torrent | Pour les torrents |
| [Prowlarr](https://github.com/Prowlarr/Prowlarr) ou [Jackett](https://github.com/Jackett/Jackett) | Indexeurs | Pour les torrents |
| [FlareSolverr](https://github.com/FlareSolverr/FlareSolverr) | Accès aux sites protégés par Cloudflare | Non |

Le [script d'installation](#script-dinstallation) installe celles qui manquent.

## Installation

| Situation | Méthode |
| --- | --- |
| Grimmory et qBittorrent déjà installés | [Docker Compose](#docker-compose-recommandé) ou [Docker CLI](#docker-cli) |
| Aucune application installée | [Script d'installation](#script-dinstallation) |
| Portainer, Dockge, CasaOS, NAS | [`portainer.yml`](#portainer-dockge-casaos-nas) |

### Docker Compose (recommandé)

```yaml
services:
  tomarr:
    image: ghcr.io/sovajri7/tomarr:latest
    container_name: tomarr
    user: "1000:1000"
    environment:
      - TZ=Europe/Paris
    volumes:
      - /chemin/tomarr:/config
      - /chemin/livres:/bibliotheque:ro
      - /chemin/bookdrop:/bookdrop
      - /chemin/telechargements:/telechargements:ro
    ports:
      - 7979:7979
    restart: unless-stopped
```

Créer le dossier de configuration, puis démarrer :

```bash
mkdir -p /chemin/tomarr && sudo chown 1000:1000 /chemin/tomarr
```

```bash
docker compose up -d
```

### Docker CLI

```bash
mkdir -p /chemin/tomarr && sudo chown 1000:1000 /chemin/tomarr
```

```bash
docker run -d \
  --name=tomarr \
  --user=1000:1000 \
  -e TZ=Europe/Paris \
  -p 7979:7979 \
  -v /chemin/tomarr:/config \
  -v /chemin/livres:/bibliotheque:ro \
  -v /chemin/bookdrop:/bookdrop \
  -v /chemin/telechargements:/telechargements:ro \
  --restart unless-stopped \
  ghcr.io/sovajri7/tomarr:latest
```

### Paramètres

| Paramètre | Fonction |
| --- | --- |
| `-p 7979:7979` | Interface web |
| `--user=1000:1000` | UID et GID du propriétaire des dossiers (commande `id`), les mêmes que pour Grimmory |
| `-e TZ=Europe/Paris` | Fuseau horaire |
| `-v /config` | Base de données, réglages et comptes |
| `-v /bibliotheque` | Dossier des livres de Grimmory, en lecture seule |
| `-v /bookdrop` | Dossier de dépôt de Grimmory, où Tomarr place les fichiers à ranger |
| `-v /telechargements` | Dossier de téléchargement de qBittorrent, en lecture seule |

Variables facultatives. Elles préremplissent un réglage encore vide et ne remplacent jamais un réglage existant.

| Variable | Fonction |
| --- | --- |
| `TOMARR_GRIMMORY` | URL de Grimmory, par exemple `http://192.168.1.10:6060` |
| `TOMARR_QBITTORRENT` | URL de qBittorrent |
| `TOMARR_QBITTORRENT_NOM` | Utilisateur qBittorrent, `admin` par défaut |
| `TOMARR_QBITTORRENT_MDP` | Mot de passe qBittorrent |
| `TOMARR_QBITTORRENT_DOSSIER` | Dossier de téléchargement vu par qBittorrent, par exemple `/downloads` |
| `TOMARR_PROWLARR` | URL de Prowlarr |
| `TOMARR_PROWLARR_CLE` | Clé API de Prowlarr |
| `TOMARR_FLARESOLVERR` | URL de FlareSolverr |

### Dossiers partagés

Tomarr, Grimmory et qBittorrent doivent monter les mêmes dossiers de la machine.

| Dossier de la machine | Tomarr | Grimmory | qBittorrent |
| --- | --- | --- | --- |
| `/chemin/livres` | `/bibliotheque` | `/books` | |
| `/chemin/bookdrop` | `/bookdrop` | `/bookdrop` | |
| `/chemin/telechargements` | `/telechargements` | | `/telechargements` |

* Si qBittorrent utilise un autre nom, comme `/downloads`, l'indiquer avec `TOMARR_QBITTORRENT_DOSSIER` ou dans **Réglages > Connexions**.
* Si les bibliothèques sont dans plusieurs dossiers, monter chacune sous le nom qu'elle porte dans Grimmory : `/disque2/Mangas:/bibliotheque/Mangas:ro`.

### Script d'installation

Installe Tomarr, Grimmory, qBittorrent et Prowlarr, déjà reliés entre eux :

```bash
curl -fsSL https://raw.githubusercontent.com/sovajri7/tomarr/main/installer.sh | sh
```

Le script demande la langue, les applications à installer et le dossier des livres. Il crée un dossier `tomarr`, choisit des ports libres et génère les mots de passe dans `.env`. Grimmory, qBittorrent, Prowlarr et Jackett sont réutilisés s'ils tournent déjà sur la machine.

Sans question, avec une option :

```bash
curl -fsSL https://raw.githubusercontent.com/sovajri7/tomarr/main/installer.sh | sh -s -- tout
```

| Option | Applications |
| --- | --- |
| `tout` | Tomarr, Grimmory, qBittorrent, Prowlarr |
| `grimmory` | Tomarr, Grimmory |
| `seul` | Tomarr |

Pour ajouter une application par la suite, depuis le dossier `tomarr` :

| Commande | Ajoute |
| --- | --- |
| `./installer.sh grimmory` | Grimmory |
| `./installer.sh qbittorrent` | qBittorrent |
| `./installer.sh prowlarr` | Prowlarr |
| `./installer.sh flaresolverr` | FlareSolverr |
| `./installer.sh module` | Le [module Grimmory](grimmory/README.md) : lien vers Tomarr, ouverture plus rapide des CBZ et CBR |

<details>
<summary>Fichier <code>.env</code> et installation sans le script</summary>

```bash
git clone https://github.com/sovajri7/tomarr.git && cd tomarr && cp .env.example .env
```

| Variable | Fonction |
| --- | --- |
| `COMPOSE_FILE` | Fichiers à démarrer, séparés par `:`. Exemple : `compose.yml:compose.grimmory.yml` |
| `PUID`, `PGID` | UID et GID du propriétaire des dossiers |
| `TZ` | Fuseau horaire |
| `LIVRES` | Dossier des livres |
| `BOOKDROP` | Dossier de dépôt de Grimmory |
| `TELECHARGEMENTS` | Dossier de téléchargement de qBittorrent |
| `QBITTORRENT_DOSSIER` | Nom de ce dossier dans un qBittorrent déjà installé |
| `TOMARR_PORT`, `GRIMMORY_PORT`, `QBITTORRENT_PORT`, `QBITTORRENT_ENTRANT`, `PROWLARR_PORT` | Ports |
| `GRIMMORY_BASE_MDP`, `GRIMMORY_BASE_MDP_ROOT` | Mots de passe de la base de Grimmory, à choisir |
| `QBITTORRENT_MDP`, `PROWLARR_CLE` | Générés par `./installer.sh` |
| `TOMARR_ADRESSE` | URL de Tomarr, pour le module Grimmory |

```bash
docker compose up -d
```

</details>

### Portainer, Dockge, CasaOS, NAS

1. Coller le contenu de [`portainer.yml`](portainer.yml) dans une nouvelle pile. Il contient Tomarr et Grimmory.
2. Remplacer `/chemin` et les deux mots de passe.
3. Démarrer la pile.

### Windows et macOS

Installer [Docker Desktop](https://docs.docker.com/get-docker/), puis lancer le script d'installation dans le Terminal (macOS) ou dans Ubuntu sous [WSL](https://learn.microsoft.com/fr-fr/windows/wsl/install) (Windows).

## Premier démarrage

1. Ouvrir `http://<adresse IP>:7979`.
2. Créer le compte administrateur.
3. Suivre l'assistant.

> [!IMPORTANT]
> Le premier compte créé est administrateur. Le créer avant d'exposer Tomarr sur Internet. Depuis une adresse publique, un code est demandé : il est écrit dans `docker logs tomarr`.

![Assistant de premier démarrage](images/premiers-pas.jpg)

| Étape | À renseigner |
| --- | --- |
| Bibliothèque | Compte administrateur de Grimmory, nouveau ou existant |
| Téléchargements | URL et identifiants de qBittorrent |
| Sources | Indexeurs, sites et catalogues |
| Préférences | Profil de départ et langue |

L'assistant reste accessible dans **Réglages > Connexions > Premiers pas**.

## Configuration

Les réglages sont enregistrés à chaque modification. Ceux du serveur sont réservés aux administrateurs.

![Réglages](images/reglages.jpg)

### Connexions

| Réglage | Valeur |
| --- | --- |
| Grimmory | URL et compte administrateur |
| qBittorrent | URL, identifiants, correspondance du dossier de téléchargement |
| E-mails | Serveur SMTP, pour les Kindle et les mots de passe oubliés. Gmail demande un [mot de passe d'application](https://myaccount.google.com/apppasswords) |
| FlareSolverr | URL, pour les sites protégés par Cloudflare |
| Adresse de Tomarr | URL publique, utilisée dans les invitations et les liens |

Entre conteneurs, utiliser l'adresse IP de la machine ou le nom du service, pas `localhost`.

### Sources

| Type | Valeur |
| --- | --- |
| Prowlarr, Jackett | URL et clé API |
| Torznab | URL de l'indexeur |
| Catalogue OPDS | URL du catalogue |
| Flux | URL du flux RSS |
| Site | URL du site. Si la recherche n'est pas détectée, URL d'une page de résultats où le mot cherché est remplacé par `{recherche}` |

MangaDex, WEBTOON et onze bibliothèques libres sont préconfigurés. Chaque source peut être mise en pause.

Chaque source reçoit un nombre de points, 0 par défaut. Entre deux versions qui conviennent, celle de la source qui a le plus de points est téléchargée, même avec moins de seeds. Un nombre négatif place la source en dernier. Le titre, la langue, le format préféré et le minimum de seeds restent prioritaires.

### Profil de téléchargement

Partie **Ce que Tomarr prend**. Les réglages valent pour toutes les catégories ou pour une seule.

| Profil | Effet |
| --- | --- |
| Équilibré | Meilleur compromis entre qualité et taille |
| Belle qualité | Scans les plus fins, même lourds |
| Léger | Fichiers les plus petits |
| Je choisis | Validation manuelle de chaque version |

| Réglage | Effet |
| --- | --- |
| Langue recherchée | Langue demandée et langue de repli. Six langues |
| Qualité | Légère, normale ou belle, pour les livres dessinés |
| Taille d'un tome | Taille minimale et maximale |
| Seeds au minimum | Ignore les torrents moins partagés |
| Pour une série | Lots complets, ou tome par tome |
| Formats | Ordre de préférence |
| Mots | Mots obligatoires, préférés, à éviter ou interdits dans le nom d'une version |

**Essaie tes règles** affiche le résultat pour un titre, sans rien télécharger.

### Recherche automatique

| Réglage | Par défaut |
| --- | --- |
| Nouvelle recherche d'un livre introuvable | Tous les jours, puis toutes les semaines après un mois |
| Recherche des nouveaux tomes d'une série suivie | Tous les 2 jours |
| Recherche des nouveaux livres d'un auteur suivi | Toutes les semaines |
| Remplacement d'un torrent sans seed | Après 24 heures |
| Pause d'une source en panne | 3 heures |
| Remplacement d'un livre par une meilleure version | Après validation. Selon la langue, le format ou un mot préféré |

### Autres réglages

| Partie | Contenu |
| --- | --- |
| Mon compte | Nom, photo, adresse e-mail, mot de passe, appareils connectés, langue de l'interface |
| Apparence | Fond, couleur, taille des couvertures |
| Accueil et menu | Page d'ouverture, sections de l'accueil, entrées et ordre du menu, liens personnalisés |
| Contenu | Catégories lues, contenu pour adultes, langue de recherche, titres écartés |
| Lecture | Police, taille, fond, affichage des pages, sens de lecture |
| Liseuses | Liseuses et applications OPDS |
| Bibliothèque | Rangement automatique, allègement des fichiers trop lourds, couvertures, contrôle des fichiers, dossier de chaque catégorie, sources des fiches |
| Personnes | Comptes, rôles, invitations, inscriptions, limites |
| Journal | Erreurs, lenteurs, recherches, demandes, téléchargements et sites. Filtre, détail de chaque ligne, téléchargement du fichier |

## Utilisation

![Bibliothèque](images/bibliotheque.jpg)

### Recherche

La barre de recherche accepte un titre, une série, un auteur, un ISBN, un EAN, l'adresse d'une page ou d'un torrent et un lien magnet. Dans **Bibliothèque**, elle cherche parmi les livres présents. Ailleurs, dans les catalogues.

Un livre absent des catalogues s'ajoute sous les résultats : **Ajoute-le à la main**, avec son titre, son auteur, sa catégorie et son ISBN. Il se demande ensuite comme les autres.

### Découverte

**Découvrir** classe les livres par catégorie, puis par genre : meilleures ventes, nouveautés, mieux notés, prix littéraires. L'accueil reprend ces choix au-dessus de chaque rangée. Son contenu et son ordre se règlent dans **Réglages > Accueil et menu**.

### Demandes

![Fiche d'un livre](images/fiche.jpg)

1. Ouvrir une fiche et appuyer sur **Demander**.
2. Pour une série, choisir les tomes : tous, une sélection, ou aussi les prochains.
3. Suivre l'avancement dans **Demandes**.

![Demandes](images/demandes.jpg)

| Onglet | Contenu |
| --- | --- |
| À décider | Questions en attente : autre langue, autre édition, version audio, titre voisin, fichier douteux |
| En route | Téléchargements en cours |
| En recherche | Demandes sans version disponible, avec la date du prochain essai |
| Arrivés | Derniers livres rangés |
| Suivis | Séries et auteurs suivis |

Un lecteur voit ses propres demandes. Un modérateur ou un admin voit toutes les demandes, qui les a faites, et peut filtrer par personne.

* Une demande sans résultat est relancée automatiquement.
* Les tomes qui manquent aux catalogues sont déduits de la série et recherchés.
* Une autre édition ou une autre langue est proposée quand la version demandée n'existe pas. Un refus est définitif, même si le même fichier revient sous un autre nom.
* Une version qui n'a pas assez de seeds est signalée sur la demande. **Plus** permet de la prendre quand même.
* Un fichier douteux n'est pas rangé. **Comparer** l'affiche à côté du livre présent : couverture, pages, longueur, début du texte.
* Fichier incorrect : **Plus > Gérer ce livre > Ce n'est pas le bon livre**. Le fichier est supprimé et la recherche repart.

![Comparaison de deux fichiers](images/comparer.jpg)

### Recherche manuelle

**Demandes > Chercher à la main**. Réservée aux modérateurs et aux admins.

![Recherche manuelle](images/recherche.jpg)

* Les résultats de toutes les sources sont regroupés par œuvre. Filtre par langue et par catégorie, tri par pertinence, seeds, date ou taille.
* Avec un numéro, par exemple `Les Misérables T3`, les versions qui contiennent ce tome sont affichées en premier.
* **Choisir** affiche le contenu d'un lot. Le tome cherché est coché, les livres déjà présents sont signalés.
* Chaque fichier est rangé sous la série et le tome qu'il contient, et non sous le tome cherché. Un lot de plusieurs séries est présenté série par série.

![Contenu d'un lot](images/contenu.jpg)

### Ajout de fichiers

**Bibliothèque > Déposer un livre**. Formats acceptés : epub, pdf, mobi, azw3, cbz, cbr, zip, rar, 7z, m4b, mp3.

### Lecture

<p align="center"><img src="images/telephone.webp" width="720" alt="Accueil, fiche et lecture sur téléphone"></p>

| Action | Résultat |
| --- | --- |
| **Lire** | Ouvre le livre à la dernière page lue |
| **Télécharger** | Garde le livre dans l'application, pour la lecture hors connexion |
| **Enregistrer le fichier** | Télécharge le fichier d'origine |

Les mangas s'ouvrent de droite à gauche. Le sens se change dans les réglages de la page de lecture.

Les livres audio s'ouvrent dans un lecteur avec chapitres, vitesse et minuteur. L'écoute continue pendant la navigation dans l'application.

### Application mobile

Nécessite une adresse en `https` ([Proxy inverse](#proxy-inverse)).

| Système | Installation |
| --- | --- |
| iOS, iPadOS | Safari > **Partager** > **Sur l'écran d'accueil** |
| Android | Chrome > menu > **Ajouter à l'écran d'accueil** |

### Liseuses et OPDS

Configuration dans **Réglages > Liseuses**.

| Appareil | Transfert |
| --- | --- |
| Kindle | E-mail |
| Kobo | Synchronisation ou navigateur |
| PocketBook, Vivlio, Tolino, Boox | Navigateur, à l'adresse `/liseuse` |
| KOReader, Moon+ Reader, Librera, Panels | OPDS |

Catalogue OPDS : `http://<adresse IP>:7979/opds`, avec le nom et le mot de passe du compte Tomarr.

### Comptes

**Réglages > Personnes > Inviter** crée un lien valable 7 jours, pour une seule personne.

| Rôle | Droits |
| --- | --- |
| Lecteur | Lire et demander |
| Modérateur | Lire, demander, valider les demandes, chercher à la main, corriger les fiches |
| Admin | Tous |

L'inscription sans invitation et le nombre de demandes par personne se règlent au même endroit.

### Listes de lecture

**Mes listes** contient **À lire**, **J'aime** et les listes personnelles.

* **Nouvelle liste** crée une liste. Les livres s'ajoutent depuis leur fiche ou depuis la liste, et leur ordre se change.
* Une liste est privée par défaut. Partagée, elle apparaît dans **Communauté** et sur le profil de la personne.

### Communauté

Affiche les lectures en cours, les livres les plus lus et les mieux notés du serveur, les lecteurs et les listes partagées.

![Communauté](images/communaute.jpg)

Chaque personne a un profil : quelques mots, cinq titres préférés, lectures en cours, coups de cœur, notes et listes.

![Profil](images/profil.jpg)

* Chacun choisit à sa première connexion de rendre son profil public ou non. Le choix se change dans **Profil**, qui montre aussi ce que les autres voient.
* Les lectures privées ne sont jamais nommées. Elles comptent dans les totaux à partir de deux personnes.
* Les notes privées ne sont pas prises en compte. Les titres pour adultes ne sont jamais affichés.

## Mise à jour

Docker Compose :

```bash
docker compose pull && docker compose up -d
```

Docker CLI, puis relancer la commande `docker run` d'origine :

```bash
docker pull ghcr.io/sovajri7/tomarr:latest && docker rm -f tomarr
```

Script d'installation, depuis le dossier `tomarr` :

```bash
./installer.sh maj
```

## Sauvegarde et restauration

Avec Docker Compose ou Docker CLI : arrêter le conteneur et copier le dossier monté sur `/config`.

Avec le script d'installation :

```bash
./installer.sh sauvegarde
```

L'archive est créée dans `sauvegardes`. Elle contient les réglages, les comptes et les mots de passe de toutes les applications, sans les livres.

Restauration, sur une machine neuve :

```bash
git clone https://github.com/sovajri7/tomarr.git && cd tomarr
```

```bash
sudo tar xzpf /chemin/vers/sauvegarde.tgz && sudo ./installer.sh
```

## Désinstallation

Depuis le dossier du fichier compose :

```bash
docker compose down
```

Les dossiers montés restent en place, livres compris. Avec le script, les réglages et, par défaut, les livres sont dans `tomarr/donnees`.

## Proxy inverse

Caddy :

```
tomarr.exemple.fr {
    reverse_proxy 192.168.1.10:7979
}
```

Nginx :

```nginx
server {
    listen 443 ssl;
    server_name tomarr.exemple.fr;
    ssl_certificate     /chemin/fullchain.pem;
    ssl_certificate_key /chemin/privkey.pem;
    client_max_body_size 0;

    location / {
        proxy_pass http://192.168.1.10:7979;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

Traefik, Nginx Proxy Manager et les tunnels Cloudflare conviennent aussi. Renseigner ensuite l'URL publique dans **Réglages > Connexions > Adresse de Tomarr**.

Ne pas exposer qBittorrent ni Prowlarr.

## Dépannage

**Réglages > Journal** affiche les erreurs, les lenteurs et les réponses des sites. Si l'interface ne s'ouvre pas :

```bash
docker logs --tail 50 tomarr
```

| Symptôme | Solution |
| --- | --- |
| « Tomarr ne peut pas écrire dans son dossier » | `sudo chown -R 1000:1000 /chemin/tomarr`, avec l'UID et le GID du conteneur |
| « Connecté, mais Tomarr ne voit pas … » (qBittorrent) | Corriger la correspondance du dossier de téléchargement dans **Connexions** |
| « Tomarr ne trouve pas le fichier de ce livre » | Monter sur `/bibliotheque` le même dossier que Grimmory |
| Un livre reste « à ranger » plus de 12 minutes | Vérifier que `/bookdrop` est le même dossier dans Tomarr et Grimmory, et qu'une bibliothèque existe pour la catégorie |
| Une application OPDS refuse la connexion | Vérifier que l'adresse finit par `/opds` et utiliser le compte Tomarr |
| Une page ou une recherche est lente | **Réglages > Journal > Lenteurs** : la ligne donne la durée et le site en cause |
| Une source demande une vérification Cloudflare | Installer FlareSolverr : `./installer.sh flaresolverr` |
| Un code est demandé à la création du premier compte | `docker logs tomarr` l'affiche. Il n'est pas demandé depuis le réseau local |
| Mot de passe oublié | Lien **Mot de passe oublié ?** sur la page de connexion |
| Mot de passe administrateur perdu | `docker exec tomarr python -m tomarr.secours` affiche un lien valable une heure |
| Mot de passe de qBittorrent installé par le script | Utilisateur `admin`, mot de passe dans `.env`, ligne `QBITTORRENT_MDP` |
| Port déjà utilisé | Changer la partie gauche de `7979:7979`, ou relancer `./installer.sh` |

## Support

[Ouvrir un ticket](https://github.com/sovajri7/tomarr/issues) avec le journal (**Réglages > Journal > Télécharger**) et le numéro de version, affiché en bas du menu des réglages. Le journal masque les clés et les mots de passe. Relire le fichier avant de le publier.

## Développement

Python 3.13, FastAPI, SQLite. Interface en JavaScript, sans étape de construction.

```bash
docker compose up -d --build
```

| Dossier | Contenu |
| --- | --- |
| `tomarr/` | Serveur |
| `tomarr/static/` | Interface en français, traduction anglaise dans `en.json` |
| `grimmory/` | Module facultatif pour Grimmory |
| `images/logo/` | Logo et bannières |

Le conteneur tourne sans privilèges et ne peut pas modifier la bibliothèque. Les mots de passe des comptes sont hachés.

## Licence

[AGPL-3.0](LICENSE). Copyright (C) 2026 sovajri7. Sans garantie.

`grimmory/` contient du code dérivé de [Grimmory](https://github.com/grimmory-tools/grimmory), sous la même licence. Police Bricolage Grotesque sous [licence OFL](tomarr/static/OFL.txt).

Tomarr ne fournit aucun contenu. L'utilisateur est responsable des sources qu'il ajoute et des fichiers qu'il télécharge.
