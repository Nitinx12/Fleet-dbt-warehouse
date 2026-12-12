# Ask model quota design (proposal)

**Status:** proposal only. Nothing described here is implemented. No code, SQL, grant or schedule changes until this design is approved.

**Purpose:** define a global daily cap on model calls and a cap on simultaneous model calls for the Ask the pipeline page, as required by the open items in [Ask pipeline QA report](ASK_QA_REPORT.md).

[Back to README](../README.md)

## Why

Today the only guards around the provider are per-session and per-run:

| Guard | Where | Scope |
|---|---|---|
| `ASK_QUESTION_CAP` (default 10) | `dashboard/ask/limits.py` | one Streamlit session |
| `ASK_EVAL_ARGS="--max-calls"` (default 20) | `dashboard/ask/eval.py` | one `make ask-eval` run |
| `MAX_RETRIES = 2` plus `fallback_models` | `dashboard/ask/llm.py` | one question |

None of them is shared between sessions, so N open sessions can each spend the full per-session budget against the same provider quota, and nothing bounds how many provider calls are in flight at the same moment. The QA report records both gaps as unimplemented and states that real process-global enforcement needs a separately reviewed design.

## Terminology

- **Model call:** one `chat.completions.create` attempt against one model name. A short `429` retry and a fallback-model attempt are separate model calls. This is the same unit `CallBudget` already spends in `dashboard/ask/llm.py`.
- **Daily window:** one UTC calendar day, midnight to midnight in UTC, so the window matches the UTC computation rule the Ask page now follows.
- **In flight:** a model call that has been handed to the provider and has not returned yet.

## Requirements

1. R1: a shared daily cap on model calls, counted across every session in the process, reset at UTC midnight.
2. R2: a cap on simultaneous model calls, so a burst of sessions cannot open an unbounded number of provider requests.
3. R3: both caps are enforced at one choke point that every model call passes through, including retries and fallback models.
4. R4: a refused call fails closed with a safe reason code and a safe message; no provider request is sent, no secret, header, base URL or provider body is logged.
5. R5: configuration follows the existing `ASK_*` environment-variable pattern with documented defaults; invalid values fall back to the default instead of failing open or crashing.
6. R6: the existing per-session question cap and the eval call budget keep working unchanged.

## Proposed design

### Module layout

New module `dashboard/ask/quota.py` holding the counters and the enforcement API. `dashboard/ask/limits.py` stays the per-session question counter only: `dashboard/tests/test_ask_qa_limits_concurrency.py::test_global_daily_cap_and_simultaneous_model_call_cap_if_present` asserts that `limits.py` contains none of the words `daily`, `global`, `simultaneous`, `in_flight` or `concurrent`, and that assertion is a guard against stuffing cross-session state into the session helper.

```text
dashboard/ask/limits.py   per-session question cap   (unchanged)
dashboard/ask/quota.py    daily cap + in-flight cap  (new)
dashboard/ask/llm.py      spends the quota, raises   (small change)
dashboard/ask/eval.py     passes its own CallBudget  (unchanged behavior)
```

### Configuration

| Variable | Proposed default | Meaning |
|---|---|---|
| `ASK_DAILY_MODEL_CALLS` | 200 | model calls allowed per UTC day across the process |
| `ASK_CONCURRENT_MODEL_CALLS` | 2 | model calls allowed in flight at the same time |
| `ASK_MODEL_WAIT_SECONDS` | 5 | how long a call waits for an in-flight slot before failing |

Reading the variables follows `limits.question_cap()`: parse an integer, reject values below one, fall back to the default on anything unparseable. The defaults above are starting points for review, not measured figures; they are expected to be tuned from observed traffic before release.

### Enforcement point

`llm.generate_sql` is the single funnel: every session, every recorded-question path that reaches the model, and every `make ask-eval` question goes through it. Inside the per-attempt loop, before each provider call:

1. `quota.spend_daily()` — if the UTC-day counter is already at the cap, raise `DailyCapReached` (reason code `DAILY_CAP_REACHED`) without contacting the provider.
2. `quota.acquire()` — wait up to `ASK_MODEL_WAIT_SECONDS` for an in-flight slot; on timeout raise `ModelBusyError` (reason code `MODEL_BUSY`), which the page already renders with `Retry after N s.`
3. provider call.
4. release the slot in a `finally` block so an exception, a `429` or a timeout cannot leak it.

Retries and fallback models hit step 1 and step 2 again, so they count against both caps. That matches R3 and matches how `CallBudget` already counts.

### Failure semantics

| Situation | Reason code | User-visible message |
|---|---|---|
| daily cap reached | `DAILY_CAP_REACHED` | `Daily model limit reached. Try again after the UTC day rolls over.` plus the existing `Retry after N s.` text, computed as seconds until the next UTC midnight |
| no in-flight slot in time | `MODEL_BUSY` | existing `The model is busy. Try again later.` |

Both are raised before the provider sees a request. Neither carries provider detail, and `__cause__` is discarded, which keeps the existing secret-sentinel tests valid. `_SAFE_ERRORS` in `dashboard/pages/ask/ask_pipeline.py` gains one entry for `DAILY_CAP_REACHED`.

### Storage options

| Option | Shared across sessions | Shared across processes | Cost |
|---|---|---|---|
| A. in-process counters guarded by a `threading.Lock` / `threading.Semaphore` | yes | no | no schema, no grants, no migration |
| B. a Postgres table written once per call | yes | yes | new numbered SQL script, new table, and a write grant for `dashboard_ro`, which is `SELECT`-only today |
| C. a local file or SQLite counter | yes on one host | yes on one host | file locking, cleanup, and a writable data directory the dashboard does not have today |

**Recommendation: option A for the first implementation.** The dashboard is launched as one Streamlit process (`make dashboard`), sessions are threads inside that process, and option A needs no schema, no grant change and no new deploy surface. The interface is written as a small `UsageStore` protocol (`spend_daily()`, `acquire()`, `release()`) so option B can replace the in-process store later without touching `llm.py` or the page.

**Caveat that must be accepted or rejected in review:** option A is per process. If the dashboard is ever run as several replicas or behind a load balancer, each replica gets its own daily allowance and its own in-flight cap. Moving to option B at that point means a writable table plus a grant to a read-only role, which is a permission change and needs its own approval.

### Interaction with the existing caps

- The per-session question cap still runs first in `answer_question`, so a refused question still consumes the session slot; unchanged behavior.
- `make ask-eval` keeps `--max-calls` as a stricter, run-scoped budget and additionally passes through the shared quota, so a live eval cannot sidestep the daily cap.
- Replay chips and recorded SQL never reach the model, so they never spend quota.
- Demo mode makes no model call unless `[llm]` secrets exist; quota code must not require secrets to import or to be tested.

## Test plan

All tests stay offline with fake clients; no live model call is added.

1. Unit, `quota.py`: counter starts at zero, refuses at exactly the cap, allows one below it, resets when an injected clock crosses UTC midnight, ignores a malformed or non-positive environment value.
2. Unit, concurrency: with `ASK_CONCURRENT_MODEL_CALLS=1` and two threads, the second call waits, and after `ASK_MODEL_WAIT_SECONDS` elapses it fails with `MODEL_BUSY`; a released slot is reusable; an exception inside the provider call releases the slot.
3. Unit, `llm.py`: a spent daily cap means the fake client records zero calls; retries and fallbacks each spend one daily unit; `CallBudget` and the daily cap compose in one `generate_sql` call.
4. AppTest: with a low `ASK_DAILY_MODEL_CALLS`, the second question renders `DAILY_CAP_REACHED` with the safe message and no traceback.
5. Existing secret-sentinel, `MODEL_BUSY` and eval-budget tests must stay green, and `test_global_daily_cap_and_simultaneous_model_call_cap_if_present` must stay green because it only scans `limits.py`.

## Rollout

1. `dashboard/ask/quota.py`, the `llm.py` hook, one `_SAFE_ERRORS` entry and the tests above in one change.
2. `.env.example` gains the three placeholders (values only, no real quota), `dashboard/README.md` tuning line and `CHANGELOG.md` are updated.
3. No SQL script, no grant, no contract file and no CI change.
4. Defaults are reviewed against real traffic before any production enablement.

## Open questions for approval

1. Are the proposed defaults (`200` per UTC day, `2` in flight, `5` seconds of waiting) acceptable as starting values?
2. Is option A (per process) acceptable for now, with option B deferred until there is more than one dashboard replica?
3. Should `make ask-eval` be exempt from the daily cap because it already has `--max-calls`, or should it share the cap as proposed?
4. Should the page show remaining quota in the counter line, or stay log-only for the first version?
