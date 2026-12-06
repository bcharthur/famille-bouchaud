# Famille Bouchaud

Dépôt privé de recherche généalogique. L'arbre contient des informations de travail, pas des filiations toutes prouvées.

## Lancer l'arbre

Après avoir récupéré la branche `main`, ouvrir `index.html` dans le navigateur. Sous Windows :

    git pull --ff-only
    Start-Process .\index.html

Aucun serveur, Docker, Python ou installation npm. Cytoscape.js 3.35.0 est inclus localement (licence MIT).

L'accueil présente l'ascendance de bas en haut, avec les générations en rangées et les parents dans leurs branches respectives. Choisir une profondeur, rechercher une personne, cliquer sur un lien ou une fiche, déplacer le fond, zoomer à la molette, utiliser Tout afficher ou Plein écran. Les unions déclarées apparaissent entre les parents lorsqu'elles sont renseignées. Les autres vues permettent de parcourir la descendance ou toute la famille. Les identités répétées dans des branches sont des occurrences du même identifiant, pas de nouvelles personnes.

## Sources et preuves

- `data/genealogie.json` : 91 fiches de travail, 100 liens parent-enfant et 18 unions déclarées. Les anciennes affirmations documentées sont rétrogradées en indications à vérifier, car leurs pièces ont été retirées.
- `recherches/` : relevés, références, liens Geneanet et journal. Sources informatives seulement.
- `preuves/catalogue.json` : registre des futurs actes originaux vérifiés, vide au redémarrage du 6 décembre 2026.
- `index.html` : interface locale et données embarquées. Mettre à jour ensemble avec les JSON.

L'intégralité des anciens PDF, captures, annotations, rapports, archives ZIP et autres fichiers du dossier preuves a été retirée de la version active, sans réécriture de l'historique Git. Aucun dossier de synthèse ne doit être compté comme acte.

Pour chaque nouvel original effectivement obtenu : conserver sa provenance et son fichier intact, produire une copie annotée en soulignant les zones lisibles, noter cote, vue/page, date de consultation, transcription, limites et empreinte si possible. Relier la preuve seulement aux faits qu'elle étaye. Ne pas produire de faux acte PDF à partir d'un relevé, ne pas déduire une parenté d'un nom identique. Un contrat ne prouve pas qu'un mariage a été célébré.

Ne pas publier le dépôt ni les données personnelles de personnes vivantes.
