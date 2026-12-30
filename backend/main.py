import os
from pathlib import Path

import psycopg
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

project_root = Path(__file__).resolve().parents[1]
load_dotenv(project_root / ".env")

app = FastAPI(title="StormShield API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_methods=["GET"],
    allow_headers=["*"],
)


def connect_to_database():
    required_settings = [
        "POSTGRES_DB",
        "POSTGRES_USER",
        "POSTGRES_PASSWORD",
    ]
    missing = [name for name in required_settings if not os.getenv(name)]
    if missing:
        raise RuntimeError("Database settings are missing from the root .env file")

    return psycopg.connect(
        host="127.0.0.1",
        port=5433,
        dbname=os.environ["POSTGRES_DB"],
        user=os.environ["POSTGRES_USER"],
        password=os.environ["POSTGRES_PASSWORD"],
    )


@app.get("/health")
def health_check():
    return {"status": "ok"}


@app.get("/api/portfolio/summary")
def portfolio_summary():
    try:
        with connect_to_database() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT
                        COUNT(*),
                        COALESCE(SUM(sum_insured_usd), 0)::double precision
                    FROM properties
                    """
                )
                property_count, total_insured_usd = cursor.fetchone()
    except Exception as error:
        raise HTTPException(
            status_code=503,
            detail="Could not read the portfolio from the database",
        ) from error

    return {
        "property_count": property_count,
        "total_insured_usd": total_insured_usd,
    }