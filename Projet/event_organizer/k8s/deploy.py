#!/usr/bin/env python3
"""Deploiement Kubernetes d'Event Organizer (namespace agenda).

Usage, depuis le dossier event_organizer :
    python k8s/deploy.py              deploiement reel
    python k8s/deploy.py --dry-run    simulation : rien n'est cree ni modifie
Options :
    --context NOM     contexte kubectl (defaut : docker-desktop)
    --namespace NOM   namespace cible (defaut : agenda)
    --timeout S       attente maximale par Deployment, en secondes (defaut : 180)

Codes de sortie : 0 succes, 1 echec, 2 simulation partielle, 130 interruption.

Secrets : POSTGRES_PASSWORD, JWT_SECRET et INTERNAL_API_KEY sont generes une seule fois,
puis conserves. Ils sont transmis a kubectl par l'entree standard (jamais en argument),
ne sont jamais affiches ni ecrits sur disque, et le Secret est cree avec create/replace,
jamais avec apply (qui en garderait une copie lisible dans une annotation).

Fichiers appliques, dans cet ordre : namespace.yaml, ServiceAccount (workloads.yaml),
network-policy.yaml (avant tout pod : jamais de periode sans isolation reseau), PostgreSQL,
microservices et frontend (workloads.yaml), gateway.yaml avec la ConfigMap gateway-routes generee
depuis ../gateway/nginx.conf (configuration de Loic, inchangee), puis cronjob.yaml (nettoyage).
Non applique : ingress.yaml (remplace par la gateway).
Uniquement la bibliotheque standard Python et kubectl.
"""
import argparse
import base64
import copy
import hashlib
import json
import secrets
import shutil
import subprocess
import sys
import time
from pathlib import Path

K8S_DIR = Path(__file__).resolve().parent
LOIC_NGINX_CONF = K8S_DIR.parent / "gateway" / "nginx.conf"

SECRET_NAME = "agenda-secrets"
SECRET_KEYS = ("POSTGRES_PASSWORD", "JWT_SECRET", "INTERNAL_API_KEY")
APP_SA = "agenda-app"
PVC_NAME = "postgres-data"
ROUTES_CM, EDGE_CM = "gateway-routes", "gateway-edge"
HASH_ROUTES = "event-organizer/routes-conf-sha256"
HASH_EDGE = "event-organizer/edge-conf-sha256"
DB_ITEMS = {("PersistentVolumeClaim", PVC_NAME), ("Deployment", "postgres"), ("Service", "postgres")}
# Deployments qui doivent declarer une readinessProbe : tous ceux de l'application
REQUIRED_PROBES = ("postgres", "events", "registrations", "users", "stats", "frontend", "gateway")
SUBST_NS = "default"  # namespace toujours present : validation en simulation quand le vrai est absent
LAST_APPLIED = "kubectl.kubernetes.io/last-applied-configuration"
PSA_LABEL = "pod-security.kubernetes.io/enforce"
EXCLUDED = (("ingress.yaml", "remplace par la gateway nginx (gateway.yaml)"),)
NETPOL_FILE, CRON_FILE = "network-policy.yaml", "cronjob.yaml"
DENY_ALL = "default-deny-all"
CRON_NAME = "invitation-cleanup"

VERIFIE, PARTIEL, NON_VERIFIE, EXCLU = "VERIFIE", "PARTIEL", "NON VERIFIE", "EXCLU"

CTX = "docker-desktop"
NS = "agenda"


class DeployError(Exception):
    pass


class Parser(argparse.ArgumentParser):
    """Erreur d'usage -> code 1 (le code 2 est reserve a la simulation partielle)."""

    def error(self, message):
        self.print_usage(sys.stderr)
        print(f"{self.prog}: erreur : {message}", file=sys.stderr)
        sys.exit(1)


class Report:
    """Bilan : chaque verification est VERIFIE, PARTIEL (avec substitution), NON VERIFIE ou EXCLU."""

    def __init__(self):
        self.rows = []

    def add(self, status, what, detail=""):
        self.rows.append((status, what, detail))
        print(f"  [{status}] {what}" + (f" : {detail}" if detail else ""))

    def incomplete(self):
        return [r for r in self.rows if r[0] in (PARTIEL, NON_VERIFIE)]

    def show(self):
        print("\n=== BILAN DES VERIFICATIONS ===")
        for s, w, d in self.rows:
            print(f"{s:<12} {w}" + (f" : {d}" if d else ""))


# ---------------------------------------------------------------- outils kubectl

def kubectl(args, stdin=None, timeout=60, check=True, sensitive=False):
    """Execute kubectl. Les arguments ne contiennent jamais de secret. Avec sensitive=True,
    la sortie d'erreur n'est pas recopiee dans le message."""
    try:
        r = subprocess.run(["kubectl", "--context", CTX, *args], input=stdin, capture_output=True,
                           text=True, encoding="utf-8", errors="replace", timeout=timeout)
    except subprocess.TimeoutExpired:
        raise DeployError(f"delai depasse ({timeout} s) : kubectl {' '.join(args)}")
    if check and r.returncode != 0:
        detail = "(detail masque : operation sur un secret)" if sensitive else r.stderr.strip()
        raise DeployError(f"echec de : kubectl {' '.join(args)}\n{detail}")
    return r


def as_list(items):
    return json.dumps({"apiVersion": "v1", "kind": "List", "items": items})


def apply_items(items, dry):
    """kubectl apply (jamais utilise pour le Secret)."""
    if not items:
        return
    args = ["apply", "-f", "-"] + (["--dry-run=server"] if dry else [])
    out = kubectl(args, stdin=as_list(items)).stdout.strip()
    print("    " + out.replace("\n", "\n    "))


def exists(kind, name, ns=None):
    """Objet (dict) s'il existe, None s'il est absent ; toute autre erreur arrete le script."""
    r = kubectl(["get", kind, name, "-n", ns or NS, "-o", "json"], check=False, sensitive=True)
    if r.returncode == 0:
        return json.loads(r.stdout)
    if "NotFound" in r.stderr:
        return None
    raise DeployError(f"impossible de lire {kind}/{name} dans {ns or NS} (code {r.returncode})")


def step(n, msg):
    print(f"\n[{n}] {msg}")


# ---------------------------------------------------------------- lecture des manifestes

def load_items(filename):
    """Lit un manifeste via kubectl (sans PyYAML) et le place dans le namespace cible."""
    out = kubectl(["create", "--dry-run=client", "-o", "json", "-f", str(K8S_DIR / filename)]).stdout
    dec, pos, items = json.JSONDecoder(), 0, []
    while True:
        while pos < len(out) and out[pos].isspace():
            pos += 1
        if pos >= len(out):
            break
        obj, pos = dec.raw_decode(out, pos)
        items.extend(obj["items"] if obj.get("kind") == "List" else [obj])
    for i in items:
        if i["kind"] == "Namespace":
            i["metadata"]["name"] = NS
        else:
            i["metadata"]["namespace"] = NS
    return items


def find(items, kind, name):
    return next((i for i in items if i["kind"] == kind and i["metadata"]["name"] == name), None)


def probe_desc(deployment):
    """Description courte de la readinessProbe du premier conteneur, ou None s'il n'en a pas."""
    p = deployment["spec"]["template"]["spec"]["containers"][0].get("readinessProbe")
    if not p:
        return None
    if "httpGet" in p:
        return f"GET {p['httpGet'].get('path', '/')}:{p['httpGet']['port']}"
    if "exec" in p:
        return "exec " + p["exec"]["command"][-1].split()[0]
    if "tcpSocket" in p:
        return f"TCP {p['tcpSocket']['port']}"
    return "autre"


def check_probes(deployments, report):
    """Les Deployments de REQUIRED_PROBES doivent declarer une readinessProbe : sans elle,
    'pret' signifierait seulement 'conteneur demarre'. Renvoie {nom: description ou None}."""
    probes = {d["metadata"]["name"]: probe_desc(d) for d in deployments}
    missing = [n for n in REQUIRED_PROBES if not probes.get(n)]
    if missing:
        raise DeployError(f"readinessProbe manquante dans les manifestes pour : {', '.join(missing)}")
    report.add(VERIFIE, "readinessProbe declarees", " ; ".join(f"{n} ({probes[n]})" for n in REQUIRED_PROBES))
    without = [n for n, p in probes.items() if not p]
    if without:
        print(f"  note : sans readinessProbe : {', '.join(without)} (pret = conteneur demarre)")
    return probes


def pod_templates(items):
    """(nom, spec de pod) pour chaque Deployment et CronJob : ce sont eux qui creent des Pods."""
    out = []
    for i in items:
        if i["kind"] == "Deployment":
            out.append((i["metadata"]["name"], i["spec"]["template"]))
        elif i["kind"] == "CronJob":
            out.append((i["metadata"]["name"], i["spec"]["jobTemplate"]["spec"]["template"]))
    return out


def check_netpols(netpols, templates, report):
    """Refus total present, et chaque composant (label app) doit avoir SA politique dediee
    (podSelector app=<nom>) : une politique partagee comme celle du DNS ne suffit pas, sinon le
    composant serait coupe par le refus total. Controle statique avant toute application."""
    if not netpols or any(n["kind"] != "NetworkPolicy" for n in netpols):
        raise DeployError(f"{NETPOL_FILE} doit contenir uniquement des NetworkPolicy")
    deny = find(netpols, "NetworkPolicy", DENY_ALL)
    if deny is None or deny["spec"].get("podSelector") not in ({}, None) \
            or sorted(deny["spec"].get("policyTypes", [])) != ["Egress", "Ingress"] \
            or deny["spec"].get("ingress") or deny["spec"].get("egress"):
        raise DeployError(f"{NETPOL_FILE} : la politique {DENY_ALL} (refus total Ingress et Egress) est absente ou modifiee")
    covered = {(n["spec"].get("podSelector") or {}).get("matchLabels", {}).get("app") for n in netpols} - {None}
    apps = {t["metadata"]["labels"]["app"] for _, t in templates}
    missing = sorted(apps - covered)
    if missing:
        raise DeployError(f"{NETPOL_FILE} : aucune politique dediee (app=...) pour {', '.join(missing)} (coupe par {DENY_ALL})")
    report.add(VERIFIE, f"Network Policies ({len(netpols)})", f"refus total {DENY_ALL} + flux explicites pour {', '.join(sorted(apps))}")


def sha256(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def gateway_items(gw_items):
    """Ajoute la ConfigMap gateway-routes (depuis gateway/nginx.conf) et les empreintes SHA-256
    des deux configurations nginx sur le modele de pod : toute modification de l'une ou de
    l'autre change le modele et declenche le redeploiement de la gateway."""
    edge, dep = find(gw_items, "ConfigMap", EDGE_CM), find(gw_items, "Deployment", "gateway")
    if edge is None or dep is None or "edge.conf" not in edge.get("data", {}):
        raise DeployError("gateway.yaml ne contient plus la ConfigMap gateway-edge ou le Deployment gateway")
    if ROUTES_CM not in json.dumps(dep["spec"]["template"]["spec"].get("volumes", [])):
        raise DeployError(f"le Deployment gateway ne monte plus la ConfigMap {ROUTES_CM}")
    # LF comme dans Git : contenu et empreinte identiques quel que soit le systeme
    routes_text = LOIC_NGINX_CONF.read_bytes().decode("utf-8").replace("\r\n", "\n")
    routes = {"apiVersion": "v1", "kind": "ConfigMap",
              "metadata": {"name": ROUTES_CM, "namespace": NS, "labels": {"app": "gateway"}},
              "data": {"nginx.conf": routes_text}}
    h_routes, h_edge = sha256(routes_text), sha256(edge["data"]["edge.conf"])
    ann = dep["spec"]["template"]["metadata"].setdefault("annotations", {})
    ann[HASH_ROUTES], ann[HASH_EDGE] = h_routes, h_edge
    return [routes] + gw_items, h_routes, h_edge


# ---------------------------------------------------------------- etapes

def preflight():
    if sys.version_info < (3, 8):
        raise DeployError("Python 3.8 ou plus est requis")
    if not shutil.which("kubectl"):
        raise DeployError("kubectl est introuvable dans le PATH")
    contexts = kubectl(["config", "get-contexts", "-o", "name"]).stdout.split()
    if CTX not in contexts:
        raise DeployError(f"contexte kubectl inconnu : {CTX} (disponibles : {', '.join(contexts) or 'aucun'})")
    kubectl(["get", "--raw", "/version", "--request-timeout=15s"], timeout=30)
    for f in (K8S_DIR / "namespace.yaml", K8S_DIR / "workloads.yaml", K8S_DIR / "gateway.yaml",
              K8S_DIR / NETPOL_FILE, K8S_DIR / CRON_FILE, LOIC_NGINX_CONF):
        if not f.is_file():
            raise DeployError(f"fichier manquant : {f}")
    print(f"  kubectl present, contexte {CTX} joignable, manifestes et gateway/nginx.conf presents")


def ns_state():
    """'present' ou 'absent'. Toute autre situation est une erreur, jamais confondue avec 'absent'."""
    r = kubectl(["get", "namespace", NS, "-o", "json"], check=False)
    if r.returncode == 0:
        phase = json.loads(r.stdout).get("status", {}).get("phase")
        if phase != "Active":
            raise DeployError(f"le namespace {NS} est dans l'etat {phase} (suppression en cours ?)")
        return "present"
    if f'namespaces "{NS}" not found' in r.stderr:
        return "absent"
    raise DeployError(f"etat du namespace {NS} illisible :\n{r.stderr.strip()}")


def wait_namespace_ready():
    kubectl(["wait", "--for=jsonpath={.status.phase}=Active", f"namespace/{NS}", "--timeout=60s"], timeout=90)
    for _ in range(30):  # le compte 'default' est cree peu apres le namespace
        if exists("serviceaccount", "default") is not None:
            return
        time.sleep(1)
    raise DeployError(f"le compte de service 'default' n'apparait pas dans {NS}")


def restricted_active(report):
    """Verifie que la politique restricted est reellement appliquee : label present sur le
    namespace reel ET pod root refuse par le serveur (controle negatif, en dry-run).
    Renvoie (True, '') ou (False, raison) si le label n'est pas 'restricted'."""
    ns = json.loads(kubectl(["get", "namespace", NS, "-o", "json"]).stdout)
    level = ns["metadata"].get("labels", {}).get(PSA_LABEL)
    if level != "restricted":
        return False, f"label {PSA_LABEL} actuel : {level or 'absent'}"
    pod = {"apiVersion": "v1", "kind": "Pod", "metadata": {"name": "psa-negative-check", "namespace": NS},
           "spec": {"automountServiceAccountToken": False,
                    "containers": [{"name": "c", "image": "postgres:16-alpine", "securityContext": {"runAsUser": 0}}]}}
    r = kubectl(["create", "--dry-run=server", "-f", "-"], stdin=json.dumps(pod), check=False)
    if r.returncode == 0:
        raise DeployError(f"un pod root a ete accepte dans {NS} : la politique restricted n'est PAS appliquee")
    if "violates PodSecurity" not in r.stderr:
        raise DeployError(f"controle negatif refuse pour une autre raison que Pod Security :\n{r.stderr.strip()}")
    report.add(VERIFIE, f"Pod Security 'restricted' active sur {NS}", "label present, pod root refuse par le serveur")
    return True, ""


def psa_check(templates, real_sa, report):
    """Pod Security s'applique aux Pods, pas aux Deployments ni aux CronJob : un Pod equivalent a
    chaque modele est soumis en dry-run. Sans le compte agenda-app (pas encore cree), 'default' le
    remplace, car l'admission ServiceAccount passe avant Pod Security : c'est alors signale PARTIEL."""
    pods = []
    for name, tpl in templates:
        spec = copy.deepcopy(tpl["spec"])
        if not real_sa:
            spec["serviceAccountName"] = "default"
        pods.append({"apiVersion": "v1", "kind": "Pod", "spec": spec,
                     "metadata": {"name": f"psa-check-{name}", "namespace": NS}})
    kubectl(["create", "--dry-run=server", "-f", "-"], stdin=as_list(pods))
    what = f"Pods conformes a 'restricted' ({len(pods)} : {', '.join(n for n, _ in templates)})"
    if real_sa:
        report.add(VERIFIE, what, f"avec le vrai ServiceAccount {APP_SA}")
        report.add(VERIFIE, f"Reference au ServiceAccount {APP_SA} par les pods")
    else:
        report.add(PARTIEL, what, f"ServiceAccount 'default' utilise a la place de {APP_SA} (pas encore cree)")
        report.add(NON_VERIFIE, f"Reference au ServiceAccount {APP_SA} par les pods", "il serait cree au deploiement")


def validate_in_substitute(items, report):
    """Namespace absent (simulation uniquement) : validation serveur du schema et des valeurs dans
    SUBST_NS. 'create' et non 'apply' : nos objets sont valides tels quels, sans fusion."""
    free = []
    for i in items:
        kind, name = i["kind"], i["metadata"]["name"]
        if exists(kind, name, ns=SUBST_NS) is not None:
            report.add(NON_VERIFIE, f"{kind}/{name}", f"un objet du meme nom existe deja dans '{SUBST_NS}'")
        else:
            free.append(i)
    if free:
        copies = copy.deepcopy(free)
        for i in copies:
            i["metadata"]["namespace"] = SUBST_NS
        kubectl(["create", "--dry-run=server", "-f", "-"], stdin=as_list(copies))
        report.add(PARTIEL, f"Schema et valeurs de {len(free)} ressources",
                   f"valides dans '{SUBST_NS}' car {NS} n'existe pas (rien cree)")


def new_value():
    """64 caracteres hexadecimaux aleatoires (256 bits), sans caractere special : sans risque
    dans DATABASE_URL. Renvoyes encodes en base64 pour le champ data du Secret."""
    return base64.b64encode(secrets.token_hex(32).encode()).decode()


def secret_object(data, ns):
    return {"apiVersion": "v1", "kind": "Secret", "type": "Opaque",
            "metadata": {"name": SECRET_NAME, "namespace": ns}, "data": data}


def ensure_secret(dry, ns_present, report):
    name = f"Secret {SECRET_NAME}"
    if not ns_present:  # simulation uniquement : rien a lire, le Secret serait cree
        if exists("secret", SECRET_NAME, ns=SUBST_NS) is not None:
            report.add(NON_VERIFIE, name, f"un Secret du meme nom existe dans '{SUBST_NS}'")
            return
        obj = secret_object({k: new_value() for k in SECRET_KEYS}, SUBST_NS)
        kubectl(["create", "--dry-run=server", "-f", "-"], stdin=json.dumps(obj), sensitive=True)
        report.add(PARTIEL, name, f"serait cree (3 valeurs aleatoires) ; valide dans '{SUBST_NS}', valeurs jetees")
        return

    dry_flag = ["--dry-run=server"] if dry else []
    verb = "serait" if dry else "a ete"
    current = exists("secret", SECRET_NAME)
    pvc = exists("persistentvolumeclaim", PVC_NAME) is not None

    if current is None:
        if pvc:
            raise DeployError(f"le Secret {SECRET_NAME} est absent alors que le volume {PVC_NAME} existe : "
                              "un nouveau mot de passe ne correspondrait plus a la base PostgreSQL. "
                              "Restaurez le Secret, ou supprimez volontairement le PVC (perte des donnees).")
        obj = secret_object({k: new_value() for k in SECRET_KEYS}, NS)
        kubectl(["create", "-f", "-", *dry_flag], stdin=json.dumps(obj), sensitive=True)
        report.add(VERIFIE, name, f"{verb} cree avec 3 valeurs aleatoires (non affichees)")
        return

    if LAST_APPLIED in (current["metadata"].get("annotations") or {}):
        print(f"  ATTENTION : {SECRET_NAME} porte l'annotation {LAST_APPLIED} (copie lisible des valeurs) : "
              "il a ete cree avec 'kubectl apply'. A recreer a l'etape de securisation.")
    data = dict(current.get("data") or {})
    missing = [k for k in SECRET_KEYS if not data.get(k)]
    if not missing:
        report.add(VERIFIE, name, "existant conserve (3 cles presentes, valeurs inchangees)")
        return
    if "POSTGRES_PASSWORD" in missing and pvc:
        raise DeployError(f"POSTGRES_PASSWORD manque dans {SECRET_NAME} alors que le volume {PVC_NAME} existe : arret.")
    for k in missing:
        data[k] = new_value()
    current["data"] = data
    current["metadata"].pop("managedFields", None)  # resourceVersion conserve : pas d'ecrasement concurrent
    kubectl(["replace", "-f", "-", *dry_flag], stdin=json.dumps(current), sensitive=True)
    report.add(VERIFIE, name, f"{verb} complete ({', '.join(missing)}) ; autres valeurs conservees")


def diagnose():
    print("\n--- diagnostic ---")
    print(kubectl(["get", "pods", "-n", NS, "-o", "wide"], check=False).stdout)
    ev = kubectl(["get", "events", "-n", NS, "--sort-by=.lastTimestamp"], check=False).stdout.splitlines()
    for line in ev[-15:]:
        print(("  >>> " if "PodSecurity" in line else "  ") + line)


def wait_ready(names, timeout):
    for n in names:
        r = kubectl(["rollout", "status", f"deployment/{n}", "-n", NS, f"--timeout={timeout}s"],
                    timeout=timeout + 30, check=False)
        if r.returncode != 0:
            diagnose()
            raise DeployError(f"le Deployment {n} n'est pas pret apres {timeout} s\n{r.stderr.strip()}")
        print(f"    {n} : pret")


# ---------------------------------------------------------------- programme principal

def main(argv=None):
    global CTX, NS
    p = Parser(description="Deploiement Kubernetes d'Event Organizer")
    p.add_argument("--context", default="docker-desktop", help="contexte kubectl (defaut : docker-desktop)")
    p.add_argument("--namespace", default="agenda", help="namespace cible (defaut : agenda)")
    p.add_argument("--timeout", type=int, default=180, help="attente maximale par Deployment, en secondes")
    p.add_argument("--dry-run", action="store_true", help="tout verifier sans rien creer ni modifier")
    a = p.parse_args(argv)
    if a.timeout <= 0:
        p.error("--timeout doit etre positif")
    CTX, NS, dry = a.context, a.namespace, a.dry_run
    report = Report()
    print(f"Event Organizer -> contexte {CTX}, namespace {NS}" + (" [SIMULATION]" if dry else ""))

    step(1, "Verifications prealables et lecture des manifestes")
    preflight()
    present = ns_state() == "present"
    print(f"  namespace {NS} : {'present' if present else 'absent'}")
    ns_items = load_items("namespace.yaml")
    if len(ns_items) != 1 or ns_items[0]["kind"] != "Namespace" \
            or ns_items[0]["metadata"].get("labels", {}).get(PSA_LABEL) != "restricted":
        raise DeployError(f"namespace.yaml doit decrire un seul Namespace avec {PSA_LABEL}=restricted")
    workloads = load_items("workloads.yaml")
    gw_items, h_routes, h_edge = gateway_items(load_items("gateway.yaml"))
    print(f"  empreintes SHA-256 : nginx.conf (Loic) {h_routes[:16]}... ; edge.conf {h_edge[:16]}...")
    sa_items = [i for i in workloads if i["kind"] == "ServiceAccount"]
    db = [i for i in workloads if (i["kind"], i["metadata"]["name"]) in DB_ITEMS]
    apps = [i for i in workloads if i not in sa_items and i not in db]
    if [i["metadata"]["name"] for i in sa_items] != [APP_SA] or len(db) != len(DB_ITEMS):
        raise DeployError("workloads.yaml ne contient plus le ServiceAccount ou les ressources PostgreSQL attendus")
    probes = check_probes([i for i in workloads + gw_items if i["kind"] == "Deployment"], report)
    netpols = load_items(NETPOL_FILE)
    cron = load_items(CRON_FILE)
    if [(i["kind"], i["metadata"]["name"]) for i in cron] != [("CronJob", CRON_NAME)]:
        raise DeployError(f"{CRON_FILE} doit contenir uniquement le CronJob {CRON_NAME}")
    templates = pod_templates(workloads + gw_items + cron)
    check_netpols(netpols, templates, report)
    for f, why in EXCLUDED:
        report.add(EXCLU, f"k8s/{f} non applique", why)

    step(2, "Namespace et politique Pod Security 'restricted'")
    apply_items(ns_items, dry=True)
    report.add(VERIFIE, f"Namespace {NS} (validation serveur)")
    if not dry:
        apply_items(ns_items, dry=False)
        wait_namespace_ready()
        present = True
    if present:
        ok, why = restricted_active(report)
        if not ok and not dry:
            raise DeployError(f"Pod Security 'restricted' non active sur {NS} apres application : {why}")
        if not ok:
            report.add(NON_VERIFIE, "Pod Security 'restricted'", f"{why} (namespace.yaml le corrigerait)")
    else:
        report.add(NON_VERIFIE, "Pod Security 'restricted' du namespace", f"{NS} n'existe pas : label et controle negatif impossibles")

    step(3, f"Compte de service {APP_SA}")
    sa_present = present and exists("serviceaccount", APP_SA) is not None
    if not dry:
        apply_items(sa_items, dry=False)
        sa_present = True
    elif present:
        apply_items(sa_items, dry=True)
        report.add(VERIFIE, f"ServiceAccount {APP_SA}", "existant" if sa_present else "serait cree")
    else:
        print("  valide a l'etape suivante dans le namespace de substitution")
    if not dry:  # isolation reseau en place avant le premier pod applicatif
        print("  Network Policies (refus total + flux explicites) :")
        apply_items(netpols, dry=False)

    step(4, "Validation serveur de toutes les ressources, avant toute creation")
    rest = netpols + db + apps + gw_items + cron
    if present:
        apply_items(rest, dry=True)
        report.add(VERIFIE, f"Schema et valeurs de {len(rest)} ressources", f"valides par le serveur dans {NS} (dont {len(netpols)} NetworkPolicy et le CronJob)")
        psa_check(templates, sa_present, report)
    else:
        validate_in_substitute(sa_items + rest, report)
        report.add(NON_VERIFIE, "Pods conformes a 'restricted'", f"{NS} et son label n'existent pas")
        report.add(NON_VERIFIE, f"Reference au ServiceAccount {APP_SA} par les pods", f"{APP_SA} n'existe pas")

    step(5, f"Secret {SECRET_NAME}")
    ensure_secret(dry, present, report)

    if dry:
        report.show()
        print("NOTE : une simulation ne verifie jamais le demarrage reel (images, volume, sondes).")
        if report.incomplete():
            print("\nSIMULATION PARTIELLE (code 2) : rien n'a ete cree. Voir les lignes PARTIEL / NON VERIFIE.")
            return 2
        print("\nSIMULATION COMPLETE REUSSIE (code 0) : rien n'a ete cree.")
        return 0

    step(6, "PostgreSQL (volume, base, service), puis attente de la readinessProbe")
    apply_items(db, dry=False)
    wait_ready(["postgres"], a.timeout)
    report.add(VERIFIE, "PostgreSQL pret (pg_isready en TCP)")

    step(7, "Microservices et frontend, puis attente des readinessProbe")
    apply_items(apps, dry=False)
    names = [i["metadata"]["name"] for i in apps if i["kind"] == "Deployment"]
    wait_ready(names, a.timeout)
    probed = [n for n in names if probes.get(n)]
    unprobed = [n for n in names if not probes.get(n)]
    if probed:
        report.add(VERIFIE, f"Prets : {', '.join(probed)}",
                   "readinessProbe reussie (" + ", ".join(f"{n} {probes[n]}" for n in probed) + ")")
    if unprobed:
        report.add(PARTIEL, f"Demarres : {', '.join(unprobed)}", "sans readinessProbe : pret = conteneur demarre")

    step(8, "Gateway nginx (configuration de Loic + filtre des routes internes)")
    apply_items(gw_items, dry=False)
    wait_ready(["gateway"], a.timeout)
    report.add(VERIFIE, "Gateway prete (sonde /healthz)")
    step(9, f"CronJob {CRON_NAME} (nettoyage quotidien des invitations)")
    apply_items(cron, dry=False)
    sched = cron[0]["spec"]
    report.add(VERIFIE, f"CronJob {CRON_NAME} applique", f"planification '{sched['schedule']}' ({sched.get('timeZone', 'UTC')})")
    report.add(NON_VERIFIE, f"Execution du nettoyage",
               f"kubectl --context {CTX} create job -n {NS} --from=cronjob/{CRON_NAME} {CRON_NAME}-manuel")
    report.add(NON_VERIFIE, "Acces depuis la machine",
               f"kubectl --context {CTX} port-forward -n {NS} svc/gateway 8080:80, puis http://localhost:8080")

    report.show()
    print("\nDEPLOIEMENT TERMINE (code 0)")
    print(kubectl(["get", "pods,svc", "-n", NS], check=False).stdout)
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(line_buffering=True)  # messages et erreurs dans l'ordre, meme rediriges
    try:
        sys.exit(main())
    except DeployError as e:
        print(f"\nECHEC : {e}\nDeploiement arrete (code 1).", file=sys.stderr)
        sys.exit(1)
    except KeyboardInterrupt:
        print("\nInterrompu (code 130).", file=sys.stderr)
        sys.exit(130)
