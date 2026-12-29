<p align="center"><img src="tomarr/static/icone.svg" width="120" alt=""></p>
<h1 align="center">Tomarr</h1>

Comme Sonarr et Radarr, mais pour tout ce qui se lit : livres, BD, comics, mangas, webtoons et livres audio.

Tu cherches un titre, tu le demandes, Tomarr le trouve dans tes sources, le télécharge, le prépare et le range dans [Grimmory](https://github.com/grimmory-tools/grimmory) avec sa couverture et sa fiche. Tu le lis ensuite dans le navigateur, sur ton téléphone ou sur ta liseuse.

* **Découvrir** : rayons, tendances, calendrier des sorties et conseils d'après tes lectures.
* **Demander** : un tome, une série entière ou la suite à venir. En français, sinon en anglais, à toi de régler.
* **Lire** : lecteur de BD, de romans, de PDF et de livres audio, y compris hors connexion.
* **Partager** : invite tes proches, chacun a son compte, ses lectures et ses limites.
* **Liseuses** : catalogue OPDS, envoi par e-mail vers Kindle, Kobo et KOReader.

L'interface est en français.

## Installer

Il te faut un serveur Linux avec [Docker et Docker Compose](https://docs.docker.com/get-docker/). Compte environ 2 Go de disque et 1 Go de mémoire, un peu plus avec Grimmory.

### Tu n'as pas encore Grimmory

Cette commande installe Tomarr, Grimmory et sa base de données, et les branche sur les mêmes dossiers :

```bash
git clone https://github.com/sovajri7/tomarr.git && cd tomarr && ./installer.sh grimmory
```

Remplace `grimmory` par `module` pour avoir en plus un lien « Tomarr » dans le menu de Grimmory et des mangas qui s'ouvrent plus vite : voir [le module](grimmory/README.md).

### Tu as déjà Grimmory

```bash
git clone https://github.com/sovajri7/tomarr.git && cd tomarr && cp .env.example .env
```

Ouvre `.env` et indique **les dossiers que Grimmory utilise déjà** :

| Réglage | Ce qu'il faut mettre |
| --- | --- |
| `LIVRES` | le dossier du serveur qui contient toutes tes bibliothèques |
| `BOOKDROP` | le dossier du serveur monté sur `/bookdrop` dans Grimmory |
| `TELECHARGEMENTS` | le dossier du serveur où qBittorrent télécharge |
| `PUID` et `PGID` | le propriétaire de ces dossiers, les mêmes que pour Grimmory |

Puis démarre :

```bash
./installer.sh
```

### Le premier démarrage

Ouvre `http://adresse-du-serveur:7979` et choisis ton nom et ton mot de passe. **Fais-le tout de suite** : la première personne qui ouvre Tomarr en devient propriétaire.

## Relier Grimmory

Tomarr cherche et télécharge, Grimmory garde la bibliothèque. Sans lui, les livres trouvés attendent simplement dans le dossier de dépôt.

1. Ouvre Grimmory (`http://adresse-du-serveur:6060`) et crée son compte administrateur.
2. Crée une bibliothèque par genre. Avec l'installation complète, les dossiers sont déjà prêts :

   | Bibliothèque | Dossier dans Grimmory |
   | --- | --- |
   | Livres | `/books/Livres` |
   | BD | `/books/BD` |
   | Mangas | `/books/Mangas` |
   | Webtoons | `/books/Webtoons` |
   | Comics | `/books/Comics` |
   | Livres audio | `/books/Livres audio` |

   Garde ces noms : Tomarr s'en sert pour savoir où ranger. Avec d'autres noms, choisis la bibliothèque de chaque genre dans **Réglages > Rangement**.
3. Dans Tomarr, ouvre **Réglages > Grimmory** :

   | Champ | Valeur |
   | --- | --- |
   | Adresse | `http://grimmory:6060` avec l'installation complète, sinon `http://adresse-du-serveur:6060` |
   | Utilisateur et mot de passe | un compte **administrateur** de Grimmory |
   | Son adresse dans ton navigateur | celle que tu tapes pour ouvrir Grimmory |

Deux conditions pour que tout marche :

* **le même dossier de dépôt.** Ce que Tomarr pose dans `/bookdrop`, Grimmory doit le voir dans son propre `/bookdrop` ;
* **les mêmes livres.** Tomarr lit les fichiers directement dans `/bibliotheque`, en lecture seule. Si tes bibliothèques sont dans plusieurs dossiers du serveur, monte chacune sous le nom qu'elle a dans Grimmory, par exemple `/disque2/Mangas:/bibliotheque/Mangas:ro` pour un dossier que Grimmory appelle `/Mangas`.

Quand tu invites quelqu'un, Tomarr peut lui créer son compte Grimmory pour garder sa progression.

## Relier le téléchargement

**qBittorrent**, dans **Réglages > qBittorrent**. Donne son adresse et ses identifiants. qBittorrent et Tomarr voient souvent le même dossier sous deux noms. Indique alors :

| Champ | Exemple |
| --- | --- |
| Dossier vu par qBittorrent | `/downloads` |
| Le même vu par Tomarr | `/telechargements` |

**Les sources**, dans **Réglages > Sources**. Tomarr accepte Jackett, Prowlarr, une adresse Torznab, un catalogue OPDS, un flux RSS ou l'adresse d'un site. Plusieurs bibliothèques libres de droits sont déjà là, sans rien régler.

**FlareSolverr** est facultatif, pour les sites protégés par Cloudflare. Son adresse se règle tout en bas de la page des sources.

Si ces applications tournent dans d'autres conteneurs, utilise l'adresse du serveur (`http://192.168.1.10:9117`) et non `localhost`, qui désigne Tomarr lui-même.

## Au quotidien

Mettre à jour :

```bash
git pull && docker compose up -d --build
```

Voir ce qui se passe :

```bash
docker logs -f tomarr
```

**Sauvegarder** : copie le dossier `donnees/tomarr`, Tomarr arrêté (`docker compose stop tomarr`). Il contient tes réglages, tes comptes et les mots de passe des applications reliées : garde-le pour toi.

**Ouvrir depuis l'extérieur** : place Tomarr derrière un proxy qui fournit le HTTPS (Caddy, Traefik, Nginx Proxy Manager, tunnel Cloudflare), vers le port 7979, et seulement après avoir choisi ton mot de passe. Le proxy doit transmettre l'en-tête `X-Forwarded-Proto`.

## En cas de souci

| Ce que tu vois | Quoi faire |
| --- | --- |
| « Tomarr ne peut pas écrire dans son dossier » dans le journal | `sudo chown -R 1000:1000 donnees/tomarr`, avec tes propres `PUID` et `PGID` |
| « Connecté, mais Tomarr ne voit pas … » en reliant qBittorrent | les deux champs de dossier ci-dessus ne correspondent pas, ou `TELECHARGEMENTS` n'est pas le bon dossier |
| « Tomarr ne trouve pas le fichier de ce livre » | `LIVRES` n'est pas le dossier qui contient les bibliothèques de Grimmory |
| Un livre reste « à ranger » | Grimmory ne voit pas le même dossier de dépôt, ou n'a pas de bibliothèque pour ce genre |

## Comment c'est fait

Python 3.13, FastAPI et SQLite côté serveur. JavaScript sans étape de construction côté navigateur : tu modifies un fichier, tu relances `docker compose up -d --build`, c'est en place.

## Bon à savoir

Tomarr ne fournit aucun contenu. Il interroge les sources que tu ajoutes : c'est à toi de t'assurer que tu as le droit de télécharger ce que tu demandes.

La police Bricolage Grotesque est sous [licence OFL](tomarr/static/OFL.txt). Le dossier `grimmory/` contient du code dérivé de Grimmory, sous [licence AGPL-3.0](grimmory/LICENSE).
