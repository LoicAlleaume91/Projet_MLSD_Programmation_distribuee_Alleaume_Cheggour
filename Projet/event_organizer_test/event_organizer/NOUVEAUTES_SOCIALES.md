# Version sociale — fonctionnalités ajoutées

- Recherche de personnes et demandes d’amis (acceptation/refus/suppression).
- Événements publics ou privés, coorganisateurs, invitations et réponses.
- Saisie de créneaux de disponibilité et classement par nombre de personnes disponibles.
- Nouvelle navigation : calendrier, amis, invitations, profil.
- Démarrage : lancer Docker Desktop, puis double-cliquer sur DEMARRER.bat.

## Limites à connaître

Prototype pédagogique **non audité en sécurité** : les événements privés ne sont pas encore protégés sur tous les endpoints directs, les invitations ne sont pas restreintes aux seuls amis, et la validation d’identité des coorganisateurs reste à ajouter. Le choix final de date se fait manuellement, à partir du classement des créneaux. Pas de notifications temps réel ni de graphiques avancés. Ne pas exposer ce prototype sur Internet ni y utiliser de vraies données personnelles. Les images Docker et le cluster Kubernetes n'ont pas été testés ici.
