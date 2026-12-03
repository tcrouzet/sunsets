"""Construit la matrice autonome à partir de la sélection courante."""
import base64
import hashlib
import html
import math
import os
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache, partial
from pathlib import Path

from visionneuse import STYLE, attributs_publication, publications_recentes, visionneuse

VERSION_RENDU = hashlib.sha256(b"".join(source.read_bytes() for source in (
    Path(__file__), Path(__file__).with_name("spirale.py"), Path(__file__).with_name("visionneuse.py")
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
    pixels = vignette(chemin, chemin.stat().st_mtime_ns)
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


def construire(galerie, spirale=False, rejets=None, publique=False):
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
                empreinte = hashlib.sha256(Path(entree[1]["chemin_photo"]).read_bytes()).digest()
                if empreinte in empreintes:
                    surplus -= 1
                    continue
                empreintes.add(empreinte)
            retenues.append(entree)
            if len(retenues) == capacite:
                break
        selection = retenues
        nombre = len(selection)
    largeur, hauteur = 4 * colonnes, 3 * lignes
    numeros = [None] * nombre
    with ThreadPoolExecutor(max_workers=4) as pool:
        if spirale and nombre:
            from spirale import organiser, parcours
            trajet = parcours(colonnes, lignes)
            selection = organiser(selection, colonnes, lignes, pool, trajet)
            for numero, case in enumerate(trajet, start=1):
                numeros[case] = numero
        tuiles = "\n".join(pool.map(partial(tuile, publique=publique), selection, numeros))
    commandes_tri = script_tri = ""
    if not publique:
        commandes_tri = f'''<div id="tri" hidden><p id="marge">{compteur}</p>
<button id="retirer" type="button" aria-describedby="marge">Remove this photo</button><span role="alert"></span></div>'''
        script_tri = '<script src="tri.js" defer></script>'
    return f'''<!doctype html>
<html lang="en">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{'Spiral · ' if spirale else ''}Sunsets · {nombre} photos</title>
<style>
* {{ box-sizing: border-box }}
body {{ margin: 0; height: 100vh; height: 100dvh; display: grid; place-items: center;
        background: white; color: #242424; font: 16px system-ui, sans-serif }}
main {{ width: min(100%, calc(100vh * {largeur} / {hauteur}));
        width: min(100%, calc(100dvh * {largeur} / {hauteur}));
        aspect-ratio: {largeur} / {hauteur}; display: grid; gap: 0;
        grid-template-columns: repeat({colonnes}, minmax(0, 1fr));
        grid-template-rows: repeat({lignes}, minmax(0, 1fr)); }}
main a {{ display: block; position: relative; min-width: 0; min-height: 0 }}
.numero {{ display: none }}
img {{ display: block; width: 100%; height: 100%; object-fit: cover }}
#apercu {{ position: fixed; z-index: 10; top: 50%; right: 1vw; transform: translateY(-50%);
           width: min(46vw, 840px); height: auto; max-height: 92vh; object-fit: contain; pointer-events: none }}
#apercu.gauche {{ left: 1vw; right: auto }}
#apercu[hidden] {{ display: none }}
a:focus-visible {{ outline: 2px solid white; outline-offset: -2px; position: relative }}
{STYLE}
button {{ font: inherit; cursor: pointer }}
#accueil, #plein-ecran {{ position: fixed; z-index: 20; top: max(8px, env(safe-area-inset-top)); height: 44px;
                         border: 0; border-radius: 6px; background: #171717cc; color: white }}
#accueil {{ left: max(8px, env(safe-area-inset-left)); display: grid; place-items: center;
           padding: 0 12px; text-decoration: none }}
#plein-ecran {{ right: max(8px, env(safe-area-inset-right)); width: 44px }}
#accueil:focus-visible, #plein-ecran:focus-visible {{ outline: 2px solid currentColor; outline-offset: -4px }}
#plein-ecran svg {{ display: block; margin: auto }}
#erreur-ecran:not(:empty) {{ position: fixed; z-index: 20; top: 56px; right: 8px;
                            padding: 6px 10px; background: #242424; color: white }}
#tri p {{ margin: 0 0 6px }}
#tri {{ padding: 0 12px 8px }}
</style>
<a id="accueil" href="index.html">Home</a>
<button id="plein-ecran" type="button" aria-label="Enter full screen" hidden>
<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">
<path/></svg></button><span id="erreur-ecran" role="status"></span>
{f'<main id="grille" aria-label="{nombre} sunsets">{tuiles}</main>' if nombre else '<p>The selection is empty.</p>'}
<img id="apercu" alt="" hidden>
{visionneuse(commandes_tri)}
{script_tri}
</html>'''


def page_web(galerie, nom):
    spirale = nom == "spirale.html"
    if spirale:
        from spirale import CHAMPS
    cible = galerie.dossier / "web" / nom
    rejets = galerie.lire_rejets()
    empreinte = hashlib.sha256(VERSION_RENDU + nom.encode())
    for identifiant, photo in galerie.photos.items():
        chemin = Path(photo["chemin_photo"])
        if str(chemin) not in rejets:
            etat = chemin.stat()
            empreinte.update(repr((identifiant, photo["légende"], photo.get("publication"),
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
