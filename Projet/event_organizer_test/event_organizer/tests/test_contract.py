from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def test_services_present():
 for service in ('users','events','registrations','stats'):
  assert (ROOT/'services'/service/'app'/'main.py').is_file()
def test_kubernetes_manifests():
 for name in ('namespace.yaml','workloads.yaml','ingress.yaml','network-policy.yaml'):
  assert (ROOT/'k8s'/name).is_file()
