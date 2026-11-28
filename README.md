# NovaBank: Enterprise Banking Transaction Processing

Portfolio-grade simulated banking platform built with Java 25, Spring Boot 3.4, PostgreSQL, Kafka, Redis, Angular 21 and FastAPI/XGBoost. All NEFT, IMPS, RTGS, UPI and internal transfers are simulations. No external payment rail is called.

## Local environment

Supported baseline: Windows 10/11 PowerShell, JDK 25, Maven 3.9+, Node 22.12+ or 24+, npm 10+, Python 3.11, Docker Desktop with Compose v2, and optionally kubectl/k6. Install the missing command-line tools with `winget install EclipseAdoptium.Temurin.25.JDK`, `winget install Apache.Maven`, `winget install OpenJS.NodeJS.LTS`, `winget install Python.Python.3.11`, and `winget install Docker.DockerDesktop`.

## Run locally (PowerShell)

```powershell
Copy-Item .env.example .env
# Edit .env and choose local-only secrets before using this beyond a private demo.
docker compose up --build
```

If `java` is installed but not on the current PowerShell PATH, set it for this terminal with:

```powershell
$jdkPath = Get-ChildItem 'C:\Program Files\Eclipse Adoptium' -Directory | Sort-Object Name -Descending | Select-Object -First 1 -ExpandProperty FullName
$env:JAVA_HOME = $jdkPath
$env:Path = "$env:JAVA_HOME\bin;$env:Path"
```

Open the Angular app at http://localhost:4200. The gateway listens at http://localhost:${API_GATEWAY_HOST_PORT:-8080}. If host port 8080 is in use, set `$env:API_GATEWAY_HOST_PORT='8088'` before `docker compose up --build`. The OpenAPI overview is [`docs/openapi.yaml`](docs/openapi.yaml). Demo credentials are seeded by identity-service: `admin / AdminPassw0rd!` and `analyst / AnalystPassw0rd!`; change or remove these before any shared deployment. Register a customer through the UI for a regular account.

To stop containers, run `docker compose down`; `docker compose down -v` also deletes local PostgreSQL data. Optional MongoDB and observability profile: `docker compose --profile mongo --profile obs up --build`. PostgreSQL data is initialized as seven service databases and each service applies its own Flyway migrations. Newly opened accounts start at zero; there is no endpoint that mints demo funds.

### Run components directly

```powershell
mvn clean verify
mvn -pl services/identity-service spring-boot:run
Set-Location frontend
npm install
npm start
```

Start PostgreSQL, Redis, Kafka, and the remaining services with Compose first when running a component outside Compose. To train and run fraud prediction locally:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r ml-fraud/requirements.txt
python ml-fraud/train.py
uvicorn ml-fraud.app:app --host 127.0.0.1 --port 8090
```

`train.py` trains five seeded XGBoost models, calibrates each with isotonic regression on validation data, and writes the deployed ensemble artifacts under `ml-fraud/models/`. `eval/report.json` and `eval/report.md` contain the validation-cost-selected threshold, held-out metrics, bootstrap interval, baselines, and slices. Training data is synthetic and suitable only for a demonstration, not real fraud decisions. MLflow logs seed, config, Git SHA, metrics, and model artifacts when installed from `ml-fraud/requirements.txt`.

Latest recorded local evaluation on the supplied synthetic `transactions.csv` (10,000 rows; chronological 60/20/20; five seeds):

| Metric | Result | Notes |
|---|---:|---|
| PR-AUC | 0.839798 | Test-set five-model ensemble; bootstrap 95% CI 0.763268–0.898373 |
| Recall at 5% FPR | 0.907692 | Empirical held-out operating point |
| Value-weighted recall | 0.967973 | Fraud amount captured / total fraud amount |
| Brier score | 0.010983 | Isotonic calibrated probabilities |
| ECE | 0.007365 | 10 equal-width bins |

These are measured demo-data results, not claims about real fraud. The CI gate checks that PR-AUC is no worse than the prior-only dummy baseline. See [`eval/README.md`](eval/README.md) for fixture scope and [`docs/fraud-model-evaluation.md`](docs/fraud-model-evaluation.md) for the evaluation method and limits.

## Services and API

| Service | Port | Scope |
|---|---:|---|
| API Gateway | 8080 | Routing and JWT validation |
| Identity | 8081 | Registration, login, refresh rotation, logout, roles |
| Customers | 8082 | Customer profile and admin listing |
| Accounts | 8083 | Account, fixed deposits, loan applications |
| Transactions | 8084 | Transfers, history, statements, scheduled payments |
| Ledger | 8085 | Immutable double-entry journal and reconciliation |
| Fraud | 8086 | Risk alerts and analyst review |
| Notifications | 8087 | Kafka-driven notification inbox |
| Fraud ML | 8090 | FastAPI prediction and model metrics |

Main routes: `POST /api/v1/auth/register`, `/login`, `/refresh`, `/logout`; `GET/PUT /api/v1/customers/me`; `POST/GET /api/v1/accounts`; `POST/GET /api/v1/transfers` (supply `Idempotency-Key`); `GET /api/v1/statements/{accountId}`; `POST/GET /api/v1/scheduled-payments`; `POST /api/v1/fixed-deposits`; `POST/GET /api/v1/loans`; `GET /api/v1/ledger/accounts/{accountId}`, `POST /api/v1/ledger/reconcile`; `GET /api/v1/fraud/alerts`; `GET /api/v1/notifications`. The OpenAPI overview is in [`docs/openapi.yaml`](docs/openapi.yaml); request validation details are in each controller.

## Architecture and data safety

```mermaid
flowchart LR
  UI[Angular] --> GW[Spring Cloud Gateway]
  GW --> S[Identity · Customers · Accounts · Transactions · Ledger · Fraud · Notifications]
  S --> PG[(PostgreSQL / Flyway)]
  Transactions --> R[(Redis limits)]
  Transactions --> O[Outbox] --> K[(Kafka)] --> N[Notifications]
  Fraud --> ML[FastAPI / XGBoost]
  S --> M[Prometheus] --> G[Grafana]
```

Full source diagram: [`docs/architecture.mmd`](docs/architecture.mmd). Services use PostgreSQL `NUMERIC`, Java `BigDecimal`, database checks, pessimistic account locks in stable ID order, idempotency keys, hashed refresh tokens, role checks, and database-enforced append-only balanced journal entries. Account commands are idempotent by transfer ID, so a retried HTTP call cannot debit twice. The transaction service writes notification/fraud events to an outbox, and the publisher retries delivery. The services currently use separate databases in one PostgreSQL instance.

**Known consistency boundary:** balance updates, ledger posting, and the transfer row span services and are HTTP calls, not one distributed ACID transaction. This scaffold has an outbox for events and transfer idempotency, but does not yet implement a durable saga/compensation for every partial failure across account and ledger services. Treat this as an interview/demo project; do not use it to hold real customer funds. A production evolution should make the ledger the posting authority and implement a stateful transfer saga with idempotent debit/credit commands, recovery, and reconciliation before settlement.

Documented recovery behavior: [`docs/failure-recovery.md`](docs/failure-recovery.md).

## Build and verification

```powershell
mvn clean verify
Set-Location frontend; npm ci; npm run build
docker compose config --quiet
docker compose up --build
```

Run model evaluation and tests with `python eval/run_eval.py` and `python -m pytest --cov=app --cov=train --cov=run_eval`. MLflow uses a local SQLite tracking database (`mlflow.db`) and stores artifacts under `mlartifacts/`; start its UI with `mlflow ui --backend-store-uri sqlite:///mlflow.db`. Build and start the full stack with `docker compose up --build`; the MLflow tracking database and artifacts persist in the `mlruns` volume.

### k6 scenarios

Use dedicated funded test accounts; every transfer uses a unique idempotency key. These profiles are configured in the scripts, but results are only recorded after running them against a live local stack:

| Scenario | Load | Gate | Result |
|---|---:|---|---|
| `k6/transfers.js` | Ramp 50–200 VUs | p95 < 1,500 ms; errors < 1% | Not run in this environment; needs a valid token and funded test accounts |
| `k6/predict.js` | Ramp 50–200 VUs | p95 < 250 ms; errors < 1% | Not run in this environment |
| Transfer with ML unavailable | Ramp 50–200 VUs | All accepted responses route to REVIEW/HELD_FRAUD | Not run in this environment |

PowerShell commands (set the token and test account IDs first):

```powershell
$env:ACCESS_TOKEN = '<test access token>'
$env:DEBIT_ACCOUNT_ID = '<funded test account id>'
$env:CREDIT_ACCOUNT_ID = '<second test account id>'
k6 run k6/transfers.js
k6 run k6/predict.js
docker compose stop ml-fraud
$env:ML_DOWN = 'true'
k6 run k6/transfers.js
docker compose start ml-fraud
```

Summary JSON is written to `k6-transfer-summary.json` or `k6-predict-summary.json`. Prometheus is exposed on 9090 and Grafana on 3000 under the `obs` profile. Java metrics are at `/actuator/prometheus`; fraud prediction histograms and fallback counts are at `http://localhost:8090/prometheus`.

## Repository map

`services/` contains independently packaged Spring services; `libs/common/` holds shared money, JWT and API utilities; `frontend/` contains Angular UI; `ml-fraud/` contains training and inference; `eval/` contains reproducible golden sets, evaluator, and generated reports; `infra/` contains Compose, database bootstrap, containers, monitoring, and Kubernetes configuration; `k6/` contains transfer and prediction load scripts; `.github/workflows/ci.yml` runs Maven, Angular, model evaluation, coverage, scans, and Docker builds.

## Kubernetes

Compose is the supported complete local environment. Kubernetes deployment prerequisites and image build notes are in [`infra/k8s/README.md`](infra/k8s/README.md); there are no cluster manifests yet because an image registry and cluster target have not been selected.

## Security and operations

Never use the demo credentials or Compose defaults outside a private local environment. Supply strong secrets through a secret manager, terminate TLS at the ingress, restrict service-to-service network access, rotate credentials, back up PostgreSQL, and alert on failed/retried outbox events and reconciliation differences. Refresh tokens are rotated and stored hashed. Payment channels are simulated and no payment-rail credentials are present.


## Nova Assistant and customer analytics

The dashboard includes a six-month outflow chart derived from the signed-in customer's transfer feed and an authenticated, deterministic assistant. It is not an LLM: it can summarize only the caller's recorded balances, transfer activity and completed outflows; it will not initiate a payment. Redis limits the assistant to 20 requests per customer per minute. Audit records store the intent and a SHA-256 prompt hash, not raw chat text. No third-party model receives customer data. Account access for the assistant uses a token-protected internal account-service endpoint. API routes are listed in [`docs/openapi.yaml`](docs/openapi.yaml).

Java 25 verification: `mvn --batch-mode -q clean test-compile` compiled all reactor modules and their tests, and `mvn --batch-mode clean test` passed all 8 unit tests. Integration tests requiring Docker were not run by the `test` phase.
