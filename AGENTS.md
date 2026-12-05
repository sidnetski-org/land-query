# Instructions for AI agents (`land-query`)

This project follows [ai-working-practices](https://github.com/aashtonnz/ai-working-practices). Read its `README.md` at the start of every conversation, and check its `CHANGELOG.md` at least once a day in longer work.

## Practices followed

- **Task board**: v1.10 ([`TASKS.md`](TASKS.md), [`DECISIONS.md`](DECISIONS.md), [`PLAN.md`](PLAN.md))
- **Style guide**: v1 ([`STYLE.md`](STYLE.md))
- **Risk list**: v1.1 ([`RISKS.md`](RISKS.md))
- **Fresh-eyes review**: v1.1, before work is offered outside and at milestones that much else rests on (first used as T-39; findings in [`docs/findings/2026-11-06-fresh-eyes-review.md`](docs/findings/2026-11-06-fresh-eyes-review.md))
- **Changelog checked to**: entry 35 (8 Nov 2026)

## Project rules

1. **Small, expected costs only (D-14, D-28, D-29)**: No paid APIs, paid cloud databases or paid LLM token calls. Use open government WFS/REST/STAC endpoints, GitHub Actions and local Python (DuckDB, NumPy, Shapely, Rasterio). Since the move to Sid (D-29), costs come from Sid's own budget under the laptop's money rules: no debts, ever; nothing billed after use; a limit at the service (or scrupulous own accounting) before any spend; anything recurring (such as hosting, T-126) needs the owner's yes. Before anything that could cost money, estimate it and log the estimate and the actual cost in `docs/SPENDING.md`. GitHub Actions on the public `sidnetski-org/land-query` is free; the private `sidnetski-org/land-query-data` uses the free allowance, and the account has no payment method, so it cannot bill. No surprise bills.
2. **No external contact**: Never email, message, or contact external people, councils, or organisations.
3. **Keep what exists separate from what is planned**:
   - **What exists now**: the live pipeline (`pipeline/`, real public data with provenance), run per tile by `.github/workflows/tile.yml` and for the whole Kāpiti Coast district by `.github/workflows/kapiti.yml` (results on the `kapiti-results` branch); the licence and column register (`SOURCES.md`); the read-only query service (`service/`, run locally; outside users only after T-35 and a review). The original prototype is in `archive/prototype-2026-11/` and its data is fictional.
   - **What is planned**: offering the query service to outside users, then other councils (see [`TASKS.md`](TASKS.md) and [`PLAN.md`](PLAN.md)).
   - **Scope (D-12)**: collect anything lawful whose source terms allow automated use; serve only licence-cleared data to outside users; mark each value published, derived or modelled; facts and inferences about land and buildings, never people; nothing invented. Never put invented facts against a real address, parcel, plan, title, consent, company or person.
4. **Git**: agents may commit, push and merge to `main` without asking first (owner's standing permission, 2026-11-06). Work on a branch and merge when the change is complete and the board is updated.
5. **Secrets and heavy runs**: the LINZ key is the `LINZ_API_KEY` repository secret on GitHub, not a session variable. Run data fetches and tile compiles through `.github/workflows/tile.yml` (start it with `gh api -X POST repos/sidnetski-org/land-query/actions/workflows/tile.yml/dispatches -f ref=main -f 'inputs[xmin]=…' -f 'inputs[ymin]=…'`; results land on the `tile-results` branch). Never ask for the key in chat. Since D-29 the repositories are `sidnetski-org/land-query` (public, code) and `sidnetski-org/land-query-data` (private, results); both hold the `LINZ_API_KEY` and `STATSNZ_API_KEY` secrets.
6. **Raw facts + deterministic physics**: Store unopinionated statutory and physical primitives plus reproducible physics outputs (`SIM-01` to `SIM-12`) and cross-check reconciliation flags (`D79–D84`), rather than subjective scores.
