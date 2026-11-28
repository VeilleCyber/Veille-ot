# Sécurité de l'outil

Choix de conception, à relire avant de modifier le projet.

## Contenu collecté = non fiable
- Extraits réduits à du **texte brut** à la collecte (BeautifulSoup, suppression de `script`, `style`, `iframe`…), tronqués, sans caractères de contrôle.
- Liens `http(s)` uniquement (`javascript:`, `data:`… rejetés), côté Python **et** côté navigateur.
- Site : DOM construit avec `createElement` + `textContent`, **aucun `innerHTML`**.
- Liens externes en `target="_blank" rel="noopener noreferrer"`, `referrer` désactivé.
- CSP stricte : aucun script ni style en ligne, aucune ressource externe. `noindex, nofollow`.
- E-mail : gabarit Jinja2 avec échappement automatique.
- ransomware.live : ni description (détails de données volées) ni lien vers le site de fuite `.onion`.

## Collecte courtoise et sûre
- User-Agent explicite, timeout, taille de réponse plafonnée (5 Mo, y compris après décompression), une requête par source et par jour.
- `robots.txt` respecté, revérifié si une redirection change d'hôte ; une source qui refuse est marquée « Interdit », jamais contournée (cas de cyber.gouv.fr, rockwellautomation.com, dell.com).
- Redirection de https vers http refusée.
- Uniquement des sources publiques ; aucune donnée d'employeur ou de client.

## GitHub Actions
- `permissions: {}` par défaut, droits minimaux par job : `contents: write` (collecte), `pages: write` + `id-token: write` (déploiement), `contents: read` (e-mail).
- Collecte : le jeton git n'est pas laissé dans `.git/config` (`persist-credentials: false`) ; il n'est fourni qu'à l'étape de commit, en en-tête, sans écriture sur disque. Le code tiers (dépendances, collecte) ne peut donc pas pousser dans le dépôt.
- Actions épinglées sur un **hash de commit** ; dépendances Python verrouillées avec hash (`requirements.lock`, `pip install --require-hashes`).
- Tests exécutés avant chaque collecte : une configuration cassée ne publie rien.
- Dependabot propose chaque mois les mises à jour (relues avant fusion).

## E-mail
- Identifiants SMTP uniquement dans les secrets GitHub, passés à la seule étape d'envoi.
- Adresse dédiée à l'outil et **mot de passe d'application** révocable (le mot de passe du compte n'est jamais utilisé).
- Connexion chiffrée vérifiée (SMTPS 465 ou STARTTLS, contexte TLS par défaut de Python).
- Logs sans adresse ni mot de passe ; erreur d'authentification générique.
- Destinataires validés (pas d'injection d'en-têtes).

## Données
- L'état « lu / non lu » reste dans le `localStorage` du navigateur, jamais envoyé.
- Le dépôt est public : n'y mettre aucune information non publique.

## Signaler un problème
Projet personnel : ouvrir une *issue* privée via *Security → Report a vulnerability* si l'option est activée, sinon contacter le propriétaire du dépôt.
