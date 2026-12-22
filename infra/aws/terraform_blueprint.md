# AWS & Cloudflare Infrastructure Blueprint (Terraform Reference)

## 1. DynamoDB Tables
Provision with `PAY_PER_REQUEST` billing for peak event bursts with zero idle cost:
- `${prefix}events`: Partition key `id` (S), GSI `slug-index` (`slug` S).
- `${prefix}photos`: Partition key `id` (S), GSI `event_id-index` (`event_id` S).
- `${prefix}sessions`: Partition key `id` (S), TTL enabled on `ttl_epoch`.
- `${prefix}jobs`: Partition key `id` (S), GSI `session_idem-index` (`session_id` S, `idempotency_key` S).
- `${prefix}results`: Partition key `search_job_id` (S), Sort key `id` (S).
- `${prefix}index_versions`: Partition key `event_id` (S), Sort key `version` (S).
- `${prefix}downloads`: Partition key `id` (S).
- `${prefix}audit`: Partition key `id` (S).

## 2. Amazon SQS + Dead-Letter Queue
- `eventsnap-search-dlq`: 14-day retention for poison jobs.
- `eventsnap-search-queue`: Visibility timeout `60s`, long polling `20s`, redrive policy `maxReceiveCount = 3`.

## 3. ECS Fargate Services & Autoscaling
- **API Service (`Dockerfile.api`)**:
  - Task CPU: `1024` (1 vCPU), Memory: `2048` MB.
  - Min tasks: `2`, Max tasks: `16`, Target tracking on ALB `RequestCountPerTarget`.
- **Search Worker Service (`Dockerfile.worker`)**:
  - Task CPU: `2048` (2 vCPU), Memory: `4096` MB (holds 125k × 512-d FAISS `IndexFlatIP` ~256 MB + ONNX Runtime comfortably).
  - Min tasks: `1`, Max tasks: `20`, Step/Target scaling on CloudWatch `ApproximateNumberOfMessagesVisible` (`eventsnap-search-queue`).
