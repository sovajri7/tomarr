#!/bin/sh
# Prépare le fichier .env et les dossiers, puis démarre tout.
#   ./installer.sh            Tomarr seul
#   ./installer.sh grimmory   Tomarr et Grimmory, reliés aux mêmes dossiers
#   ./installer.sh module     comme « grimmory », avec le lien vers Tomarr dans le menu de Grimmory et l'ouverture rapide des mangas
# On peut le relancer sans risque : il ne remplace jamais un réglage ni un mot de passe déjà choisi.
set -eu
cd "$(dirname "$0")"
dire() { printf '%s\n' "$*"; }
stop() { dire "$*" >&2; exit 1; }
lire() { sed -n "s/^$1=//p" .env | tail -n 1; }
ecrire() { grep -v "^$1=" .env > .env.neuf || true; printf '%s=%s\n' "$1" "$2" >> .env.neuf; cat .env.neuf > .env; rm -f .env.neuf; }
hasard() { od -An -N 24 -tx1 /dev/urandom | tr -d ' \n'; }

case "${1:-}" in
  "") quoi="" ;;
  grimmory) quoi=compose.yml:compose.grimmory.yml ;;
  module) quoi=compose.yml:compose.grimmory.yml:compose.module.yml ;;
  *) stop "Je ne connais que : ./installer.sh, ./installer.sh grimmory, ./installer.sh module" ;;
esac
docker compose version >/dev/null 2>&1 || stop "Il faut Docker avec Docker Compose : https://docs.docker.com/get-docker/"

umask 077
if [ ! -f .env ]; then
  cp .env.example .env
  moi=$(id -u); groupe=$(id -g)
  [ "$moi" != 0 ] || { moi=${SUDO_UID:-1000}; groupe=${SUDO_GID:-1000}; }
  [ "$moi" != 0 ] || { moi=1000; groupe=1000; }
  ecrire PUID "$moi"; ecrire PGID "$groupe"
  fuseau=$(cat /etc/timezone 2>/dev/null || true)
  [ -z "$fuseau" ] || ecrire TZ "$fuseau"
  dire "Fichier .env créé."
fi
chmod 600 .env
[ -z "$quoi" ] || ecrire COMPOSE_FILE "$quoi"
case "$(lire COMPOSE_FILE)" in
  *grimmory*)
    [ -n "$(lire GRIMMORY_BASE_MDP)" ] || ecrire GRIMMORY_BASE_MDP "$(hasard)"
    [ -n "$(lire GRIMMORY_BASE_MDP_ROOT)" ] || ecrire GRIMMORY_BASE_MDP_ROOT "$(hasard)" ;;
esac

case "$(lire COMPOSE_FILE)" in
  *module*)
    ici=$(hostname -I 2>/dev/null | cut -d' ' -f1 || true)
    [ -n "$(lire TOMARR_ADRESSE)" ] || [ -z "$ici" ] || ecrire TOMARR_ADRESSE "http://$ici:$(lire TOMARR_PORT)"
    [ -n "$(lire TOMARR_ADRESSE)" ] || dire "Écris l'adresse de Tomarr dans .env (TOMARR_ADRESSE), puis relance : sans elle, pas de lien dans Grimmory." ;;
esac

# Docker créerait les dossiers absents au nom de root, et Tomarr ne pourrait pas y écrire
umask 022
qui=$(lire PUID):$(lire PGID)
creer() { [ -d "$1" ] || { mkdir -p "$1"; [ "$(id -u)" != 0 ] || chown "$qui" "$1"; }; }
creer donnees; creer donnees/tomarr; creer donnees/grimmory; creer donnees/mariadb
for d in LIVRES BOOKDROP TELECHARGEMENTS; do creer "$(lire $d)"; done
livres=$(lire LIVRES)
if [ -z "$(ls -A "$livres")" ]; then  # une bibliothèque vide reçoit un dossier par genre
  for g in Livres BD Mangas Webtoons Comics "Livres audio"; do creer "$livres/$g"; done
fi

docker compose up -d --build
port=$(lire TOMARR_PORT)
dire "" "Tomarr démarre : http://localhost:${port:-7979}"
dire "Ouvre-le tout de suite et choisis ton mot de passe : la première personne qui l'ouvre en devient propriétaire."
case "$(lire COMPOSE_FILE)" in
  *grimmory*) dire "Grimmory démarre aussi, en une minute environ : http://localhost:$(lire GRIMMORY_PORT)"
              dire "La suite, pour les relier, est dans le README : « Relier Grimmory »." ;;
esac
