#!/usr/bin/env python3
"""Galerie locale de tri des sunsets."""
import csv
import hashlib
import html
import mimetypes
import os
import sqlite3
import sys
import tempfile
import webbrowser
from collections import defaultdict
from contextlib import closing
from pathlib import Path
from socketserver import ThreadingMixIn
from threading import Lock
from urllib.parse import parse_qs
from wsgiref.simple_server import WSGIServer, make_server
from wsgiref.util import FileWrapper

from visionneuse import STYLE, attributs_publication, date_affichee, date_du_chemin, publications_recentes, visionneuse

SCRIPTS = Path(__file__).resolve().parent
DOSSIER = SCRIPTS.parent
WEB = DOSSIER / "web"
PORT = 8765
HOTE = f"127.0.0.1:{PORT}"
BASE_PUBLICATIONS = Path("../NoMoreWordPress/_temp/posts.db")
COFFRE = Path.home() / "Documents/ObsidianLocal/text/tcrouzet"
COLLECTIONS = {
    "": ("couchers-de-soleil.csv", "rejets.csv"),
    "morning": ("matins-de-thau.csv", "rejets-matin.csv"),
    "paths": ("chemins-et-routes.csv", "rejets-chemins.csv"),
}


def legendes_anglaises():
    with (DOSSIER / "captions.en.tsv").open(encoding="utf-8") as fichier:
        return dict(csv.reader(fichier, delimiter="\t"))


def modele_public(modele):
    return "\n".join(ligne for ligne in modele.splitlines() if " data-local" not in ligne)


def modele_collection(modele, serie):
    titre = {"": "Sunsets", "morning": "Thau", "paths": "Paths"}[serie]
    accueil = ('<a id="accueil" href="{{racine}}index.html" aria-label="Home" title="Home">'
               '<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
               'stroke-width="2" stroke-linejoin="round" stroke-linecap="round" aria-hidden="true">'
               '<path d="m3 10 9-7 9 7M5 9v12h5v-7h4v7h5V9"/></svg></a>')
    return (modele.replace("{{accueil}}", accueil).replace("{{collection}}", titre)
            .replace("{{racine}}", "../" if serie else "")
            .replace("{{serie}}", serie + "/" if serie else "")
            .replace("{{apercu}}", (serie + "/" if serie else "") + "cover.jpg"))


def chemin_portable(chemin):
    p = Path(chemin)
    return str(p.relative_to(COFFRE)) if p.is_relative_to(COFFRE) else str(p)


def charger_publications(photos, base, coffre):
    if not base.is_file():
        return
    with closing(sqlite3.connect(base.as_uri() + "?mode=ro", uri=True)) as db:
        articles = {note: (url, (date or "")[:10]) for note, url, date in db.execute(
            "SELECT path_md, url, pub_date_str FROM posts WHERE site = 'tcrouzet' AND pub_date > 0")}
        images = dict(db.execute(
            "SELECT media_source_path, json_extract(data, '$.tcrouzet.url') FROM images_cache "
            "WHERE media_source_path LIKE 'tcrouzet:%'"))

    def url_publique(chemin):
        return "https://tcrouzet.com" + chemin if chemin and chemin.startswith("/") else ""

    publiees = defaultdict(list)
    orphelines = []
    for photo in photos:
        chemin = Path(photo["chemin_photo"])
        if not chemin.is_relative_to(coffre):
            continue
        url, date = articles.get(photo.get("notes_relatives_au_coffre"), ("", ""))
        image = images.get(f"tcrouzet:{chemin.relative_to(coffre)}")
        precedente = photo.get("publication", ("", "", ""))
        photo["publication"] = (url_publique(url) or precedente[0], date or precedente[1],
                                url_publique(image) or precedente[2])
        if url and image:
            publiees[chemin.stat().st_size].append(photo)
        elif not url and not image:
            orphelines.append(photo)

    for photo in orphelines:
        chemin = Path(photo["chemin_photo"])
        for autre in publiees.get(chemin.stat().st_size, ()):
            if chemin.read_bytes() == Path(autre["chemin_photo"]).read_bytes():
                photo["publication"] = autre["publication"]
                break


class Galerie:
    def __init__(self, dossier, publique=False, serie=""):
        self.serie = serie
        catalogue, rejets = COLLECTIONS[serie]
        self.dossier = dossier
        self.racine = Path() if publique else COFFRE
        legendes = {} if publique else legendes_anglaises()
        self.fichier_rejets = dossier / rejets
        self.verrou = Lock()
        with (dossier / catalogue).open(encoding="utf-8-sig", newline="") as fichier:
            self.photos = {}
            for ligne in csv.DictReader(fichier, delimiter=";"):
                ligne["photo_date"] = ligne.get("photo_date") or date_du_chemin(ligne["chemin_photo"])
                chemin = str(self.racine / ligne["chemin_photo"])
                ligne["chemin_photo"] = chemin
                ligne["légende"] = ligne["caption_en"] if publique else legendes.get(ligne["légende"], ligne["légende"])
                ligne["publication"] = tuple(ligne.get(k, "") for k in ("article_url", "publication_date", "image_url"))
                self.photos[hashlib.sha256(chemin.encode()).hexdigest()] = ligne
        if not publique:
            charger_publications(self.photos.values(), dossier / BASE_PUBLICATIONS, COFFRE)

    def lire_rejets(self):
        try:
            fichier = self.fichier_rejets.open(encoding="utf-8-sig", newline="")
        except FileNotFoundError:
            return set()
        with fichier:
            lecteur = csv.DictReader(fichier)
            if lecteur.fieldnames != ["chemin_photo"]:
                raise ValueError("En-tête de rejets.csv illisible.")
            return {str(self.racine / ligne["chemin_photo"]) for ligne in lecteur}

    def choisir(self, chemin, rejeter):
        with self.verrou:
            rejets = self.lire_rejets()
            if (chemin in rejets) == rejeter:
                return
            if rejeter:
                rejets.add(chemin)
            else:
                rejets.remove(chemin)
            with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8-sig", newline="",
                                             dir=self.fichier_rejets.parent, delete=False) as fichier:
                temporaire = Path(fichier.name)
                try:
                    ecrivain = csv.writer(fichier)
                    ecrivain.writerow(["chemin_photo"])
                    ecrivain.writerows((chemin_portable(p),) for p in sorted(rejets))
                    fichier.flush()
                    os.fsync(fichier.fileno())
                except BaseException:
                    temporaire.unlink(missing_ok=True)
                    raise
            try:
                temporaire.replace(self.fichier_rejets)
            finally:
                temporaire.unlink(missing_ok=True)

    def page(self, rejetees, publique=False):
        rejets = self.lire_rejets()
        cartes = []
        nombre_rejets = 0
        for identifiant, photo in publications_recentes(self.photos.items()):
            chemin = Path(photo["chemin_photo"])
            rejetee = str(chemin) in rejets
            nombre_rejets += rejetee
            if rejetee != rejetees:
                continue
            titre = html.escape(photo["légende"] or chemin.name, quote=True)
            url = html.escape(photo["publication"][2], quote=True) if publique else f"photo/{identifiant}"
            valeur, source = date_affichee(photo)
            date = html.escape(valeur, quote=True)
            publication = f'<time datetime="{date}">{date}</time>' if date else "Publication date unavailable"
            if date and source != "publication":
                publication = ("Photo date · " if source == "photo" else "Archive month · ") + publication
            figure = (f'<figure><a href="{url}" title="{titre}" {attributs_publication(photo)}>'
                      f'<img src="{url}" loading="lazy" decoding="async" alt="{titre}" width="400" height="300"></a>'
                      f'<figcaption><span class="rang">#{len(cartes) + 1}</span> · {publication}</figcaption></figure>')
            if publique:
                cartes.append(f"<article>{figure}</article>")
                continue
            incertain = '<small>Needs review</small>' if photo["identification"].startswith("Aube") else ""
            action = "Restore" if rejetees else "Reject"
            cartes.append(f'''<article data-id="{identifiant}">{figure}
<div><label><input type="checkbox" aria-label="{action} — {titre}"> {action}</label>{incertain}</div>
</article>''')
        modele = (WEB / "galerie.html").read_text(encoding="utf-8")
        if publique:
            modele = modele_public(modele)
        return (modele_collection(modele, self.serie).replace("{{retour_galerie}}", '<a href="galerie.html">Gallery</a>' if rejetees else "")
                .replace("{{rejets}}", str(nombre_rejets))
                .replace("{{vue}}", "rejets" if rejetees else "selection")
                .replace("{{vide}}", "No rejected photos." if rejetees else "The selection is empty.")
                .replace("{{photo-style}}", STYLE)
                .replace("{{visionneuse}}", visionneuse(racine="../" if self.serie else ""))
                .replace("{{cartes}}", "\n".join(cartes)))

    def __call__(self, env, repondre):
        def envoyer(statut, corps=b"", type_contenu="text/plain; charset=utf-8"):
            repondre(statut, [("Content-Type", type_contenu), ("Cache-Control", "no-store"),
                              ("Content-Length", str(len(corps))), ("X-Content-Type-Options", "nosniff")])
            return [corps]

        hote = env.get("HTTP_HOST")
        if hote not in (HOTE, f"localhost:{PORT}"):
            return envoyer("403 Forbidden")
        route = env["PATH_INFO"]
        methode = env["REQUEST_METHOD"]
        if methode == "GET" and route in ("/", "/index.html"):
            return envoyer("200 OK", (WEB / "index.html").read_bytes(), "text/html; charset=utf-8")
        if methode == "GET" and route in ("/photos.js", "/tri.js"):
            return envoyer("200 OK", (WEB / route[1:]).read_bytes(), "text/javascript; charset=utf-8")
        if methode == "GET" and route in ("/accueil.jpg", "/social.jpg", "/morning.jpg", "/paths.jpg", "/favicon.png"):
            return envoyer("200 OK", (WEB / route[1:]).read_bytes(), mimetypes.guess_type(route)[0])
        if methode == "GET" and route in ("/cover.jpg", "/favicon.ico"):
            fichier = self.dossier / "_site" / self.serie / route[1:]
            if not fichier.is_file():
                if route == "/favicon.ico":
                    return envoyer("200 OK", (WEB / "favicon.png").read_bytes(), "image/png")
                fichier = WEB / ((self.serie or "social") + ".jpg")
            return envoyer("200 OK", fichier.read_bytes(), mimetypes.guess_type(fichier)[0])
        if methode == "GET" and route in ("/matrice.jpg", "/spirale.jpg"):
            from matrice import telecharger
            version = parse_qs(env.get("QUERY_STRING", "")).get("v", [""])[0]
            statut, corps = telecharger(self, route[1:], version)
            return envoyer(statut, corps, "image/jpeg" if statut == "200 OK" else "text/plain; charset=utf-8")
        if methode == "GET" and route in ("/matrice.html", "/spirale.html"):
            from matrice import page_web
            return envoyer("200 OK", page_web(self, route[1:]), "text/html; charset=utf-8")
        if methode == "GET" and route in ("/galerie.html", "/rejets"):
            return envoyer("200 OK", self.page(route == "/rejets").encode(), "text/html; charset=utf-8")
        operation, _, identifiant = route.lstrip("/").partition("/")
        if identifiant not in self.photos:
            return envoyer("404 Not Found")
        chemin = Path(self.photos[identifiant]["chemin_photo"])
        if methode == "GET" and operation == "photo":
            try:
                fichier = chemin.open("rb")
            except FileNotFoundError:
                return envoyer("404 Not Found")
            repondre("200 OK", [("Content-Type", mimetypes.guess_type(chemin)[0] or "application/octet-stream"),
                                ("Content-Length", str(os.fstat(fichier.fileno()).st_size)),
                                ("X-Content-Type-Options", "nosniff"), ("Cache-Control", "private, max-age=3600")])
            return FileWrapper(fichier, 65536)
        if methode == "POST" and operation in ("rejeter", "retablir"):
            if env.get("HTTP_ORIGIN") != f"http://{hote}":
                return envoyer("403 Forbidden")
            self.choisir(str(chemin), operation == "rejeter")
            return envoyer("204 No Content")
        return envoyer("404 Not Found")


class Serveur(ThreadingMixIn, WSGIServer):
    timeout = 0.2


def version_application():
    fichiers = [SCRIPTS / nom for nom in ("server.py", "galerie.py", "matrice.py", "spirale.py", "visionneuse.py")]
    fichiers.extend((WEB / "grille.html", DOSSIER / "captions.en.tsv"))
    fichiers.extend(DOSSIER / catalogue for catalogue, _ in COLLECTIONS.values())
    base = DOSSIER / BASE_PUBLICATIONS
    return tuple(fichier.stat().st_mtime_ns for fichier in fichiers) + (
        base.stat().st_mtime_ns if base.exists() else None,)


def application(dossier):
    galeries = {serie: Galerie(dossier, serie=serie) for serie in COLLECTIONS}

    def distribuer(env, repondre):
        route = env["PATH_INFO"]
        serie, separateur, suite = route[1:].partition("/")
        if serie and separateur and serie in galeries:
            return galeries[serie]({**env, "PATH_INFO": "/" + (suite or "galerie.html")}, repondre)
        return galeries[""](env, repondre)
    return distribuer


def servir(ouvrir_navigateur=False):
    version = version_application()
    with make_server("127.0.0.1", PORT, application(DOSSIER), server_class=Serveur) as serveur:
        adresse = f"http://{HOTE}/"
        print(f"Galerie disponible sur {adresse} — Ctrl+C pour quitter.", flush=True)
        if ouvrir_navigateur:
            webbrowser.open(adresse)
        try:
            while version == version_application():
                serveur.handle_request()
        except KeyboardInterrupt:
            return
    # server_close attend la fin des requêtes en cours, notamment les rejets.
    os.execv(sys.executable, [sys.executable, str(SCRIPTS / "server.py")])


if __name__ == "__main__":
    servir(ouvrir_navigateur=True)
