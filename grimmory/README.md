# Le module facultatif pour Grimmory

Il fait deux choses, sans rien modifier dans les fichiers de Grimmory :

* il ajoute un lien « Tomarr » dans le menu de gauche de Grimmory, pour les administrateurs ;
* il ouvre et enregistre beaucoup plus vite les mangas et les BD. Grimmory 3.7.0 rouvre toute l'archive une fois par page ([ticket 3479](https://github.com/grimmory-tools/grimmory/issues/3479)) : le module ne l'ouvre qu'une fois.

## L'installer

Avec l'installation complète, une seule commande depuis la racine du dépôt :

```bash
./installer.sh module
```

Pour un Grimmory déjà en place, construis l'image, puis remplace `grimmory/grimmory:latest` par `grimmory-tomarr` dans ton fichier compose et ajoute la variable `TOMARR_ADRESSE` (l'adresse de Tomarr telle que tu l'ouvres dans ton navigateur) :

```bash
docker build --pull -t grimmory-tomarr grimmory
```

Si ton fichier compose fixe lui-même `JAVA_TOOL_OPTIONS`, ajoute à la fin de cette ligne ` -javaagent:/app/ouverture-rapide.jar`, sinon le module n'est pas chargé.

## Quand Grimmory se met à jour

Relance la même construction : elle part de la dernière version de Grimmory. Au démarrage, le module regarde ce qui a changé et le dit dans le journal du conteneur (`docker logs tomarr-grimmory`, lignes `[ouverture-rapide]`) :

* rien n'a changé dans les parties qu'il accélère : il est actif ;
* elles ont trop changé : il n'y touche pas, et Grimmory marche avec son code d'origine.

## Le retirer

Enlève `compose.module.yml` de la ligne `COMPOSE_FILE` du fichier `.env`, puis `docker compose up -d`.

## Licence

`src/CbxReaderService.java` et `src/CbxMetadataWriter.java` sont des versions modifiées de fichiers de [Grimmory](https://github.com/grimmory-tools/grimmory), publié sous licence AGPL-3.0. Tout ce dossier est donc sous cette même licence : voir [LICENSE](LICENSE).
