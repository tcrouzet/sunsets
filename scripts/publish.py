"""Render the read-only Pages artifact from web/ and the photo catalogue."""
import base64
import re
import sys
from pathlib import Path
from shutil import copyfile

from galerie import DOSSIER, Galerie, modele_public
from matrice import construire
from spirale import couleur_catalogue


def publier_collection(galerie, sortie):
    rejets = galerie.lire_rejets()
    for entree in galerie.photos.items():
        photo = entree[1]
        try:
            couleur_catalogue(entree)
            jpeg = base64.b64decode(photo["thumbnail_jpeg"], validate=True)
            if not (jpeg.startswith(b"\xff\xd8") and jpeg.endswith(b"\xff\xd9") and
                    re.fullmatch(r"[a-f0-9]{64}", photo["sha256"]) and photo["légende"] and
                    photo["publication"][2].startswith("https://")):
                raise ValueError("Check the thumbnail, fingerprint, caption and public image URL")
        except (KeyError, ValueError) as erreur:
            raise ValueError(f'Incomplete catalogue entry for {photo["chemin_photo"]}: {erreur}') from erreur
    sortie.mkdir(parents=True, exist_ok=True)
    (sortie / "galerie.html").write_text(galerie.page(False, publique=True), encoding="utf-8")
    for nom in ("matrice", "spirale"):
        page = construire(galerie, spirale=nom == "spirale", rejets=rejets, publique=True)
        (sortie / (nom + ".html")).write_text(page, encoding="utf-8")


def build(dossier, sortie):
    publier_collection(Galerie(dossier, publique=True), sortie)
    publier_collection(Galerie(dossier, publique=True, matin=True), sortie / "morning")
    web = dossier / "web"
    home = modele_public((web / "index.html").read_text(encoding="utf-8"))
    (sortie / "index.html").write_text(home + "\n", encoding="utf-8")
    for nom in ("photos.js", "accueil.jpg", "social.jpg", "morning.jpg", "favicon.png"):
        copyfile(web / nom, sortie / nom)


if __name__ == "__main__":
    build(DOSSIER, Path(sys.argv[1]))
