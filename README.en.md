<p align="center"><img src="images/logo/banniere.svg" alt="Tomarr"></p>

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

## Install

You need a machine with [Docker](https://docs.docker.com/get-docker/), 4 GB of disk and 2 GB of memory.

**1.** Run this command in a terminal, then answer `e` for English:

```bash
curl -fsSL https://raw.githubusercontent.com/sovajri7/tomarr/main/installer.sh | sh
```

**2.** Choose what to install and the folder for your books.

| Choice | What gets installed | Who it's for |
| --- | --- | --- |
| **1** (recommended) | Tomarr, Grimmory, qBittorrent and Prowlarr, already connected | you are starting from scratch |
| **2** | Tomarr and Grimmory | no torrents, or qBittorrent is on another machine |
| **3** | Tomarr alone | you connect everything yourself |

**3.** Open the address it shows, for example `http://192.168.1.10:7979`, and choose your password.

> [!IMPORTANT]
> Do it right away: the first person to open Tomarr becomes its owner.

**4.** Follow the four steps on screen. A ticked step is already done.

| Step | What you do |
| --- | --- |
| **Your library** | choose a name and password for [Grimmory](https://github.com/grimmory-tools/grimmory), which files your books |
| **Downloads** | give qBittorrent's address and login |
| **Your sources** | add the sites to search |
| **What you prefer** | pick a ready-made setting and your language |

To come back to it later: **Settings > Connections > First steps**.

## Contents

* [Using it](#using-it): search, request, read, e-readers, invite, community
* [Settings](#settings)
* [Other ways to install](#other-ways-to-install): Portainer, NAS, Windows, Mac, by hand
* [Update and back up](#update-and-back-up)
* [Open it from outside](#open-it-from-outside)
* [If something goes wrong](#if-something-goes-wrong)
* [The code](#the-code)

## Using it

![The library](images/en/bibliotheque.jpg)

### Search

Type in the top bar:

| You type | You get |
| --- | --- |
| a title or a series | the book, or the series with all its volumes |
| an author | their page and their books |
| an ISBN or the barcode (EAN) on the back of the book | that exact book |
| the address of a page, a torrent or a magnet link | what can be taken from it |

From **Library**, it searches your books. Everywhere else, it searches the catalogues.

### Request a book

1. Open a book or a series, then press **Request**.
2. For a series, choose the volumes: all, a few, or future ones too.
3. Follow it in **Requests**.

Tomarr searches until it finds it, checks the file, and files it with its details and cover. It also opens the books already on your shelves, one at a time: damaged page, wrong volume, duplicate chapter, it shows you and you decide. If two series share a name and nothing proves it's the right one, it shows you both covers and asks. If nothing matches exactly, it offers another edition. Say no and it won't offer it again.

![A book's page](images/en/fiche.jpg)

**Wrong book?** An admin opens **More > Manage this book > This is the wrong book**. The file goes, and Tomarr looks for another one.

### Add your own files

Open **Library > Add a book file** and drop your files: epub, pdf, mobi, azw3, cbz, cbr, zip, rar, 7z, m4b or mp3. Check what Tomarr recognised, it files them.

### Read

<p align="center"><img src="images/en/telephone.webp" width="720" alt="Tomarr on a phone: the home page, a book and the reader"></p>

Open a book and press **Read**. Your page follows you from one device to another.

* **What to read?**, on the home page, suggests a book for your mood and the time you have.
* **Download** keeps a book inside Tomarr, to read offline. Find it again in **Downloads**.
* **Save the file** copies it to your documents.
* Manga moves from right to left. For the other way: the settings button, at the top of the reader.

### On your phone

You need an `https` address: see [open it from outside](#open-it-from-outside).

* **iPhone and iPad**: in Safari, tap **Share**, then **Add to Home Screen**.
* **Android**: in Chrome, tap the three dots, then **Add to Home screen**.

### On your e-reader

Open **Settings > E-readers** and choose yours.

| E-reader | How it gets your books |
| --- | --- |
| **Kindle** | by email |
| **Kobo** | through its browser, or by itself at every sync |
| **PocketBook, Vivlio, Tolino, Boox** | through their browser: open `/liseuse` at Tomarr's address and copy the code |

### In a reading app (OPDS)

KOReader, Moon+ Reader, Librera, Panels and other OPDS apps open your whole library.

1. In the app, add an OPDS catalogue.
2. Address: Tomarr's, followed by `/opds`. For example `http://192.168.1.10:7979/opds`.
3. Name and password: those of your Tomarr account.

**Settings > E-readers** gives you the address to copy and the exact path in each app.

### Invite people

1. Open **Settings > People** and press **Invite**.
2. Choose their role and send the link. It works once, for 7 days.

| Role | What they can do |
| --- | --- |
| **Reader** | read, and request books |
| **Moderator** | also accept requests and correct details |
| **Admin** | everything |

In the same place, you decide whether people can sign up without an invitation, and how many requests each one can make.

### The community

The **Community** page shows what is being read on your server: current reading, most read, top rated, favourites.

* On their first visit, everyone chooses: share what they read, or keep it private. Nothing is ticked beforehand, and it can be changed in **Settings > My account > Public reading**.
* A book's page says who has read it here, someone's page shows what you have in common, and the home page suggests what others are reading.
* A book read by a single private person does not appear. From two people on, it counts in a total, without names. Their rating counts nowhere.
* To hide a book: the cross on your page, or **More** on its own page.

## Settings

Everything is in **Settings** and is saved as soon as you touch it. A search field takes you to the right setting. Nothing is mandatory.

![The settings](images/en/reglages.jpg)

### You

| Section | What you set there |
| --- | --- |
| **My account** | name, photo, password, public reading |
| **Appearance** | theme, colour, cover size, English or French |
| **Home and menu** | the order and entries of the menu, your own links, the sections of the home page |
| **My tastes** | what you read, what you dismissed, the language of the books you look for |
| **Reading** | text, typeface, background, reading direction |
| **E-readers** | your e-readers and apps |

**Add a link to the menu**: **Home and menu > Add a link**, a name, an address, an icon. An admin can put it in everybody's menu.

### Server

Only an admin sees these sections.

<details>
<summary><b>What Tomarr takes</b>: language, format, quality</summary>

Start from a ready-made setting, then change what you like, for everything or for a single category.

| Start | What it does |
| --- | --- |
| **Balanced** | takes the best version |
| **High quality** | prefers the finest scans, even heavy ones |
| **Light** | prefers small files |
| **I choose** | waits for your go-ahead every time |

| Setting | What it's for |
| --- | --- |
| **Language** | one of the six languages, and the one you accept instead |
| **Quality** | light, normal or high, for illustrated books |
| **Size of a volume** | discards files that are too big or too small |
| **Minimum seeds** | discards torrents too few people share |
| **For a series** | big batches, or volume by volume |
| **Formats** | their order of preference |
| **Words** | in the name of a version: required, preferred, avoided or banned |

**Try your rules** shows what Tomarr would take for a title, without downloading anything.

</details>

<details>
<summary><b>Automatic search</b>: when to search, when to replace</summary>

| Setting | To begin with |
| --- | --- |
| Search again for what can't be found | every day, then every week after a month |
| Watch for new volumes of a followed series | every 2 days |
| Replace a torrent with no seed | after 24 hours |
| Leave a broken site alone | 3 hours |

**Replace a book already filed** when something better turns up:

| Setting | Example |
| --- | --- |
| **To have it in this language** | you choose "English": a French volume is replaced once the English one is out |
| **For a better format** | a pdf is replaced by an epub, following your order of preference |
| **For a version with a word I prefer** | turn it on, type "colour" and press **Add**: a version with that word in its name replaces the old one |

To begin with, Tomarr asks you before replacing.

</details>

<details>
<summary><b>Sources</b>: where to search</summary>

Press **Add a source**:

| Source | What you need |
| --- | --- |
| **A site** | its address. If Tomarr can't work out how to search it, paste the address of a results page and replace the word you searched with `{recherche}` |
| **Prowlarr** | its address and API key. With the full setup, just press **Add a site** |
| **Jackett** | its address and API key |
| **Torznab** | the address of one torrent site |
| **OPDS catalogue** | the address of a library |
| **Feed** | the address of an RSS feed |

MangaDex, WEBTOON and eleven free libraries are already in the list. Each source can be paused, preferred or kept as a fallback.

**FlareSolverr** opens sites protected by Cloudflare: `./installer.sh flaresolverr`.

**Details and covers** shows the state of the catalogues: Apple Books, AniList, Audible, BnF, MangaDex and Open Library. If one goes down, another takes over.

</details>

<details>
<summary><b>Filing, Grimmory, Connections</b></summary>

**Filing**

* **File automatically**, or wait for you to confirm in Grimmory.
* **Lighten oversized volumes**, above 1 MB per page.
* **Take care of covers**: sharp images, the same edition across a series.
* **Each category in its library**.

**Grimmory**: its most useful settings, without leaving Tomarr.

**Connections**

* **qBittorrent**: its address and login. If it calls the download folder something else, give both names, for example `/downloads` for it and `/telechargements` for Tomarr.
* **Grimmory**: its address and an administrator account.
* **Emails**: the account that sends books to Kindles and recovers forgotten passwords. With Gmail, create an [app password](https://myaccount.google.com/apppasswords).
* **Tomarr address**: the one shown in invitations.

For an application in another container, use the machine's address (`http://192.168.1.10:8080`), not `localhost`.

</details>

## Other ways to install

<details>
<summary><b>Portainer, Dockge, CasaOS or a NAS</b></summary>

1. Copy [`portainer.yml`](portainer.yml) into a new stack.
2. Replace `/chemin` with your folder, and the two sample passwords.
3. Start the stack.

</details>

<details>
<summary><b>Windows and Mac</b></summary>

1. Install [Docker Desktop](https://docs.docker.com/get-docker/) and start it.
2. Run the install command: in Terminal on a Mac, in Ubuntu ([WSL](https://learn.microsoft.com/en-us/windows/wsl/install)) on Windows.

</details>

<details>
<summary><b>You already have Grimmory, qBittorrent, Prowlarr or Jackett</b></summary>

Run the same command. Those running on the machine are recognised:

* **Grimmory**: at the first step, press "I already have an account" and give an administrator account.
* **qBittorrent**: at the second step, give its login.
* **Prowlarr or Jackett**: at the third step, give its API key.

On another machine, share the folders between the two and write them in `.env`, as below.

</details>

<details>
<summary><b>By hand</b></summary>

1. Get the files:

```bash
git clone https://github.com/sovajri7/tomarr.git && cd tomarr && cp .env.example .env
```

2. Open `.env` and set what applies to you:

| Setting | What to put |
| --- | --- |
| `COMPOSE_FILE` | the files to start, separated by `:`, for example `compose.yml:compose.grimmory.yml` |
| `PUID` and `PGID` | the owner of your folders (`id` command), the same as for Grimmory |
| `LIVRES` | the folder of your libraries |
| `BOOKDROP` | the drop folder, the same as `/bookdrop` in Grimmory |
| `TELECHARGEMENTS` | the folder qBittorrent downloads to |
| `QBITTORRENT_DOSSIER` | the name of that folder in a qBittorrent you already have |
| `TOMARR_PORT`, `GRIMMORY_PORT`… | the ports, if one is taken |
| `GRIMMORY_BASE_MDP`, `GRIMMORY_BASE_MDP_ROOT` | two passwords of your choice, with `compose.grimmory.yml` |
| `QBITTORRENT_MDP`, `PROWLARR_CLE` | let `./installer.sh` choose them |

3. Start it:

```bash
docker compose up -d
```

If your libraries are in several folders, mount each one under the name it has in Grimmory, for example `/disk2/Manga:/bibliotheque/Manga:ro`.

</details>

<details>
<summary><b>Add an application later</b></summary>

From Tomarr's folder, without losing your settings:

| Command | What it adds |
| --- | --- |
| `./installer.sh grimmory` | Grimmory, the library |
| `./installer.sh qbittorrent` | qBittorrent, for torrents |
| `./installer.sh prowlarr` | Prowlarr, hundreds of sites |
| `./installer.sh flaresolverr` | FlareSolverr, for sites protected by Cloudflare |
| `./installer.sh module` | a Tomarr link inside Grimmory, and manga that open faster ([details](grimmory/README.md)) |

</details>

## Update and back up

From Tomarr's folder:

| You want to | Command |
| --- | --- |
| update | `./installer.sh maj` |
| back up settings, accounts and reading progress | `./installer.sh sauvegarde` |
| stop | `docker compose stop` |
| uninstall | `docker compose down` |

The backup lands in `sauvegardes`. It contains your passwords, keep it to yourself. Your books are not in it: they stay in their folder, `donnees/livres` by default.

**Change machines**

1. Get Tomarr in a new folder:

```bash
git clone https://github.com/sovajri7/tomarr.git && cd tomarr
```

2. Unpack your backup and run the installer again:

```bash
sudo tar xzpf /path/to/your-backup.tgz && sudo ./installer.sh
```

## Open it from outside

1. First choose your password in Tomarr.
2. Put an `https` proxy in front of port 7979: Caddy, Traefik, Nginx Proxy Manager or a Cloudflare tunnel. With Caddy:

```
tomarr.example.com {
    reverse_proxy 192.168.1.10:7979
}
```

3. Write that address in **Settings > Connections > Tomarr address**.

Don't expose qBittorrent or Prowlarr to the Internet, Tomarr doesn't need it.

## If something goes wrong

Start with the log, which is in French:

```bash
docker logs --tail 50 tomarr
```

| What you see | What to do |
| --- | --- |
| "Tomarr ne peut pas écrire dans son dossier" | `sudo chown -R 1000:1000 donnees/tomarr`, with your `PUID` and `PGID` |
| "Connected, but Tomarr can't see …" with qBittorrent | correct the two folder names in **Connections**, or `TELECHARGEMENTS` in `.env` |
| Tomarr can't find a book's file | `LIVRES` must be the folder of Grimmory's libraries |
| A book stays "to file" for more than 12 minutes | check that Tomarr and Grimmory have the same drop folder, and a library for that category |
| An OPDS app won't let you in | the address ends with `/opds`, the name and password are Tomarr's |
| A site asks you to prove you are human | `./installer.sh flaresolverr` |
| Forgotten password | press **Forgot your password?** when logging in |
| The admin lost theirs | `docker exec tomarr python -m tomarr.secours` gives a link that works for one hour |
| qBittorrent's password | in `.env`, line `QBITTORRENT_MDP`, user `admin` |
| A port is taken | run `./installer.sh` again |

Still stuck? [Open an issue](https://github.com/sovajri7/tomarr/issues), in English or French, with the log. Leave no password, key or personal address in it.

## The code

Python 3.13, FastAPI, SQLite, and JavaScript without a build step. Edit a file, run `docker compose up -d --build`, and it's live. The code and its comments are in French.

| Folder | Contents |
| --- | --- |
| `tomarr/` | the server |
| `tomarr/static/` | the interface, in French, and its English version in `en.json` |
| `grimmory/` | the optional module for Grimmory |
| `images/logo/` | the logo, with and without background, and the banners |
| `donnees/` | your data, created on your machine and never sent here |

The container runs without administrator rights and cannot modify your library. Account passwords are hashed.

Tomarr provides no content: it searches the sources you add. It is up to you to make sure you have the right to download what you request.

## Licence

Copyright (C) 2026 sovajri7, under the [AGPL-3.0 licence](LICENSE). You may use, change and share Tomarr. If you distribute a modified version or open one to others over a network, share its code too. No warranty.

`grimmory/` contains code derived from [Grimmory](https://github.com/grimmory-tools/grimmory), under the same licence. The Bricolage Grotesque typeface is under the [OFL licence](tomarr/static/OFL.txt).
