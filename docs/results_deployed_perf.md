# Deployed performance: what the service database contains

Source: the `runs` and `run_events` tables of the service PostgreSQL database on the team laptop (container `genai_project-db-1`, database `securespec`), read-only queries, on 2026-12-05. The database has no `results` table: results are the JSON column `runs.results`, one element per verified requirement. No secrets were read or printed. Every number below comes from the queries at the end; nothing is estimated.

## Scope and what the numbers mean

- **Scope A (primary): runs created since 2026-12-05 17:07:19+00 UTC**, the time of the first start of the demo scripts (`started` 2026-12-05T22:07:19 in `.demo/state.json`, Pakistan Standard Time = UTC+5). The request left the date open; this is my reading of "first demo run". Change the one parameter `since` to use another date. These runs are the team's own test runs, not necessarily visitors through the public link: the database does not record who submitted a run.
- **Scope B (context): every run in the database**, since 2026-11-28, including the GitHub App integration tests and runs under earlier decision and model versions.
- **Created to done** includes the time the person spent reading and confirming the requirements (`confirm wait`), because a run waits in `awaiting_confirmation` for a click. Derive plus verify is the machine time.
- **`llm_calls` and `cost_usd` cover the verification step only.** They come from the verification budget (`RunBudget`: the agent turns and the independent verifier call; cost is an estimate from token counts at the configured prices). Requirement derivation (capability extraction, judge, classifier) is not counted in either column.
- **Models differ between runs.** The results carry `model:` flags: some runs used `gemini-3.1-flash-lite` (override model for the first integration tests), others `gemini-3.5-flash-lite`; some used decision v1, others v2. The Gemini tier at the time is not recorded in the database.
- Times come from event timestamps. A run that failed or is still waiting has no created-to-done time ("n/a (not done)"). "not recorded" means the database has no value although the run is done.
- Only the main service database is read. The separate smoke-test stack has its own database, which is not included.
- **Small n.** Scope A has very few runs, so medians and especially 95th percentiles describe those runs, not the service in general.

## Scope A: since the first demo start

Runs created since `2026-12-05 17:07:19+00` (UTC): **n = 3**

| Status | Runs |
|---|---|
| done | 3 |

Per run (times in seconds; derive, confirm wait and verify come from `run_events`, created-to-done is `created_at` to the `verify_finished` event):

| Run | Status | Mode | Created (UTC) | Derive s | Confirm wait s | Verify s | Created to done s | llm_calls | cost_usd | Requirements verified | Models in results |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 73491a65 | done | snippet | 2026-12-05 17:08:44 | 37.8 | 9.9 | 17.1 | 65.4 | 5 | 0.003956 | 1 | model:gemini-3.5-flash-lite |
| 06ccd715 | done | pull_request | 2026-12-05 17:22:03 | 27.1 | 63.4 | 20.5 | 111.6 | 10 | 0.008202 | 2 | model:gemini-3.5-flash-lite |
| d3134d61 | done | snippet | 2026-12-05 17:40:39 | 29.1 | 25.0 | 13.4 | 67.9 | 8 | 0.006172 | 2 | model:gemini-3.5-flash-lite |

Aggregates over the **done** runs (n = 3). Percentiles are linear-interpolated (`percentile_cont`); with this few runs the 95th percentile is close to the maximum and is not a stable estimate.

| Figure | n | Median | 95th pct | Mean | Max | Min |
|---|---|---|---|---|---|---|
| Created to done (s), includes the wait for the person to confirm | 3 | 67.9 | 107.2 | 81.6 | 111.6 | 65.4 |
| Derive (s) | 3 | 29.1 | 37.0 | 31.3 | 37.8 | 27.1 |
| Confirm wait (s) | 3 | 25.0 | 59.6 | 32.8 | 63.4 | 9.9 |
| Verify (s) | 3 | 17.1 | 20.2 | 17.0 | 20.5 | 13.4 |
| llm_calls per run | 3 | 8.0 | 9.8 | 7.7 | 10.0 | 5.0 |
| cost_usd per run | 3 | 0.006172 | 0.007999 | 0.006110 | 0.008202 | 0.003956 |
| Requirements verified per run | 3 | 2.0 | 2.0 | 1.7 | 2.0 | 1.0 |

Result flags, over all results of runs in this scope (n = 5 results in 3 done runs):

| Flag | Results | Share |
|---|---|---|
| verdict Insufficient Evidence (any reason) | 0 | 0 of 5 (0.0%) |
| `verifier_unavailable` | 0 | 0 of 5 (0.0%) |
| `verifier_error` | 0 | 0 of 5 (0.0%) |
| `timeout` | 0 | 0 of 5 (0.0%) |
| `verifier_invalid_result` | 0 | 0 of 5 (0.0%) |
| Insufficient Evidence with a `model_error` flag (API error) | 0 | 0 of 5 (0.0%) |
| any `model_error` flag, whatever the verdict | 0 | 0 of 5 (0.0%) |
| any `budget:*` flag (cost cap, timeout, cancelled) | 0 | 0 of 5 (0.0%) |

## Scope B: all runs in the database

Runs created with no lower date bound: **n = 13**

| Status | Runs |
|---|---|
| awaiting_confirmation | 2 |
| done | 9 |
| failed | 2 |

Per run (times in seconds; derive, confirm wait and verify come from `run_events`, created-to-done is `created_at` to the `verify_finished` event):

| Run | Status | Mode | Created (UTC) | Derive s | Confirm wait s | Verify s | Created to done s | llm_calls | cost_usd | Requirements verified | Models in results |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 63ce77e5 | failed | snippet | 2026-11-28 20:21:19 | n/a (derive did not finish) | n/a (not confirmed) | n/a (not done) | n/a (not done) | 0 | 0.000000 | n/a (not done) | n/a |
| 21a111de | done | snippet | 2026-11-28 20:35:13 | 73.5 | 72.5 | 12.7 | 159.0 | 10 | 0.010307 | 3 | model:gemini-3.5-flash-lite |
| ff6d1a15 | done | snippet | 2026-11-28 20:39:20 | 6.4 | 11.4 | 13.7 | 31.6 | 14 | 0.014979 | 3 | model:gemini-3.5-flash-lite |
| 23d2c1c8 | failed | pull_request | 2026-12-04 09:21:19 | 39.8 | 30.9 | n/a (not done) | n/a (not done) | 0 | 0.000000 | n/a (not done) | n/a |
| 97b2f932 | awaiting_confirmation | pull_request | 2026-12-04 20:25:40 | 10.8 | n/a (not confirmed) | n/a (not done) | n/a (not done) | 0 | 0.000000 | n/a (not done) | n/a |
| 96cbcf63 | done | pull_request | 2026-12-04 20:46:49 | 26.2 | 11.8 | 18.3 | 56.6 | 8 | 0.006253 | 2 | model:gemini-3.1-flash-lite |
| b7401e89 | awaiting_confirmation | snippet | 2026-12-05 10:16:25 | 72.1 | n/a (not confirmed) | n/a (not done) | n/a (not done) | 0 | 0.000000 | n/a (not done) | n/a |
| b713a587 | done | snippet | 2026-12-05 10:20:25 | 12.4 | 5.0 | 14.7 | 178.2 | 7 | 0.005117 | 2 | model:gemini-3.1-flash-lite |
| 19a1db8c | done | snippet | 2026-12-05 10:55:02 | 65.6 | 14.9 | 88.1 | 169.1 | 8 | 0.006009 | 2 | model:gemini-3.1-flash-lite |
| 3c5b3962 | done | pull_request | 2026-12-05 11:06:32 | 8.8 | 4.3 | 21.0 | 34.0 | 10 | 0.007766 | 2 | model:gemini-3.1-flash-lite |
| 73491a65 | done | snippet | 2026-12-05 17:08:44 | 37.8 | 9.9 | 17.1 | 65.4 | 5 | 0.003956 | 1 | model:gemini-3.5-flash-lite |
| 06ccd715 | done | pull_request | 2026-12-05 17:22:03 | 27.1 | 63.4 | 20.5 | 111.6 | 10 | 0.008202 | 2 | model:gemini-3.5-flash-lite |
| d3134d61 | done | snippet | 2026-12-05 17:40:39 | 29.1 | 25.0 | 13.4 | 67.9 | 8 | 0.006172 | 2 | model:gemini-3.5-flash-lite |

Aggregates over the **done** runs (n = 9). Percentiles are linear-interpolated (`percentile_cont`); with this few runs the 95th percentile is close to the maximum and is not a stable estimate.

| Figure | n | Median | 95th pct | Mean | Max | Min |
|---|---|---|---|---|---|---|
| Created to done (s), includes the wait for the person to confirm | 9 | 67.9 | 174.6 | 97.1 | 178.2 | 31.6 |
| Derive (s) | 9 | 27.1 | 70.3 | 31.9 | 73.5 | 6.4 |
| Confirm wait (s) | 9 | 11.8 | 68.9 | 24.3 | 72.5 | 4.3 |
| Verify (s) | 9 | 17.1 | 61.2 | 24.4 | 88.1 | 12.7 |
| llm_calls per run | 9 | 8.0 | 12.4 | 8.9 | 14.0 | 5.0 |
| cost_usd per run | 9 | 0.006253 | 0.013110 | 0.007640 | 0.014979 | 0.003956 |
| Requirements verified per run | 9 | 2.0 | 3.0 | 2.1 | 3.0 | 1.0 |

Result flags, over all results of runs in this scope (n = 19 results in 9 done runs):

| Flag | Results | Share |
|---|---|---|
| verdict Insufficient Evidence (any reason) | 7 | 7 of 19 (36.8%) |
| `verifier_unavailable` | 0 | 0 of 19 (0.0%) |
| `verifier_error` | 0 | 0 of 19 (0.0%) |
| `timeout` | 0 | 0 of 19 (0.0%) |
| `verifier_invalid_result` | 0 | 0 of 19 (0.0%) |
| Insufficient Evidence with a `model_error` flag (API error) | 0 | 0 of 19 (0.0%) |
| any `model_error` flag, whatever the verdict | 1 | 1 of 19 (5.3%) |
| any `budget:*` flag (cost cap, timeout, cancelled) | 0 | 0 of 19 (0.0%) |

## How the flags are defined

- `verifier_unavailable`, `verifier_invalid_result`, `verifier_error` and `timeout` are set by the job layer (`securespec/service/jobs.py`): no engine loaded, the engine returned something that is not a result, the engine raised an exception, and the run time limit passed before the requirement finished.
- "Downgraded to Insufficient Evidence by an API error" is counted as a result whose verdict is Insufficient Evidence and whose flags contain `model_error` (`agent:model_error` or `agent2:model_error`, set when a model call fails in `securespec/verify/agent.py` and `engine.py`). A `model_error` flag on a result that kept another verdict (for example the second agent sample failed on a Violated result) is shown separately in the row "any `model_error` flag".

## Queries

Run with `docker exec -i genai_project-db-1 psql -U secure -d securespec -v since='<timestamp>' -f -`. Scope A uses `since = 2026-12-05 17:07:19+00`, scope B uses `since = 1970-01-01 00:00:00+00`. Aggregates (median, 95th percentile, mean, max, min) were computed from the per-run query output with linear interpolation, identical to `percentile_cont`; only the three queries below touch the database.

### Runs by status

```sql
select status, count(*) from runs where created_at >= :'since' group by 1 order by 1;
```

### Per run: times, counters, requirements, models

```sql
with ev as (
  select run_id,
         min(time) filter (where kind = 'derive_started')  as ds,
         max(time) filter (where kind = 'derive_finished') as df,
         min(time) filter (where kind = 'confirmed')       as cf,
         min(time) filter (where kind = 'verify_started')  as vs,
         max(time) filter (where kind = 'verify_finished') as vf
  from run_events group by run_id)
select r.id, r.status, r.mode, to_char(r.created_at at time zone 'UTC', 'YYYY-MM-DD HH24:MI:SS'),
       extract(epoch from ev.df - ev.ds)             as derive_s,
       extract(epoch from ev.cf - ev.df)             as confirm_wait_s,
       extract(epoch from ev.vf - ev.vs)             as verify_s,
       extract(epoch from ev.vf - r.created_at)      as created_to_done_s,
       r.llm_calls, r.cost_usd,
       jsonb_array_length(coalesce(r.results, '[]'::jsonb)) as n_results,
       (select string_agg(distinct f, ',') from jsonb_array_elements(r.results) e, jsonb_array_elements_text(e->'flags') f where f like 'model:%') as models
from runs r left join ev on ev.run_id = r.id
where r.created_at >= :'since'
order by r.created_at;
```

### Result flags

```sql
with res as (
  select r.id as run_id, e
  from runs r, jsonb_array_elements(r.results) e
  where r.created_at >= :'since')
select count(*) as n_results,
  count(*) filter (where e->>'verdict' = 'Insufficient Evidence') as insufficient,
  count(*) filter (where e->'flags' ? 'verifier_unavailable')      as verifier_unavailable,
  count(*) filter (where e->'flags' ? 'verifier_error')           as verifier_error,
  count(*) filter (where e->'flags' ? 'timeout')                  as timeout,
  count(*) filter (where e->'flags' ? 'verifier_invalid_result')  as verifier_invalid_result,
  count(*) filter (where e->>'verdict' = 'Insufficient Evidence'
                   and exists (select 1 from jsonb_array_elements_text(e->'flags') f where f ~ '(^|:)model_error$')) as insufficient_by_api_error,
  count(*) filter (where exists (select 1 from jsonb_array_elements_text(e->'flags') f where f ~ '(^|:)model_error$')) as any_model_error_flag,
  count(*) filter (where exists (select 1 from jsonb_array_elements_text(e->'flags') f where f like 'budget:%')) as budget_flag
from res;
```
