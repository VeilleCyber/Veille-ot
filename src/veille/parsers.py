"""Parseurs de sources. Chaque parseur reçoit le contenu brut et la config de la
source, et renvoie une liste d'items au format commun (voir store.nouvel_item)."""
from __future__ import annotations

import calendar
from datetime import datetime, timezone

import feedparser

from .store import nouvel_item
from .textutil import html_vers_texte, url_sure


def _date(entry) -> str | None:
    for champ in ("published_parsed", "updated_parsed"):
        t = entry.get(champ)
        if t:
            return datetime.fromtimestamp(calendar.timegm(t), tz=timezone.utc).isoformat()
    return None


def parse_rss(contenu: bytes, source: dict, maintenant: datetime) -> list[dict]:
    flux = feedparser.parse(contenu)
    if flux.bozo and not flux.entries:
        raise ValueError(f"flux illisible : {flux.get('bozo_exception')}")
    items = []
    for e in flux.entries:
        url = url_sure(e.get("link"))
        titre = html_vers_texte(e.get("title"), max_len=300)
        if not url or not titre:
            continue
        items.append(nouvel_item(
            source=source,
            titre=titre,
            url=url,
            date_publication=_date(e),
            resume_source=html_vers_texte(e.get("summary")),
            maintenant=maintenant,
        ))
    return items


PARSEURS = {
    "rss": parse_rss,
}
