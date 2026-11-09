# Correctif invitations et calendrier

- `registrations /invitations/me` enrichit les invitations en appelant `events` et `users` via REST. Le nom et le titre ne sont plus des identifiants bruts.
- `registrations /registrations/me` renvoie les IDs des événements auxquels l’utilisateur participe.
- Le calendrier charge les événements publics, ceux organisés et ceux auxquels l’utilisateur participe, y compris les événements privés acceptés.
- Après acceptation, l’interface recharge invitations et calendrier.
- `users /internal/users/{id}/summary` ne fournit que le pseudo et exige la clé interservices.

## Vérification manuelle
1. Créer deux comptes A et B et les ajouter en amis.
2. A crée un événement privé et invite B.
3. B consulte Invitations : le titre et le pseudo de A doivent apparaître.
4. B accepte, ouvre Calendrier : l’événement privé doit être visible.
5. Redémarrer Docker et reconnecter B : l’événement doit rester visible.

Les conteneurs Docker n'ont pas été exécutés dans cet environnement. Ne pas utiliser cette configuration locale en production : plusieurs routes de lecture d’événements doivent encore être sécurisées.
