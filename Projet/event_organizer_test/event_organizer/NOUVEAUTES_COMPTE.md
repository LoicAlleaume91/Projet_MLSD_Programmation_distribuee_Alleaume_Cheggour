# Gestion du compte

- **Se déconnecter** : dans la navigation et sur le profil. Efface le jeton de session du navigateur.
- **Supprimer mon compte** : dans Profil. Double confirmation et vérification du mot de passe. Supprime le compte, les amitiés, les invitations, participations et événements organisés.
- **Attention** : les suppressions sont distribuées entre microservices, sans transaction atomique globale. Si un service tombe pendant la suppression, réessayer.
- **Mot de passe oublié** : toujours en mode démonstration local, sans envoi de mail. Si vous avez oublié le mot de passe du compte Ensemble, utilisez le lien de récupération local. Cela ne récupère pas le mot de passe de votre boîte email.
- Les jetons déjà émis restent techniquement valides jusqu'à expiration pour les services qui ne vérifient pas l'existence du compte. À renforcer avant toute mise en production.
- Reconstruire les conteneurs avec DEMARRER.bat. Les données PostgreSQL existantes sont conservées.
