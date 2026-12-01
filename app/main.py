import json
import os
import sqlite3
from contextlib import asynccontextmanager, closing
from pathlib import Path
from typing import Annotated, AsyncIterator, Literal

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, StringConstraints, field_validator


ReferralStatus = Literal["needs_information", "ready_to_schedule", "scheduled", "closed"]
SEED_PATH = Path(__file__).resolve().parents[1] / "data" / "referrals.json"
DEFAULT_DATABASE_PATH = SEED_PATH.with_suffix(".sqlite3")

INSERT_REFERRAL = """
    INSERT INTO referrals (referral_id, demo_patient_id, source_clinic,
                           destination_service, reason, status)
    VALUES (:referral_id, :demo_patient_id, :source_clinic,
            :destination_service, :reason, :status)
    ON CONFLICT (referral_id) DO NOTHING
"""


class ReferralIntake(BaseModel):
    referral_id: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
    demo_patient_id: str
    source_clinic: str
    destination_service: str
    reason: str | None = None

    @field_validator("demo_patient_id", "source_clinic", "destination_service")
    @classmethod
    def require_nonblank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Must not be blank")
        return value


class Referral(BaseModel):
    referral_id: str
    demo_patient_id: str
    source_clinic: str
    destination_service: str
    reason: str | None
    status: ReferralStatus


def initialize_database(database_path: Path) -> None:
    with SEED_PATH.open(encoding="utf-8") as seed_file:
        seed = [Referral.model_validate(record).model_dump() for record in json.load(seed_file)]

    with closing(sqlite3.connect(database_path)) as connection, connection:
        connection.execute("BEGIN")
        connection.execute("""
            CREATE TABLE IF NOT EXISTS referrals (
                referral_id TEXT PRIMARY KEY NOT NULL,
                demo_patient_id TEXT NOT NULL,
                source_clinic TEXT NOT NULL,
                destination_service TEXT NOT NULL,
                reason TEXT,
                status TEXT NOT NULL
            )
        """)
        connection.executemany(INSERT_REFERRAL, seed)


def create_app(database_path: str | Path | None = None) -> FastAPI:
    if database_path is None:
        database_path = os.environ.get("REFERRAL_DB_PATH", DEFAULT_DATABASE_PATH)
    database_path = Path(database_path).resolve()

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        initialize_database(database_path)
        yield

    app = FastAPI(
        title="Outpatient Referral Tracker",
        description="Local portfolio prototype with fictional referrals.",
        lifespan=lifespan,
    )

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/referrals", response_model=list[Referral])
    def list_referrals(status: ReferralStatus | None = None) -> list[Referral]:
        query = """
            SELECT referral_id, demo_patient_id, source_clinic, destination_service, reason, status
            FROM referrals
        """
        parameters = ()
        if status is not None:
            query += " WHERE status = ?"
            parameters = (status,)
        query += " ORDER BY rowid"

        with closing(sqlite3.connect(database_path)) as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(query, parameters).fetchall()
        return [Referral.model_validate(dict(row)) for row in rows]

    @app.post(
        "/referrals",
        response_model=Referral,
        status_code=201,
        responses={409: {"description": "Referral ID already exists"}},
    )
    def create_referral(intake: ReferralIntake) -> Referral:
        reason = intake.reason if intake.reason and intake.reason.strip() else None
        status = "ready_to_schedule" if reason is not None else "needs_information"
        referral = Referral.model_validate({**intake.model_dump(), "reason": reason, "status": status})

        with closing(sqlite3.connect(database_path)) as connection, connection:
            cursor = connection.execute(INSERT_REFERRAL, referral.model_dump())
            if cursor.rowcount == 0:
                raise HTTPException(
                    status_code=409,
                    detail={"referral_id": referral.referral_id, "message": "Referral ID already exists"},
                )
        return referral

    return app


app = create_app()
