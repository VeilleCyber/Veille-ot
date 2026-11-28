"""Client HTTP courtois : User-Agent explicite, timeout, respect de robots.txt."""
from __future__ import annotations

import urllib.robotparser
from urllib.parse import urlsplit

import requests

TAILLE_MAX = 5 * 1024 * 1024  # 5 Mo : au-delà, on considère la réponse anormale


class CollecteInterdite(Exception):
    """La source interdit la collecte automatisée (robots.txt)."""


class Client:
    def __init__(self, user_agent: str, timeout: float = 20):
        self.user_agent = user_agent
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": user_agent, "Accept-Language": "fr,en;q=0.8"})
        self._robots: dict[str, urllib.robotparser.RobotFileParser] = {}

    def _robots_pour(self, url: str) -> urllib.robotparser.RobotFileParser:
        p = urlsplit(url)
        base = f"{p.scheme}://{p.netloc}"
        if base not in self._robots:
            rp = urllib.robotparser.RobotFileParser()
            try:
                r = self.session.get(base + "/robots.txt", timeout=self.timeout)
                if r.status_code in (401, 403):
                    rp.disallow_all = True
                elif r.status_code >= 400 or "html" in r.headers.get("Content-Type", ""):
                    rp.allow_all = True  # pas de robots.txt exploitable : autorisé par défaut
                else:
                    rp.parse(r.text.splitlines())
            except requests.RequestException:
                rp.allow_all = True
            self._robots[base] = rp
        return self._robots[base]

    def get(self, url: str) -> requests.Response:
        if not self._robots_pour(url).can_fetch(self.user_agent, url):
            raise CollecteInterdite(f"robots.txt interdit la collecte de {url}")
        r = self.session.get(url, timeout=self.timeout, stream=True)
        r.raise_for_status()
        # Redirections : pas de passage de https à http, et robots.txt revérifié si l'hôte change.
        depart, arrivee = urlsplit(url), urlsplit(r.url)
        if depart.scheme == "https" and arrivee.scheme != "https":
            r.close()
            raise ValueError(f"redirection non chiffrée refusée vers {arrivee.netloc}")
        if arrivee.netloc != depart.netloc and not self._robots_pour(r.url).can_fetch(self.user_agent, r.url):
            r.close()
            raise CollecteInterdite(f"robots.txt interdit la collecte de {r.url}")
        contenu = r.raw.read(TAILLE_MAX + 1, decode_content=True)
        if len(contenu) > TAILLE_MAX:
            raise ValueError("réponse trop volumineuse")
        r._content = contenu
        return r
