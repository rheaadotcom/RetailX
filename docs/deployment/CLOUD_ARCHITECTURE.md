# Phase 13.2 • RetailX dashboard architecture

The original Vite, FastAPI and Oracle path remains available on a development machine. A production browser can instead call a regional API Gateway HTTP API. The Lambda reader uses an existing private S3 bucket in ap-south-1. It needs neither a route to the warehouse nor any Oracle libraries, JDBC driver, ETL process, Athena query or laptop at request time.

```text
Local or scheduled publisher with Oracle access
  Oracle Gold facts + analytic views (one read-only transaction)
      -> explicit aggregate columns -> reconcile -> private S3 version
      -> verify uploaded bytes -> conditional replacement of latest.json

Static React site -> GET /api/... -> HTTP API -> Lambda -> S3 latest.json
                                                    -> immutable JSON version

Existing ETL -> private gold/* Parquet -> Athena retailx_analytics
Existing run reports -> allowlisted Vite build counters -> static site
```

## Data flow and trust

The publish command in [AWS_DEPLOYMENT.md](AWS_DEPLOYMENT.md) is the last step after successful ETL and analytics. The pre-existing export produces seven curated datasets and a legacy analytics object. That object has ten products and lacks warehouse status. The curated files intentionally omit the customer join keys needed to reconstruct RFM. Phase 13.2 therefore computes the complete approved aggregates from Oracle at publication, without adding customer keys to S3. It never rewrites the Gold files or consumes an unverified legacy fallback.

The package includes only the reader and contract. The publisher checks each dataset against the fixed field list, types, size, fact counts, duplicate IDs, totals and rollups. Publication normally follows the same reporting period for all measures. RFM revenue excludes unassigned customers. Growth is nullable. Source dates and publication times have different meanings.

| GET path under /api | Result |
| --- | --- |
| health | Storage availability, UTC check time, version, UTC published_at and stale flag |
| dashboard/kpis | Single numeric summary |
| sales/daily, sales/monthly | Ordered dates and measures, with nullable prior revenue and growth |
| products/top | Deterministic revenue ranking with limit 1–100, default 10 |
| stores/performance, channels/performance, payments/performance | Ranked stores and distribution aggregates |
| customers/segments | RFM labels, counts, revenue and mean frequency |
| activity/summary, activity/daily | Event totals by type and date |
| warehouse/status | Published sales and activity counts |

Operational cards for the pipeline and cloud retain the application's original build-time snapshots. Vite reads a restricted set of local report counters and table names. Rebuild after new reports. Missing reports display unavailable states. A warehouse refresh fetches the published counts. It cannot start ETL, run Athena or reload build-time reports.

## Publication and availability

The publisher writes `dashboard/versions/<UTC>-<random suffix>.json` with a create-only condition, reads it back and verifies exact bytes. It commits `dashboard/latest.json` last, with schema version, publication ID, UTC timestamp and SHA-256. The commit uses the previous pointer's ETag, or a create-only condition for the first run. A failed validation, corrupt read-back or lost race leaves the previous pointer or winning publisher intact. Unreferenced candidates can remain. On a network error during the final PUT, inspect the pointer before retrying. Conditional writes do not provide a distributed transaction or protection against a compromised writer. See [S3 conditional writes](https://docs.aws.amazon.com/AmazonS3/latest/userguide/conditional-writes.html).

Each warm reader caches one validated snapshot for 60 seconds and rechecks the manifest on expiry. After expiry a storage failure returns a generic 503. It does not silently serve an old cache as current. Each HTTP response carries X-RetailX-Version, X-RetailX-Published-At and X-RetailX-Stale on success. The default stale threshold is 86,400 seconds **since publication**. The app displays the publication timestamp and a stale warning, with a minute health poll in cloud mode. This is not an event-time SLA. Check the visible sales dates separately. Browser queries cache individual metrics for a minute, so different widgets can briefly show adjacent versions during cutover. A refresh requests them again.

## Boundaries

- Private bucket, encrypted objects and a read-only Lambda role scoped to the manifest and version prefix. The function cannot list the bucket, query Athena, publish or read source files.
- API Gateway restricts browser CORS to one HTTPS origin. The prepared route is **public read**. CORS does not authenticate callers. A non-browser client can read the same aggregates. Obtain approval for public release of all included financial, product, store and operational metrics. If access must be restricted, configure an authorizer and authenticated client before deployment.
- Logs record request ID, route template, status, latency or error category. They exclude SQL, payloads, query values and identity data. Both log groups retain 14 days.
- Single-region design, no automatic ETL schedule, no paid failover service. Requests remain available with the publishing computer offline after successful deployment. Future data refreshes require running the publisher with Oracle access. Static hosting and domain provisioning are outside this stack.
