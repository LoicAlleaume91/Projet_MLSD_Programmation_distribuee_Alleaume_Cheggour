# Mot de passe oublié — démonstration locale

1. Démarrer Docker Desktop, puis double-cliquer sur DEMARRER.bat.
2. Ouvrir http://localhost:8080 et créer un compte.
3. Se déconnecter, cliquer sur « Mot de passe oublié ? », saisir l’adresse email.
4. En mode démonstration, un lien apparaît à l’écran pour les comptes existants.
5. Cliquer sur ce lien, saisir un nouveau mot de passe, puis se reconnecter.

## Important pour la mise en ligne

`RESET_DEV_MODE: "true"` est prévu **uniquement pour une utilisation locale** : il affiche le lien de réinitialisation dans le navigateur. Avant toute mise en ligne, le désactiver et configurer `SMTP_HOST`, `SMTP_PORT`, `SMTP_FROM`, `SMTP_USER`, `SMTP_PASSWORD` pour envoyer les liens par email. Sans SMTP, aucun email n’est envoyé.

Les jetons sont stockés sous forme de hachage SHA-256, expirent après 15 minutes et ne sont utilisables qu’une fois. Le système ne révoque pas les sessions JWT existantes : une révocation des sessions et une limitation globale des requêtes restent nécessaires pour une production réelle.
