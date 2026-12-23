"""Nettoyage des invitations, lance chaque jour par un CronJob Kubernetes.

Usage : python -m app.cleanup [--dry-run]

Supprime :
- les invitations en attente dont la date d'expiration est passee ;
- les invitations refusees depuis au moins DECLINED_RETENTION_DAYS jours (30 par defaut).
Les invitations acceptees ne sont jamais supprimees.
Les regles metier ne dependent pas de ce script : l'expiration est deja verifiee a chaque requete.
"""
import argparse
import os
import sys
from datetime import datetime, timedelta, timezone

from sqlalchemy import text

from .common import engine

RULES = {
    "invitations en attente expirees": "status='pending' AND expires_at <= :now",
    "invitations refusees depuis le delai de conservation": "status='declined' AND responded_at <= :cutoff",
}


def main():
    parser = argparse.ArgumentParser(description="Nettoyage des invitations expirees ou refusees")
    parser.add_argument("--dry-run", action="store_true", help="compter sans supprimer")
    args = parser.parse_args()
    now = datetime.now(timezone.utc)
    params = {"now": now, "cutoff": now - timedelta(days=int(os.getenv("DECLINED_RETENTION_DAYS", "30")))}
    try:
        with engine.begin() as conn:  # une seule transaction : tout ou rien
            for label, condition in RULES.items():
                if args.dry_run:
                    count = conn.execute(text(f"SELECT count(*) FROM invitations WHERE {condition}"), params).scalar_one()
                    print(f"[dry-run] {label} : {count} a supprimer")
                else:
                    count = conn.execute(text(f"DELETE FROM invitations WHERE {condition}"), params).rowcount
                    print(f"{label} : {count} supprimee(s)")
    except Exception as exc:  # le detail peut contenir l'URL de connexion : seul le type est affiche
        print(f"ECHEC du nettoyage : {type(exc).__name__}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
