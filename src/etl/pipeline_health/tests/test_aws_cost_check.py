"""
Tests for the AWS cost threshold health check (FEATURE-012, task 12.7).

RED first: these assertions fail until ``AwsCostCheck`` exists in
``pipeline_health.health_checks``. Uses ``botocore.stub.Stubber`` around
a real (never-network) boto3 ``ce`` client with an injected fixed clock.
"""

from __future__ import annotations

import os
import sys
from datetime import date, datetime
from typing import Any, Dict

import boto3
from botocore.stub import ANY, Stubber

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(__file__))))

from pipeline_health.health_checks import (  # noqa: E402
    AWS_COST_BUDGET_USD,
    AWS_COST_RED_THRESHOLD_USD,
    AWS_COST_YELLOW_THRESHOLD_USD,
    DEFAULT_COST_SCOPE,
    GREEN,
    RED,
    YELLOW,
    AwsCostCheck,
    CostScope,
)

FIXED_NOW = datetime(2026, 6, 15, 12, 0, 0)

#: Scope tracked long before FIXED_NOW, so history-parsing tests see "full"
#: months (FEATURE-021 coverage is tested separately in TestAwsCostCoverage).
ALWAYS_TRACKED = CostScope("Project", "vlc-pulse", date(2020, 1, 1))


def _cost_response(service_costs: Dict[str, float]) -> Dict[str, Any]:
    """Build a GetCostAndUsage response with one group per service."""
    return {
        "ResultsByTime": [
            {
                "Groups": [
                    {
                        "Keys": [service],
                        "Metrics": {
                            "UnblendedCost": {"Amount": str(amount), "Unit": "USD"}
                        },
                    }
                    for service, amount in service_costs.items()
                ]
            }
        ]
    }


def _monthly_history_response(months: list) -> Dict[str, Any]:
    """
    Build a GetCostAndUsage response with one ResultsByTime entry per month.

    Args:
        months: List of (month_str, {service: amount}) tuples, oldest first.
    """
    return {
        "ResultsByTime": [
            {
                "TimePeriod": {"Start": f"{month}-01", "End": f"{month}-01"},
                "Groups": [
                    {
                        "Keys": [service],
                        "Metrics": {
                            "UnblendedCost": {"Amount": str(amount), "Unit": "USD"}
                        },
                    }
                    for service, amount in service_costs.items()
                ],
            }
            for month, service_costs in months
        ]
    }


def _empty_history_response(num_months: int = 5) -> Dict[str, Any]:
    """A monthly-history response with `num_months` empty (no groups) months."""
    return {"ResultsByTime": [{"Groups": []} for _ in range(num_months)]}


def _add_history_stub(stubber: Stubber, response: Dict[str, Any] = None) -> None:
    """Queue the monthly-history get_cost_and_usage response (task 13.3)."""
    stubber.add_response(
        "get_cost_and_usage",
        response if response is not None else _empty_history_response(),
        {
            "TimePeriod": ANY,
            "Granularity": "MONTHLY",
            "Metrics": ["UnblendedCost"],
            "GroupBy": ANY,
            "Filter": ANY,
        },
    )


class TestAwsCostCheck:
    def test_total_under_yellow_band_is_green(self) -> None:
        client = boto3.client("ce", region_name="us-east-1")
        stubber = Stubber(client)
        stubber.add_response(
            "get_cost_and_usage",
            _cost_response({"AWS Lambda": 0.50, "Amazon S3": 0.75}),
            {
                "TimePeriod": ANY,
                "Granularity": "MONTHLY",
                "Metrics": ["UnblendedCost"],
                "GroupBy": ANY,
                "Filter": ANY,
            },
        )
        _add_history_stub(stubber)
        stubber.activate()

        check = AwsCostCheck(client, now_fn=lambda: FIXED_NOW)
        result = check.evaluate()

        assert result.status == GREEN
        stubber.assert_no_pending_responses()

    def test_total_between_80_and_100_percent_of_budget_is_yellow(self) -> None:
        client = boto3.client("ce", region_name="us-east-1")
        stubber = Stubber(client)
        stubber.add_response(
            "get_cost_and_usage",
            _cost_response({"AWS Lambda": 2.0, "Amazon S3": 0.5}),
            {
                "TimePeriod": ANY,
                "Granularity": "MONTHLY",
                "Metrics": ["UnblendedCost"],
                "GroupBy": ANY,
                "Filter": ANY,
            },
        )
        _add_history_stub(stubber)
        stubber.activate()

        check = AwsCostCheck(client, now_fn=lambda: FIXED_NOW)
        result = check.evaluate()

        assert result.status == YELLOW

    def test_total_at_or_above_budget_is_red(self) -> None:
        client = boto3.client("ce", region_name="us-east-1")
        stubber = Stubber(client)
        stubber.add_response(
            "get_cost_and_usage",
            _cost_response({"AWS Lambda": 4.0, "Amazon S3": 1.5}),
            {
                "TimePeriod": ANY,
                "Granularity": "MONTHLY",
                "Metrics": ["UnblendedCost"],
                "GroupBy": ANY,
                "Filter": ANY,
            },
        )
        _add_history_stub(stubber)
        stubber.activate()

        check = AwsCostCheck(client, now_fn=lambda: FIXED_NOW)
        result = check.evaluate()

        assert result.status == RED

    def test_excluded_registrar_services_do_not_contribute_to_total(self) -> None:
        client = boto3.client("ce", region_name="us-east-1")
        stubber = Stubber(client)
        stubber.add_response(
            "get_cost_and_usage",
            _cost_response(
                {
                    "AWS Lambda": 0.50,
                    "Amazon Registrar": 12.0,
                    "Amazon Route 53 Domains": 14.0,
                }
            ),
            {
                "TimePeriod": ANY,
                "Granularity": "MONTHLY",
                "Metrics": ["UnblendedCost"],
                "GroupBy": ANY,
                "Filter": ANY,
            },
        )
        _add_history_stub(stubber)
        stubber.activate()

        check = AwsCostCheck(client, now_fn=lambda: FIXED_NOW)
        result = check.evaluate()

        # Registrar/domain costs (26 USD) would push this red if counted;
        # excluding them keeps it green.
        assert result.status == GREEN
        assert result.details["included_total_usd"] == 0.5
        assert result.details["excluded_total_usd"] == 26.0

    def test_details_include_included_excluded_and_service_names(self) -> None:
        client = boto3.client("ce", region_name="us-east-1")
        stubber = Stubber(client)
        stubber.add_response(
            "get_cost_and_usage",
            _cost_response({"AWS Lambda": 1.0, "Amazon Registrar": 5.0}),
            {
                "TimePeriod": ANY,
                "Granularity": "MONTHLY",
                "Metrics": ["UnblendedCost"],
                "GroupBy": ANY,
                "Filter": ANY,
            },
        )
        _add_history_stub(stubber)
        stubber.activate()

        check = AwsCostCheck(client, now_fn=lambda: FIXED_NOW)
        result = check.evaluate()

        assert result.details["included_total_usd"] == 1.0
        assert result.details["excluded_total_usd"] == 5.0
        assert result.details["excluded_services"] == ["Amazon Registrar"]


class TestAwsCostMonthlyHistory:
    """FEATURE-013 task 13.3: last 5 fully-completed months, oldest-first."""

    def test_history_covers_last_five_months_oldest_first(self) -> None:
        client = boto3.client("ce", region_name="us-east-1")
        stubber = Stubber(client)
        stubber.add_response(
            "get_cost_and_usage",
            _cost_response({"AWS Lambda": 0.50}),
            {
                "TimePeriod": ANY,
                "Granularity": "MONTHLY",
                "Metrics": ["UnblendedCost"],
                "GroupBy": ANY,
                "Filter": ANY,
            },
        )
        months = [
            ("2026-01", {"AWS Lambda": 1.0, "Amazon S3": 0.2}),
            ("2026-02", {"AWS Lambda": 1.1, "Amazon S3": 0.25}),
            ("2026-03", {"AWS Lambda": 1.2, "Amazon S3": 0.3}),
            ("2026-04", {"AWS Lambda": 1.3, "Amazon S3": 0.35}),
            ("2026-05", {"AWS Lambda": 1.4, "Amazon S3": 0.4}),
        ]
        _add_history_stub(stubber, _monthly_history_response(months))
        stubber.activate()

        check = AwsCostCheck(client, now_fn=lambda: FIXED_NOW, scope=ALWAYS_TRACKED)
        result = check.evaluate()

        history = result.details["monthly_cost_by_service"]
        assert len(history) == 5
        assert [entry["month"] for entry in history] == [
            "2026-01",
            "2026-02",
            "2026-03",
            "2026-04",
            "2026-05",
        ]
        assert history[0]["services"] == {"AWS Lambda": 1.0, "Amazon S3": 0.2}
        assert history[-1]["services"] == {"AWS Lambda": 1.4, "Amazon S3": 0.4}
        stubber.assert_no_pending_responses()

    def test_history_excludes_registrar_services(self) -> None:
        client = boto3.client("ce", region_name="us-east-1")
        stubber = Stubber(client)
        stubber.add_response(
            "get_cost_and_usage",
            _cost_response({"AWS Lambda": 0.50}),
            {
                "TimePeriod": ANY,
                "Granularity": "MONTHLY",
                "Metrics": ["UnblendedCost"],
                "GroupBy": ANY,
                "Filter": ANY,
            },
        )
        months = [
            ("2026-05", {"AWS Lambda": 1.4, "Amazon Registrar": 12.0}),
        ]
        _add_history_stub(stubber, _monthly_history_response(months))
        stubber.activate()

        check = AwsCostCheck(client, now_fn=lambda: FIXED_NOW, scope=ALWAYS_TRACKED)
        result = check.evaluate()

        entry = result.details["monthly_cost_by_service"][0]
        assert "Amazon Registrar" not in entry["services"]
        assert entry["services"] == {"AWS Lambda": 1.4}

    def test_history_handles_empty_months(self) -> None:
        client = boto3.client("ce", region_name="us-east-1")
        stubber = Stubber(client)
        stubber.add_response(
            "get_cost_and_usage",
            _cost_response({"AWS Lambda": 0.50}),
            {
                "TimePeriod": ANY,
                "Granularity": "MONTHLY",
                "Metrics": ["UnblendedCost"],
                "GroupBy": ANY,
                "Filter": ANY,
            },
        )
        _add_history_stub(stubber, _empty_history_response())
        stubber.activate()

        check = AwsCostCheck(client, now_fn=lambda: FIXED_NOW, scope=ALWAYS_TRACKED)
        result = check.evaluate()

        history = result.details["monthly_cost_by_service"]
        assert len(history) == 5
        for entry in history:
            assert entry["services"] == {}

    def test_history_does_not_change_month_to_date_status(self) -> None:
        client = boto3.client("ce", region_name="us-east-1")
        stubber = Stubber(client)
        stubber.add_response(
            "get_cost_and_usage",
            _cost_response({"AWS Lambda": 4.0, "Amazon S3": 1.5}),
            {
                "TimePeriod": ANY,
                "Granularity": "MONTHLY",
                "Metrics": ["UnblendedCost"],
                "GroupBy": ANY,
                "Filter": ANY,
            },
        )
        _add_history_stub(stubber)
        stubber.activate()

        check = AwsCostCheck(client, now_fn=lambda: FIXED_NOW, scope=ALWAYS_TRACKED)
        result = check.evaluate()

        assert result.status == RED
        assert result.details["included_total_usd"] == 5.5


def _scoped_params(scope_filter: Dict[str, Any]) -> Dict[str, Any]:
    """Expected GetCostAndUsage params with an exact Filter (FEATURE-021)."""
    return {
        "TimePeriod": ANY,
        "Granularity": "MONTHLY",
        "Metrics": ["UnblendedCost"],
        "GroupBy": ANY,
        "Filter": scope_filter,
    }


def _evaluate_with_total(total: float) -> str:
    """Run the check against a single-service month-to-date total."""
    client = boto3.client("ce", region_name="us-east-1")
    stubber = Stubber(client)
    stubber.add_response(
        "get_cost_and_usage",
        _cost_response({"AWS Lambda": total}),
        _scoped_params(DEFAULT_COST_SCOPE.to_filter()),
    )
    _add_history_stub(stubber)
    stubber.activate()
    return AwsCostCheck(client, now_fn=lambda: FIXED_NOW).evaluate().status


class TestAwsCostScope:
    """FEATURE-021 task 21.2: Pulse-only cost, bands aligned with the budget."""

    PULSE_FILTER = {
        "Tags": {"Key": "Project", "Values": ["vlc-pulse"], "MatchOptions": ["EQUALS"]}
    }

    def test_default_scope_is_project_vlc_pulse(self) -> None:
        assert DEFAULT_COST_SCOPE == CostScope(
            "Project", "vlc-pulse", date(2026, 12, 11)
        )
        assert DEFAULT_COST_SCOPE.to_filter() == self.PULSE_FILTER

    def test_both_calls_send_the_pulse_tag_filter(self) -> None:
        client = boto3.client("ce", region_name="us-east-1")
        stubber = Stubber(client)
        stubber.add_response(
            "get_cost_and_usage",
            _cost_response({"AWS Lambda": 0.5}),
            _scoped_params(self.PULSE_FILTER),
        )
        stubber.add_response(
            "get_cost_and_usage",
            _empty_history_response(),
            _scoped_params(self.PULSE_FILTER),
        )
        stubber.activate()

        AwsCostCheck(client, now_fn=lambda: FIXED_NOW).evaluate()

        stubber.assert_no_pending_responses()

    def test_injected_scope_changes_the_filter(self) -> None:
        scope = CostScope("Repository", "owner/repo", date(2026, 1, 1))
        client = boto3.client("ce", region_name="us-east-1")
        stubber = Stubber(client)
        for response in (
            _cost_response({"AWS Lambda": 0.5}),
            _empty_history_response(),
        ):
            stubber.add_response(
                "get_cost_and_usage", response, _scoped_params(scope.to_filter())
            )
        stubber.activate()

        AwsCostCheck(client, now_fn=lambda: FIXED_NOW, scope=scope).evaluate()

        stubber.assert_no_pending_responses()

    def test_bands_derive_from_the_budget(self) -> None:
        assert AWS_COST_BUDGET_USD == 3.0
        assert AWS_COST_YELLOW_THRESHOLD_USD == 2.4
        assert AWS_COST_RED_THRESHOLD_USD == 3.0

    def test_band_edges(self) -> None:
        assert _evaluate_with_total(2.39) == GREEN
        assert _evaluate_with_total(2.40) == YELLOW
        assert _evaluate_with_total(2.99) == YELLOW
        assert _evaluate_with_total(3.00) == RED

    def test_summary_states_the_project_scope(self) -> None:
        client = boto3.client("ce", region_name="us-east-1")
        stubber = Stubber(client)
        stubber.add_response(
            "get_cost_and_usage",
            _cost_response({"AWS Lambda": 0.5}),
            _scoped_params(self.PULSE_FILTER),
        )
        _add_history_stub(stubber)
        stubber.activate()

        result = AwsCostCheck(client, now_fn=lambda: FIXED_NOW).evaluate()

        assert "Project=vlc-pulse" in result.summary


def _history_for(now: datetime) -> list:
    """Evaluate the check at *now* with empty Cost Explorer responses."""
    client = boto3.client("ce", region_name="us-east-1")
    stubber = Stubber(client)
    stubber.add_response(
        "get_cost_and_usage",
        _cost_response({}),
        _scoped_params(DEFAULT_COST_SCOPE.to_filter()),
    )
    _add_history_stub(stubber)
    stubber.activate()
    result = AwsCostCheck(client, now_fn=lambda: now).evaluate()
    return result.details["monthly_cost_by_service"]


class TestAwsCostCoverage:
    """FEATURE-021 task 21.3: coverage per history month + details.scope."""

    def test_months_before_tracking_are_untracked_with_null_services(self) -> None:
        history = _history_for(datetime(2027, 1, 5, 12, 0, 0))

        assert [entry["month"] for entry in history] == [
            "2026-08",
            "2026-09",
            "2026-10",
            "2026-11",
            "2026-12",
        ]
        assert [entry["coverage"] for entry in history] == [
            "untracked",
            "untracked",
            "untracked",
            "untracked",
            "partial",
        ]
        assert all(entry["services"] is None for entry in history[:4])
        assert history[4]["services"] == {}

    def test_months_after_tracking_start_are_full_across_the_year_boundary(
        self,
    ) -> None:
        history = _history_for(datetime(2027, 3, 1, 0, 0, 0))

        coverage = {entry["month"]: entry["coverage"] for entry in history}
        assert coverage == {
            "2026-10": "untracked",
            "2026-11": "untracked",
            "2026-12": "partial",
            "2027-01": "full",
            "2027-02": "full",
        }

    def test_empty_results_still_yield_five_entries(self) -> None:
        assert len(_history_for(datetime(2027, 6, 15, 12, 0, 0))) == 5

    def test_details_expose_the_scope(self) -> None:
        client = boto3.client("ce", region_name="us-east-1")
        stubber = Stubber(client)
        stubber.add_response(
            "get_cost_and_usage",
            _cost_response({"AWS Lambda": 0.1}),
            _scoped_params(DEFAULT_COST_SCOPE.to_filter()),
        )
        _add_history_stub(stubber)
        stubber.activate()

        result = AwsCostCheck(client, now_fn=lambda: FIXED_NOW).evaluate()

        assert result.details["scope"] == {
            "tag_key": "Project",
            "tag_value": "vlc-pulse",
            "tracked_since": "2026-12-11",
        }
