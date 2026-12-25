# ADR-001: Platform & Architecture Decisions for `openshift-ce-lab`

## Status
Accepted (Validated on IBM TechZone Red Hat OpenShift 4.19)

## Context
We built a small 3-tier microservices lab (`api1 → api2 → PostgreSQL`) with an automated ops agent (`calc-ops-agent`) to practice cloud-native deployment, security, autoscaling, CI/CD, and architectural trade-offs aligned with IBM Client Engineering workflows.

## Decisions & Trade-offs

### 1. Platform: OpenShift vs IBM Cloud Code Engine vs VM
| Option | Strengths | Limitations | When to choose |
| :--- | :--- | :--- | :--- |
| **Red Hat OpenShift** *(chosen)* | Enterprise Kubernetes with built-in Routes (TLS), non-root SCC, OVN NetworkPolicy, Prometheus/Observe, ImageStreams, Operators | Higher operational cost & learning curve | Regulated enterprises, multi-team platforms, stateful/hybrid workloads |
| **IBM Cloud Code Engine** | Serverless containers, scale-to-zero, minimal ops | Less low-level control (e.g. custom NetworkPolicy, DB Operators) | Stateless APIs, spiky workloads, small teams |
| **Standalone Linux VM** | Full OS control, simple mental model | Manual scaling, patching, HA, and zero-trust networking | Legacy apps, self-hosted CI runners, simple prototypes |

### 2. Data Layer: Single PostgreSQL + Ceph RBD PVC vs HA Operator
- **Chosen for lab:** Single `postgres` Deployment with `1Gi` `ReadWriteOnce` PVC and `strategy: Recreate`.
- **Measured behavior:** Deleting the `postgres` Pod preserved all records across every rollout (`record_id 1 → 14`).
- **Known limitation (SPOF):** Brief write/read downtime occurs while Postgres recreates (`0/1 → 1/1`).
- **Production upgrade:** Use a PostgreSQL Operator (e.g. CloudNativePG / Crunchy) with Primary + Standby replicas, automated backups, and connection pooling (PgBouncer).

### 3. Build & Delivery: GitHub Actions + GHCR vs OpenShift BuildConfig
- **Measured build time:** On-cluster `BuildConfig` took **~6m 12s** vs GitHub Actions **~1m 05s** per image (~6× faster).
- **Security benefit:** Moving `git clone` and `pip install` to CI allowed strict **Egress `NetworkPolicy`** (`default-deny-egress`) on runtime pods.
- **Pull-based alternative:** Push-based CD (`oc set image` with `github-deployer` SA) works here because the API endpoint is reachable; behind strict corporate firewalls, use **Pull-based GitOps (OpenShift GitOps / Argo CD)**.

### 4. Scaling & Bottleneck Analysis (What breaks first at 10× load?)
1. **CPU Cold-Start (`api2`):** Observed **~40s** lag while HPA scaled `1 → 5` pods (`p50` improved from **~1,794ms → ~293ms**). Mitigation: `minReplicas >= 2` or KEDA custom metrics.
2. **DB Connections:** Without pooling, `psycopg2.connect()` per request risks exhausting `max_connections=100`. Mitigated with `ThreadedConnectionPool(1..5)` → worst case `5 pods × 5 = 25` connections (75 reserved headroom). At 10× scale (e.g. 25 pods × 5 = 125), deploy **PgBouncer**.
3. **Sync HTTP Coupling:** `api1` waits synchronously on `api2` and DB. At high scale, move heavy computation to an async queue (Kafka / MQ).