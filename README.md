# Site de la Peña Casa Madridista

Site de la peña officielle des supporters du Real Madrid à Casablanca.

## Comment ça marche

- `site/index.html` : le site (textes, mise en page).
- `scripts/build.py` : récupère les vrais matchs et classements sur football-data.org et les écrit dans la page.
- `.github/workflows/mise-a-jour.yml` : relance la génération toutes les 2 heures (toutes les 30 minutes en soirée) et publie le site sur GitHub Pages.

## Ce que la peña peut modifier sans toucher au code

- `data/lieux.json` : où la peña regarde chaque match. Une ligne par match : `"2026-12-05": "Café Le Madrid, Maarif"`.
- `data/coupe.json` : matchs de Coupe du Roi (l'offre gratuite de football-data.org ne les fournit pas). Exemple :
  `[{"date_utc": "2026-12-16T20:00:00Z", "tour": "16es de finale", "domicile": "CD Ourense", "exterieur": "Real Madrid"}]`
  Une fois le match joué, ajouter `"score": [0, 3], "resultat": "V"` (V, N ou D pour le Real).
  Les blasons viennent tout seuls de football-data.org ; pour un club inconnu (petite division), on peut ajouter `"logo_domicile"` / `"logo_exterieur"` (adresse d'une image), sinon ses initiales s'affichent.
- `data/emissions.json` : les épisodes de Parlons Real, affichés avec le lecteur vidéo Facebook (rien n'est hébergé sur le site). Pour ajouter un épisode, copier un bloc et changer les valeurs :
  `{"episode": 7, "titre": "Parlons Réal – Épisode 7", "date": "2026-12-10", "duree": "1 h 45", "lien": "https://www.facebook.com/PenaCasaMadridista/videos/1234567890/"}`
  Pour le lien : ouvrir la vidéo sur Facebook puis copier l'adresse de la barre du navigateur (elle contient `/videos/` ou `/reel/` suivi d'un numéro). Le plus récent s'affiche en premier ; `titre` et `duree` sont facultatifs.
- `data/historia.json` : les épisodes de Historia que hiciste, même format que `data/emissions.json` mais avec des liens YouTube (`youtu.be/...`, `youtube.com/watch?v=...` ou `youtube.com/live/...`). Tant que le fichier est vide (`[]`), la page affiche « Épisodes bientôt disponibles ».
- `data/actualites.json` : les publications Facebook affichées dans Actualités (lecteur officiel Facebook), la plus récente en premier : `{"date": "2026-12-04", "titre": "...", "lien": "https://www.facebook.com/PenaCasaMadridista/posts/..."}`. Le titre sert seulement si Facebook ne charge pas.
- `data/analyses.json` : les analyses vidéo de matchs (Facebook), la plus récente en premier. `"match": "AAAA-MM-JJ"` = date du match : équipes, score, compétition et journée sont repris automatiquement du calendrier. Champs : `titre`, `texte`, `lieu`, `duree`, `format` (`"vertical"` pour un reel), `lien`.
- `data/intervenants.json` : les intervenants de Parlons Real (nom, rôle facultatif, photo, réseaux sociaux, et `emissions` : les pages où la personne apparaît, `parlons-real` et/ou `historia`). La photo va dans `site/img/intervenants/` (image carrée) ; sans photo, les initiales s'affichent.

## Réglages

- Secret GitHub `FOOTBALL_DATA_TOKEN` : la clé gratuite reçue de football-data.org.
- Secret GitHub `FACEBOOK_PAGE_TOKEN` : jeton de page Facebook « sans expiration » (permissions `pages_show_list`, `pages_read_engagement`). Avec lui, Actualités affiche automatiquement les 12 dernières publications de la page à chaque mise à jour. Sans lui (ou si Facebook refuse), on affiche les publications épinglées de `data/actualites.json`.
- Heures affichées : heure officielle du Maroc (fuseau `Africa/Casablanca`).
- Test sans connexion : `python3 scripts/build.py --fixtures tests/fixtures` (données factices, uniquement pour tester).
