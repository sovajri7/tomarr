"""Quand l'admin lui-même ne peut plus entrer. À lancer sur le serveur, là où tourne Tomarr :

    docker exec tomarr python -m tomarr.secours [nom]

Rend un lien d'une heure pour choisir un nouveau mot de passe. Il faut déjà avoir la main sur la machine : ce n'est pas une porte de plus."""
import sys

from . import base, comptes


def lien(nom=""):
    l = comptes.toutes()
    u = comptes.par_nom(nom) if nom else next((x for x in l if x["niveau"] >= 3 and x["actif"]), None)
    if not u:
        return None, [x["nom"] for x in l]
    return f"{base.lire('adresse') or 'http://ADRESSE-DE-TOMARR:7979'}/#/invitation/{comptes.inviter(None, pour=u['id'], duree=3600)}", [u["nom"]]


if __name__ == "__main__":
    a, noms = lien(" ".join(sys.argv[1:]))
    print(f"Pour {noms[0]}, pendant une heure :\n{a}" if a else "Aucun compte à ce nom. Il y a : " + ", ".join(noms) if noms else "Aucun compte pour l'instant : ouvre Tomarr, il te demandera d'en créer un.")
