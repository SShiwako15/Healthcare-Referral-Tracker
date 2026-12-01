# Referral intake and tracking specification

## Scenario

In this fictional clinic, the intake coordinator receives a referral and checks whether it contains enough administrative information for scheduling. The scheduler needs a queue of referrals ready for booking. Incomplete referrals must stay visible to the intake coordinator so they can follow up.

### Current workflow in the scenario

```mermaid
flowchart TD
    A["Referral arrives in a shared inbox"] --> B["Coordinator reviews details"]
    B --> C{"Information complete?"}
    C -->|Yes| D["Coordinator forwards referral to scheduler"]
    C -->|No| E["Coordinator emails source clinic"]
    E --> F["Coordinator tracks reply in inbox"]
    F --> B
    D --> G["Scheduler books appointment"]
```

### Proposed workflow

```mermaid
flowchart TD
    A["Coordinator enters referral"] --> B{"Referral ID already exists?"}
    B -->|Yes| C["Flag duplicate and show existing referral ID"]
    B -->|No| D{"Scheduling fields complete?"}
    D -->|No| E["Save in Needs Information queue"]
    E --> F["Coordinator adds missing details"]
    F --> D
    D -->|Yes| G["Save in Ready to Schedule queue"]
    G --> H["Scheduler records appointment date"]
    H --> I["Scheduled"]
    I --> J["Closed after administrative follow-up"]
```

## Required fields and rules

| Field | Rule |
|---|---|
| `referral_id` | Required, unique nonblank synthetic identifier. Trim surrounding whitespace. Reject a repeated ID with HTTP 409 and keep the first record intact. |
| `demo_patient_id` | Required nonblank synthetic identifier. |
| `source_clinic` | Required nonblank source clinic label. |
| `destination_service` | Required nonblank destination service label. |
| `reason` | Can be missing, `null`, or blank at intake. Store these as `null`. A nonblank reason is a synthetic administrative description. |
| `status` | Assigned by the server using the reason. A missing reason starts as `needs_information`. A nonblank reason starts as `ready_to_schedule`. The server ignores any submitted `status`. |
| `appointment_date` | Planned for the status transition milestone. Required to move a ready referral to `scheduled`. |

For the status milestone, allow `needs_information` → `ready_to_schedule` when the coordinator adds the missing reason, `ready_to_schedule` → `scheduled` with a confirmed appointment date, and `scheduled` → `closed`. Record previous status, new status, timestamp, and a synthetic staff identifier for each successful transition. Reject invalid transitions without changing the record or history.

## Intake API

`POST /referrals` returns HTTP 201 with the stored referral. Invalid request bodies return HTTP 422 and leave the queue intact. A valid request with a duplicate ID returns HTTP 409 and includes the existing ID in `detail.referral_id`.

`GET /referrals` reads the saved queue and accepts an optional `status` filter. At startup, the API initializes SQLite from `data/referrals.json` and preserves any records already stored under those IDs. The default database is `data/referrals.sqlite3`. Set `REFERRAL_DB_PATH` to use another file.

## Acceptance cases

| Case | Action | Expected result |
|---|---|---|
| AC-01 | Submit a new referral with all scheduling information. | Return 201, assign `ready_to_schedule`, and show it in the matching queue. |
| AC-02 | Submit a new referral with no reason or a whitespace-only reason. | Return 201, assign `needs_information`, and keep it out of the ready queue. |
| AC-03 | Submit a referral with an existing ID, including surrounding whitespace. | Return 409 with the existing referral ID. The existing record stays intact. |
| AC-04 | Restart the API using the same database after intake. | The new record remains visible. Seed data is not duplicated. |
| AC-05 | Add a nonblank reason to a referral in the incomplete queue. | Move the referral to `ready_to_schedule` and record the transition. |
| AC-06 | Try to schedule an incomplete referral. | Reject the transition. The referral and history stay intact. |

AC-01 through AC-04 are for the first Codex task. AC-05 and AC-06 are for the status milestone.
