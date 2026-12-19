# Feature plans

Feature plans for this repository, produced by the **Architect · Review · Implement** workflow
(see [`.claude/WORKFLOW.md`](../../.claude/WORKFLOW.md)). Each feature is broken into
small, version-controlled, independently testable tasks.

## Features

| ID | Title | Status | Branch | Effort | Priority | Owner |
|----|-------|--------|--------|--------|----------|-------|
| FEATURE-003 | Silver cleaning Lambda (bronze → cleaned listings) | 🟢 | `feature/silver-cleaning-lambda` | 1.5–2 d | High | /implementer |
| FEATURE-004 | Gold aggregation Lambda (silver → aggregations JSON) | 🟢 | `feature/gold-aggregation-lambda` | 1–1.5 d | High | Unassigned |
| FEATURE-005 | Static visualization web app (S3 + CloudFront) | 🟢 | `feature/static-visualization-webapp` | 1.5–2 d | Medium | Unassigned |
| FEATURE-006 | Prod promotion: wire silver + gold lambdas in prod | 🟢 | `feature/prod-promotion-silver-gold` | ~7 h | High | Unassigned |
| FEATURE-007 | Step Functions orchestration (bronze → silver → gold) | 🟢 | `feature/step-functions-orchestration` | 12–16 h | Medium | Unassigned |
| FEATURE-008 | OOP/SOLID refactor of the ETL pipeline | 🟢 | `feature/oop-refactor-pipeline` | M (~1.5–2 d) | Medium | /implementer |
| FEATURE-009 | Frontend redesign: clean, modern, mobile-first dashboard | 🟢 | `feature/frontend-redesign` | M–L (~16.5–18 h) | Medium | Unassigned |
| FEATURE-010 | Rolling 3-month median for rent/sale KPI tiles | 🟢 | `feature/rolling-3m-median-kpis` | M (~1–1.5 d) | Medium | /implementer |
| FEATURE-011 | Dashboard tabs & Data Basis (deployed dev+prod) | ✅ | `feature/dashboard-tabs-data-basis` | L (~3–3.5 d) | Medium | /implementer |
| FEATURE-012 | Pipeline Health monitoring (traffic light: bronze/silver/gold, API quota, AWS cost) | 🟢 | `feature/pipeline-health-monitoring` | L (~3.5–4 d) | Medium | /implementer |
| FEATURE-013 | Pipeline Health tab — detailed views & history (Medallion diagram, 4 KPI history charts, threshold captions) | 🟢 | `feature/pipeline-health-detail-views` | L (~35 h) | Medium | /implementer |
| FEATURE-014 | Dashboard UX refinements: health thresholds, trend counts, population dropdown, footer cleanup, Data Basis shared filter-bar | 🟢 | `feature/dashboard-ux-refinements` | M–L (~22.5 h) | Medium | /implementer |
| FEATURE-016 | Data Basis: district/neighbourhood dimensions + population split for the remaining 4 charts (follow-up to FEATURE-014, split by /reviewer) | 🟢 | `feature/data-basis-dimensioned-filters` | M (~11.5 h, pending own review) | Medium | Unassigned |
| FEATURE-017 | Subdomain-scoped certificates; hand `leopoldwalther.com` ownership to the website repository | 🟢 | `feature/subdomain-scoped-certificates` | S (~4.25 h) | Medium | /implementer |
| FEATURE-018 | Working, secure Terraform deploys from GitHub Actions (PR plan, dev auto-apply, gated prod) | 🟢 | `feature/ci-terraform-deploy` | M (~10–12 h) | High | Unassigned |
| FEATURE-019 | Move the Idealista credentials from Secrets Manager to SSM Parameter Store (saves ~$1.60/month) | 🟢 | `feature/ssm-parameter-store-credentials` | M (~8 h) | Low | Unassigned |
| FEATURE-020 | Adopt the cross-repo AWS tag convention (`Project=vlc-housing`, `Repository`, `Environment`, `ManagedBy`, `Component`) via provider `default_tags` | 🟢 | `feature/cross-repo-tag-convention` | S–M (~5–6 h) | Medium | Unassigned |
| FEATURE-021 | Pulse-scoped AWS cost on the dashboard (`Project=vlc-pulse`, budget-aligned bands) + CloudFront compression for data | 🔵 | `feature/pulse-scoped-aws-cost` | S–M (~6 h) | Medium | Unassigned |

**Status:** 🔵 planned · 🟡 in progress · 🟢 complete · 🔴 blocked · ⚪ superseded

## Dependencies

```mermaid
graph TD
    F003[FEATURE-003 Silver cleaning] --> F004[FEATURE-004 Gold aggregation]
    F004 --> F005[FEATURE-005 Visualization web app]
    F003 --> F006[FEATURE-006 Prod promotion]
    F004 --> F006
    F003 --> F007[FEATURE-007 Step Functions orchestration]
    F004 --> F007
    F007 --> F006
    F003 --> F008[FEATURE-008 OOP/SOLID refactor]
    F004 --> F008
    F008 -.-> F007
    F005 --> F009[FEATURE-009 Frontend redesign]
    F006 --> F009
    F004 --> F010[FEATURE-010 Rolling 3-month median KPIs]
    F008 --> F010
    F009 --> F010
    F004 --> F011[FEATURE-011 Dashboard tabs & Data Basis]
    F010 --> F011
    F011 --> F012[FEATURE-012 Pipeline Health monitoring]
    F012 --> F013[FEATURE-013 Pipeline Health detail views]
    F011 --> F014[FEATURE-014 Dashboard UX refinements]
    F013 --> F014
    F014 --> F016[FEATURE-016 Data Basis dimensioned filters]
    F018[FEATURE-018 CI Terraform deploys]
    F018 --> F019[FEATURE-019 SSM Parameter Store credentials]
    F018 --> F020[FEATURE-020 Cross-repo tag convention]
```

## Workflow at a glance

1. **Architect** — `/architect <goal>` writes a plan here as `FEATURE-XXX-<slug>.md`.
2. **Review** — `/reviewer FEATURE-XXX` emits the review and the executable technical plan.
3. **Implement** — `/implementer FEATURE-XXX` works the technical plan branch by branch.
4. **Ship** — push and open a PR referencing the feature ID.

## Where things live

- **Plans:** `dev/plans/FEATURE-XXX-<slug>.md`
- **Reviews:** `dev/reviews/REVIEW-FEATURE-XXX.md`
- **Technical plans (executable):** `dev/plans/technical/FEATURE-XXX-technical-plan.yaml`
- **Implementation notes (optional):** `dev/plans/implementations/`

## Status source of truth

The technical-plan YAML is authoritative for task progress. This README and each top-level feature
file mirror its aggregated status. Before opening a PR, run the consistency check:

```bash
python dev/tools/validate_workflow.py
```

## Branch naming

- `feature/<feature-slug>/<phase>.<step>-<desc>` — feature work (hierarchical, one branch per task)
- `bugfix/<desc>` · `refactor/<desc>` · `docs/<topic>` · `test/<desc>` — other changes
