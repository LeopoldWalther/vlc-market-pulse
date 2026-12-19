# FEATURE-021 — Pulse-scoped AWS cost on the dashboard + compressed data delivery

**Status:** 🟢 Complete · **Effort:** S–M (~6 h) · **Priority:** Medium
**Branch root:** `feature/pulse-scoped-aws-cost` · **Created:** 2026-12-19 · **Updated:** 2026-12-19

> Authored by `/architect`. Reviewed by `/reviewer` (see `dev/reviews/REVIEW-FEATURE-021.md`).
> Implemented by `/implementer` from `dev/plans/technical/FEATURE-021-technical-plan.yaml`.

## Objective

The Pipeline Health tab shows the AWS cost of **this project only** (cost allocation tag
`Project=vlc-pulse`), rated against the project's own 3 USD budget, instead of the whole account.
In the same feature, CloudFront compresses the data files, so `latest.json` shrinks from ~4.3 MB
to ~0.3 MB on the wire.

## Context

- `AwsCostCheck` and `_CostExplorerMonthlyHistory` (`src/etl/pipeline_health/health_checks.py`)
  call `GetCostAndUsage` grouped by `SERVICE` **without a filter**. They return the account
  total minus the domain/registrar services, so the cost of the oracle repositories, the website
  and shared infrastructure is counted too.
- Owner decision 2026-12-11: Pulse is its own project. All Pulse resources are tagged
  `Project=vlc-pulse` (PR #84). `lw-shared-aws-infra` manages the activation of the `Project`
  tag and the budget `vlc-pulse` (3 USD/month, mails at 80 % actual and 100 % forecast). This
  repo declares no budget.
- Measured on 2026-12-19 (1–18 Dec):
  - `Project=vlc-pulse`: ~0.01 USD. The tag only exists since 11 Dec, and Cost Explorer lags
    ~24 h.
  - Untagged: ~2.11 USD. This is account-wide: tax 0.48, Cost Explorer API 0.31, registrar,
    VPC, the old secrets and similar.
- Cost Explorer assigns cost to the tag the resource had **when the usage happened**. Months
  before December 2026 have no `vlc-pulse` cost at all, and December is partial (from 11 Dec).
- Thresholds today are yellow ≥ 2 USD and red ≥ 5 USD. The budget is 3 USD.
- CloudFront: the cache policies allow gzip and brotli, but none of the three cache behaviors
  sets `compress = true` (Terraform defaults to `false`). Today `latest.json` is delivered
  uncompressed at 4,386,024 bytes; with gzip -9 it is 316,216 bytes (−93 %). `leopoldwalther.de`
  already compresses; both Pulse distributions do not.

## Dependencies

- **Needs:** FEATURE-020 and PR #84 (tags in place, done) and the budget in
  `lw-shared-aws-infra` (exists).
- **Unblocks:** nothing directly. This feature makes the cost tile meaningful for the project.

## Design & patterns

- **Value object `CostScope`** (frozen dataclass: `tag_key`, `tag_value`, `tracked_since`
  as `YYYY-MM-DD`). It holds the cost-scope knowledge in one place and builds the Cost Explorer
  `Filter` (`{"Tags": {"Key": ..., "Values": [...], "MatchOptions": ["EQUALS"]}}`).
  `DEFAULT_COST_SCOPE = CostScope("Project", "vlc-pulse", "2026-12-11")`.
  - **Encapsulation:** the filter shape lives in exactly one method.
  - **Open/Closed:** a different scope is a different instance, not an edit to the query.
- **Dependency Injection:** `AwsCostCheck(..., scope: CostScope = DEFAULT_COST_SCOPE)` passes
  the scope on to `_CostExplorerMonthlyHistory`. Tests inject a scope and assert the request with
  `botocore.stub.Stubber`. No Terraform or env var is needed (YAGNI: the scope changes only by
  owner decision, the same as a code change).
- **Untracked months:** a history month that ends before `tracked_since` gets
  `"services": null, "tracked": false` instead of `{}` or 0. The month containing
  `tracked_since` is `"tracked": "partial"`, later months are `"tracked": true`. A zero bar
  would claim "Pulse cost nothing". A gap is honest.
- **Budget-aligned thresholds:** set `AWS_COST_BUDGET_USD = 3.0` and derive the bands from the
  budget the same way the shared budget alerts are set:
  - yellow ≥ 80 % (2.40 USD);
  - red ≥ 100 % (3.00 USD).

  The constant carries a comment that the value is owned by `lw-shared-aws-infra`. Reading the
  budget through the Budgets API was rejected: it needs a new IAM permission plus coupling to a
  foreign stack, for a number that changes rarely.
- **Exclusion list:** `DEFAULT_EXCLUDED_SERVICES` (registrar) becomes redundant under the tag
  filter, because registrar fees are never tagged. The defensive exclusion stays, so a
  mis-tagged item cannot inflate the number. The `excluded_*` detail keys stay for
  compatibility.
- **Schema:** the pipeline-health document goes to `1.2`. It adds `aws_cost.details.scope`
  (`{tag_key, tag_value, tracked_since}`) and the `tracked` flag per history month. The frontend
  accepts `1.0`–`1.2` (`pipeline_health_data_source.js`).
- **Frontend:**
  - Untracked months render as a gap (null y-values) with one annotation "tracked from
    2026-12-11".
  - The chart title and threshold caption state the scope ("Pulse resources only — tax and
    account-wide fees not included") and the new bands, in all 5 languages in `i18n.js`.
- **Compression:** set `compress = true` on the default and both data cache behaviors in
  `infrastructure/modules/frontend/main.tf`. This is an in-place update of the distribution. No
  invalidation is needed for data (TTL 1 h); assets refresh on the next frontend deploy or
  invalidation.

## Approach

### Phase 1 — Backend: tag-scoped cost
- [x] **1.1** RED: Stubber tests expect the `Filter` with `Project=vlc-pulse` on both
  `GetCostAndUsage` calls, and an injected custom scope. GREEN: add `CostScope` plus wiring.
- [x] **1.2** RED: thresholds at 2.39 → green, 2.40 → yellow, 3.00 → red; the summary text
  mentions the project scope. GREEN: derive the thresholds from the budget.
- [x] **1.3** RED: history months before `tracked_since` give `tracked: false, services: null`,
  the month that contains it gives `partial`, later months give `true`. GREEN: implement.
  Bump `SCHEMA_VERSION` to `1.2` and add `details.scope`.

### Phase 2 — Frontend
- [x] **2.1** RED (vitest): the data source accepts `1.2`. `buildAwsCostSeries` maps untracked
  months to `null` and exposes `trackedSince`. GREEN: implement.
- [x] **2.2** RED (vitest): the cost chart renders gaps plus the annotation, and the i18n keys
  exist in all languages (scope note, new bands). GREEN: implement.

### Phase 3 — CloudFront compression
- [x] **3.1** Set `compress = true` on the 3 cache behaviors. The tag checker, `terraform
  validate` and the PR plan show only an in-place update of `aws_cloudfront_distribution.frontend`.
  After the dev apply, `curl -H 'Accept-Encoding: gzip'` returns `content-encoding: gzip`.

### Phase 4 — Docs
- [x] **4.1** Update `documentation/PIPELINE_HEALTH_LAYER.md` (Rule 4, schema) per review M2:
  scope, budget source and untracked months.

## Files

- **Change:**
  - `src/etl/pipeline_health/health_checks.py`: `CostScope`, filter, thresholds, tracked flag.
  - `src/etl/pipeline_health/pipeline_health_aggregator.py`: `SCHEMA_VERSION = "1.2"`.
  - `frontend/src/pipeline_health_data_source.js`: supported versions.
  - `frontend/src/pipeline_health.js`: `buildAwsCostSeries` with null for untracked months.
  - `frontend/src/charts/pipeline_aws_cost_chart.js`: the gap annotation.
  - `frontend/src/i18n.js`: threshold and scope texts in 5 languages.
  - `infrastructure/modules/frontend/main.tf`: `compress = true`.
  - The docs listed under Phase 4.
- **Tests:**
  - `src/etl/pipeline_health/tests/` (cost check, aggregator schema).
  - The frontend vitest files for the data source, series and chart.

## Test strategy

- **Unit (Python):**
  - Stubber asserts the exact request, including `Filter`.
  - Threshold edges at 2.39, 2.40, 2.99 and 3.00.
  - Month classification around `tracked_since`, including the year boundary.
  - An empty `ResultsByTime` still yields a 5-entry history.
- **Unit (JS):**
  - Schema 1.0, 1.1 and 1.2 accepted; 1.3 rejected.
  - Untracked months come out as null, not 0.
  - The annotation appears only when untracked months exist.
- **Integration / manual:**
  - After the dev deploy, invoke the pipeline-health Lambda directly. It is quota-free and does
    not touch Idealista.
  - Check `aws_cost.details.scope` and the tile on the dev dashboard.
  - `curl` the compressed size of `latest.json`.

## Estimated monthly cloud cost

| Component | Pricing basis | Assumption | Est. / month |
|---|---|---|---|
| Cost Explorer API | 0.01 USD/request | unchanged: 2 calls per run, weekly, dev + prod | ~0.16 USD (already today) |
| CloudFront | data transfer out, PriceClass_100 | ~93 % less bytes for `latest.json` | slightly **lower** |
| **Total (delta)** | | | **≤ 0 USD/month** |

- **Cost drivers:** the Cost Explorer API calls themselves are untagged and cost about as much
  as the whole tagged Pulse stack. Do not add more CE calls (e.g. a separate untagged query).
- **Budget check:** yes, within the 3 USD `vlc-pulse` budget.

## Success criteria

- The tile and chart on the prod dashboard show only `Project=vlc-pulse` cost, with the scope
  stated in the UI.
- Bands: green < 2.40, yellow ≥ 2.40, red ≥ 3.00 USD month-to-date.
- Months before 2026-12 appear as "not tracked", not as 0.
- `latest.json` is served with `content-encoding: gzip` or `br`, at ≤ 0.5 MB transferred.
- CI green, coverage ≥ 80 % on new code, plans in-place only.

## Open questions & risks

| Risk / question | Mitigation |
|---|---|
| Cost Explorer lags ~24 h and the tag is young, so the tile shows ~0 USD for weeks | Expected. The scope note in the UI explains it, and the history fills up month by month. |
| The budget changes in `lw-shared-aws-infra` and the constant drifts | A comment at the constant names the owner. A drift only shifts the colour bands, it does not hide cost. |
| Pulse cost not visible under the tag (tax, CE API, KMS `aws/ssm`, Scheduler) | Labelled as "not included". The budget in `lw-shared-aws-infra` uses the same filter, so both numbers match. |
| `compress = true` with cached uncompressed objects | CloudFront stores compressed variants separately (Accept-Encoding in the cache key). Old entries expire within the TTL. |
| Dev and prod share the tag value, so the dev tile shows project-wide cost | Intended: the budget is project-level. Documented in the caption. |

## Progress log

- 2026-12-19: 21.4 (#87), 21.2 (#88) and 21.1 (#89) merged. Dev and prod applied, and the frontend
  was deployed to both before the schema bump. `latest.json` is now served brotli-compressed
  (4.39 MB → 0.35–0.40 MB). 21.3 (#90) bumps the schema to 1.2, and 21.5 holds the docs.
- Deviation in 21.1: the chart note is language-neutral (`Project=vlc-pulse ≥ <date>`), because
  renderers receive no locale. The localized explanation is in the threshold caption.
