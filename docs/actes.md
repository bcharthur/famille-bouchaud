# Recherche d'actes par personne

L'ancien cabinet se limitait à ordonner des recherches et à capturer des relevés.
Le service `actes` produit désormais un inventaire de quatre catégories : naissance
ou baptême, mariage civil/religieux, contrat de mariage notarié, décès ou sépulture.
Chaque union connue a ses deux pièces distinctes. Les événements inconnus et récents
sont affichés sans créer de faux actes ni envoyer de données privées au Web.
Les 91 fiches de l'arbre et les 108 fiches fournies restent distinctes en cas de
doute sur l'identité. Le nombre de fiches ne signifie donc pas 199 personnes uniques.

Les références collaboratives P10–P17 sont exploitées comme pistes de registre/vue,
avec les alternatives de pagination conservées. Qwen reçoit une capture de Chromium,
le DOM visible et une liste bornée d'actions autorisées, et peut choisir uniquement
un identifiant. Les valeurs des formulaires proviennent des missions, pas de l'IA.
Les restrictions robots, protections et limites réseau restent bloquantes.
Aucun clic sur paiement, connexion ou dépôt de fichiers. L'API Ollama reste locale.

    docker compose -f compose.yaml -f compose.gpu.yaml --profile actes up -d --build web actes
    docker compose -f compose.yaml -f compose.gpu.yaml logs -f actes

Rapport : http://localhost:8766/preuves/actes/index.html
Dossiers : preuves/actes/documents/<identifiant de mission>.

Le service conserve le fichier réellement obtenu d'un lien de téléchargement
public institutionnel ou d'un manifeste IIIF sous droits explicites. Une image
peut être convertie en PDF, sans altérer la source ; une transcription ou une
capture HTML n'est jamais un acte original. La transcription et la concordance
restent à vérifier sur l'original. Les résultats restent locaux.

Limites : 5 missions par vague, 12 décisions par source et 4 recherches Tavily par campagne par défaut. Le service parcourt toutes les missions historiques inédites, avec pause réseau de 60 secondes entre vagues. Les missions sans commune ni source observée sont signalées ; les échecs ne sont retentés qu'avec --retry. Les refus par hôte restent mémorisés pendant toute la campagne. Le portail réel et ses visionneuses doivent encore être
qualifiés ; un téléchargement via bouton sans lien direct ou une visionneuse
non compatible peut nécessiter un adaptateur. Les communes manquantes ne sont pas
inventées. Un contrat notarié peut ne pas exister ou n'être disponible qu'en salle.
Un PDF acquis ne prouve pas automatiquement une filiation.

Inventaire seul, sans réseau ni IA :

    docker compose --profile actes run --rm --no-deps actes --inventory-only

Reprise d'une campagne interrompue : `docker compose -f compose.yaml -f compose.gpu.yaml --profile actes up -d --force-recreate actes`. Les fichiers et états restent persistants.
