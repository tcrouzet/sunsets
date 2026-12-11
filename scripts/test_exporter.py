import re
import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import call, patch
from urllib.error import HTTPError

from PIL import Image

from exporter import assembler
from galerie import Galerie
from matrice import construire, telecharger


class ExportJPEG(unittest.TestCase):
    def test_cases_et_rejet(self):
        with tempfile.TemporaryDirectory() as temporaire:
            dossier = Path(temporaire)
            couleurs = [(224, 0, 0), (0, 224, 0), (0, 0, 224), (224, 224, 0)]
            lignes = ["chemin_photo;légende;identification;publication_date"]
            for i, couleur in enumerate(couleurs):
                chemin = dossier / f"{i}.png"
                Image.new("RGB", (18, 12), couleur).save(chemin)
                lignes.append(f"{chemin};Photo {i};Photo;2026-03-0{i + 1}")
            (dossier / "couchers-de-soleil.csv").write_text("\n".join(lignes))
            galerie = Galerie(dossier)
            with patch("matrice.vignette", return_value=""):
                page = construire(galerie)
            version = re.search(r'href="matrice.jpg\?v=([a-f0-9]+)"', page)[1]
            statut, jpeg = telecharger(galerie, "matrice.jpg", version)
            self.assertEqual(statut, "200 OK")
            with Image.open(BytesIO(jpeg)) as image:
                self.assertEqual(image.size, (640, 480))
                for i, couleur in enumerate(reversed(couleurs)):
                    pixel = image.getpixel((160 + i % 2 * 320, 120 + i // 2 * 240))
                    self.assertLessEqual(max(abs(a - b) for a, b in zip(pixel, couleur)), 2)
            galerie.choisir(str(chemin), True)
            self.assertEqual(telecharger(galerie, "matrice.jpg", version)[0], "409 Conflict")
            with Image.open(BytesIO(telecharger(galerie, "matrice.jpg", "")[1])) as image:
                self.assertEqual(image.getpixel((160, 120))[2], 224)
            for photo in galerie.photos.values():
                galerie.choisir(photo["chemin_photo"], True)
            self.assertNotIn('id="download"', construire(galerie))
            self.assertEqual(telecharger(galerie, "matrice.jpg", "")[0], "404 Not Found")

    def test_original_en_ligne_sans_coffre(self):
        contenu = BytesIO()
        Image.new("RGB", (24, 18), "red").save(contenu, format="WEBP")
        webp = contenu.getvalue()
        contenu.seek(0)
        photo = dict(chemin_photo="2026/12/_i/étang au jour.webp", image_url="https://tcrouzet.com/image.webp", sha256="a"*64)
        with tempfile.TemporaryDirectory() as cache, patch("exporter.urlopen", return_value=contenu) as requete:
            for _ in range(2):
                with assembler([photo], 1, 1, Path(cache)) as image:
                    self.assertGreater(image.getpixel((160, 120))[0], 250)
            archive = "https://raw.githubusercontent.com/tcrouzet/md/main/2026/12/_i/%C3%A9tang%20au%20jour.webp"
            requete.assert_called_once_with(archive, timeout=30)

        absent = HTTPError(archive, 404, "Not Found", {}, None)
        with tempfile.TemporaryDirectory() as cache, patch("exporter.urlopen", side_effect=[absent, BytesIO(webp)]) as requete:
            with assembler([photo], 1, 1, Path(cache)) as image:
                self.assertGreater(image.getpixel((160, 120))[0], 250)
            self.assertEqual(requete.call_args_list, [call(archive, timeout=30), call(photo["image_url"], timeout=30)])
