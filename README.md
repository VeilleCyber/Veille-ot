# Veille OT Eau

Outil personnel de veille cybersécurité industrielle (OT/ICS), centré sur le secteur de l'eau.
Coût : 0 €. Pas de serveur, pas de LLM : GitHub Actions collecte chaque matin, note par règles,
et publie un site statique sur GitHub Pages.

## Fonctionnement

```
config/sources.yaml   sources (URL testée, type de collecte, poids, date du dernier test)
config/scoring.yaml   règles de notation (mots-clés, fournisseurs, signaux, fraîcheur)
src/veille/           code Python : collecte -> notation -> génération du site
data/items.json       historique des items (versionné = historique gratuit)
data/health.json      état de chaque source
site/                 sources du site (HTML/CSS/JS sans framework)
build/                site généré (non versionné)
.github/workflows/    daily.yml : collecte quotidienne + déploiement Pages
```

**Mode d'emploi détaillé : [docs/GUIDE.md](docs/GUIDE.md)** (usage quotidien, réglage du score,
ajout de sources, dépannage, maintenance).

Chaque item affiche « Pourquoi ce score ? » : la liste des règles déclenchées. Pour affiner,
modifier `config/scoring.yaml` (pas besoin de toucher au code), puis relancer le workflow.

## Lancer en local (Windows)

```powershell
py -m pip install --user -r requirements.lock
```
```powershell
$env:PYTHONPATH = "src"; py -m veille tout
```
```powershell
py -m http.server 8765 --directory build
```
Puis ouvrir http://localhost:8765. Tests : `py -m pytest -q`.

## Mise en ligne : ce que tu dois faire toi-même

1. **Créer un compte GitHub** sur https://github.com/signup (compte perso, pas l'adresse pro).
   Active la double authentification (Settings → Password and authentication).
2. **Créer le dépôt** : bouton « New repository », nom `veille-ot`, **Public**
   (GitHub Pages gratuit exige un dépôt public), **sans** README ni .gitignore (le projet en a déjà).
3. **Envoyer le code** depuis le dossier du projet (remplace `TON-PSEUDO`) :
   ```powershell
   git remote add origin https://github.com/TON-PSEUDO/veille-ot.git
   ```
   ```powershell
   git push -u origin main
   ```
   Git ouvrira une fenêtre de connexion GitHub dans le navigateur la première fois.
4. **Activer GitHub Pages** : dépôt → Settings → Pages → *Build and deployment* → Source :
   **GitHub Actions**.
5. **Autoriser le workflow à committer les données** : Settings → Actions → General →
   *Workflow permissions* : laisser **Read repository contents** (le workflow demande lui-même
   `contents: write` pour son seul job de collecte).
6. **Premier lancement** : onglet Actions → « Collecte quotidienne » → *Run workflow*.
   Au bout de 1 à 2 minutes, l'adresse du site apparaît dans le job « deploiement »
   (`https://TON-PSEUDO.github.io/veille-ot/`). Ensuite, ça tourne seul chaque matin.

> Le site n'est pas indexé par les moteurs de recherche (`noindex`), mais son adresse est
> publique : il ne contient que des informations publiques.

## E-mail hebdomadaire

Le workflow « E-mail hebdomadaire » (`weekly.yml`) part chaque lundi à 7h (8h en été) :
top 10 de la semaine, changements réglementaires, sources en alerte. HTML + version texte.

Aperçu local sans envoi : `$env:PYTHONPATH = "src"; py -m veille digest` → `build/digest.html`.

**Configuration (une seule fois), avec une adresse Gmail dédiée :**
1. Sur le compte Google de cette adresse, activer la **validation en deux étapes**
   (https://myaccount.google.com/security) : obligatoire pour créer un mot de passe d'application.
2. Créer un **mot de passe d'application** : https://myaccount.google.com/apppasswords,
   nom « veille-ot ». Copier les 16 caractères (sans les espaces). Il ne sera plus jamais réaffiché.
3. Sur GitHub : dépôt → *Settings* → *Secrets and variables* → *Actions* → *New repository secret*,
   créer trois secrets :
   - `SMTP_USER` : l'adresse Gmail dédiée (expéditeur) ;
   - `SMTP_PASSWORD` : le mot de passe d'application ;
   - `MAIL_TO` : l'adresse qui reçoit le digest (plusieurs possibles, séparées par des virgules).
4. Tester : onglet *Actions* → « E-mail hebdomadaire » → *Run workflow*.

Autre fournisseur que Gmail : ajouter dans l'onglet *Variables* `SMTP_HOST` et `SMTP_PORT`
(465 = SSL, 587 = STARTTLS).

## Surveillance des pages sans flux

- **changement_page** : seul le texte de la zone utile (`selecteur`, par défaut `<main>`) est
  comparé, ce qui écarte scripts, jetons, menus et pied de page. Les lignes réduites à une date
  (« Page mise à jour le … ») sont ignorées ; d'autres motifs peuvent l'être via `ignorer`.
  Si un changement est vu, la page est relue 5 s plus tard : si les deux lectures diffèrent,
  la source passe en « Page instable » (à corriger dans la config), sans fausse alerte.
  L'item « Changement détecté » montre les lignes ajoutées / retirées et prend +60 au score.
- **liste_liens** : chaque nouvel article devient un item (résumé = description de l'article).
- Au premier passage, la référence est enregistrée dans `data/pages.json`, sans alerte.

## Option : bascule vers Cloudflare Pages

Si un jour GitHub Pages ne convient plus : créer un projet Cloudflare Pages en
« Direct Upload », ajouter les secrets `CLOUDFLARE_API_TOKEN` et `CLOUDFLARE_ACCOUNT_ID`,
et remplacer le job `deploiement` par une étape
`npx wrangler@3 pages deploy build --project-name=veille-ot` (version de wrangler à épingler).
Le reste (collecte, données, site) ne change pas.

## État des sources (dernier test : 2026-11-28)

| Source | Collecte | État |
|---|---|---|
| CERT-FR Alertes, Avis, Actualités | Flux RSS officiels (`cert.cyber.gouv.fr`) | OK |
| ASTEE | Flux RSS WordPress `astee.org/feed/` | OK (pas besoin de surveiller la page) |
| ANSSI `cyber.gouv.fr` | — | **Bloqué** par un anti-robot (Imperva) : non contourné |
| Siemens ProductCERT | Flux Atom officiel | OK |
| Schneider Electric | Dépôt CSAF officiel (`changes.csv` + JSON) | OK, avec CVSS |
| Rockwell Automation | — | **Bloqué** (403 Akamai) ; couvert par CISA ICS |
| Hirschmann / Belden | — | Pas de flux, page PDF non tenue à jour ; couvert par CISA ICS |
| Dell | — | **Bloqué** (403 Akamai) ; repéré via les avis CERT-FR |
| CISA ICS Advisories | Flux RSS officiel | OK : secteurs touchés + CVSS |
| CISA KEV | Catalogue JSON | OK : marque « KEV » les items concernés (+40) |
| Dragos | Flux RSS `blog.rss` | OK (peu d'articles) |
| Claroty Team82 | Flux « disclosure dashboard » | Non retenu : titres = n° CVE seuls, figé depuis mars 2026 |
| ENISA, Nozomi Networks | Suivi des nouveaux liens de la page actualités / blog | OK |
| ANSSI NIS 2 et ReCyF | Détection de changement sur messervices.cyber.gouv.fr | OK |
| Sénat (loi de transposition NIS 2) | Détection de changement du dossier législatif | OK |
| Commission européenne NIS2 | Détection de changement | OK |
| Victimes de ransomware | ransomware.live (API/RSS) | En attente de décision |

Sécurité : voir [SECURITY.md](SECURITY.md).
