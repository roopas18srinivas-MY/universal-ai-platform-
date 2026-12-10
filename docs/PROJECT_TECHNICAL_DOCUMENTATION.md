# Technical Documentation

## 1. Scope and implementation status

This document describes the code currently in this repository. It does not imply
that a remote host, paid AI service, or production environment has been configured.
The tested baseline is a local Windows development setup with Python 3.13, FastAPI,
SQLite, and a static browser frontend.

The source contains several optional AI settings, but the example environment sets
`LLM_PROVIDER=none`. Gemini-backed operations require a valid local provider
configuration. No API credentials belong in this document or in Git.

## 2. Architecture

```text
Browser (HTML/CSS/JavaScript)
  ├─ session.js: local token state and HTTP helper
  └─ page scripts: UI validation and API calls
          │ JSON or multipart HTTP
          ▼
FastAPI application (app/main.py)
  ├─ routers: authentication, profile, chatbot, documents, analysis,
  │           knowledge graph, campus, progress, video, voice
  ├─ dependencies: JWT authentication and SQLAlchemy sessions
  └─ services: business rules, extraction, analysis, persistence, Gemini client
          │
          ├─ SQLAlchemy → SQLite by default; schema changes via Alembic
          └─ local filesystem → uploaded documents, datasets, and rendered WebM
```

The API is authoritative for authorization. Frontend login redirects improve
navigation but do not replace backend token checks. The browser currently uses a
local API origin defined in `frontend/js/session.js`.

## 3. Backend organization

- `backend/app/api/` contains FastAPI routers and access-control dependencies.
- `backend/app/schemas/` defines Pydantic request and response models.
- `backend/app/models/` defines SQLAlchemy entities.
- `backend/app/services/` contains persistence and feature logic.
- `backend/app/core/` contains configuration, security, and shared helpers.
- `backend/app/utils/text_extraction.py` extracts supported document text and chunks
  it using the configured chunk size and overlap.
- `backend/alembic/` contains database revision scripts.
- `backend/tests/` contains the backend regression suite.

## 4. Data model

The model registry includes:

| Model/table group | Purpose |
|---|---|
| `users` | Account identity, password hash, active/admin flags |
| `user_profiles` | User profile, biography, and JSON preferences |
| `progress_records` | User-owned learning topics, status, and score |
| `chat_conversations`, `chat_messages` | User-owned conversation history |
| `documents`, `document_chunks` | Uploaded document metadata, extracted text, and chunks |
| `knowledge_graphs`, `knowledge_graph_nodes`, `knowledge_graph_edges` | Per-document persisted graph data |
| `analysis_datasets` | User-owned CSV/XLSX metadata and computed analysis |
| `campus_info`, `campus_departments`, `campus_announcements`, `campus_events` | Shared campus information and published content |
| `video_projects` | User-owned storyboard metadata and rendered-file reference |

User-owned records use user identifiers and route-level ownership filters. Campus
content is shared; write routes require the administrator flag. SQLite enables
foreign-key checks and WAL mode. Alembic, not application startup, is responsible
for schema migrations. The current checked-out database and migration head were
both `b7d14f8a309c` during this preparation.

## 5. Main API surface

FastAPI's generated `/openapi.json` is the authoritative source for every operation,
schema, and status code. The main route groups are:

| Route group | Representative operations |
|---|---|
| `/api/health` | Database/application health |
| `/api/auth` | `POST /signup`, `POST /login`, `GET /me` |
| `/api/profile` | `GET` and `PUT /me` |
| `/api/chatbot` | Create/list/read/delete conversations; append a message or request an AI chat turn |
| `/api/documents` | Upload/list/read/process/download/read text/list chunks/delete documents |
| `/api/documents/{id}/knowledge-graph` | Generate or retrieve a graph for an owned, processed document |
| `/api/analysis` | Upload/list datasets; preview, analysis, cleaning, charts, insights, questions, delete |
| `/api/campus` | Read shared info/departments/announcements/events; administrator content CRUD |
| `/api/progress` | User-owned progress record CRUD |
| `/api/video` | User-owned project create/list/read, rendered WebM upload/download, delete |
| `/api/voice` | Router diagnostics only; voice interaction is browser-side |

Protected operations use Bearer JWT authentication. Error responses are normalized
by the application handler. Successful login issues a token with an expiration
duration. Failed attempts are bounded in process memory; the current defaults are
five per account and thirty per client IP in a fifteen-minute window.

## 6. Document processing and knowledge graphs

The document endpoint validates an upload, assigns a server-side storage name,
extracts readable text, splits text into chunks, and persists the processing result.
Text extraction supports PDF, DOCX, TXT, CSV, and XLSX. Scanned PDFs have no OCR
fallback. Dataset analysis is a separate pipeline and accepts CSV and XLSX.

Knowledge graph generation uses Gemini structured output when configured. The
service validates entity/relationship references and checks supplied evidence
against the processed source before persistence. Graph generation is cached per
document unless a caller explicitly requests regeneration.

**RAG status:** document chunks and RAG-related settings exist, but repository code
does not currently implement retrieval/vector search for chatbot turns. The
chatbot service supplies saved chat history to Gemini; it does not retrieve the
user's document chunks. Do not describe the current chatbot as end-to-end RAG.

## 7. Data analysis

The dataset service parses CSV and XLSX without requiring Pandas. It records
metadata, computes missing values, numeric and categorical summaries, duplicate
counts, correlations, outlier indicators, and chart-ready series. The service
limits data to 50,000 rows and 50 columns; the effective upload limit is the lower
of the configured upload maximum and the analysis hard limit. XLSX parsing reads
the first worksheet.

Chart responses support bar, line, pie, histogram, scatter, and heatmap types.
AI-assisted questions use computed dataset context and require Gemini; unsupported
evidence is rejected rather than being presented as a verified statistic.

## 8. Other modules and their boundaries

- **Chatbot:** saves conversations and messages, and can request Gemini responses.
  If the provider is not configured, AI turns return a safe service error; plain
  conversation persistence remains available.
- **Campus:** stores shared campus information, departments, announcements, and
  events. Administrator routes are protected. No real-time room, invitation, or
  campus messaging API is present.
- **Progress/dashboard:** progress CRUD is persisted per user. Dashboard and report
  counts are derived from available account APIs; unavailable collections are not
  represented as fabricated values.
- **Voice:** speech recognition/synthesis uses browser APIs and permissions.
  Recognized text is sent through the chatbot client. The FastAPI voice router is
  diagnostic-only.
- **Video:** storyboard text is generated from a fixed template. The browser
  produces a recording using supported media APIs; the backend validates and stores
  WebM uploads up to 50 MiB. This is not AI text-to-video generation.

## 9. Configuration and secrets

`backend/.env.example` contains development defaults and empty credential fields.
Copy it to `backend/.env` only for local configuration. The `.env` file is ignored
by Git and must never be pasted into issues, documentation, screenshots, or commits.

Important settings include:

- `ENVIRONMENT`, `DEBUG`, `SECRET_KEY`
- `DATABASE_URL`
- `BACKEND_HOST`, `BACKEND_PORT`, `BACKEND_RELOAD`
- `ENABLE_DOCS`, `CORS_ORIGINS`
- `LLM_PROVIDER`, `LLM_MODEL`, `GOOGLE_API_KEY`
- `UPLOAD_DIR`, `MAX_UPLOAD_SIZE_MB`
- RAG chunk-size and overlap settings

Production configuration validation requires a non-debug production mode, a private
secret key of at least 32 characters, and non-wildcard CORS origins. The example
defaults are for local development and are not production values.

## 10. Dependency management

- `backend/requirements.in` pins direct runtime dependencies.
- `backend/requirements.txt` is the generated, exact-version SHA-256 lock used for
  runtime installation.
- `backend/requirements-dev.in` and `backend/requirements-dev.txt` keep test and
  audit tools separate from the runtime set.

Install the base lock first, then the development lock when running tests. When
updating dependencies, change the relevant `.in` file, regenerate the corresponding
lock with `pip-tools`, review the diff, run the tests and `pip-audit`, and commit
both input and generated lock files together.

## 11. Local operation and deployment

The exact Windows PowerShell setup and startup commands are in the root
[README](../README.md). Local services use:

- Frontend: `http://127.0.0.1:5501`
- Backend: `http://127.0.0.1:8000`
- Health: `http://127.0.0.1:8000/api/health`
- Swagger: `http://127.0.0.1:8000/docs` when docs are enabled

No hosting provider or production deployment is configured. The application stores
SQLite data and uploads on local disk. A host must provide durable storage or the
application must be adapted to a managed database and object store. The frontend
API origin and CORS allowlist must also be set for the deployed domains. No
deployment URL should be claimed until these behaviors are tested on that host.

## 12. Verification notes

Run the backend tests, dependency audit, JavaScript syntax checks, and migration
inspection using the commands in the root README. Browser speech and MediaRecorder
behavior depends on browser/device support and permissions. AI-backed behavior
should be tested only after intentionally configuring a provider; this documentation
does not claim that a live provider request was made.

### Local verification snapshot (2026-12-10)

- Runtime and development locks both installed in a fresh temporary Python 3.13
  environment using `--require-hashes`.
- `pip check`: no broken requirements.
- Backend test suite: **36 passed**.
- `pip-audit --strict -r requirements.txt`: no known vulnerabilities reported.
- All 16 frontend JavaScript files passed `node --check`.
- Local `/api/health`, `/docs`, and `/openapi.json`: HTTP 200.
- Alembic database revision matched the single head, `b7d14f8a309c`.
- SQLite `PRAGMA integrity_check` returned `ok`; `PRAGMA foreign_key_check` returned
  no violations.
- No production deployment or live AI-provider request was performed.
