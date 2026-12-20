# Verification report — v1.0.0

Date: December 19, 2026. Python 3.12.16, FastAPI 0.141.1, Pydantic 2.13.4, HTTPX 0.28.1 in the build environment.

## Executed
- 18 standard-library unittest tests passed (pytest-compatible collection); test output in test_results.txt. Tests include auth, tenant isolation, role denial, immutable dataset versions, incompatible baseline, regression, independent reviewer approval, duplicate vote/decision, persistence, payload limit, bad judge response fail-closed, mocked judge scores, cost and latency budget, safety and exact tool mismatch, and unknown/missing/duplicate case IDs.
- Python compileall and Node JavaScript syntax check passed.
- Started Uvicorn locally; /ready successful. Ran examples/demo_client.py against live HTTP endpoints, registered a dataset and three synthetic runs. Baseline and candidate pass, deliberately faulty run fails both quality/regression. Raw fixture aggregate results are in examples/recorded_benchmark.json.
- Served HTML and JS assets and retrieved authenticated OpenAPI schema through TestClient. Browser rendering/interactions not verified: headless Chromium launch failed with TargetClosedError in this environment.

| Run | Cases passed | Mean score | Submitted p95 (ms) | Submitted cost (USD) | Quality | Regression |
|---|---:|---:|---:|---:|---|---|
| Baseline | 5/5 | 1.00 | 440 | 0.001 | Pass | N/A |
| Candidate | 5/5 | 1.00 | 352 | 0.001 | Pass | Pass |
| Faulty candidate | 3/5 | 0.60 | 352 | 0.001 | Fail | Fail |

**These are intentionally constructed synthetic outputs with simulated telemetry, not observed LLM inference accuracy, latency, price or enterprise reliability.** The API run and gating behavior were actually executed. Test votes are synthetic fixture decisions, not user preferences. Rule-based checks can miss semantic errors, negation, nonliteral phrasing and unsupported claims.

## Not verified
- Live OpenAI-compatible judge, DeepEval, Ragas, LangSmith and MLflow SDKs were not installed/called. SDK API examples were reviewed against official documentation; integrations require installed-version validation, credential setup and controlled provider testing.
- pytest is not installed in this environment, so the unittest runner was used; CI installs pytest and executes the same classes.
- Docker build, GitHub CI execution, browser end-to-end, load testing, cloud provisioning, independent security testing and accessibility audit remain release gates.
- Local identity tokens, SQLite and synchronous bounded evaluation are appropriate for local reference testing only. Use the deployment guide for enterprise migration.

## Reproduce
    python -m pip install ".[dev]"
    python -m pytest -q
    python -m unittest discover -s tests -v
    python -m compileall -q evaliq tests examples
    node --check evaliq/static/app.js
Launch API from README and execute examples/demo_client.py with the editor token. Compare the resulting pass/fail values, not model performance claims.
