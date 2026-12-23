# Modification du pseudo

Dans **Profil**, modifiez votre pseudo puis cliquez sur **Enregistrer mon pseudo**.

Les pseudos acceptent les lettres accentuées, chiffres, espaces, ponctuation, symboles et emoji (120 caractères maximum). Les caractères de contrôle sont refusés. Les pseudos ne sont pas uniques : la recherche d’amis continue de fonctionner, mais plusieurs comptes peuvent porter le même pseudo.

L’API expose `PATCH /api/users/me/pseudo` (JWT requis). Le nouveau pseudo est enregistré dans PostgreSQL, sans migration de base de données. Les amis verront le nouveau nom au prochain chargement.

**Démarrage :** ouvrez Docker Desktop puis double-cliquez sur `DEMARRER.bat`. Les volumes existants ne sont pas volontairement supprimés.
