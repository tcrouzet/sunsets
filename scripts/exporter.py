"""Assemble les photos dans l'ordre des cases de la page."""
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.error import HTTPError
from urllib.parse import quote, urlsplit
from urllib.request import urlopen

from PIL import Image, ImageOps

from galerie import COFFRE

TUILE = (320, 240)


def recadrer(source):
    with Image.open(source) as image:
        droite = ImageOps.exif_transpose(image)
        return ImageOps.fit(droite.convert("RGB"), TUILE, method=Image.Resampling.LANCZOS)


def assembler(photos, colonnes, lignes, cache=None):
    def charger(photo):
        chemin = COFFRE / photo["chemin_photo"]
        if cache is None or chemin.is_file():
            return recadrer(chemin)
        source = cache / photo["sha256"]
        if not source.exists():
            archive = "https://raw.githubusercontent.com/tcrouzet/md/main/" + quote(photo["chemin_photo"])
            try:
                reponse = urlopen(archive, timeout=30)
            except HTTPError as erreur:
                url = photo["image_url"]
                if erreur.code != 404 or (urlsplit(url).scheme, urlsplit(url).hostname) != ("https", "tcrouzet.com"):
                    raise
                erreur.close()
                reponse = urlopen(url, timeout=30)
            with reponse:
                contenu = reponse.read()
            # Deux cases peuvent partager une photo.
            with NamedTemporaryFile(dir=cache, delete=False) as fichier:
                fichier.write(contenu)
            Path(fichier.name).replace(source)
        return recadrer(source)

    largeur, hauteur = TUILE
    image = Image.new("RGB", (colonnes * largeur, lignes * hauteur))
    with ThreadPoolExecutor(max_workers=4) as pool:
        for i, tuile in enumerate(pool.map(charger, photos)):
            image.paste(tuile, (i % colonnes * largeur, i // colonnes * hauteur))
            tuile.close()
    return image


def enregistrer(image, cible, version):
    image.save(cible, format="JPEG", quality=90, comment=version.encode("ascii"))


if __name__ == "__main__":
    colonnes, lignes, chemins, version = json.load(sys.stdin)
    photos = [{"chemin_photo": chemin} for chemin in chemins]
    with assembler(photos, colonnes, lignes) as image:
        enregistrer(image, sys.stdout.buffer, version)
