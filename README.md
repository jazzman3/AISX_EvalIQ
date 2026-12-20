# AISX EvalIQ
**Enterprise AI Evaluation and Benchmarking Platform | v1.0.0**

EvalIQ evaluates recorded LLM, RAG and agent outputs against immutable golden datasets, compares candidate models to compatible baselines, and records independent human preference and release reviews. It is a production-oriented, tested single-node reference application using public/synthetic evidence. External judge and telemetry SDKs, production hosting and enterprise identity are integration/release work, not certified production evidence.

## Quick start: Windows PowerShell (VS Code)

Extract this archive and open the AISX_EvalIQ folder. Python 3.11/3.12 recommended.

    python -m venv .venv
    .\.venv\Scripts\Activate.ps1
    python -m pip install ".[dev]"
    python -m pytest -q

The standard-library test runner is also supported:

    python -m unittest discover -s tests -v

Set two distinct randomly generated local tokens in the terminal. These are example local roles; never commit or share the values.

    $editor = python -c "import secrets; print(secrets.token_urlsafe(32))"
    $reviewer = python -c "import secrets; print(secrets.token_urlsafe(32))"
    $env:EVALIQ_TOKENS = (@{
      $editor = @{tenant='demo';actor='alice';role='editor'}
      $reviewer = @{tenant='demo';actor='bob';role='reviewer'}
    } | ConvertTo-Json -Depth 5 -Compress)
    $env:EVALIQ_API_TOKEN = $editor
    $editor
    $reviewer
    python -m evaliq serve

Open http://127.0.0.1:8000 in your browser. Connect as editor and select **Load synthetic demo**. The platform registers a golden dataset version and three runs: baseline, candidate, and deliberately failing regression. Inspect the model comparison, case-level evidence and quality thresholds. Disconnect and use the reviewer token to inspect the candidate gate, review three distinct cases, record your genuine preferences and submit an independent release evaluation decision. A decision is **not** permission to deploy a model to production.

### Linux/macOS

    python3 -m venv .venv
    source .venv/bin/activate
    python -m pip install ".[dev]"
    export EVALIQ_EDITOR=$(python -c 'import secrets; print(secrets.token_urlsafe(32))')
    export EVALIQ_REVIEWER=$(python -c 'import secrets; print(secrets.token_urlsafe(32))')
    export EVALIQ_TOKENS=$(python -c 'import json,os; print(json.dumps({os.environ["EVALIQ_EDITOR"]:{"tenant":"demo","actor":"alice","role":"editor"},os.environ["EVALIQ_REVIEWER"]:{"tenant":"demo","actor":"bob","role":"reviewer"}}))')
    export EVALIQ_API_TOKEN="$EVALIQ_EDITOR"
    python -m evaliq serve

In a second terminal, set EVALIQ_API_TOKEN securely and run:

    python examples/demo_client.py

The application does not automatically source .env. Set environment variables explicitly. Never publish a real token.

## Features and evidence

| Capability | Implementation | Status |
|---|---|---|
| Automated evaluation | Phrase coverage, prohibited indicators, exact ordered tool call/argument/status matching, citation ID checking and measured-input budget gates | Local tested |
| LLM-as-judge | Operator-approved HTTPS OpenAI-compatible REST, optional DeepEval GEval/Hallucination and Ragas FactualCorrectness/Faithfulness | Mock score tests; live providers not tested |
| Factuality and hallucination | Golden-reference and citation checks plus optional semantic judge | Local rule checks tested; not a factual truth oracle |
| Agent trajectory | Expected call sequence, arguments and success status; flags unexpected tools | Tested |
| Golden datasets | Immutable versions and SHA-256 content hashes | Tested |
| Human preferences | Randomized response presentation, distinct independent reviewer identity, one vote per reviewer per candidate/case | Tested |
| Regression/release gates | Per-case minimum scores, latency and cost budgets, compatible baseline, maximum regression, independent preferences, one final review decision | Tested |
| Model dashboard | Dataset/run lists, case evidence, comparison, preference and release workflow | See verification report |
| LangSmith / MLflow | Opt-in aggregate run export via CLI; no raw model outputs transmitted by export | SDK not installed/tested |
| Pytest | Python unittest-compatible suite and CI configured for pytest | Local unittest executed; pytest not installed locally |
| Deployment | FastAPI, SQLite WAL, Docker/Compose, GitHub Actions | Local API tested; container and cloud not run |

## Architecture

    Authorized application outputs / JSON fixture
                  |
                  v
    FastAPI -> immutable dataset version -> evaluation engine
                  |                          |
                  |                   rules + optional judge
                  |                          |
                  v                          v
              SQLite WAL <---------- per-case run evidence
                  |
                  +--> compatible baseline comparison
                  +--> reviewer-only randomized preference task
                  +--> release quality gate + immutable review
                  +--> dashboard / CLI / optional aggregate export

Auth is a local operator-issued token-to-tenant/actor/role mapping. Every stored record is tenant-scoped, records are parameterized and run results are immutable. No tool call is executed. All supplied model outputs are treated as data. Only public/synthetic data is allowed by attestation, not automated DLP.

## REST interface

All /v1 routes require Authorization: Bearer TOKEN. Use GET /v1/schema to download the OpenAPI JSON.

| Route | Method | Purpose |
|---|---|---|
| /health, /ready | GET | Health and DB readiness |
| /v1/me, /v1/policy | GET | Identity and fixed policy |
| /v1/datasets | GET, POST | List versions, register a new version (editor) |
| /v1/datasets/{id} | GET | Full golden dataset |
| /v1/runs | GET, POST | List run summaries, submit one result per case (editor) |
| /v1/runs/{id} | GET | Full evaluation evidence |
| /v1/compare | GET | Compare candidate_id against baseline_id |
| /v1/preferences/pair | POST | Obtain randomized pair (reviewer) |
| /v1/preferences/{id}/vote | POST | Record A/B/tie and reason once (reviewer) |
| /v1/gates/{id} | GET | Read quality/preference/review status |
| /v1/gates/{id}/decision | POST | Independent approval/rejection |
| /v1/audit | GET | Latest reviewer-visible audit events |

## Model comparison and quality gates
Policy version v1.0.0 is embedded in each run with its own digest. Every case must score >=0.80, every submitted latency <=5,000ms and total submitted cost <=0.50 USD. Exact citation and trajectory checks are binary; a failure cannot be averaged away. The score is the minimum of applicable checks. The p95 is nearest-rank over the recorded workload; exact percentile stability requires a larger representative sample.

Comparison requires the same dataset version/digest, judge identity and policy digest. A case drop >0.05 fails regression. An evaluation approval requires passing candidate and baseline, no regressions, votes across at least three distinct golden cases and a preference rate >=0.50 (ties count half). Initial baseline has no gate approval. The recorded decision captures the gate snapshot and is final; new evidence requires a new run. Rule-only checks and submitted performance values are not proof of semantic factuality or independently measured production SLAs.

## Integrate your AISX applications

For PatentIQ, record answer and source chunk IDs; register approved reference facts and evidence. For RoboIQ, convert mission-policy traces into expected sequence and actual call records; do not interpret text metrics as physical safety certification. For ConverseIQ and TransformIQ, supply tool traces, response text and reviewed references. Your application's instrumentation must measure latency, tokens and true cost; this API stores submitted telemetry and does not independently measure it.

See docs/DEPLOYMENT.md for optional judges, operations and security release requirements. See docs/VERIFICATION.md for local evidence.

## GitHub
Suggested repository: AISX-EvalIQ. Description: Enterprise-oriented AI evaluation platform with versioned golden datasets, LLM judge adapters, RAG factuality checks, agent trajectory evaluation, human preference reviews, regression gates, model dashboards, FastAPI, and MLflow/LangSmith export.

Review source, data licenses and secrets before publication. No repository is created or pushed by this archive.
