# Guide d'utilisation

## 1. Au quotidien

**Le site** (https://veillecyber.github.io/Veille-ot/) est mis à jour chaque matin vers 6h-7h.

- **Top du jour** : les 5 news les mieux notées des 3 derniers jours.
- **À surveiller** : tout ce qui est réglementaire sur 30 jours, dont les changements
  détectés sur les pages NIS 2, ReCyF, Sénat et Commission européenne.
- **Liste** : tri par importance ou par date, filtres (source, fournisseur, catégorie,
  période, non lus) et recherche plein texte (titre, extrait, numéro de CVE).
- **Marquer lu** : mémorisé dans ce navigateur uniquement (pas de synchronisation entre
  ordinateur et téléphone). Vider les données du site efface les marques.
- **Pourquoi ce score ?** : sous chaque news, les règles qui ont joué. C'est l'outil pour
  affiner la notation (§ 3).
- **Bandeau rouge** (et e-mail) : une source est en échec 2 jours de suite, interdite, ou n'a
  rien produit depuis son délai d'alerte. Un échec isolé (site indisponible une nuit) n'apparaît
  que dans l'onglet **Santé des sources**. Voir § 6.

**L'e-mail** arrive le lundi vers 7h (8h en été) : top 10 de la semaine, changements
réglementaires, sources en alerte.

## 2. Lancer quelque chose à la main

Onglet **Actions** du dépôt → choisir le workflow → **Run workflow** :
- « Collecte quotidienne » : collecte + mise à jour du site tout de suite ;
- « E-mail hebdomadaire » : envoie le digest maintenant (pratique pour tester).

## 3. Affiner la notation (`config/scoring.yaml`)

Modifier le fichier directement sur GitHub (icône crayon → *Commit changes*). La
nouvelle notation s'applique à la collecte suivante (ou relancer la collecte à la main).

```
score = (poids de la source + mots-clés + fournisseur + signaux) × fraîcheur
```

Exemples :
- **Ajouter une gamme de produits** : compléter le motif de la règle « gamme produit suivie »,
  par ex. `|\bsofrel\b|\btopkapi\b|\bpcwin\b`. Écrire sans accents et en minuscules.
- **Faire baisser le bruit IT** : diminuer le `poids` de `certfr-avis` dans `sources.yaml`.
- **Garder les news plus longtemps en haut** : augmenter `fraicheur.demi_vie_jours`.
- **Nouvel acteur à suivre** : ajouter une ligne dans `fournisseurs.liste`.

Les motifs sont des expressions régulières : `\b` = limite de mot, `|` = ou, `.?` = un
caractère facultatif. En cas d'erreur de syntaxe, les tests du workflow échouent et rien
n'est publié : le site garde la version précédente.

## 4. Ajouter, retirer une source (`config/sources.yaml`)

Désactiver sans supprimer : ajouter `actif: false`.

Ajouter un flux RSS :
```yaml
  - id: mon-flux             # identifiant unique, sans espace
    nom: "Nom affiché"
    type: rss
    url: "https://exemple.org/feed/"
    poids: 10
    categorie: menace        # reglementaire, avis_securite, menace, produit, autre
    dernier_test: "AAAA-MM-JJ"
```

Surveiller une page réglementaire sans flux :
```yaml
  - id: ma-page
    nom: "Nom affiché"
    type: changement_page
    url: "https://exemple.gouv.fr/page"
    selecteur: "main"        # zone de la page à comparer (sélecteur CSS)
    ignorer: []              # motifs à retirer avant comparaison, si la page varie
    poids: 30
    categorie: reglementaire
    alerte_silence_jours: 7
```

Suivre une page qui liste des articles :
```yaml
  - id: mon-blog
    nom: "Nom affiché"
    type: liste_liens
    url: "https://exemple.com/blog"
    selecteur: 'a[href^="/blog/"]'
    poids: 10
    categorie: menace
```

Avant d'ajouter une source : vérifier son `robots.txt` et ses conditions d'utilisation.
Si un site bloque les robots (erreur 403, défi anti-robot), on ne contourne pas.

## 5. E-mail : changer le destinataire, renouveler le mot de passe

- **Destinataire** : modifier le secret `MAIL_TO` (*Settings → Secrets and variables → Actions*).
  Plusieurs adresses : séparées par des virgules.
- **Mot de passe compromis ou à renouveler** : sur https://myaccount.google.com/apppasswords,
  supprimer « veille-ot », en créer un nouveau, le recopier dans le secret `SMTP_PASSWORD`.
  Le mot de passe du compte Google, lui, ne change pas.

## 6. Dépannage

| Symptôme | Cause probable | Que faire |
|---|---|---|
| Source « Erreur » un jour isolé (pas de bandeau) | site momentanément indisponible, ou page anti-robot servie aux serveurs GitHub | rien : elle reviendra le lendemain |
| Source « Erreur » plusieurs jours | URL ou format du flux changé | ouvrir l'URL, la corriger dans `sources.yaml` |
| Source « Interdit (robots.txt) » | le site refuse désormais les robots | retirer la source (`actif: false`) |
| « Page instable » | la zone surveillée contient un élément qui varie | ajouter un motif dans `ignorer` ou un `selecteur` plus précis |
| « refonte probable » (liste_liens) | le site a changé ses liens | rien : les liens sont enregistrés, le suivi reprend |
| ASTEE / Dragos « rien depuis N jours » | ces sources publient peu | normal ; ajuster `alerte_silence_jours` si gênant |
| Le site n'est plus mis à jour | workflow en échec ou désactivé | onglet Actions : lire l'erreur ; relancer à la main |
| Pas d'e-mail le lundi | secret manquant, mot de passe révoqué, spam | onglet Actions → « E-mail hebdomadaire » ; dossier Spam |

GitHub désactive les tâches planifiées d'un dépôt public sans activité pendant 60 jours.
Les commits quotidiens de données comptent comme activité ; si la collecte échoue
longtemps, un bandeau apparaît dans l'onglet Actions avec un bouton pour réactiver.

## 7. Maintenance

- **Dependabot** ouvre chaque mois une pull request de mise à jour (actions GitHub et
  bibliothèques Python). Vérifier que les tests passent (coche verte), puis *Merge*.
- **Archive annuelle** : automatique quand `data/items.json` dépasse 20 Mo (les années
  anciennes passent dans `data/archive/AAAA.json`).
- **Réglages GitHub conseillés** (*Settings → Advanced Security*, gratuits pour un dépôt
  public) : *Secret Protection* + *Push protection* (bloque un mot de passe poussé par
  erreur), *Dependabot alerts*, et *Code scanning → CodeQL → Default setup*.
