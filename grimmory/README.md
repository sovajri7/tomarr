# Module Grimmory

Module facultatif. Il ajoute deux fonctions à Grimmory, sans modifier ses fichiers :

* un lien « Tomarr » dans le menu de gauche, pour les administrateurs ;
* une ouverture et un enregistrement plus rapides des CBZ et CBR. Grimmory 3.7.0 rouvre l'archive pour chaque page ([ticket 3479](https://github.com/grimmory-tools/grimmory/issues/3479)), le module l'ouvre une seule fois.

## Installation

Avec l'installation complète, depuis la racine du dépôt :

```bash
./installer.sh module
```

Avec un Grimmory existant :

1. Construire l'image :

```bash
docker build --pull -t grimmory-tomarr grimmory
```

2. Dans le fichier compose, remplacer `grimmory/grimmory:latest` par `grimmory-tomarr` et ajouter la variable `TOMARR_ADRESSE` (URL de Tomarr dans le navigateur).
3. Si le fichier compose définit `JAVA_TOOL_OPTIONS`, ajouter ` -javaagent:/app/ouverture-rapide.jar` à la fin de sa valeur.

## Mise à jour

Relancer la construction : elle part de la dernière version de Grimmory. L'état du module est écrit dans le journal du conteneur (`docker logs tomarr-grimmory`, lignes `[ouverture-rapide]`) :

* code de Grimmory inchangé : module actif ;
* code de Grimmory trop différent : ouverture d'origine conservée.

## Désinstallation

Retirer `compose.module.yml` de la ligne `COMPOSE_FILE` du fichier `.env`, puis :

```bash
docker compose up -d
```

## Licence

`src/CbxReaderService.java` et `src/CbxMetadataWriter.java` sont des versions modifiées de fichiers de [Grimmory](https://github.com/grimmory-tools/grimmory), publié sous licence AGPL-3.0. Ce dossier est sous la même licence : voir [LICENSE](LICENSE).
