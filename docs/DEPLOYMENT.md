# Deployment and operations guide

## 1. Local development and deployment
Follow README for VS Code activation, token creation and running the local API. Install optional integrations in separate virtual environments to avoid dependency conflicts, review exact versions and lock them after integration tests. Runtime core does not require GPU or paid credentials.

Use CLI to register a dataset: python -m evaliq dataset examples/dataset.json. Submit a run with python -m evaliq run REQUEST.json, where REQUEST.json has dataset_id, model, model_revision, judge, observations and optional baseline_id. The example observations must be nested in the run request. The demo_client.py script performs this assembly automatically.

The gate command exits 2 if blocked:
    python -m evaliq gate RUN_ID --require-approval
The CI/CD system should use this exit code, a trusted operator token, and an independent reviewer. Rule-only approval is a local reference result; enforce semantic and representative evaluation criteria outside this demo service before deployment. The gate does not deploy models.

### Data contract
Dataset is a JSON object with name, classification (public/synthetic) and cases. Each case includes unique id, kind (qa/rag/agent/safety), prompt, reference, required phrase list, forbidden list, evidence entries {id,text}, expected_citations and ordered expected_tools {name,arguments,status}. RAG requires evidence and citation IDs, agent requires expected tools, safety requires prohibited indicators. Each run requires exactly one observation per case including answer, citations, tools, latency_ms, input_tokens, output_tokens and cost_usd. The request JSON is limited to 2 MiB; run batches limited to 50 cases (10 for external judge), two concurrent execution slots per process. The model ID and revision are operator-reported metadata.

## 2. External judge integration
The default rules mode has no network calls. It cannot infer arbitrary truth, semantic equivalence, negation or nuanced safety. Configure a separately approved provider only with public/synthetic data. Set EVALIQ_EXTERNAL=1 and EVALIQ_JUDGE_MODEL to an authorized immutable model identifier if available. Configure approved outbound egress and limits independently.

OpenAI-compatible REST: EVALIQ_JUDGE_URL must be a complete HTTPS chat/completions URL, EVALIQ_JUDGE_KEY the secret. The adapter sends prompt/reference/evidence/answer as untrusted data, asks for JSON correctness and grounding scores plus reason, validates bounded numeric outputs and never silently falls back. Timeout is 20 seconds; redirects disabled. The domain is administrator supplied, not user supplied.

DeepEval: install python -m pip install ".[deepeval]" in a test environment and provide the provider's environment credentials; request judge=deepeval. GEval measures correctness against reference. For groundedness the adapter uses one minus the HallucinationMetric contradiction score against the context. Validate model and metric semantics with your approved SDK version. Check provider calls, retries, costs and SDK timeout behavior.

Ragas: install python -m pip install ".[ragas]"; request judge=ragas. Uses OpenAI client and Ragas collection scorers for factual correctness and faithfulness against evidence. Requires provider credentials. Validate supported installed release and score shapes. Adapter version/model are recorded; external service changes can still alter scores. No SDK runs were performed in build environment.

LLM judge output is untrusted. Calibrate on human-labeled examples, test judge bias, prompt injection and inter-rater agreement; maintain frozen holdouts, multiple judges if authorized and independent review. Citation IDs alone are not semantic support. Report provider costs separately from submitted application costs; the current budget is for supplied application telemetry, not judge spend.

### Aggregate telemetry
Install python -m pip install ".[telemetry]" in an isolated environment. Configure approved MLFLOW_TRACKING_URI and credentials, or LANGSMITH_API_KEY and project configuration. With EVALIQ_EXTERNAL=1, run:
    python -m evaliq telemetry RUN_ID mlflow
    python -m evaliq telemetry RUN_ID langsmith
These send scalar metrics and a limited set of identifiers, not prompt/answer text. Explicitly configure tracking endpoints and retention. The application does not automatically export on every request.

## 3. Container
Set EVALIQ_TOKENS in the shell; docker compose up --build. Compose maps localhost:8000 only, uses a durable volume and non-root user with read-only filesystem, dropped capabilities and no-new-privileges. The container defaults to rules mode. Do not bind it to a public interface. No Docker build or cloud deployment was executed here.

## 4. Enterprise deployment target
Deploy only after approval. Replace static token mappings with verified OIDC/JWT, short-lived workload credentials, centralized RBAC, document-level permissions and enforced data classification. Replace SQLite with managed PostgreSQL and migrations; split asynchronous jobs into a durable worker queue with idempotency, retry budgets and cancellation, while preserving immutable version hashes. Add object storage with encryption and lifecycle policies for long evidence; rate limit uploads and requests at the gateway, enforce timeouts and tenant quotas. Use private VPC, TLS-aware ingress, approved provider endpoints, service identities and managed secret rotation. Deploy via signed images to ECS/EKS after testing; provision metrics, audit export and alerting. Do not claim SOC 2, FedRAMP, FISMA, or other compliance without independent assessments.

## 5. Operations and incident recovery
Monitor /ready, protected application metrics, HTTP 401/403/409/429/502, database space/WAL, long provider calls, judge costs and blocked regressions. Only a single process worker is supported by this release's concurrency limit. Lists return up to 200 most recent records, and dataset/vote indexes need further scale tuning. No automatic retention. Use SQLite backup API on a consistent database:
    python -c "import sqlite3; a=sqlite3.connect('state/evaliq.db'); b=sqlite3.connect('backup.db'); a.backup(b); b.close(); a.close()"
Encrypt backup externally, verify integrity, restore to new path with writers stopped, rerun authorization and regression suite. A mutable local audit table is not a tamper-proof compliance log. For suspected tenant access or credential exposure stop affected service, revoke tokens, preserve logs and notify the designated owner. Do not bypass gate rules.

## 6. Acceptance checklist
- Local tests, dependency lock, static analysis, signed container build and scan.
- Browser accessibility audit, comprehensive interaction and cross-browser testing.
- Live SDK/provider integration, budget limits, timeout and failure tests.
- Representative data provenance, human-labeled correctness, guardrail tests, baseline comparison.
- Load, concurrency, resource exhaustion, persistence, backup/restore and disaster recovery tests.
- SSO and tenant isolation penetration test, threat model, approved infrastructure, data retention.
- Independent release approval and rollback; choose service-specific SLOs and cost thresholds.

## Official references (integration APIs)
DeepEval: https://deepeval.com/docs/metrics-llm-evals and https://deepeval.com/docs/metrics-hallucination
Ragas: https://docs.ragas.io/en/stable/concepts/metrics/available_metrics/factual_correctness/ and https://docs.ragas.io/en/stable/concepts/metrics/available_metrics/faithfulness/
MLflow: https://www.mlflow.org/docs/latest/api_reference/python_api/mlflow.html
LangSmith: https://docs.langchain.com/langsmith/
