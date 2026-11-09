# Correctif de lancement et gestion de compte

La version précédente vérifiait si le port 8080 était occupé **avant** d'arrêter les anciens conteneurs du même projet. Elle pouvait donc détecter sa propre ancienne version comme une application concurrente et changer inutilement de port, voire échouer au démarrage.

Cette version arrête d'abord les conteneurs du projet avec `docker compose down --remove-orphans` **sans l'option `-v`** (les volumes PostgreSQL ne sont pas effacés), puis vérifie les ports, reconstruit les images et attend une réponse de l'interface ET de l'API Utilisateurs. Elle corrige également le nettoyage des inscriptions liées aux événements privés lors de la suppression du compte.

## Lancement

1. Décompresser dans un nouveau dossier, sans copier de fichiers d'anciennes versions.
2. Démarrer Docker Desktop.
3. Double-cliquer sur `DEMARRER.bat`.
4. Vérifier `http://localhost:8080` (ou 8081 si le script le signale).
5. Si le démarrage échoue, utiliser `DIAGNOSTIC.bat` et communiquer les journaux affichés.

**Données existantes** : le nom de projet Compose `ensemble-repare` est conservé, afin de réutiliser son volume si cette version remplace une installation antérieure du même projet. Le déplacement sur une autre machine ou le changement de nom de projet peut créer un autre volume.

**Limite** : ce correctif est vérifié statiquement mais n'a pas été exécuté avec Docker ici. La suppression interservices n'est pas transactionnelle et ne doit pas être présentée comme sûre pour une mise en production.
