"""Shared photo dialog for the gallery, matrix and spiral."""
from html import escape


def publications_recentes(entrees):
    return sorted(entrees, key=lambda entree: entree[1].get("publication", ("", "", ""))[1], reverse=True)


def attributs_publication(photo):
    article, date, image = (escape(valeur, quote=True) for valeur in photo.get("publication", ("", "", "")))
    return f'data-article="{article}" data-date="{date}" data-image="{image}"'


STYLE = """
dialog { padding: 0; border: 0; background: #201d1a; color: white; max-width: 95vw; max-height: 95dvh; overflow: auto }
dialog::backdrop { background: #000c }
#photo-cadre { position: relative; width: fit-content; margin: auto }
#photo-cadre img { display: block; width: auto; height: auto; aspect-ratio: auto; max-width: 94vw; max-height: 78dvh; object-fit: contain }
#fermer { position: absolute; top: 4px; right: 4px; width: 44px; height: 44px; padding: 0; border: 0;
          border-radius: 50%; background: #171717cc; color: white; font: 28px/1 system-ui, sans-serif; cursor: pointer }
#fermer:focus-visible { outline: 2px solid white; outline-offset: -3px }
#publication { display: flex; align-items: baseline; flex-wrap: wrap; gap: 6px 16px; padding: 8px 12px }
#publication a { color: inherit }
"""


def visionneuse(commandes=""):
    return """<dialog aria-label="Enlarged photo">
<div id="photo-cadre"><img alt=""><button id="fermer" type="button" aria-label="Close photo" autofocus>×</button></div>
<div id="publication"><span id="date-publication"></span>
<a id="article" target="_blank" rel="noopener" hidden>Read the article</a>
<a id="image-publiee" target="_blank" rel="noopener" hidden>Full-size image</a>
<span id="image-absente" hidden>Online image unavailable</span></div>
""" + commandes + """</dialog>
<script src="photos.js" defer></script>"""
