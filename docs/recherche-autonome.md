# Investigation Web — mode par défaut

Objectif : trouver de nouvelles pièces, pas retraiter le corpus historique ni gonfler
un compteur avec des pages de recherche.

Depuis PowerShell à la racine du dépôt :

    git pull --ff-only
    powershell -NoProfile -ExecutionPolicy Bypass -File .\run-auto.ps1 -Vision

Le premier lancement demande une clé Tavily (https://app.tavily.com/).
Le compte Researcher annonce 1000 crédits gratuits/mois, sans carte bancaire :
https://docs.tavily.com/documentation/api-credits
Une recherche basic vaut un crédit. La clé est demandée une fois, masquée puis
chiffrée avec DPAPI dans %LOCALAPPDATA%\Genealogie\tavily-key.clixml ; jamais dans Git.
Il est aussi possible de fournir TAVILY_API_KEY comme variable d'environnement.
Ne pas activer de facturation automatique si l'on souhaite rester dans le quota gratuit.
Si la clé est invalide, supprimer uniquement ce fichier CLIXML et relancer.
Les requêtes historiques nécessaires (noms d'ancêtres anciens, communes, dates)
sont transmises à Tavily ; les images et l'arbre complet ne le sont pas.
Aucune personne vivante ni événement postérieur à 1926 n'est recherché par ce mode.

## Fonctionnement

1. Le planificateur sélectionne des actes historiques manquants de la lignée directe,
   en commençant par la lignée Bouchaud, et construit des recherches nominatives,
   de registres, de recensements et de matricules selon la période.
2. Tavily interroge le Web ; l'IA locale Qwen classe les résultats réellement reçus.
3. Le navigateur documentaire suit les liens publics pertinents jusqu'aux PDF,
   images ou manifestes IIIF dont les droits sont explicites. Le téléchargement est
   limité aux hôtes institutionnels et associatifs autorisés dans investigate.py.
   Les autres domaines restent des notices. Les résultats HTML ne sont pas
   des pièces et ne sont pas enregistrés comme documents téléchargés.
4. Le SHA-256 élimine les fichiers identiques au corpus initial et aux nouvelles
   pièces. La lecture se limite aux fichiers inédits, page par page, avec reprise.
5. Les lectures OCR et vision locale sont rapprochées des noms, dates et rôles.
   L'IA critique le candidat, en citant un extrait existant ; aucune certification
   automatique, aucun changement de data/genealogie.json.
6. Les relevés pertinents restent des indices. Les cotes explicites et les nouveaux
   parents nommés dans une transcription de nouvelle pièce déclenchent des recherches
   supplémentaires. Les parents sont des hypothèses et non des ascendants prouvés.

Le mode est borné : par défaut 20 cycles, au maximum 120 recherches par lancement,
800 recherches/mois comptabilisées localement, 120 appels documentaires, 160 Mio
de collecte et 32 nouvelles pages à lire par invocation. Le quota réel dépend
du compte Tavily et de ses autres utilisations. La file et les lectures persistent.
Un nouveau lancement reprend les tâches restantes.

## Sorties

    preuves/investigation/index.html
    preuves/investigation/resultats.json
    preuves/investigation/state.json
    preuves/investigation/documents/
    preuves/investigation/lectures/

Les surlignages OCR exploitables sont dans preuves/moteur/annotations/.
Ils indiquent des mots détectés automatiquement, pas une preuve validée.
Le rapport distingue recherches, notices, relevés, PDF/images inédits, pièces
avec candidats, nouvelles hypothèses parentales et incidents.

## Limitations et qualification

Les robots ne doivent pas contourner les restrictions des portails. Geneanet
et Filae restent des références à consulter, pas des cibles de téléchargement
automatique. Le portail AD79/86 peut refuser l'accès automatisé. Le programme
ne simule pas un accès et ne promet pas que les registres existent en libre
téléchargement. Les liens externes hors hôtes autorisés restent des pistes.
L'IA locale peut se tromper sur des manuscrits ; aucune preuve n'est validée
sans contrôle de la source originale. Les résultats privés ne sont pas poussés
sur Git automatiquement.

Le workflow Validation Python teste la syntaxe et les scénarios simulés
de recherche, téléchargement, OCR textuel, annotation et dédoublonnage.
Les tests ne prouvent pas l'accès réseau en conditions réelles. La première
campagne avec une clé Tavily valide et Ollama local doit qualifier ce parcours.

Pour utiliser l'ancien moteur, volontairement :

    powershell -NoProfile -ExecutionPolicy Bypass -File .\run-auto.ps1 -Legacy -Vision

Pour reprendre seulement les nouveaux documents déjà collectés :

    powershell -NoProfile -ExecutionPolicy Bypass -File .\run-auto.ps1 -Offline -Vision

