"""Associe chaque photo au passage qui l'entoure dans l'article publié."""
import re
import sqlite3
from collections import defaultdict
from contextlib import closing
from datetime import date, timedelta
from functools import cache
from html.parser import HTMLParser
from pathlib import Path, PurePosixPath
from urllib.parse import unquote, urlsplit
from urllib.request import urlopen

CHAMPS_CARNET = ("entry_kind", "entry_heading", "entry_date", "entry_text", "entry_url", "text_date", "text_url")
MOIS = "janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split()
JOUR = re.compile(r"^(?:lundi|mardi|mercredi|jeudi|vendredi|samedi|dimanche)\b", re.I)


EXPORTS = {"tcrouzet.com": Path.home() / "Documents/static",
           "727bikepacking.fr": Path.home() / "Documents/bike/727_web"}


class Article(HTMLParser):
    def __init__(self):
        super().__init__()
        self.titre = ""
        self.dans_titre = False
        self.pile = []
        self.blocs = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "h1" and attrs.get("itemprop") == "headline":
            self.dans_titre = True
        if not self.pile:
            if attrs.get("itemprop") == "articleBody":
                self.pile.append(tag)
            return
        if len(self.pile) == 1:
            self.blocs.append((tag, [], []))
        _, mots, images = self.blocs[-1]
        if tag == "img":
            images.append((PurePosixPath(unquote(urlsplit(attrs.get("src", "")).path)).name, attrs.get("alt", "")))
        if tag in ("br", "li"):
            mots.append("\n")
        if tag not in ("area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"):
            self.pile.append(tag)

    def handle_endtag(self, tag):
        if tag == "h1":
            self.dans_titre = False
        if tag in self.pile:
            while self.pile.pop() != tag:
                pass

    def handle_data(self, data):
        if self.dans_titre:
            self.titre += data
        if len(self.pile) > 1:
            self.blocs[-1][1].append(data)


def date_section(titre, entete):
    calendrier = re.fullmatch(r"(\w+) (\d{4})", titre.lower())
    numero = re.match(r"^\w+,?\s+(\d{1,2})(?:er)?\b", entete)
    if calendrier and calendrier[1] in MOIS and numero:
        try:
            return date(int(calendrier[2]), MOIS.index(calendrier[1]) + 1, int(numero[1])).isoformat()
        except ValueError:
            pass
    return ""


def lire_article(contenu):
    article = Article()
    article.feed(contenu)
    titre = article.titre.strip()
    sections = [[]]
    entetes = [""]
    images = defaultdict(list)
    for tag, mots, illustrations in article.blocs:
        texte = "".join(mots).strip()
        if tag == "h2" or (tag == "h3" and JOUR.match(texte)):
            entetes.append(texte)
            sections.append([])
            continue
        passage = sections[-1]
        for nom, legende in illustrations:
            images[nom].append((len(sections) - 1, len(passage), legende))
        passage.append(texte if tag in ("p", "blockquote", "ol", "ul", "h3") else "")

    return titre, entetes, sections, images


def associer(contenu, photos, source=None):
    titre, entetes, sections, images = lire_article(contenu)
    dates = [date_section(titre, h) for h in entetes]
    carnet = any(dates)
    for photo in photos:
        noms = (PurePosixPath(unquote(urlsplit(photo["image_url"]).path)).name,
                PurePosixPath(photo["chemin_photo"]).name)
        positions = images.get(noms[0]) or images.get(noms[1])
        _, rubriques, paragraphes_source, illustrations = source or ("", [], [], {})
        archives = illustrations.get(noms[0]) or illustrations.get(noms[1]) or []
        couverture = carnet and positions and not any(p[0] for p in positions)
        if positions and not (couverture and any(p[0] for p in archives)):
            # Une couverture peut réapparaître dans le corps du carnet.
            section, position, legende = max(positions, key=lambda p: bool(p[0]))
        else:
            # Certains anciens billets affichent seulement la première photo d'un groupe.
            if not archives:
                raise ValueError(f'Image absente de {titre} : {photo["chemin_photo"]}')
            numero, origine, legende = max(archives, key=lambda p: bool(p[0]))
            rubrique = rubriques[numero]
            if entetes.count(rubrique) != 1:
                raise ValueError(f"Rubrique ambiguë dans {titre} : {rubrique}")
            section = entetes.index(rubrique)
            publies = sections[section]
            voisins = sorted(range(len(paragraphes_source[numero])), key=lambda i: abs(i - origine))
            position = next((publies.index(t) for i in voisins
                             if (t := paragraphes_source[numero][i]) and t in publies), None)
        if carnet and section == 0:
            jour = photo.get("photo_date", "")
            if len(jour) != 10:
                mois, annee = titre.lower().split()
                indication = re.search(rf"\b(\d{{1,2}})(?:er)?\s+{mois}\b(?:\s+(\d{{4}}))?", legende, re.I)
                if indication and indication[2] in (None, annee):
                    jour = f"{annee}-{MOIS.index(mois) + 1:02}-{int(indication[1]):02}"
            if jour and dates.count(jour) == 1:
                section = dates.index(jour)
        entete = entetes[section]
        paragraphes = sections[section]
        if carnet and not section:
            valeurs = ("cover", titre, "", "")
        elif carnet or JOUR.match(entete) or re.match(r"^Jour \d+\b", entete, re.I):
            valeurs = ("day", entete, dates[section], "\n\n".join(filter(None, paragraphes)))
        else:
            voisins = (i for i, p in enumerate(paragraphes) if p)
            proche = min(voisins, key=lambda i: abs(i - position), default=None) if position is not None else None
            valeurs = ("article", entete or titre, "", paragraphes[proche] if proche is not None else "")
        photo.update(zip(CHAMPS_CARNET, (*valeurs, photo["article_url"])))


def page_publiee(url):
    adresse = urlsplit(url)
    chemin = PurePosixPath(unquote(adresse.path).strip("/"))
    if adresse.scheme != "https" or adresse.hostname not in EXPORTS or ".." in chemin.parts:
        raise ValueError(f"Adresse d’article inconnue : {url}")
    page = EXPORTS[adresse.hostname] / chemin / "index.html"
    if page.is_file():
        return page.read_text(encoding="utf-8")
    with urlopen(url, timeout=20) as reponse:
        return reponse.read().decode("utf-8")


def completer_jours_voisins(photos, db):
    @cache
    def mois_publie(titre):
        ligne = db.execute("SELECT url FROM posts WHERE site='tcrouzet' AND pub_date>0 AND title=? COLLATE NOCASE",
                           (titre,)).fetchone()
        if not ligne:
            return "", {}
        url = "https://tcrouzet.com" + ligne[0]
        titre, entetes, sections, _ = lire_article(page_publiee(url))
        textes = defaultdict(list)
        for entete, paragraphes in zip(entetes, sections):
            jour = date_section(titre, entete)
            if jour:
                textes[jour].extend(filter(None, paragraphes))
        return url, textes

    for photo in photos:
        if photo["entry_kind"] != "day" or photo["entry_text"] or not photo["entry_date"]:
            continue
        jour = date.fromisoformat(photo["entry_date"])
        for voisin in (jour - timedelta(days=1), jour + timedelta(days=1)):
            url, textes = mois_publie(f"{MOIS[voisin.month - 1].capitalize()} {voisin.year}")
            paragraphes = textes.get(voisin.isoformat())
            if paragraphes:
                photo.update(entry_text="\n\n".join(paragraphes), text_date=voisin.isoformat(), text_url=url)
                break


def charger_carnets(photos, base):
    articles = defaultdict(list)
    for photo in photos:
        photo.update(dict.fromkeys(CHAMPS_CARNET, ""))
        if photo.get("article_url"):
            articles[photo["article_url"]].append(photo)
    if not articles:
        return
    with closing(sqlite3.connect(base.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        for url, groupe in articles.items():
            adresse = urlsplit(url)
            contenu = page_publiee(url)
            site = "tcrouzet" if adresse.hostname == "tcrouzet.com" else "727"
            ligne = db.execute("SELECT content FROM posts WHERE site=? AND url=? AND pub_date>0",
                               (site, adresse.path)).fetchone()
            source = lire_article(f'<div itemprop="articleBody">{ligne[0]}</div>') if ligne else None
            associer(contenu, groupe, source)
        completer_jours_voisins(photos, db)

    # Une même prise peut illustrer une chronique et une entrée du carnet.
    entrees = defaultdict(set)
    for photo in photos:
        if photo.get("sha256") and photo.get("entry_kind") == "day" and photo["entry_date"]:
            entrees[photo["sha256"]].add(tuple(photo[c] for c in CHAMPS_CARNET))
    for photo in photos:
        correspondances = entrees.get(photo.get("sha256"))
        if photo.get("entry_kind") in ("article", "cover") and correspondances and len(correspondances) == 1:
            photo.update(zip(CHAMPS_CARNET, next(iter(correspondances))))
