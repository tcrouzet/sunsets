"""Assemble les photos dans l'ordre des cases de la page."""
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import urlsplit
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
        url = photo["image_url"]
        if urlsplit(url).scheme != "https" or urlsplit(url).hostname != "tcrouzet.com":
            raise ValueError(f"Unknown photo URL: {url}")
        source = cache / photo["sha256"]
        if not source.exists():
            with urlopen(url, timeout=30) as reponse:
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
