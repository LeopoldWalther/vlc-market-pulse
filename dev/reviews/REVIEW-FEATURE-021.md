# Review — FEATURE-021: Pulse-scoped AWS cost on the dashboard + compressed data delivery

**Reviewer:** `/reviewer` · **Date:** 2026-12-19 · **Plan:** [FEATURE-021](../plans/FEATURE-021-pulse-scoped-aws-cost.md)
**Verdict:** ⚠️ Changes Recommended (folded into the technical plan; no return to `/architect`)

## Summary

The plan is small, well grounded in measured numbers and reuses the existing Strategy/Adapter
structure of `AwsCostCheck`. No blockers. Three should-fix points remain:
- the `tracked` flag mixes types (bool and string);
- the docs target is wrong: the cost rule is documented in `documentation/PIPELINE_HEALTH_LAYER.md`,
  not in `CLAUDE.md`;
- the chart has an empty-data edge case for the first months.

All three are folded into the technical plan.

## Strengths

- ✅ **Grounded in measurement.** The numbers come from Cost Explorer (~0.01 USD tagged vs.
  ~2.11 USD untagged account-wide) and from a gzip of the live `latest.json` (4.39 MB → 0.32 MB).
- ✅ **Cheap.** No new IAM permission, no new AWS resource and no extra Cost Explorer call. The
  filter is one request parameter.
- ✅ **Honest UI.** Untracked months are a gap, not a zero.
- ✅ **No coupling to the foreign budget stack.** The budget value is a constant with its owner
  named, instead of a Budgets API read.
- ✅ **Compression is a one-attribute change.** The cache policies already put
  `Accept-Encoding` into the cache key.

## Findings

### 🟡 M1 — `tracked` mixes `bool` and `"partial"`

- **Problem:** `tracked: false | "partial" | true` is a union type. Python typing and JS consumers
  then need truthiness tricks (`"partial"` is truthy).
- **Recommendation:** Make `coverage` a string enum `"untracked" | "partial" | "full"`, plus
  `services: null` for `untracked`.
- **Effort:** S

### 🟡 M2 — Docs target

- **Problem:** The plan's Phase 4 points to `CLAUDE.md`. Rule 4, the v1.1 schema and
  `monthly_cost_by_service` are documented in `documentation/PIPELINE_HEALTH_LAYER.md`
  (§ Rule 4, the schema table).
- **Recommendation:** Update `PIPELINE_HEALTH_LAYER.md` with the scope, the bands, the v1.2
  fields and the coverage. `CLAUDE.md` only needs a pointer if anything.
- **Effort:** S

### 🟡 M3 — Chart edge case: every month untracked

- **Problem:** Until ~May 2027 most history months are `untracked`. In the first weeks, *all
  five* completed months are untracked, so `buildAwsCostSeries` returns zero services. The
  renderer then shows an empty chart without the explanation.
- **Recommendation:** The annotation "tracked from 2026-12-11" must also render when
  `services` is empty but months exist. Add a test.
- **Effort:** S

### 🟢 L1 — Frontend tests do not run in CI

- **Suggestion:** vitest runs only as a pre-commit hook. No workflow runs it. Run `npx vitest
  run` locally in every frontend task (already the hook), and note it in the task criteria. A
  CI job is out of scope.
- **Why:** It avoids the false impression that CI covers the frontend change.

### 🟢 L2 — Split Phase 1 by concern, not by three micro-tasks

- **Suggestion:** Merge 1.1 (filter) and 1.2 (bands) into one task: both change only
  `AwsCostCheck` plus its tests. Keep the coverage and schema bump as their own task, because
  the bump is the contract change the frontend depends on.

## Alternatives considered

- **Filter by `Repository=LeopoldWalther/vlc-market-pulse`.** Active since 2026-12-06, so 5
  more days of history, and independent of project renames. Trade-off: it differs from the
  budget filter, so the tile and the budget mail would disagree. Verdict: stick with
  `Project=vlc-pulse`.
- **Show the account-wide untagged remainder as a second number.** Trade-off: one more CE call,
  or a second grouping, and the number is not Pulse's (tax, other repositories). Verdict: label
  it only.
- **Lambda@Edge or pre-gzipped objects in S3 instead of CloudFront compression.** Trade-off:
  more moving parts for the same result. Verdict: `compress = true`.

## Risks

| Risk | Likelihood | Impact | Severity | Mitigation |
| --- | --- | --- | --- | --- |
| Tile shows ~0 USD for weeks (young tag, CE lag) | High | Low | 🟢 | Scope caption plus coverage annotation |
| Budget constant drifts from `lw-shared-aws-infra` | Low | Low | 🟢 | Owner named at the constant; bands only |
| Schema 1.2 is deployed before the frontend accepts it, so the prod tab shows "unavailable" | Med | Med | 🟡 | Ship the frontend task (accept 1.0–1.2) **before** or with the backend bump. Deploy order is in the technical plan. |
| `compress = true` replaces the distribution | Low | High | 🟢 | Attribute is in-place. A replace in the PR plan is a stop. |

## Effort check

- **Plan estimate:** S–M (~6 h)
- **Reviewer estimate:** S–M (~5.5 h). Confidence: High.
- **Why it differs:** merging 1.1 and 1.2 saves overhead. The deploy-order guard adds a little.

## Reuse & conflicts

- **Reuse:** the `Stubber` patterns in `src/etl/pipeline_health/tests/test_aws_cost_check.py`;
  `SUPPORTED_SCHEMA_VERSIONS` in `frontend/src/pipeline_health_data_source.js`.
- **Coordinate with:** `lw-shared-aws-infra` (budget value, read only). No in-flight work in
  this repo.

## Approval criteria

- **Blockers (must fix):** none
- **Recommended:** M1, M2, M3 (all in the technical plan)
- **Optional:** L1, L2 (L2 applied)

## Next step

`/implementer FEATURE-021`. Order: 21.1 frontend accepts 1.2 → 21.2 backend scope and bands →
21.3 coverage and schema 1.2 → 21.4 compression → 21.5 docs. One PR per task against `main`.
Merges and applies need the owner's go.

---

### Post-implementation notes
*Filled in after the task ships.*

- **Worked well:** shipping the frontend that accepts 1.2 before the backend bump made the
  rollout risk-free. The tag filter needed no IAM change.
- **Missed in review:**
  - L1 was wrong: a `Frontend Tests` workflow does run vitest in CI.
  - The renderers have no locale, so the chart note became language-neutral.
  - The parsing tests for the old history needed a scope whose tracking starts early, because
    their fixed clock (2026-06) lies before tracking began.
- **Estimated vs. actual:** 5.5 h vs. ~4 h.
