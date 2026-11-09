# Correction vérifiée : microservice Inscriptions

## Cause racine

Dans `services/registrations/app/main.py`, la classe SQLAlchemy `Departure` était déclarée **deux fois**, avec la même table `event_departures`. À l’import du module par Uvicorn, SQLAlchemy levait `InvalidRequestError: Table 'event_departures' is already defined`. Le microservice Inscriptions ne pouvait donc pas démarrer, et Nginx retournait une erreur 503 lors des invitations.

## Correctifs

- Suppression de la seconde déclaration de `Departure`.
- Création des tables après la déclaration de tous les modèles.
- `DEMARRER.bat` vérifie maintenant explicitement `/api/registrations/health` avant d’annoncer le succès.
- Test automatisé de démarrage et d’envoi d’invitation avec SQLite temporaire et simulation du service Événements.

## Lancement

1. Décompresser le ZIP dans un nouveau dossier.
2. Ouvrir Docker Desktop.
3. Double-cliquer sur `DEMARRER.bat`. Le script reconstruit les images.
4. Créer un événement avec un compte A et inviter le compte B.
5. Vérifier l’invitation sur le compte B.

Le test automatisé peut être lancé dans un environnement Python avec `pytest`, `httpx`, `FastAPI`, `SQLAlchemy` et `PyJWT` installés : `pytest tests/test_registrations_invitations.py -q`.

**Important :** ce test vérifie le démarrage du microservice et la création d’une invitation, pas une exécution complète de Docker sur Windows. Les volumes PostgreSQL existants ne sont pas supprimés.
