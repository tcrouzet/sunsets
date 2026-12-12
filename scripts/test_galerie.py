import csv
import re
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from unittest.mock import Mock, patch

from galerie import DOSSIER, HOTE, Galerie, application, charger_publications
from spirale import calibrer, couleur, dominante, organiser, parcours


def requete(app, route, methode="GET", origine=f"http://{HOTE}"):
    reponse = Mock()
    corps = app({"HTTP_HOST": HOTE, "PATH_INFO": route, "REQUEST_METHOD": methode,
                 "HTTP_ORIGIN": origine}, reponse)
    try:
        return reponse.call_args.args[0], b"".join(corps)
    finally:
        if hasattr(corps, "close"):
            corps.close()


class TriPhotos(unittest.TestCase):
    def test_jours_voisins_du_carnet(self):
        from carnets import completer_jours_voisins

        pages = {
            "https://tcrouzet.com/dec/": ("Décembre 2025", "<h2>Mercredi 31</h2><p>Veille.</p>"),
            "https://tcrouzet.com/jan/": ("Janvier 2026", "<h2>Vendredi 2</h2><p>Deux.</p>"
                                          "<h2>Mercredi 7</h2><p>Sept.</p>"),
        }
        photos = [dict(entry_kind="day", entry_date=jour, entry_text=texte)
                  for jour, texte in (("2026-01-01", ""), ("2026-01-06", ""), ("2026-01-04", ""),
                                      ("2026-01-01", "Du jour."))]
        def page(url):
            titre, contenu = pages[url]
            return f'<h1 itemprop="headline">{titre}</h1><div itemprop="articleBody">{contenu}</div>'

        with closing(sqlite3.connect(":memory:")) as db, patch("carnets.page_publiee", side_effect=page):
            db.execute("CREATE TABLE posts(site, pub_date, title, url)")
            db.executemany("INSERT INTO posts VALUES ('tcrouzet', 1, ?, ?)",
                           [("Décembre 2025", "/dec/"), ("Janvier 2026", "/jan/")])
            completer_jours_voisins(photos, db)
        self.assertEqual([(p["entry_text"], p.get("text_date")) for p in photos],
                         [("Veille.", "2025-12-31"), ("Sept.", "2026-01-07"), ("", None), ("Du jour.", None)])
        self.assertEqual(photos[0]["text_url"], "https://tcrouzet.com/dec/")
        self.assertEqual(photos[0]["entry_date"], "2026-01-01")

    def test_passages_du_carnet(self):
        from carnets import associer, lire_article

        def image(nom, date_photo="2017-01"):
            return dict(chemin_photo=nom, image_url="/images/" + nom, photo_date=date_photo, article_url="/carnet/")

        def article(titre, contenu):
            return f'<h1 itemprop="headline">{titre}</h1><div itemprop="articleBody">{contenu}</div>'

        photos = [image(nom) for nom in ("soir.webp", "muet.webp", "couverture.webp", "inconnu.webp")]
        contenu = ('<p><img src="soir.webp"/><img src="couverture.webp" alt="2 décembre"/>'
                   '<img src="inconnu.webp"/></p><h2>Jeudi 1<sup>er</sup></h2><p>Veille.</p>'
                   '<h3>Vendredi 2, Balaruc</h3><p>Premier <em>paragraphe</em>.</p>'
                   '<p><img src="soir.webp"/></p><p>Deuxième &amp; dernier.</p>'
                   '<h2>Samedi 3</h2><p><img src="muet.webp"/></p><h2>Dimanche 4</h2><p>Lendemain.</p>')
        associer(article("Décembre 2016", contenu), photos)
        for p in (photos[0], photos[2]):
            self.assertEqual((p["entry_date"], p["entry_text"]), ("2016-12-02", "Premier paragraphe.\n\nDeuxième & dernier."))
        self.assertEqual((photos[1]["entry_kind"], photos[1]["entry_text"]), ("day", ""))
        self.assertEqual((photos[3]["entry_kind"], photos[3]["entry_text"]), ("cover", ""))

        archive = lire_article(article("Décembre 2016", contenu))
        publie = contenu.replace('<p><img src="soir.webp"/></p><p>Deuxième &amp; dernier.</p>', "")
        associer(article("Décembre 2016", publie), [photos[0]], archive)
        self.assertEqual((photos[0]["entry_date"], photos[0]["entry_text"]), ("2016-12-02", "Premier paragraphe."))

        associer(article("Un essai", '<p>Avant.</p><h2>Au bord du lac</h2><p><img src="soir.webp"/></p><p>Tout près.</p>'), photos[:1])
        self.assertEqual((photos[0]["entry_kind"], photos[0]["entry_text"]), ("article", "Tout près."))

    def test_dates_photo_et_mois_archive(self):
        from visionneuse import date_affichee, date_du_chemin, publications_recentes

        fichiers = ["2026/02/_i/2026-01-31-175842.webp", "2017/9/_i/20170831-2.webp",
                    "2025/2/_i/2025-02-30.webp", "2024/01/_i/IMG_8.webp"]
        dates = [date_du_chemin(p) for p in fichiers]
        self.assertEqual(dates, ["2026-01-31", "2017-08-31", "2025-02", "2024-01"])
        photos = [(p, {"photo_date": d}) for p, d in zip(fichiers, dates)]
        photos[-1][1]["publication"] = ("", "2026-03-01", "")
        self.assertEqual([date_affichee(p) for _, p in publications_recentes(photos)],
                         [("2026-03-01", "publication"), ("2026-01-31", "photo"),
                          ("2025-02", "archive"), ("2017-08-31", "photo")])

    def test_ordre_publication_et_visionneuse(self):
        from matrice import construire

        with tempfile.TemporaryDirectory() as temporaire:
            dossier = Path(temporaire)
            dates = ["2025-11-30", "", "2026-01-03", "2025-11-30"]
            with (dossier / "couchers-de-soleil.csv").open("w") as fichier:
                fichier.write("chemin_photo;légende;identification;publication_date;image_url;thumbnail_jpeg\n")
                for i, date in enumerate(dates):
                    image = dossier / f"{i}.jpg"
                    image.write_bytes(bytes([i]))
                    fichier.write(f"{image};Photo {i};Soir;{date};https://example.org/{i}.jpg;/9j/2Q==\n")
            app = Galerie(dossier)
            with patch("matrice.vignette", return_value=""):
                for publique in (False, True):
                    galerie = app.page(False, publique)
                    self.assertNotIn('id="selection"', galerie)
                    self.assertEqual(re.findall(r'class="rang">#(\d+)', galerie), ["1", "2", "3", "4"])
                    self.assertEqual(re.findall(r'<time datetime="([^"]+)"', galerie), [dates[2], dates[0], dates[3]])
                    self.assertIn('#4</span> · Publication date unavailable', galerie)
                    self.assertEqual(galerie.count('width="400" height="300"'), 4)
                    for page in (galerie, construire(app, publique=publique)):
                        self.assertEqual(re.findall(r'title="Photo (\d)"', page), ["2", "0", "3", "1"])
                        self.assertEqual(page.count('src="photos.js"'), 1)
                        self.assertEqual('src="tri.js"' in page, not publique)
                        dialogue = page.split("<dialog", 1)[1].split("</dialog>", 1)[0]
                        self.assertIn('aria-label="Close photo"', dialogue)
                        self.assertNotIn(">Home<", dialogue)
            for script in ("photos.js", "tri.js"):
                self.assertEqual(requete(app, "/" + script),
                                 ("200 OK", (DOSSIER / "web" / script).read_bytes()))

    def test_public_pages_use_online_images(self):
        from matrice import construire

        with tempfile.TemporaryDirectory() as temporaire:
            dossier = Path(temporaire)
            photo = dossier / "sunset.webp"
            url = "https://example.org/sunset.webp"
            (dossier / "couchers-de-soleil.csv").write_text(
                f"chemin_photo;légende;caption_en;identification;image_url;thumbnail_jpeg\n"
                f"{photo};Soir;Evening;Soir;{url};/9j/2Q==\n")
            app = Galerie(dossier, publique=True)
            page = construire(app, publique=True)
            for html in (page, app.page(False, publique=True)):
                self.assertIn(f'href="{url}"', html)
                self.assertIn('alt="Evening"', html)
                self.assertNotIn("file://", html)
                for edition in ('id="retirer"', 'id="marge"', 'type="checkbox"', '/rejeter/', '/retablir/', 'method: "POST"'):
                    self.assertNotIn(edition, html)

    def test_publications_et_copies(self):
        with tempfile.TemporaryDirectory() as temporaire:
            coffre = Path(temporaire)
            base = coffre / "posts.db"
            db = sqlite3.connect(base)
            db.executescript("""
                CREATE TABLE posts(site, path_md, url, pub_date, pub_date_str);
                INSERT INTO posts VALUES ('tcrouzet', 'un.md', '/billet/', 1, '2026-03-01T00:05:00+01:00');
                CREATE TABLE images_cache(media_source_path, data);
                INSERT INTO images_cache VALUES ('tcrouzet:un.webp',
                    '{"tcrouzet":{"url":"/max.webp","url_small":"/petite.webp"}}');
            """)
            db.close()
            photos = []
            for nom, contenu, note in [("un", b"ab", "un.md"), ("copie", b"ab", ""),
                                       ("autre", b"cd", ""), ("absente", b"ef", "un.md")]:
                fichier = coffre / (nom + ".webp")
                fichier.write_bytes(contenu)
                photos.append({"chemin_photo": str(fichier), "notes_relatives_au_coffre": note})
            charger_publications(photos, base, coffre)
            article = "https://tcrouzet.com/billet/"
            image = "https://tcrouzet.com/max.webp"
            self.assertEqual([p["publication"] for p in photos],
                             [(article, "2026-03-01", image), (article, "2026-03-01", image),
                              ("", "", ""), (article, "2026-03-01", "")])

    def test_compteur_retraits(self):
        with tempfile.TemporaryDirectory() as temporaire:
            dossier = Path(temporaire)
            catalogue = dossier / "couchers-de-soleil.csv"
            with catalogue.open("w", encoding="utf-8-sig", newline="") as fichier:
                ecrivain = csv.writer(fichier, delimiter=";")
                ecrivain.writerow(["chemin_photo", "légende", "identification"])
                for i in range(67):
                    photo = dossier / f"{i}.jpg"
                    photo.write_bytes(bytes([i]))
                    ecrivain.writerow([photo, "", "Soir"])
            app = Galerie(dossier)
            ids = iter(app.photos)
            with patch("matrice.vignette", return_value=""), patch("spirale.couleur", return_value=dominante([(100, 0, 0)])):
                for reste in (3, 2):
                    for route in ("/matrice.html", "/spirale.html"):
                        page = requete(app, route)[1].decode()
                        self.assertIn(f"{reste} removal", page)
                        self.assertIn("8 × 8 grid", page)
                        self.assertEqual(page.count('data-id="'), 64)
                        self.assertIn("Remove this photo", page)
                    identifiant = next(ids)
                    self.assertEqual(requete(app, f"/rejeter/{identifiant}", "POST")[0], "204 No Content")
                page = requete(Galerie(dossier), "/matrice.html")[1].decode()
                self.assertIn("8 × 8 grid", page)
                self.assertIn("1 removal left", page)
                self.assertNotIn(identifiant, page)

    def test_memes_photos_dans_les_deux_compositions(self):
        from matrice import composition

        app = Mock(serie="morning")
        app.photos = {str(i): {"chemin_photo": str(i), "sha256": str(i), "photo_date": f"2025-{i % 12 + 1:02d}-01"}
                      for i in range(461)}
        with patch("spirale.couleur_catalogue", return_value=dominante([(50, 90, 160)])):
            for nombre in (0, 1, 7, 67, 460, 461):
                with self.subTest(nombre=nombre):
                    rejets = set(list(app.photos)[nombre:])
                    matrice, spirale = (composition(app, mode, rejets, publique=True) for mode in (False, True))
                    ids = [identifiant for identifiant, _ in matrice[0]]
                    self.assertCountEqual(ids, [identifiant for identifiant, _ in spirale[0]])
                    self.assertFalse(rejets.intersection(ids))
                    for photos, colonnes, lignes, _, _ in (matrice, spirale):
                        self.assertEqual(len(photos), colonnes * lignes if nombre else 0)

    def test_calibration_csv(self):
        from matrice import tuile

        ciel_bleu = (40, 100, 190)
        horizon_orange = (255, 120, 0)
        mesure = dominante([ciel_bleu] * 8 + [horizon_orange] * 2)
        self.assertTrue(190 < mesure.teinte < 240)
        self.assertEqual(mesure.haut, ciel_bleu)
        with tempfile.TemporaryDirectory() as temporaire:
            dossier = Path(temporaire)
            photo = dossier / "soir.webp"
            photo.write_bytes(b"photo de test")
            catalogue = dossier / "couchers-de-soleil.csv"
            catalogue.write_text(f'chemin_photo;légende\n{photo};"Ciel; du soir"\n', encoding="utf-8-sig")
            with patch("spirale.analyser", return_value=mesure), patch("matrice.vignette", return_value="/9j/2Q=="):
                self.assertEqual(calibrer(catalogue), 1)
            with catalogue.open(encoding="utf-8-sig", newline="") as fichier:
                ligne = next(csv.DictReader(fichier, delimiter=";"))
            self.assertEqual(ligne["légende"], "Ciel; du soir")
            self.assertEqual(ligne["thumbnail_jpeg"], "/9j/2Q==")
            self.assertEqual(len(ligne["sha256"]), 64)
            with patch("matrice.vignette", side_effect=AssertionError("vignette déjà enregistrée")):
                self.assertIn("/9j/2Q==", tuile(("id", ligne)))
            with patch("spirale.analyser", side_effect=AssertionError("mesure déjà enregistrée")):
                self.assertEqual(couleur(("", ligne)), mesure)
            photo.write_bytes(b"autre contenu de photo")
            with patch("matrice.vignette", return_value="bmV3") as vignette:
                self.assertIn("base64,bmV3", tuile(("id", ligne)))
                vignette.assert_called_once()
            with patch("spirale.analyser", return_value=mesure) as analyser:
                couleur(("", ligne))
                analyser.assert_called_once()

    def test_actualisation_html(self):
        with tempfile.TemporaryDirectory() as temporaire:
            dossier = Path(temporaire)
            photo = dossier / "soir.jpg"
            photo.write_bytes(b"photo")
            (dossier / "couchers-de-soleil.csv").write_text(
                f"chemin_photo;légende;identification\n{photo};Soir;Soir\n", encoding="utf-8")
            app = Galerie(dossier)
            with patch("spirale.couleur", return_value=(0, 0, 0)), patch("matrice.vignette", return_value=""):
                page = requete(app, "/spirale.html")[1]
                cible = dossier / "web" / "spirale.html"
                modifiee = page.replace(b"<title>Spiral", b"<title>Nouvelle spirale")
                cible.write_bytes(modifiee)
                self.assertEqual(requete(app, "/spirale.html")[1], modifiee)
                app.choisir(str(photo), True)
                self.assertNotIn(b'data-id="', requete(app, "/spirale.html")[1])
                app.choisir(str(photo), False)
                self.assertIn(b'data-id="', requete(app, "/spirale.html")[1])

    def test_spirale_horaire_complete(self):
        directions = ((1, 0), (0, 1), (-1, 0), (0, -1))
        for lignes in range(1, 25):
            for colonnes in (lignes, lignes + 1):
                trajet = parcours(colonnes, lignes)
                pas = [(b % colonnes - a % colonnes, b // colonnes - a // colonnes)
                       for a, b in zip(trajet, trajet[1:])]
                attendus = []
                for bras in range(2 * colonnes):
                    attendus.extend([directions[bras % 4]] * (bras // 2 + 1))
                self.assertEqual(pas, attendus[:colonnes * lignes - 1])
                self.assertEqual(set(trajet), set(range(colonnes * lignes)))
        trajet = parcours(22, 22)
        bord = {p for p in trajet if p % 22 in (0, 21) or p // 22 in (0, 21)}
        self.assertEqual(set(trajet[-len(bord):]), bord)

    def test_coeur_sombre_centre(self):
        gris = [dominante([(v, v, v)]) for v in range(256)]
        photos = list(range(19 * 26))
        with patch("spirale.couleur", side_effect=lambda i: gris[min(i, 255)]), ThreadPoolExecutor(1) as pool:
            grille = organiser(photos, 19, 26, pool)
        coeur = {p for p, photo in enumerate(grille) if photo < 30}
        self.assertEqual(coeur, {y * 19 + x for y in range(10, 16) for x in range(7, 12)})

    def test_spirale(self):
        for colonnes, lignes in [(1, 1), (2, 3), (3, 3), (19, 26), (26, 19)]:
            trajet = parcours(colonnes, lignes)
            self.assertEqual(sorted(trajet), list(range(colonnes * lignes)))
            for a, b in zip(trajet, trajet[1:]):
                distance = abs(a % colonnes - b % colonnes) + abs(a // colonnes - b // colonnes)
                self.assertEqual(distance, 1)
        self.assertEqual(parcours(22, 22)[0], 10 * 22 + 10)
        spectre = [(0, 0, 0), (255, 0, 0), (255, 128, 0), (255, 255, 0),
                   (128, 255, 0), (0, 255, 0), (0, 255, 255), (0, 128, 255), (0, 0, 255)]
        with patch("spirale.couleur", side_effect=lambda rgb: dominante([rgb])), ThreadPoolExecutor(1) as pool:
            grille = organiser(spectre[::-1], 3, 3, pool)
        self.assertEqual([grille[p] for p in parcours(3, 3)], spectre)

    def test_spirale_thau_du_vert_sombre_au_bleu_clair(self):
        mesures = {
            "ombre": dominante([(12, 16, 20)]),
            "rive verte": dominante([(90, 130, 170), (45, 80, 35)]),
            "gris": dominante([(160, 160, 160)]),
            "lagune": dominante([(80, 150, 210)]),
            "ciel clair": dominante([(160, 210, 235)]),
            "brume bleue": dominante([(190, 225, 240)]),
        }
        with patch("spirale.couleur", side_effect=mesures.__getitem__), ThreadPoolExecutor(1) as pool:
            grille = organiser(list(reversed(mesures)), 3, 2, pool, serie="morning")
        self.assertEqual([grille[p] for p in parcours(3, 2)], list(mesures))

    def test_bleu_rose_apres_orange(self):
        mesures = {
            "noir": dominante([(0, 0, 0)]),
            "rouge": dominante([(157, 91, 97), (181, 91, 82)]),
            "orange": dominante([(240, 136, 35)]),
            "mauve": dominante([(133, 92, 123), (77, 38, 61)]),
            "ciel bicolore": dominante([(99, 98, 115), (161, 98, 78)]),
            "bleu": dominante([(70, 100, 200)]),
        }
        with patch("spirale.couleur", side_effect=mesures.__getitem__), ThreadPoolExecutor(1) as pool:
            grille = organiser(list(reversed(mesures)), 2, 3, pool)
        ordre = [grille[p] for p in parcours(2, 3)]
        # Sur cette grille étroite, le noir occupe la case réservée au centre.
        ordre.remove("noir")
        self.assertEqual(ordre[:2], ["rouge", "orange"])
        self.assertEqual(set(ordre[2:4]), {"mauve", "ciel bicolore"})
        self.assertEqual(ordre[-1], "bleu")

    def test_matrice_pleine(self):
        from matrice import construire

        with tempfile.TemporaryDirectory() as temporaire:
            app = Mock(serie="")
            app.lire_rejets.return_value = set()
            app.photos = {}
            for i, contenu in enumerate([b"A", b"A", b"B", b"C", b"D", b"E", b"F"]):
                fichier = Path(temporaire) / f"{i}.webp"
                fichier.write_bytes(contenu)
                app.photos[str(i)] = {"chemin_photo": str(fichier), "légende": ""}
            with patch("matrice.vignette", return_value=""):
                page = construire(app)
                with patch("spirale.couleur", return_value=dominante([(100, 0, 0)])):
                    spirale = construire(app, spirale=True)
        self.assertNotIn('<span class="numero">', page)
        for vue in (page, spirale):
            commandes = vue.split("<dialog", 1)[0]
            self.assertRegex(commandes, r'<a id="accueil" href="index.html" aria-label="Home"[^>]*><svg[^>]*>.*?</svg></a>')
            self.assertRegex(commandes, r'<a id="download"[^>]*aria-label="Download [^"]+"[^>]*><svg[^>]*>.*?</svg></a>')
        numeros = list(map(int, re.findall(r'<span class="numero">(\d+)</span>', spirale)))
        self.assertIn("grid-template-columns: repeat(3,", spirale)
        self.assertIn("grid-template-rows: repeat(2,", spirale)
        self.assertEqual([numeros[i] for i in parcours(3, 2)], list(range(1, 7)))
        self.assertIn("grid-template-columns: repeat(2,", page)
        self.assertIn("grid-template-rows: repeat(3,", page)
        self.assertEqual(page.count('data-id="'), 6)
        self.assertNotIn('data-id="1"', page)
        self.assertIn('data-id="6"', page)

    def test_accueil(self):
        from galerie import modele_public
        from urllib.parse import urljoin

        app = Galerie(DOSSIER)
        statut, accueil = requete(app, "/")
        self.assertEqual(statut, "200 OK")
        self.assertEqual(requete(app, "/index.html")[1], accueil)
        base = re.search(rb'<base href="([^"]+)"', accueil).group(1).decode()
        for adresse in ("file:///web/index.html", f"http://{HOTE}/paths/index.html"):
            self.assertEqual(urljoin(urljoin(adresse, base), "paths/spirale.html"), f"http://{HOTE}/paths/spirale.html")
        self.assertNotIn("<base", modele_public(accueil.decode()))
        self.assertIn(b'<h1>Polyptyques</h1>\n<p class="author"><a href="https://tcrouzet.com">Thierry Crouzet</a>', accueil)
        for lien in (b"matrice.html", b"spirale.html", b"galerie.html", b"rejets"):
            self.assertIn(b'href="' + lien + b'"', accueil)
        for lien in (b"matrice.html", b"spirale.html", b"galerie.html", b"rejets"):
            self.assertIn(b'href="morning/' + lien + b'"', accueil)
            self.assertIn(b'href="paths/' + lien + b'"', accueil)
        self.assertTrue(requete(app, "/morning.jpg")[1].startswith(bytes.fromhex("ffd8")))

    def test_tri_independant_des_collections(self):
        with tempfile.TemporaryDirectory() as temporaire:
            dossier = Path(temporaire)
            photo = dossier / "etang.webp"
            photo.write_bytes(b"photo de test")
            for catalogue in ("couchers-de-soleil.csv", "matins-de-thau.csv", "chemins-et-routes.csv"):
                (dossier / catalogue).write_text(f"chemin_photo;légende;identification\n{photo};Thau;Thau\n")
            identifiant = next(iter(Galerie(dossier).photos))
            app = application(dossier)
            self.assertEqual(requete(app, f"/morning/photo/{identifiant}"), ("200 OK", photo.read_bytes()))
            self.assertEqual(requete(app, f"/morning/rejeter/{identifiant}", "POST")[0], "204 No Content")
            app = application(dossier)
            self.assertEqual(requete(app, f"/paths/rejeter/{identifiant}", "POST")[0], "204 No Content")
            self.assertEqual(requete(app, f"/paths/retablir/{identifiant}", "POST")[0], "204 No Content")
            for route in ("/galerie.html", "/paths/galerie.html", "/morning/rejets"):
                self.assertIn(identifiant.encode(), requete(app, route)[1])
            self.assertNotIn(identifiant.encode(), requete(app, "/morning/galerie.html")[1])
            self.assertEqual(requete(app, f"/morning/retablir/{identifiant}", "POST")[0], "204 No Content")
            self.assertIn(identifiant.encode(), requete(app, "/morning/galerie.html")[1])

    def test_tri_persistant(self):
        with tempfile.TemporaryDirectory() as temporaire:
            dossier = Path(temporaire)
            catalogue = dossier / "couchers-de-soleil.csv"
            photos = [dossier / "été.webp", dossier / "autre.webp"]
            with catalogue.open("w", encoding="utf-8-sig", newline="") as fichier:
                ecrivain = csv.writer(fichier, delimiter=";")
                ecrivain.writerow(["chemin_photo", "légende", "identification"])
                for photo in photos:
                    photo.write_bytes(b"photo de test")
                    ecrivain.writerow([photo, "<soir>", "Soir documenté"])
            app = Galerie(dossier)
            identifiants = list(app.photos)
            photo = identifiants[0]
            self.assertEqual(requete(app, "/galerie.html")[1].count(b'data-id="'), 2)
            self.assertIn(b"&lt;soir&gt;", requete(app, "/galerie.html")[1])
            self.assertEqual(requete(app, f"/photo/{photo}"), ("200 OK", b"photo de test"))
            self.assertEqual(requete(app, f"/rejeter/{photo}", "POST", "http://ailleurs")[0], "403 Forbidden")
            self.assertEqual(requete(app, "/rejeter/inconnu", "POST")[0], "404 Not Found")
            self.assertFalse(app.fichier_rejets.exists())
            with ThreadPoolExecutor(2) as pool:
                codes = list(pool.map(lambda i: requete(app, f"/rejeter/{i}", "POST")[0], identifiants))
            self.assertEqual(codes, ["204 No Content"] * 2)
            app = Galerie(dossier)
            self.assertEqual(requete(app, f"/rejeter/{photo}", "POST")[0], "204 No Content")
            self.assertNotIn(b'data-id="', requete(app, "/galerie.html")[1])
            self.assertIn(b"The selection is empty.", requete(app, "/matrice.html")[1])
            self.assertEqual(requete(app, "/rejets")[1].count(b'data-id="'), 2)
            self.assertEqual(requete(app, f"/retablir/{photo}", "POST")[0], "204 No Content")
            self.assertIn(photo.encode(), requete(Galerie(dossier), "/galerie.html")[1])
            self.assertEqual(app.lire_rejets(), {str(photos[1])})
            with patch("matrice.vignette", return_value=""):
                statut, matrice = requete(app, "/matrice.html")
            self.assertEqual(statut, "200 OK")
            self.assertIn(b"aspect-ratio: 4 / 3", matrice)
            self.assertIn(photos[0].as_uri().encode(), matrice)
            self.assertNotIn(photos[1].as_uri().encode(), matrice)
            with patch("matrice.vignette", return_value=""), patch("spirale.couleur", return_value=(0, 0, 0)):
                statut, spirale = requete(app, "/spirale.html")
            self.assertEqual(statut, "200 OK")
            self.assertIn(photos[0].as_uri().encode(), spirale)
            self.assertNotIn(photos[1].as_uri().encode(), spirale)
            self.assertTrue(all(f.read_bytes() == b"photo de test" for f in photos))

    def test_catalogue_local(self):
        app = Galerie(DOSSIER)
        total = sum(requete(app, vue)[1].count(b'data-id="') for vue in ("/galerie.html", "/rejets"))
        self.assertEqual(total, len(app.photos))
        for photo in app.photos.values():
            self.assertTrue(Path(photo["chemin_photo"]).is_file())


if __name__ == "__main__":
    unittest.main()
