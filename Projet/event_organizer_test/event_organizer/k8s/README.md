# Kubernetes
1. Construire les images avec `docker build -t VOTRE_DOCKERHUB/agenda-events:latest services/events` (et de même pour users, registrations, stats, frontend).
2. Publier les cinq images avec `docker push`.
3. Remplacer `VOTRE_DOCKERHUB` dans `workloads.yaml`.
4. Modifier les mots de passe et la clé JWT dans `secrets.example.yaml` puis enregistrer le résultat sous `secrets.local.yaml` (ne jamais le commiter).
5. `kubectl apply -f namespace.yaml`, puis `kubectl apply -f secrets.local.yaml`, puis `kubectl apply -f workloads.yaml`, puis `kubectl apply -f ingress.yaml`.
6. Installer/configurer un contrôleur Ingress compatible avec votre cluster ; vérifier `kubectl -n agenda get pods,svc,ingress`.
Attention : NetworkPolicy exige un CNI compatible ; les politiques fournies sont une base à tester. L'Ingress seul ne fournit pas TLS. Aucun déploiement cloud ou mTLS n'est livré.


Nom du projet Docker Compose : `event_organizer`. Dossier racine : `event_organizer`.
