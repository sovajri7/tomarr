"""L'envoi d'un livre par e-mail, vers l'adresse d'une Kindle ou d'une PocketBook. L'admin règle le compte qui envoie."""
import re
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formatdate, make_msgid

from . import base

RE_ADRESSE = re.compile(r"[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+")
RE_LISEUSE = re.compile(r"@(free\.)?kindle\.(com|cn)$|@pbsync\.com$", re.I)  # des boîtes qui n'existent que pour recevoir des livres


class Erreur(Exception):
    pass


def reglages():
    return base.lire("courriel")


def pret():
    r = reglages()
    return bool(r["hote"] and r["de"])


def limite():
    """Le poids d'un livre qui passe : un e-mail gonfle d'un tiers ce qu'il transporte."""
    return int(reglages()["maxi"] * 1_000_000 / 1.38) - 60_000


def envoyer(a, sujet, texte, fichier=None, nom="", r=None):
    r = r or reglages()
    if not (r["hote"] and r["de"]):
        raise Erreur("L'envoi d'e-mails n'est pas encore réglé.")
    if not RE_ADRESSE.fullmatch(a or "") or not RE_ADRESSE.fullmatch(r["de"]):
        raise Erreur("Cette adresse e-mail n'est pas valable.")
    m = EmailMessage()
    m["From"], m["To"], m["Subject"], m["Date"], m["Message-ID"] = r["de"], a, " ".join(sujet.split())[:150], formatdate(localtime=False), make_msgid(domain=r["de"].split("@")[1])
    m.set_content(texte)
    if fichier:
        genre = {"epub": ("application", "epub+zip"), "pdf": ("application", "pdf")}.get(fichier.suffix[1:].lower(), ("application", "octet-stream"))
        m.add_attachment(fichier.read_bytes(), maintype=genre[0], subtype=genre[1], filename=nom)
    c = ssl.create_default_context()
    try:
        with (smtplib.SMTP_SSL(r["hote"], r["port"], timeout=60, context=c) if r["securite"] == "ssl" else smtplib.SMTP(r["hote"], r["port"], timeout=60)) as s:
            if r["securite"] == "starttls":
                s.starttls(context=c)
            if r["utilisateur"]:
                s.login(r["utilisateur"], r["mdp"])
            s.send_message(m)
    except smtplib.SMTPAuthenticationError:
        raise Erreur("Le serveur d'e-mails refuse ce nom ou ce mot de passe.")
    except smtplib.SMTPRecipientsRefused:
        raise Erreur("Le serveur d'e-mails refuse cette adresse.")
    except smtplib.SMTPSenderRefused:
        raise Erreur("Le serveur d'e-mails refuse l'expéditeur, ou trouve le livre trop lourd.")
    except smtplib.SMTPNotSupportedError:
        raise Erreur("Ce serveur ne connaît pas cette protection, essaie l'autre.")
    except (smtplib.SMTPException, UnicodeError) as e:
        raise Erreur("Le serveur d'e-mails refuse ce message." if getattr(e, "smtp_code", 0) else "Le serveur d'e-mails a coupé la conversation.")
    except ssl.SSLError:
        raise Erreur("La connexion protégée échoue. Vérifie le port et la protection.")
    except OSError:
        raise Erreur("Le serveur d'e-mails ne répond pas. Vérifie son adresse et son port.")
