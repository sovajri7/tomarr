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
# Installs Tomarr, and if you like everything that goes with it, already connected. One command is enough:
#   curl -fsSL https://raw.githubusercontent.com/sovajri7/tomarr/main/installer.sh | sh
# From Tomarr's folder:
#   ./installer.sh              asks its questions, then installs; run later, it restarts everything with the same settings
#   ./installer.sh tout         Tomarr, Grimmory, qBittorrent and Prowlarr, without any question
#   ./installer.sh grimmory     Tomarr and Grimmory
#   ./installer.sh seul         Tomarr alone
#   ./installer.sh flaresolverr adds FlareSolverr, for sites protected by Cloudflare (likewise: qbittorrent, prowlarr, module)
#   ./installer.sh maj          updates everything
#   ./installer.sh sauvegarde   puts settings and accounts in a safe place, in the "sauvegardes" folder
# You can run it again without risk: it never replaces a setting or a password already chosen.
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
oui() { case "$1" in o | O | oui | y | Y | yes) return 0 ;; esac; return 1; }
# deux langues : la phrase française, puis l'anglaise
m() { if [ "${LANGUE:-fr}" = en ]; then printf '%s' "$2"; else printf '%s' "$1"; fi; }
# celle du système s'il est en français, sinon on demande une fois ; ./installer.sh s'en souvient dans .env
choisir_langue() {
  LANGUE=${TOMARR_LANGUE:-}; [ -n "$LANGUE" ] || [ ! -f .env ] || LANGUE=$(lire TOMARR_LANGUE)
  if [ -z "$LANGUE" ]; then
    case "${LC_ALL:-${LC_MESSAGES:-${LANG:-}}}" in fr*) LANGUE=fr ;; *) [ -f .env ] || case "$(demander "Français (f) / English (e)" f)" in e* | E*) LANGUE=en ;; esac ;; esac
  fi
  LANGUE=${LANGUE:-fr}; TOMARR_LANGUE=$LANGUE; export TOMARR_LANGUE
}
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
  [ "$p" = "$voulu" ] || dire "$(m "Le port $voulu est déjà pris : $1 utilisera le $p." "Port $voulu is already taken: $1 will use $p.")"
}

# les dossiers d'un Grimmory déjà installé : Tomarr doit voir les mêmes livres et le même dépôt
reprendre_grimmory() {
  depot=$(montages "$1" | sed -n 's/^\/bookdrop|//p')
  [ -n "$depot" ] || { dire "$(m "Grimmory ($1) n'a pas de dossier de dépôt « /bookdrop » : ajoute-le à son installation, sinon Tomarr ne pourra rien y ranger." "Grimmory ($1) has no “/bookdrop” folder: add it to its setup, otherwise Tomarr can't file anything there.")"; return 0; }
  ecrire BOOKDROP "$depot"
  for v in USER_ID:PUID GROUP_ID:PGID; do
    x=$(docker inspect -f '{{range .Config.Env}}{{println .}}{{end}}' "$1" | sed -n "s/^${v%%:*}=\([0-9][0-9]*\)$/\1/p"); [ -z "$x" ] || ecrire "${v##*:}" "$x"
  done
  livres=$(montages "$1" | grep -vE '^/(bookdrop|app(/.*)?|config|data|etc/.*|tmp)\|' || true)
  case "$(printf '%s\n' "$livres" | grep -c '|' || true)" in
    0) dire "$(m "Je n'ai pas trouvé les livres de Grimmory : indique leur dossier dans .env (LIVRES)." "Grimmory's books were not found: set their folder in .env (LIVRES).")" ;;
    1) ecrire LIVRES "${livres#*|}" ;;
    *) # plusieurs dossiers : chacun est monté sous le nom que lui donne Grimmory
      ecrire LIVRES ./donnees/livres
      { dire "# Écrit par installer.sh : les dossiers de livres de ton Grimmory, en lecture seule." "services:" "  tomarr:" "    volumes:"
        printf '%s\n' "$livres" | while IFS='|' read -r la source; do mkdir -p "donnees/livres$la"; printf '      - "%s:/bibliotheque%s:ro"\n' "$source" "$la"; done; } > compose.dossiers.yml ;;
  esac
  dire "$(m "Grimmory est déjà là ($1) : Tomarr reprend ses dossiers." "Grimmory is already here ($1): Tomarr uses its folders.")"
}
reprendre_qbittorrent() {
  l=$(montages "$1" | grep -vE '^/(config|etc/.*|tmp)\|' || true)
  x=$(printf '%s\n' "$l" | grep -iE '^[^|]*(down|torrent|telech|data)' | head -n 1 || true); [ -n "$x" ] || x=$(printf '%s\n' "$l" | head -n 1)
  [ -n "$x" ] || { dire "$(m "Je n'ai pas trouvé le dossier de qBittorrent : indique-le dans .env (TELECHARGEMENTS)." "qBittorrent's folder was not found: set it in .env (TELECHARGEMENTS).")"; return 0; }
  ecrire TELECHARGEMENTS "${x#*|}"; ecrire QBITTORRENT_DOSSIER "${x%%|*}"
  dire "$(m "qBittorrent est déjà là ($1) : Tomarr reprend son dossier. Il te demandera ses identifiants." "qBittorrent is already here ($1): Tomarr uses its folder. It will ask you for its login.")"
}

# ---------- mettre à jour, sauvegarder ----------
telecharger() { curl -fsSL "$DEPOT/archive/refs/heads/main.tar.gz" | tar xz --strip-components=1 -C "$1" || stop "$(m "Le téléchargement de Tomarr a échoué. Vérifie ta connexion, puis relance." "Tomarr could not be downloaded. Check your connection, then run this again.")"; }
maj() {
  [ -f .env ] || stop "$(m "Tomarr n'est pas encore installé ici : lance ./installer.sh" "Tomarr isn't installed here yet: run ./installer.sh")"
  if [ -d .git ]; then git pull --ff-only || stop "$(m "Tu as modifié des fichiers de Tomarr : range tes changements (git stash), puis relance." "You changed some of Tomarr's files: put your changes aside (git stash), then run this again.")"; else telecharger .; fi
  docker compose pull --ignore-buildable || dire "$(m "Certaines applications n'ont pas pu être mises à jour : relance plus tard." "Some applications could not be updated: try again later.")"
  ! contient "$(lire COMPOSE_FILE)" compose.module.yml || docker compose build --pull -q grimmory || dire "$(m "Le module de Grimmory n'a pas pu être refait : relance plus tard." "The Grimmory module could not be rebuilt: try again later.")"
}
sauvegarder() {
  [ -f .env ] || stop "$(m "Tomarr n'est pas encore installé ici : lance ./installer.sh" "Tomarr isn't installed here yet: run ./installer.sh")"
  umask 077; mkdir -p sauvegardes; f="sauvegardes/tomarr-$(date +%Y-%m-%d-%Hh%M).tgz"
  liste=".env"; for x in compose.dossiers.yml donnees/tomarr donnees/grimmory donnees/mariadb donnees/qbittorrent donnees/prowlarr; do [ ! -e "$x" ] || liste="$liste $x"; done
  dire "$(m "Tout s'arrête le temps de la copie…" "Everything stops during the copy…")"
  trap 'docker compose start >/dev/null 2>&1' EXIT
  docker compose stop >/dev/null 2>&1
  # shellcheck disable=SC2086
  tar czf "$f" $liste || { rm -f "$f"; stop "$(m "La copie a échoué. Relance avec sudo si certains fichiers ne t'appartiennent pas." "The copy failed. Run this again with sudo if some files are not yours.")"; }
  dire "$(m "Sauvegarde faite : $(pwd)/$f" "Backup done: $(pwd)/$f")" "$(m "Elle contient tes mots de passe : garde-la pour toi. Tes livres n'y sont pas." "It contains your passwords: keep it to yourself. Your books are not in it.")"
}

# ---------- l'installation ----------
verifier_docker() {
  if ! command -v docker >/dev/null 2>&1; then
    dire "$(m "Tomarr a besoin de Docker, qui n'est pas installé sur cette machine." "Tomarr needs Docker, which is not installed on this machine.")"
    if [ "$(id -u)" = 0 ] && [ "$(uname -s)" = Linux ] && clavier && oui "$(demander "$(m "L'installer maintenant avec le script officiel de Docker ? (o/n)" "Install it now with Docker's official script? (y/n)")" n)"; then curl -fsSL https://get.docker.com | sh; else stop "$(m "Installe-le, puis relance : https://docs.docker.com/get-docker/" "Install it, then run this again: https://docs.docker.com/get-docker/")"; fi
  fi
  docker compose version >/dev/null 2>&1 || stop "$(m "Il manque Docker Compose : https://docs.docker.com/compose/install/" "Docker Compose is missing: https://docs.docker.com/compose/install/")"
  docker info >/dev/null 2>&1 || stop "$(m "Docker ne répond pas. S'il est bien démarré, relance avec sudo." "Docker isn't responding. If it is running, try again with sudo.")"
}

principal() {
  choisir_langue
  # lancé par « curl | sh », ou hors du dossier de Tomarr : on va d'abord le chercher
  dossier=$(dirname "$0")
  if [ ! -f "$dossier/installer.sh" ] || [ ! -f "$dossier/tomarr/installation.py" ]; then
    dossier=${TOMARR_DOSSIER:-tomarr}
    if [ ! -f "$dossier/tomarr/installation.py" ]; then
      [ ! -e "$dossier" ] || [ -z "$(ls -A "$dossier")" ] || stop "$(m "Le dossier « $dossier » existe déjà et n'est pas celui de Tomarr. Place-toi ailleurs, puis relance." "The folder “$dossier” already exists and isn't Tomarr's. Go somewhere else, then run this again.")"
      dire "$(m "Téléchargement de Tomarr dans « $dossier »…" "Downloading Tomarr into “$dossier”…")"; mkdir -p "$dossier"; telecharger "$dossier"
    fi
    cd "$dossier"; if clavier; then exec sh ./installer.sh "$@" < /dev/tty; else exec sh ./installer.sh "$@"; fi
  fi
  cd "$dossier"
  case "${1:-}" in -h | --help | aide) if [ "$LANGUE" = en ]; then sed -n '13,23s/^# \{0,1\}//p' installer.sh; else sed -n '2,12s/^# \{0,1\}//p' installer.sh; fi; exit 0 ;; esac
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
      *) stop "$(m "Je ne connais pas « $a ». Au choix : tout, grimmory, seul, qbittorrent, prowlarr, flaresolverr, module, maj, sauvegarde." "“$a” is unknown. Choose from: tout (everything), grimmory, seul (Tomarr alone), qbittorrent, prowlarr, flaresolverr, module, maj (update), sauvegarde (backup).")" ;;
    esac
  done

  umask 077
  premiere=""
  if [ ! -f .env ]; then
    premiere=oui
    if [ -z "$veut" ]; then
      ! clavier || dire "" "$(m "Que veux-tu installer ?" "What do you want to install?")" "$(m "  1  Tout, déjà relié : Tomarr, Grimmory pour lire et ranger, qBittorrent et Prowlarr pour télécharger" "  1  Everything, already connected: Tomarr, Grimmory for the library, qBittorrent and Prowlarr to download")" "$(m "  2  Tomarr et Grimmory" "  2  Tomarr and Grimmory")" "$(m "  3  Tomarr seul" "  3  Tomarr alone")" "$(m "Ce qui tourne déjà sur cette machine est repris, pas réinstallé." "What already runs on this machine is reused, not installed again.")" ""
      case "$(demander "$(m "Ton choix" "Your choice")" 1)" in 1) veut=:grimmory:qbittorrent:prowlarr ;; 2) veut=:grimmory ;; 3) veut=:seul ;; *) stop "$(m "Réponds 1, 2 ou 3." "Answer 1, 2 or 3.")" ;; esac
    fi
    cp .env.example .env
    moi=$(id -u); groupe=$(id -g)
    [ "$moi" != 0 ] || { moi=${SUDO_UID:-1000}; groupe=${SUDO_GID:-1000}; }
    [ "$moi" != 0 ] || { moi=1000; groupe=1000; }
    ecrire PUID "$moi"; ecrire PGID "$groupe"; ecrire TOMARR_LANGUE "$LANGUE"
    fuseau=$(cat /etc/timezone 2>/dev/null || readlink /etc/localtime 2>/dev/null | sed -n 's/.*zoneinfo\///p' || true)
    [ -z "$fuseau" ] || ecrire TZ "$fuseau"

    # ce qui tourne déjà est repris tel quel
    g=$(trouver 'grimmory|booklore'); q=$(trouver 'qbittorrent'); i=$(trouver 'prowlarr|jackett')
    if [ -n "$g" ]; then reprendre_grimmory "$g"; veut=$(printf '%s' "$veut" | sed 's/:grimmory//g; s/:module//g'); fi
    if [ -n "$q" ]; then reprendre_qbittorrent "$q"; veut=$(printf '%s' "$veut" | sed 's/:qbittorrent//g'); fi
    if [ -n "$i" ] && contient "$veut" prowlarr; then dire "$(m "$i est déjà là : tu le relieras dans Tomarr avec sa clé API." "$i is already here: you will connect it in Tomarr with its API key.")"; veut=$(printf '%s' "$veut" | sed 's/:prowlarr//g'); fi
    if [ -z "$g" ] && clavier; then
      l=$(demander "$(m "Dans quel dossier garder tes livres ?" "Which folder should hold your books?")" "$(lire LIVRES)"); case "$l" in "~"*) l="$HOME${l#"~"}" ;; esac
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
    if [ "$LANGUE" = en ]; then set -- Books BD Manga Webtoons Comics Audiobooks; else set -- Livres BD Mangas Webtoons Comics "Livres audio"; fi
    for g in "$@"; do creer "$livres/$g"; done
  fi

  dire "" "$(m "Préparation, quelques minutes la première fois…" "Preparing, a few minutes the first time…")"
  # l'image toute prête, sinon une construction sur place, sinon celle qui est déjà là
  docker compose pull -q tomarr 2>/dev/null || docker compose build -q tomarr || docker image inspect ghcr.io/sovajri7/tomarr:latest >/dev/null 2>&1 || stop "$(m "Tomarr n'a pas pu être préparé. Vérifie ta connexion, puis relance." "Tomarr could not be prepared. Check your connection, then run this again.")"
  if a qbittorrent && [ ! -f donnees/qbittorrent/qBittorrent/qBittorrent.conf ]; then
    QBITTORRENT_MDP=$(lire QBITTORRENT_MDP) docker compose run --rm --no-deps -T -e QBITTORRENT_MDP -e TOMARR_LANGUE -v "$(pwd)/donnees/qbittorrent:/qbit" tomarr python -m tomarr.installation qbittorrent /qbit || stop "$(m "La configuration de qBittorrent n'a pas pu être écrite." "qBittorrent's settings could not be written.")"
  fi
  # une grosse image mal arrivée se reprend là où elle en était
  k=1; until docker compose up -d --remove-orphans; do k=$((k + 1)); [ $k -le 3 ] || stop "$(m "Docker n'a pas pu tout démarrer : le message ci-dessus dit pourquoi. Corrige, puis relance ./installer.sh" "Docker could not start everything: the message above says why. Fix it, then run ./installer.sh again")"; dire "$(m "Nouvel essai…" "Trying again…")"; sleep 3; done
  k=0; until [ "$(docker inspect -f '{{.State.Health.Status}}' tomarr 2>/dev/null)" = healthy ]; do k=$((k + 1)); [ $k -lt 45 ] || stop "$(m "Tomarr ne démarre pas. Son journal dit pourquoi : docker logs tomarr" "Tomarr isn't starting. Its log says why: docker logs tomarr")"; sleep 2; done

  dire "" "$(m "C'est prêt. Ouvre Tomarr : http://$hote:$(lire TOMARR_PORT)" "It's ready. Open Tomarr: http://$hote:$(lire TOMARR_PORT)")"
  [ -z "$premiere" ] || dire "$(m "Fais-le tout de suite et choisis ton mot de passe : la première personne qui l'ouvre en devient propriétaire." "Do it right away and choose your password: the first person to open it becomes its owner.")" "$(m "Il te guide ensuite pour la suite, étape par étape." "It then guides you, step by step.")"
  if a grimmory || a qbittorrent || a prowlarr; then
    dire "" "$(m "Le reste marche avec, sans que tu aies à l'ouvrir :" "The rest works with it, you don't have to open it:")"
    ! a grimmory || dire "  Grimmory     http://$hote:$(lire GRIMMORY_PORT)"
    ! a qbittorrent || dire "$(m "  qBittorrent  http://$hote:$(lire QBITTORRENT_PORT)   utilisateur admin, mot de passe dans .env (QBITTORRENT_MDP)" "  qBittorrent  http://$hote:$(lire QBITTORRENT_PORT)   user admin, password in .env (QBITTORRENT_MDP)")"
    ! a prowlarr || dire "  Prowlarr     http://$hote:$(lire PROWLARR_PORT)"
  fi
}
principal "$@"; exit
