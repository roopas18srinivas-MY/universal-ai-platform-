# Universal AI Knowledge & Intelligence Platform

An educational web application that brings account profiles, document processing,
dataset analysis, campus information, learning progress, and optional AI assistance
together behind a FastAPI API and a static HTML/CSS/JavaScript frontend.

> **Project status:** this repository is prepared for local demonstration and
> academic review. A public production deployment has not been performed or
> verified. See [Deployment readiness](#deployment-readiness) and
> [Known limitations](#known-limitations).

## Problem and objectives

Students often use separate tools to manage learning material, ask questions,
inspect datasets, and track study progress. This project provides one authenticated
workspace for those tasks. Its objectives are to:

- Keep each user's profile, conversations, documents, datasets, and progress scoped
  to that account.
- Extract text from common study documents and retain document chunks.
- Provide factual dataset summaries and chart-ready data.
- Offer optional Gemini-backed chat, dataset questions, and document knowledge
  graphs when a provider is configured.
- Provide campus content and browser-based voice/video demonstrations.

## Features

- **Authentication and profile:** signup, login, JWT-protected routes, profile and
  preferences storage.
- **Chatbot:** persists conversations and messages; AI replies require a configured
  supported provider.
- **Documents:** authenticated upload, text extraction for PDF, DOCX, TXT, CSV, and
  XLSX, processing status, chunk storage, text retrieval, download, and deletion.
- **Knowledge graphs:** persists document entities and relationships with supporting
  source text; generation requires Gemini.
- **Data analysis:** CSV and XLSX upload, preview, cleaning indicators, statistics,
  insights, and chart data. Dataset questions require Gemini.
- **Campus:** persistent campus information, departments, announcements, and
  events. Content editing is administrator-only.
- **Progress and dashboard:** user-scoped learning records and account activity
  summaries.
- **Voice:** browser speech recognition and speech synthesis where supported;
  recognized text can be sent through the chatbot.
- **Video:** template-based lesson storyboards and authenticated storage of browser
  rendered WebM video.

## Technology and architecture

- Python 3.13, FastAPI, Pydantic, SQLAlchemy, Alembic, and SQLite by default.
- Static HTML, CSS, and JavaScript frontend; there is no frontend build step or
  required npm dependency installation.
- Optional Gemini integration through the existing Google Gen AI client.
- Browser UI → JSON/multipart HTTP → authenticated FastAPI routers → services →
  SQLAlchemy models → SQLite and local file storage.

## Repository layout

```text
backend/
  alembic/                 Database migration scripts
  app/api/                 FastAPI route modules
  app/core/                Settings, security, and shared application helpers
  app/database/            SQLAlchemy engine and database health checks
  app/models/              Database models
  app/schemas/             Pydantic request and response schemas
  app/services/            Business logic and provider integration
  app/utils/               Document extraction and chunking
  data/                    Local database and vector-store path (ignored by Git)
  uploads/                 Local uploaded files (ignored by Git)
  tests/                   Backend tests
  requirements.in          Pinned direct runtime dependencies
  requirements.txt         Generated hash-locked runtime dependencies
  requirements-dev.in      Test dependency input, constrained by runtime lock
  requirements-dev.txt     Generated hash-locked test dependencies
  .env.example             Safe configuration template
frontend/
  *.html                   Application pages
  css/                     Shared styles
  js/                      Page logic and API helpers
docs/
  PROJECT_TECHNICAL_DOCUMENTATION.md
  PROJECT_PRESENTATION.md
```

## Local setup (Windows PowerShell)

Open a PowerShell terminal at the repository root. If a virtual environment already
exists, keep using it rather than recreating it.

```powershell
# Only when the project venv does not already exist:
py -3.13 -m venv venv

.\venv\Scripts\python.exe -m pip install --require-hashes -r backend\requirements.txt
.\venv\Scripts\python.exe -m pip install --require-hashes -r backend\requirements-dev.txt

# Create a local configuration only if one does not already exist.
if (-not (Test-Path backend\.env)) {
    Copy-Item backend\.env.example backend\.env
}
```

The template defaults to local development with AI disabled. Configure any provider
credentials only in the untracked `backend\.env` file. Do not copy real credentials
into source files, documentation, screenshots, or GitHub.

### Database and backend

Use a separate PowerShell window opened at the repository root:

```powershell
Set-Location backend
..\venv\Scripts\python.exe -m alembic current
..\venv\Scripts\python.exe -m alembic upgrade head
..\venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Back up any existing database before running migrations. Migrations are additive;
do not delete or recreate a database containing user data.

### Frontend

Use another PowerShell window opened at the repository root:

```powershell
Set-Location frontend
..\venv\Scripts\python.exe -m http.server 5501 --bind 127.0.0.1
```

Open `http://127.0.0.1:5501/` in a browser. The frontend currently uses
`http://127.0.0.1:8000` as its API origin. The local CORS defaults include port
5501.

### API documentation and health

- Health: `http://127.0.0.1:8000/api/health`
- Swagger UI: `http://127.0.0.1:8000/docs`
- OpenAPI JSON: `http://127.0.0.1:8000/openapi.json`

API documentation is controlled by `ENABLE_DOCS`; disable it for deployments where
public interactive API documentation is not wanted.

## Testing

From a PowerShell window opened at the repository root:

```powershell
Set-Location backend
..\venv\Scripts\python.exe -m pytest -q
..\venv\Scripts\python.exe -m pip_audit --strict -r requirements.txt
```

The runtime lock is installed with `--require-hashes`. Test tooling is kept in the
separate development lock so it is not installed in the production runtime.

Verification snapshot from 2026-12-10: both locks installed in a fresh temporary
Python 3.13 environment with hash enforcement; `pip check` passed; **36 backend
tests passed**; `pip-audit` reported no known vulnerabilities; and all 16 frontend
JavaScript files passed `node --check`. Local `/api/health`, `/docs`, and
`/openapi.json` returned HTTP 200. These checks do not represent a public deployment
or a live Gemini request.

## API overview

The full route list, methods, schemas, and security requirements are generated by
FastAPI at `/docs` and `/openapi.json`. Main route groups include:

- `/api/auth` — signup, login, current account.
- `/api/profile` — authenticated profile and preferences.
- `/api/chatbot` — user-owned conversations and chat turns.
- `/api/documents` — document lifecycle, extracted text, chunks, and knowledge graph.
- `/api/analysis` — dataset upload, preview, analysis, charts, insights, and questions.
- `/api/campus` — campus content and administrator routes.
- `/api/progress` — user-owned learning progress records.
- `/api/video` — user-owned storyboard projects and WebM files.
- `/api/voice` — diagnostic routes; browser speech features are implemented in the
  frontend.

## Deployment readiness

No hosting provider has been selected and no public deployment has been completed.
For a real deployment, at minimum:

1. Use `ENVIRONMENT=production`, `DEBUG=false`, a strong private `SECRET_KEY`, and
   exact frontend origins in `CORS_ORIGINS`.
2. Set `ENABLE_DOCS=false` unless public API docs are intentionally required.
3. Configure `BACKEND_HOST` and the frontend API origin for the target host. The
   frontend API origin is currently a source constant in `frontend/js/session.js`.
4. Provide durable database and upload storage. The current default is local SQLite
   plus local disk files; ephemeral or multi-instance hosting is not suitable without
   a persistence plan.
5. Configure a supported AI provider only if AI-backed endpoints are needed.
6. Test the actual deployed health check, authentication, CORS, file persistence, and
   provider behavior before claiming deployment success.

Do not push or deploy until the working tree has been reviewed and the owner has
explicitly approved those operations.

## Known limitations

- The example configuration uses `LLM_PROVIDER=none`. Gemini-backed responses,
  dataset questions, and knowledge graph generation are unavailable until Gemini
  is configured. No live provider request is implied by this repository.
- Document text chunks are stored, but a document-retrieval/vector-search path is
  not connected to chatbot responses; end-to-end RAG is not yet implemented.
- Scanned PDFs require OCR, which is not included.
- Campus APIs cover informational content and administrator editing; they do not
  provide a real-time campus chat or invitation service.
- Voice recognition depends on browser support and permissions; the backend voice
  router is currently diagnostic-only.
- Video storyboards are templates, not AI-generated lessons. Rendering is performed
  in the browser and the backend accepts WebM uploads up to its configured limit.
- Login throttling is in process memory. Limits reset on restart and are not shared
  across multiple application workers.
- The frontend API origin is hardcoded for local use and must be adapted before
  hosting frontend and backend separately.

## Contributors

Contributor names were not supplied in the project materials. See Git history for
repository authorship; no names are inferred here.
