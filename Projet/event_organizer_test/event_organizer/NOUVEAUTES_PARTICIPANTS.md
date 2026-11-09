# Participants et départs

- Sur une carte événement, cliquer sur **Voir les participants** pour afficher les pseudos et les organisateurs.
- Lorsqu’une personne clique sur **Se désinscrire**, un départ horodaté est enregistré.
- Les départs restent consultables dans l’historique de l’événement, même si la personne se réinscrit.
- Le service Inscriptions appelle les API REST Événements et Utilisateurs pour vérifier l’accès et résoudre les pseudos.
- Les événements privés ne révèlent pas leur liste aux utilisateurs non autorisés.
- Le stockage utilise une nouvelle table PostgreSQL créée automatiquement au démarrage du service.

Test conseillé : créer deux comptes, inscrire le second, consulter les participants, puis se désinscrire et vérifier l'historique.

Attention : pas de notifications push ni de chat système automatique à ce stade.
