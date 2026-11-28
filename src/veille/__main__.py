"""Point d'entrée : python -m veille [collecter|noter|construire|tout|digest]

  collecter   interroge chaque source, met à jour data/items.json et data/health.json
  noter       recalcule les scores (à refaire chaque jour : la fraîcheur évolue)
  construire  génère le site statique dans build/
  tout        les trois, dans l'ordre
  digest      prépare l'e-mail hebdomadaire (aperçu dans build/) ; --envoyer pour l'envoyer
"""
from __future__ import annotations

import argparse
import logging
import os
import shutil
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import yaml

from . import store
from .http import Client, CollecteInterdite
from .pages import SURVEILLANCES, PageInstable
from .parsers import PARSEURS, parse_kev
from .scoring import Noteur

RACINE = Path(__file__).resolve().parents[2]
CONFIG = RACINE / "config"
DATA = RACINE / "data"
SITE = RACINE / "site"
BUILD = RACINE / "build"

log = logging.getLogger("veille")


def charger_config():
    sources_cfg = yaml.safe_load((CONFIG / "sources.yaml").read_text(encoding="utf-8"))
    scoring_cfg = yaml.safe_load((CONFIG / "scoring.yaml").read_text(encoding="utf-8"))
    sources = {s["id"]: s for s in sources_cfg["sources"] if s.get("actif", True)}
    return sources_cfg.get("parametres", {}), sources, scoring_cfg


def collecter(maintenant: datetime) -> None:
    params, sources, _ = charger_config()
    client = Client(params["user_agent"], params.get("timeout_s", 20))
    limite_age = maintenant - timedelta(days=int(params.get("age_max_jours", 180)))
    historique = store.charger(DATA / "items.json")
    sante = {s["id"]: s for s in store.charger(DATA / "health.json")}
    memoire = store.charger(DATA / "pages.json") or {}  # état des pages surveillées

    for sid, src in sources.items():
        etat = sante.get(sid, {"id": sid})
        etat.update({"nom": src["nom"], "url": src["url"], "type": src["type"],
                     "derniere_tentative": maintenant.isoformat()})
        try:
            reponse = client.get(src["url"])
            if src["type"] == "kev":  # catalogue d'enrichissement, pas d'items
                kev = parse_kev(reponse.content)
                store.sauver(DATA / "kev.json", kev)
                etat.update({"statut": "ok", "erreur": None, "dernier_succes": maintenant.isoformat(),
                             "items_dans_flux": len(kev["cves"]), "nouveaux": 0,
                             "derniere_publication_flux": kev["date"]})
                log.info("%s : %d CVE dans le catalogue", sid, len(kev["cves"]))
                etat["echecs_consecutifs"] = 0
                sante[sid] = etat
                continue
            if src["type"] in SURVEILLANCES:
                items = SURVEILLANCES[src["type"]](reponse.content, src, maintenant, client, memoire)
                # Le jour de la référence sert de point de départ au délai « source muette ».
                etat.setdefault("derniere_publication_flux", maintenant.isoformat())
            else:
                items = PARSEURS[src["type"]](reponse.content, src, maintenant, client)
                items = [i for i in items if datetime.fromisoformat(i["date_publication"]) >= limite_age]
            historique, ajoutes = store.fusionner(historique, items, sources)
            etat.update({"statut": "ok", "erreur": None, "dernier_succes": maintenant.isoformat(),
                         "items_dans_flux": len(items), "nouveaux": ajoutes})
            log.info("%s : %d items dans le flux, %d nouveaux", sid, len(items), ajoutes)
        except CollecteInterdite as e:
            etat.update({"statut": "interdit", "erreur": str(e)})
            log.warning("%s : %s", sid, e)
        except PageInstable as e:
            etat.update({"statut": "instable", "erreur": str(e)})
            log.warning("%s : %s", sid, e)
        except Exception as e:  # une source en échec n'arrête pas les autres
            etat.update({"statut": "erreur", "erreur": f"{type(e).__name__}: {e}"[:300]})
            log.warning("%s : échec %s", sid, etat["erreur"])
        etat["echecs_consecutifs"] = 0 if etat["statut"] == "ok" else etat.get("echecs_consecutifs", 0) + 1
        sante[sid] = etat

    for sid, etat in sante.items():
        etat["items_total"] = sum(1 for i in historique if i["source"] == sid)
    historique = store.archiver_si_necessaire(historique, DATA, maintenant)
    store.sauver(DATA / "items.json", sorted(historique, key=lambda i: i["date_publication"], reverse=True))
    store.sauver(DATA / "health.json", [sante[k] for k in sorted(sante) if k in sources])
    store.sauver(DATA / "pages.json", {k: v for k, v in sorted(memoire.items()) if k in sources})


def noter(maintenant: datetime, sauver: bool = True, items: list[dict] | None = None) -> list[dict]:
    _, sources, scoring_cfg = charger_config()
    noteur = Noteur(scoring_cfg, sources)
    kev = set(store.charger(DATA / "kev.json").get("cves", [])) if (DATA / "kev.json").exists() else set()
    if items is None:
        items = store.charger(DATA / "items.json")
    for it in items:
        it["kev"] = bool(kev.intersection(it.get("cves", [])))
        noteur.noter(it, maintenant)
    if sauver:
        store.sauver(DATA / "items.json", items)
    return items


def construire(maintenant: datetime) -> None:
    params, sources, _ = charger_config()
    if BUILD.exists():
        shutil.rmtree(BUILD)
    shutil.copytree(SITE, BUILD)
    items = store.charger(DATA / "items.json")
    sante = etat_sources(params, sources, items, maintenant)
    meta = {
        "genere_le": maintenant.isoformat(),
        "sources": {sid: s["nom"] for sid, s in sources.items()},
        "alerte_silence_jours": int(params.get("alerte_silence_jours", 14)),
    }
    store.sauver(BUILD / "data" / "items.json", items)
    store.sauver(BUILD / "data" / "health.json", sante)
    store.sauver(BUILD / "data" / "meta.json", meta)
    log.info("site généré dans %s", BUILD)


def etat_sources(params: dict, sources: dict, items: list[dict], maintenant: datetime) -> list[dict]:
    """État de santé de chaque source, avec le drapeau « muette »."""
    sante = store.charger(DATA / "health.json")
    for etat in sante:
        src = sources.get(etat["id"], {})
        jours = int(src.get("alerte_silence_jours", params.get("alerte_silence_jours", 14)))
        dates = [i["date_publication"] for i in items if i["source"] == etat["id"]]
        if etat.get("derniere_publication_flux"):
            dates.append(etat["derniere_publication_flux"])
        etat["derniere_publication"] = max(dates) if dates else None
        etat["alerte_silence_jours"] = jours
        # Muette : aucune publication récente, ou plus de collecte réussie depuis le seuil.
        seuil = maintenant - timedelta(days=jours)
        succes = etat.get("dernier_succes")
        sans_succes = not succes or datetime.fromisoformat(succes) < seuil
        if src.get("type") == "changement_page":
            # Une page réglementaire peut rester stable des mois : seul l'échec de lecture compte.
            etat["muette"] = sans_succes
        else:
            etat["muette"] = sans_succes or not dates or datetime.fromisoformat(max(dates)) < seuil
        # Alerte visible (bandeau, e-mail) : source muette, collecte interdite, ou échec
        # 2 jours de suite. Un échec isolé (site indisponible une nuit) reste dans l'onglet Santé.
        etat["alerte"] = bool(etat["muette"] or etat.get("statut") == "interdit"
                              or (etat.get("statut") != "ok" and etat.get("echecs_consecutifs", 1) >= 2))
    return sante


def digest(maintenant: datetime, envoyer: bool) -> None:
    """E-mail hebdomadaire. Sans --envoyer : écrit seulement un aperçu dans build/."""
    from . import digest as dg

    params, sources, _ = charger_config()
    items = store.charger(DATA / "items.json")
    noter(maintenant, sauver=False, items=items)
    sante = etat_sources(params, sources, items, maintenant)
    contenu = dg.preparer(items, sante, {sid: s["nom"] for sid, s in sources.items()}, maintenant,
                          url_site=os.environ.get("URL_SITE", ""))
    sujet, html, texte = dg.rendre(contenu)
    BUILD.mkdir(exist_ok=True)
    (BUILD / "digest.html").write_text(html, encoding="utf-8")
    (BUILD / "digest.txt").write_text(texte, encoding="utf-8")
    log.info("aperçu du digest : %s (%d items)", BUILD / "digest.html", len(contenu["top"]))
    if envoyer:
        dg.envoyer(sujet, html, texte)


def main(argv=None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s", stream=sys.stdout)
    p = argparse.ArgumentParser(prog="veille")
    p.add_argument("etape", choices=["collecter", "noter", "construire", "tout", "digest"])
    p.add_argument("--envoyer", action="store_true", help="digest : envoie réellement l'e-mail")
    args = p.parse_args(argv)
    maintenant = datetime.now(timezone.utc).replace(microsecond=0)
    if args.etape == "digest":
        digest(maintenant, args.envoyer)
        return 0
    if args.etape in ("collecter", "tout"):
        collecter(maintenant)
    if args.etape in ("noter", "tout"):
        noter(maintenant)
    if args.etape in ("construire", "tout"):
        construire(maintenant)
    return 0


if __name__ == "__main__":
    sys.exit(main())
