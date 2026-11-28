from datetime import datetime, timedelta, timezone
from pathlib import Path

import yaml

from veille.scoring import Noteur
from veille.store import fusionner, nouvel_item
from veille.textutil import normaliser_url

RACINE = Path(__file__).resolve().parents[1]
MAINTENANT = datetime(2026, 11, 28, tzinfo=timezone.utc)
SOURCES = {
    "certfr-avis": {"id": "certfr-avis", "nom": "CERT-FR Avis", "poids": 15, "categorie": "avis_securite", "dedupe_titres": False},
    "blog": {"id": "blog", "nom": "Blog", "poids": 5, "categorie": "menace"},
}


def _noteur():
    cfg = yaml.safe_load((RACINE / "config" / "scoring.yaml").read_text(encoding="utf-8"))
    return Noteur(cfg, SOURCES)


def _item(titre, resume="", source="certfr-avis", age_j=0, url=None):
    d = (MAINTENANT - timedelta(days=age_j)).isoformat()
    return nouvel_item(source=SOURCES[source], titre=titre, url=url or f"https://ex.org/{abs(hash(titre))}",
                       date_publication=d, resume_source=resume, maintenant=MAINTENANT)


def test_item_ot_eau_mieux_note_que_it():
    n = _noteur()
    ot = n.noter(_item("Vulnérabilité dans les automates Siemens SIMATIC S7-1500",
                       "Un attaquant peut compromettre un système SCADA d'eau potable."), MAINTENANT)
    it = n.noter(_item("Multiples vulnérabilités dans Mozilla Firefox"), MAINTENANT)
    assert ot["score"] > it["score"]
    assert it["score"] == 15  # seulement le poids de la source, fraîcheur 1.0
    assert ot["fournisseur"] == "Siemens"
    assert any("SCADA" in r for r in ot["regles"])
    assert any("eau potable" in r for r in ot["regles"])
    assert any(r.startswith("fraîcheur") for r in ot["regles"])


def test_reglementaire_et_accents():
    n = _noteur()
    it = n.noter(_item("Transposition de la directive NIS2 : publication du référentiel ReCyF"), MAINTENANT)
    assert it["categorie"] == "reglementaire"
    assert any("réglementaire" in r for r in it["regles"])
    assert it["score"] >= 15 + 20 + 20 + 50


def test_signaux_forts():
    n = _noteur()
    it = _item("Avis X")
    it["kev"], it["cvss"] = True, 9.8
    it = n.noter(it, MAINTENANT)
    assert it["score"] == 15 + 40 + 25


def test_fraicheur():
    n = _noteur()
    neuf = n.noter(_item("Avis A"), MAINTENANT)["score"]
    vieux = n.noter(_item("Avis B", age_j=10), MAINTENANT)["score"]
    tres_vieux = n.noter(_item("Avis C", age_j=1000), MAINTENANT)["score"]
    assert neuf == 15 and vieux == round(15 * 0.5) and tres_vieux == round(15 * 0.1)


def test_mot_court_sans_faux_positif():
    n = _noteur()
    it = n.noter(_item("Nouveau réseau de bureaux", "Une offre de plateau"), MAINTENANT)
    assert not any("mot-clé eau" in r for r in it["regles"])


def test_normalisation_url():
    assert normaliser_url("HTTPS://Ex.org/a/?utm_source=x&b=2#frag") == "https://ex.org/a?b=2"


def test_dedup_url_et_titre():
    a = _item("Ransomware sur une station d'épuration", source="blog", url="https://ex.org/x?utm_medium=rss")
    b = _item("Ransomware sur une station d'épuration", source="blog", url="https://ex.org/x/")
    c = _item("Ransomware sur une station d’épuration !", source="blog", url="https://ex.org/autre")
    liste, n = fusionner([], [a, b, c], SOURCES)
    assert n == 1 and len(liste) == 1


def test_titres_proches_mais_nombres_differents():
    a = _item("Industrial Ransomware Analysis for Q3 2026", source="blog", url="https://ex.org/q3")
    b = _item("Industrial Ransomware Analysis for Q2 2026", source="blog", url="https://ex.org/q2")
    liste, n = fusionner([a], [b], SOURCES)
    assert n == 1 and len(liste) == 2


def test_pas_de_dedup_titre_si_desactive():
    a = _item("Multiples vulnérabilités dans Mitel (17 novembre 2026)", url="https://ex.org/1")
    b = _item("Multiples vulnérabilités dans Mitel (18 novembre 2026)", url="https://ex.org/2")
    liste, n = fusionner([a], [b], SOURCES)
    assert n == 1 and len(liste) == 2
