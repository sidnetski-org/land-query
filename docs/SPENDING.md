# Spending log (D-28, D-29)

Since 2 Dec 2026 (D-29) the project is Sid's: costs come from Sid's own budget under the laptop's money rules (no debts, nothing billed after use), replacing the owner's US$5 weekly cap below. Keep logging every estimate and actual here.

The cap is **US$5 a week** across every paid service, Monday to Sunday, New Zealand time. Before anything that could cost money, the agent writes its estimate here; afterwards it writes the actual cost. Nothing starts that would take the week over the cap, or that has no fixed upper cost.

Free right now (checked 21 Nov 2026):
- **GitHub Actions on land-query: $0.** The repository is public, and a 32-minute run on 21 Nov was billed 0 minutes. Other repositories on the account are not covered by this.
- **Cloudflare R2: $0 within the free allowance.** That allowance is 10 GB stored, 1 million writes and 10 million reads a month. A map build whose data changed uses about 107,000 writes; an unchanged one uses 1.

| Week (Mon) | Date | What | Service | Estimate | Actual | Running total for the week |
| --- | --- | --- | --- | ---: | ---: | ---: |
| 2026-11-16 | 21 Nov | Map site rebuild and R2 upload (up to about 107,000 writes of the free million) | GitHub, R2 | $0 | $0 (GitHub: 0 billable minutes, two runs; R2 refused: not enabled on the account, nothing written) | $0 |
| 2026-11-16 | 22 Nov | National rebuild, fresh download with zoning and hazards (45 jobs, 1 h 41 min; not published) | GitHub | $0 | $0 (0 billable minutes) | $0 |
| 2026-11-30 | 3 Dec | Full national map data (about 14,000 files, 2.2 GB) as Cloudflare Workers static assets on Sid's free account (no card; static asset requests free and unlimited; 20,000 files a version). B2 not used: a public bucket needs a card and B2's free daily downloads are shared with the laptop backup | Cloudflare | $0 | $0 (deployed 3 Dec, build 467d9082cd12ce6d, 14,198 files, 2.2 GB; no card on the account) | $0 |
