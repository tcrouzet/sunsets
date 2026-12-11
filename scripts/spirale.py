"""Disposition des vignettes par luminosité et par teinte."""
import colorsys
import csv
import hashlib
import os
from bisect import bisect_right
from concurrent.futures import ThreadPoolExecutor
import math
import subprocess
import tempfile
from functools import lru_cache
from pathlib import Path
from random import Random
from typing import NamedTuple


def parcours(colonnes, lignes):
    # Dérouler les quatre bords de l'extérieur vers l'intérieur garantit que
    # chaque case n'est visitée qu'une fois, même sur une grille rectangulaire.
    gauche, droite = 0, colonnes - 1
    haut, bas = 0, lignes - 1
    if colonnes > lignes:
        cote = 1 if lignes % 2 else 3
    else:
        cote = 0 if colonnes % 2 else 2
    inverse = []
    while gauche <= droite and haut <= bas:
        if cote == 0:
            inverse.extend(haut * colonnes + x for x in range(droite, gauche - 1, -1))
            haut += 1
        elif cote == 1:
            inverse.extend(y * colonnes + droite for y in range(bas, haut - 1, -1))
            droite -= 1
        elif cote == 2:
            inverse.extend(bas * colonnes + x for x in range(gauche, droite + 1))
            bas -= 1
        else:
            inverse.extend(y * colonnes + gauche for y in range(haut, bas + 1))
            gauche += 1
        cote = (cote - 1) % 4
    return inverse[::-1]


class Mesure(NamedTuple):
    luminosite: float
    teinte: float
    chroma: float
    haut: tuple
    bas: tuple


CHAMPS = ("luminosite_0_100", "teinte_deg", "chroma_0_255", "couleur_haut", "couleur_bas", "source_calibration")


def dominante(pixels, coupure=None):
    if coupure is None:
        coupure = (len(pixels) + 1) // 2

    def moyenne(zone):
        return tuple(round(sum(canal) / len(zone)) for canal in zip(*zone))

    haut = moyenne(pixels[:coupure])
    bas = moyenne(pixels[coupure:]) if coupure < len(pixels) else haut
    moyenne_rvb = moyenne(pixels)
    luminosite = sum(v * poids for v, poids in zip(moyenne_rvb, (0.2126, 0.7152, 0.0722))) / 2.55
    # Le haut de la vignette pèse un peu plus que le premier plan dans sa teinte.
    visible = [0.7 * v + 0.3 * ciel for v, ciel in zip(moyenne_rvb, haut)]
    teinte = 360 * colorsys.rgb_to_hsv(*visible)[0]
    return Mesure(round(luminosite, 3), round(teinte, 3) % 360, round(max(visible) - min(visible), 3), haut, bas)


@lru_cache(maxsize=1024)
def analyser(chemin, modification):
    with tempfile.TemporaryDirectory() as dossier:
        cible = Path(dossier) / "couleurs.pbm"
        subprocess.run(["sips", "-Z", "40", "-s", "format", "public.pbm", chemin,
                        "--out", str(cible)], check=True, stdout=subprocess.DEVNULL)
        texte = cible.read_text(encoding="ascii")
    mots = " ".join(ligne.partition("#")[0] for ligne in texte.splitlines()).split()
    if mots[0] != "P3" or mots[3] != "255":
        raise ValueError(f"Format de couleur inattendu pour {chemin}")
    valeurs = iter(map(int, mots[4:]))
    pixels = list(zip(valeurs, valeurs, valeurs))
    largeur, hauteur = map(int, mots[1:3])
    # Même recadrage centré au format 4:3 que les tuiles dans le navigateur.
    w = min(largeur, max(1, round(hauteur * 4 / 3)))
    h = min(hauteur, max(1, round(largeur * 3 / 4)))
    x, y = (largeur - w) // 2, (hauteur - h) // 2
    visibles = []
    for ligne in range(y, y + h):
        debut = ligne * largeur + x
        visibles.extend(pixels[debut:debut + w])
    return dominante(visibles, w * ((h + 1) // 2))


def signature(etat):
    return f"1/{etat.st_mtime_ns}/{etat.st_size}"


def couleur_catalogue(entree):
    photo = entree[1]
    lumiere, teinte, chroma = (float(photo[k]) for k in CHAMPS[:3])
    haut, bas = (tuple(bytes.fromhex(photo[k].removeprefix("#"))) for k in CHAMPS[3:5])
    if not (0 <= lumiere <= 100 and 0 <= teinte < 360 and 0 <= chroma <= 255 and len(haut) == len(bas) == 3):
        raise ValueError(f'Invalid colour calibration: {photo["chemin_photo"]}')
    return Mesure(lumiere, teinte, chroma, haut, bas)


def couleur(entree):
    photo = entree[1]
    chemin = Path(photo["chemin_photo"])
    etat = chemin.stat()
    if photo.get("source_calibration") == signature(etat):
        try:
            return couleur_catalogue(entree)
        except (KeyError, ValueError):
            pass
    return analyser(chemin, etat.st_mtime_ns)


def angle_spectral(m):
    h = m.teinte
    if h >= 300:
        h -= 360
    elif h > 240:
        h = 240 - (h - 240) / 5
    # Une teinte proche du gris est instable. Les tons neutres rejoignent la
    # transition entre les jaunes et les bleus selon leur chroma mesuré.
    return 80 + (h - 80) * min(1, m.chroma / 17)


def ordre_thau(mesures):
    sombre = min(range(len(mesures)), key=lambda i: mesures[i].luminosite)

    def rang(i):
        m = mesures[i]
        # La rive pèse davantage pour distinguer la végétation sous un ciel bleu.
        r, v, b = (0.4 * h + 0.6 * bas for h, bas in zip(m.haut, m.bas))
        bleu = min(b - r, 2 * (b - v))
        if i == sombre or (m.luminosite < 47 and bleu < 8):
            return 0, m.luminosite
        if m.luminosite >= 50 and bleu >= 12:
            return 2, m.luminosite
        return 1, m.luminosite + 0.30 * min(30, bleu)

    return sorted(range(len(mesures)), key=rang)


def organiser(selection, colonnes, lignes, pool, trajet=None, catalogue=False, serie=""):
    if len(selection) < 2:
        return selection
    mesurer = couleur_catalogue if catalogue else couleur
    mesures = list(pool.map(mesurer, selection))
    if trajet is None:
        trajet = parcours(colonnes, lignes)
    if serie == "morning":
        resultat = list(selection)
        for case, i in zip(trajet, ordre_thau(mesures)):
            resultat[case] = selection[i]
        return resultat
    rang_spirale = {case: k for k, case in enumerate(trajet)}
    par_lumiere = sorted(range(len(selection)), key=lambda i: mesures[i].luminosite)
    centre = max(1, round(len(selection) * 0.06))

    def distance_centre(case):
        x = 4 * (2 * (case % colonnes) + 1 - colonnes)
        y = 3 * (2 * (case // colonnes) + 1 - lignes)
        return max(abs(x), abs(y)), x * x + y * y

    # Réserver le cœur autour du centre physique, même si le premier tour
    # de la spirale se termine au-delà de son axe de symétrie.
    coeur = set(sorted(trajet, key=distance_centre)[:centre])
    positions_palette = [p for p in trajet if p in coeur] + [p for p in trajet if p not in coeur]
    angles = list(map(angle_spectral, mesures))
    groupes = [[] for _ in range(9)]
    rouges, bleu_rose = [], []
    for i in sorted(par_lumiere[centre:], key=angles.__getitem__):
        m = mesures[i]
        r, v, b = m.haut
        rouge_franc = (m.teinte >= 350 or m.teinte <= 15) and m.chroma >= max(40, 0.4 * r)
        if rouge_franc:
            rouges.append(i)
        elif m.teinte >= 285 or (m.teinte < 24 and b > v + 3 and m.bas[0] > m.bas[2]):
            bleu_rose.append(i)
        else:
            groupe = bisect_right((13, 24, 36, 49, 65, 125, 185, 210), angles[i])
            groupes[groupe].append(i)
    # Les roses et les mauves occupent leur propre bande après les orangés.
    groupes.insert(4, bleu_rose)
    groupes.insert(0, rouges)
    # Au bout du parcours, privilégier les photos dont le bleu ressort le plus.
    groupes[-1].sort(key=lambda i: sum(rgb[2] - rgb[0] for rgb in mesures[i][3:]))
    if len(groupes[-1]) >= 8:
        bleus = groupes.pop()
        limite = len(bleus) * 3 // 4
        groupes.extend((bleus[:limite], bleus[limite:]))

    ordre = par_lumiere[:centre] + [i for groupe in groupes for i in groupe]
    rang = {case: k for k, case in enumerate(positions_palette)}
    voisins = []
    for case in positions_palette:
        x, y = case % colonnes, case // colonnes
        proches = [rang[b * colonnes + a] for a, b in ((x-1, y), (x+1, y), (x, y-1), (x, y+1))
                   if 0 <= a < colonnes and 0 <= b < lignes]
        voisins.append([(j, 1.7 if abs(rang_spirale[case] - rang_spirale[positions_palette[j]]) == 1 else 1)
                        for j in proches])
    palettes = []
    for m in mesures:
        moyen = tuple(0.85 * (h + b) / 2 for h, b in zip(m.haut, m.bas))
        palettes.append(moyen + tuple(0.6 * v for v in m.haut) + tuple(0.45 * v for v in m.bas))

    def variation(a, b):
        avant, apres = palettes[ordre[a]], palettes[ordre[b]]
        return sum(poids * (math.dist(apres, palettes[ordre[j]]) - math.dist(avant, palettes[ordre[j]]))
                   for j, poids in voisins[a] if j != b)

    # À teintes comparables, rapprocher les ciels et les premiers plans qui
    # se ressemblent. La graine fixe donne la même composition à chaque visite.
    hasard = Random(513)
    debut = centre
    for groupe in groupes:
        fin = debut + len(groupe)
        candidats = range(debut, min(fin, len(ordre) - 1))
        if len(candidats) >= 2:
            for _ in range(100 * len(groupe)):
                a, b = hasard.sample(candidats, 2)
                if variation(a, b) + variation(b, a) < 0:
                    ordre[a], ordre[b] = ordre[b], ordre[a]
        debut = fin
    resultat = list(selection)
    sombres, spectre = iter(ordre[:centre]), iter(ordre[centre:])
    for position in trajet:
        resultat[position] = selection[next(sombres if position in coeur else spectre)]
    return resultat


def calibrer(catalogue):
    from carnets import CHAMPS_CARNET, charger_carnets
    from galerie import BASE_PUBLICATIONS, COFFRE, legendes_anglaises
    from matrice import vignette
    from visionneuse import date_du_chemin
    legendes = legendes_anglaises()
    with catalogue.open(encoding="utf-8-sig", newline="") as fichier:
        lecteur = csv.DictReader(fichier, delimiter=";")
        champs = list(lecteur.fieldnames)
        photos = list(lecteur)
    champs.extend(k for k in (*CHAMPS, "caption_en", "sha256", "thumbnail_jpeg", "photo_date", *CHAMPS_CARNET) if k not in champs)

    def calibrer_photo(photo):
        chemin = COFFRE / photo["chemin_photo"]
        photo["photo_date"] = date_du_chemin(photo["chemin_photo"])
        etat = chemin.stat()
        photo["caption_en"] = legendes.get(photo["légende"], photo["légende"]) or chemin.name
        if not photo.get("thumbnail_jpeg") or not photo.get("sha256") or photo.get("source_calibration") != signature(etat):
            photo["thumbnail_jpeg"] = vignette(chemin, etat.st_mtime_ns)
            photo["sha256"] = hashlib.sha256(chemin.read_bytes()).hexdigest()
        m = couleur((None, {**photo, "chemin_photo": str(chemin)}))
        valeurs = (*m[:3], "#" + bytes(m.haut).hex(), "#" + bytes(m.bas).hex(), signature(etat))
        photo.update(zip(CHAMPS, valeurs))

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(calibrer_photo, photos))
    charger_carnets(photos, catalogue.parent / BASE_PUBLICATIONS)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8-sig", newline="", dir=catalogue.parent, delete=False) as fichier:
        ecrivain = csv.DictWriter(fichier, fieldnames=champs, delimiter=";")
        ecrivain.writeheader()
        ecrivain.writerows(photos)
    os.chmod(fichier.name, catalogue.stat().st_mode & 0o777)
    os.replace(fichier.name, catalogue)
    return len(photos)


if __name__ == "__main__":
    from galerie import COLLECTIONS, DOSSIER
    for nom, _ in COLLECTIONS.values():
        catalogue = DOSSIER / nom
        print(f"{calibrer(catalogue)} photos calibrées dans {catalogue.name}")
