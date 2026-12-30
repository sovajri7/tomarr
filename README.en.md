<p align="center"><img src="tomarr/static/icone.svg" width="112" alt=""></p>
<h1 align="center">Tomarr</h1>

> **Thank you, Anna's Archive.**
>
> For the broke student, for the girl who has no library, for the books nobody prints anymore and that you kept anyway. You asked for nothing and you gave everything.
>
> Meta, Anthropic and OpenAI gorged on the books you shared to feed their machines and spit out prompts fried on AI dust. They're worth billions and people call them geniuses. Spotify started out on pirated MP3s and they came after you for 322 million. You shared. They gunned you down. Shame on them.
>
> The books are still here, we take care of them. Rest in peace, Anna.

<p align="center">Finds, downloads, files and opens your books, comics, manga, webtoons and audiobooks.<br>Like Sonarr and Radarr, for everything you read.</p>
<p align="center"><a href="README.md">Français</a> | <b>English</b></p>

![Tomarr's home page](images/en/accueil.jpg)

You look up a title and request it. Tomarr finds it in your sources, takes the right version, prepares it and files it in [Grimmory](https://github.com/grimmory-tools/grimmory) with its cover and details. All that's left is to read it, on your computer, your phone or your e-reader.

The interface comes in English and French. Tomarr runs at home, in Docker.

## Install with one command

You need a machine with [Docker](https://docs.docker.com/get-docker/): a Linux server, a mini PC, a NAS. The full setup takes about 4 GB of disk and 2 GB of memory, not counting your books. In a terminal:

```bash
curl -fsSL https://raw.githubusercontent.com/sovajri7/tomarr/main/installer.sh | sh
```

Answer `e` to continue in English. The installer then asks what you want and where to keep your books:

| Choice | What gets installed | Who it's for |
| --- | --- | --- |
| **1** (recommended) | Tomarr, Grimmory, qBittorrent and Prowlarr, already connected to each other | you are starting from scratch |
| **2** | Tomarr and Grimmory | you don't want torrents, or qBittorrent is on another machine |
| **3** | Tomarr alone | you want to connect everything yourself |

It does the rest: it creates the folders, picks random passwords, avoids ports already in use, and reuses Grimmory or qBittorrent if they already run on this machine. At the end it shows the address to open, for example `http://192.168.1.10:7979`.

> [!IMPORTANT]
> Open that address right away and choose your password: the first person to open Tomarr becomes its owner.

## First steps

On first start, Tomarr walks you through four steps. A ticked step is already done, there is nothing to change.

1. **Your library.** Choose a name and a password for Grimmory, then press "Set everything up". Tomarr creates the account and one library per category, and connects to it.
2. **Downloads.** Already ticked with the full setup. Otherwise, give the address and login of your qBittorrent.
3. **Your sources.** Tomarr already searches a dozen sites without any setup. Add yours here.
4. **What you prefer.** A ready-made preset and a language. Nothing is mandatory.

You can stop halfway and come back through **Settings > Connections > First steps**.

## Contents

* [What Tomarr can do](#what-tomarr-can-do)
* [Other ways to install](#other-ways-to-install): Portainer and NAS, Windows and Mac, with your own applications, by hand
* [Using it](#using-it): what to read, searching, reading, downloading, e-readers, inviting
* [All the settings](#all-the-settings)
* [Update, back up, move](#update-back-up-move)
* [Open it from outside](#open-it-from-outside)
* [If something goes wrong](#if-something-goes-wrong)
* [How it's made](#how-its-made)
* [Licence](#licence)

## What Tomarr can do

| | |
| --- | --- |
| **Find what to read** | Suggestions based on what you read, finish, rate and like, in your library and beyond. They change on every visit, and one button brings new ones. |
| **Discover** | Shelves by genre, trends, literary prizes and a release calendar. |
| **A home page of your own** | Everyone picks their sections, puts them in order and adds more. |
| **Request** | One volume, a whole series, or the next one as soon as it's out. Tomarr keeps looking until it finds it, and offers another edition or the audiobook when there is nothing else. |
| **Search** | By title, series, author or ISBN, in your library and in the catalogues. |
| **Pick the right version** | Language, format, quality, size, words to prefer or forbid. One rule for everything, and another per category if you like. |
| **Check** | Every file is opened before it is filed. A one-page volume, another book under a false name or a text in the wrong language is set aside, and the search goes on. |
| **File** | The book reaches Grimmory with its details, cover and volume number. Oversized volumes are made lighter. |
| **Read** | Comics, manga, webtoons, novels, PDFs and audiobooks, in the browser. Your page follows you from one device to the next. |
| **Download** | Your books stay in Tomarr, on your phone or computer, for the train or the plane. |
| **E-readers** | Kindle, Kobo, PocketBook, and any application that reads an OPDS catalogue. |
| **Add files** | Drop your own files on the page: they are recognised, completed and filed like the others. |
| **Share** | One invitation link, and everyone has their account, their reading and their rights. |

![The library](images/en/bibliotheque.jpg)

![A book's page](images/en/fiche.jpg)

## Other ways to install

### Portainer, Dockge, CasaOS or a NAS

Copy the contents of [`portainer.yml`](portainer.yml) into a new stack. It holds Tomarr, Grimmory and its database. Replace `/chemin` with your folder and both example passwords, as explained at the top of the file, then start it.

### Windows and Mac

Install [Docker Desktop](https://docs.docker.com/get-docker/) and start it. On a Mac, open the Terminal and run the install command. On Windows, run it from Ubuntu ([WSL](https://learn.microsoft.com/en-us/windows/wsl/install)), not from PowerShell.

### You already have Grimmory, qBittorrent, Prowlarr or Jackett

The same command works. On the same machine, the installer recognises them:

* **Grimmory**: Tomarr uses its book folders, read-only, and its drop folder. At the first step, press "I already have an account" and give an **administrator** account.
* **qBittorrent**: Tomarr uses its download folder. At the second step, give its login.
* **Prowlarr or Jackett**: connect it at the third step with its API key.

If they are on another machine, the folders must be shared between the two. Set them in `.env` before starting, as below.

### By hand

```bash
git clone https://github.com/sovajri7/tomarr.git && cd tomarr && cp .env.example .env
```

Open `.env`, set what concerns you, then run `docker compose up -d`.

| Setting | What to put there |
| --- | --- |
| `COMPOSE_FILE` | the files to start, separated by `:`, for example `compose.yml:compose.grimmory.yml` |
| `PUID` and `PGID` | the owner of your folders (the `id` command), the same as for Grimmory |
| `LIVRES` | the folder that holds your libraries |
| `BOOKDROP` | the drop folder: **the same** as the one mounted on `/bookdrop` in Grimmory |
| `TELECHARGEMENTS` | the folder where qBittorrent downloads |
| `QBITTORRENT_DOSSIER` | for a qBittorrent you already had: the name it gives that folder, for example `/downloads` |
| `TOMARR_PORT`, `GRIMMORY_PORT`… | the ports, if one of them is taken |
| `GRIMMORY_BASE_MDP`, `GRIMMORY_BASE_MDP_ROOT` | with `compose.grimmory.yml`: two passwords of your choice |
| `QBITTORRENT_MDP`, `PROWLARR_CLE` | with `compose.qbittorrent.yml` and `compose.prowlarr.yml`: let `./installer.sh` choose them |

If your libraries are in several folders, mount each one under the name it has in Grimmory: `/disk2/Manga:/bibliotheque/Manga:ro` for a folder that Grimmory calls `/Manga`.

### Add something later

From Tomarr's folder, without losing any setting:

| Command | What it adds |
| --- | --- |
| `./installer.sh grimmory` | Grimmory, the library |
| `./installer.sh qbittorrent` | qBittorrent, for torrents |
| `./installer.sh prowlarr` | Prowlarr, hundreds of sites |
| `./installer.sh flaresolverr` | FlareSolverr, for sites protected by Cloudflare |
| `./installer.sh module` | a "Tomarr" link in Grimmory's menu, and manga that open faster ([details, in French](grimmory/README.md)) |

## Using it

### Find what to read

On the home page, **What to read?** sorts your books by mood: a thrill, a laugh, an escape, something to learn. Touch a bin, and say how much time you have if you like. Further down, **Something else** brings new suggestions without repeating the same ones. A cross removes a book for good.

Arrange your home page in **Settings > Home and menu**: move sections up or down, hide them, add others. Don't read comics? Say so in **Settings > My tastes**, and they stop being suggested.

### Search

The same box understands several things:

| You type | You get |
| --- | --- |
| a title or a series | the book or the series, with all its volumes |
| an author | their page, and their books in the results once the name is complete |
| an ISBN, with or without hyphens | that exact book, and the series it belongs to |
| the address of an AniList, Apple Books or Audible page, or of a bookshop that shows the ISBN there | the book on that page |

From **Library**, the search looks at what you already have. From **Discover**, it looks for what you can add.

### Request a book

Open a book or a series, then press **Request**. For a series, choose the volumes: all of them, a few, or the coming ones too. Follow it in **Requests**. If nothing fits, Tomarr shows you what exists: another edition, or another language. A refusal is final, it won't be offered again.

Same title, but signed by someone else? Press **Not it, but I'll take it**: it arrives under its own name, and the search for the book you asked for goes on.

### Take a book from an address

Paste the address of a page, a torrent or a magnet link in the search box. Tomarr opens it, shows what can be taken and lets you choose. For a series published chapter by chapter, it can watch the page and take the next ones.

### This is the wrong book

On the page of a book that Tomarr brought in, an admin can press **More**, **Manage this book**, then **This is the wrong book**. It is deleted, that version never comes back, and Tomarr looks for another one.

### Add your own files

**Library > Add a book file.** Accepted formats: epub, pdf, mobi, azw3, cbz, cbr, zip, rar, 7z, m4b, mp3. Check what Tomarr recognised, correct it if needed, and it files them.

### Read

<p align="center"><img src="images/en/telephone.webp" width="720" alt="Tomarr on a phone: the home page, a book's page and the reader"></p>

Open a book and press **Read**. The arrow keys or a swipe turn the pages, `f` goes full screen, `m` hides the bars. Webtoons scroll, manga read from right to left, and the next volume follows on.

### Download, to read without a network

On the page of a book or a series, press **Download**. The book stays in Tomarr, and you find it in **Downloads**, even in flight mode. Browsers require an `https` address for this: see [open it from outside](#open-it-from-outside). For a copy among your own files, press **Save the file** instead.

### On your phone, like an application

Tomarr installs without an application store. It needs an `https` address.

* **iPhone and iPad**: open Tomarr in Safari, press **Share**, then **Add to Home Screen**.
* **Android**: open Tomarr in Chrome, press the three dots, then **Add to Home screen**.

It then opens full screen, with its icon, and keeps your downloaded books for reading offline. If the network drops during a download, the pages already received are kept and the rest resumes by itself.

### E-readers

Everyone connects their own from **Settings > E-readers**.

| E-reader | How it works |
| --- | --- |
| **Kindle** | Books arrive by e-mail. An admin sets up the sending account once. |
| **Kobo** | Through its browser, ready in a minute, or by itself at every sync after plugging it in once. |
| **PocketBook, Vivlio, Tolino, Boox** | Through their browser: open `/liseuse` at Tomarr's address and copy the code shown. |
| **KOReader, Moon+ Reader, Librera, Panels** | Through the OPDS catalogue. Tomarr gives the address, name and password to copy. KOReader also keeps your page. |

### Change the language

**Settings > Appearance > Tomarr's language.** French or English, everyone has their own. It starts with the browser's.

**Settings > My tastes > Search language** picks the editions Tomarr looks for on your behalf: French, English, Spanish, German, Italian or Portuguese. Nothing gets translated: Tomarr looks for a book already published in that language. It can differ from the household's.

### Invite people

**Settings > People > Invite.** The link works once, for 7 days.

People can also sign up from the front page. In **Settings > People > Sign-up** you choose: by invitation only, with your approval (the default), or open to anyone.

| Role | What they can do |
| --- | --- |
| **Reader** | read everything, and make requests |
| **Moderator** | also accept requests, choose versions and correct details |
| **Admin** | everything, including settings and accounts |

For a reader, you decide whether their requests wait for approval, how many they can make each week, and whether they see adult content.

## All the settings

Everything is on the **Settings** page and is saved as soon as you touch it. A search box takes you straight to the right setting. The starting values suit most people.

![The settings](images/en/reglages.jpg)

### To your taste

Everyone has their own, nobody else sees them:

| Part | What it changes |
| --- | --- |
| **My account** | your name, photo and password, the books kept on the device |
| **Appearance** | dark, black, light or same as device, colour, cover size and the text under covers, Tomarr's language |
| **Home and menu** | the page it opens on, the menu entries, the home sections and their order |
| **My tastes** | what you read, what you like, what you dismissed, the language of the editions searched |
| **Reading** | text size, font, background, and the reading direction for manga, comics and webtoons |
| **E-readers** | yours, and the addresses to copy onto them |

The parts below belong to the household. Only an admin sees them.

### What Tomarr takes

Start from a preset:

| Preset | What it does |
| --- | --- |
| **Balanced** | the best version, without further thought |
| **High quality** | the finest scans, even heavy ones |
| **Light** | small files |
| **I choose** | Tomarr suggests, nothing starts without your OK |

Then change what you like, for everything or for one category. The last ones are under **More rules**:

| Setting | What it's for |
| --- | --- |
| **When a version fits** | take it right away, or ask you |
| **Search language** | yours, out of six, and the one you accept otherwise, only once you agree. Or all of them |
| **Quality** | light, normal or high, for comics and manga |
| **Size of a volume** | a maximum and a minimum, to avoid huge or suspicious files |
| **Minimum seeds** | how many people must share a torrent, 2 to begin with. Below that, Tomarr leaves it alone |
| **For a series** | big sets first, volume by volume, or whatever comes best |
| **Formats** | their order of preference. The cross refuses one |
| **Words** | in the version's name: required, preferred, avoided or forbidden |

**Try your rules** shows, for a title of your choice, what Tomarr would take and why it sets the rest aside, without downloading anything.

### Better versions

A book already filed can be replaced when something better turns up: in your language, in a format you prefer, or with a word you like. To begin with, Tomarr looks every two weeks and asks you. The old copy only leaves once the new one is in place.

### Automatic search

| Setting | To begin with |
| --- | --- |
| What can't be found is searched again | every day |
| After a month without success | every week |
| A followed series, to catch each new volume | every 2 days |
| A followed author | every week |
| A torrent without seeds is dropped, then replaced | after 24 hours |
| A site that is down is left alone | 3 hours |

A high-priority request is searched twice as often.

### Filing

* **File automatically**: otherwise books wait in Grimmory's drop folder and you approve them there.
* **Lighten oversized volumes**: above 1 MB per page. The pages and their order don't change.
* **Take care of covers**: a blurry picture is replaced by the same one, sharp, and the volumes of a series wear the same edition. The ones you choose never move again.
* **Each category in its library**: Tomarr guesses it from its name. Change it here if yours are called something else.

### Sources

This is where Tomarr looks. Some are already in place:

* **Free libraries**: Internet Archive, Project Gutenberg, LibriVox, Pepper and Carrot, and several French ones such as Wikisource and Ebooks libres et gratuits.
* **Online reading**: MangaDex and WEBTOON.

To add more, press **Add a source**:

| Source | What you need |
| --- | --- |
| **A site** | its address. Tomarr works out how to search it. If it can't, paste the address of a results page, replacing the searched word with `{recherche}` |
| **Prowlarr** | its address and API key (Settings, General). With the full setup it's already done: press **Add a site** and choose from the list |
| **Jackett** | its address and API key, shown at the top of its page |
| **Torznab** | the address of a single torrent site |
| **OPDS catalogue** | the address of a library, online or at home |
| **Feed** | the address of an RSS feed of torrents or books |

Each site can be paused, preferred or kept as a last resort. At the bottom of the page, **FlareSolverr** opens sites protected by Cloudflare. It must run on the same machine as Tomarr.

### In Grimmory

Grimmory's most useful settings, without leaving Tomarr: where it looks for details, what it does with new books, the shape of covers, Kobo options and the Komga-compatible catalogue.

### Emails and e-readers

**Connections > Emails** sets the account that sends books to Kindles and links for lost passwords. With Gmail you need an [app password](https://myaccount.google.com/apppasswords), not your account's own.

### Connections

**qBittorrent.** Its address and login. If it doesn't give the download folder the same name as Tomarr does, also fill in:

| Field | Example |
| --- | --- |
| Folder as qBittorrent sees it | `/downloads` |
| The same as Tomarr sees it | `/telechargements` |

**Grimmory.** Its address and an administrator account. "Its address in your browser" is used by the links that open it.

If these applications are in other containers, use the machine's address (`http://192.168.1.10:8080`) and not `localhost`, which means Tomarr itself.

## Update, back up, move

All these commands run from Tomarr's folder.

**Update**, your settings stay:

```bash
./installer.sh maj
```

**Back up** settings, accounts and reading progress into the `sauvegardes` folder. Everything stops during the copy:

```bash
./installer.sh sauvegarde
```

That file contains your passwords: keep it to yourself. Your books are not in it, copy their folder separately.

**Restore or change machines**: download Tomarr into a new folder, unpack the backup there, then run the installer again.

```bash
git clone https://github.com/sovajri7/tomarr.git && cd tomarr
```

```bash
sudo tar xzpf /path/to/your-backup.tgz && sudo ./installer.sh
```

**Stop**: `docker compose stop`. **Uninstall**: `docker compose down`, then delete the folder if you want to keep nothing. By default your books are inside it, in `donnees/livres`.

## Open it from outside

Put Tomarr behind a proxy that provides `https` (Caddy, Traefik, Nginx Proxy Manager, a Cloudflare tunnel), pointing at port 7979, and only after choosing your password. With Caddy, three lines are enough:

```
tomarr.example.com {
    reverse_proxy 192.168.1.10:7979
}
```

The proxy must pass on the `X-Forwarded-Proto` header, which these already do. Then enter that address in **Settings > Connections > Tomarr address**: invitations and emails use it. Don't open qBittorrent or Prowlarr to the Internet, Tomarr doesn't need it.

## If something goes wrong

Start with the log, which is in French:

```bash
docker logs --tail 50 tomarr
```

| What you see | What to do |
| --- | --- |
| "Tomarr ne peut pas écrire dans son dossier" | `sudo chown -R 1000:1000 donnees/tomarr`, with your own `PUID` and `PGID` |
| "Connected, but Tomarr can't see …" when connecting qBittorrent | the two folder fields don't match, or `TELECHARGEMENTS` is not the right folder |
| Tomarr can't find a book's file | `LIVRES` is not the folder that holds Grimmory's libraries |
| A book stays "to file" | Tomarr gives Grimmory 12 minutes to find its details. After that, check that both see the same drop folder and that a library exists for that category |
| No seed is responding | nobody shares that torrent. Tomarr takes another one after 24 hours |
| A site asks to prove you are human | `./installer.sh flaresolverr` |
| Forgotten password | press **Forgot your password?** when logging in. A link goes out by email if your account has an address, otherwise the admin is told and gives you one |
| The admin lost theirs | `docker exec tomarr python -m tomarr.secours` shows a link that works for one hour |
| qBittorrent's or Prowlarr's password | qBittorrent's is in `.env`, line `QBITTORRENT_MDP`, with the user `admin`. Prowlarr lets you choose its own when you open it |
| A port is taken | run `./installer.sh` again, or change the port in `.env` then `docker compose up -d` |

Still stuck? [Open an issue](https://github.com/sovajri7/tomarr/issues), in English or French, with what you did and what the log says. Read it before pasting: leave no password, key or personal address in it.

## How it's made

Python 3.13, FastAPI and SQLite on the server, JavaScript without a build step in the browser. Edit a file, run `docker compose up -d --build`, and it's live. The code and its comments are in French.

| Folder | Contents |
| --- | --- |
| `tomarr/` | the server, and `tomarr/static/` the interface. The English version lives in `tomarr/static/en.json` |
| `grimmory/` | the optional module for Grimmory |
| `compose.*.yml` | one file per application, chosen in `.env` |
| `donnees/` | your data, created during setup and never sent here |

On security: the container runs without administrator rights, your library is mounted read-only, and account passwords are only kept as hashes. Those of the connected applications are in `donnees/tomarr`, to keep to yourself.

## Good to know

Tomarr provides no content. It searches the sources you add: it is up to you to make sure you have the right to download what you request.

## Licence

Copyright (C) 2026 sovajri7. Tomarr is free software, under the [AGPL-3.0 licence](LICENSE): you may use it, change it and share it. If you distribute a modified version, or open one to others over a network, its code must be available to them under the same licence. It comes without warranty.

The `grimmory/` folder contains code derived from [Grimmory](https://github.com/grimmory-tools/grimmory), under the same licence. The Bricolage Grotesque typeface is under the [OFL licence](tomarr/static/OFL.txt).
