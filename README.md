[![Backend CI/CD](https://github.com/software-students-fall2026/final-project-Team1.1/actions/workflows/backend.yml/badge.svg?branch=main)](https://github.com/software-students-fall2026/final-project-Team1.1/actions/workflows/backend.yml)
[![Frontend CI/CD](https://github.com/software-students-fall2026/final-project-Team1.1/actions/workflows/frontend.yml/badge.svg?branch=main)](https://github.com/software-students-fall2026/final-project-Team1.1/actions/workflows/frontend.yml)

# NYU DormMarket
A campus marketplace for students to browse, buy, and sell dorm essentials. It includes a Flask frontend, a Flask API backend, and MongoDB.

## Team

- [Ben](https://github.com/benzaslavsky)
- [Scott](https://github.com/jk8308-jpg)
- [Kathy](https://github.com/lkykathy)
- [Tyler](https://github.com/uwtz)
- [Andy Chi](https://github.com/ac11238)


## Container images
- [Backend image](https://hub.docker.com/r/uwtz/dorm-market-backend)
- [Frontend image](https://hub.docker.com/r/uwtz/dorm-market-frontend)

## Run locally

Install Docker with Docker Compose. Copy `.env.example` to `.env`:

```sh
# macOS/Linux
cp .env.example .env
```

```powershell
# Windows PowerShell
Copy-Item .env.example .env
```

Replace `SECRET_KEY` with a strong random value. `MONGO_DB` and `FRONTEND_PORT` have defaults; SMTP settings are optional and only needed to send password-reset emails. Then run:

```sh
docker compose up --build
```

Open [http://127.0.0.1:5001](http://127.0.0.1:5001). Stop the services with `docker compose down`. MongoDB starts empty; no starter data import is needed.

## Tests

Create and activate a virtual environment:

```sh
# macOS/Linux
python3 -m venv .venv
source .venv/bin/activate
```

```powershell
# Windows PowerShell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

Then run:

```sh
python -m pip install -r backend/requirements-dev.txt -r frontend/requirements-dev.txt
python -m pytest backend/tests frontend/tests
```

## Deployment secrets

For GitHub Actions publishing and DigitalOcean deployment, add repository secrets named `DOCKERHUB_USERNAME`, `DOCKERHUB_TOKEN` (Repo Read & Write), `DROPLET_HOST`, `DROPLET_USER`, `DROPLET_SSH_KEY`, and `SECRET_KEY`. Authorize the SSH key's public key on the Droplet.

