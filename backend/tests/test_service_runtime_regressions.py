from __future__ import annotations

import asyncio
from datetime import datetime, timedelta

import pytest
from app.services.comparison_engine import (
    ComparisonCriterion,
    ComparisonEngine,
    Item,
    score_item,
)
from app.services.deadline_management import DeadlineManager, DeadlineRule
from app.services.decision_support import evaluate_options
from app.tools.decision_tools import simulate_outcome


def test_comparison_uses_weighted_scores_for_ranking_and_ties():
    engine = ComparisonEngine()
    criteria = [
        ComparisonCriterion(name="quality", weight=0.7),
        ComparisonCriterion(name="cost", weight=0.3, better_is="lower"),
    ]

    result = engine.compare_items(
        [
            Item("a", "Option A", {"quality": 90, "cost": 80}),
            Item("b", "Option B", {"quality": 80, "cost": 10}),
        ],
        criteria=criteria,
    )

    assert result.ranked == ["b", "a"]
    ranked_scores = dict(result.get_ranked_items())
    assert ranked_scores == pytest.approx({"a": 0.69, "b": 0.83})

    tied = engine.compare_items(
        [
            Item("a", "Option A", {"quality": 50}),
            Item("b", "Option B", {"quality": 50}),
        ],
        criteria=[ComparisonCriterion(name="quality")],
    )
    assert tied.tie_groups == [["a", "b"]]


def test_decision_evaluation_accepts_missing_context():
    result = asyncio.run(
        evaluate_options(
            "decision-1",
            options=[
                {"id": "a", "name": "Option A", "attributes": {"benefit": 3}},
                {"id": "b", "name": "Option B", "attributes": {"benefit": 5}},
            ],
        )
    )

    assert result.success
    assert result.data is not None
    assert result.data["decision_id"] == "decision-1"


def test_score_item_applies_criterion_weight():
    result = asyncio.run(
        score_item(
            {"id": "item-1", "name": "Option", "attributes": {"quality": 90}},
            [{"name": "quality", "weight": 0.6}],
        )
    )

    assert result.success
    assert result.data is not None
    assert result.data["total_score"] == pytest.approx(0.54)


def test_deadline_warning_time_is_a_duration_from_now():
    manager = DeadlineManager(DeadlineRule(warning_threshold_hours=24))
    now = datetime.fromisoformat("2026-12-06T00:00:00+00:00")

    info = manager.check_deadline(now + timedelta(hours=48), now)
    assert info.time_until_warning == timedelta(hours=24)
    assert info.to_dict()["time_until_warning"] == 24 * 60 * 60

    already_in_warning = manager.check_deadline(now + timedelta(hours=12), now)
    assert already_in_warning.time_until_warning is None


def test_outcome_simulation_returns_bounded_outcome_lists():
    result = asyncio.run(simulate_outcome({"type": "generic"}))

    assert result.success
    assert result.data is not None
    assert len(result.data["expected_positive_outcomes"]) == 2
    assert len(result.data["expected_negative_outcomes"]) == 1
