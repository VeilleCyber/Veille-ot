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
- Aucun secret dans le dépôt ni dans les logs.

## E-mail
- Identifiants SMTP uniquement dans les secrets GitHub (`SMTP_USER`, `SMTP_PASSWORD`, `MAIL_TO`), passés en variables d'environnement à la seule étape d'envoi.
- Mot de passe d'application dédié (révocable sans toucher au mot de passe du compte), sur une adresse dédiée à l'outil.
- Connexion chiffrée vérifiée (SMTPS 465 ou STARTTLS, contexte TLS par défaut de Python).
- Logs sans adresse ni mot de passe ; erreur d'authentification volontairement générique.
- Destinataires validés (pas de retour à la ligne : pas d'injection d'en-têtes).
- Gabarit HTML rendu avec l'échappement automatique de Jinja2 ; liens http(s) uniquement.
- Le workflow hebdomadaire n'a que `contents: read` et ne garde pas le jeton git (`persist-credentials: false`).

## Données
- Uniquement des sources publiques. Aucune donnée d'employeur ou de client.
- L'état « lu / non lu » reste dans le `localStorage` du navigateur, jamais envoyé.
