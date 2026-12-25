# Project Log — openshift-ce-lab

## ClickOps Baseline (OpenShift Web Console)
- **Quota & InitContainer lesson:** `api2` effective `limits.memory` was `256Mi` (not `128Mi`) because `initContainer` had `limits.memory: 256Mi` → total `1408Mi`.
- **Storage & Self-Healing:** Deleting the `postgres` Pod (`0/1 → 1/1`) preserved all rows on `postgres-pvc` (`ocs-storagecluster-ceph-rbd`, RWO + `Recreate`).
- **Zero-Trust NetworkPolicy:** Verified from `api1` Terminal → `api2:5002` returned `API2 OK`, `postgres:5432` returned `TimeoutError`.
- **HPA & Load Test (6 workers, 90s, `burn=300000`):**
  - `857 OK / 0 Errors` | Overall `9.48 RPS` (`p50=416.8ms`, `p95=1895.9ms`, `max=2704.7ms`)
  - Cold-start (`0–30s`, 1 pod): `p50 ≈ 1,794ms`, `~3.2 RPS`
  - Scaled (`50–90s`, 4–5 pods): `p50 ≈ 293–424ms`, `~14.7 RPS` (~6× faster!)
- **Automation (`calc-ops-agent` CronJob):** Verified `[HEALTHY]` report (`862 rows`, `canary_e2e_ms=187.87ms`, all 5 `api2` pods sampled).
- **BuildConfig Lesson (`ce-build-lab`):** `Connection refused` vs `TimeoutError` → Flask listens on container port `5000`, so `Service` uses `port: 5001/5002` → `targetPort: 5000`.

## Level 1 — CLI + IaC (VS Code + `oc` + Git)
- Moved all manifests into `k8s/` without hardcoded namespaces.
- Kept secrets out of Git (`secrets/secret.example.yaml` + `.gitignore`).
- Verification: deploy fresh namespace using `oc create secret` + `oc apply -f k8s/`.