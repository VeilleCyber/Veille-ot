"""Nettoyage de texte, normalisation d'URL et identifiants stables.

Tout le contenu venant des sources est considéré comme NON FIABLE : on n'en garde
que du texte brut (aucune balise), qui sera de toute façon échappé à l'affichage.
"""
from __future__ import annotations

import hashlib
import re
import unicodedata
import warnings
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from bs4 import BeautifulSoup, MarkupResemblesLocatorWarning

warnings.filterwarnings("ignore", category=MarkupResemblesLocatorWarning)

RESUME_MAX = 600

# Mentions automatiques ajoutées par WordPress en fin d'extrait.
_BOILERPLATE = [
    re.compile(r"L.article .{0,300}? est apparu en premier sur .*$", re.S),
    re.compile(r"The post .{0,300}? appeared first on .*$", re.S),
]
_TRACKING_PARAMS = re.compile(r"^(utm_|fbclid$|gclid$|mc_cid$|mc_eid$)")
_CVE = re.compile(r"\bCVE-\d{4}-\d{4,7}\b", re.I)


def html_vers_texte(fragment: str | None, max_len: int = RESUME_MAX) -> str:
    """Convertit un fragment HTML non fiable en texte brut court."""
    if not fragment:
        return ""
    soup = BeautifulSoup(fragment, "html.parser")
    for tag in soup(["script", "style", "iframe", "object", "noscript"]):
        tag.decompose()
    texte = soup.get_text(" ")
    for motif in _BOILERPLATE:
        texte = motif.sub("", texte)
    # Supprime les caractères de contrôle (sauf espaces) et compacte les blancs.
    texte = "".join(c for c in texte if c.isprintable() or c.isspace())
    texte = re.sub(r"\s+", " ", texte).strip()
    texte = re.sub(r" ([.,)])", r"\1", texte)  # espace laissée par le découpage des balises
    if len(texte) > max_len:
        texte = texte[: max_len - 1].rsplit(" ", 1)[0] + "…"
    return texte


def sans_accents(texte: str) -> str:
    """Minuscules sans accents, pour l'application des règles."""
    decompose = unicodedata.normalize("NFKD", texte.lower())
    return "".join(c for c in decompose if not unicodedata.combining(c))


def normaliser_url(url: str) -> str:
    """URL canonique pour la déduplication (schéma/hôte en minuscules, sans
    fragment, sans paramètres de pistage, sans « / » final)."""
    parts = urlsplit(url.strip())
    query = urlencode(
        sorted((k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True)
               if not _TRACKING_PARAMS.match(k.lower()))
    )
    path = parts.path.rstrip("/") or "/"
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), path, query, ""))


def url_sure(url: str | None) -> str | None:
    """Ne garde que les liens http(s) : refuse javascript:, data:, etc."""
    if not url:
        return None
    url = url.strip()
    if urlsplit(url).scheme.lower() not in ("http", "https"):
        return None
    return url


def id_stable(url_normalisee: str) -> str:
    return hashlib.sha256(url_normalisee.encode("utf-8")).hexdigest()[:16]


def titre_normalise(titre: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", sans_accents(titre)).strip()


def extraire_cves(texte: str) -> list[str]:
    return sorted({m.upper() for m in _CVE.findall(texte or "")})
