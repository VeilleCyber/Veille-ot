"""Client HTTP : robots.txt, redirections, taille maximale."""
import io

import pytest

from veille import http
from veille.http import Client, CollecteInterdite


class Rep:
    def __init__(self, url, corps=b"ok", statut=200, type_="text/plain"):
        self.url, self.status_code, self.headers = url, statut, {"Content-Type": type_}
        self.text = corps.decode()
        self.raw = io.BytesIO(corps)
        self.raw.read = (lambda f: lambda n, decode_content=True: f(n))(self.raw.read)

    def raise_for_status(self):
        pass

    def close(self):
        pass


def client(routes):
    c = Client("test-ua", 5)
    c.session.get = lambda url, timeout=None, stream=False: routes[url]()
    return c


def test_robots_interdit():
    c = client({"https://ex.org/robots.txt": lambda: Rep("https://ex.org/robots.txt", b"User-agent: *\nDisallow: /prive")})
    with pytest.raises(CollecteInterdite):
        c.get("https://ex.org/prive/page")


def test_redirection_vers_http_refusee():
    c = client({"https://ex.org/robots.txt": lambda: Rep("", statut=404),
                "https://ex.org/flux": lambda: Rep("http://ex.org/flux")})
    with pytest.raises(ValueError, match="non chiffrée"):
        c.get("https://ex.org/flux")


def test_redirection_vers_hote_qui_interdit():
    c = client({"https://ex.org/robots.txt": lambda: Rep("", statut=404),
                "https://ex.org/flux": lambda: Rep("https://autre.org/flux"),
                "https://autre.org/robots.txt": lambda: Rep("", b"User-agent: *\nDisallow: /")})
    with pytest.raises(CollecteInterdite):
        c.get("https://ex.org/flux")


def test_taille_maximale(monkeypatch):
    monkeypatch.setattr(http, "TAILLE_MAX", 10)
    c = client({"https://ex.org/robots.txt": lambda: Rep("", statut=404),
                "https://ex.org/gros": lambda: Rep("https://ex.org/gros", b"x" * 50)})
    with pytest.raises(ValueError, match="volumineuse"):
        c.get("https://ex.org/gros")
