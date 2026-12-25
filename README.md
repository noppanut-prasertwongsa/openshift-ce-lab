# openshift-ce-lab

Hands-on Red Hat OpenShift & Kubernetes microservices lab built in an **IBM Client Engineering** style: starting from simple ClickOps exploration (`api1 → api2`) and evolving step-by-step into IaC, container images, CI/CD, connection pooling, RBAC, and zero-trust networking.

## Architecture

```mermaid
flowchart LR
    User([User / Browser]) -->|HTTPS Edge TLS| Route[OpenShift Route]
    Route --> API1[api1 :5000<br/>Flask + gunicorn]
    Agent([calc-ops-agent CronJob<br/>role=client]) -->|Service :5001| API1
    API1 -->|Service :5002 + X-API-Key| API2[api2 :5000<br/>HPA 1..5, DB Pool 1..5]
    API2 -->|TCP :5432| PG[(PostgreSQL 15<br/>Ceph RBD PVC 1Gi)]

    subgraph Security & Platform
        NP[NetworkPolicy<br/>Ingress + Egress Deny-by-Default]
        RBAC[RBAC Least Privilege<br/>automountToken=false]
        Quota[ResourceQuota & LimitRange]
    end

    GHA[GitHub Actions CI/CD<br/>ruff · pytest · pip-audit · GHCR] -->|oc set image<br/>github-deployer SA| API1
    GHA --> API2
```

## Key Results & Evidence
| Area | What Was Tested | Measured Outcome |
| :--- | :--- | :--- |
| **Resource Efficiency** | Removed `initContainer` by baking deps into `Dockerfile` | `limits.memory` dropped **`896Mi → 768Mi`** (`-128Mi` per `api2` pod) |
| **Autoscaling (HPA)** | 6 workers, 90s load test (`burn=300000`), `1 → 5` pods | **`857 OK / 0 err`**; `p50` dropped **`~1,794ms → ~293ms`** (~6× faster) |
| **Data Persistence** | Deleted `postgres` Pod & rolled out 5 versions of `api2` | All rows preserved on Ceph PVC (`record_id 1 → 14`) |
| **CI/CD Speed** | GitHub Actions (`GHCR`) vs on-cluster `BuildConfig` | Build **`~1m 05s`** vs **`~6m 12s`**; full pipeline **`2m 11s`** |
| **DB Pooling** | `ThreadedConnectionPool(1..5)` vs per-request connect | Reused **`idle`** connection verified in `pg_stat_activity` (`max_connections=100`) |
| **Zero-Trust Security** | Ingress/Egress `NetworkPolicy` + `RBAC` | `api1 → postgres:5432` (`TimeoutError`), `example.com` (`Network unreachable`), `ops-reader → secrets` (`no`), token automount `false` |

## Repository Structure
- `apps/api1/`, `apps/api2/` — Flask + gunicorn microservices with `Dockerfile` (`PORT=5000`, non-root UBI9)
- `k8s/` — Namespace-agnostic OpenShift/K8s manifests (Quota, ConfigMap, Postgres PVC, Deployments, NetworkPolicies, HPA, CronJob, RBAC)
- `secrets/secret.example.yaml` — Placeholder template only (real secrets are never committed)
- `tests/` — `pytest` unit tests + in-cluster load test `Job`
- `.github/workflows/ci.yml` — Lint (`ruff`), test (`pytest`), CVE scan (`pip-audit`), build/push (`ghcr.io`), deploy (`oc set image`)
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

# Deploy full stack
oc apply -n ce-lab-iac -f k8s/
oc get pods -n ce-lab-iac -w

# Run automated canary check
oc create job --from=cronjob/calc-ops-agent ops-check-1 -n ce-lab-iac
oc logs -f job/ops-check-1 -n ce-lab-iac
```

## Roles & Ownership (Client Engineering Lens)
- **Backend Dev:** Flask/gunicorn APIs, specific exception handling, lazy `ThreadedConnectionPool`, unit tests
- **DBA / Data Eng:** `max_connections` sizing (`maxReplicas × maxconn`), PVC/HA DB strategy, `pg_stat_activity`
- **Security / InfoSec:** Least-privilege RBAC (`ops-reader`, no `secrets`), disabled SA token automount, Ingress/Egress `NetworkPolicy`, CVE scanning (`pip-audit`)
- **Platform / SRE:** Quotas, Probes, HPA tuning, CI/CD (`github-deployer` SA), immutable SHA deploys, observability
- **Client Engineer (CE):** Connects app, data, security, and platform trade-offs to business requirements (see `docs/ADR-001-platform-architecture.md`)
