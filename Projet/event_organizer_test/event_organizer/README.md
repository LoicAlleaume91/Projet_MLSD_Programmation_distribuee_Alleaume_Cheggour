# Agenda collectif — Projet universitaire microservices

**Livraison de code intégral (prototype pédagogique)**. Quatre services FastAPI, frontend FullCalendar, PostgreSQL, Docker Compose, Kubernetes et Ingress. Ne pas confondre génération de code et validation d'un déploiement : les tests Docker/Kubernetes sont à réaliser sur votre machine.

## Démarrage rapide sur Windows

1. Installer Docker Desktop et activer Docker Compose.
2. Dans VS Code, ouvrir ce dossier et exécuter `docker compose up --build -d`.
3. Ouvrir http://localhost:8080, créer un compte (mot de passe de 8 caractères minimum), se connecter, créer un événement et s'y inscrire.
4. Voir les journaux avec `docker compose logs -f`, arrêter avec `docker compose down` (sans `-v` pour conserver PostgreSQL).
5. Tester les API : `http://localhost:8080/api/events/docs` peut ne pas fonctionner via la passerelle selon les URLs de Swagger ; consulter les routes via `/api/events/openapi.json` ou lancer les services individuellement.

## Architecture

- `users` : inscription, login JWT, profil
- `events` : CRUD événements, propriétaire requis pour modifier/supprimer
- `registrations` : inscription, capacité, appel REST au service événements
- `stats` : agrégation REST de l'activité de l'utilisateur
- `db` : PostgreSQL, tables distinctes dans une instance partagée (séparation logique, pas isolation forte)
- `gateway` : reverse proxy Nginx en Compose ; Ingress Nginx en Kubernetes
- `frontend` : HTML/CSS/JS + FullCalendar chargé via CDN (connexion Internet nécessaire pour le calendrier)

## Points à renforcer avant la soutenance

- **Sécurité** : changer les secrets, ajouter HTTPS, isoler davantage le réseau, ajouter RBAC explicite si des permissions API sont nécessaires, éviter les identifiants en clair dans Compose, analyser les images.
- **Kubernetes** : configurer le contrôleur Ingress et une StorageClass, tester le comportement de PostgreSQL avec les règles Pod Security et les droits sur les volumes ; le conteneur frontend Nginx peut nécessiter une adaptation pour `runAsNonRoot`.
- **Cohérence** : les inscriptions d'un événement supprimé ne sont pas supprimées automatiquement ; capacité sous concurrence non transactionnelle entre services.
- **Qualité** : ajouter tests d'intégration, fixtures de démonstration, validation renforcée des emails, migrations Alembic, édition depuis l'interface, graphiques statistiques, gestion d'erreurs améliorée.
- **Barème** : publication Docker Hub, déploiement Kubernetes, tests de sécurité, cloud et mTLS ne sont **pas effectués** par cette archive. Aucune note n'est garantie.

## Tests

`python -m pip install pytest` puis `python -m pytest tests -q`. Ces tests vérifient la présence de fichiers ; ils ne prouvent pas le bon fonctionnement métier. Tester manuellement le parcours utilisateur complet.

## Déploiement Kubernetes

Voir `k8s/README.md`. Les manifests sont une base de travail et nécessitent validation et ajustements locaux. Le fichier `secrets.example.yaml` est un modèle, pas un secret sûr.


Nom du projet Docker Compose : `event_organizer`. Dossier racine : `event_organizer`.
