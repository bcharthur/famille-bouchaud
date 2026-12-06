# Campagne autonome (v2 expérimentale)

Depuis PowerShell à la racine du dépôt :

    powershell -NoProfile -ExecutionPolicy Bypass -File .\run-auto.ps1 -Vision

Le lanceur prépare le venv, installe les dépendances manquantes, détecte Tesseract,
récupère le modèle OCR français si nécessaire et lance la campagne. Avec -Vision,
il installe Ollama si nécessaire et télécharge qwen3-vl:8b-instruct (environ 6,2 Go).
Le modèle lit les scans sur localhost, sans clé API payante. Sans -Vision, le moteur
fonctionne avec Tesseract et les transcriptions déjà présentes. -Offline désactive
la recherche documentaire réseau ; le lanceur peut toutefois installer des
dépendances manquantes. -Rounds et -Budget limitent la campagne (20/120 par défaut,
avec limite réseau additionnelle). -RetryBlocked réessaie les sources refusées
après changement d'accès ; ne contourne jamais un contrôle d'accès.

Sous Linux avec dépendances déjà installées :

    python -m genealogie.auto --rounds 20 --budget 120 --vision

## Agents et fichiers

- Planificateur : assertions existantes, liens familiaux manquants, commune, dates,
  variantes orthographiques ; les personnes vivantes sont exclues par le moteur.
- Gallica : SRU, ContentSearch, images et ALTO autorisés par les droits.
- FranceArchives : recherche d'inventaires, liens vers notices ; pas d'actes
  automatiquement extraits des portails privés ou protégés. Adaptateur HTML
  expérimental, susceptible de nécessiter une adaptation aux résultats réels.
- Relevés de mariages : formulaires publics reconnus, requêtes construites depuis
  les unions historiques de l'arbre.
- Analyse et recoupement : moteur existant, OCR, dédoublonnage des candidats,
  annotations et PDF de synthèse.
- Lecture IA (option) : transcriptions littérales des originaux locaux, limitées
  à 24 nouvelles lectures par invocation ; cache par SHA-256, page et modèle.
  Pas de coordonnées générées par l'IA et pas de certification automatique.
- Découverte : mentions explicites de parents dans un document original ou une
  transcription liée à son SHA-256, avec identité et date de naissance exacte
  de l'enfant historique. Les nouvelles mentions alimentent la file des recherches,
  mais ne sont pas ajoutées à l'arbre. La découverte d'ascendants au-delà de ces
  mentions exige un nouveau document suffisamment informatif ; cette version ne
  sait pas encore reconstruire récursivement une branche arbitrairement profonde.

La collecte réseau est sérialisée pour conserver un manifeste unique et respecter
les limites de requêtes. Les agents de planification et de découverte sont
exécutés en parallèle. Ce sont des agents Python spécialisés, pas des instances
de ChatGPT indépendantes. Le modèle local est un lecteur, pas un navigateur.

Le rapport preuves/moteur/auto.html s'ouvre automatiquement, avec :
- auto-state.json : file persistante et historique de campagne ;
- auto-resultats.json : statuts des recherches, mentions, notices, incidents ;
- index.html / rapport.pdf / resultats.json : comparaison à l'arbre ;
- documents / annotations : documents récupérés et surlignages OCR exploitables ;
- vision.json / vision : transcriptions IA non vérifiées et leur provenance.

Une recherche vide, bloquée ou non indexée ne démontre jamais l'absence d'un acte.
Une source contextuelle ou un relevé n'est pas un acte. Une transcription machine
peut être fausse, même lorsque sa formulation paraît convaincante.

Une relance reprend la file sans recommencer les tâches terminées. Le verrou
système est libéré après arrêt du processus. Ne pas lancer simultanément le
moteur historique run et auto, ils partagent les mêmes sorties.
Le programme ne modifie pas data/genealogie.json et ne pousse pas de données sur
Git automatiquement. Conserver les actes familiaux dans un dépôt privé.

## Qualification

    .\.venv\Scripts\python.exe -m unittest discover -s tests -v
    .\.venv\Scripts\python.exe -m genealogie.auto --offline

Les tests simulent les réponses réseau : ils ne démontrent ni l'accès réel
aux archives ni la qualité des lectures manuscrites. Pour qualifier ces points,
exécuter la campagne avec -Vision sur Windows et examiner les rapports.
