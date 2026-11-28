"""Parseurs de sources.

Chaque parseur reçoit le contenu brut, la config de la source, la date courante et le
client HTTP (pour les formats qui demandent plusieurs requêtes, comme CSAF), et renvoie
une liste d'items au format commun (voir store.nouvel_item).
"""
from __future__ import annotations

import calendar
import csv
import io
import json
import logging
import re
from datetime import datetime, timedelta, timezone
from urllib.parse import urljoin

import feedparser

from .store import nouvel_item
from .textutil import html_vers_texte, url_sure

log = logging.getLogger("veille")


def _date_entree(entry) -> str | None:
    for champ in ("published_parsed", "updated_parsed"):
        t = entry.get(champ)
        if t:
            return datetime.fromtimestamp(calendar.timegm(t), tz=timezone.utc).isoformat()
    return None


def _date_iso(texte: str | None) -> str | None:
    if not texte:
        return None
    try:
        d = datetime.fromisoformat(texte.replace("Z", "+00:00"))
    except ValueError:
        return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return d.astimezone(timezone.utc).replace(microsecond=0).isoformat()


def _entrees_rss(contenu: bytes):
    debut = contenu[:500].lstrip().lower()
    if debut.startswith((b"<!doctype html", b"<html")):
        raise ValueError("le serveur a renvoyé une page HTML au lieu du flux (erreur ou anti-robot passager)")
    flux = feedparser.parse(contenu)
    if flux.bozo and not flux.entries:
        raise ValueError(f"flux illisible : {flux.get('bozo_exception')}")
    return flux.entries


# ---------------------------------------------------------------- RSS / Atom générique
def parse_rss(contenu: bytes, source: dict, maintenant: datetime, client=None) -> list[dict]:
    items = []
    for e in _entrees_rss(contenu):
        url = url_sure(e.get("link"))
        titre = html_vers_texte(e.get("title"), max_len=300)
        if not url or not titre:
            continue
        items.append(nouvel_item(
            source=source, titre=titre, url=url, date_publication=_date_entree(e),
            resume_source=html_vers_texte(e.get("summary")), maintenant=maintenant,
        ))
    return items


# ---------------------------------------------------------------- CISA ICS Advisories
_SECTEURS = re.compile(r"Critical Infrastructure Sectors?\s*:\s*(.+?)\s+(?:Countries|Company Headquarters)", re.S)
_CVSS_CISA = re.compile(r"\bv[34]\s+(\d{1,2}\.\d)\b")


def parse_cisa_ics(contenu: bytes, source: dict, maintenant: datetime, client=None) -> list[dict]:
    """Flux RSS CISA ICS : l'extrait est un long avis HTML. On en garde le résumé,
    les secteurs concernés (dont « Water and Wastewater Systems ») et le CVSS max."""
    items = []
    for e in _entrees_rss(contenu):
        url = url_sure(e.get("link"))
        titre = html_vers_texte(e.get("title"), max_len=300)
        if not url or not titre:
            continue
        complet = html_vers_texte(e.get("summary"), max_len=100_000)
        m = _SECTEURS.search(complet)
        secteurs = m.group(1).strip() if m else ""
        resume = complet.split("The following versions")[0]
        resume = re.sub(r"^.*?\bSummary\b", "", resume, count=1, flags=re.S).strip()
        if secteurs:
            resume = f"Secteurs : {secteurs}. {resume}"
        it = nouvel_item(source=source, titre=titre, url=url, date_publication=_date_entree(e),
                         resume_source=html_vers_texte(resume), maintenant=maintenant)
        scores = [float(s) for s in _CVSS_CISA.findall(complet)]
        it["cvss"] = max(scores) if scores else None
        it["cves"] = sorted(set(it["cves"]) | set(re.findall(r"CVE-\d{4}-\d{4,7}", complet)))
        items.append(it)
    return items


# ---------------------------------------------------------------- CSAF (changes.csv)
def _csaf_vers_item(doc: dict, url_json: str, source: dict, maintenant: datetime) -> dict | None:
    d = doc.get("document", {})
    titre = html_vers_texte(d.get("title"), max_len=300)
    if not titre:
        return None
    refs = d.get("references", [])
    url = next((r["url"] for r in refs if r.get("category") == "self" and ".pdf" in r.get("url", "").lower()), None)
    url = url_sure(url) or url_json
    notes = [n.get("text", "") for n in d.get("notes", []) if n.get("category") in ("summary", "description")]
    for v in doc.get("vulnerabilities", []):
        notes += [n.get("text", "") for n in v.get("notes", []) if n.get("category") in ("summary", "description")]
    tracking = d.get("tracking", {})
    it = nouvel_item(source=source, titre=titre, url=url,
                     date_publication=_date_iso(tracking.get("initial_release_date")),
                     resume_source=html_vers_texte(" ".join(notes[:2])), maintenant=maintenant)
    scores = []
    for v in doc.get("vulnerabilities", []):
        if v.get("cve"):
            it["cves"].append(v["cve"])
        for s in v.get("scores", []):
            for cle in ("cvss_v4", "cvss_v3"):
                if isinstance(s.get(cle), dict) and "baseScore" in s[cle]:
                    scores.append(float(s[cle]["baseScore"]))
    it["cves"] = sorted(set(it["cves"]))
    it["cvss"] = max(scores) if scores else None
    return it


def parse_csaf(contenu: bytes, source: dict, maintenant: datetime, client=None) -> list[dict]:
    """Fournisseur CSAF : lit changes.csv, puis télécharge les documents modifiés
    récemment (au plus `max_documents`, sur `jours` jours) pour limiter les requêtes."""
    jours = int(source.get("jours", 30))
    max_docs = int(source.get("max_documents", 10))
    limite = maintenant - timedelta(days=jours)
    lignes = []
    for row in csv.reader(io.StringIO(contenu.decode("utf-8", "replace"))):
        if len(row) < 2 or not row[0].endswith(".json"):
            continue
        d = _date_iso(row[1])
        if d and datetime.fromisoformat(d) >= limite:
            lignes.append((d, row[0]))
    lignes.sort(reverse=True)
    items = []
    for _, chemin in lignes[:max_docs]:
        url_json = urljoin(source["url"], chemin)
        try:
            doc = json.loads(client.get(url_json).content)
            it = _csaf_vers_item(doc, url_json, source, maintenant)
            if it:
                items.append(it)
        except Exception as e:  # un document en erreur n'empêche pas les autres
            log.warning("%s : document %s ignoré (%s)", source["id"], chemin, type(e).__name__)
    return items


# ---------------------------------------------------------------- ransomware.live (API v2)
_ONION = re.compile(r"\.onion\b", re.I)


def parse_ransomware_live(contenu: bytes, source: dict, maintenant: datetime, client=None) -> list[dict]:
    """Victimes revendiquées par des groupes de ransomware, filtrées sur les secteurs
    suivis (`secteurs`) ou un motif eau (`motif`).

    Précautions : on ne reprend NI la description (souvent générée par IA ou détaillant
    les données volées), NI le lien vers le site de fuite (.onion). Le lien pointe vers
    la fiche ransomware.live. L'extrait rappelle qu'il s'agit d'une revendication."""
    secteurs = set(source.get("secteurs", []))
    motif = re.compile(source["motif"], re.I) if source.get("motif") else None
    items = []
    for v in json.loads(contenu):
        victime = html_vers_texte(str(v.get("victim") or ""), max_len=150)
        activite = str(v.get("activity") or "")
        texte = f"{victime} {v.get('domain') or ''}"
        if not victime or not (activite in secteurs or (motif and motif.search(texte))):
            continue
        url = url_sure(v.get("url"))
        if not url or _ONION.search(url):
            continue
        groupe = html_vers_texte(str(v.get("group") or "inconnu"), max_len=60)
        pays = html_vers_texte(str(v.get("country") or "?"), max_len=10)
        date = _date_iso(v.get("attackdate")) or _date_iso(v.get("discovered"))
        resume = (f"Revendication non vérifiée publiée par le groupe {groupe}. "
                  f"Secteur : {activite or 'inconnu'}. Pays : {pays}.")
        items.append(nouvel_item(
            source=source, titre=f"Ransomware : {victime} revendiqué par {groupe} ({pays})",
            url=url, date_publication=date, resume_source=resume, maintenant=maintenant))
    return items


# ---------------------------------------------------------------- CISA KEV (enrichissement)
def parse_kev(contenu: bytes) -> dict:
    """Catalogue KEV : sert à marquer les items dont une CVE y figure."""
    d = json.loads(contenu)
    cves = sorted({v["cveID"].upper() for v in d.get("vulnerabilities", []) if v.get("cveID")})
    return {"version": d.get("catalogVersion"), "date": _date_iso(d.get("dateReleased")), "cves": cves}


PARSEURS = {
    "rss": parse_rss,
    "cisa_ics": parse_cisa_ics,
    "csaf": parse_csaf,
    "ransomware_live": parse_ransomware_live,
}
