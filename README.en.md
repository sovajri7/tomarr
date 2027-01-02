<p align="center"><img src="images/logo/banniere.svg" alt="Tomarr"></p>

> **Thank you, Anna's Archive.**
>
> For the broke student, for the girl who has no library, for the books nobody prints anymore and that you kept anyway. You asked for nothing and you gave everything.
>
> Meta, Anthropic and OpenAI gorged on the books you shared to feed their machines and spit out prompts fried on AI dust. They're worth billions and people call them geniuses. Spotify started out on pirated MP3s and they came after you for 322 million. You shared. They gunned you down. Shame on them.
>
> The books are still here, we take care of them. Rest in peace, Anna.

<p align="center">Manager for books, comics, manga, webtoons and audiobooks: search, download, file and read.<br>The equivalent of Sonarr and Radarr for everything you read.</p>
<p align="center">
<a href="https://github.com/sovajri7/tomarr/actions/workflows/image.yml"><img src="https://img.shields.io/github/actions/workflow/status/sovajri7/tomarr/image.yml?style=flat-square&labelColor=232a40&label=image" alt="Build status"></a>
<a href="https://github.com/sovajri7/tomarr/pkgs/container/tomarr"><img src="https://img.shields.io/badge/docker-ghcr.io%2Fsovajri7%2Ftomarr-4fb4f5?style=flat-square&labelColor=232a40" alt="Docker image: ghcr.io/sovajri7/tomarr"></a>
<img src="https://img.shields.io/badge/platforms-amd64%20%7C%20arm64-ab97f5?style=flat-square&labelColor=232a40" alt="Platforms: amd64 and arm64">
<a href="LICENSE"><img src="https://img.shields.io/badge/license-AGPL--3.0-f486ba?style=flat-square&labelColor=232a40" alt="License: AGPL-3.0"></a>
</p>
<p align="center"><a href="README.md">Français</a> | <b>English</b></p>

![Home](images/en/accueil.jpg)

<p align="center"><a href="#installation">Installation</a> | <a href="#configuration">Configuration</a> | <a href="#usage">Usage</a> | <a href="#updating">Updating</a> | <a href="#reverse-proxy">Reverse proxy</a> | <a href="#troubleshooting">Troubleshooting</a></p>

## Features

* **Search** by title, series, author, ISBN, EAN or link. Metadata: Apple Books, AniList, Audible, BnF, MangaDex, Open Library. Books missing from the catalogues can be added by hand.
* **Discovery** by category and genre: bestsellers, new releases, top rated, literary prizes.
* **Download** by torrent (qBittorrent with Prowlarr, Jackett or Torznab), OPDS catalogue, RSS feed or website.
* **Release selection** by language, format, quality, size, seeds, keywords and the points given to each source. Optional upgrade to a better release.
* **Manual search**: releases available on every source, contents of each pack, choice of the volumes to download.
* **Monitoring** of series and authors, release calendar.
* **Suggestions** based on what each user reads, rates and likes, audiobooks included.
* **File checks** before import: wrong volume, damaged page, duplicate. Side-by-side comparison when in doubt.
* **Import** into [Grimmory](https://github.com/grimmory-tools/grimmory), with metadata and cover.
* **Reading** in the browser, on desktop and mobile, offline included. Position synced between devices.
* **E-readers**: Kindle, Kobo, PocketBook, Vivlio, Tolino, Boox. OPDS catalogue for other applications.
* **Accounts**: three roles, invitations, requests with approval, limit per user.
* **Reading lists**: private or shared with the server.
* **Community**: profiles, what is read on the server, ratings and charts. Each user chooses whether to appear.
* **Log**: errors, slow pages, searches, downloads and the answers of each site.
* **Interface** in English and French.

## Requirements

| Item | Minimum |
| --- | --- |
| Docker | [Docker Engine](https://docs.docker.com/engine/install/) with Docker Compose v2 |
| CPU | amd64 or arm64 |
| Memory | 2 GB |
| Disk | 4 GB, books not included |

| Application | Role | Required |
| --- | --- | --- |
| [Grimmory](https://github.com/grimmory-tools/grimmory) | Library | Yes |
| [qBittorrent](https://www.qbittorrent.org) | Torrent client | For torrents |
| [Prowlarr](https://github.com/Prowlarr/Prowlarr) or [Jackett](https://github.com/Jackett/Jackett) | Indexers | For torrents |
| [FlareSolverr](https://github.com/FlareSolverr/FlareSolverr) | Access to sites protected by Cloudflare | No |

The [install script](#install-script) installs the missing ones.

## Installation

| Situation | Method |
| --- | --- |
| Grimmory and qBittorrent already installed | [Docker Compose](#docker-compose-recommended) or [Docker CLI](#docker-cli) |
| Nothing installed | [Install script](#install-script) |
| Portainer, Dockge, CasaOS, NAS | [`portainer.yml`](#portainer-dockge-casaos-nas) |

### Docker Compose (recommended)

```yaml
services:
  tomarr:
    image: ghcr.io/sovajri7/tomarr:latest
    container_name: tomarr
    user: "1000:1000"
    environment:
      - TZ=Europe/London
    volumes:
      - /path/to/tomarr:/config
      - /path/to/books:/bibliotheque:ro
      - /path/to/bookdrop:/bookdrop
      - /path/to/downloads:/telechargements:ro
    ports:
      - 7979:7979
    restart: unless-stopped
```

Create the configuration folder, then start:

```bash
mkdir -p /path/to/tomarr && sudo chown 1000:1000 /path/to/tomarr
```

```bash
docker compose up -d
```

### Docker CLI

```bash
mkdir -p /path/to/tomarr && sudo chown 1000:1000 /path/to/tomarr
```

```bash
docker run -d \
  --name=tomarr \
  --user=1000:1000 \
  -e TZ=Europe/London \
  -p 7979:7979 \
  -v /path/to/tomarr:/config \
  -v /path/to/books:/bibliotheque:ro \
  -v /path/to/bookdrop:/bookdrop \
  -v /path/to/downloads:/telechargements:ro \
  --restart unless-stopped \
  ghcr.io/sovajri7/tomarr:latest
```

### Parameters

| Parameter | Function |
| --- | --- |
| `-p 7979:7979` | Web interface |
| `--user=1000:1000` | UID and GID that own the folders (`id` command), the same as for Grimmory |
| `-e TZ=Europe/London` | Time zone |
| `-v /config` | Database, settings and accounts |
| `-v /bibliotheque` | Grimmory's books folder, read-only |
| `-v /bookdrop` | Grimmory's BookDrop folder, where Tomarr places the files to import |
| `-v /telechargements` | qBittorrent's download folder, read-only |

Optional variables. They fill a setting that is still empty and never replace an existing one.

| Variable | Function |
| --- | --- |
| `TOMARR_GRIMMORY` | Grimmory URL, for example `http://192.168.1.10:6060` |
| `TOMARR_QBITTORRENT` | qBittorrent URL |
| `TOMARR_QBITTORRENT_NOM` | qBittorrent user, `admin` by default |
| `TOMARR_QBITTORRENT_MDP` | qBittorrent password |
| `TOMARR_QBITTORRENT_DOSSIER` | Download folder as seen by qBittorrent, for example `/downloads` |
| `TOMARR_PROWLARR` | Prowlarr URL |
| `TOMARR_PROWLARR_CLE` | Prowlarr API key |
| `TOMARR_FLARESOLVERR` | FlareSolverr URL |

### Shared folders

Tomarr, Grimmory and qBittorrent must mount the same folders of the host.

| Host folder | Tomarr | Grimmory | qBittorrent |
| --- | --- | --- | --- |
| `/path/to/books` | `/bibliotheque` | `/books` | |
| `/path/to/bookdrop` | `/bookdrop` | `/bookdrop` | |
| `/path/to/downloads` | `/telechargements` | | `/telechargements` |

* If qBittorrent uses another name, such as `/downloads`, set it with `TOMARR_QBITTORRENT_DOSSIER` or in **Settings > Connections**.
* If the libraries are in several folders, mount each one under the name it has in Grimmory: `/disk2/Manga:/bibliotheque/Manga:ro`.

### Install script

Installs Tomarr, Grimmory, qBittorrent and Prowlarr, already connected to each other:

```bash
curl -fsSL https://raw.githubusercontent.com/sovajri7/tomarr/main/installer.sh | TOMARR_LANGUE=en sh
```

The script asks which applications to install and where to keep the books. It creates a `tomarr` folder, picks free ports and generates the passwords in `.env`. Grimmory, qBittorrent, Prowlarr and Jackett are reused if they already run on the machine.

Without questions, with an option:

```bash
curl -fsSL https://raw.githubusercontent.com/sovajri7/tomarr/main/installer.sh | TOMARR_LANGUE=en sh -s -- tout
```

| Option | Applications |
| --- | --- |
| `tout` | Tomarr, Grimmory, qBittorrent, Prowlarr |
| `grimmory` | Tomarr, Grimmory |
| `seul` | Tomarr |

To add an application later, from the `tomarr` folder:

| Command | Adds |
| --- | --- |
| `./installer.sh grimmory` | Grimmory |
| `./installer.sh qbittorrent` | qBittorrent |
| `./installer.sh prowlarr` | Prowlarr |
| `./installer.sh flaresolverr` | FlareSolverr |
| `./installer.sh module` | The [Grimmory module](grimmory/README.md): link to Tomarr, faster opening of CBZ and CBR files |

<details>
<summary>The <code>.env</code> file and installation without the script</summary>

```bash
git clone https://github.com/sovajri7/tomarr.git && cd tomarr && cp .env.example .env
```

| Variable | Function |
| --- | --- |
| `COMPOSE_FILE` | Files to start, separated by `:`. Example: `compose.yml:compose.grimmory.yml` |
| `PUID`, `PGID` | UID and GID that own the folders |
| `TZ` | Time zone |
| `LIVRES` | Books folder |
| `BOOKDROP` | Grimmory's BookDrop folder |
| `TELECHARGEMENTS` | qBittorrent's download folder |
| `QBITTORRENT_DOSSIER` | Name of that folder in an existing qBittorrent |
| `TOMARR_PORT`, `GRIMMORY_PORT`, `QBITTORRENT_PORT`, `QBITTORRENT_ENTRANT`, `PROWLARR_PORT` | Ports |
| `GRIMMORY_BASE_MDP`, `GRIMMORY_BASE_MDP_ROOT` | Passwords of Grimmory's database, to be chosen |
| `QBITTORRENT_MDP`, `PROWLARR_CLE` | Generated by `./installer.sh` |
| `TOMARR_ADRESSE` | Tomarr URL, for the Grimmory module |

```bash
docker compose up -d
```

</details>

### Portainer, Dockge, CasaOS, NAS

1. Paste [`portainer.yml`](portainer.yml) into a new stack. It contains Tomarr and Grimmory.
2. Replace `/chemin` and the two passwords.
3. Start the stack.

### Windows and macOS

Install [Docker Desktop](https://docs.docker.com/get-docker/), then run the install script in Terminal (macOS) or in Ubuntu under [WSL](https://learn.microsoft.com/en-us/windows/wsl/install) (Windows).

## First start

1. Open `http://<IP address>:7979`.
2. Create the administrator account.
3. Follow the setup assistant.

> [!IMPORTANT]
> The first account created is the administrator. Create it before exposing Tomarr to the Internet. From a public address, a code is required: it is printed in `docker logs tomarr`.

![Setup assistant](images/en/premiers-pas.jpg)

| Step | To fill in |
| --- | --- |
| Library | Grimmory administrator account, new or existing |
| Downloads | qBittorrent URL and credentials |
| Sources | Indexers, sites and catalogues |
| Preferences | Starting profile and language |

The assistant remains available in **Settings > Connections > First steps**.

## Configuration

Settings are saved on every change. Server settings are restricted to administrators.

![Settings](images/en/reglages.jpg)

### Connections

| Setting | Value |
| --- | --- |
| Grimmory | URL and administrator account |
| qBittorrent | URL, credentials, download folder mapping |
| Emails | SMTP server, for Kindle and forgotten passwords. Gmail requires an [app password](https://myaccount.google.com/apppasswords) |
| FlareSolverr | URL, for sites protected by Cloudflare |
| Tomarr address | Public URL, used in invitations and links |

Between containers, use the IP address of the host or the service name, not `localhost`.

### Sources

| Type | Value |
| --- | --- |
| Prowlarr, Jackett | URL and API key |
| Torznab | Indexer URL |
| OPDS catalogue | Catalogue URL |
| Feed | RSS feed URL |
| Site | Site URL. If the search is not detected, URL of a results page with the searched word replaced by `{recherche}` |

MangaDex, WEBTOON and eleven free libraries are preconfigured. Each source can be paused.

Each source has a number of points, 0 by default. Between two suitable releases, the one from the source with the most points is downloaded, even with fewer seeds. A negative number places the source last. Title, language, preferred format and minimum seeds take precedence.

### Download profile

Section **What Tomarr takes**. Settings apply to every category or to a single one.

| Profile | Effect |
| --- | --- |
| Balanced | Best compromise between quality and size |
| High quality | Finest scans, even large ones |
| Light | Smallest files |
| I choose | Manual approval of each release |

| Setting | Effect |
| --- | --- |
| Language | Requested language and fallback language. Six languages |
| Quality | Light, normal or high, for illustrated books |
| Size of a volume | Minimum and maximum size |
| Minimum seeds | Ignores torrents shared by fewer people |
| For a series | Complete batches, or volume by volume |
| Formats | Order of preference |
| Words | Words required, preferred, avoided or banned in a release name |

**Try your rules** shows the result for a title without downloading anything.

### Automatic search

| Setting | Default |
| --- | --- |
| New search for a book that was not found | Every day, then every week after a month |
| Search for new volumes of a followed series | Every 2 days |
| Search for new books by a followed author | Every week |
| Replacement of a torrent without seeds | After 24 hours |
| Pause of a failing source | 3 hours |
| Replacement of a book by a better release | After approval. Based on language, format or a preferred word |

### Other settings

| Section | Content |
| --- | --- |
| My account | Name, photo, email address, password, connected devices, interface language |
| Appearance | Background, colour, cover size |
| Home and menu | Opening page, home sections, menu entries and order, custom links |
| Content | Categories read, adult content, search language, dismissed titles |
| Reading | Typeface, size, background, page layout, reading direction |
| E-readers | E-readers and OPDS applications |
| Library | Automatic import, reduction of oversized files, covers, file checks, folder of each category, metadata sources |
| People | Accounts, roles, invitations, sign-ups, limits |
| Log | Errors, slow pages, searches, requests, downloads and sites. Filter, details of each line, file download |

## Usage

![Library](images/en/bibliotheque.jpg)

### Search

The search bar accepts a title, a series, an author, an ISBN, an EAN, the address of a page or torrent, and a magnet link. In **Library**, it searches the books on the server. Everywhere else, the catalogues.

A book missing from the catalogues is added below the results: **Add it by hand**, with its title, author, category and ISBN. It can then be requested like any other.

### Discovery

**Discover** sorts books by category, then by genre: bestsellers, new releases, top rated, literary prizes. The home page shows the same choices above each row. Its content and order are set in **Settings > Home and menu**.

### Requests

![Book page](images/en/fiche.jpg)

1. Open a book page and press **Request**.
2. For a series, select the volumes: all, some, or future ones too.
3. Follow the progress in **Requests**.

![Requests](images/en/demandes.jpg)

| Tab | Contents |
| --- | --- |
| To decide | Pending questions: other language, other edition, audio version, similar title, doubtful file |
| On the way | Downloads in progress |
| Searching | Requests without an available release, with the date of the next attempt |
| Arrived | Latest imported books |
| Followed | Followed series and authors |

Readers see their own requests. Moderators and admins see every request, who made it, and can filter by user.

* A request without result is retried automatically.
* Volumes missing from the catalogues are deduced from the series and searched for.
* Another edition or language is offered when the requested one does not exist. A refusal is final, even when the same file comes back under another name.
* A release without enough seeds is mentioned on the request. **More** allows taking it anyway.
* A doubtful file is not imported. **Compare** shows it next to the existing book: cover, pages, length, beginning of the text.
* Wrong file: **More > Manage this book > This is the wrong book**. The file is deleted and the search starts again.

![Comparison of two files](images/en/comparer.jpg)

### Manual search

**Requests > Manual search**. Restricted to moderators and admins.

![Manual search](images/en/recherche.jpg)

* Results from every source are grouped by work. Filter by language and category, sort by relevance, seeds, date or size.
* With a number, for example `Les Misérables T3`, releases containing that volume are listed first.
* **Choose** shows the contents of a pack. The requested volume is ticked, books already in the library are marked.
* Each file is imported as the series and volume it contains, not as the volume searched for. A pack covering several series is listed series by series.

![Contents of a pack](images/en/contenu.jpg)

### Adding files

**Library > Add a book file**. Accepted formats: epub, pdf, mobi, azw3, cbz, cbr, zip, rar, 7z, m4b, mp3.

### Reading

<p align="center"><img src="images/en/telephone.webp" width="720" alt="Home, book page and reader on a phone"></p>

| Action | Result |
| --- | --- |
| **Read** | Opens the book at the last page read |
| **Download** | Keeps the book in the application, for offline reading |
| **Save the file** | Downloads the original file |

Manga opens from right to left. The direction is changed in the reader settings.

Audiobooks open in a player with chapters, speed and a sleep timer. Playback continues while browsing the app.

### Mobile application

Requires an `https` address ([Reverse proxy](#reverse-proxy)).

| System | Installation |
| --- | --- |
| iOS, iPadOS | Safari > **Share** > **Add to Home Screen** |
| Android | Chrome > menu > **Add to Home screen** |

### E-readers and OPDS

Configuration in **Settings > E-readers**.

| Device | Transfer |
| --- | --- |
| Kindle | Email |
| Kobo | Sync or browser |
| PocketBook, Vivlio, Tolino, Boox | Browser, at the `/liseuse` address |
| KOReader, Moon+ Reader, Librera, Panels | OPDS |

OPDS catalogue: `http://<IP address>:7979/opds`, with the name and password of the Tomarr account.

### Accounts

**Settings > People > Invite** creates a link valid for 7 days, for a single person.

| Role | Rights |
| --- | --- |
| Reader | Read and request |
| Moderator | Read, request, approve requests, search manually, edit metadata |
| Admin | All |

Sign-up without invitation and the number of requests per user are set in the same place.

### Reading lists

**My lists** contains **To read**, **Liked** and personal lists.

* **New list** creates a list. Books are added from their page or from the list, and can be reordered.
* A list is private by default. Once shared, it appears in **Community** and on the profile of its owner.

### Community

Shows what is being read, the most read and the top rated books of the server, the readers and the shared lists.

![Community](images/en/communaute.jpg)

Each user has a profile: a few words, five favourite titles, current reading, favourites, ratings and lists.

![Profile](images/en/profil.jpg)

* Each user chooses on first login whether their profile is public. This can be changed in **Profile**, which also shows what others can see.
* Private reading is never named. It counts in the totals from two people on.
* Private ratings are not used. Adult titles are never shown.

## Updating

Docker Compose:

```bash
docker compose pull && docker compose up -d
```

Docker CLI, then run the original `docker run` command again:

```bash
docker pull ghcr.io/sovajri7/tomarr:latest && docker rm -f tomarr
```

Install script, from the `tomarr` folder:

```bash
./installer.sh maj
```

## Backup and restore

With Docker Compose or Docker CLI: stop the container and copy the folder mounted on `/config`.

With the install script:

```bash
./installer.sh sauvegarde
```

The archive is created in `sauvegardes`. It contains the settings, accounts and passwords of every application, without the books.

Restore on a new machine:

```bash
git clone https://github.com/sovajri7/tomarr.git && cd tomarr
```

```bash
sudo tar xzpf /path/to/backup.tgz && sudo ./installer.sh
```

## Uninstalling

From the folder of the compose file:

```bash
docker compose down
```

Mounted folders stay in place, books included. With the script, the settings and, by default, the books are in `tomarr/donnees`.

## Reverse proxy

Caddy:

```
tomarr.example.com {
    reverse_proxy 192.168.1.10:7979
}
```

Nginx:

```nginx
server {
    listen 443 ssl;
    server_name tomarr.example.com;
    ssl_certificate     /path/to/fullchain.pem;
    ssl_certificate_key /path/to/privkey.pem;
    client_max_body_size 0;

    location / {
        proxy_pass http://192.168.1.10:7979;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

Traefik, Nginx Proxy Manager and Cloudflare tunnels also work. Then enter the public URL in **Settings > Connections > Tomarr address**.

Do not expose qBittorrent or Prowlarr.

## Troubleshooting

**Settings > Log** shows errors, slow pages and the answers of each site. If the interface does not open:

```bash
docker logs --tail 50 tomarr
```

The log is in French.

| Symptom | Solution |
| --- | --- |
| "Tomarr ne peut pas écrire dans son dossier" (Tomarr cannot write to its folder) | `sudo chown -R 1000:1000 /path/to/tomarr`, with the UID and GID of the container |
| "Connected, but Tomarr can't see …" (qBittorrent) | Fix the download folder mapping in **Connections** |
| "Tomarr can't find this book's file" | Mount on `/bibliotheque` the same folder as Grimmory |
| A book stays "to file" for more than 12 minutes | Check that `/bookdrop` is the same folder in Tomarr and Grimmory, and that a library exists for the category |
| An OPDS application refuses to connect | Check that the address ends with `/opds` and use the Tomarr account |
| A source asks for a Cloudflare check | Install FlareSolverr: `./installer.sh flaresolverr` |
| A code is required to create the first account | `docker logs tomarr` prints it. It is not required from the local network |
| Forgotten password | **Forgot your password?** link on the login page |
| Lost administrator password | `docker exec tomarr python -m tomarr.secours` prints a link valid for one hour |
| Password of the qBittorrent installed by the script | User `admin`, password in `.env`, line `QBITTORRENT_MDP` |
| A page or a search is slow | **Settings > Log > Slow**: the line gives the duration and the site involved |
| Port already in use | Change the left part of `7979:7979`, or run `./installer.sh` again |

## Support

[Open an issue](https://github.com/sovajri7/tomarr/issues) with the log (**Settings > Log > Download**) and the version number, shown at the bottom of the settings menu. Keys and passwords are masked. Read the file before publishing it.

## Development

Python 3.13, FastAPI, SQLite. JavaScript interface, no build step.

```bash
docker compose up -d --build
```

| Folder | Content |
| --- | --- |
| `tomarr/` | Server |
| `tomarr/static/` | Interface in French, English translation in `en.json` |
| `grimmory/` | Optional module for Grimmory |
| `images/logo/` | Logo and banners |

The container runs unprivileged and cannot modify the library. Account passwords are hashed.

## License

[AGPL-3.0](LICENSE). Copyright (C) 2026 sovajri7. No warranty.

`grimmory/` contains code derived from [Grimmory](https://github.com/grimmory-tools/grimmory), under the same license. Bricolage Grotesque typeface under the [OFL license](tomarr/static/OFL.txt).

Tomarr provides no content. The user is responsible for the sources they add and the files they download.
