# Project Log — openshift-ce-lab

## Phase 1–6 (ClickOps Baseline — Project `ce-lab`)
- **Quota & `initContainer` lesson:** `api2` effective `limits.memory` was `256Mi` (not `128Mi`) because `initContainer` requested `limits.memory: 256Mi` → total `1408Mi` (with 3 `api2` pods).
- **Storage & Self-Healing:** Deleting `postgres` Pod (`0/1 → 1/1`) preserved all rows on `postgres-pvc` (`ocs-storagecluster-ceph-rbd`, RWO + `Recreate`).
- **Ingress `NetworkPolicy`:** Verified from `api1` → `api2:5002` (`API2 OK`), `postgres:5432` (`TimeoutError`).
- **HPA (1→5) & Load Test (6 workers, 90s, `burn=300000`):**
  - `857 OK / 0 Errors` | Overall `9.48 RPS` (`p50=416.8ms`, `p95=1895.9ms`, `max=2704.7ms`)
  - Cold-start (`0–30s`, 1 pod): `recent_p50 ≈ 1794–1796ms`, `~3.2 RPS`
  - Scaled (`50–90s`, 4–5 pods): `recent_p50 ≈ 293–424ms`, `~14.7 RPS` (~6× faster), `recent_p95 ≈ 726–747ms`
  - Pod hits: `v52ss` 286 (33.4%), `h5k78` 160 (18.7%), `7nznr` 149 (17.4%), `z4sjc` 142 (16.6%), `bdlm6` 120 (14.0%)
- **Automation (`calc-ops-agent` CronJob):** `[HEALTHY]`, `history_total_rows=862`, `canary_e2e_ms=187.87ms`.
- **`ce-build-lab` (`port` vs `targetPort`):** `Connection refused` fixed by mapping `Service port 5001/5002 → targetPort 5000`.

## Level 1 — CLI + IaC (Project `ce-lab-iac`)
- Deployed 19 resources in one command (`oc apply -n ce-lab-iac -f k8s/`) with secrets kept out of Git.
- Baseline quota (3 pods): `limits.memory = 896Mi`.
- `ops-check-1`: `[HEALTHY]`, `canary_e2e_ms=206.22ms`, `record_id=1`.

## Level 2 — Container Images (`apps/` + `Dockerfile` + `gunicorn`)
- Replaced `ConfigMap` code & `initContainer` with Red Hat UBI9 Python images + `gunicorn` on port `5000`.
- BuildConfig duration: `~6m 12s` (`api2-1`), `~6m 10s` (`api1-1`).
- **`limits.memory` dropped `896Mi → 768Mi`** (`-128Mi` per `api2` pod, `-640Mi` at 5 pods).
- `ops-check-2`: `[HEALTHY]`, `canary_e2e_ms=167.24ms`, `record_id=2` (row 1 persisted across upgrade).

## Level 3A — GitHub Actions CI
- Pipeline: `ruff` → `pytest` → `pip-audit` → matrix Docker build & push to `ghcr.io`.
- First run failed cleanly on `ruff` (`BLE001` blind `Exception` catches, 5 errors) → refactored to `requests.RequestException` & `psycopg2.Error`.
- Second run: green in `1m 58s` (~6× faster image build than on-cluster).

## Level 3B — GitHub Actions CD
- Created least-privilege `ServiceAccount: github-deployer` (`edit` role scoped to `ce-lab-iac`) + stored `OPENSHIFT_SERVER` & `OPENSHIFT_TOKEN` in GitHub Secrets.
- 4 green jobs in `2m 11s`; immutable commit SHA tag (`121fd232...`) deployed; verified `version: "v3-cd"` and `record_id=3`.

## Level 4A — DB Connection Pool
- Replaced per-request `psycopg2.connect()` with lazy `ThreadedConnectionPool(1..5)` + safe `rollback()` on error.
- 10 sequential requests succeeded (`elapsed_ms: 0.1–0.22ms`, `record_id 4–13`).
- Verified pooled connection in `pg_stat_activity`: `10.128.2.175 | idle | COMMIT`; `max_connections = 100`.

## Level 4B — RBAC Least Privilege
- Created `ServiceAccount: ops-reader` bound to namespace `Role` (`pods`, `pods/log` read-only).
- Verified with `oc auth can-i`: `get pods` (`yes`), `get pods/log` (`yes`), `get secrets` (`no`), `delete pods` (`no`), cross-namespace `ce-lab` (`no`).
- Set `automountServiceAccountToken: false` on `api1`, `api2`, `postgres`; verified token path missing in `api1`.

## Level 4C — Zero-Trust Egress `NetworkPolicy`
- Added `default-deny-egress` + explicit egress rules (`openshift-dns:5353`, `role: client → api1:5000`, `api1 → api2:5000`, `api2 → postgres:5432`, `postgres` zero egress).
- Verified `ops-check-4c`: `[HEALTHY]`, `history_total_rows=14` (5 distinct `api2` pods preserved in DB history).
- Verified from `api1`: `api2:5002` (`API2 OK`), `https://example.com` (`[Errno 101] Network is unreachable`).

## Level 5 — Web UI, Trivy Scan, Benchmark Comparison & Webhook Alert
- **Trivy Image Scan (`d22b275`):** Added `aquasecurity/trivy-action@v0.36.0` (pinned clean tag, `CRITICAL,HIGH`, `ignore-unfixed: true`, report mode `exit-code: '0'`).
- **Load Test Before vs After (6 workers, 90s, `burn=300000`):**
  - `ce-lab` (ConfigMap + `initContainer` + no DB pool): `857 OK / 0 err`, `9.48 RPS` overall (`14.50 RPS` at `60–90s`), cold `p50 ≈ 1,794ms`, scaled `p50 ≈ 358–424ms`, overall `p50=416.8ms`, `p95=1,895.9ms`, `max=2,704.7ms`.
  - `ce-lab-iac` (`Dockerfile` + `gunicorn` + `ThreadedConnectionPool` + Zero-Trust): **`1,086 OK / 0 err`** (`+26.7%`), **`12.03 RPS`** overall (**`19.83 RPS`** at `60–90s`, `+36.8%`), cold `p50 ≈ 1,000ms` (`~44%` faster), scaled `p50 ≈ 149–294ms`, overall `p50=338.4ms`, `p95=1,305.6ms` (`-31.1%`), `max=1,779.7ms` (`-34.2%`).
  - New `api2` pod boot (`Pending → 1/1 Ready`): **`13–15s`**.
  - Pod hits: `pfpjm` 437 (40.2%), `g52bk` 182 (16.8%), `wf257` 159 (14.6%), `9sr6h` 157 (14.5%), `df6nr` 151 (13.9%).
- **Air-gapped Web UI (`/ui`, `v5-ui`):** Added `apps/api1/templates/index.html` (no external CDN, XSS-safe `textContent`) + `test_api1_ui` in `pytest`. Verified live with `1,100` existing rows and created `#1101: 15 + 27 = 42` (`2.22 ms`, `saved=true`).
- **Webhook Alert Pattern (`k8s/11-webhook-demo.yaml`):** Added `alert-sink` (`Service :8080 → :5000`, `automountServiceAccountToken: false`), `webhook-secret` (outside Git), and scoped `NetworkPolicy` (`role: client → alert-sink:5000` only; `api1/api2/postgres` remain blocked from external egress). Verified `{"received":true}` and `[WEBHOOK RECEIVED] {"status": "HEALTHY", "total_rows": 1101, ...}`.

## Next Cluster Restore Notes
- Move `k8s/03b-build.yaml` out of `k8s/` before applying (builds now run in GitHub Actions → `ghcr.io`).
- Create `app-secret`, `postgres-secret`, and `webhook-secret` before `oc apply -n ce-lab-iac -f k8s/`.
- Update `OPENSHIFT_SERVER` & `OPENSHIFT_TOKEN` GitHub Secrets with a new `github-deployer` SA token.

## Bonus Chaos & Enterprise Ops (Post-Expiry Sandbox)
- **Rollback & DNS Debugging:** Set `API2_URL=http://wrong-host:9999` → verified `502 NameResolutionError` → recovered in 1 command via `oc rollout undo deploy/api1` (`revisionHistoryLimit: 10`).
- **OOMKilled (`Exit Code: 137`):** Triggered via `20Mi` limit allocating `60MB`; observed CRI-O reporting `Reason: Error` with `Exit Code: 137` (same-second kill — always check exit code, not just status text).
- **Kustomize & Server Dry-Run:** Replaced deprecated `commonLabels` (caught immutable `spec.selector` by `oc diff -k`, missed by `--dry-run=client`) with `labels` (`includeSelectors: false`, `includeTemplates: false`); verified all 28 resources via `oc apply -k k8s/ --dry-run=server`.
- **CloudNativePG HA Operator (`ha-db-test`):** Deployed `instances: 2` (`ha-pg-1` on `worker-3`, `ha-pg-2` on `worker-1`, separate Ceph RBD PVCs). Verified streaming replication (`pg_is_in_recovery()` = `t/f`), deleted primary `ha-pg-1` → `ha-pg-2` promoted + `ha-pg-rw` switched IP (`10.128.2.222 → 10.131.0.203`) → `ha-pg-1` rejoined as replica in `15s` with both rows preserved (`id: 1 → 34` due to WAL sequence batch caching).
- **Capacity & StatefulSet Troubleshooting:** Diagnosed `FailedScheduling: Insufficient cpu` while real usage (`oc adm top nodes`) was only `17–26%` (over-requested `requests.cpu`). Fixed via right-sizing `ArgoCD` CR (`250m → 50m`) + deleting stuck `Pending` `StatefulSet` pod `openshift-gitops-application-controller-0` (`13s` to Ready).
- **OpenShift GitOps (Argo CD, `ce-lab-gitops`):** Pull-based sync from GitHub `main` (`k8s/kustomization.yaml`) with 3 secrets created outside Git. Proved `selfHeal: true` (`service/api1` recreated automatically). Fixed `forbidden` on `ResourceQuota`/`LimitRange` with least-privilege `Role`/`RoleBinding` (`argocd-quota-manager`) → **28/28 `Synced + Healthy`** (`f5c7628`). Verified auto-sync of `ENV_NAME: ce-lab-gitops` (`e7c32e3`) and demonstrated the `ConfigMap → env` pod-restart gotcha.