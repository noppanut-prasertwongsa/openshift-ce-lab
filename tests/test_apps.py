import importlib.util
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load_flask_app(service_name: str):
  os.environ["INTERNAL_API_KEY"] = "ci-test-key"
  app_path = ROOT / "apps" / service_name / "app.py"
  spec = importlib.util.spec_from_file_location(f"{service_name}_app", app_path)
  module = importlib.util.module_from_spec(spec)
  spec.loader.exec_module(module)
  return module.app


api1_app = load_flask_app("api1")
api2_app = load_flask_app("api2")


def test_api1_health():
  client = api1_app.test_client()
  resp = client.get("/health")
  assert resp.status_code == 200
  assert resp.get_json()["service"] == "api1"


def test_api1_rejects_bad_query():
  client = api1_app.test_client()
  resp = client.get("/add-numbers?a=not_a_number&b=2")
  assert resp.status_code == 400


def test_api2_health():
  client = api2_app.test_client()
  resp = client.get("/health")
  assert resp.status_code == 200
  assert resp.get_json()["service"] == "api2"


def test_api2_requires_api_key():
  client = api2_app.test_client()
  resp_no_key = client.get("/hello")
  assert resp_no_key.status_code == 401

  resp_ok = client.get("/hello", headers={"X-API-Key": "ci-test-key"})
  assert resp_ok.status_code == 200
  assert resp_ok.get_json()["message"] == "Hello from API2!"

def test_api1_ui():
  client = api1_app.test_client()
  resp = client.get("/ui")
  assert resp.status_code == 200
  assert b"OpenShift CE Lab" in resp.data