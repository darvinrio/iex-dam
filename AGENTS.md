# AGENTS.md

Monorepo:
- `analytics/` - ad-hoc analytics (uv/Python)
- `data/` - local parquet files
- `dbt/` - dbt transformations
- `backend/` - Litestar backend
- `frontend/` - Astro frontend

### Requirements:

- use `scratch/` instead of `tmp/`. clear `scratch/` before use.

### Conventions:

Convention on where to store what data and its processing
- DBT 
  - Aggregations are materialized as tables
  - computations/derivations are views
- Backend 
  - controllers only filter (WHERE / ORDER BY / LIMIT) and cast.
- Frontend
  - Formatting (USD conversion, compaction)

### Retrospective:
- Upon completion confirmation from the user, review and offer feedback on user input, better framing that would have made the task easier.
- When you hit a small friction while working-a tool call that missed and had to be retried, a confusing or undocumented setup step, a flaky command, a stale cache, a misleading error, a non-obvious gotcha-log it to `PAPERCUTS.md`. One or two sentences: what you were doing what got in the way (a guess at the cause/fix is a bonus). Do this proactively, in the moment, even though none of these are blocking-logged together they show where the repo needs sanding down. This is distinct from LOG.md (what you accomplished) and from Linear issues (real bugs / tracked work).


### Long Horizon Task

- Decide whether the task can be one off or a long horizon task, unless explicitly stated otherwise
- Store the plan within a detailed spec that goes into `spec/`
- Name spec as `xxx-what-we-doing.md`
- Execute the spec plan section by section, why asking the human to review and commit
- The spec must have:
  - The overall task
  - The adjacent tasks
  - TODO list - commit reference post human commits (todo auto updates commit hash when asked to continue with next task)
    - Every task ends in a human verifiable state: a page, a route. no blind dependancy for later
    - Function before theme - wire data, route, behaviour first, add theme next - plain page better than broken page
    - Each new integration is a new step - debug one new dependency at a time - especially when too many new parts are involved
    - Each todo has a human reviewer criterion
  - Zero Code
  - Any key constants or config values (colors, endpoints)
- Do not progress past a task without explicit permission from the human (this includes spec generation and saving too)
- Only the Human can commit code
