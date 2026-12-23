# RetailX AWS release runbook

**Approval required.** No S3 publication, code upload, stack deployment, paid query or live rollback was performed in this audit. Run the apply commands only after the owner approves the spend and public access to the aggregates. Rotate the exposed development password and update the local ignored .env first. Do not put credentials in Vite variables, parameters, shell history or Git.

## Prerequisites

Use PowerShell from the repository root. Use an approved AWS CLI v2 profile and temporary login credentials. The local publisher needs Python 3.11, access to the existing Oracle views and the packages in infra/requirements-publisher.txt. No Java or Spark is required for publication. Use a separate ETL environment built from requirements.txt for the existing full export. The existing Athena and Parquet scripts run at import time and can change cloud state. Do not import them during a check.

```powershell
Set-Location C:\Users\gaura\RetailX
$env:AWS_REGION = 'ap-south-1'
$env:RETAILX_S3_BUCKET = (Get-Content -Raw reports/cloud_export_report.json | ConvertFrom-Json).bucket
$origin = 'https://dashboard.example.com'  # Replace with the approved real site origin
$python = '.\.venv\Scripts\python.exe'
aws sts get-caller-identity --query 'length(Account)' --output text
& $python -m pip install -r infra/requirements-publisher.txt
& $python -m pipeline.publish_dashboard --check-storage
& $python scripts/build_lambda.py
aws cloudformation validate-template --region $env:AWS_REGION --template-body file://infra/dashboard.yaml --query 'Parameters[].ParameterKey'
```

Check every exit code and stop on failure. For a clean checkout, supply RETAILX_S3_BUCKET from protected configuration instead of the local report. Verify the account and region internally. The storage check requires same-account ownership and all four public access blocks. If the existing data is missing, restore or rerun the separately approved Gold export, verify counts and complete a read-only dashboard dry run first. Live S3 publication and serverless deployment do not require Athena DDL.

## Permissions

| Principal | Scope |
| --- | --- |
| Publisher | Oracle SELECT on the analytic views and two fact tables. Substitute the confirmed bucket in [publisher-policy.json](../../infra/publisher-policy.json). No DeleteObject or infrastructure privileges. |
| Lambda | [dashboard.yaml](../../infra/dashboard.yaml) creates an execution role with GetObject on just the pointer and version objects, and log stream creation/writes on its own log group. No Oracle, Athena, bucket listing, upload or IAM administration. |
| Release operator | Read bucket location and public access configuration, read the pointer and versions, list and GetObject/PutObject under artifacts/retailx/ for code verification, CloudFormation template validation, change sets, stack describe/events and updates. Prefer a dedicated stack service role with scoped IAM role and inline policy lifecycle, PassRole to Lambda, Lambda function and invoke-permission lifecycle, API Gateway v2 API/integration/route/stage management, log groups, retention and API Gateway log delivery permissions. Without a service role the deploying identity needs these rights. Review the change set and account quotas. |
| Read-only audit | STS caller identity, S3 bucket location, encryption and public access configuration, list and read curated objects and metadata, Athena GetDatabase and ListTableMetadata and supporting Glue catalog reads. No StartQueryExecution needed. |

The existing bucket uses SSE-S3. A bucket requiring a customer-managed key needs a separately approved encryption configuration and KMS permissions. The stack creates no bucket, Athena table, database or VPC.

## After approval only

1. Ensure the local Gold load and view refresh are complete. Run the following as the publisher. This writes a new version and conditionally promotes it. Keep a private record of the previous manifest for recovery.

```powershell
& $python -m pipeline.publish_dashboard --publish
```

2. Use the release identity. Record the previous stack Release output if updating. Confirm the HTTPS origin contains no path or trailing slash. The deploy script builds the fixed-input ZIP, verifies the snapshot and artifact, then invokes CloudFormation for retailx-dashboard. **Public GET** is intentional only with explicit business approval. A private frontend alone does not restrict this API.

```powershell
& $python -m scripts.deploy_cloud --origin $origin --apply-public-aggregates
$api = aws cloudformation describe-stacks --region $env:AWS_REGION --stack-name retailx-dashboard --query "Stacks[0].Outputs[?OutputKey=='BaseURL'].OutputValue | [0]" --output text
Invoke-RestMethod "$api/api/health"
```

3. Build the existing static client after restoring the approved report snapshots in reports/. It publishes selected counters into the assets. Review that disclosure. The frontend template is [frontend/.env.production.example](../../frontend/.env.production.example). Only public settings belong here.

```powershell
$env:VITE_API_BASE_URL = $api
$env:VITE_DATA_MODE = 'cloud'
Push-Location frontend
npm ci
npm run lint
npm run build
Pop-Location
Remove-Item Env:VITE_API_BASE_URL, Env:VITE_DATA_MODE
```

Serve frontend/dist on the approved HTTPS host with SPA fallback to index.html. A blank API base requires a same-origin /api proxy. For local development use npm run dev without these overrides. Verify all twelve endpoints, data age, report counts and network requests in Chrome with local services inaccessible. Do not release if responses reference loopback, contract checks fail, the API is unexpectedly public or S3 is public. Do not issue a test deployment just to check credentials.

## Rollback and cleanup

For an unsuccessful update allow CloudFormation's default rollback to finish. To roll back a completed code update, use the previous trusted stack Release hash and the identical origin. This reuses an existing code object, verifies its digest and updates the same stack. Retain matching static assets for a coordinated frontend rollback.

```powershell
$previous = Read-Host 'Previously approved SHA256 release'
& $python -m scripts.rollback_cloud --origin $origin --release $previous --apply-public-aggregates
```

Code rollback leaves the data pointer untouched. A failed export before promotion needs no pointer rollback. For an erroneous successful publication, pause publishers, verify the saved previous manifest and its object against the known good SHA-256 and reconciled totals, then restore the exact manifest with a conditional PUT against the current ETag. Never change the original publication time to disguise age. Allow for the 60-second cache. Recheck health and totals.

For retirement, obtain separate deletion approval, remove client traffic, then delete only the retailx-dashboard stack using CloudFormation. Export necessary logs first. Inventory leftover code and candidate objects and retain all referenced releases. Remove only confirmed obsolete objects under artifacts/retailx/ and dashboard/versions/ with a separately authorized cleanup role. Preserve the shared bucket, Gold prefixes, database, Athena workgroup and legacy export.

## Cost controls

The following is an illustrative USD planning estimate, excluding free tiers, taxes, egress, log retention, retries, storage and regional differences. Verify current Mumbai rates with the [AWS calculator](https://calculator.aws/) before approval. For 100,000 monthly requests at 256 MB and 100 ms, compute is 2,500 GB-seconds. Using example rates of $1 per million HTTP calls, $0.20 per million Lambda requests and $0.00001667 per GB-second gives about **$0.16 per month** before other charges. This is not a regional quote or spending cap. See [API Gateway pricing](https://aws.amazon.com/api-gateway/pricing/) and [Lambda pricing](https://aws.amazon.com/lambda/pricing/).

Each environment reads at most one manifest per active cache interval and one version on change or cold start. At an illustrative $0.0004 per 1,000 GETs, 200,000 GETs would add $0.08. See [S3 pricing](https://aws.amazon.com/s3/pricing/). Each new snapshot here is about 30 KB. No Athena scan occurs per dashboard request. At an illustrative $5/TB a separate 1 GB verification scan is about $0.005 subject to regional rates and query minimums. See [Athena pricing](https://aws.amazon.com/athena/pricing/).

The stage targets 10 requests/s and a burst of 25. These limits are best effort. Review them before multi-user rollout. Limit Athena scans with existing workgroup controls, watch per-route 4xx/5xx and Lambda errors, monitor publication age, and set an approved monthly budget alert. No budget, alarm, schedule, cleanup rule or other chargeable service was provisioned.
