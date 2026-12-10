# Project Presentation and Demonstration Guide

Use this outline for a technical academic presentation. Capture screenshots from
the running local application; do not use fabricated results or expose account
data, access tokens, or provider credentials.

## Suggested presentation outline

### Slide 1 — Title

- Universal AI Knowledge & Intelligence Platform
- Presenter and institution details only if supplied by the project team
- One-sentence summary: an authenticated learning workspace with document,
  dataset, campus, and progress tools

### Slide 2 — Problem statement

- Learning resources and study workflows are often spread across separate tools.
- Students need a place to organize documents, inspect structured data, and track
  their own learning activity.
- AI output must be distinguished from computed or source-supported information.

### Slide 3 — Objectives and scope

- Provide authenticated, user-scoped learning features.
- Process common study documents and CSV/XLSX datasets.
- Keep optional AI features configurable rather than requiring credentials to run
  the local application.
- Present implemented limitations accurately.

### Slide 4 — Architecture

Show the browser frontend → FastAPI routers/services → SQLAlchemy/Alembic → SQLite
and local uploads flow. Include Gemini as an optional external provider, not as a
required dependency for startup.

### Slide 5 — Technology stack

- Python 3.13, FastAPI, Pydantic, SQLAlchemy, Alembic, SQLite
- HTML, CSS, JavaScript
- Optional Google Gemini client
- Browser APIs for speech and rendered video

### Slide 6 — Core data workflows

- Signup/login and JWT-protected requests.
- Document upload → extraction → chunk persistence → optional knowledge graph.
- CSV/XLSX upload → statistics and chart-ready data.
- Progress records and profile preferences are associated with the signed-in user.

### Slide 7 — AI and knowledge graphs

- Explain that Gemini is optional and configured outside source control.
- Explain the graph's source quote/evidence checks.
- State clearly that document chunks are stored but vector retrieval is not yet
  connected to chatbot turns; do not claim complete RAG.

### Slide 8 — Demonstration

Follow the sequence below. Use a disposable demo account and non-sensitive sample
files.

### Slide 9 — Testing and security

- Show the actual backend test output and dependency audit output from the final
  run.
- Explain account ownership checks, safe upload names, ignored local data, and
  secret handling.
- Do not show `.env`, secrets, real user records, or tokens.

### Slide 10 — Limitations and future work

- Complete and test end-to-end RAG retrieval.
- Add OCR only if a suitable, verified OCR design is selected.
- Use shared rate-limit storage for multi-worker deployment.
- Configure durable database and file storage before cloud deployment.
- Add real-time campus collaboration or AI video only as future scoped work.

## Local demonstration workflow

1. Start the backend and static frontend using the commands in the root README.
2. Open the registration or login page and use a disposable local account.
3. Open the dashboard and profile pages; show only data created for the demo.
4. Create a chatbot conversation. Show AI replies only if a provider is configured
   and a deliberate provider request is approved.
5. Upload a small, non-sensitive TXT, PDF, DOCX, CSV, or XLSX document; show its
   processing status and extracted text.
6. If Gemini is configured, request the document knowledge graph and show the
   entity/relationship evidence. Otherwise explain that generation is unavailable.
7. Upload a small synthetic CSV or XLSX dataset; show preview, analysis, and chart
   data. Ask an AI question only when provider access is configured.
8. Show campus information and progress records available in the local database.
9. Demonstrate voice only in a supported browser after granting microphone access.
10. Demonstrate video only in a browser with MediaRecorder support; describe it as
    template storyboard plus browser recording, not generated AI footage.
11. Open `/docs` to show the generated API schema if it is enabled.

## Screenshot checklist

Capture these from the actual application if needed for slides:

- Login or registration screen with no personal information.
- Dashboard with clearly identified demo data.
- Document list and successful processing status for a sample document.
- Knowledge graph output with source evidence, if Gemini is configured.
- Dataset preview and a chart from the synthetic sample dataset.
- Campus information and progress pages.
- Voice interface showing browser support/permission state without recording private
  speech.
- Video storyboard and rendered playback, if tested on the presentation device.
- Swagger UI route overview.

Do not substitute mock screenshots for features that are unavailable in the current
environment. Mark any screenshot that depends on a provider or browser permission.

## Presenter notes

- The `.env.example` default leaves AI disabled. Do not display or share the real
  local `.env`.
- A successful local API health check is not proof of a public deployment.
- The current checked-out database is local SQLite; preserve it and do not reset it
  for a demo.
- Report the exact test output from the final verification run; do not estimate
  accuracy or performance without measurements.
- Contributor names, institutional affiliation, and project scores were not supplied
  here; add them only when confirmed by the team.
