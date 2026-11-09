# Correctif calendrier et renommage

Le calendrier utilise FullCalendar quand la bibliothèque externe est accessible. Sinon, un calendrier mensuel local s’affiche automatiquement. Les erreurs d’un seul microservice n’empêchent plus les autres événements de s’afficher.

Le projet Docker Compose se nomme `event_organizer`, les conteneurs auront des noms préfixés `event_organizer-`. Le nom du dossier est `event_organizer`. Les services internes conservent leurs noms pour préserver les appels REST.

## Attention aux données existantes
Le changement de nom du projet Docker Compose crée un **nouveau volume PostgreSQL**. Les anciens comptes et événements ne sont pas supprimés, mais ne seront pas visibles dans la nouvelle instance. Ne lancez pas `docker compose down -v`. Pour migrer les anciennes données, exporter puis importer PostgreSQL séparément.

## Vérifications
- Se connecter et ouvrir Calendrier.
- Couper Internet et rafraîchir : le calendrier de secours doit rester visible.
- Accepter une invitation et vérifier la présence de l’événement dans le calendrier.
- Vérifier les noms des conteneurs dans Docker Desktop.
