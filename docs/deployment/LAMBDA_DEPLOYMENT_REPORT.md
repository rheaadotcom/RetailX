# Phase 13.3 Lambda Deployment Report

## Deployment status

**Pre-deployment state: BLOCKED - live deployment not performed.** AWS CLI authentication succeeds for account `759811721983`, but the required `dashboard/latest.json` publication manifest is absent from the existing private S3 bucket `retailx-data-lake-2026`. The unit-test suite and Lambda archive verification pass; live publication and live AWS deployment require explicit owner approval.

## Pre-deployment verification

- AWS region: `ap-south-1`
- AWS identity: account `759811721983` root principal
- Existing RetailX API: none named `retailx-api`
- Existing target Lambda: none named `retailx-cloud-api`
- Existing HTTP APIs: `snowlink-http-api` only
- Existing CloudFormation stack `retailx-dashboard`: not found
- S3 bucket: `retailx-data-lake-2026`
- Bucket region: `ap-south-1`
- Public access block: all four block settings are enabled
- Athena database: `retailx_analytics`
- Athena tables: `dim_channel`, `dim_date`, `dim_payment`, `dim_product`, `dim_store`, `fact_customer_activity`, `fact_sales`
- Dashboard manifest: absent
- Lambda archive SHA-256: `83679aeb106126e0a8a857886640e8b5564df33e82bf17796d976066e9295bd5`
- Lambda archive size: 8,324 bytes
- Cloud unit tests: 9 passed
- CloudFormation template validation: passed
- Local API test collection: blocked by missing `oracledb` dependency
- Cloud browser/isolated QA: blocked by missing `oracledb` dependency imported by the shared live-QA module

## Prepared Lambda configuration

- Function name: `retailx-cloud-api`
- Runtime: `python3.12`
- Architecture: `arm64`
- Memory: 512 MB
- Timeout: 30 seconds
- Handler: `cloud.handler.lambda_handler`
- Environment:
  - `RETAILX_S3_BUCKET`
  - `CACHE_SECONDS=60`
  - `STALE_SECONDS=86400`
- Function log group: `/aws/lambda/retailx-cloud-api`
- Function log retention: 7 days

## Prepared API Gateway configuration

- API name: `retailx-api`
- Protocol: HTTP API
- Route: `GET /api/{proxy+}`
- Stage: `$default`
- Throttling: 10 requests/second sustained, 25 burst
- CORS:
  - the approved deployment origin
  - `http://localhost:5173`
  - `http://127.0.0.1:5173`
  - `https://*.amplifyapp.com`
- CORS methods: `GET`
- API access log group: `/aws/apigateway/retailx-api`
- API access log retention: 7 days

The API exposes health and aggregate read routes only. It does not expose Oracle, Athena execution, raw records, administrative operations, uploads or bucket listing.

## IAM permissions

The CloudFormation template creates a dedicated Lambda role that:

- trusts the Lambda service
- reads only `dashboard/latest.json`
- reads only `dashboard/versions/*.json`
- writes only to the Lambda function's own CloudWatch log group

The role does not have Athena, Oracle, bucket listing, publication, deletion or administrator permissions.

## API test results

No live API test results are available because deployment was not approved or performed. Planned endpoint coverage is:

- `/api/health`
- `/api/dashboard/kpis`
- `/api/sales/daily`
- `/api/sales/monthly`
- `/api/products/top?limit=100`
- `/api/stores/performance`
- `/api/channels/performance`
- `/api/payments/performance`
- `/api/customers/segments`
- `/api/activity/summary`
- `/api/activity/daily`
- `/api/warehouse/status`

## Warehouse reconciliation

- Athena database metadata exists.
- Seven external data tables are visible.
- No Athena queries were executed during pre-deployment verification.
- The live publication manifest and reconciled snapshot are absent; warehouse-to-S3 reconciliation is therefore pending approval and publication.

## CloudWatch verification

Not performed. The CloudFormation template specifies seven-day retention for both function and API access logs. Verification remains pending live deployment.

## Estimated costs

The account has a `$1.00` monthly zero-spend budget and no current actual spend or CloudWatch billing alarms. Estimates are planning ranges, not quotes:

- HTTP API: approximately $1.00 per million requests
- Lambda: approximately $0.20 per million requests plus $0.00001667 per GB-second at the example pricing used in the project runbook
- S3 GET: approximately $0.0004 per 1,000 requests
- CloudWatch Logs: usage and storage are billed after the free tier
- Athena: not used by dashboard requests; ad hoc verification is billed by bytes scanned

The dashboard cache avoids repeated S3 reads and does not run Athena queries on requests.

## Remaining limitations

- Root AWS identity is used for verification; create/use a dedicated deployment identity before applying infrastructure.
- The publication manifest is missing, so deployment cannot serve valid snapshots.
- Missing `oracledb` blocks the local Oracle-backed test suites.
- The Amplify hostname must be supplied before the final deployment origin is fixed.
- Live HTTPS URL, response timings and live CloudWatch entries are not fabricated or assumed.

## Rollback

Do not modify live resources before approval. After deployment, rollback by redeploying the previous verified 64-character release SHA-256 and the identical approved origin through `scripts/rollback_cloud.py`.

Data publication is separate from code. Keep the prior `dashboard/latest.json` ETag and manifest before any new publication.

## Cleanup

Separate deletion approval is required. Delete only the `retailx-dashboard` CloudFormation stack first, export required logs, then inventory and remove only obsolete unreferenced artifacts after confirming no retained release references them.
