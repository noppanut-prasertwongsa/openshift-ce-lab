import os
import socket

import requests
from flask import Flask, jsonify, render_template, request

TEMPLATE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "templates")
app = Flask(__name__, template_folder=TEMPLATE_DIR)

API2_URL = os.environ.get("API2_URL", "http://api2:5002").rstrip("/")
API_KEY = os.environ.get("INTERNAL_API_KEY", "")
ENV_NAME = os.environ.get("ENV_NAME", "local")
POD_NAME = socket.gethostname()


def call_api2(path, method="GET", payload=None):
  url = f"{API2_URL}{path}"
  headers = {"X-API-Key": API_KEY}
  if method == "POST":
    resp = requests.post(url, json=payload, headers=headers, timeout=10)
  else:
    resp = requests.get(url, headers=headers, timeout=10)
  return resp.status_code, resp.json()


@app.get("/health")
def health():
  return jsonify({"status": "ok", "service": "api1", "pod": POD_NAME})


@app.get("/ui")
def ui():
  return render_template("index.html")


@app.get("/")
def index():
  return jsonify({
      "version": "v5-ui",
      "service": "api1",
      "env": ENV_NAME,
      "pod": POD_NAME,
      "api2_url": API2_URL,
      "endpoints": [
          "/ui",
          "/health",
          "/call-api2",
          "/add-numbers?a=5&b=7",
          "/add-numbers (POST JSON: {a, b, burn?})",
          "/history?limit=10",
      ],
  })


@app.get("/call-api2")
def hello_api2():
  try:
    status, data = call_api2("/hello")
    return jsonify({"api1_pod": POD_NAME, "api2_response": data}), status
  except (requests.RequestException, ValueError) as err:
    return jsonify({"error": "cannot reach api2", "detail": str(err)}), 502


@app.get("/history")
def history():
  limit = request.args.get("limit", "10")
  try:
    status, data = call_api2(f"/history?limit={limit}")
    return jsonify({"api1_pod": POD_NAME, "history": data}), status
  except (requests.RequestException, ValueError) as err:
    return jsonify({"error": "cannot reach api2", "detail": str(err)}), 502


@app.route("/add-numbers", methods=["GET", "POST"])
def add_numbers():
  if request.method == "POST":
    payload = request.get_json(silent=True) or {}
  else:
    try:
      payload = {
          "a": float(request.args.get("a", "0")),
          "b": float(request.args.get("b", "0")),
          "burn": int(request.args.get("burn", "0")),
      }
    except ValueError as err:
      return jsonify({"error": f"invalid query param: {err}"}), 400
  try:
    status, data = call_api2("/calculate", method="POST", payload=payload)
    return jsonify({"api1_pod": POD_NAME, "calculation": data}), status
  except (requests.RequestException, ValueError) as err:
    return jsonify({"error": "cannot reach api2", "detail": str(err)}), 502


if __name__ == "__main__":
  port = int(os.environ.get("PORT", "5000"))
  app.run(host="0.0.0.0", port=port)