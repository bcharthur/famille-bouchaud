# Navigation Chromium (Playwright)

Le navigateur est un service séparé, sans clé Tavily et sans port de contrôle distant.
Playwright et l'image officielle sont épinglés à 1.64.1. Chromium est lancé en mode
headless, sandbox activée, avec le profil seccomp Playwright adapté : chroot autorisé par seccomp pour
le sandbox interne, sans CAP_SYS_CHROOT ni SYS_ADMIN dans le conteneur. Si le sandbox
ne démarre pas, le service échoue ; ne pas le désactiver pour visiter des sites externes.

Depuis la branche chatgpt/docker-genealogy :

    docker compose --profile browser up -d --build web navigateur
    docker compose logs -f navigateur

Rapport : http://localhost:8766/preuves/navigation/index.html

Le navigateur travaille en arrière-plan sur le PC pendant une campagne bornée.
Après 30 visites (maximum CLI 60), ou lorsque la file est épuisée, il reste en
veille sans trafic. Les tâches sont persistantes dans preuves/navigation/state.json.
Pour reprendre la file :

    docker compose --profile browser up -d --force-recreate navigateur

Pour une cible précise :

    docker compose stop navigateur
    docker compose run --rm navigateur --target filiation:amb1868:jp1832 --max-pages 30

Pour une nouvelle tentative explicite après un incident, ajouter --retry-blocked.
Les refus, protections, connexions et robots non vérifiables restent bloquants.
Aucun contournement, aucun identifiant, aucune navigation de paiement.
Pas de recherche de personnes vivantes ; les lignes retenues restent historiques.
Les résultats du navigateur sont des indices ou notices et ne modifient pas
l'arbre. Au prochain démarrage du moteur investigation, les indices de la cible
sont importés dans les relevés ; les liens officiels d'archives observés (hors
fichiers binaires) sont ajoutés à sa file. Aucun téléchargement automatique dans
le navigateur et aucune promotion en preuve. Les autres liens restent consultables. Les captures de consultation
ne sont pas des actes originaux.

Sources initiales : formulaire public du 79, répertoire alphabétique B,
portail départemental et catalogues déjà présents. Le navigateur suit uniquement
les liens observés de domaines autorisés et utilise le formulaire patronymique
si sa structure réelle correspond à l'adaptateur. Les autres formulaires et
visionneuses restent à qualifier. Les PDF et images ne sont pas téléchargés
automatiquement par ce service : utiliser l'import traçable existant une fois
les droits et la cote vérifiés. Ce choix évite de confondre une capture ou un
relevé avec un original. Les tests de Chromium ne prouvent pas l'accès aux archives.

Documentation Playwright : https://playwright.dev/python/docs/docker
Profil seccomp officiel : https://github.com/microsoft/playwright/blob/main/utils/docker/seccomp_profile.json

Source nominative réellement observée : https://www.relevesdu79.fr/php/affiactv3.php?limite=200088 (contrat de mariage Louis Bouchaud / Jeanne Rigoumier, Ménigoute, 1813). Ce relevé n'établit aucun rattachement à la famille. La page est une piste pour les missions historiques compatibles, non une nouvelle preuve.

## Cabinet orienté arbre (06/12/2026)

Import de la liste de 108 profils fournie par le mainteneur, sans aspirer Geneanet.
Les identifiants Geneanet conservent les homonymes et les unions sont des hypothèses.
Le service cabinet produit un graphe des filiations, missions et trois dossiers
notariaux reliés aux fiches, puis tente une capture ciblée de chaque ligne publique
avec Chromium. Les captures sont des relevés secondaires, pas des actes originaux.
La cote 19 J 157 désigne la table des contrats Pélisson (an IV–1829), pas les minutes.
L'accès à la notice et aux originaux reste à vérifier. Le cabinet ne publie ni ne modifie
l'arbre principal. Il n'est pas encore un agent généraliste de recherche visuelle ni
un laboratoire HTR. L'accès aux sites reste soumis à leurs restrictions.

    docker compose --profile cabinet up -d --build web cabinet
    docker compose logs -f cabinet

Rapport : http://localhost:8766/preuves/cabinet/index.html

Pour le plan uniquement, sans requête réseau :

    docker compose run --rm cabinet

(utiliser explicitement `docker compose run --rm cabinet --root /opt/app` pour remplacer la commande --collect).

### Campagne IA complète (3 étapes séparées)

    docker compose -f compose.yaml -f compose.gpu.yaml --profile cabinet up -d --build web cabinet-relecture
    docker compose -f compose.yaml -f compose.gpu.yaml logs -f cabinet-plan cabinet cabinet-relecture

Le directeur local Qwen classe les missions historiques déjà observées. Au maximum
quatre requêtes Tavily nouvelles sont proposées par défaut (0 pour désactiver avec
GENEALOGIE_CABINET_WEB_BUDGET=0). Les résultats réels, jamais des URL générées par
l'IA, sont transmis à Chromium. Les visites et les refus sont conservés.
Le relecteur Qwen lit les captures et tente de récupérer jusqu'à 4 manifestes
IIIF et 4 images par manifeste sous droits explicites, dans la limite de 12
fichiers conservés. Images et extraits ne constituent pas une preuve validée.
Le service navigateur reste isolé de l'API Ollama. Les stages s'arrêtent à la fin
de la campagne ; aucune boucle infinie, aucun contournement de protections.
La découverte d'une visionneuse non compatible nécessite encore un adaptateur
spécifique. Aucun original n'est garanti. Le répertoire preuves/cabinet contient
le graphe, la file, les captures et les documents éventuellement collectés.

Plan déterministe seul, sans réseau ni modèle :
`docker compose run --rm --no-deps cabinet --root /opt/app`.

### Reprise ciblée des trois relevés notariaux

    docker compose --profile cabinet build cabinet
    docker compose --profile cabinet run --rm --no-deps cabinet --details-only

Le navigateur tente le bouton Détails réellement présent sur la ligne exacte du
contrat (couple et date). Les anciennes captures restent conservées. La fiche
obtenue, les cotes, le texte et les liens publics sont enregistrés séparément.
Les fiches détaillées restent des relevés secondaires. En cas de formulaire non
reconnu, blocage ou résultat ambigu, le rapport expose l'incident. Cette étape
n'utilise ni Tavily ni Qwen et ne retente pas FranceArchives.
