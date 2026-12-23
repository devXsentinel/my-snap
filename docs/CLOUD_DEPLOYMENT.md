# Cloud Deployment Guide (AWS ECS Fargate + SQS + DynamoDB + Cloudflare R2 + Pages)

## 1. Storage (Cloudflare R2)
1. Create a private R2 bucket (e.g. `mysnap-private`).
2. Configure a lifecycle rule to auto-expire objects under `tmp_selfies/` (1 day safety net) and `downloads/` (1 day for temporary bulk ZIPs).
3. *(Optional)* Attach a custom CDN domain for `thumbnails/*` only, leaving `originals/*` and `indexes/*` strictly private.

## 2. Database (Amazon DynamoDB)
Provision tables with prefix `MYSNAP_DYNAMODB_TABLE_PREFIX` (e.g. `mysnap_prod_`):
- `mysnap_prod_events` (`PK: id`, GSI `slug-index` on `slug`)
- `mysnap_prod_photos` (`PK: id`, GSI `event_id-index` on `event_id`)
- `mysnap_prod_sessions` (`PK: id`, TTL attribute `ttl_epoch`)
- `mysnap_prod_jobs` (`PK: id`, GSI `session_idem-index` on `session_id`, `idempotency_key`)
- `mysnap_prod_results` (`PK: search_job_id`, `SK: id`)
- `mysnap_prod_index_versions` (`PK: event_id`, `SK: version`)
- `mysnap_prod_downloads` (`PK: id`)
- `mysnap_prod_audit` (`PK: id`)

## 3. Asynchronous Queue (Amazon SQS + DLQ)
- Create `mysnap-search-dlq` and `mysnap-search-queue` with a redrive policy (`maxReceiveCount = 3`).
- Set `MYSNAP_QUEUE_BACKEND=sqs` and `MYSNAP_SQS_QUEUE_URL`.

## 4. Compute (AWS ECS Fargate)
- Build and push `infra/docker/Dockerfile.api` and `infra/docker/Dockerfile.worker` to ECR.
- **API Service:** 2+ tasks behind ALB (`/api/v1/health`), autoscaling on CPU/ALB request count.
- **Search Worker Service:** Autoscale on CloudWatch `ApproximateNumberOfMessagesVisible` (`mysnap-search-queue`) to absorb 1,000–2,000 simultaneous guest searches without blocking API threads.

## 5. Frontend (Cloudflare Pages)
- Connect `apps/web` to Cloudflare Pages.
- Set `NEXT_PUBLIC_API_BASE_URL=https://api.yourdomain.com`.
- Build command: `npm run build`.
