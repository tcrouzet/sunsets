"""Render the read-only Pages artifact from web/ and the photo catalogue."""
import base64
import re
import sys
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory

from PIL import Image, ImageOps

from exporter import assembler, enregistrer
from galerie import COLLECTIONS, DOSSIER, Galerie, modele_public
from matrice import composition, construire, version_composition
from spirale import couleur_catalogue


def publier_collection(galerie, sortie, cache):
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
        spirale = nom == "spirale"
        disposition = composition(galerie, spirale, rejets, publique=True)
        page = construire(galerie, spirale, publique=True, disposition=disposition)
        selection, colonnes, lignes, _, _ = disposition
        if selection:
            photos = [photo for _, photo in selection]
            with assembler(photos, colonnes, lignes, cache) as image:
                with TemporaryDirectory(dir=sortie) as temporaire:
                    provisoire = Path(temporaire) / (nom + ".jpg")
                    enregistrer(image, provisoire, version_composition(selection, colonnes, lignes))
                    provisoire.replace(sortie / provisoire.name)
                if spirale:
                    ImageOps.fit(image, (1200, 630), method=Image.Resampling.LANCZOS).save(sortie / "cover.jpg", quality=86)
                print(f"{galerie.serie or 'sunsets'}/{nom}.jpg · {image.width} × {image.height}", flush=True)
        else:
            (sortie / (nom + ".jpg")).unlink(missing_ok=True)
        if spirale and not selection:
            Image.new("RGB", (1200, 630), "#f7f5ef").save(sortie / "cover.jpg")
        (sortie / (nom + ".html")).write_text(page, encoding="utf-8")


def build(dossier, sortie):
    with TemporaryDirectory() as temporaire:
        for serie in COLLECTIONS:
            publier_collection(Galerie(dossier, publique=True, serie=serie), sortie / serie, Path(temporaire))
    web = dossier / "web"
    with Image.open(web / "favicon.png") as icone:
        icone.save(sortie / "favicon.ico", sizes=[(n, n) for n in (16, 32, 48, 64)])
    home = modele_public((web / "index.html").read_text(encoding="utf-8"))
    (sortie / "index.html").write_text(home + "\n", encoding="utf-8")
    for nom in ("photos.js", "accueil.jpg", "social.jpg", "morning.jpg", "paths.jpg", "favicon.png"):
        copyfile(web / nom, sortie / nom)


if __name__ == "__main__":
    build(DOSSIER, Path(sys.argv[1]))
