# Ensemble — démarrage et récupération de mot de passe

1. Installer et ouvrir Docker Desktop (moteur actif).
2. Extraire **tout** le ZIP dans un nouveau dossier.
3. Double-cliquer `DEMARRER.bat` et attendre le message « APPLICATION PRETE ».
4. Ouvrir l’adresse affichée. Si le port 8080 est occupé, le script essaie le 8081.
5. Se déconnecter (« Quitter »), puis cliquer « Mot de passe oublié ? ».
6. Entrer l'adresse d'un **compte déjà créé**. Le lien apparaît directement sur la page, sans email.
7. Cliquer le lien, saisir un nouveau mot de passe (8 caractères minimum), puis se connecter.

Les données PostgreSQL du précédent projet Docker ne sont pas automatiquement importées dans ce projet (nom de projet isolé). Recréer un compte de test au besoin.

En cas d'échec, le script affiche les journaux Docker et conserve la fenêtre ouverte. `DIAGNOSTIC.bat` affiche les conteneurs et les journaux.

Ce projet est destiné à une démonstration locale. Ne pas exposer `RESET_DEV_MODE=true` sur Internet.
