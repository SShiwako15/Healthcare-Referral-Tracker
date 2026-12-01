import unittest
from contextlib import asynccontextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import AsyncIterator

from httpx import ASGITransport, AsyncClient

from app.main import create_app


COMPLETE_REFERRAL = {
    "referral_id": "DEMO-004",
    "demo_patient_id": "EXAMPLE-104",
    "source_clinic": "Demo Primary Care C",
    "destination_service": "Physical Therapy",
    "reason": "Initial consultation",
}


@asynccontextmanager
async def start_api(database_path: Path) -> AsyncIterator[AsyncClient]:
    app = create_app(database_path)
    async with app.router.lifespan_context(app), AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        yield client


class ReferralApiTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        temp_dir = self.enterContext(TemporaryDirectory())
        self.client = await self.enterAsyncContext(start_api(Path(temp_dir) / "referrals.sqlite3"))

    async def test_reports_health(self) -> None:
        response = await self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})

    async def test_lists_seed_referrals(self) -> None:
        response = await self.client.get("/referrals")
        self.assertEqual(response.status_code, 200)
        referral_ids = [row["referral_id"] for row in response.json()]
        self.assertEqual(referral_ids, ["DEMO-001", "DEMO-002", "DEMO-003"])

    async def test_filters_referrals_requiring_information(self) -> None:
        response = await self.client.get("/referrals", params={"status": "needs_information"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()), 1)
        self.assertEqual(response.json()[0]["referral_id"], "DEMO-001")

    async def test_rejects_unknown_status(self) -> None:
        response = await self.client.get("/referrals", params={"status": "invalid"})
        self.assertEqual(response.status_code, 422)

    async def test_ac01_complete_intake_enters_ready_queue(self) -> None:
        payload = COMPLETE_REFERRAL | {"referral_id": "  DEMO-004  ", "status": "scheduled"}
        response = await self.client.post("/referrals", json=payload)
        self.assertEqual(response.status_code, 201)
        expected = COMPLETE_REFERRAL | {"status": "ready_to_schedule"}
        self.assertEqual(response.json(), expected)

        response = await self.client.get("/referrals", params={"status": "ready_to_schedule"})
        self.assertEqual(response.status_code, 200)
        self.assertIn(expected, response.json())

    async def test_ac02_missing_or_blank_reason_enters_needs_information_queue(self) -> None:
        for index, reason_field in enumerate(({}, {"reason": None}, {"reason": " \t "}), start=1):
            with self.subTest(reason_field=reason_field):
                referral_id = f"DEMO-INCOMPLETE-{index}"
                payload = COMPLETE_REFERRAL | {"referral_id": referral_id, "status": "ready_to_schedule"}
                del payload["reason"]
                response = await self.client.post("/referrals", json=payload | reason_field)
                self.assertEqual(response.status_code, 201)
                expected = payload | {"reason": None, "status": "needs_information"}
                self.assertEqual(response.json(), expected)

                incomplete = await self.client.get("/referrals", params={"status": "needs_information"})
                ready = await self.client.get("/referrals", params={"status": "ready_to_schedule"})
                self.assertEqual(incomplete.status_code, 200)
                self.assertEqual(ready.status_code, 200)
                self.assertIn(expected, incomplete.json())
                self.assertNotIn(referral_id, [row["referral_id"] for row in ready.json()])

    async def test_ac03_duplicate_id_preserves_existing_record(self) -> None:
        original_queue = (await self.client.get("/referrals")).json()
        for referral_id in ("DEMO-001", " \tDEMO-001  "):
            with self.subTest(referral_id=referral_id):
                response = await self.client.post(
                    "/referrals", json=COMPLETE_REFERRAL | {"referral_id": referral_id}
                )
                self.assertEqual(response.status_code, 409)
                self.assertEqual(response.json()["detail"]["referral_id"], "DEMO-001")
                self.assertEqual((await self.client.get("/referrals")).json(), original_queue)

    async def test_invalid_intake_preserves_existing_record(self) -> None:
        original_queue = (await self.client.get("/referrals")).json()
        existing_id = COMPLETE_REFERRAL | {"referral_id": "DEMO-001"}
        for field in ("referral_id", "demo_patient_id", "source_clinic", "destination_service"):
            with self.subTest(field=field):
                blank = existing_id | {field: " \t "}
                missing = existing_id.copy()
                del missing[field]
                self.assertEqual((await self.client.post("/referrals", json=blank)).status_code, 422)
                self.assertEqual((await self.client.post("/referrals", json=missing)).status_code, 422)
        self.assertEqual((await self.client.get("/referrals")).json(), original_queue)


class ReferralRestartTests(unittest.IsolatedAsyncioTestCase):
    async def test_ac04_restart_preserves_intake_and_seeds_once(self) -> None:
        temp_dir = self.enterContext(TemporaryDirectory())
        database_path = Path(temp_dir) / "referrals.sqlite3"
        async with start_api(database_path) as client:
            seed_queue = (await client.get("/referrals")).json()
            response = await client.post("/referrals", json=COMPLETE_REFERRAL)
            self.assertEqual(response.status_code, 201)
            created = response.json()

        async with start_api(database_path) as restarted_client:
            response = await restarted_client.get("/referrals")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json(), [*seed_queue, created])
            ready = await restarted_client.get("/referrals", params={"status": "ready_to_schedule"})
            self.assertEqual(ready.status_code, 200)
            self.assertIn(created, ready.json())
