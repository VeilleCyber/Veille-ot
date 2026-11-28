"""Modèle d'item, fusion avec l'historique, déduplication et archivage."""
from __future__ import annotations

import json
import re
from datetime import datetime
from difflib import SequenceMatcher
from pathlib import Path

from .textutil import extraire_cves, id_stable, normaliser_url, titre_normalise

SEUIL_TITRE_PROCHE = 0.92
TAILLE_MAX_HISTORIQUE = 20 * 1024 * 1024  # au-delà : archivage des années passées


def nouvel_item(*, source: dict, titre: str, url: str, date_publication: str | None,
                resume_source: str, maintenant: datetime) -> dict:
    url_n = normaliser_url(url)
    return {
        "id": id_stable(url_n),
        "source": source["id"],
        "fournisseur": source.get("fournisseur"),
        "titre": titre,
        "url": url,
        "date_publication": date_publication or maintenant.isoformat(),
        "date_collecte": maintenant.isoformat(),
        "categorie": source.get("categorie", "autre"),
        "resume_source": resume_source,
        "cves": extraire_cves(f"{titre} {resume_source}"),
        "cvss": None,
        "kev": False,
        "score": 0,
        "regles": [],
    }


def charger(chemin: Path) -> list[dict]:
    if not chemin.exists():
        return []
    return json.loads(chemin.read_text(encoding="utf-8"))


def sauver(chemin: Path, donnees) -> None:
    chemin.parent.mkdir(parents=True, exist_ok=True)
    texte = json.dumps(donnees, ensure_ascii=False, indent=1, sort_keys=False)
    chemin.write_text(texte + "\n", encoding="utf-8")


def _titre_proche(a: str, b: str) -> bool:
    # Des nombres différents (version, trimestre, date) = deux publications distinctes.
    if re.findall(r"\d+", a) != re.findall(r"\d+", b):
        return False
    return SequenceMatcher(None, a, b).ratio() >= SEUIL_TITRE_PROCHE


def fusionner(historique: list[dict], nouveaux: list[dict], sources: dict[str, dict]) -> tuple[list[dict], int]:
    """Ajoute les nouveaux items absents de l'historique. Renvoie (liste, nb ajoutés).

    Déduplication : 1) par URL normalisée (id), 2) par titre proche pour une même
    source, sauf si la source a `dedupe_titres: false`."""
    par_id = {it["id"]: it for it in historique}
    titres_par_source: dict[str, list[str]] = {}
    for it in historique:
        titres_par_source.setdefault(it["source"], []).append(titre_normalise(it["titre"]))

    ajoutes = 0
    for it in nouveaux:
        if it["id"] in par_id:
            continue
        src = sources.get(it["source"], {})
        tn = titre_normalise(it["titre"])
        connus = titres_par_source.setdefault(it["source"], [])
        if src.get("dedupe_titres", True) and any(_titre_proche(tn, t) for t in connus):
            continue
        par_id[it["id"]] = it
        connus.append(tn)
        ajoutes += 1
    return list(par_id.values()), ajoutes


def archiver_si_necessaire(items: list[dict], dossier: Path, maintenant: datetime) -> list[dict]:
    """Si l'historique devient trop gros, déplace les items des années antérieures
    à l'année précédente dans data/archive/AAAA.json."""
    taille = len(json.dumps(items, ensure_ascii=False).encode("utf-8"))
    if taille < TAILLE_MAX_HISTORIQUE:
        return items
    limite = maintenant.year - 1
    garder, par_annee = [], {}
    for it in items:
        annee = int(it["date_publication"][:4])
        if annee < limite:
            par_annee.setdefault(annee, []).append(it)
        else:
            garder.append(it)
    for annee, lot in par_annee.items():
        chemin = dossier / "archive" / f"{annee}.json"
        existants = {i["id"]: i for i in charger(chemin)}
        existants.update({i["id"]: i for i in lot})
        sauver(chemin, sorted(existants.values(), key=lambda i: i["date_publication"]))
    return garder
