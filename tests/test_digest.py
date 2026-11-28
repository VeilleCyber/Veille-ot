from datetime import datetime, timedelta, timezone

import pytest

from veille import digest as dg

MAINTENANT = datetime(2026, 11, 30, 6, 0, tzinfo=timezone.utc)
NOMS = {"a": "Source A", "b": "Source B"}


def _it(n, score, age_j, cat="avis_securite", **kw):
    return {"id": f"id{n}", "source": "a", "titre": f"Titre {n}", "url": f"https://ex.org/{n}",
            "date_publication": (MAINTENANT - timedelta(days=age_j)).isoformat(),
            "categorie": cat, "resume_source": f"Extrait {n}", "score": score,
            "kev": False, "cvss": None, **kw}


def test_selection():
    items = [_it(n, score=n, age_j=1) for n in range(15)]
    items.append(_it(99, score=500, age_j=10))           # hors semaine : exclu
    items.append(_it(50, score=1, age_j=2, cat="reglementaire"))
    sante = [{"id": "a", "nom": "Source A", "statut": "ok", "muette": False, "alerte": False},
             {"id": "c", "nom": "Source C", "statut": "erreur", "muette": False, "alerte": False},  # échec isolé
             {"id": "b", "nom": "Source B", "statut": "erreur", "erreur": "Timeout", "muette": True,
              "alerte": True, "dernier_succes": None, "alerte_silence_jours": 14}]
    c = dg.preparer(items, sante, NOMS, MAINTENANT)
    assert [i["score"] for i in c["top"]] == list(range(14, 4, -1))
    assert [i["titre"] for i in c["reglementaire"]] == ["Titre 50"]
    assert [s["nom"] for s in c["sources_ko"]] == ["Source B"]
    sujet, html, texte = dg.rendre(c)
    assert "10 news" in sujet and "1 réglementaire" in sujet and "1 source(s) en alerte" in sujet
    assert "Titre 14" in html and "Titre 14" in texte and "Timeout" in texte
    assert "Titre 99" not in html


def test_contenu_hostile_echappe():
    mechant = _it(1, 10, 1, titre="<script>alert(1)</script>", url="javascript:alert(1)",
                  resume_source='<img src=x onerror="alert(1)">')
    sujet, html, texte = dg.rendre(dg.preparer([mechant], [], NOMS, MAINTENANT))
    assert "<script>" not in html and "&lt;script&gt;" in html
    assert "<img" not in html
    assert "javascript:" not in html


def test_destinataires():
    assert dg._destinataires("a@ex.org, b@ex.fr") == ["a@ex.org", "b@ex.fr"]
    for mauvais in ["", "pas-une-adresse", "a@ex.org\r\nBcc: x@y.z"]:
        with pytest.raises(ValueError):
            dg._destinataires(mauvais)


def test_envoi_smtp_simule(monkeypatch, caplog):
    envoyes = {}

    class FauxSMTP:
        def __init__(self, hote, port, context=None, timeout=None):
            envoyes["hote"], envoyes["port"] = hote, port
            envoyes["tls"] = context is not None
        def __enter__(self):
            return self
        def __exit__(self, *a):
            return False
        def login(self, u, p):
            envoyes["login"] = (u, p)
        def send_message(self, msg):
            envoyes["msg"] = msg

    monkeypatch.setattr(dg.smtplib, "SMTP_SSL", FauxSMTP)
    monkeypatch.setenv("SMTP_USER", "veille@ex.org")
    monkeypatch.setenv("SMTP_PASSWORD", "mot-de-passe-secret")
    monkeypatch.setenv("MAIL_TO", "moi@ex.org")
    monkeypatch.delenv("SMTP_HOST", raising=False)
    monkeypatch.delenv("SMTP_PORT", raising=False)
    caplog.set_level("INFO")
    dg.envoyer("Sujet", "<p>html</p>", "texte")
    assert envoyes["hote"] == "smtp.gmail.com" and envoyes["port"] == 465 and envoyes["tls"]
    msg = envoyes["msg"]
    assert msg["To"] == "moi@ex.org" and msg.is_multipart()
    assert [p.get_content_type() for p in msg.iter_parts()] == ["text/plain", "text/html"]
    assert "mot-de-passe-secret" not in caplog.text and "moi@ex.org" not in caplog.text


def test_envoi_sans_secret(monkeypatch):
    monkeypatch.delenv("SMTP_PASSWORD", raising=False)
    monkeypatch.setenv("SMTP_USER", "veille@ex.org")
    with pytest.raises(ValueError):
        dg.envoyer("s", "h", "t")
