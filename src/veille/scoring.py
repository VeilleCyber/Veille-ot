"""Notation déterministe par règles (config/scoring.yaml).

Chaque item reçoit un score et la liste des règles déclenchées, pour pouvoir
comprendre et affiner la configuration."""
from __future__ import annotations

import re
from datetime import datetime

from .textutil import sans_accents


class Noteur:
    def __init__(self, config: dict, sources: dict[str, dict]):
        self.sources = sources
        self.mots_cles = [(r["nom"], re.compile(r["motif"]), int(r["points"]))
                          for r in config.get("mots_cles", [])]
        f = config.get("fournisseurs", {})
        self.pts_fournisseur = int(f.get("points", 0))
        self.fournisseurs = [(r["nom"], re.compile(r["motif"])) for r in f.get("liste", [])]
        self.categories = [(r["categorie"], re.compile(r["motif"])) for r in config.get("categories", [])]
        self.signaux = config.get("signaux", {})
        fr = config.get("fraicheur", {})
        self.demi_vie = float(fr.get("demi_vie_jours", 10))
        self.plancher = float(fr.get("plancher", 0.1))

    def noter(self, item: dict, maintenant: datetime) -> dict:
        texte = sans_accents(f"{item['titre']} {item.get('resume_source', '')}")
        regles: list[str] = []
        base = 0

        src = self.sources.get(item["source"], {})
        poids = int(src.get("poids", 0))
        base += poids
        regles.append(f"source {src.get('nom', item['source'])} (+{poids})")

        for nom, motif, pts in self.mots_cles:
            if motif.search(texte):
                base += pts
                regles.append(f"mot-clé {nom} (+{pts})")

        if not src.get("fournisseur"):
            item["fournisseur"] = None
        for nom, motif in self.fournisseurs:
            if src.get("fournisseur") == nom or motif.search(texte):
                item["fournisseur"] = item.get("fournisseur") or nom
                base += self.pts_fournisseur
                regles.append(f"fournisseur suivi {nom} (+{self.pts_fournisseur})")
                break

        if item.get("changement") and self.signaux.get("changement_page"):
            pts = int(self.signaux["changement_page"])
            base += pts
            regles.append(f"changement de page surveillée (+{pts})")

        if item.get("kev") and self.signaux.get("kev"):
            base += int(self.signaux["kev"])
            regles.append(f"catalogue KEV (+{self.signaux['kev']})")

        cvss = item.get("cvss")
        if cvss is not None:
            for cle in ("cvss_critique", "cvss_eleve"):
                s = self.signaux.get(cle)
                if s and cvss >= float(s["seuil"]):
                    base += int(s["points"])
                    regles.append(f"CVSS {cvss} ≥ {s['seuil']} (+{s['points']})")
                    break

        categorie = src.get("categorie", "autre")
        for cat, motif in self.categories:
            if motif.search(texte):
                categorie = cat
                break
        item["categorie"] = categorie
        bonus_regl = int(self.signaux.get("reglementaire", 0))
        if categorie == "reglementaire" and bonus_regl:
            base += bonus_regl
            regles.append(f"réglementaire (+{bonus_regl})")

        age_j = max(0.0, (maintenant - datetime.fromisoformat(item["date_publication"])).total_seconds() / 86400)
        facteur = max(self.plancher, 0.5 ** (age_j / self.demi_vie))
        regles.append(f"fraîcheur ×{facteur:.2f} ({age_j:.0f} j)")

        item["score"] = round(base * facteur)
        item["regles"] = regles
        return item
