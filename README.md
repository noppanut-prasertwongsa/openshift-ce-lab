# openshift-ce-lab

Hands-on Red Hat OpenShift & Kubernetes microservices lab built in an **IBM Client Engineering** style: starting from ClickOps exploration (`api1 → api2`) and evolving step-by-step into IaC, container images, CI/CD, image scanning, connection pooling, RBAC, zero-trust networking, an air-gapped Web UI, and webhook alerting.

## Architecture

```mermaid
flowchart LR
    User([User / Browser]) -->|HTTPS Edge TLS| Route[OpenShift Route]
    Route --> API1[api1 :5000<br/>Web UI /ui + Flask + gunicorn]
    Agent([Ops Agent / CronJob<br/>role=client]) -->|Service :5001| API1
    Agent -->|POST + X-Webhook-Token| Sink[alert-sink :5000<br/>Service :8080]
    API1 -->|Service :5002 + X-API-Key| API2[api2 :5000<br/>HPA 1..5, DB Pool 1..5]
    API2 -->|TCP :5432| PG[(PostgreSQL 15<br/>Ceph RBD PVC 1Gi)]

    subgraph Security & Platform
        NP[NetworkPolicy<br/>Ingress + Egress Deny-by-Default]
        RBAC[RBAC Least Privilege<br/>automountToken=false]
        Quota[ResourceQuota & LimitRange]
    end

    GHA[GitHub Actions CI/CD<br/>ruff · pytest · pip-audit · Trivy · GHCR] -->|oc set image<br/>github-deployer SA| API1
    GHA --> API2
```

## Load Test Comparison (6 workers, 90s, `burn=300000`)
| Metric | Before (`ce-lab`: `ConfigMap` + `initContainer` + no DB Pool) | After (`ce-lab-iac`: `Dockerfile` + `gunicorn` + DB Pool + Zero-Trust) | Change |
| :--- | :---: | :---: | :---: |
| **OK / Errors** | `857 OK / 0 err` | **`1,086 OK / 0 err`** | **`+26.7%`** |
| **Overall RPS** | `9.48 RPS` | **`12.03 RPS`** | **`+26.9%`** |
| **Scaled RPS (`60–90s`, 5 pods)** | `14.50 RPS` | **`19.83 RPS`** | **`+36.8%`** |
| **Cold-start `p50` (1 pod)** | `~1,794 ms` | **`~1,000 ms`** | **`~44%` faster** |
| **Scaled `p50` (5 pods)** | `~358–424 ms` | **`~149–294 ms`** | **`~2×` faster** |
| **Overall `p50` / `p95` / `max`** | `416.8 / 1,895.9 / 2,704.7 ms` | **`338.4 / 1,305.6 / 1,779.7 ms`** | **`p95 -31.1%`** |
| **`limits.memory` (3 pods)** | `896Mi` (Level 1) | **`768Mi`** (Level 2+) | **`-128Mi / api2 pod`** |

## Key Evidence
- **CI/CD + Supply-Chain Security:** 3-stage GitHub Actions pipeline (`ruff` + `pytest` + `pip-audit` → matrix Docker build + `ghcr.io` + `Trivy v0.36.0` → auto-deploy via immutable commit SHA). Full pipeline `~2m 11s` vs `~6m 12s` on-cluster `BuildConfig`.
- **Data Persistence:** Survived `postgres` Pod deletion and 5 app rollouts (`record_id 1 → 1,101` on Ceph RBD PVC).
- **DB Pooling:** Reused `idle` connection verified in `pg_stat_activity` (`max_connections=100`, worst case `5 pods × 5 = 25`).
- **Zero-Trust Security:** Ingress/Egress `NetworkPolicy` (`api1 → postgres:5432` blocked, `example.com` blocked, `role: client → alert-sink:5000` scoped), `ops-reader` RBAC (`secrets` denied), `automountServiceAccountToken: false`.
- **Air-gapped Web UI (`/ui`):** Zero external CDN, XSS-safe DOM updates (`textContent`), verified end-to-end (`#1101: 15 + 27 = 42`, `2.22 ms`).
- **Webhook Alerting:** Ops report delivered via `POST` JSON + `X-Webhook-Token` from Secret (`{"received":true}`, `total_rows: 1101`).

## Repository Structure
- `apps/api1/` — Flask + gunicorn API Gateway & air-gapped Web UI (`templates/index.html`)
- `apps/api2/` — Flask + gunicorn compute service with `ThreadedConnectionPool(1..5)`
- `k8s/` — Namespace-agnostic OpenShift/K8s manifests (Quota, ConfigMap, Postgres PVC, Deployments, NetworkPolicies, HPA, CronJob, RBAC, Webhook Sink)
- `secrets/secret.example.yaml` — Placeholder template only (real secrets are never committed)
- `tests/` — `pytest` unit tests + in-cluster load test `Job`
- `.github/workflows/ci.yml` — Lint, test, CVE scan, GHCR build, Trivy scan, OpenShift CD (`paths:` filtered)
- `docs/ADR-001-platform-architecture.md` — Platform trade-offs & 10× load bottleneck analysis
- `PROJECT_LOG.md` — Detailed milestone log

## Quick Start (Fresh OpenShift Namespace)
```bash
oc new-project ce-lab-iac

# Create runtime secrets outside Git
oc create secret generic app-secret \
  --from-literal=INTERNAL_API_KEY="<change-me>" -n ce-lab-iac
oc create secret generic postgres-secret \
  --from-literal=POSTGRESQL_USER="ceuser" \
  --from-literal=POSTGRESQL_PASSWORD="<change-me>" \
  --from-literal=POSTGRESQL_DATABASE="cedb" -n ce-lab-iac
oc create secret generic webhook-secret \
  --from-literal=WEBHOOK_URL="http://alert-sink:8080/webhook" \
  --from-literal=WEBHOOK_TOKEN="<change-me>" -n ce-lab-iac

# Optional: move k8s/03b-build.yaml out of k8s/ if deploying solely from GHCR
oc apply -n ce-lab-iac -f k8s/
oc get pods -n ce-lab-iac -w

# Open Web UI
echo "https://$(oc get route api1 -n ce-lab-iac -o jsonpath='{.spec.host}')/ui"
```

## Roles & Ownership (Client Engineering Lens)
- **Backend / Fullstack Dev:** Flask/gunicorn APIs, XSS-safe Web UI, specific exception handling, lazy `ThreadedConnectionPool`, unit tests
- **DBA / Data Eng:** `max_connections` sizing (`maxReplicas × maxconn`), PVC/HA DB strategy, `pg_stat_activity`
- **Security / InfoSec:** Least-privilege RBAC (`ops-reader`, no `secrets`), disabled SA token automount, Ingress/Egress `NetworkPolicy`, `pip-audit` + `Trivy`
- **Platform / SRE:** Quotas, Probes, HPA tuning, CI/CD (`github-deployer` SA), immutable SHA deploys, observability, webhook alerting
- **Client Engineer (CE):** Connects app, data, security, and platform trade-offs to business requirements (see `docs/ADR-001-platform-architecture.md`)