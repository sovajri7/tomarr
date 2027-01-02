"""Prépare les fichiers pour Grimmory : format, fiche d'infos à l'intérieur, nom propre, dépôt en une fois."""
import collections
import hashlib
import json
import logging
import os
import re
import secrets
import shutil
import subprocess
import tempfile
import threading
import time
import zipfile
import zlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
from lxml import etree

from . import allege, base, bornes, controle, reseau
from .texte import (au_titre, DESSINES, RE_TOME, RE_TOME_CHAPITRES, nettoyer, EXT_AUDIO, EXT_BD, EXT_IMAGE, EXT_LIVRE, couverture, en_trop, est_ce_livre, est_chapitre, norm, numero_fichier, titre_du_fichier, titres_propres, tome_ecrit, tome_nomme)

journal = logging.getLogger("tomarr")
ARCHIVES = ("zip", "rar", "7z", "cbz", "cbr", "cb7")
_depot = threading.Lock()  # deux livres du même nom finis en même temps ne doivent pas s'écraser
MAX_OCTETS = 60 * 1024 ** 3
PAGE, NOTICE, LIVRE = 80_000_000, 10_000_000, 4_000_000_000  # au-delà : une page, une notice ou un livre piégés


class Erreur(Exception):
    pass


class Piege(Erreur):
    """Un fichier fait pour remplir le disque ou la mémoire : on ne le range pas, même sans fiche."""


def ext(p):
    return str(p).rsplit(".", 1)[-1].lower() if "." in os.path.basename(str(p)) else ""


def ordre(s):
    return [int(x) if x.isdigit() else x.lower() for x in re.split(r"(\d+)", str(s))]


def utile(p):
    b = os.path.basename(str(p))
    return not b.startswith(".") and "__MACOSX" not in str(p) and not re.search(r"(^|[^a-z])sample([^a-z]|$)", b, re.I)


def nom_sur(s, maxi=200):
    s = re.sub(r'[<>"|?*\x00-\x1f]', "", re.sub(r"(?:(?<!\s)\s++)?[:/\\]\s*+", " - ", s or ""))
    s = re.sub(r"\s+", " ", s).strip(" .")
    while len(s.encode()) > maxi:
        s = s[:-1].rstrip()
    return s or "Sans titre"


def numero_txt(n, largeur=2):
    return "" if n is None else str(int(n)).zfill(largeur) if n == int(n) else f"{n:g}".zfill(largeur + 2)


# ---------- archives ----------
def poids(dossier):
    n = 0
    for racine, _, noms in os.walk(dossier):
        for x in noms:
            try:
                n += os.lstat(os.path.join(racine, x)).st_size
            except OSError:
                pass
    return n


def deplier(archive, dest, maxi, duree):
    """bsdtar, qui refuse de sortir du dossier, arrêté dès que ce qu'il écrit dépasse `maxi`. Une archive peut mentir sur sa taille, le disque non."""
    p = subprocess.Popen(["bsdtar", "-xf", str(archive), "-C", str(dest), "--no-same-owner", "--no-same-permissions"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    fin, attente = time.monotonic() + duree, 0.05
    try:
        while True:
            try:
                return p.wait(attente)
            except subprocess.TimeoutExpired:
                attente = min(1, attente * 2)
                if poids(dest) > maxi:
                    raise Erreur("archive trop grosse pour être ouverte")
                if time.monotonic() > fin:
                    raise Erreur("cette archive met trop de temps à s'ouvrir")
    finally:
        if p.poll() is None:
            p.kill()
            p.wait()


def petit(z, nom, maxi=NOTICE):
    """Une notice d'un EPUB ou d'un CBZ : lue seulement si elle a la taille d'une notice."""
    if z.getinfo(nom).file_size > maxi:
        raise Erreur("une notice de ce fichier est anormalement grosse")
    return bornes.lire(z, nom, maxi)


def _table(archive, option):
    """La liste d'une archive que Python n'ouvre pas, arrêtée si elle n'en finit pas. None : illisible."""
    p = subprocess.Popen(["bsdtar", option, str(archive)], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    garde = threading.Timer(600, p.kill)
    garde.start()
    try:
        t = p.stdout.read(bornes.TABLE)
        if len(t) == bornes.TABLE:
            p.kill()
            raise Piege("cette archive contient beaucoup trop de fichiers")
        return None if p.wait() else t.decode("utf8", "replace").splitlines()
    finally:
        garde.cancel()
        p.stdout.close()
        p.wait()


def extraire(archive, dest):
    """Décompresse après avoir vérifié la taille annoncée, puis surveille la vraie."""
    if (table := _table(archive, "-tvf")) is None:
        raise Erreur("archive illisible ou protégée par mot de passe")
    total = 0
    for l in table:
        c = l.split(None, 5)
        total += int(c[4]) if len(c) > 4 and c[4].isdigit() else 0
    maxi = min(MAX_OCTETS, shutil.disk_usage(dest).free * 0.8)
    if total > maxi:
        raise Erreur("archive trop grosse pour être ouverte")
    if deplier(archive, dest, maxi, 3600):
        raise Erreur("archive illisible ou protégée par mot de passe")
    for racine, dossiers, noms in os.walk(dest):
        for n in dossiers + noms:
            p = os.path.join(racine, n)
            if os.path.islink(p):
                os.unlink(p)
        os.chmod(racine, 0o755)


def sommaire(archive):
    """Les noms des fichiers d'une archive, sans l'ouvrir. Rien si elle est illisible : la suite dira pourquoi."""
    try:
        if zipfile.is_zipfile(archive):
            with bornes.ouvrir(archive) as z:
                return [i.filename[-1000:] for i in z.infolist() if not i.is_dir()]
        return [l[-1000:] for l in _table(archive, "-tf") or () if not l.endswith("/")]
    except (OSError, zipfile.BadZipFile, Erreur):
        return []


RE_SUITE_RAR = re.compile(r"\.part(0*[2-9]|\d{2,})\.rar$", re.I)


def a_ouvrir(archive, genre):
    """Cette archive est-elle un carton de livres plutôt qu'un livre ? Un lot de CBZ dans un CBZ, des dossiers « Tome 1 », « Tome 2 » dans un ZIP, un EPUB dans un RAR."""
    if RE_SUITE_RAR.search(str(archive)):
        return False
    noms = [n for n in sommaire(archive) if utile(n)]
    images = [n for n in noms if ext(n) in EXT_IMAGE]
    if genre == "audio":
        return any(ext(n) in EXT_AUDIO + ("zip", "rar", "7z") for n in noms)
    livres = [n for n in noms if ext(n) in (ARCHIVES + ("pdf", "epub") if genre in DESSINES else EXT_LIVRE + ARCHIVES)]
    if livres:
        return len(images) <= 3 * len(livres)  # une couverture ou deux à côté des livres, pas les pages d'un album
    if genre not in DESSINES or len(images) < 2:
        return False
    tomes = {n for i in images for d in re.split(r"[\\/]", i)[:-1] if RE_TOME.search(nettoyer(d)) and (n := numero_fichier(d)) is not None}
    return len(tomes) > 1


def deballer(chemins, genre, dossier, profondeur=0):
    """Remplace chaque carton par les livres qu'il contient, jusqu'à trois cartons emboîtés."""
    r = []
    for k, p in enumerate(chemins):
        if profondeur < 3 and ext(p) in ARCHIVES and utile(p) and a_ouvrir(p, genre):
            d = Path(dossier) / f"{'a' * (profondeur + 1)}{k}"
            d.mkdir(parents=True)
            try:
                extraire(p, d)
            except Erreur:
                r.append(p)  # on dira lequel est abîmé, sans perdre les autres
                continue
            r += deballer(sorted((x for x in d.rglob("*") if x.is_file() and utile(x)), key=ordre), genre, Path(dossier) / f"d{profondeur}-{k}", profondeur + 1)
        elif not RE_SUITE_RAR.search(str(p)):
            r.append(p)
    return r


# ---------- BD et mangas ----------
def comicinfo(m, pages, ancien=None):
    try:
        x = etree.fromstring(ancien, etree.XMLParser(resolve_entities=False, no_network=True, recover=True)) if ancien else None
    except (etree.XMLSyntaxError, ValueError):
        x = None
    if x is None or not str(x.tag).endswith("ComicInfo"):
        x = etree.Element("ComicInfo")
    d = (m.get("date") or "").split("-")
    champs = {"Title": m["titre_fiche"], "Series": m.get("serie"), "Number": numero_txt(m.get("numero"), 1), "Count": m.get("total"),
              "Summary": m.get("resume"), "Year": d[0] if len(d) == 3 else m.get("annee"), "Month": d[1].lstrip("0") if len(d) == 3 else None,
              "Day": d[2].lstrip("0") if len(d) == 3 else None, "Writer": ", ".join(m.get("auteurs") or []), "Publisher": m.get("editeur"),
              "Genre": ", ".join(m.get("genres") or []), "PageCount": pages, "LanguageISO": m.get("langue") or "fr", "GTIN": m.get("isbn13"),
              "Manga": "YesAndRightToLeft" if m.get("sens") == "droite" or m.get("genre") == "manga" and not m.get("sens") else None}
    for k, v in champs.items():
        if v in (None, ""):
            continue
        e = x.find(k)
        if e is None:
            e = etree.SubElement(x, k)
        e.text = "".join(c for c in str(v) if c in "\t\n\r" or ord(c) >= 32)
    return etree.tostring(x, xml_declaration=True, encoding="utf-8", pretty_print=True)


def lire_page(archive, z, i):
    """Une page de l'archive. Si elle est abîmée, on rend ce qui reste lisible (ou None) et False."""
    try:
        return bornes.lire(z, i, PAGE), True
    except (zlib.error, zipfile.BadZipFile, EOFError, OSError):
        pass
    if i.compress_size > PAGE:
        return None, False
    try:
        with open(archive, "rb") as f:
            f.seek(i.header_offset)
            t = f.read(30)
            f.seek(i.header_offset + 30 + int.from_bytes(t[26:28], "little") + int.from_bytes(t[28:30], "little"))
            brut = f.read(i.compress_size)
    except OSError:
        return None, False
    if i.compress_type == zipfile.ZIP_DEFLATED:
        d, bon = zlib.decompressobj(-15), bytearray()
        try:
            for k in range(0, len(brut), 512):
                bon += d.decompress(brut[k:k + 512])
                if len(bon) > PAGE:
                    return None, False
        except zlib.error:
            pass
        brut = bytes(bon)
    entier = brut[:3] == b"\xff\xd8\xff" or brut[:8] == b"\x89PNG\r\n\x1a\n" or brut[8:12] == b"WEBP"
    return (brut if entier and len(brut) > i.file_size * 0.25 else None), False


def faire_cbz(source, dest, m):
    """`source` : une archive ou une liste d'images. Les images sont recopiées telles quelles. Rend les pages abîmées."""
    tmp, abimees = None, []
    try:
        if isinstance(source, (str, Path)):
            if zipfile.is_zipfile(source):
                with bornes.ouvrir(source) as z:
                    noms = [i for i in z.infolist() if not i.is_dir() and utile(i.filename) and ext(i.filename) in EXT_IMAGE]
                    if noms and all(i.compress_type in bornes.SURES for i in noms):  # une compression rare passe par bsdtar, surveillé pendant qu'il écrit
                        if sum(i.file_size for i in noms) > min(MAX_OCTETS, shutil.disk_usage(Path(dest).parent).free * 0.8):
                            raise Piege("archive trop grosse pour être ouverte")
                        if any(i.flag_bits & 1 for i in noms):
                            raise Erreur("archive protégée par mot de passe")
                        noms.sort(key=lambda i: ordre(i.filename))
                        anc = next((bornes.lire(z, i) for i in z.infolist() if os.path.basename(i.filename).lower() == "comicinfo.xml" and i.file_size < 2 ** 20 and i.compress_type in bornes.SURES), None)
                        with zipfile.ZipFile(dest, "w", zipfile.ZIP_STORED, allowZip64=True) as s:
                            dates = {}

                            def suite():
                                for i in noms:
                                    if i.file_size > PAGE:
                                        raise Erreur("une page de cette archive est anormalement grosse")
                                    page, bonne = lire_page(source, z, i)
                                    if not bonne:
                                        abimees.append((os.path.basename(i.filename), page is not None))
                                        if len(abimees) > max(3, len(noms) // 10):
                                            raise Erreur("archive trop abîmée, essaie une autre version")
                                    if page is not None:
                                        n = "/".join(x for x in re.split(r"[\\/]", i.filename) if x not in ("", ".", ".."))
                                        dates[n.rsplit(".", 1)[0]] = i.date_time
                                        yield n, page
                            for n, page in allege.pages(suite(), allege.voulu([i.file_size for i in noms])):
                                s.writestr(zipfile.ZipInfo(n, dates.get(n.rsplit(".", 1)[0], (2026, 1, 1, 0, 0, 0))), page)
                            s.writestr("ComicInfo.xml", comicinfo(m, len(noms) - sum(not g for _, g in abimees), anc))
                        return abimees
            tmp = tempfile.TemporaryDirectory(dir=dossier_temp())
            extraire(source, tmp.name)
            racine = Path(tmp.name)
            images = [p for p in racine.rglob("*") if p.is_file() and utile(p) and ext(p) in EXT_IMAGE]
            anc = next((p.read_bytes() for p in racine.rglob("*") if p.name.lower() == "comicinfo.xml" and p.stat().st_size < 2 ** 20), None)
        else:
            images, anc = list(source), None
            racine = Path(os.path.commonpath([str(p.parent) for p in images]))
        if not images:
            raise Erreur("aucune image dans cette archive")
        if any(p.stat().st_size > PAGE for p in images):
            raise Erreur("une page de cette archive est anormalement grosse")
        images.sort(key=lambda p: ordre(p.relative_to(racine)))
        with zipfile.ZipFile(dest, "w", zipfile.ZIP_STORED, allowZip64=True) as s:
            s.writestr("ComicInfo.xml", comicinfo(m, len(images), anc))
            if allege.voulu([p.stat().st_size for p in images]):
                for n, o in allege.pages((str(p.relative_to(racine)), p.read_bytes()) for p in images):
                    s.writestr(zipfile.ZipInfo(n, (2026, 1, 1, 0, 0, 0)), o)
            else:
                for p in images:
                    s.write(p, str(p.relative_to(racine)))
        return abimees
    except (zipfile.BadZipFile, zlib.error, RuntimeError, NotImplementedError) as e:
        raise Erreur("archive abîmée") from e
    finally:
        if tmp:
            tmp.cleanup()


# ---------- EPUB ----------
DC, OPF = "http://purl.org/dc/elements/1.1/", "http://www.idpf.org/2007/opf"


def faire_epub(source, dest, m):
    analyse = etree.XMLParser(resolve_entities=False, no_network=True, recover=True)
    try:
        with bornes.ouvrir(source) as z:
            if sum(i.file_size for i in z.infolist()) > LIVRE or any(i.compress_type not in bornes.SURES for i in z.infolist()):
                raise Piege("cet EPUB est anormalement gros")
            c = etree.fromstring(petit(z, "META-INF/container.xml"), analyse)
            chemin = next(e.get("full-path") for e in c.iter() if str(e.tag).endswith("rootfile"))
            x = etree.fromstring(petit(z, chemin), analyse)
            md = next(e for e in x.iter() if str(e.tag).endswith("}metadata"))

            def poser(nom, valeurs):
                valeurs = [v for v in valeurs if v]
                if valeurs:
                    vieux = md.findall(f"{{{DC}}}{nom}")
                    for e in vieux:
                        if nom != "identifier":
                            md.remove(e)
                    for v in valeurs:
                        etree.SubElement(md, f"{{{DC}}}{nom}").text = str(v)
            for e in list(md):
                p, n = e.get("property") or "", e.get("name") or ""
                if e.get("refines") or p in ("belongs-to-collection", "group-position", "collection-type") or n in ("calibre:series", "calibre:series_index"):
                    if e.get("refines") and p not in ("collection-type", "group-position", "role", "file-as", "title-type", "display-seq", "alternate-script"):
                        continue
                    md.remove(e)
            poser("title", [m["titre_fiche"]])
            poser("creator", m.get("auteurs") or [])
            poser("description", [m.get("resume")])
            poser("publisher", [m.get("editeur")])
            poser("language", [m.get("langue") or "fr"])
            if m.get("isbn13"):
                for e in md.findall(f"{{{DC}}}identifier"):
                    if ("isbn" in (e.get(f"{{{OPF}}}scheme") or "").lower() or "isbn" in (e.text or "").lower() or re.fullmatch(r"97[89][\d-]{10,14}", (e.text or "").strip())) and not (e.get("id") and e.get("id") == x.get("unique-identifier")):
                        md.remove(e)
                e = etree.SubElement(md, f"{{{DC}}}identifier")
                e.text = "urn:isbn:" + m["isbn13"]
            if m.get("serie"):
                etree.SubElement(md, f"{{{OPF}}}meta", name="calibre:series", content=m["serie"])
                if m.get("numero") is not None:
                    etree.SubElement(md, f"{{{OPF}}}meta", name="calibre:series_index", content=numero_txt(m["numero"], 1))
            neuf = etree.tostring(x, xml_declaration=True, encoding="utf-8")
            with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED, allowZip64=True) as s:
                s.writestr(zipfile.ZipInfo("mimetype"), "application/epub+zip", zipfile.ZIP_STORED)
                for i in z.infolist():
                    if i.filename != "mimetype" and not i.is_dir():
                        if i.filename == chemin:
                            s.writestr(i, neuf)
                            continue
                        n = zipfile.ZipInfo(i.filename, i.date_time)
                        n.compress_type, n.external_attr = zipfile.ZIP_STORED if i.compress_type == zipfile.ZIP_STORED else zipfile.ZIP_DEFLATED, i.external_attr
                        with z.open(i) as a, s.open(n, "w", force_zip64=i.file_size > 2 ** 30) as b:  # copié par morceaux, jamais entier en mémoire
                            shutil.copyfileobj(a, b, 2 ** 20)
    except (KeyError, StopIteration, zipfile.BadZipFile, etree.XMLSyntaxError, RuntimeError) as e:
        raise Erreur("EPUB abîmé ou protégé") from e


# ---------- PDF ----------
def faire_pdf(source, dest, m):
    import pikepdf
    from pikepdf.models.metadata import PdfMetadata
    ns = "http://booklore.org/metadata/1.0/"
    try:
        PdfMetadata.register_xml_namespace(ns, "booklore")
        with pikepdf.open(source) as pdf:
            with pdf.open_metadata(set_pikepdf_as_editor=False) as x:
                x["dc:title"] = m["titre_fiche"]
                if m.get("auteurs"):
                    x["dc:creator"] = m["auteurs"]
                if m.get("resume"):
                    x["dc:description"] = m["resume"]
                if m.get("editeur"):
                    x["dc:publisher"] = [m["editeur"]]
                for k, v in (("seriesName", m.get("serie")), ("seriesNumber", numero_txt(m.get("numero"), 1)), ("isbn13", m.get("isbn13"))):
                    if v:
                        x[f"{{{ns}}}{k}"] = v
            pdf.save(dest)
    except pikepdf.PasswordError as e:
        raise Erreur("PDF protégé par mot de passe") from e
    except pikepdf.PdfError as e:
        raise Erreur("PDF abîmé") from e


# ---------- livres audio ----------
IMAGES_OK = ("m.media-amazon.com", "is1-ssl.mzstatic.com", "s4.anilist.co")


def pochette(m, dossier=None):
    if dossier:
        l = [p for p in Path(dossier).rglob("*") if p.is_file() and utile(p) and ext(p) in ("jpg", "jpeg", "png")]
        l.sort(key=lambda p: (not re.search(r"cover|folder|front|couv", p.name, re.I), -p.stat().st_size))
        if l and l[0].stat().st_size < 15e6:
            return l[0].read_bytes()
    u = m.get("image") or ""
    if httpx.URL(u).host.endswith(tuple(IMAGES_OK) + (".mzstatic.com",)):
        try:
            etat, sorte, b = reseau.prendre(u)
            if etat == 200 and sorte.startswith("image/") and len(b) > 1000:
                return b
        except httpx.HTTPError:
            pass
    return None


# Un « MP3 » peut être en vérité une liste de lecture qui désigne un autre fichier du serveur, ou une adresse de la maison : ffmpeg n'ouvre que de vrais sons, et rien d'autre que le fichier donné.
SONS = ("-format_whitelist", "mp3,mov,flac,ogg,wav,w64,aac,matroska,asf,aiff,ape,wv,ac3,eac3,dts,tta,amr,caf,mpc,mpc8", "-protocol_whitelist", "file")


def sonde(p):
    r = subprocess.run(["ffprobe", *SONS, "-v", "error", "-show_entries", "format=duration,bit_rate:format_tags=title:stream=codec_type,codec_name,channels,bit_rate",
                        "-of", "json", str(p)], capture_output=True, text=True, timeout=120)
    try:
        j = json.loads(r.stdout)
        a = next(s for s in j["streams"] if s["codec_type"] == "audio")
        return {"duree": float(j["format"]["duration"]), "codec": a["codec_name"], "canaux": a.get("channels", 2),
                "debit": int(a.get("bit_rate") or j["format"].get("bit_rate") or 128000), "titre": (j["format"].get("tags") or {}).get("title", "")}
    except (ValueError, KeyError, StopIteration) as e:
        raise Erreur(f"fichier audio illisible : {os.path.basename(str(p))}") from e


def _ff(args, duree=6 * 3600):
    r = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", *map(str, args)], capture_output=True, text=True, errors="replace", timeout=duree)
    if r.returncode:
        raise Erreur("conversion audio impossible : " + r.stderr.strip().splitlines()[-1][:160] if r.stderr.strip() else "conversion audio impossible")


def fusionner_audio(pistes, dest, avance=lambda f: None):
    """Un livre découpé en pistes devient un seul M4B, une piste = un chapitre."""
    infos = [sonde(p) for p in pistes]
    debit = max(48000, min(128000, max(i["debit"] for i in infos)))
    canaux = min(2, max(i["canaux"] for i in infos))
    with tempfile.TemporaryDirectory(dir=dossier_temp()) as t:
        t, fait = Path(t), [0]

        def une(k):
            s = t / f"{k:05}.m4a"
            _ff([*SONS, "-i", pistes[k], "-map", "0:a:0", "-vn", "-map_metadata", "-1", "-c:a", "aac", "-b:a", debit, "-ac", canaux, "-ar", 44100, s])
            fait[0] += 1
            avance(fait[0] / len(pistes) * 0.95)
            return s
        with ThreadPoolExecutor(6) as p:
            morceaux = list(p.map(une, range(len(pistes))))
        (t / "l.txt").write_text("".join(f"file '{s.name}'\n" for s in morceaux))
        ch, pos = [";FFMETADATA1"], 0
        for k, s in enumerate(morceaux):
            fin = pos + int(sonde(s)["duree"] * 1000)
            nom = infos[k]["titre"] or re.sub(r"^\d+[\s._-]*", "", Path(pistes[k]).stem).strip() or f"Chapitre {k + 1}"
            nom = re.sub(r"([=;#\\\n])", r"\\\1", nom)
            ch += ["[CHAPTER]", "TIMEBASE=1/1000", f"START={pos}", f"END={fin}", f"title={nom}"]
            pos = fin
        (t / "ch.txt").write_text("\n".join(ch) + "\n")
        _ff(["-f", "concat", "-safe", 0, "-i", t / "l.txt", "-i", t / "ch.txt", "-map", "0:a", "-map_metadata", 1, "-map_chapters", 1,
             "-c", "copy", "-movflags", "+faststart", "-f", "mp4", dest])


def etiqueter_audio(p, m, image, e):
    import mutagen
    from mutagen import id3, mp4
    auteurs, lecteurs = ", ".join(m.get("auteurs") or []), ", ".join(m.get("lecteurs") or [])
    n = int(m["numero"]) if m.get("numero") is not None else None
    try:
        if e in ("m4b", "m4a"):
            f = mp4.MP4(p)
            if f.tags is None:
                f.add_tags()
            for k, v in {"\xa9nam": m["titre_fiche"], "\xa9alb": m["titre_fiche"], "\xa9ART": auteurs, "aART": auteurs, "\xa9wrt": lecteurs,
                         "\xa9grp": m.get("serie"), "\xa9cmt": m.get("resume"), "desc": (m.get("resume") or "")[:250], "\xa9day": str(m.get("annee") or "")}.items():
                if v:
                    f.tags[k] = [v]
            if n:
                f.tags["trkn"] = [(n, 0)]
            for k, v in (("LABEL", m.get("editeur")), ("LANGUAGE", m.get("langue") or "fr"), ("ASIN", m.get("asin"))):
                if v:
                    f.tags[f"----:com.apple.iTunes:{k}"] = [mp4.MP4FreeForm(v.encode())]
            if image:
                f.tags["covr"] = [mp4.MP4Cover(image, mp4.MP4Cover.FORMAT_PNG if image[:4] == b"\x89PNG" else mp4.MP4Cover.FORMAT_JPEG)]
            f.save()
        elif e == "mp3":
            try:
                t = id3.ID3(p)
            except id3.ID3NoHeaderError:
                t = id3.ID3()
            for c, v in ((id3.TIT2, m["titre_fiche"]), (id3.TALB, m["titre_fiche"]), (id3.TPE1, auteurs), (id3.TPE2, auteurs), (id3.TCOM, lecteurs),
                         (id3.TIT1, m.get("serie")), (id3.TRCK, str(n) if n else None), (id3.TDRC, str(m.get("annee") or "")), (id3.TPUB, m.get("editeur"))):
                if v:
                    t.setall(c.__name__, [c(encoding=3, text=v)])
            if m.get("resume"):
                t.setall("COMM", [id3.COMM(encoding=3, lang="fra", desc="", text=m["resume"])])
            if image:
                t.setall("APIC", [id3.APIC(encoding=3, mime="image/png" if image[:4] == b"\x89PNG" else "image/jpeg", type=3, desc="", data=image)])
            t.save(p, v2_version=3)
    except mutagen.MutagenError as err:
        raise Erreur("impossible d'écrire les infos dans le fichier audio") from err


# ---------- choix des fichiers et des infos ----------
def dossier_temp():
    d = base.CONFIG / "tmp"
    d.mkdir(parents=True, exist_ok=True)
    return d


def balayer():
    """Ce qu'un arrêt en plein travail a laissé dans le dossier de préparation : personne n'y reviendra."""
    for p in dossier_temp().glob("tmp*"):  # les livres déposés et les téléchargements en attente ont leur propre ménage
        if p.lstat().st_mtime < time.time() - 86400:
            shutil.rmtree(p, ignore_errors=True) if p.is_dir() and not p.is_symlink() else p.unlink(missing_ok=True)


def francais(isbn):
    """978-2 et 979-10 : édité en France, en Belgique, en Suisse ou au Québec."""
    return bool(re.match(r"9782|97910", isbn or ""))


def infos_pour(o, tomes, numero, chapitre=False, fichier=""):
    """La fiche d'un tome précis, à partir de l'œuvre et de la liste des tomes."""
    m = {k: o.get(k) for k in ("genre", "auteurs", "lecteurs", "resume", "editeur", "annee", "date", "langue", "genres", "asin", "image", "sens", "total", "isbn13")}
    if o.get("serie") and (numero is not None or o.get("est_serie")):
        m.update(serie=o["serie"], numero=numero)
        t = None if chapitre else next((t for t in tomes if t["numero"] == numero), None)
        if t:
            m.update(isbn13=t["isbn13"], editeur=t["editeur"] or m["editeur"], annee=t["annee"] or (m["annee"] if len(tomes) < 2 else None), date=t["date"],
                     image=t["image"] or m["image"], resume=t["resume"] or "")
            if (m["langue"] or "fr") == "fr" and t["isbn13"] and not francais(t["isbn13"]):
                m.update(isbn13=None, date=None, annee=None, resume="")  # pas encore paru ici : le catalogue a comblé avec l'édition américaine
        elif o.get("est_serie") or numero != o.get("numero"):
            maison = collections.Counter(t["editeur"] for t in tomes if t.get("editeur")).most_common(1)
            m.update(isbn13=None, editeur=maison[0][0] if maison and not chapitre else m["editeur"], date=None, annee=None, resume=(o.get("resume") or "") if chapitre else "", asin=None)
        titre = (t or {}).get("titre") or (o["titre"] if not o.get("est_serie") and numero == o.get("numero") else "")
        if not titre and numero is not None and (numero != int(numero) or RE_TOME_CHAPITRES.match(fichier)):  # le catalogue ne connaît pas ce hors-série : le nom du fichier, si
            titre = titre_du_fichier(fichier)
        titre = "" if norm(titre) == norm(o["serie"]) or re.search(r"- Tome \d+$", titre) else titre
        rep = numero_txt(numero, 3 if chapitre else 2)
        etiq = "" if numero is None else f"Ch. {rep}" if chapitre else f"T{rep}"
        if o.get("genre") == "audio":
            m["titre_fiche"] = titre or (o["titre"] if numero in (None, o.get("numero")) else f"{o['serie']} T{numero_txt(numero, 1)}")
        else:
            m["titre_fiche"] = titre or (o["serie"] if numero is None else f"{o['serie']} {'Chapitre ' if chapitre else 'T'}{numero_txt(numero, 1)}")
        m["nom"] = " - ".join(x for x in (o["serie"], etiq, titre) if x)
    else:
        a = (o.get("auteurs") or [""])[0]
        m.update(serie=o.get("serie"), numero=o.get("numero"), titre_fiche=o["titre"], nom=" - ".join(x for x in (a, o["titre"]) if x))
    m["langue"] = {"autre": "und"}.get(m["langue"], m["langue"]) or "fr"
    if m["langue"] != "fr" and francais(m["isbn13"]):
        m.update(isbn13=None, editeur=None, date=None, annee=None)  # la version anglaise d'un livre n'est pas l'édition française que décrit le catalogue
    m["nom"] = nom_sur(m["nom"])
    return m


RE_DISQUE = re.compile(r"\b(cd|dis[ck]|disque|dvd|k7|face|piste|track|partie|part)\s*\d+\b")


def _livre_de(p, commun):
    """Le nom du livre auquel appartient une piste : son dossier, ou le début de son nom quand tout est au même endroit."""
    if commun:
        return re.sub(r"^\d{1,3}\b|\b\d{1,3}$", "", RE_DISQUE.sub(" ", norm(p.stem))).strip()
    for d in p.parents:
        k = RE_DISQUE.sub(" ", norm(d.name)).strip()
        if k:
            return k
    return ""


def _pistes_par_livre(pistes, o, tomes):
    """Un torrent audio réunit parfois toute une série, un dossier par livre : {numero: [pistes]}.

    On ne sépare que si les titres le disent. « Première partie », « CD 2 » restent un seul livre."""
    commun = len({p.parent for p in pistes}) == 1
    par = {}
    for p in pistes:
        par.setdefault(_livre_de(p, commun), []).append(p)
    if len(par) < 2 or commun and (len(par) > 20 or min(len(l) for l in par.values()) < 3):
        return None
    va = lambda titre: [k for k in par if titre and couverture(titre, k) >= 0.99]
    if not o.get("est_serie"):
        ici = va(o["titre"])
        return {None: [p for k in ici for p in par[k]]} if ici and len(ici) < len(par) else None
    lots = {}
    for x in tomes or []:
        ici = va(x.get("titre"))
        if len(ici) == 1 and x.get("numero") is not None:
            lots.setdefault(ici[0], x["numero"])
    return {n: par[k] for k, n in lots.items()} if len(lots) > 1 or lots and len(lots) < len(par) else None


def grouper(chemins, o, tomes=()):
    """Range les fichiers téléchargés en livres : [(numero, chapitre, type, [chemins])]. Un titre écrit dans un nom vaut mieux que son numéro."""
    l = _grouper(chemins, o, tomes)
    s, a = o.get("serie") or "", o.get("auteurs")
    if len(l) < 2 or not o.get("est_serie") or o["genre"] == "audio" or not (titres := titres_propres(tomes, s, a)):
        return l

    def nom(e, src):
        x = src[0].parent.name if e == "images" else src[0].stem
        return x if tome_nomme(x, tomes, s, a, titres) is not None else f"{x} - {controle.titre_dedans(src[0], e)}"  # un nom qui ne dit rien : le titre écrit dans le livre
    dits = au_titre({k: (nom(*x[2:]), x[0]) for k, x in enumerate(l) if not x[1]}, tomes, s, a)
    return [(dits.get(k, x[0]), *x[1:]) for k, x in enumerate(l)]


def _grouper(chemins, o, tomes):
    genre, serie = o["genre"], o.get("serie") or ""
    if genre == "audio":
        pistes = sorted((p for p in chemins if ext(p) in EXT_AUDIO), key=ordre)
        if not pistes:
            return []
        par = {}
        for p in pistes:
            par.setdefault(p.parent, []).append(p)
        # « CD1 », « CD2 » : un seul livre. Des dossiers « Tome 1 », « Tome 2 » : plusieurs.
        lots = {}
        distincts = _pistes_par_livre(pistes, o, tomes)
        if distincts:
            return [(n, False, "audio", l) for n, l in distincts.items()]
        for d, l in par.items():
            n = numero_fichier(d.name, serie) if re.search(r"tome|vol|livre|\bt\d", d.name, re.I) else None
            lots.setdefault(n, []).extend(l)
        if len(lots) == 1 and all(ext(p) in ("m4b",) for p in pistes) and len(pistes) > 1:
            return [(numero_fichier(p.name, serie), False, "audio", [p]) for p in pistes]
        return [(n, False, "audio", l) for n, l in lots.items()]
    voulus = EXT_BD + ("pdf", "epub") if genre in DESSINES else EXT_LIVRE + ("cbz", "cbr")
    livres = [p for p in chemins if ext(p) in voulus and utile(p)]
    if livres:
        # Le même livre en plusieurs formats : on garde le meilleur.
        preferes = ("cbz", "cbr", "cb7", "zip", "rar", "7z", "epub", "pdf") if genre in DESSINES else ("epub", "azw3", "azw", "mobi", "fb2", "pdf")
        pref = {e: i for i, e in enumerate(preferes)}
        par = {}
        for p in livres:
            c = (p.parent if len({q.stem for q in livres}) == len(livres) else "", norm(p.stem))
            if c not in par or pref.get(ext(p), 99) < pref.get(ext(par[c]), 99):
                par[c] = p
        choisis = sorted(par.values(), key=ordre)
        if genre == "livre" and len(choisis) > 1 and len({ext(p) for p in livres}) == len(livres):
            choisis = [min(livres, key=lambda p: pref.get(ext(p), 99))]
        trop = en_trop([(p, p.name, numero_fichier(p.name, serie, genre)) for p in choisis], preferes)
        return [(numero_fichier(p.name, serie, genre), est_chapitre(p.name), ext(p), [p]) for p in choisis if p not in trop]
    images = [p for p in chemins if ext(p) in EXT_IMAGE and utile(p)]
    if images and genre in DESSINES:
        racine = Path(os.path.commonpath([str(p.parent) for p in images]))
        lots = {}
        for p in images:
            r = p.relative_to(racine).parts[:-1]
            k = next((i for i, d in enumerate(r) if numero_fichier(d, serie) is not None), None)
            lots.setdefault(racine.joinpath(*r[:k + 1]) if k is not None else racine, []).append(p)
        return [(numero_fichier(d.name, serie), est_chapitre(d.name), "images", l) for d, l in sorted(lots.items(), key=lambda x: ordre(x[0]))]
    return []


def _pareils(a, b):
    """Le même livre, déposé une première fois ? Pour une archive on compare les pages, pas l'heure d'écriture."""
    try:
        if zipfile.is_zipfile(a) and zipfile.is_zipfile(b):
            def pages(p):
                with bornes.ouvrir(p) as z:
                    return sorted((i.filename, i.CRC, i.file_size) for i in z.infolist() if i.filename != "ComicInfo.xml" and not i.filename.endswith(".opf"))
            return pages(a) == pages(b)
        if os.path.getsize(a) != os.path.getsize(b):
            return False
        return hashlib.file_digest(open(a, "rb"), "sha1").digest() == hashlib.file_digest(open(b, "rb"), "sha1").digest()
    except (OSError, zipfile.BadZipFile):
        return False


def deposer(temp, nom, e):
    """Renommage final : Grimmory ne voit le fichier qu'une fois complet."""
    os.chmod(temp, 0o664)
    with _depot:
        cible, k = base.BOOKDROP / f"{nom}.{e}", 2
        while cible.exists():
            if _pareils(temp, cible):
                os.unlink(temp)
                return cible.name
            cible, k = base.BOOKDROP / f"{nom} ({k}).{e}", k + 1
        os.rename(temp, cible)
    return cible.name


def images_de(src, e):
    """Combien d'images compte ce volume. Une double page en est une seule : de quoi comparer, pas de quoi jurer."""
    return len(src) if e == "images" else sum(utile(n) and ext(n) in EXT_IMAGE for n in sommaire(src[0])) if e in ARCHIVES else 0


def preparer(chemins, o, tomes, numero, avance=lambda f, t: None, deja=(), depose=lambda d: None, juge=None, exigeant=0, suite=None, edition=None):
    """Prépare tous les fichiers d'un téléchargement et les dépose. Rend (déposés, problèmes).

    `deja` : ce qu'un essai précédent a déposé, à ne pas refaire. `depose` est prévenu à chaque fichier déposé.
    `juge` reçoit ce qui cloche dans un fichier : s'il répond vrai, le fichier n'est pas rangé.
    `exigeant` : 0 pour une version que tu as choisie, 1 pour une que Tomarr a choisie, 2 quand son nom ne prouve rien. Là, il faut qu'un de ses volumes se fasse reconnaître, sinon ils attendent ta réponse.
    `suite` : reçoit les chemins d'un lot pris pour un seul album, et rend la série dont ce sont les tomes, s'il la trouve.
    `edition` : reçoit {tome: nombre d'images} d'un lot de la série, et rend la liste des tomes de cette édition-là quand ce n'est pas celle qu'on attendait."""
    from . import ronde
    deja = {d["source"]: d for d in deja}
    chemins = [Path(p) for p in chemins]
    with tempfile.TemporaryDirectory(dir=dossier_temp()) as t:
        # Des livres rangés dans une archive : on l'ouvre d'abord.
        if o["genre"] in DESSINES or not any(ext(p) in (EXT_AUDIO if o["genre"] == "audio" else EXT_LIVRE) for p in chemins):
            chemins = deballer(chemins, o["genre"], t)
        lots = grouper([p for p in chemins if utile(p)], o, tomes)
        if not lots:
            raise Erreur("aucun livre reconnu dans ce téléchargement")
        if suite and len(lots) > 1 and (x := suite(["/".join((src[0].parent if e == "images" else src[0]).parts[-3:]) for _, _, e, src in lots])):
            (o, tomes), numero = x, None
            lots = grouper([p for p in chemins if utile(p)], o, tomes)
        if edition and o.get("est_serie") and len(pages := {n: p for n, chap, e, src in lots if n is not None and not chap and (p := images_de(src, e))}) > 2 and (x := edition(pages)):
            o, tomes = x
            lots = grouper([p for p in chemins if utile(p)], o, tomes)
        faits, soucis = [], []
        sur = exigeant < 2 or any(controle.preuve(src, e, o, tomes, infos_pour(o, tomes, numero if len(lots) == 1 and n is None else n, chap, src[0].name), chap)[0] == "oui" for n, chap, e, src in lots[:8])
        for k, (n, chap, e, src) in enumerate(lots):
            avance(k / len(lots), src[0].name)
            origine = os.path.join(src[0].parent.name, src[0].name)
            if origine in deja:
                faits.append(deja[origine]["nom"])
                continue
            seul = len(lots) == 1
            if seul and numero is not None:
                n, chap = numero, chap and o["genre"] == "webtoon"
            if not o.get("est_serie") and seul:
                n = o.get("numero")
            if not o.get("est_serie") and not seul and (ecrit := tome_ecrit(o["titre"])) and est_ce_livre(o, src[0].stem):
                n = ecrit[1]  # « 1Q84 Livre 2.epub », dans un lot des trois
            elif not seul and n is None or not seul and not o.get("serie") and not est_ce_livre(o, src[0].stem, 0.8):
                # Lot de livres différents : on ne colle pas les infos de l'un sur l'autre.
                m = {"titre_fiche": re.sub(r"\s+", " ", re.sub(r"[_.]+", " ", src[0].stem)).strip(), "nom": nom_sur(src[0].stem), "auteurs": [], "langue": "fr", "neutre": True}
            else:
                m = infos_pour(o, tomes, n, chap, src[0].name)
            tort, doute, dit = juge and not m.get("neutre") and controle.refus(src, e, o, tomes, m, chap), "", None
            if juge and not tort and not m.get("neutre") and o["genre"] in DESSINES:
                dit, pourquoi = controle.preuve(src, e, o, tomes, m, chap)
                tort = pourquoi if dit == "non" else None
                doute = "" if not exigeant else pourquoi if dit == "doute" else "" if sur or dit == "oui" else "rien dans ce fichier ne prouve que c'est la bonne série"
            if juge and not tort and not doute and not chap and not m.get("neutre"):
                doute = controle.autre_tome(src[0], e, o, tomes, m)
            if juge and not tort and not m.get("neutre") and ronde.refuse(src, e, o, m):
                tort = "c'est le fichier que tu as déjà refusé"
            if juge and not tort and not m.get("neutre") and (x := ronde.jumeau(src, e, o, m, chap, dit == "oui")):
                tort, doute = (x[0], doute) if x[1] else (None, doute or x[0])
            if tort:
                if juge(tort):
                    soucis.append(f"{src[0].name} n'a pas été rangé : {tort}")
                    continue
                soucis.append(f"{m['nom']}, à vérifier : {tort}")
            tmp = base.BOOKDROP / f".tomarr-{secrets.token_hex(8)}.part"
            try:
                if e == "audio":
                    f = "m4b" if len(src) > 1 or ext(src[0]) not in ("m4b", "m4a", "mp3", "opus") else ext(src[0])
                    if len(src) > 1 or f != ext(src[0]):
                        fusionner_audio(sorted(src, key=ordre), tmp, lambda x: avance((k + x) / len(lots), src[0].name))
                    else:
                        shutil.copyfile(src[0], tmp)
                    if not m.get("neutre"):
                        etiqueter_audio(tmp, m, pochette(m, src[0].parent if len(src) > 1 else None), f)
                elif e in ARCHIVES or e == "images":
                    f = "cbz"
                    for page, lisible in faire_cbz(src if e == "images" else src[0], tmp, m):
                        soucis.append(f"{m['nom']} : la page {page} est abîmée dans le torrent, " + ("elle s'affiche en partie" if lisible else "elle manque"))
                elif e in ("epub", "pdf") and not m.get("neutre"):
                    f = "cbz" if o["genre"] in DESSINES and base.lire("confort")["alleger"] and allege.en_cbz(src[0], tmp, lambda n: comicinfo(m, n)) else e
                    try:
                        if f == e:
                            (faire_epub if e == "epub" else faire_pdf)(src[0], tmp, m)
                    except Piege:
                        raise
                    except Erreur:
                        shutil.copyfile(src[0], tmp)  # mieux vaut le livre sans fiche que pas de livre
                        soucis.append(f"{m['nom']}.{e} : déposé sans fiche d'infos")
                else:
                    f = e
                    shutil.copyfile(src[0], tmp)
                faits.append(deposer(tmp, m["nom"], f))
                depose({"nom": faits[-1], "source": origine, "numero": m.get("numero"), "chapitre": bool(chap), **({"neutre": True} if m.get("neutre") else {}), **({"doute": doute} if doute else {})})
            except (Erreur, subprocess.TimeoutExpired) as err:
                soucis.append(f"{src[0].name} : {err if isinstance(err, Erreur) else 'trop long'}")
            except OSError as err:  # disque plein, droits : inutile d'insister sur les suivants
                raise Erreur(f"écriture impossible : {err.strerror or err}") from err
            except Exception as err:  # un livre illisible ne doit pas bloquer les autres
                journal.exception("préparation de %s", src[0].name)
                soucis.append(f"{src[0].name} : illisible ({type(err).__name__})")
            finally:
                if tmp.exists():
                    tmp.unlink()
        if not faits:
            raise Erreur(soucis[0] if soucis else "rien à déposer")
        return faits, soucis
