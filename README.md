# Fidelia

Fidelia turns everyday sales at neighbourhood shops into proof: a verified business history that the merchant owns and, with consent, can take to a licensed lender. It starts in Abidjan with merchant sales recording, loyalty and QR payments, then connects merchants and customers to licensed partners for digital tontines, savings and credit. Fidelia never holds funds or lends.

This repository holds the server, the customer app, the merchant app and the web installer (formerly the separate `djassa-BE`, `djassa-App-user`, `djassa-App-retailer` and `djassa-installer` repositories, with their history).

## Start here

- [Concept](https://github.com/giss1408/fidelia-docs/blob/main/docs/business/CONCEPT.md): what Fidelia is, for whom, and how to explain it to each audience.
- [Market](https://github.com/giss1408/fidelia-docs/blob/main/docs/business/MARKET.md): sourced figures, regulation and positioning.
- [Business model](https://github.com/giss1408/fidelia-docs/blob/main/docs/business/BUSINESS-MODEL.md): how the project creates and earns value.
- [Partners](https://github.com/giss1408/fidelia-docs/blob/main/docs/business/PARTNERS.md): who to contact and what to ask.
- [Roadmap](https://github.com/giss1408/fidelia-docs/blob/main/docs/business/ROADMAP.md): where we stand, phases and validation gates.
- [Technical guide](https://github.com/giss1408/fidelia-docs/blob/main/docs/technical/TECHNICAL-GUIDE.md): local development, deployment, and technical boundaries.
- [Contributing](CONTRIBUTING.md): branches, tests, security, and pull requests.
- [Documentation index](https://github.com/giss1408/fidelia-docs/blob/main/docs/README.md): complete product and technical documentation map.

## Repository structure

| Directory | Purpose |
|---|---|
| `apps/customer/` | Flutter customer app (release tags `customer-v*`) |
| `apps/retailer/` | Flutter merchant app (release tags `retailer-v*`) |
| `apps/installer/` | Web admin (React/Vite, Render static site) |
| `backend-api/` | FastAPI API, PostgreSQL models, Celery worker, migrations, and tests |
| `Architecture/` | Target architecture, security, Kubernetes, and secret-management guidance |
| `docs/` | English product and technical decision documents plus source research |
| `monitoring/` | Prometheus, Grafana, Alertmanager, and exporter configuration |
| `skills/` | Contributor guidance, implementation patterns, and templates |

## Backend quick start

```bash
cd backend-api
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
docker compose -f docker-compose.dev.yml up -d db redis
export DATABASE_URL=postgresql+asyncpg://fidelia:fidelia@127.0.0.1:5432/fidelia
alembic -c alembic.ini upgrade head
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Run tests with `pytest -q`. Run the Celery worker separately as described in [TECHNICAL-GUIDE.md](https://github.com/giss1408/fidelia-docs/blob/main/docs/technical/TECHNICAL-GUIDE.md).

## VPS test deployment

For a disposable Ubuntu test server, use:

```bash
cd backend-api
./deploy-vps-test.sh
```

See [VPS-TEST-SERVER.md](https://github.com/giss1408/fidelia-docs/blob/main/docs/technical/VPS-TEST-SERVER.md) for firewall, SSH, secrets, migration, and access guidance.

## Jenkins CI/CD

The root [Jenkinsfile](Jenkinsfile) validates the source, builds the backend image, runs tests and migrations, creates an SBOM, scans the image with Trivy, and optionally publishes or deploys it.

Configure these Jenkins credentials before enabling deployment:

- `fidelia-container-registry-url`: secret text containing the registry hostname.
- `fidelia-container-registry`: username/password for the registry.
- `fidelia-vps-ssh`: SSH private key for the test VPS.
- `fidelia-vps-host`: secret text containing the VPS hostname.
- `fidelia-vps-user`: secret text containing the VPS deployment username.
- `fidelia-kubeconfig`: secret file for the Kubernetes deployment context.

The Jenkins agent must provide Docker, Python 3, `syft`, `trivy`, and `kubectl` when Kubernetes deployment is enabled. Kubernetes deployment requires `PUBLISH_IMAGE=true` and a `main` or `master` build. VPS test deployment is limited to the `integration` branch.

## Security status

This repository is a prototype and is not ready for production financial traffic. Authentication, authorization, payment reconciliation, secret management, backups, and regulatory controls require further work. Read [SECURITY.md](Architecture/SECURITY.md) before exposing any service.

## Contributor guidance

See [skills/README.md](skills/README.md) for research, writing, translation, technical reproducibility, and implementation guidance.