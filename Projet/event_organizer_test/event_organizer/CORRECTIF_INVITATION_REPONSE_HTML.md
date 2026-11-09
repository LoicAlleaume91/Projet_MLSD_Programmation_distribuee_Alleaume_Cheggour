# Diagnostic des invitations

Le message `Unexpected token '<'` signifie qu'une page HTML est revenue à la place du JSON attendu. Il ne prouve pas à lui seul si la cause est un proxy mal configuré ou un service indisponible.

Cette version :
- empêche la Gateway de rediriger les routes `/api/` inconnues vers l'interface ;
- convertit les erreurs de proxy 502/503/504 en JSON explicite ;
- affiche la route et le code HTTP en cas de réponse inattendue ;
- fournit `VERIFIER_INVITATIONS.bat` pour inspecter les services et les journaux.

Pour valider l'envoi réel : créer deux comptes, devenir amis, créer un événement avec le compte A, inviter B, vérifier le retour HTTP 201, puis accepter avec B et vérifier le calendrier. Aucun test Docker n'a été exécuté lors de la création de cette archive.
