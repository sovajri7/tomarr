#!/bin/sh
# Installe Tomarr, et si tu veux tout ce qui va avec, déjà relié. Une seule commande suffit :
#   curl -fsSL https://raw.githubusercontent.com/sovajri7/tomarr/main/installer.sh | sh
# Depuis le dossier de Tomarr :
#   ./installer.sh              pose les questions, puis installe ; relancé plus tard, il redémarre tout avec les mêmes réglages
#   ./installer.sh tout         Tomarr, Grimmory, qBittorrent et Prowlarr, sans poser de question
#   ./installer.sh grimmory     Tomarr et Grimmory
#   ./installer.sh seul         Tomarr seul
#   ./installer.sh flaresolverr ajoute FlareSolverr, pour les sites protégés par Cloudflare (de même : qbittorrent, prowlarr, module)
#   ./installer.sh maj          met tout à jour
#   ./installer.sh sauvegarde   met les réglages et les comptes à l'abri dans le dossier « sauvegardes »
# On peut le relancer sans risque : il ne remplace jamais un réglage ni un mot de passe déjà choisi.
set -eu
DEPOT=https://github.com/sovajri7/tomarr

dire() { printf '%s\n' "$@"; }
stop() { printf '\n%s\n' "$*" >&2; exit 1; }
lire() { sed -n "s/^$1=//p" .env | tail -n 1; }
ecrire() { V="$2" awk -v c="$1" 'index($0, c "=") == 1 {if (!f) print c "=" ENVIRON["V"]; f = 1; next} {print} END {if (!f) print c "=" ENVIRON["V"]}' .env > .env.neuf; cat .env.neuf > .env; rm -f .env.neuf; }
hasard() { od -An -N "$1" -tx1 /dev/urandom | tr -d ' \n'; }
clavier() { ( : < /dev/tty ) 2>/dev/null; }
# une question au clavier, même quand le script arrive par « curl | sh » ; sans clavier, la réponse habituelle
demander() { rep=""; if clavier; then printf '%s [%s] : ' "$1" "$2" > /dev/tty; read -r rep < /dev/tty || rep=""; fi; printf '%s' "${rep:-$2}"; }
contient() { case ":$1:" in *":$2:"*) return 0 ;; esac; return 1; }

# ---------- ce qui tourne déjà sur cette machine ----------
# le premier conteneur dont l'image porte ce nom, sauf ceux de Tomarr
trouver() { docker ps --format '{{.Names}} {{.Image}} {{.Label "com.docker.compose.project"}}' | awk -v m="$1" '$3 != "tomarr-maison" && tolower($2) ~ m && tolower($2) !~ /mariadb|mysql/ {print $1; exit}'; }
montages() { docker inspect -f '{{range .Mounts}}{{if eq .Type "bind"}}{{.Destination}}|{{.Source}}{{println}}{{end}}{{end}}' "$1"; }
tourne() { [ -n "$(docker compose ps -q "$1" 2>/dev/null)" ]; }
libre() { [ ! -r /proc/net/tcp ] || ! cat /proc/net/tcp /proc/net/tcp6 2>/dev/null | awk '$4 == "0A" {print $2}' | grep -q "$(printf ':%04X$' "$1")"; }
# le port voulu s'il est libre, sinon le suivant ; on ne touche pas au port d'une application déjà en marche
port() {
  tourne "$1" && return 0
  p=$(lire "$2"); p=${p:-$3}; voulu=$p
  while ! libre "$p"; do p=$((p + 1)); done
  ecrire "$2" "$p"
  [ "$p" = "$voulu" ] || dire "Le port $voulu est déjà pris : $1 utilisera le $p."
}

# les dossiers d'un Grimmory déjà installé : Tomarr doit voir les mêmes livres et le même dépôt
reprendre_grimmory() {
  depot=$(montages "$1" | sed -n 's/^\/bookdrop|//p')
  [ -n "$depot" ] || { dire "Grimmory ($1) n'a pas de dossier de dépôt « /bookdrop » : ajoute-le à son installation, sinon Tomarr ne pourra rien y ranger."; return 0; }
  ecrire BOOKDROP "$depot"
  for v in USER_ID:PUID GROUP_ID:PGID; do
    x=$(docker inspect -f '{{range .Config.Env}}{{println .}}{{end}}' "$1" | sed -n "s/^${v%%:*}=\([0-9][0-9]*\)$/\1/p"); [ -z "$x" ] || ecrire "${v##*:}" "$x"
  done
  livres=$(montages "$1" | grep -vE '^/(bookdrop|app(/.*)?|config|data|etc/.*|tmp)\|' || true)
  case "$(printf '%s\n' "$livres" | grep -c '|' || true)" in
    0) dire "Je n'ai pas trouvé les livres de Grimmory : indique leur dossier dans .env (LIVRES)." ;;
    1) ecrire LIVRES "${livres#*|}" ;;
    *) # plusieurs dossiers : chacun est monté sous le nom que lui donne Grimmory
      ecrire LIVRES ./donnees/livres
      { dire "# Écrit par installer.sh : les dossiers de livres de ton Grimmory, en lecture seule." "services:" "  tomarr:" "    volumes:"
        printf '%s\n' "$livres" | while IFS='|' read -r la source; do mkdir -p "donnees/livres$la"; printf '      - "%s:/bibliotheque%s:ro"\n' "$source" "$la"; done; } > compose.dossiers.yml ;;
  esac
  dire "Grimmory est déjà là ($1) : Tomarr reprend ses dossiers."
}
reprendre_qbittorrent() {
  l=$(montages "$1" | grep -vE '^/(config|etc/.*|tmp)\|' || true)
  x=$(printf '%s\n' "$l" | grep -iE '^[^|]*(down|torrent|telech|data)' | head -n 1 || true); [ -n "$x" ] || x=$(printf '%s\n' "$l" | head -n 1)
  [ -n "$x" ] || { dire "Je n'ai pas trouvé le dossier de qBittorrent : indique-le dans .env (TELECHARGEMENTS)."; return 0; }
  ecrire TELECHARGEMENTS "${x#*|}"; ecrire QBITTORRENT_DOSSIER "${x%%|*}"
  dire "qBittorrent est déjà là ($1) : Tomarr reprend son dossier. Il te demandera ses identifiants."
}

# ---------- mettre à jour, sauvegarder ----------
telecharger() { curl -fsSL "$DEPOT/archive/refs/heads/main.tar.gz" | tar xz --strip-components=1 -C "$1" || stop "Le téléchargement de Tomarr a échoué. Vérifie ta connexion, puis relance."; }
maj() {
  [ -f .env ] || stop "Tomarr n'est pas encore installé ici : lance ./installer.sh"
  if [ -d .git ]; then git pull --ff-only || stop "Tu as modifié des fichiers de Tomarr : range tes changements (git stash), puis relance."; else telecharger .; fi
  docker compose pull --ignore-buildable || dire "Certaines applications n'ont pas pu être mises à jour : relance plus tard."
  ! contient "$(lire COMPOSE_FILE)" compose.module.yml || docker compose build --pull -q grimmory || dire "Le module de Grimmory n'a pas pu être refait : relance plus tard."
}
sauvegarder() {
  [ -f .env ] || stop "Tomarr n'est pas encore installé ici : lance ./installer.sh"
  umask 077; mkdir -p sauvegardes; f="sauvegardes/tomarr-$(date +%Y-%m-%d-%Hh%M).tgz"
  liste=".env"; for x in compose.dossiers.yml donnees/tomarr donnees/grimmory donnees/mariadb donnees/qbittorrent donnees/prowlarr; do [ ! -e "$x" ] || liste="$liste $x"; done
  dire "Tout s'arrête le temps de la copie…"
  trap 'docker compose start >/dev/null 2>&1' EXIT
  docker compose stop >/dev/null 2>&1
  # shellcheck disable=SC2086
  tar czf "$f" $liste || { rm -f "$f"; stop "La copie a échoué. Relance avec sudo si certains fichiers ne t'appartiennent pas."; }
  dire "Sauvegarde faite : $(pwd)/$f" "Elle contient tes mots de passe : garde-la pour toi. Tes livres n'y sont pas."
}

# ---------- l'installation ----------
verifier_docker() {
  if ! command -v docker >/dev/null 2>&1; then
    dire "Tomarr a besoin de Docker, qui n'est pas installé sur cette machine."
    if [ "$(id -u)" = 0 ] && [ "$(uname -s)" = Linux ] && clavier && [ "$(demander "L'installer maintenant avec le script officiel de Docker ? (o/n)" n)" = o ]; then curl -fsSL https://get.docker.com | sh; else stop "Installe-le, puis relance : https://docs.docker.com/get-docker/"; fi
  fi
  docker compose version >/dev/null 2>&1 || stop "Il manque Docker Compose : https://docs.docker.com/compose/install/"
  docker info >/dev/null 2>&1 || stop "Docker ne répond pas. S'il est bien démarré, relance avec sudo."
}

principal() {
  # lancé par « curl | sh », ou hors du dossier de Tomarr : on va d'abord le chercher
  dossier=$(dirname "$0")
  if [ ! -f "$dossier/installer.sh" ] || [ ! -f "$dossier/tomarr/installation.py" ]; then
    dossier=${TOMARR_DOSSIER:-tomarr}
    if [ ! -f "$dossier/tomarr/installation.py" ]; then
      [ ! -e "$dossier" ] || [ -z "$(ls -A "$dossier")" ] || stop "Le dossier « $dossier » existe déjà et n'est pas celui de Tomarr. Place-toi ailleurs, puis relance."
      dire "Téléchargement de Tomarr dans « $dossier »…"; mkdir -p "$dossier"; telecharger "$dossier"
    fi
    cd "$dossier"; if clavier; then exec sh ./installer.sh "$@" < /dev/tty; else exec sh ./installer.sh "$@"; fi
  fi
  cd "$dossier"
  case "${1:-}" in -h | --help | aide) sed -n '2,12s/^# \{0,1\}//p' installer.sh; exit 0 ;; esac
  verifier_docker

  veut=""
  for a in "$@"; do
    case "$a" in
      maj) maj ;;
      sauvegarde) sauvegarder; exit 0 ;;
      tout) veut="$veut:grimmory:qbittorrent:prowlarr" ;;
      seul) veut="$veut:seul" ;;
      module) veut="$veut:grimmory:module" ;;
      grimmory | qbittorrent | prowlarr | flaresolverr) veut="$veut:$a" ;;
      *) stop "Je ne connais pas « $a ». Au choix : tout, grimmory, seul, qbittorrent, prowlarr, flaresolverr, module, maj, sauvegarde." ;;
    esac
  done

  umask 077
  premiere=""
  if [ ! -f .env ]; then
    premiere=oui
    if [ -z "$veut" ]; then
      ! clavier || dire "" "Que veux-tu installer ?" "  1  Tout, déjà relié : Tomarr, Grimmory pour lire et ranger, qBittorrent et Prowlarr pour télécharger" "  2  Tomarr et Grimmory" "  3  Tomarr seul" "Ce qui tourne déjà sur cette machine est repris, pas réinstallé." ""
      case "$(demander "Ton choix" 1)" in 1) veut=:grimmory:qbittorrent:prowlarr ;; 2) veut=:grimmory ;; 3) veut=:seul ;; *) stop "Réponds 1, 2 ou 3." ;; esac
    fi
    cp .env.example .env
    moi=$(id -u); groupe=$(id -g)
    [ "$moi" != 0 ] || { moi=${SUDO_UID:-1000}; groupe=${SUDO_GID:-1000}; }
    [ "$moi" != 0 ] || { moi=1000; groupe=1000; }
    ecrire PUID "$moi"; ecrire PGID "$groupe"
    fuseau=$(cat /etc/timezone 2>/dev/null || readlink /etc/localtime 2>/dev/null | sed -n 's/.*zoneinfo\///p' || true)
    [ -z "$fuseau" ] || ecrire TZ "$fuseau"

    # ce qui tourne déjà est repris tel quel
    g=$(trouver 'grimmory|booklore'); q=$(trouver 'qbittorrent'); i=$(trouver 'prowlarr|jackett')
    if [ -n "$g" ]; then reprendre_grimmory "$g"; veut=$(printf '%s' "$veut" | sed 's/:grimmory//g; s/:module//g'); fi
    if [ -n "$q" ]; then reprendre_qbittorrent "$q"; veut=$(printf '%s' "$veut" | sed 's/:qbittorrent//g'); fi
    if [ -n "$i" ] && contient "$veut" prowlarr; then dire "$i est déjà là : tu le relieras dans Tomarr avec sa clé API."; veut=$(printf '%s' "$veut" | sed 's/:prowlarr//g'); fi
    if [ -z "$g" ] && clavier; then
      l=$(demander "Dans quel dossier garder tes livres ?" "$(lire LIVRES)"); case "$l" in "~"*) l="$HOME${l#"~"}" ;; esac
      case "$l" in /* | ./*) ;; *) l="./$l" ;; esac; ecrire LIVRES "$l"
    fi
  fi
  chmod 600 .env

  # un fichier par application, et tout ce qui était déjà choisi reste
  avant=$(lire COMPOSE_FILE); quoi=compose.yml
  for x in grimmory qbittorrent prowlarr flaresolverr module dossiers; do
    if contient "$veut" "$x" || contient "$avant" "compose.$x.yml" || { [ "$x" = dossiers ] && [ -f compose.dossiers.yml ]; }; then quoi="$quoi:compose.$x.yml"; fi
  done
  ecrire COMPOSE_FILE "$quoi"
  a() { contient "$quoi" "compose.$1.yml"; }
  secret() { [ -n "$(lire "$1")" ] || ecrire "$1" "$(hasard "$2")"; }
  if a grimmory; then secret GRIMMORY_BASE_MDP 24; secret GRIMMORY_BASE_MDP_ROOT 24; fi
  if a qbittorrent; then secret QBITTORRENT_MDP 12; fi
  if a prowlarr; then secret PROWLARR_CLE 16; fi

  port tomarr TOMARR_PORT 7979
  if a grimmory; then port grimmory GRIMMORY_PORT 6060; fi
  if a qbittorrent; then port qbittorrent QBITTORRENT_PORT 8080; port qbittorrent QBITTORRENT_ENTRANT 6881; fi
  if a prowlarr; then port prowlarr PROWLARR_PORT 9696; fi

  hote=$(hostname -I 2>/dev/null | cut -d' ' -f1 || true); [ -n "$hote" ] || hote=$(ipconfig getifaddr en0 2>/dev/null || true); hote=${hote:-localhost}
  if a module && [ -z "$(lire TOMARR_ADRESSE)" ]; then ecrire TOMARR_ADRESSE "http://$hote:$(lire TOMARR_PORT)"; fi

  # Docker créerait les dossiers absents au nom de root, et Tomarr ne pourrait pas y écrire
  umask 022
  qui=$(lire PUID):$(lire PGID)
  creer() { [ -d "$1" ] || { mkdir -p "$1"; [ "$(id -u)" != 0 ] || chown "$qui" "$1"; }; }
  creer donnees; for x in tomarr grimmory mariadb qbittorrent prowlarr; do creer "donnees/$x"; done
  for d in LIVRES BOOKDROP TELECHARGEMENTS; do creer "$(lire $d)"; done
  livres=$(lire LIVRES)
  if [ -z "$(ls -A "$livres")" ]; then  # une bibliothèque vide reçoit un dossier par genre
    for g in Livres BD Mangas Webtoons Comics "Livres audio"; do creer "$livres/$g"; done
  fi

  dire "" "Préparation, quelques minutes la première fois…"
  # l'image toute prête, sinon une construction sur place, sinon celle qui est déjà là
  docker compose pull -q tomarr 2>/dev/null || docker compose build -q tomarr || docker image inspect ghcr.io/sovajri7/tomarr:latest >/dev/null 2>&1 || stop "Tomarr n'a pas pu être préparé. Vérifie ta connexion, puis relance."
  if a qbittorrent && [ ! -f donnees/qbittorrent/qBittorrent/qBittorrent.conf ]; then
    QBITTORRENT_MDP=$(lire QBITTORRENT_MDP) docker compose run --rm --no-deps -T -e QBITTORRENT_MDP -v "$(pwd)/donnees/qbittorrent:/qbit" tomarr python -m tomarr.installation qbittorrent /qbit || stop "La configuration de qBittorrent n'a pas pu être écrite."
  fi
  # une grosse image mal arrivée se reprend là où elle en était
  k=1; until docker compose up -d --remove-orphans; do k=$((k + 1)); [ $k -le 3 ] || stop "Docker n'a pas pu tout démarrer : le message ci-dessus dit pourquoi. Corrige, puis relance ./installer.sh"; dire "Nouvel essai…"; sleep 3; done
  k=0; until [ "$(docker inspect -f '{{.State.Health.Status}}' tomarr 2>/dev/null)" = healthy ]; do k=$((k + 1)); [ $k -lt 45 ] || stop "Tomarr ne démarre pas. Son journal dit pourquoi : docker logs tomarr"; sleep 2; done

  dire "" "C'est prêt. Ouvre Tomarr : http://$hote:$(lire TOMARR_PORT)"
  [ -z "$premiere" ] || dire "Fais-le tout de suite et choisis ton mot de passe : la première personne qui l'ouvre en devient propriétaire." "Il te guide ensuite pour la suite, étape par étape."
  if a grimmory || a qbittorrent || a prowlarr; then
    dire "" "Le reste marche avec, sans que tu aies à l'ouvrir :"
    ! a grimmory || dire "  Grimmory     http://$hote:$(lire GRIMMORY_PORT)"
    ! a qbittorrent || dire "  qBittorrent  http://$hote:$(lire QBITTORRENT_PORT)   utilisateur admin, mot de passe dans .env (QBITTORRENT_MDP)"
    ! a prowlarr || dire "  Prowlarr     http://$hote:$(lire PROWLARR_PORT)"
  fi
}
principal "$@"; exit
