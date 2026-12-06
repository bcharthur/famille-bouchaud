# Bouchaud Genealogy — environnement Docker local

La stack exécute le moteur **existant** de la branche recherche autonome : Tavily,
collecte autorisée, OCR français, vision Ollama, qualification candidate et rapports.
Elle ne constitue pas encore le cabinet de 16 agents ni un système HTR spécialisé.
Aucun nouveau document n'est garanti. Les tests de l'image sont des tests logiciels,
pas une qualification de la recherche réelle.

## Windows / RTX 4070

Prérequis : Docker Desktop démarré, moteur Linux WSL2, pilote NVIDIA compatible WSL,
Git et accès réseau au premier téléchargement. Depuis PowerShell, dans le clone :

```powershell
Copy-Item .env.example .env
notepad .env
```

Renseigner TAVILY_API_KEY (sans guillemets si clé simple). La clé DPAPI du script
Windows n'est pas lisible par le conteneur. On peut aussi fournir
$env:TAVILY_API_KEY dans la session PowerShell au lieu de modifier .env.
Ne jamais versionner la clé. Le budget par lancement est volontairement de 24
requêtes ; 120 au maximum, le moteur conserve son plafond mensuel.

```powershell
docker compose -f compose.yaml -f compose.gpu.yaml up -d --build
docker compose -f compose.yaml -f compose.gpu.yaml logs -f recherche
```

Sans GPU : `docker compose up -d --build` puis `docker compose logs -f recherche`.
Le premier lancement construit l'image et télécharge Qwen si absent. Ollama
préexistant sur Windows n'est pas réutilisé : aucun conflit de port.
Vérifier l'utilisation effective du GPU pendant une inférence :
`docker compose -f compose.yaml -f compose.gpu.yaml exec ollama ollama ps`.

## Consultation

- Arbre : http://localhost:8766/
- Investigation : http://localhost:8766/preuves/investigation/index.html
- Ancien rapport : http://localhost:8766/preuves/moteur/index.html
- Catalogue : http://localhost:8766/preuves/index.html

Les rapports apparaissent lorsqu'ils existent. La campagne se termine quand son
budget est épuisé ; le serveur et Ollama restent disponibles. Aucun redémarrage
automatique de campagne (pas de consommation de crédits en boucle).

Pour reprendre avec le même fichier Compose (GPU) :
```powershell
docker compose -f compose.yaml -f compose.gpu.yaml up -d --force-recreate recherche
docker compose -f compose.yaml -f compose.gpu.yaml logs -f recherche
```

Arrêt : `docker compose -f compose.yaml -f compose.gpu.yaml down`.
Ne pas ajouter -v sauf si vous souhaitez supprimer les modèles téléchargés.
Ne pas lancer les moteurs legacy/analyse simultanément à une investigation.

## Diagnostics et autres modes

Ces commandes sont indépendantes d'Ollama et ne font aucun accès réseau après
construction de l'image :

```powershell
docker compose build outils
docker compose run --rm outils doctor
docker compose run --rm outils test
docker compose run --rm outils plan
docker compose run --rm outils analyse
docker compose run --rm outils investigation
```

Le dernier mode reprend les nouveaux fichiers en hors ligne, sans vision.
Analyse relit le corpus existant et peut être longue ; elle n'est pas le mode par
défaut. Les répertoires data et config sont en lecture seule : les commandes de
modification du JSON / revue ne sont pas incluses. Effectuer une revue humaine
avec le CLI natif si nécessaire.

Reprendre une campagne avec vision mais sans recherche Web : mettre
GENEALOGIE_OFFLINE=1 dans .env puis relancer recherche. Le démarrage Ollama
nécessite un modèle disponible (model-init le télécharge si absent). Ce n'est
pas une isolation réseau totale, contrairement au service outils.

Les options de campagne sont dans .env.example. GENEALOGIE_RETRY_BLOCKED=1
réessaie explicitement les liens bloqués ; laisser à 0 en usage normal.
GENEALOGIE_VISION=0 désactive l'inférence mais le lancement standard prépare
tout de même le modèle ; pour ne pas télécharger Ollama, utiliser outils/web.

## Stockage et confidentialité

- data/ et config/ : montage en lecture seule ; aucune modification de l'arbre.
- preuves/ : montage persistant en écriture pour le moteur (original et sorties
  restent sur le PC). Le serveur Web les monte en lecture seule.
- volume models : poids Ollama persistants, non versionnés.
- Le HTML autonome, qui embarque l'arbre, est monté en lecture seule et exclu du contexte de build, comme les données et preuves.
- .env : ignoré par Git, exclu de l'image, envoyé uniquement au service recherche
  par interpolation Compose ; les administrateurs Docker peuvent lire son
  environnement. Ne pas partager les sorties de docker compose config / inspect.
- L'API Ollama écoute uniquement sur le loopback du conteneur partagé par le
  moteur et l'initialiseur. Aucun port Ollama publié.
- Serveur Web publié uniquement sur 127.0.0.1, pas d'authentification : ne pas
  exposer ce port sur le réseau ni activer un site public. Les rapports peuvent
  contenir des informations privées.
- Aucun push Git ni publication des preuves par les conteneurs. Vérifier les
  droits et la confidentialité avant tout git add/commit de preuves.
- Sous Linux natif, ajuster GENEALOGIE_UID/GID à votre utilisateur pour les
  permissions du montage. Sous Windows, Docker Desktop gère le partage.

## Qualification

```powershell
docker compose config --quiet
docker compose -f compose.yaml -f compose.gpu.yaml config --quiet
docker compose build recherche
docker compose run --rm outils test
```

Le Dockerfile utilise Python 3.12 (version du workflow de collecte) et les
dépendances du projet. Les contraintes de versions existantes et l'image Ollama
latest ne constituent pas un verrouillage reproductible bit à bit : fixer les
digests et un lock Python après validation. Il faut encore qualifier le build
réel, le GPU et une campagne sur Windows ; aucun succès historique n'est déduit
d'un build ou de tests simulés.

## Reprise après la campagne du 6 décembre 2026

Le PDF Genea79_101 est une revue, conservée mais classée contexte. Les compteurs
cumulés ne sont pas effacés ; chaque nouvelle campagne enregistre son delta.
Les échecs de lecture sont enregistrés séparément. `--retry-blocked` permet
également de reprendre les pages incomplètes enregistrées depuis cette version.
Les échecs anciens ne sont pas rétroactivement reconstruits.

Pour afficher les missions historiques sans Tavily :

    docker compose run --rm outils missions

Pour une campagne ciblée avec modèle local :

    docker compose -f compose.yaml -f compose.gpu.yaml run --rm recherche investigation --target filiation:amb1868:jp1832 --budget 6 --max-pages 64

Si un portail refuse l'automatisation, le formulaire public reste une piste
de consultation humaine. Sources vérifiées au niveau du catalogue seulement :
https://relevesdu79.fr/php/afficher.php (relevés avec cote/vue selon disponibilité),
https://archives-deux-sevres-vienne.fr/ (portail officiel).
Aucun acte nouveau n'a été vérifié à ce stade.

Pour intégrer une copie obtenue légalement, déposer le scan dans
preuves/a_importer, puis (remplacer les valeurs par la référence exacte) :

    docker compose run --rm outils import --file preuves/a_importer/acte.pdf --url "https://URL-REELLE" --title "Titre du registre" --cote "COTE ET VUE" --claim filiation:amb1868:jp1832

Puis lancer une campagne hors Web avec vision :

    docker compose -f compose.yaml -f compose.gpu.yaml run --rm recherche investigation --offline --target filiation:amb1868:jp1832

Le scan est conservé par empreinte, la provenance est déclarée et non vérifiée,
et aucune conclusion n'est automatiquement intégrée à l'arbre. Ne pas lancer
deux campagnes en même temps. Le mode ciblé ne recherche que la cible initiale
et les éventuelles pistes parentales dérivées de cette cible.

### Pistes publiques contrôlées le 6 décembre 2026

- https://www.relevesdu79.fr/php/affipat2.php?let=B : le répertoire affiche 69
  occurrences BOUCHAUD et 59 BOUCHAULT. Ce sont des occurrences de patronymes,
  pas 128 personnes, ni des preuves de rattachement. Le formulaire de recherche
  par patronyme permet d'affiner les résultats, y compris les parents des
  conjoints. La couverture précise des communes reste à vérifier.
- https://www.relevesdu79.fr/php/affiactv3.php?limite=250902 : contrat de mariage
  René Quintard / Madeleine Bouchault, 1 octobre 1809, notaire Pelisson Pierre
  Joseph. Relevé public seulement ; aucun lien familial avec l'arbre établi.
  Ne pas ajouter comme ancêtre.
- https://www.filae.com/archives-Deux-S%C3%A8vres/etat-civil-genealogie-M%C3%A9nigoute-v2994561.html :
  catalogue de 7 283 actes indexés à Ménigoute selon Filae. Accès aux actes et
  droits de téléchargement non vérifiés ; consultation manuelle uniquement.

Les trois liens ne sont pas des documents originaux ni des résultats de
qualification. Ne pas contourner les restrictions des portails.
