# Sécurité de l'outil

Choix de conception, à relire si on modifie le projet.

## Contenu collecté = non fiable
- Les extraits sont réduits à du **texte brut** à la collecte (BeautifulSoup, suppression de `script`, `style`, `iframe`…), tronqués, sans caractères de contrôle.
- Seuls les liens `http(s)` sont gardés (`javascript:`, `data:`… rejetés), côté Python **et** côté navigateur.
- Le site construit le DOM avec `createElement` + `textContent` : **aucun `innerHTML`**.
- Liens externes en `target="_blank" rel="noopener noreferrer"`, `referrer` désactivé.
- Politique CSP stricte : aucun script ni style en ligne, aucune ressource externe.
- `noindex, nofollow` pour ne pas être indexé.

## Collecte courtoise
- User-Agent explicite, timeout, taille de réponse plafonnée, une requête par source et par jour.
- `robots.txt` respecté ; une source qui interdit la collecte est marquée « Interdit », jamais contournée (cas de cyber.gouv.fr, protégé par un anti-robot).

## GitHub Actions
- `permissions: {}` par défaut, puis droits minimaux par job (`contents: write` pour la collecte, `pages: write` + `id-token: write` pour le déploiement).
- Actions épinglées sur un **hash de commit** (le tag n'est qu'un commentaire).
- Dépendances Python verrouillées avec hash (`requirements.lock`, `pip install --require-hashes`).
- Aucun secret dans le dépôt ni dans les logs ; le mot de passe SMTP (étape 3) sera uniquement un secret GitHub.

## Données
- Uniquement des sources publiques. Aucune donnée d'employeur ou de client.
- L'état « lu / non lu » reste dans le `localStorage` du navigateur, jamais envoyé.
