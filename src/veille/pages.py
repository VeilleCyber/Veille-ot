"""Surveillance des pages sans flux.

Deux modes :

* changement_page : détecte une modification du CONTENU d'une page (zone choisie par
  sélecteur CSS, texte seul). Anti faux positifs :
    - on ne compare que le texte de la zone utile (pas les scripts, jetons, menus) ;
    - motifs `ignorer` retirés avant comparaison (dates « mis à jour le », compteurs…) ;
    - si un changement est vu, la page est relue quelques secondes après : si les deux
      lectures diffèrent, la page est jugée instable et aucune alerte n'est émise ;
    - en dessous de `seuil_caracteres` modifiés, pas d'alerte ;
    - le premier passage enregistre seulement la référence.
* liste_liens : suit une page qui liste des articles (blog, actualités) ; chaque lien
  nouveau devient un item. Le premier passage enregistre les liens existants sans
  alerte ; au-delà de `max_nouveaux` liens nouveaux d'un coup (refonte du site), on
  n'inonde pas la veille : on enregistre et on signale.
"""
from __future__ import annotations

import difflib
import hashlib
import logging
import re
import time
from datetime import datetime
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup

from .store import nouvel_item
from .textutil import html_vers_texte, id_stable, normaliser_url, url_sure

log = logging.getLogger("veille")
BLOCS = ["p", "li", "h1", "h2", "h3", "h4", "h5", "h6", "td", "th", "dt", "dd", "blockquote", "pre", "figcaption"]
PAUSE_RELECTURE_S = 5
# Toujours ignorées : lignes qui ne contiennent qu'une date (« Page mise à jour le » /
# « 28 novembre 2026 », « Last update » / « 23 November 2026 »), qui changent sans que
# le contenu change.
IGNORER_PAR_DEFAUT = [
    r"^\d{1,2}(er)?\s+\w+\s+\d{4}$",
    r"^\d{1,2}/\d{1,2}/\d{2,4}$",
    r"^(page )?mise à jour le\s*:?$|^last update:?$",
]


class PageInstable(Exception):
    """Deux lectures successives de la page donnent un contenu différent."""


def extraire_lignes(html: bytes | str, selecteur: str = "main", ignorer: list[str] | None = None) -> list[str]:
    soup = BeautifulSoup(html, "html.parser")
    zone = soup.select_one(selecteur)
    if zone is None:
        raise ValueError(f"sélecteur « {selecteur} » introuvable dans la page")
    for t in zone(["script", "style", "noscript", "svg", "form", "button", "iframe", "template"]):
        t.decompose()
    motifs = [re.compile(m, re.I) for m in IGNORER_PAR_DEFAUT + (ignorer or [])]
    # Un retour à la ligne après chaque bloc : le texte garde sa structure en lignes.
    for b in zone.find_all(BLOCS):
        b.append("\n")
    lignes = []
    for brute in zone.get_text(" ").split("\n"):
        ligne = re.sub(r"\s+", " ", brute).strip()
        for m in motifs:
            ligne = m.sub("", ligne).strip()
        if ligne:
            lignes.append(ligne)
    return lignes


def _empreinte(lignes: list[str]) -> str:
    return hashlib.sha256("\n".join(lignes).encode("utf-8")).hexdigest()


def _extrait_diff(avant: list[str], apres: list[str]) -> tuple[list[str], list[str]]:
    ajout, retrait = [], []
    for op in difflib.ndiff(avant, apres):
        if op.startswith("+ "):
            ajout.append(op[2:])
        elif op.startswith("- "):
            retrait.append(op[2:])
    return ajout, retrait


def changement_page(contenu: bytes, source: dict, maintenant: datetime, client, memoire: dict) -> list[dict]:
    sel = source.get("selecteur", "main")
    ignorer = source.get("ignorer", [])
    lignes = extraire_lignes(contenu, sel, ignorer)
    etat = memoire.get(source["id"])
    empreinte = _empreinte(lignes)

    if etat is None:  # première lecture : référence seulement
        memoire[source["id"]] = {"empreinte": empreinte, "lignes": lignes, "depuis": maintenant.isoformat()}
        log.info("%s : référence enregistrée (%d lignes)", source["id"], len(lignes))
        return []
    if etat["empreinte"] == empreinte:
        return []

    # Changement vu : on relit la page pour écarter le contenu qui varie à chaque requête.
    if client is not None:
        time.sleep(PAUSE_RELECTURE_S)
        relu = extraire_lignes(client.get(source["url"]).content, sel, ignorer)
        if _empreinte(relu) != empreinte:
            raise PageInstable("le contenu varie entre deux lectures : ajouter un motif « ignorer » ou un sélecteur plus précis")

    ajout, retrait = _extrait_diff(etat["lignes"], lignes)
    # Taille réelle du changement, au caractère près (pas la longueur des lignes touchées).
    # Calculé sur les seules lignes touchées, pour rester rapide sur les longues pages.
    sm = difflib.SequenceMatcher(None, "\n".join(retrait), "\n".join(ajout), autojunk=False)
    nb = sum(max(i2 - i1, j2 - j1) for op, i1, i2, j1, j2 in sm.get_opcodes() if op != "equal")
    memoire[source["id"]] = {"empreinte": empreinte, "lignes": lignes, "depuis": maintenant.isoformat()}
    if nb < int(source.get("seuil_caracteres", 20)):
        log.info("%s : changement mineur ignoré (%d caractères)", source["id"], nb)
        return []

    morceaux = []
    if ajout:
        morceaux.append("Ajouté : " + " | ".join(ajout))
    if retrait:
        morceaux.append("Retiré : " + " | ".join(retrait))
    it = nouvel_item(source=source, titre=f"Changement détecté : {source['nom']}", url=source["url"],
                     date_publication=maintenant.isoformat(), resume_source=html_vers_texte(" — ".join(morceaux)),
                     maintenant=maintenant)
    # Un item par changement : l'identifiant inclut la date (l'URL, elle, reste celle de la page).
    it["id"] = id_stable(normaliser_url(source["url"]) + "#" + maintenant.date().isoformat())
    it["changement"] = True
    return [it]


def _description(html: bytes) -> str:
    soup = BeautifulSoup(html, "html.parser")
    for attrs in ({"property": "og:description"}, {"name": "description"}):
        m = soup.find("meta", attrs=attrs)
        if m and m.get("content"):
            return html_vers_texte(m["content"])
    return ""


def liste_liens(contenu: bytes, source: dict, maintenant: datetime, client, memoire: dict) -> list[dict]:
    soup = BeautifulSoup(contenu, "html.parser")
    hote = urlsplit(source["url"]).netloc
    exclure = re.compile(source["exclure"]) if source.get("exclure") else None
    liens: dict[str, str] = {}
    for a in soup.select(source["selecteur"]):
        url = url_sure(urljoin(source["url"], a.get("href", "")))
        if not url or urlsplit(url).netloc != hote or (exclure and exclure.search(url)):
            continue
        url = normaliser_url(url)
        texte = html_vers_texte(a.get_text(" ") or a.get("title") or "", max_len=300)
        if len(texte) > len(liens.get(url, "")):
            liens[url] = texte
        liens.setdefault(url, "")
    if not liens:
        raise ValueError(f"aucun lien trouvé avec « {source['selecteur']} » : la page a peut-être changé")

    etat = memoire.get(source["id"])
    connus = set(etat["liens"]) if etat else set()
    nouveaux = [u for u in liens if u not in connus]
    memoire[source["id"]] = {"liens": sorted(connus | set(liens)), "depuis": maintenant.isoformat()}
    if etat is None:
        log.info("%s : référence enregistrée (%d liens)", source["id"], len(liens))
        return []
    max_nouveaux = int(source.get("max_nouveaux", 10))
    if len(nouveaux) > max_nouveaux:
        raise ValueError(f"{len(nouveaux)} liens nouveaux d'un coup (refonte probable) : enregistrés sans alerte")

    items = []
    for url in nouveaux:
        resume = ""
        if client is not None:
            try:
                resume = _description(client.get(url).content)
            except Exception as e:
                log.warning("%s : description de %s indisponible (%s)", source["id"], url, type(e).__name__)
        titre = liens[url] or urlsplit(url).path.rstrip("/").rsplit("/", 1)[-1].replace("-", " ")
        items.append(nouvel_item(source=source, titre=titre, url=url, date_publication=maintenant.isoformat(),
                                 resume_source=resume, maintenant=maintenant))
    return items


SURVEILLANCES = {
    "changement_page": changement_page,
    "liste_liens": liste_liens,
}
