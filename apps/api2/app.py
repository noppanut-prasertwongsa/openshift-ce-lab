import os
import socket
import threading
import time

import psycopg2
from flask import Flask, jsonify, request

app = Flask(__name__)

API_KEY = os.environ.get("INTERNAL_API_KEY", "")
ENV_NAME = os.environ.get("ENV_NAME", "local")
POD_NAME = socket.gethostname()

DB_HOST = os.environ.get("DB_HOST", "postgres")
DB_PORT = int(os.environ.get("DB_PORT", "5432"))
DB_NAME = os.environ.get("DB_NAME", "cedb")
DB_USER = os.environ.get("DB_USER", "ceuser")
DB_PASS = os.environ.get("DB_PASS", "")

_table_lock = threading.Lock()
_table_ready = False


def get_conn():
  return psycopg2.connect(
      host=DB_HOST,
      port=DB_PORT,
      dbname=DB_NAME,
      user=DB_USER,
      password=DB_PASS,
      connect_timeout=3,
  )


def ensure_table(conn):
  global _table_ready
  if _table_ready:
    return
  with _table_lock:
    if _table_ready:
      return
    with conn.cursor() as cur:
      cur.execute("""
        CREATE TABLE IF NOT EXISTS calc_history (
          id SERIAL PRIMARY KEY,
          a DOUBLE PRECISION NOT NULL,
          b DOUBLE PRECISION NOT NULL,
          result DOUBLE PRECISION NOT NULL,
          burn INTEGER NOT NULL DEFAULT 0,
          elapsed_ms DOUBLE PRECISION NOT NULL,
          api2_pod TEXT NOT NULL,
          created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        )
      """)
    conn.commit()
    _table_ready = True


def is_authorized():
  return bool(API_KEY) and request.headers.get("X-API-Key") == API_KEY


@app.get("/health")
def health():
  return jsonify({"status": "ok", "service": "api2", "pod": POD_NAME})


@app.get("/")
def index():
  return jsonify({
      "service": "api2",
      "env": ENV_NAME,
      "pod": POD_NAME,
      "db_host": f"{DB_HOST}:{DB_PORT}/{DB_NAME}",
      "endpoints": ["/health", "/hello", "/calculate (POST)", "/history?limit=10"],
  })


@app.get("/hello")
def hello():
  if not is_authorized():
    return jsonify({"error": "unauthorized", "pod": POD_NAME}), 401
  return jsonify({"message": "Hello from API2!", "pod": POD_NAME})


@app.get("/history")
def history():
  if not is_authorized():
    return jsonify({"error": "unauthorized", "pod": POD_NAME}), 401
  try:
    limit = max(1, min(int(request.args.get("limit", "10")), 100))
  except ValueError:
    return jsonify({"error": "limit must be an integer"}), 400
  conn = None
  try:
    conn = get_conn()
    ensure_table(conn)
    with conn.cursor() as cur:
      cur.execute("SELECT COUNT(*) FROM calc_history")
      total = cur.fetchone()[0]
      cur.execute(
          """
          SELECT id, a, b, result, burn, elapsed_ms, api2_pod, created_at
          FROM calc_history
          ORDER BY id DESC
          LIMIT %s
          """,
          (limit,),
      )
      rows = cur.fetchall()
    items = [
        {
            "id": r[0],
            "a": r[1],
            "b": r[2],
            "result": r[3],
            "burn": r[4],
            "elapsed_ms": r[5],
            "api2_pod": r[6],
            "created_at": r[7].isoformat(),
        }
        for r in rows
    ]
    return jsonify({
        "api2_pod": POD_NAME,
        "total_rows": total,
        "showing": len(items),
        "items": items,
    })
  except psycopg2.Error as err:
    return jsonify({"error": "database error", "detail": str(err)}), 503
  finally:
    if conn is not None:
      conn.close()


@app.post("/calculate")
def calculate():
  if not is_authorized():
    return jsonify({"error": "unauthorized", "pod": POD_NAME}), 401
  start = time.perf_counter()
  data = request.get_json(silent=True) or {}
  try:
    a = float(data.get("a", 0))
    b = float(data.get("b", 0))
    burn = max(0, min(int(data.get("burn", 0)), 5000000))
  except (ValueError, TypeError) as err:
    return jsonify({"error": f"invalid input: {err}"}), 400

  if burn > 0:
    _ = sum(i * i for i in range(burn))

  result = a + b
  elapsed_ms = round((time.perf_counter() - start) * 1000, 2)

  record_id = None
  saved = False
  db_error = None
  conn = None
  try:
    conn = get_conn()
    ensure_table(conn)
    with conn.cursor() as cur:
      cur.execute(
          """
          INSERT INTO calc_history (a, b, result, burn, elapsed_ms, api2_pod)
          VALUES (%s, %s, %s, %s, %s, %s)
          RETURNING id
          """,
          (a, b, result, burn, elapsed_ms, POD_NAME),
      )
      record_id = cur.fetchone()[0]
    conn.commit()
    saved = True
  except psycopg2.Error as err:
    db_error = str(err)
  finally:
    if conn is not None:
      conn.close()

  resp = {
      "record_id": record_id,
      "a": a,
      "b": b,
      "result": result,
      "burn": burn,
      "elapsed_ms": elapsed_ms,
      "api2_pod": POD_NAME,
      "saved_to_db": saved,
  }
  if db_error:
    resp["db_error"] = db_error
  return jsonify(resp)


if __name__ == "__main__":
  port = int(os.environ.get("PORT", "5000"))
  app.run(host="0.0.0.0", port=port)