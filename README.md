# Famille Bouchaud — archives privées

Dossier généalogique de travail au 5 décembre 2026. **Ne pas publier le dépôt ni activer un site public** : personnes vivantes, données d'état civil et reproductions d'archives. Les droits de réutilisation des images doivent être vérifiés avant diffusion.

## Consultation
Cloner le dépôt puis ouvrir `index.html` dans le navigateur. Aucun serveur ni dépendance externe. Le site offre un arbre ascendant navigable, les fiches individuelles avec parents/enfants/conjoints, un répertoire filtrable, une chronologie, les sources et une liste de recherches à cocher. Pour accéder à toutes les branches, cliquer sur les personnes dans les fiches.

## Données
- `data/genealogie.json` : source de vérité modifiable ; personnes, relations typées, unions, sources, événements, pistes, actes recherchés.
- `data/genealogie.js` : copie générée pour permettre l'ouverture hors ligne (file://). Après modification du JSON : `python scripts/build.py`.
- `preuves/` : fichiers d'archives originaux et captures, à importer à partir du ZIP de pièces fourni dans la conversation. Les liens existent déjà dans les fiches. Le connecteur GitHub utilisé ne permet pas de transférer directement les octets des pièces du conteneur ; voir `preuves/README.md`.
- `docs/methode.md` : règles de preuve et contradictions.
- `scripts/build.py` : validation des identifiants, relations, sources, cycles ; génération du JS et signalement des pièces absentes.

## Niveaux de preuve
Documenté (document explicite), corroboré, familial, collaboratif, hypothèse, contexte. Une source de type original peut être un scan d'un acte, et non une preuve de toutes les affirmations. Les dates et filiations anciennes proviennent principalement de Geneanet ; vérifier les originaux. Aucun rattachement héraldique démontré.

## Import des preuves
Extraire le ZIP des pièces **à la racine du clone** : il contient le dossier `preuves/`. Puis :
```powershell
git add preuves
git commit -m "Ajouter les pièces justificatives originales"
git push origin main
```
Ne pas publier le dépôt. Le HTML est conçu pour la consultation locale.

## Dossier de preuves (V2)
Ouvrir `preuves/index.html`, ou utiliser le nouvel onglet du portail. Le catalogue et les références sont versionnés. Importer `Famille_Bouchaud_Preuves_V2.zip` à la racine pour les images et PDF ; voir `docs/preuves.md`.


## Moteur Python de recherche et de preuves
Voir [docs/moteur.md](docs/moteur.md). Installer `requirements.txt`, puis `python -m genealogie doctor` et `python -m genealogie run --offline`. Le rapport interactif est `preuves/moteur/index.html`.

## Docker (Windows / Linux)

Voir [docs/docker.md](docs/docker.md) pour le lancement complet avec Ollama, OCR,
Tavily, GPU NVIDIA optionnel, rapports Web locaux et reprise persistante.
