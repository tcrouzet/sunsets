"""Construit la matrice autonome à partir de la sélection courante."""
import base64
import hashlib
import html
import json
import math
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache, partial
from pathlib import Path
from string import Template

from galerie import chemin_portable, modele_collection
from spirale import signature
from visionneuse import STYLE, attributs_publication, publications_recentes, visionneuse

FICHIER_MODELE = Path(__file__).resolve().parents[1] / "web/grille.html"
MODELE = FICHIER_MODELE.read_text(encoding="utf-8")
VERSION_RENDU = hashlib.sha256(b"".join(source.read_bytes() for source in (
    FICHIER_MODELE, Path(__file__), Path(__file__).with_name("galerie.py"),
    Path(__file__).with_name("spirale.py"), Path(__file__).with_name("visionneuse.py")
))).digest()


@lru_cache(maxsize=1024)
def vignette(chemin, modification):
    with tempfile.TemporaryDirectory() as dossier:
        cible = Path(dossier) / "vignette.jpg"
        subprocess.run(["sips", "-Z", "144", "-s", "format", "jpeg",
                        "-s", "formatOptions", "70", chemin, "--out", str(cible)],
                       check=True, stdout=subprocess.DEVNULL)
        return base64.b64encode(cible.read_bytes()).decode("ascii")


def tuile(entree, numero=None, publique=False):
    identifiant, photo = entree
    chemin = Path(photo["chemin_photo"])
    titre = html.escape(photo["légende"] or chemin.name, quote=True)
    if publique:
        pixels = photo["thumbnail_jpeg"]
    else:
        etat = chemin.stat()
        pixels = photo.get("thumbnail_jpeg") if photo.get("source_calibration") == signature(etat) else None
        if not pixels:
            pixels = vignette(chemin, etat.st_mtime_ns)
    etiquette = f'<span class="numero">{numero}</span>' if numero is not None else ""
    cible = html.escape(photo["publication"][2], quote=True) if publique else chemin.as_uri()
    return (f'<a href="{cible}" data-id="{identifiant}" title="{titre}" '
            f'{attributs_publication(photo)}>'
            f'<img src="data:image/jpeg;base64,{pixels}" alt="{titre}">{etiquette}</a>')


def dimensions(disponible, spirale):
    if spirale:
        # La spirale classique complète successivement un carré n × n,
        # puis un rectangle de n + 1 colonnes sur n rangées.
        lignes = math.isqrt(disponible)
        colonnes = lignes + 1 if lignes * (lignes + 1) <= disponible else lignes
        return colonnes, lignes
    ideale = math.sqrt(disponible * 3 / 4)
    options = {max(1, math.floor(ideale)), math.ceil(ideale)}
    grilles = [(c, min(disponible // c, math.ceil(4 * c / 3))) for c in options]
    return max(grilles, key=lambda g: (g[0] * g[1], -abs(4 * g[0] - 3 * g[1])))


def composition(galerie, spirale=False, rejets=None, publique=False):
    serie = galerie.serie
    if rejets is None:
        rejets = galerie.lire_rejets()
    selection = [item for item in galerie.photos.items() if item[1]["chemin_photo"] not in rejets]
    if not spirale:
        selection = publications_recentes(selection)
    nombre = len(selection)
    colonnes, lignes = dimensions(max(1, nombre), spirale)
    capacite = colonnes * lignes
    minimum = nombre
    while minimum > capacite and dimensions(minimum - 1, spirale) == (colonnes, lignes):
        minimum -= 1
    marge = nombre - minimum
    unite = "removal" if marge == 1 else "removals"
    compteur = f"{marge} {unite} left before the {colonnes} × {lignes} grid changes."
    if nombre > capacite:
        empreintes = set()
        retenues = []
        surplus = nombre - capacite
        for entree in selection:
            if surplus:
                photo = entree[1]
                if publique:
                    empreinte = photo["sha256"]
                else:
                    chemin = Path(photo["chemin_photo"])
                    empreinte = photo.get("sha256")
                    if not empreinte or photo.get("source_calibration") != signature(chemin.stat()):
                        empreinte = hashlib.sha256(chemin.read_bytes()).hexdigest()
                if empreinte in empreintes:
                    surplus -= 1
                    continue
                empreintes.add(empreinte)
            retenues.append(entree)
            if len(retenues) == capacite:
                break
        selection = retenues
        nombre = len(selection)
    numeros = [None] * nombre
    if spirale and nombre:
        from spirale import organiser, parcours
        trajet = parcours(colonnes, lignes)
        with ThreadPoolExecutor(max_workers=4) as pool:
            selection = organiser(selection, colonnes, lignes, pool, trajet, catalogue=publique, serie=serie)
        for numero, case in enumerate(trajet, start=1):
            numeros[case] = numero
    return selection, colonnes, lignes, numeros, compteur


def version_composition(selection, colonnes, lignes):
    empreinte = hashlib.sha256(f"{colonnes}x{lignes}".encode())
    for _, photo in selection:
        chemin = Path(photo["chemin_photo"])
        etat = signature(chemin.stat()) if chemin.is_absolute() and chemin.exists() else photo.get("source_calibration", "")
        empreinte.update(repr((chemin_portable(chemin), etat)).encode())
    return empreinte.hexdigest()


def construire(galerie, spirale=False, rejets=None, publique=False, disposition=None):
    serie = galerie.serie
    selection, colonnes, lignes, numeros, compteur = disposition or composition(galerie, spirale, rejets, publique)
    nombre = len(selection)
    nom = "spirale" if spirale else "matrice"
    fichier = nom + ".jpg"
    if not publique:
        fichier += "?v=" + version_composition(selection, colonnes, lignes)
    titre = "Spiral" if spirale else "Matrix"
    collection = modele_collection("{{collection}}", serie)
    download = (f'<a id="download" href="{fichier}" download="{collection}-{titre}.jpg" '
                f'aria-label="Download {collection} {titre} as JPEG" title="Download JPEG">'
                '<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
                'stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
                '<path d="M12 3v12m-5-5 5 5 5-5M4 16v5h16v-5"/></svg></a>') if nombre else ""
    with ThreadPoolExecutor(max_workers=4) as pool:
        tuiles = "\n".join(pool.map(partial(tuile, publique=publique), selection, numeros))
    commandes_tri = script_tri = ""
    if not publique:
        commandes_tri = f'''<div id="tri" hidden><p id="marge">{compteur}</p>
<button id="retirer" type="button" aria-describedby="marge">Remove this photo</button><span role="alert"></span></div>'''
        script_tri = modele_collection('<script src="{{racine}}tri.js" defer></script>', serie)
    grille = (f'<main id="grille" aria-label="{nombre} photos">{tuiles}</main>' if nombre
              else '<p>The selection is empty.</p>')
    return Template(modele_collection(MODELE, serie)).substitute(vue=titre, page=nom + ".html",
                             prefixe="Spiral · " if spirale else "", nombre=nombre, grille=grille,
                             download=download, largeur=4 * colonnes, hauteur=3 * lignes, colonnes=colonnes, lignes=lignes,
                             STYLE=STYLE, dialogue=visionneuse(commandes_tri, "../" if serie else ""), script_tri=script_tri)


def telecharger(galerie, nom, version):
    selection, colonnes, lignes, _, _ = composition(galerie, spirale=nom == "spirale.jpg")
    if not selection:
        return "404 Not Found", b"The selection is empty."
    actuelle = version_composition(selection, colonnes, lignes)
    if version and version != actuelle:
        return "409 Conflict", b"The selection has changed. Reload the page to download it."
    cible = galerie.dossier / "_site" / galerie.serie / nom
    if cible.is_file():
        with cible.open("rb") as fichier:
            entete = fichier.read(512)
            if b"\xff\xfe\x00B" + actuelle.encode() in entete:
                return "200 OK", entete + fichier.read()
    chemins = [photo["chemin_photo"] for _, photo in selection]
    python = Path(__file__).resolve().parents[1] / "_venv/bin/python"
    rendu = subprocess.run([str(python) if python.exists() else sys.executable,
                            str(Path(__file__).with_name("exporter.py"))],
                           input=json.dumps([colonnes, lignes, chemins, actuelle]).encode(),
                           stdout=subprocess.PIPE, check=True)
    return "200 OK", rendu.stdout


def page_web(galerie, nom):
    spirale = nom == "spirale.html"
    if spirale:
        from spirale import CHAMPS
    cible = galerie.dossier / "web" / (f"_{galerie.serie}-{nom}" if galerie.serie else nom)
    rejets = galerie.lire_rejets()
    empreinte = hashlib.sha256(VERSION_RENDU + nom.encode())
    for identifiant, photo in galerie.photos.items():
        chemin = Path(photo["chemin_photo"])
        if str(chemin) not in rejets:
            etat = chemin.stat()
            empreinte.update(repr((identifiant, photo["légende"], attributs_publication(photo),
                                   etat.st_mtime_ns, etat.st_size)).encode())
            if spirale:
                empreinte.update(repr(tuple(photo.get(k) for k in CHAMPS)).encode())
    marque = f"<!-- selection {empreinte.hexdigest()} -->\n".encode()
    try:
        with cible.open("rb") as fichier:
            debut = fichier.readline()
            if fichier.readline() == marque:
                return debut + marque + fichier.read()
    except FileNotFoundError:
        pass

    page = construire(galerie, spirale=spirale, rejets=rejets).encode()
    debut, reste = page.split(b"\n", 1)
    page = debut + b"\n" + marque + reste
    cible.parent.mkdir(exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=cible.parent, delete=False) as fichier:
        fichier.write(page)
    os.replace(fichier.name, cible)
    return page


if __name__ == "__main__":
    from galerie import DOSSIER, Galerie

    galerie = Galerie(DOSSIER)
    for nom in ("matrice.html", "spirale.html"):
        page_web(galerie, nom)
        print(DOSSIER / "web" / nom)
