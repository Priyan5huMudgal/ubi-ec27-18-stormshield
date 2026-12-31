\# StormShield 



StormShield is a demonstration property catastrophe exposure dashboard. It combines historical NOAA storm-event data, county-level hazard scores, a synthetic property portfolio, and a human-reviewed renewal workflow.



> \*\*Demonstration only:\*\* Portfolio and renewal records are synthetic. Hazard scores are relative comparisons based on historical events; they are not probabilities of loss or predictions. The underwriting guidance is student-created demo guidance, not company policy. A senior human reviewer makes the final renewal decision.



\## Project stack



\- React and Vite frontend

\- FastAPI backend

\- PostgreSQL with pgvector, running in Docker

\- NOAA Storm Events data for 2016–2025

\- Python data preparation and hazard-scoring pipelines

\- Sentence Transformers for guideline retrieval

\- Ollama for local AI-assisted renewal summaries

\- GitHub Actions for Python tests and coverage



\## Repository layout



```text

ai/                 Guideline indexing and renewal-review agent

backend/            FastAPI API and demo-user setup

data/raw/noaa/      Downloaded NOAA source files (not committed)

data/processed/     Generated Silver, Gold, and database-import files

docs/               Demonstration underwriting guidance

frontend/           React and Vite application

infra/              PostgreSQL schemas and initialization SQL

pipelines/          Data preparation and scoring scripts

tests/              Python unit tests

.github/workflows/  GitHub Actions workflow

