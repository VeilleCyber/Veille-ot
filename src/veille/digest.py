"""E-mail hebdomadaire : sélection, rendu HTML + texte (Jinja2), envoi SMTP.

Le contenu vient de sources non fiables : le gabarit HTML est rendu avec
l'échappement automatique de Jinja2, et seuls les liens http(s) sont gardés.
Les identifiants SMTP ne viennent que de variables d'environnement (secrets
GitHub) et ne sont jamais écrits dans les logs.
"""
from __future__ import annotations

import logging
import os
import re
import smtplib
import ssl
from datetime import datetime, timedelta
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape

from .textutil import url_sure

log = logging.getLogger("veille")
GABARITS = Path(__file__).parent / "templates"
NB_TOP = 10
_ADRESSE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
CATEGORIES = {"reglementaire": "Réglementaire", "avis_securite": "Avis de sécurité",
              "menace": "Menace", "produit": "Produit", "autre": "Autre"}


def _date_fr(iso: str | None) -> str:
    if not iso:
        return "—"
    return datetime.fromisoformat(iso).strftime("%d/%m/%Y")


def preparer(items: list[dict], sante: list[dict], noms_sources: dict[str, str],
             maintenant: datetime, url_site: str = "") -> dict:
    depuis = maintenant - timedelta(days=7)
    semaine = [i for i in items if datetime.fromisoformat(i["date_publication"]) >= depuis]

    def vue(i: dict) -> dict:
        return {
            "titre": i["titre"], "url": url_sure(i.get("url")),
            "source": noms_sources.get(i["source"], i["source"]),
            "date": _date_fr(i["date_publication"]), "score": i.get("score", 0),
            "categorie": CATEGORIES.get(i.get("categorie"), i.get("categorie") or ""),
            "extrait": i.get("resume_source") or "", "kev": bool(i.get("kev")), "cvss": i.get("cvss"),
        }

    top = sorted(semaine, key=lambda i: (-i.get("score", 0), i["date_publication"]))[:NB_TOP]
    regl = sorted((i for i in semaine if i.get("categorie") == "reglementaire"),
                  key=lambda i: i["date_publication"], reverse=True)
    ko = [{"nom": s.get("nom", s["id"]), "statut": s.get("statut"),
           "erreur": s.get("erreur") or "", "muette": bool(s.get("muette")),
           "dernier_succes": _date_fr(s.get("dernier_succes")),
           "silence": s.get("alerte_silence_jours")}
          for s in sante if s.get("statut") != "ok" or s.get("muette")]
    return {
        "debut": _date_fr(depuis.isoformat()), "fin": _date_fr(maintenant.isoformat()),
        "nb_semaine": len(semaine), "top": [vue(i) for i in top],
        "reglementaire": [vue(i) for i in regl], "sources_ko": ko,
        "url_site": url_sure(url_site) or "",
    }


def rendre(contenu: dict) -> tuple[str, str, str]:
    """Renvoie (sujet, html, texte)."""
    html_env = Environment(loader=FileSystemLoader(GABARITS), undefined=StrictUndefined,
                           autoescape=select_autoescape(["html"]))
    txt_env = Environment(loader=FileSystemLoader(GABARITS), undefined=StrictUndefined,
                          autoescape=False, keep_trailing_newline=True)
    html = html_env.get_template("digest.html").render(**contenu)
    texte = txt_env.get_template("digest.txt").render(**contenu)
    sujet = (f"Veille OT Eau — semaine du {contenu['debut']} : {len(contenu['top'])} news, "
             f"{len(contenu['reglementaire'])} réglementaire(s), "
             f"{len(contenu['sources_ko'])} source(s) en alerte")
    return sujet, html, texte


def _destinataires(brut: str) -> list[str]:
    adresses = [a.strip() for a in brut.split(",") if a.strip()]
    if not adresses or not all(_ADRESSE.fullmatch(a) for a in adresses):
        raise ValueError("MAIL_TO absent ou mal formé (adresses séparées par des virgules)")
    return adresses


def envoyer(sujet: str, html: str, texte: str) -> None:
    hote = os.environ.get("SMTP_HOST") or "smtp.gmail.com"
    port = int(os.environ.get("SMTP_PORT") or 465)
    utilisateur = os.environ.get("SMTP_USER", "")
    mot_de_passe = os.environ.get("SMTP_PASSWORD", "")
    if not utilisateur or not mot_de_passe:
        raise ValueError("SMTP_USER ou SMTP_PASSWORD manquant (secrets GitHub)")
    a = _destinataires(os.environ.get("MAIL_TO", ""))

    msg = EmailMessage()
    msg["Subject"] = sujet.replace("\r", " ").replace("\n", " ")
    msg["From"] = utilisateur
    msg["To"] = ", ".join(a)
    msg["Date"] = formatdate(localtime=False)
    msg["Message-ID"] = make_msgid(domain=utilisateur.split("@")[-1])
    msg.set_content(texte)
    msg.add_alternative(html, subtype="html")

    contexte = ssl.create_default_context()
    try:
        if port == 465:
            with smtplib.SMTP_SSL(hote, port, context=contexte, timeout=30) as smtp:
                smtp.login(utilisateur, mot_de_passe)
                smtp.send_message(msg)
        else:
            with smtplib.SMTP(hote, port, timeout=30) as smtp:
                smtp.starttls(context=contexte)
                smtp.login(utilisateur, mot_de_passe)
                smtp.send_message(msg)
    except smtplib.SMTPAuthenticationError:
        # Message volontairement générique : la réponse du serveur peut contenir des détails du compte.
        raise RuntimeError("authentification SMTP refusée : vérifier SMTP_USER / SMTP_PASSWORD") from None
    log.info("e-mail envoyé à %d destinataire(s)", len(a))
