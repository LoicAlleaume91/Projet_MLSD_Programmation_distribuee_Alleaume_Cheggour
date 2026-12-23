# Correctif de demarrage - ports occupes

Le lanceur recherche maintenant un port libre entre 8080 et 8099 et affiche l’URL choisie. Il n’arrete pas les autres projets Docker.

1. Decompresser dans un nouveau dossier.
2. Demarrer Docker Desktop.
3. Double-cliquer DEMARRER.bat.
4. Utiliser l’adresse affichee (par exemple http://localhost:8082).

Les anciennes versions peuvent rester en fonctionnement sur leurs ports. Pour les arreter sans supprimer leurs donnees, executer leur propre ARRETER.bat.

Attention : cette correction concerne le conflit de ports. Elle ne valide pas le fonctionnement complet de l’application.
