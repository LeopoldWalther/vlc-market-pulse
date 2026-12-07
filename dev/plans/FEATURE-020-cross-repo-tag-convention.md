# FEATURE-020 — Adopt the cross-repo AWS tag convention

**Status:** 🟢 Complete · **Effort:** S–M (~5–6 h) · **Priority:** Medium
**Branch root:** `feature/cross-repo-tag-convention` · **Created:** 2026-12-03 · **Updated:** 2026-12-07

> Authored by `/architect`. Reviewed by `/reviewer` (see `dev/reviews/REVIEW-FEATURE-020.md`).
> Implemented by `/implementer` from `dev/plans/technical/FEATURE-020-technical-plan.yaml`
> (its task IDs 20.1–20.5 supersede the phase numbering below).
> Origin: owner decision of 2026-12-03, relayed by the `vlc-market-oracle` session: one AWS tag
> convention for all VLC repositories, so that all VLC cost falls under one budget filter
> `Project=vlc-housing` (the budget itself is declared in `vlc-housing-oracle`, not here).

## Objective

Every AWS resource this repository manages carries the shared tag set, and nothing else for
cost/ownership:

| Key | Value here | Required |
|---|---|---|
| `Project` | `vlc-housing` | yes |
| `Repository` | `LeopoldWalther/vlc-market-pulse` | yes |
| `Environment` | `dev` \| `prod` \| `shared` | yes |
| `ManagedBy` | `terraform` (lowercase) | yes |
| `Component` | see [Component values](#component-values) | optional, used here |
| `Name` | only where a service displays it | see below |

Keys are PascalCase and case-sensitive. **Only tags change** — no resource is renamed or replaced.

## Context

Ground truth (code on `main` at `f153c3d`, live tags via the Resource Groups Tagging API, 2026-12-03):

- **No `default_tags` anywhere.** Each module repeats a literal block
  `{ Name, Environment, ManagedBy, Project }` on ~30 resources.
- **Three different `Project` values today:** `valencia-real-estate` (lambda_*, s3, secrets,
  pipeline_orchestrator), `vlc-real-estate-analytics` (sns), none (frontend, ACM, CloudFront,
  bootstrap, shared/github-oidc). One `aws_lambda_function`-adjacent block in `lambda_bronze`
  lacks `Project`.
- **`ManagedBy = "Terraform"`** (capital T) in `modules/sns` — violates the convention.
- **Untagged today:** both frontend CloudFront distributions (`E12XQJO7PC0L55`, `E2N85NF7XDZF9F`),
  frontend asset buckets, ACM certificates, the state bucket `vlc-real-estate-analytics-tf-state`,
  the OIDC provider and `vlc-workload-boundary` (only `ManagedBy` + `Name`), IAM roles in
  `shared/github-oidc`.
- **Stacks and how they are applied:**
  - `environments/dev`, `environments/prod` — CI (`terraform-deploy.yml`, apply role), each with a
    default and a `us_east_1` provider.
  - `shared/github-oidc` — **local apply only**.
  - `bootstrap` — local apply only.
- **Apply role already holds tag/untag actions** for every taggable type in dev/prod (IAM role,
  Lambda, Logs, States, Events, CloudWatch alarms, SNS, `s3:PutBucketTagging`, Secrets Manager,
  CloudFront, ACM). No IAM change should be needed — verified in task 20.1, not assumed.
- **Not taggable / not affected:** `aws_route53_record`, `aws_lambda_layer_version`,
  `aws_scheduler_schedule` (no `tags` argument in provider 5.100), CloudFront cache policies and
  OAC, S3 sub-resources, IAM inline policies, Lambda permissions, event targets.
- **Smoke-test coupling:** a merge touching `modules/lambda_bronze/` or
  `modules/pipeline_orchestrator/` makes the dev smoke job run the **full** dev pipeline, which
  spends Idealista quota (100 requests/month, shared by dev and prod).
- **Outside Terraform (out of scope, flagged):** EventBridge rule `updateListingsweekly` and IAM role
  `idealistaLambdaS3` — untagged legacy leftovers from before the Terraform era.

## Dependencies

- None blocking. Interacts with **FEATURE-019 task 19.6** (removes the `secrets` module): if 19.6
  lands first, the secrets simply disappear from this plan's diff; if 020 lands first, the four
  secrets are retagged and later deleted. Either order is safe; **do not run both in one PR.**
- Unblocks: the cross-repo budget `Project=vlc-housing` in `vlc-housing-oracle` seeing this repo's cost.

## Approach

**Primary design: provider `default_tags` in every root, one `Component` tag per module.**

- Each root's `provider "aws"` blocks (including the `us_east_1` aliases) get
  `default_tags { tags = { Project, Repository, Environment, ManagedBy } }`. The values live once
  per root in a `locals { common_tags = … }`; `Environment` comes from `var.environment`
  (`shared` for `shared/github-oidc` and `bootstrap`).
- Modules **drop** `Project`, `Environment`, `ManagedBy` and `Name` from their literal blocks and
  set only `tags = local.tags` with `local.tags = { Component = "<component>" }`. Resource tags merge
  over `default_tags`, so the result is the full set.
- This follows the existing codebase rule *one place to change* (Single Responsibility for the
  tag policy: the root owns cross-cutting tags, the module owns only what it knows — its component).
  No new module/abstraction is introduced; a shared `tags` module would be over-engineering for
  four keys.

**Why not a `tags` variable passed into every module (alternative)?** It works on provider < 5 and
makes the full set visible per resource, but needs a new variable in 9 modules and 2×9 call sites.
`default_tags` has been stable since provider 5.x (pinned to 5.100) and also catches resources
nobody remembered to tag (frontend, ACM, CloudFront) — which is exactly today's gap.

**`Name` tags:** none of the services here (Lambda, S3, Logs, States, Events, SNS, CloudWatch,
Secrets Manager, CloudFront, ACM, IAM) displays a `Name` tag as the resource's label; each has a
native name that already equals the `Name` value. The plan therefore **removes all `Name` tags**.
Pending owner confirmation (open question Q1).

### Component values

| Component | Resources |
|---|---|
| `bronze` | `lambda_bronze` (collector Lambda, role, log group, alarm) |
| `silver` | `lambda_silver` |
| `gold` | `lambda_gold` |
| `orchestration` | `pipeline_orchestrator` (state machine, roles, schedule log group) |
| `pipeline-health` | `lambda_pipeline_health` |
| `storage` | `s3` (listings bucket), `secrets` (until 19.6) |
| `alerting` | `sns` |
| `frontend` | `frontend` module, ACM certificates in the env roots |
| `ci` | `shared/github-oidc` |
| `terraform-state` | `bootstrap` |

### Phase 1 — Guard rail and inventory

- **20.1 Tag-convention check (TDD).** `dev/tools/check_tag_convention.py` + pytest: fails on any
  `.tf` under `infrastructure/` that sets `Project`, `Environment`, `ManagedBy`, `Repository` or
  `Name` in a resource `tags` block, on a root `provider "aws"` without `default_tags`, or on a
  `Component` value outside the table above. Write tests against fixture `.tf` snippets first
  (red), then the checker (green). Wire it into `pre-commit` and `python-test.yml`. Also record the
  simulate-principal-policy result for the apply role's tag actions on the ACM/CloudFront/S3
  frontend ARNs (expected `allowed`; if not, task 20.1b adds them in `shared/github-oidc`, local apply).

### Phase 2 — Locally applied stacks (owner runs the applies)

- **20.2 `shared/github-oidc`** — `default_tags` with `Environment = "shared"`,
  `Component = "ci"`; strip literal blocks. `terraform plan`: only `tags`/`tags_all` in-place updates
  on the OIDC provider, three roles, two policies. **Owner applies locally.**
- **20.3 `bootstrap`** — same for the state bucket (`Component = "terraform-state"`). Plan must show
  one in-place tag update, nothing else (the bucket has `force_destroy = true`; any replacement in
  the plan is a hard stop).

### Phase 3 — dev and prod (CI)

- **20.4 Env roots + all modules in one PR.** `default_tags` on both providers in
  `environments/dev` and `environments/prod`; every module reduced to `Component`. One PR on
  purpose: it touches `modules/lambda_bronze`, so the smoke job runs the full dev pipeline **once**
  (≈ 10–15 Idealista requests). Merge on a weekday well after the Sunday prod run so the monthly
  quota keeps headroom. The PR's plan comment must show **0 to add, 0 to destroy** for dev and prod.
- **20.5 prod rollout.** Dispatch `terraform-deploy.yml` for prod, owner approves. Never start the
  prod state machine by hand.

### Phase 4 — Verify and document

- **20.6 Verification + docs.** Tagging-API sweep (eu-central-1 + us-east-1) and
  `aws iam list-role-tags` for the IAM roles: every resource of this repo carries
  `Project=vlc-housing`, `Repository`, `Environment`, `ManagedBy=terraform`, `Component`; none
  carries `valencia-real-estate` / `vlc-real-estate-analytics`. Update `CLAUDE.md` (new "Tagging"
  section), `documentation/` infra docs, `dev/plans/README.md`. Owner activates `Repository` and `Component` as cost
  allocation tags in Billing. Reply to the oracle session with the
  result.

## Files

- **Create:** `dev/tools/check_tag_convention.py`, `dev/tools/tests/test_check_tag_convention.py`
  (+ fixtures).
- **Modify:** `infrastructure/{environments/dev,environments/prod,shared/github-oidc,bootstrap}/providers.tf`
  (+ `locals`), `infrastructure/modules/*/main.tf` (all 9), `.pre-commit-config.yaml`,
  `.github/workflows/python-test.yml`, `CLAUDE.md`, `documentation/*` (infra/tagging),
  `dev/plans/README.md`.
- **Do not touch:** `src/**`, resource names, Lambda code; stray files
  `environments/dev/tfplan-health-fix`, `environments/prod/response.json`.

## Test strategy

- **Unit:** checker tests — compliant snippet passes; each forbidden key in a resource block fails;
  provider without `default_tags` fails; `us_east_1` alias without `default_tags` fails; unknown
  `Component` fails; `tags` in a `default_tags` block is not flagged.
- **Integration (plan-level):** for every stack, `terraform plan` shows only `~ update in-place` on
  `tags`/`tags_all`; **any `-/+` or `destroy` is a stop.** `terraform validate` + `fmt -check` in CI.
- **Live:** tagging-API sweep in 20.6; dev smoke run green; next scheduled prod run green
  (Pipeline Health tab).
- **Edge cases:** `tags_all` perpetual diff (provider 5.x with identical resource/default keys —
  avoided by removing duplicates); ACM certificate in `us_east_1` gets tags via the alias provider;
  IAM roles do not appear in the tagging API → separate `list-role-tags` check.

## Estimated monthly cloud cost

**No change ($0.00).** Tags are free. One-off: ~10–15 Idealista requests for the single dev smoke
run (external quota, not money). Budget target (< $5/month) unaffected.

## Success criteria

- All dev/prod/shared/bootstrap plans after apply show **No changes**.
- Tagging-API sweep: 100 % of this repo's taggable resources carry the five keys with the values
  above; zero resources with `Project` ∈ {`valencia-real-estate`, `vlc-real-estate-analytics`}.
- No resource replaced or renamed (plan evidence linked in the progress log).
- `check_tag_convention.py` green in pre-commit and CI.
- Exactly one dev pipeline execution caused by this feature; next scheduled prod run SUCCEEDED.

## Open questions & risks

| # | Question / risk | Proposal |
|---|---|---|
| Q1 | Remove `Name` everywhere? None of our services shows it as a label. | Yes, remove. The oracle session confirms this matches the convention; owner sign-off at review. |
| Q2 | Use `Component` at all? It is optional. | Yes — answers "what does each layer cost". |
| Q3 | Legacy `updateListingsweekly` rule and `idealistaLambdaS3` role (outside Terraform). | Separate cleanup (delete after checking they are unused), not retag. |
| Q4 | Cost Explorer: tags must be **activated as cost allocation tags** in Billing. | Resolved 2026-12-03 (oracle session): `Project`, `project`, `Environment` already active. `Repository` and `Component` can only be activated once resources carry them → owner's Billing step after 20.5, listed in 20.6. |
| R1 | Plan shows a replacement (e.g. provider quirk). | Hard stop, investigate; never apply a `-/+`. |
| R2 | Apply role lacks a tag action for a newly tagged type. | Caught in 20.1 by simulation; fix in `shared/github-oidc` (local apply) before 20.4. |
| R3 | Idealista quota from the dev smoke run. | One PR for all modules, merge mid-week. |
| R4 | Cost-allocation history: old `valencia-real-estate` cost stays under the old value. | Accepted; the budget counts forward from the switch. |

## Progress log

- **2026-12-03** — Plan drafted by `/architect` at the request of the `vlc-market-oracle` session
  (owner decision of the same day). Not reviewed, nothing applied.
- **2026-12-03** — Oracle session feedback: design matches the convention; Q4 resolved
  (`Project`/`Environment` already active as cost allocation tags; `Repository`/`Component` are an
  owner Billing step after the applies).
- **2026-12-03** — Owner asked to plan and apply. Reviewed: ⚠️ changes recommended, folded into
  the technical plan (checker wired to the real tree only after the retag; local stacks merged
  into one task). 5 tasks, ~4.5 h.
- **2026-12-03** — 20.1 checker merged (PR #74; 17 tests, 94 % coverage).
- **2026-12-03** — 20.2 applied locally after owner approval (PR #75): `bootstrap` 0/1/0;
  `shared/github-oidc` in two steps (OIDC provider via `-target` first, because the trust and
  guard-rail documents were deferred to apply time; the re-plan then showed tags only), 0/10/0 in
  total. Follow-up plans empty; `simulate_apply_role.py --role github-actions-apply`: 0 failures.
- **2026-12-03** — 20.3 merged (PR #76) after owner approval. Dev deploy
  [run 47163250873](https://github.com/LeopoldWalther/vlc-market-pulse/actions/runs/47163250873):
  0/26/0, smoke execution `gha-smoke-47163250873-1` SUCCEEDED (the single dev run of this feature).
  Prod deploy [run 47163775547](https://github.com/LeopoldWalther/vlc-market-pulse/actions/runs/47163775547)
  approved by the owner's instruction: 0/26/0. Tagging-API sweep: 48 resources carry the full set,
  0 left with `valencia-real-estate` / `vlc-real-estate-analytics`; all 12 workload roles tagged
  `vlc-housing`.
- **2026-12-03** — 20.4: checker enforced on `infrastructure/` in `terraform-validate` and
  pre-commit.
- **2026-12-03** — 20.5 docs: tagging section in `CLAUDE.md` and `documentation/CI_CD.md`.
  Open at that point: the first scheduled prod run after the retag.
- **2026-12-05** — Follow-up (PR #79, hint from `lw-shared-aws-infra`): `var.environment` in the dev
  and prod roots no longer describes `staging`; a `validation` block allows only `dev` or `prod`.
  Plans empty, dev deploy green.
- **2026-12-06** — `lw-shared-aws-infra` activated `Repository` and `Component` as cost allocation
  tags via Terraform; it alone manages activation and the `Project=vlc-housing` budget filter
  (no manual Billing step).
- **2026-12-06** — Resources outside Terraform: the four Idealista SSM parameters tagged with the
  full set and `ManagedBy=manual` (owner approved the value; `Component=bronze`). Legacy resources
  of the pre-Terraform Lambda deleted on the owner's go: EventBridge rule `updateListingsweekly`,
  IAM roles `idealistaLambdaS3` (FullAccess policies) and `getValencianListings-role-gmj22hqc`, its
  customer-managed policy and the log group `/aws/lambda/getValencianListings`. Lambda layer
  `requests_Layer` (untaggable, unused) kept. Scheduler schedules and Lambda layers cannot be tagged.
- **2026-12-07** — Scheduled prod run of 2026-12-06 13:00 CET SUCCEEDED (first after the retag),
  bronze sale/rent files written. 20.5 done; feature complete.
