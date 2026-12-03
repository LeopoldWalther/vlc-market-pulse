# Review — FEATURE-020: Adopt the cross-repo AWS tag convention

**Reviewer:** `/reviewer` · **Date:** 2026-12-03 · **Plan:** [FEATURE-020](../plans/FEATURE-020-cross-repo-tag-convention.md)
**Verdict:** ⚠️ Changes Recommended (folded into the technical plan; no return to `/architect` needed)

## Summary

The plan is sound: provider `default_tags` per root plus one `Component` tag per module is the
smallest change that fixes today's three `Project` values and the untagged frontend/ACM/CloudFront
resources. The one blocker is ordering: wiring the tag checker into CI before the code is retagged
turns every PR red. Everything else is sequencing and evidence.

## Strengths

- ✅ Ground truth is checked live (tagging API), not only in code; untagged resources are named.
- ✅ `default_tags` catches resources nobody remembered to tag — the actual gap today.
- ✅ No new abstraction (no shared tags module): the simplest design that meets the convention.
- ✅ Quota coupling of the smoke job is recognised and contained (one PR for all modules).
- ✅ Hard stop on any `-/+` in a plan.

## Findings

### 🔴 H1 — Checker wired into CI before the tree is compliant

- **Problem:** 20.1 adds `check_tag_convention.py` to pre-commit and CI first; the current tree
  violates it in ~30 places, so every PR (including 20.2/20.4) fails until 20.4 is merged.
- **Impact:** blocked PRs or a temptation to bypass hooks.
- **Recommendation:** 20.1 builds and tests the checker against **fixtures only**. Wiring it to
  the real tree (pre-commit + `terraform-validate.yml`) moves to the last code task, after dev and
  prod are retagged.
- **Evidence:** `grep` shows literal `Project`/`ManagedBy`/`Name` in 9 modules.

### 🟡 M1 — Tests for `dev/tools` are not collected anywhere

- **Problem:** `python-test.yml` and the pre-commit pytest hook only cover `src/etl/**`;
  `dev/tools/` has no tests today.
- **Recommendation:** run `pytest dev/tools/tests/` as a step in `terraform-validate.yml`
  (already triggered on `infrastructure/**`) and add `dev/**` to its PR paths. Do not extend the
  `src/etl` coverage gate.
- **Effort:** S

### 🟡 M2 — Two locally applied stacks belong in one task

- **Problem:** 20.2 (`shared/github-oidc`) and 20.3 (`bootstrap`) are both owner-local applies
  with a trivial diff; two PRs add review overhead without risk reduction.
- **Recommendation:** one task/PR, two separate plans and two separate owner approvals.
- **Effort:** S

### 🟡 M3 — Permission evidence before the CI apply

- **Problem:** the plan asserts the apply role can tag every type; removing `Name` also needs the
  *untag* actions (S3 replaces the whole tag set via `PutBucketTagging`).
- **Recommendation:** before merging the env task, run `simulate_apply_role.py --role
  github-actions-apply` (must stay 34/34) and check the PR's dev/prod plan comment shows only
  `~ update in-place`. Code review confirms: `iam:TagRole/UntagRole`, `lambda:`, `logs:`,
  `states:`, `events:`, `cloudwatch:`, `sns:`, `secretsmanager:` Tag/Untag, `s3:PutBucketTagging`
  (listings + frontend buckets), `cloudfront:Tag/UntagResource`,
  `acm:AddTagsToCertificate/RemoveTagsFromCertificate` are all present; no IAM statement in this
  repo conditions on `aws:ResourceTag/*`, so changing `Project` cannot revoke a permission.
- **Effort:** S

### 🟡 M4 — FEATURE-019 interaction

- **Problem:** `modules/secrets` still sets `Project=valencia-real-estate`; if left untouched the
  literal overrides `default_tags` until 19.6 deletes it.
- **Recommendation:** retag it in the env task like every other module (`Component = "storage"`).
  Whichever of 19.6/20.x merges second rebases; never both in one PR.
- **Effort:** S

### 🟢 L1 — Keep the checker small

- **Suggestion:** a regex/line scanner over `infrastructure/**/*.tf` (no HCL parser dependency);
  one function per rule, a `Violation` dataclass, exit code 1 on any violation.
- **Why:** it is a guard rail, not a product; pure functions are enough (CLAUDE.md allows them for
  stateless checks).

### 🟢 L2 — Quota budget for December

- **Suggestion:** record the arithmetic in the progress log: 4 scheduled prod runs (~14 requests
  each) + 1 dev smoke run (~14) ≈ 70 of 100.

## Alternatives considered

- **`tags` variable per module** — explicit, but 9 new variables and 18 call sites, and still
  misses resources outside modules (ACM in the roots). Stick with `default_tags`.
- **Retag with the Tagging API outside Terraform** — fast, but Terraform would revert it on the
  next apply. Rejected.

## Risks

| Risk | Likelihood | Impact | Severity | Mitigation |
| --- | --- | --- | --- | --- |
| Plan shows a replacement | Low | High | 🔴 | Hard stop; inspect plan JSON for `delete` actions before any apply |
| Perpetual `tags_all` diff | Low | Low | 🟢 | No duplicate keys between resource tags and `default_tags`; follow-up plan must be empty |
| Apply role missing a tag action | Low | Med | 🟡 | M3 simulation + PR plan comment; dev apply fails safely (tags only) |
| Idealista quota | Low | Med | 🟡 | One module PR, merge mid-week, no prod manual runs |
| Stale budget attribution | Med | Low | 🟢 | Accepted; cost counts under `vlc-housing` from the switch |

## Effort check

- **Plan estimate:** S–M (~5–6 h)
- **Reviewer estimate:** S (~4.5 h) — confidence High
- **Why it differs:** merging the two local stacks into one task; no IAM change expected.

## Reuse & conflicts

- **Reuse:** `infrastructure/shared/github-oidc/simulate_apply_role.py` (permission evidence),
  `terraform-validate.yml` plan comment (diff evidence), `dev/tools/validate_workflow.py` style for
  the checker.
- **Conflict / coordinate with:** FEATURE-019 task 19.6 (same files under `modules/secrets` and the
  env roots).

## Approval criteria

- **Blockers (must fix):** H1 — done in the technical plan (checker wired in 20.4).
- **Recommended:** M1–M4 — done in the technical plan.
- **Optional:** L1, L2.

## Next step

`/implementer FEATURE-020`. Every apply waits for the owner's explicit approval of the shown plan.

---

### Post-implementation notes
*Filled in after the task ships.*

- **Worked well:** <…>
- **Missed in review:** <…>
- **Estimated vs. actual:** <X> vs. <Y>
