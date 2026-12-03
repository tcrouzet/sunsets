"""Build the English, read-only site served by GitHub Pages from docs/."""
from shutil import copyfile

from galerie import DOSSIER, Galerie, modele_public
from matrice import construire


def build(dossier):
    galerie = Galerie(dossier)
    rejets = galerie.lire_rejets()
    for photo in galerie.photos.values():
        if photo["chemin_photo"] not in rejets and not photo["publication"][2].startswith("https://"):
            raise ValueError(f'Missing public image URL: {photo["chemin_photo"]}')
    docs = dossier / "docs"
    docs.mkdir(exist_ok=True)
    web = dossier / "web"
    home = modele_public((web / "index.html").read_text(encoding="utf-8"))
    (docs / "index.html").write_text(home + "\n", encoding="utf-8")
    copyfile(web / "photos.js", docs / "photos.js")
    copyfile(web / "accueil.jpg", docs / "accueil.jpg")
    (docs / "galerie.html").write_text(galerie.page(False, publique=True), encoding="utf-8")
    for nom in ("matrice", "spirale"):
        page = construire(galerie, spirale=nom == "spirale", rejets=rejets, publique=True)
        (docs / (nom + ".html")).write_text(page, encoding="utf-8")
    (docs / ".nojekyll").touch()


if __name__ == "__main__":
    build(DOSSIER)
