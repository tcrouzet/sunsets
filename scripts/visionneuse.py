"""Shared photo dialog for the gallery, matrix and spiral."""
import re
from datetime import date
from html import escape
from pathlib import Path
from carnets import CHAMPS_CARNET


def date_du_chemin(chemin):
    chemin = Path(chemin)
    jour = re.search(r"(?<![A-Za-z0-9])((?:19|20)\d{2})([-_]?)"
                     r"(\d{2})\2(\d{2})(?!\d)", chemin.stem)
    if jour:
        try:
            return date(int(jour[1]), int(jour[3]), int(jour[4])).isoformat()
        except ValueError:
            pass
    for dossier in chemin.parents:
        if re.fullmatch(r"(?:19|20)\d{2}", dossier.parent.name) and re.fullmatch(r"0?[1-9]|1[0-2]", dossier.name):
            return f"{dossier.parent.name}-{int(dossier.name):02}"
    return ""


def date_affichee(photo):
    publication = photo.get("publication", ("", "", ""))[1]
    if publication:
        return publication, "publication"
    valeur = photo.get("photo_date", "")
    return valeur, "archive" if len(valeur) == 7 else "photo"


def publications_recentes(entrees):
    return sorted(entrees, key=lambda entree: date_affichee(entree[1])[0], reverse=True)


def attributs_publication(photo):
    article, _, image = photo.get("publication", ("", "", ""))
    valeur, source = date_affichee(photo)
    contexte = " ".join(f'data-{champ.replace("_", "-")}="{escape(photo.get(champ, ""), quote=True)}"'
                        for champ in ("photo_date", *CHAMPS_CARNET))
    return (f'data-article="{escape(article, quote=True)}" data-date="{escape(valeur, quote=True)}" '
            f'data-date-source="{source}" data-image="{escape(image, quote=True)}" {contexte}')


STYLE = """
dialog { padding: 0; border: 0; background: #201d1a; color: white; max-width: 95vw; max-height: 95dvh; overflow: auto }
dialog::backdrop { background: #000c }
#photo-cadre { position: relative; width: fit-content; margin: auto }
#photo-cadre img { display: block; width: auto; height: auto; aspect-ratio: auto; max-width: 94vw; max-height: 78dvh; object-fit: contain }
#fermer { position: absolute; top: 4px; right: 4px; width: 44px; height: 44px; padding: 0; border: 0;
          border-radius: 50%; background: #171717cc; color: white; font: 28px/1 system-ui, sans-serif; cursor: pointer }
#fermer:focus-visible { outline: 2px solid white; outline-offset: -3px }
#publication { display: flex; align-items: baseline; flex-wrap: wrap; gap: 6px 16px; padding: 8px 12px }
#publication a, #lien-carnet { color: inherit }
#carnet { box-sizing: border-box; max-width: 70ch; margin: 0 auto; padding: 8px 16px 16px }
#carnet h2 { margin: 4px 0; font: 1.15rem/1.4 Georgia, serif }
#texte-carnet { white-space: pre-line; font: 1rem/1.55 Georgia, serif; overflow-wrap: anywhere }
"""


def visionneuse(commandes="", racine=""):
    return """<dialog aria-label="Enlarged photo">
<div id="photo-cadre"><img alt=""><button id="fermer" type="button" aria-label="Close photo" autofocus>×</button></div>
<div id="publication"><span id="date-photo" hidden></span><span id="date-publication"></span>
<a id="article" target="_blank" rel="noopener" hidden>Read the article</a>
<a id="image-publiee" target="_blank" rel="noopener" hidden>Full-size image</a>
<span id="image-absente" hidden>Online image unavailable</span></div>
""" + commandes + f"""<div id="carnet" hidden>
<span id="source-carnet"></span><h2 id="titre-carnet" lang="fr"></h2>
<p id="date-extrait" hidden></p><div id="texte-carnet"></div>
<a id="lien-carnet" target="_blank" rel="noopener" hidden>Read the journal</a></div></dialog>
<script src="{racine}photos.js" defer></script>"""
