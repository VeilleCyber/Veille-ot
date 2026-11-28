"""Surveillance des pages sans flux : pas de faux positif, vrais changements détectés."""
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from veille import pages
from veille.pages import PageInstable, changement_page, extraire_lignes, liste_liens

FIX = Path(__file__).parent / "fixtures"
J0 = datetime(2026, 11, 28, 5, 0, tzinfo=timezone.utc)
J1 = J0 + timedelta(days=1)


@pytest.fixture(autouse=True)
def sans_pause(monkeypatch):
    monkeypatch.setattr(pages, "PAUSE_RELECTURE_S", 0)


class Client:
    """Renvoie successivement les contenus fournis, quelle que soit l'URL."""
    def __init__(self, *reponses, par_url=None):
        self.reponses = list(reponses)
        self.par_url = par_url or {}

    def get(self, url):
        contenu = self.par_url.get(url) if url in self.par_url else self.reponses.pop(0)

        class R:
            content = contenu.encode() if isinstance(contenu, str) else contenu
        return R()


def page(corps, bruit="12"):
    return f"""<html><head><script>var nonce="{bruit}";</script></head><body>
    <nav>Menu {bruit}</nav><main><h1>Directive NIS 2</h1>{corps}
    <p>Page mise à jour le</p><p>{bruit} novembre 2026</p></main>
    <footer>© {bruit}</footer></body></html>"""


SRC = {"id": "p", "nom": "Page NIS 2", "url": "https://ex.gouv.fr/nis2", "categorie": "reglementaire",
       "selecteur": "main", "seuil_caracteres": 20}


def test_premier_passage_reference_seulement():
    memoire = {}
    assert changement_page(page("<p>Texte</p>").encode(), SRC, J0, None, memoire) == []
    assert memoire["p"]["lignes"] == ["Directive NIS 2", "Texte"]


def test_pas_de_faux_positif_sur_le_bruit():
    """Jetons, menus, pied de page et date « mise à jour le » qui changent : pas d'alerte."""
    memoire = {}
    changement_page(page("<p>Texte</p>", bruit="1").encode(), SRC, J0, None, memoire)
    autre = page("<p>Texte</p>", bruit="27").encode()
    assert changement_page(autre, SRC, J1, Client(), memoire) == []


def test_vrai_changement_detecte():
    memoire = {}
    changement_page(page("<p>Transposition en cours.</p>").encode(), SRC, J0, None, memoire)
    nouveau = page("<p>Transposition en cours.</p><p>Le décret d'application a été publié au Journal officiel.</p>")
    items = changement_page(nouveau.encode(), SRC, J1, Client(nouveau), memoire)
    assert len(items) == 1
    it = items[0]
    assert it["titre"] == "Changement détecté : Page NIS 2"
    assert it["url"] == SRC["url"] and it["changement"] is True
    assert it["resume_source"].startswith("Ajouté : Le décret d'application")
    assert it["categorie"] == "reglementaire"
    # Le même changement n'est pas signalé deux fois.
    assert changement_page(nouveau.encode(), SRC, J1 + timedelta(days=1), Client(), memoire) == []


def test_changement_mineur_ignore():
    memoire = {}
    changement_page(page("<p>Version 1.0</p>").encode(), SRC, J0, None, memoire)
    assert changement_page(page("<p>Version 1.1</p>").encode(), SRC, J1, Client(page("<p>Version 1.1</p>")), memoire) == []


def test_page_instable():
    memoire = {}
    changement_page(page("<p>A</p>").encode(), SRC, J0, None, memoire)
    with pytest.raises(PageInstable):
        changement_page(page("<p>Contenu aléatoire 111111111111111111111</p>").encode(), SRC, J1,
                        Client(page("<p>Contenu aléatoire 222222222222222222222</p>")), memoire)


def test_senat_page_reelle():
    html = (FIX / "senat_pjl24-033.html").read_bytes()
    lignes = extraire_lignes(html, "main")
    assert "Page mise à jour le" not in lignes and "28 novembre 2026" not in lignes
    assert any("Texte n° 366 modifié par l'Assemblée nationale le 17 novembre 2026" in l for l in lignes)
    # Seule la date de mise à jour change le lendemain : aucune alerte.
    memoire = {}
    src = dict(SRC, id="senat", url="https://www.senat.fr/dossier-legislatif/pjl24-033.html")
    changement_page(html, src, J0, None, memoire)
    lendemain = html.replace("28 novembre 2026".encode(), "29 novembre 2026".encode())
    assert changement_page(lendemain, src, J1, Client(lendemain), memoire) == []


ENISA = {"id": "enisa", "nom": "ENISA", "url": "https://www.enisa.europa.eu/news",
         "selecteur": 'main a[href^="/news/"]', "categorie": "menace", "max_nouveaux": 5}


def test_liste_liens_enisa():
    html = (FIX / "enisa_news.html").read_text(encoding="utf-8")
    memoire = {}
    assert liste_liens(html.encode(), ENISA, J0, None, memoire) == []   # référence
    n = len(memoire["enisa"]["liens"])
    assert n >= 10 and all(u.startswith("https://www.enisa.europa.eu/news/") for u in memoire["enisa"]["liens"])
    # Même page le lendemain : rien de nouveau.
    assert liste_liens(html.encode(), ENISA, J1, None, memoire) == []
    # Un nouvel article apparaît : un item, avec la description de l'article.
    ajout = html.replace("<main", '<main><a href="/news/nouvel-avis-eau">Water sector threat report</a>', 1)
    article = '<html><head><meta property="og:description" content="ENISA publie un rapport &lt;b&gt;eau&lt;/b&gt;."></head></html>'
    client = Client(par_url={"https://www.enisa.europa.eu/news/nouvel-avis-eau": article})
    items = liste_liens(ajout.encode(), ENISA, J1, client, memoire)
    assert [i["titre"] for i in items] == ["Water sector threat report"]
    assert items[0]["url"] == "https://www.enisa.europa.eu/news/nouvel-avis-eau"
    assert items[0]["resume_source"] == "ENISA publie un rapport eau."


def test_liste_liens_refonte_sans_inondation():
    memoire = {"enisa": {"liens": ["https://www.enisa.europa.eu/news/ancien"]}}
    html = "<main>" + "".join(f'<a href="/news/a{i}">A{i}</a>' for i in range(20)) + "</main>"
    with pytest.raises(ValueError, match="refonte"):
        liste_liens(html.encode(), ENISA, J1, None, memoire)
    assert len(memoire["enisa"]["liens"]) == 21  # enregistrés : pas de rafale le lendemain


def test_liste_liens_ignore_autres_sites_et_javascript():
    memoire = {"enisa": {"liens": []}}
    html = ('<main><a href="https://evil.example/news/x">X</a><a href="javascript:alert(1)">Y</a>'
            '<a href="/news/ok">OK</a></main>')
    items = liste_liens(html.encode(), ENISA, J1, None, memoire)
    assert [i["url"] for i in items] == ["https://www.enisa.europa.eu/news/ok"]
