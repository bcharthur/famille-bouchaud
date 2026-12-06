# Famille Bouchaud — arbre généalogique et archives privées

**Source de vérité : ce dépôt privé.** Le projet est un dossier généalogique documentaire, pas un moteur de recherche automatisé. Depuis le 6 décembre 2026, les recherches sont menées dans les échanges avec ChatGPT et avec les documents transmis par Arthur. Docker, Ollama, Tavily, Playwright, Python, les workflows et leurs résultats techniques ne font plus partie du projet actif.

## Consulter

Ouvrir [index.html](index.html) dans un navigateur après un clone ou un téléchargement du dépôt. Aucun serveur, installation, compte IA, clé API ou compilation nécessaire. La vue contient les personnes de l'arbre existant, leurs parents, enfants, conjoints, les statuts de chaque liaison et des liens relatifs vers les PDF. Le catalogue distingue les originaux, scans incomplets, index, relevés et documents de contexte.

## Organisation

- `index.html` : vue HTML autonome, données intégrées.
- `data/genealogie.json` : personnes, filiations, unions, sources, événements et faits individualisés.
- `preuves/catalogue.json` : registre des dossiers PDF, cotes, faits, limites et images.
- `preuves/originaux/`, `preuves/militaire/`, `preuves/fiscal/` : fichiers sources existants ; ne jamais écraser un original.
- `preuves/annotations/`, `preuves/dossiers/` : images annotées et PDF justificatifs ou fiches de recherche, selon leur statut.
- `recherches/` : références à vérifier, liste Geneanet importée non fusionnée et journal.
- `preuves/recherches/` et `preuves/contexte/` : documentation antérieure conservée, distincte des preuves de parenté.

## Règles des prochaines recherches

1. Rechercher un acte précis (naissance/baptême, décès/sépulture, mariage, contrat notarié, matricule militaire, succession). Utiliser les archives, catalogues et sources publiques accessibles dans leurs conditions d'utilisation. Ne pas contourner les protections.
2. Enregistrer le document réellement obtenu, avec sa provenance, cote, registre, vue/page, date de consultation, droits et empreinte SHA-256 lorsque possible. Conserver les octets source séparément.
3. Lire le passage et transcrire fidèlement, en indiquant les lacunes par [illisible] et les incertitudes. Si le document est manuscrit, souligner ou surligner exactement les zones vérifiées sur une copie de la page, jamais sur l'original. En cas de doute, ne pas inventer le texte ou la position.
4. Produire un PDF annoté lisible contenant la reproduction de la source, les passages repérés, la transcription et une courte justification. Pour une image, créer un PDF dérivé et conserver l'image source. Une fiche rédigée sans original n'est jamais un acte.
5. Relier la preuve à **chaque fait précis** : date et lieu de naissance, décès, union, filiation enfant-parent, métier, état matrimonial, service militaire. Ne pas assimiler un contrat au mariage célébré, ni un matricule à un acte de naissance. L'original peut étayer un fait indirectement, avec limites.
6. Mettre à jour ensemble `data/genealogie.json`, `preuves/catalogue.json` et les données embarquées dans `index.html`. Attribuer des identifiants stables, ne pas fusionner des homonymes sans justification, conserver les contradictions. Vérifier tous les liens avant publication sur Git.
7. Inscrire au journal les documents réellement ajoutés, les faits démontrés, les limites et les recherches négatives. Pas de nouvelle preuve : le dire explicitement.

## Statuts

| Statut | Signification |
|---|---|
| documente | Fait précis appuyé par un document original identifié et lisible ; lien vers pièce requis |
| corrobore | Sources concordantes mais original à contrôler |
| familial | Témoignage familial, distinct d'un acte |
| collaboratif | Arbre/relevé/index, piste de recherche |
| hypothese | Lien ou fait non établi |
| contradiction | Sources incompatibles, pas d'arbitrage sans preuve |
| inconnu | Aucun justificatif individualisé |
| contexte | Ne prouve aucune filiation |

Le catalogue historique comporte 23 dossiers PDF dont P01, P02 et P03 enregistrés comme originaux probants ; P04 partiellement lisible. Les autres sont relevés, index ou contexte. Les qualifications historiques sont reprises sans nouvelle certification des pixels ou des annotations. Les 91 personnes de l'arbre sont conservées ; les 108 lignes Geneanet constituent des hypothèses distinctes, pas 108 personnes nouvelles avérées. Aucune nouvelle pièce originale n'a été acquise lors de la simplification.

## Confidentialité

Ne jamais rendre le dépôt public ni activer un hébergement public : l'arbre contient des informations de personnes vivantes. Ne pas envoyer de secrets ni de documents non communicables. L'historique Git reste conservé pour permettre la restauration ; le nouveau contenu actif ne comporte plus de moteur. Les recherches sont faites au fil des demandes, sans promesse de tâche en arrière-plan.

## Navigation de l'interface

L'accueil présente l'ascendance complète, sur 4, 8 ou 15 générations. Cliquer sur un ancêtre ouvre sa fiche. La bibliothèque PDF propose une recherche et un filtre par qualité de source, des aperçus des images annotées lorsque disponibles et un lecteur PDF avec téléchargement. Les 23 dossiers existants restent différenciés : 3 originaux catalogués, 1 partiel, autres relevés/index/contexte. Aucun document neuf n'est créé pour remplir la galerie.

Sous Windows : `Start-Process .\index.html` depuis le dépôt. Aucun Docker ni serveur.

## Graphe interactif (Cytoscape.js)

Le nouvel accueil utilise Cytoscape.js 3.35.0, fourni localement dans `vendor/` sous licence MIT. Aucun CDN, aucune installation Node et aucune transmission de l'arbre à un service externe. L'ascendance, la descendance et la vue de toute la famille sont navigables à la souris, à la molette, au tactile et au clavier. Sélectionner une personne ou une liaison affiche les pièces disponibles dans le panneau latéral ; une pièce associée n'est pas forcément une preuve de parenté. Les unions déclarées apparaissent dans la vue famille entière. Les liens généalogiques vont de l'enfant vers le parent. Les niveaux de l'ascendance correspondent à la distance minimale depuis la racine choisie, non à une datation historique. Les 91 personnes, 100 filiations et 18 unions sont inchangées. Les 23 dossiers PDF restent accessibles. Si la bibliothèque ne peut pas être chargée, une vue en liste reste disponible.

Commandes Windows : `git pull --ff-only`, puis `Start-Process .\index.html`. Utiliser Tout afficher pour adapter le zoom, Centrer pour revenir à la sélection, Plein écran pour agrandir le graphe. Les flèches du clavier déplacent le graphe lorsqu'il est focalisé ; + et - ajustent le zoom, 0 adapte la vue. Échap ferme le lecteur PDF ou quitte le mode agrandi.
