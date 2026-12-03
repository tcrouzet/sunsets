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

VERSION_RENDU = hashlib.sha256(Path(__file__).read_bytes() + Path(__file__).with_name("spirale.py").read_bytes()).digest()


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
    article, date, image = (html.escape(valeur, quote=True)
                            for valeur in photo.get("publication", ("", "", "")))
    etiquette = f'<span class="numero">{numero}</span>' if numero is not None else ""
    cible = image if publique else chemin.as_uri()
    return (f'<a href="{cible}" data-id="{identifiant}" title="{titre}" '
            f'data-article="{article}" data-date="{date}" data-image="{image}">'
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
dialog {{ padding: 0; border: 0; background: #201d1a; color: white; max-width: 95vw }}
dialog::backdrop {{ background: #000c }}
dialog[open] {{ display: flex; flex-direction: column; max-height: 95dvh; overflow: auto }}
dialog img {{ width: auto; height: auto; min-height: 0; max-width: 94vw; max-height: 78vh; object-fit: contain; margin: auto }}
footer, #publication {{ flex: none }}
#publication {{ display: flex; align-items: baseline; flex-wrap: wrap; gap: 6px 16px; padding: 8px 12px 0 }}
#publication a {{ color: inherit }}
footer {{ display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 12px; padding: 8px 12px }}
button {{ font: inherit; cursor: pointer }}
#plein-ecran {{ position: fixed; z-index: 20; top: max(8px, env(safe-area-inset-top));
               right: max(8px, env(safe-area-inset-right)); width: 44px; height: 44px;
               border: 0; border-radius: 6px; background: #171717cc; color: white }}
#plein-ecran:focus-visible {{ outline: 2px solid currentColor; outline-offset: -4px }}
#plein-ecran svg {{ display: block; margin: auto }}
#erreur-ecran:not(:empty) {{ position: fixed; z-index: 20; top: 56px; right: 8px;
                            padding: 6px 10px; background: #242424; color: white }}
#tri p {{ margin: 0 0 6px }}
footer a {{ color: inherit }}
</style>
<button id="plein-ecran" type="button" aria-label="Enter full screen" hidden>
<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">
<path/></svg></button><span id="erreur-ecran" role="status"></span>
{f'<main aria-label="{nombre} sunsets">{tuiles}</main>' if nombre else '<p>The selection is empty. <a href="index.html">Home</a></p>'}
<img id="apercu" alt="" hidden>
<dialog aria-label="Enlarged photo"><img alt="">
<div id="publication"><span id="date-publication"></span>
<a id="article" target="_blank" rel="noopener" hidden>Read the article</a>
<a id="image-publiee" target="_blank" rel="noopener" hidden>Full-size image</a>
<span id="image-absente" hidden>Online image unavailable</span></div>
<footer><div id="tri" hidden><p id="marge">{compteur}</p>
<button id="retirer" type="button" aria-describedby="marge">Remove this photo</button></div>
<a href="index.html">Home</a><button id="fermer" autofocus>Close</button></footer><span role="alert"></span></dialog>
<script>
const grille = document.querySelector("main");
const detail = document.querySelector("dialog");
const retirer = document.querySelector("#retirer");
const message = detail.querySelector('[role="alert"]');
const enLigne = {'false' if publique else 'location.protocol === "http:" || location.protocol === "https:"'};
const apercu = document.querySelector("#apercu");
const pleinEcran = document.querySelector("#plein-ecran");
const erreurEcran = document.querySelector("#erreur-ecran");
function actualiserPleinEcran() {{
  const actif = Boolean(document.fullscreenElement);
  pleinEcran.setAttribute("aria-label", actif ? "Exit full screen" : "Enter full screen");
  pleinEcran.querySelector("path").setAttribute("d", actif
    ? "M3 8h5V3 M16 3v5h5 M21 16h-5v5 M8 21v-5H3"
    : "M3 9V3h6 M15 3h6v6 M21 15v6h-6 M9 21H3v-6");
  erreurEcran.textContent = "";
}}
if (document.fullscreenEnabled) {{
  actualiserPleinEcran();
  pleinEcran.hidden = false;
  document.addEventListener("fullscreenchange", actualiserPleinEcran);
  pleinEcran.onclick = async () => {{
    try {{
      if (document.fullscreenElement) await document.exitFullscreen();
      else await document.documentElement.requestFullscreen({{navigationUI: "hide"}});
    }} catch {{
      erreurEcran.textContent = "The browser could not switch screen mode.";
    }}
  }};
}}
let attente;
function masquerApercu() {{
  clearTimeout(attente);
  apercu.hidden = true;
  apercu.removeAttribute("src");
}}
let active;
if (enLigne && grille) {{
  for (const lien of grille.children) lien.href = "/photo/" + lien.dataset.id;
  document.querySelector("#tri").hidden = false;
}}
grille?.addEventListener("pointerover", event => {{
  const lien = event.target.closest("a");
  if (lien && lien.contains(event.relatedTarget)) return;
  masquerApercu();
  if (!lien || event.pointerType === "touch" || event.buttons || detail.open) return;
  attente = setTimeout(() => {{
    apercu.classList.toggle("gauche", event.clientX > innerWidth / 2);
    apercu.src = lien.href;
  }}, 120);
}});
apercu.onload = () => {{ apercu.hidden = !apercu.hasAttribute("src") || detail.open }};
grille?.addEventListener("pointerleave", masquerApercu);
window.addEventListener("blur", masquerApercu);
window.addEventListener("pageshow", event => {{
  if (enLigne && event.persisted) location.reload();
}});
document.addEventListener("keydown", event => {{
  if (event.key === "Escape") masquerApercu();
}});
grille?.addEventListener("click", event => {{
  const lien = event.target.closest("a");
  if (!lien || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
  event.preventDefault();
  masquerApercu();
  active = lien;
  detail.querySelector("img").src = lien.href;
  detail.querySelector("img").alt = lien.title;
  const {{article, date, image}} = lien.dataset;
  document.querySelector("#date-publication").textContent = date
    ? "Published on " + new Intl.DateTimeFormat("en-US", {{dateStyle: "long", timeZone: "UTC"}}).format(new Date(date))
    : "Publication date unavailable";
  for (const [selecteur, url] of [["#article", article], ["#image-publiee", image]]) {{
    const destination = document.querySelector(selecteur);
    destination.hidden = !url;
    if (url) destination.href = url;
    else destination.removeAttribute("href");
  }}
  document.querySelector("#image-absente").hidden = Boolean(image);
  message.textContent = "";
  detail.showModal();
}});
document.querySelector("#fermer").onclick = () => detail.close();
retirer.onclick = async () => {{
  const lien = active;
  retirer.disabled = true;
  try {{
    const r = await fetch("/rejeter/" + lien.dataset.id, {{method: "POST"}});
    if (!r.ok) throw new Error();
    location.reload();
  }} catch {{
    message.textContent = "Could not save your choice. Please try again.";
    retirer.disabled = false;
  }}
}};
</script></html>'''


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
