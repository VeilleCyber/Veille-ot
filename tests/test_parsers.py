"""Un test par source, sur un exemple de flux figé (tests/fixtures/)."""
from datetime import datetime, timezone
from pathlib import Path

import pytest

from veille.parsers import parse_rss

FIX = Path(__file__).parent / "fixtures"
MAINTENANT = datetime(2026, 11, 28, tzinfo=timezone.utc)


def _src(sid, cat="avis_securite"):
    return {"id": sid, "nom": sid, "categorie": cat}


@pytest.mark.parametrize("fichier,sid,prefixe", [
    ("certfr_alerte.xml", "certfr-alertes", "https://www.cert.cyber.gouv.fr/alerte/"),
    ("certfr_avis.xml", "certfr-avis", "https://www.cert.cyber.gouv.fr/avis/"),
    ("certfr_actualite.xml", "certfr-actualites", "https://www.cert.cyber.gouv.fr/actualite/"),
])
def test_certfr(fichier, sid, prefixe):
    items = parse_rss((FIX / fichier).read_bytes(), _src(sid), MAINTENANT)
    assert len(items) == 40
    for it in items:
        assert it["url"].startswith(prefixe)
        assert it["titre"] and "<" not in it["titre"]
        assert "<" not in it["resume_source"]
        assert it["date_publication"].endswith("+00:00")
        assert it["source"] == sid and len(it["id"]) == 16
    assert len({it["id"] for it in items}) == 40


def test_certfr_avis_contenu():
    items = parse_rss((FIX / "certfr_avis.xml").read_bytes(), _src("certfr-avis"), MAINTENANT)
    it = next(i for i in items if "CERTFR-2026-AVI-1547" in i["url"])
    assert it["titre"] == "Multiples vulnérabilités dans Mitel MiCollab (17 novembre 2026)"
    assert it["date_publication"].startswith("2026-11-17")
    assert "exécution de code arbitraire" in it["resume_source"]


def test_astee():
    items = parse_rss((FIX / "astee.xml").read_bytes(), _src("astee", "autre"), MAINTENANT)
    assert len(items) == 10
    it = items[0]
    assert it["titre"] == "L’Astee partenaire du salon STEP by Pollutec"
    assert it["url"] == "https://www.astee.org/lastee-partenaire-du-salon-step-by-pollutec/"
    # Le HTML et la mention automatique WordPress sont retirés de l'extrait.
    assert "<p>" not in it["resume_source"]
    assert "apparu en premier" not in it["resume_source"]
    assert it["resume_source"].startswith("Le salon STEP by Pollutec")


def test_page_html_au_lieu_du_flux():
    with pytest.raises(ValueError, match="page HTML"):
        parse_rss(b"<!DOCTYPE html><html><body>Access denied</body></html>", _src("x"), MAINTENANT)


def test_flux_hostile():
    """Un flux malveillant ne doit produire ni balise, ni lien non http(s)."""
    flux = b"""<?xml version="1.0"?><rss version="2.0"><channel><title>x</title>
    <item><title>&lt;img src=x onerror=alert(1)&gt;Titre</title><link>https://ex.org/a</link>
      <description>&lt;script&gt;alert(1)&lt;/script&gt;&lt;b&gt;gras&lt;/b&gt; texte</description></item>
    <item><title>Piege</title><link>javascript:alert(1)</link></item>
    </channel></rss>"""
    items = parse_rss(flux, _src("x"), MAINTENANT)
    assert len(items) == 1
    assert items[0]["titre"] == "Titre"
    assert items[0]["resume_source"] == "gras texte"
