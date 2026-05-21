# Welbody Backend

A concise FastAPI backend for the Welbody clinical system. Provides REST APIs for patients, prescriptions, labs, inventory, pharmacy, triage, nursing, users, and admin utilities.

## Features

- Modular FastAPI routes organized by domain (patients, pharmacy, lab, etc.)
- SQLAlchemy models with Alembic migrations
- Service layer and data schemas for clean separation
- JWT-based auth, audit logging, and utilities

## Tech

- Python 3.10+
- FastAPI, SQLAlchemy, Alembic, Uvicorn
- See `requirements.txt` for full dependency list

## Quickstart

1. Create and activate a virtual environment

   - Windows (PowerShell):
     ```powershell
     python -m venv .venv
     .venv\Scripts\Activate.ps1
     ```

   - macOS / Linux:
     ```bash
     python -m venv .venv
     source .venv/bin/activate
     ```

2. Install dependencies

```bash
pip install -r requirements.txt
```

3. Set required environment variables (example)

```bash
# Example (Unix)
export DATABASE_URL=postgresql://user:pass@localhost/welbody
export SECRET_KEY=your-secret

# Example (Windows PowerShell)
$env:DATABASE_URL = 'postgresql://user:pass@localhost/welbody'
$env:SECRET_KEY = 'your-secret'
```

4. Apply database migrations

```bash
alembic upgrade head
```

5. Run the development server

```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

## Structure

- `app/` — FastAPI app, routers (`app/api`), services, models, schemas
- `migrations/` — Alembic migration scripts
- `requirements.txt` — Python dependencies

## Contributing

Open issues or PRs. Run linters and tests (if present) before submitting.

## License

See `LICENSE` if included; otherwise add a license of your choice.
