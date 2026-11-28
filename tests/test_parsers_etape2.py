"""Parseurs des sources fournisseurs et menaces (étape 2), sur exemples figés."""
from datetime import datetime, timezone
from pathlib import Path

from veille.parsers import parse_cisa_ics, parse_csaf, parse_kev, parse_rss

FIX = Path(__file__).parent / "fixtures"
MAINTENANT = datetime(2026, 11, 28, tzinfo=timezone.utc)


def _src(sid, **kw):
    return {"id": sid, "nom": sid, "categorie": "avis_securite", **kw}


def test_siemens_atom():
    items = parse_rss((FIX / "siemens.atom").read_bytes(), _src("siemens"), MAINTENANT)
    assert len(items) == 15
    it = items[0]
    assert it["url"] == "https://cert-portal.siemens.com/productcert/html/ssa-898633.html"
    assert it["titre"].startswith("SSA-898633")
    assert it["date_publication"].startswith("2026-11-27")
    assert it["resume_source"] and "<" not in it["resume_source"]


def test_cisa_ics():
    items = parse_cisa_ics((FIX / "cisa_ics.xml").read_bytes(), _src("cisa-ics"), MAINTENANT)
    assert len(items) == 5
    it = next(i for i in items if i["url"].endswith("icsa-26-328-01"))
    assert it["titre"] == "AutomationDirect C-More EA9 Programming Software"
    assert it["cvss"] == 7.8
    assert "CVE-2026-127280" in it["cves"]
    assert it["resume_source"].startswith("Secteurs : Critical Manufacturing, Energy, Water and Wastewater Systems.")
    assert "View CSAF" not in it["resume_source"]
    assert len(it["resume_source"]) <= 600


class _ClientFige:
    """Remplace le client HTTP : sert les documents CSAF depuis tests/fixtures."""
    def __init__(self):
        self.demandes = []

    def get(self, url):
        self.demandes.append(url)
        nom = "schneider_" + url.rsplit("/", 1)[1]
        chemin = FIX / nom
        if not chemin.exists():
            raise FileNotFoundError(nom)

        class R:
            content = chemin.read_bytes()
        return R()


def test_schneider_csaf():
    client = _ClientFige()
    src = _src("schneider", url="https://www.se.com/.well-known/csaf/changes.csv",
               jours=30, max_documents=3, fournisseur="Schneider Electric")
    items = parse_csaf((FIX / "schneider_changes.csv").read_bytes(), src, MAINTENANT, client)
    # Seuls les documents modifiés depuis 30 jours sont demandés (2 ici), les plus récents
    # d'abord ; un document introuvable est ignoré sans faire échouer la source.
    assert len(client.demandes) == 2
    items_limite = parse_csaf((FIX / "schneider_changes.csv").read_bytes(),
                              dict(src, jours=400, max_documents=3), MAINTENANT, _ClientFige())
    assert len(items_limite) == 1  # max_documents respecté (3 demandés, 1 seul en fixture)
    assert client.demandes[0] == "https://www.se.com/.well-known/csaf/2026/sevd-2026-328-01.json"
    assert len(items) == 1
    it = items[0]
    assert it["titre"] == "Oracle Java SE and OpenJDK (Java4Shell) vulnerability"
    assert it["cvss"] == 8.1
    assert it["cves"] == ["CVE-2026-114938"]
    assert it["url"].startswith("https://download.schneider-electric.com/files?p_Doc_Ref=SEVD-2026-328-01")
    assert it["date_publication"] == "2026-11-24T22:00:00+00:00"


def test_kev():
    kev = parse_kev((FIX / "kev.json").read_bytes())
    assert len(kev["cves"]) == 5 and "CVE-2026-136716" in kev["cves"]
    assert kev["date"].startswith("2026-11-27")


def test_dragos():
    items = parse_rss((FIX / "dragos.xml").read_bytes(), _src("dragos"), MAINTENANT)
    assert len(items) == 3
    assert items[0]["titre"] == "Industrial Ransomware Analysis for Q3 2026"
    assert "ransomware" in items[0]["resume_source"].lower()
