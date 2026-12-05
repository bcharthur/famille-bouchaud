# Moteur Python de recherche et de preuves — v1

Le moteur travaille à partir de `data/genealogie.json`, sans modifier les filiations. Il collecte des documents publics avec provenance et empreintes SHA-256, extrait leur texte, OCRise les pages sans texte exploitable (Tesseract français), génère des rapprochements par nom, rôle, date, lieu et groupe de source, puis crée un dossier de consultation et des copies annotées. La validation humaine reste obligatoire.

## Windows (PowerShell)

```powershell
git clone https://github.com/bcharthur/famille-bouchaud.git
cd famille-bouchaud
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
winget install --id UB-Mannheim.TesseractOCR -e
```

Installer le modèle de langue français `fra.traineddata` lors de l'installation de Tesseract (ou le placer dans le dossier `tessdata` de Tesseract depuis le dépôt officiel tesseract-ocr/tessdata). Rouvrir PowerShell et, si nécessaire, ajouter `C:\Program Files\Tesseract-OCR` au PATH de la session : `$env:Path += ';C:\Program Files\Tesseract-OCR'`. Vérifier le chemin réel selon l'installation. Pas besoin d'activer le venv.

```powershell
.\.venv\Scripts\python.exe -m genealogie doctor
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m genealogie plan
.\.venv\Scripts\python.exe -m genealogie run --offline
Start-Process .\preuves\moteur\index.html
# Recherche réseau, téléchargement des documents autorisés, puis OCR et classement :
.\.venv\Scripts\python.exe -m genealogie run --max-queries 10 --max-records 3 --max-hit-pages 1
Start-Process .\preuves\moteur\index.html
```

Linux/WSL : `sudo apt install python3-venv tesseract-ocr tesseract-ocr-fra` ; créer le venv et utiliser `.venv/bin/python`.

## Recherche et corpus

`config/sources.json` contient les sources de départ (références, provenance, droits/limites, type, groupe indépendant), les documents locaux et les requêtes. Le moteur interroge réellement l'API SRU de Gallica, puis l'API ContentSearch et les images IIIF/ALTO pour les documents dont les droits indiquent explicitement le domaine public. Les PDF et pages publiques déclarés sont téléchargés avec un budget, contrôle de format, délai, SHA-256, respect des robots et refus des accès non autorisés. Un échec est enregistré, jamais contourné. Les requêtes sur les personnes historiques partent des assertions de l'arbre ; les personnes vivantes ne font pas l'objet de recherche externe. Le moteur tente également les formulaires publics de Genea86 et Relevés du 79 avec reconnaissance stricte des champs, requêtes ciblées et respect des restrictions. Les portails d'état civil AD79/86 restent inscrits dans le plan de recherche. Les adaptateurs de formulaires ont été testés sur des fixtures HTML, pas sur les serveurs réels dans cet environnement sans réseau Python. Les visionneuses qui exigent un accès, une intervention humaine ou un compte ne sont pas automatiquement dépouillées. Les arbres publics consultés sont des relevés et non des actes.

API documentées : https://api.bnf.fr/fr/api-gallica-de-recherche et https://api.bnf.fr/fr/api-document-de-gallica. Pour les archives départementales : https://archives-deux-sevres-vienne.fr/ ; relevés : https://relevesdu79.fr/php/afficher.php et https://www.genea86.org/cgp_recherche_unions.php.

Importer un nouveau document dans `preuves/a_analyser/` (créer le dossier si besoin), puis `python -m genealogie run --offline --input preuves/a_analyser`. Les documents supplémentaires non classés ne peuvent produire que du contexte. Pour déclarer explicitement un original, ajouter une entrée `local_sources` avec `path`, `kind: original`, `group` (cote/acte stable), `title`, `url` et `id` dans le JSON. Les copies d'un même acte partagent le même groupe. Les sorties de ce projet sont de type `rapport`, exclues du rapprochement. Les sources publiques en ligne non autorisées restent des liens.

Formats : PDF, JPG/PNG/TIFF/WebP, TXT/MD/GED, CSV/TSV, HTML, XML/ALTO, JSON et DOCX. Le moteur utilise les colonnes d'état civil d'un CSV par ligne, les lignes de tableaux HTML, les pages PDF et les coordonnées OCR. Les dates françaises numériques et jour/mois écrit/année chiffrée sont prises en charge ; les dates entièrement écrites et les calendriers révolutionnaires demandent une transcription.

### Paramètres
- `--all-views` : inclut toutes les vues locales supplémentaires ; par défaut les extraits principaux évitent l’OCR redondant. `--no-forms` désactive les recherches par formulaires.
- `--offline` : corpus local uniquement ; `--seeds-only` : téléchargement des liens déclarés sans recherche SRU ; `--metadata-only` : notices Gallica sans nouveaux scans.
- `--max-queries`, `--max-records`, `--max-hit-pages` : limites de recherche. `--max-pages` : pages PDF examinées par document. Une source peut avoir `meta.pages` (1-indexées) ou `meta.find_terms` (sélection du texte embarqué). `--force-ocr` et `--no-ocr` : options explicites. `--strict` : code de retour 1 si incident.
- L'OCR Tesseract convient aux imprimés, mais **ne sait pas lire fiablement les écritures anciennes**. Une moyenne de confiance OCR n'est pas une probabilité de vérité. Les textes OCR de confiance < 50 sont conservés sans produire de correspondance. Les transcriptions visuelles, liées à l'empreinte du scan, sont distinguées de l'OCR dans `config/transcriptions.json`. Un moteur HTR spécialisé et des modèles adaptés aux registres anciens restent une évolution future, pas une fonctionnalité livrée.

## Résultats

`preuves/moteur/index.html` : interface avec recherche et filtres ; `rapport.pdf` : rapport de travail ; `resultats.json` : assertions et candidats ; `extractions/` : texte brut, mots et géométrie ; `documents/` : fichiers téléchargés ; `manifest.json` : provenance/empreinte ; `annotations/` : PDF surlignés séparés ; `plan.json` : recherches manuelles et automatiques ; `incidents.json` : refus/erreurs ; `pistes_externes.json` : sources repérées manuellement sur le Web.

Le classement distingue `candidat_fort`, `a_verifier`, `recoupement_a_verifier`, `contradiction_a_verifier`, `contexte`, `sans_resultat`. Les scores sont des heuristiques. Une ligne d'index n'est pas un acte ; un nom dans une carte, un toponyme ou un arbre ne prouve rien à lui seul. Deux sites reprenant l'INSEE ne sont pas indépendants. Les noms identiques des deux Ambroise ne peuvent établir une filiation sans autre élément.

Après contrôle humain d'un document :

```powershell
.\.venv\Scripts\python.exe -m genealogie review ID_DU_CANDIDAT accepter --reviewer Arthur --reason "Acte original lu, filiation explicite"
.\.venv\Scripts\python.exe -m genealogie run --offline
```

Les revues sont liées au candidat, à l'empreinte et à la page. Elles n'écrasent jamais une contradiction ou une filiation de l'arbre. Modifier l'arbre seulement après revue des documents, puis exécuter `python scripts/build.py`. Le portail ne publie rien automatiquement. Garder le dépôt privé.

## Synchronisation Git

```powershell
git add preuves/moteur config/reviews.json
git commit -m "Ajouter les résultats de la recherche généalogique"
git push origin main
```

Le pipeline GitHub Actions (si les workflows sont autorisés) peut exécuter une recherche limitée et versionner les documents téléchargés et les sorties. Il ne rend pas les données publiques et ne modifie pas les filiations. Les téléchargements qui échouent ne constituent pas une preuve d'absence.
