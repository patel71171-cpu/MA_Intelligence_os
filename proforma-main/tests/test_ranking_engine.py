"""Tests for the multi-deal ranking engine.

Expected values are hand-computed from the stated inputs in each docstring,
not copied from the implementation.
"""

from __future__ import annotations

import pytest
from src.ranking import DealMetrics, RankingEngine, normalize
from src.ranking.engine import RANKING_CATEGORIES


# --------------------------------------------------------------------------- #
# Normalization primitives
# --------------------------------------------------------------------------- #
def test_normalize_two_points_hand_computed():
    """Values 10 and 30 → 0.0 and 1.0 (min-max)."""
    out = normalize({"a": 10.0, "b": 30.0})
    assert out == {"a": 0.0, "b": 1.0}


def test_normalize_lower_is_better_inverts():
    """EV/EBITDA 8x and 12x: cheaper (8x) should score higher."""
    out = normalize({"cheap": 8.0, "dear": 12.0}, higher_is_better=False)
    assert out["cheap"] == pytest.approx(1.0)
    assert out["dear"] == pytest.approx(0.0)


def test_normalize_missing_excluded_by_default():
    out = normalize({"a": 10.0, "b": None, "c": 30.0})
    assert out["b"] is None  # honest unknown, not zero
    assert out["a"] == pytest.approx(0.0)
    assert out["c"] == pytest.approx(1.0)


def test_normalize_missing_worst_option():
    out = normalize({"a": 10.0, "b": None, "c": 30.0}, missing="worst")
    assert out["b"] == 0.0


def test_normalize_degenerate_equal_values_is_neutral():
    """All values equal → 0.5, never a divide-by-zero."""
    out = normalize({"a": 7.0, "b": 7.0})
    assert out == {"a": 0.5, "b": 0.5}


def test_normalize_all_missing_returns_none():
    out = normalize({"a": None, "b": None})
    assert out == {"a": None, "b": None}


def test_normalize_invalid_missing_policy_rejected():
    with pytest.raises(ValueError, match="missing"):
        normalize({"a": 1.0}, missing="ignore")


# --------------------------------------------------------------------------- #
# Weights
# --------------------------------------------------------------------------- #
def test_default_weights_sum_to_one():
    engine = RankingEngine()
    assert engine.weight_sum == pytest.approx(1.0)
    assert set(engine.weights) == set(RANKING_CATEGORIES)


def test_custom_weights_renormalized_to_one():
    """User weights are rescaled so drift (e.g. summing to 14.0) can't distort."""
    engine = RankingEngine(dict.fromkeys(RANKING_CATEGORIES, 2.0))
    # The raw sum is reported honestly...
    assert engine.weight_sum == pytest.approx(14.0)
    # ...but the weights actually used always sum to exactly 1.0.
    assert sum(engine.normalized_weights().values()) == pytest.approx(1.0)
    assert all(
        v == pytest.approx(1.0 / len(RANKING_CATEGORIES))
        for v in engine.normalized_weights().values()
    )


def test_unknown_category_rejected():
    with pytest.raises(ValueError, match="unknown ranking categories"):
        RankingEngine({"nonsense": 0.5})


def test_zero_weights_fall_back_to_uniform():
    engine = RankingEngine(dict.fromkeys(RANKING_CATEGORIES, 0.0))
    assert engine.weight_sum == 0.0
    assert engine.normalized_weights()[RANKING_CATEGORIES[0]] == pytest.approx(
        1.0 / len(RANKING_CATEGORIES)
    )


def test_invalid_missing_policy_rejected():
    with pytest.raises(ValueError, match="missing_policy"):
        RankingEngine(missing_policy="fill")


# --------------------------------------------------------------------------- #
# Ranking behaviour
# --------------------------------------------------------------------------- #
def _deal(deal_id: str, name: str, *, currency: str = "USD", **metrics) -> DealMetrics:
    return DealMetrics(deal_id=deal_id, name=name, currency=currency, metrics=metrics)


def test_higher_score_ranks_first():
    """Deal A has better margins, growth and cheaper multiples than B."""
    a = _deal(
        "a",
        "Alpha",
        ebitda_margin=0.40,
        revenue_growth=0.20,
        ev_ebitda=8.0,
        acquisition_premium=0.15,
    )
    b = _deal(
        "b",
        "Beta",
        ebitda_margin=0.20,
        revenue_growth=0.05,
        ev_ebitda=14.0,
        acquisition_premium=0.40,
    )
    results = RankingEngine().rank([b, a])
    assert results[0].deal_id == "a"
    assert results[0].rank == 1
    assert results[1].rank == 2
    assert results[0].total_score > results[1].total_score


def test_contribution_equals_weight_times_raw_score():
    """Score decomposes exactly so the UI can explain the ranking."""
    a = _deal("a", "Alpha", ebitda_margin=0.40, revenue_growth=0.20)
    b = _deal("b", "Beta", ebitda_margin=0.20, revenue_growth=0.05)
    engine = RankingEngine()
    for result in engine.rank([a, b]):
        for cat in result.categories:
            if cat.raw_score is None:
                assert cat.contribution is None
            else:
                assert cat.contribution == pytest.approx(cat.weight * cat.raw_score, abs=1e-12)


def test_missing_metric_reported_not_zero_filled():
    """Deal B has no premium data → it is listed as missing, not scored 0."""
    a = _deal("a", "Alpha", ebitda_margin=0.30, acquisition_premium=0.20)
    b = _deal("b", "Beta", ebitda_margin=0.35)  # premium unknown
    engine = RankingEngine()
    results = {r.deal_id: r for r in engine.rank([a, b])}
    assert "acquisition_premium" in results["b"].missing_data
    # Alpha still has the premium input available.
    assert "acquisition_premium" not in results["a"].missing_data


def test_unscored_deal_ranks_last_and_never_none_ranked_above_scored():
    """A deal with no comparable data at all gets rank None, placed last."""
    a = _deal("a", "Alpha", ebitda_margin=0.30)
    empty = _deal("z", "No data")
    results = RankingEngine().rank([a, empty])
    assert results[0].deal_id == "a"
    assert results[0].rank == 1
    assert results[-1].deal_id == "z"
    assert results[-1].rank is None
    assert results[-1].total_score is None


def test_ties_share_the_same_rank():
    a = _deal("a", "A", ebitda_margin=0.30)
    b = _deal("b", "B", ebitda_margin=0.30)
    c = _deal("c", "C", ebitda_margin=0.10)
    results = {r.deal_id: r for r in RankingEngine().rank([a, b, c])}
    assert results["a"].rank == results["b"].rank == 1
    assert results["c"].rank == 3  # competition ranking skips 2


def test_score_reproducible():
    deals = [
        _deal("a", "Alpha", ebitda_margin=0.30, ev_ebitda=9.0),
        _deal("b", "Beta", ebitda_margin=0.25, ev_ebitda=11.0),
    ]
    first = RankingEngine().rank(deals)
    second = RankingEngine().rank(deals)
    assert [r.total_score for r in first] == [r.total_score for r in second]
    assert [r.rank for r in first] == [r.rank for r in second]


def test_order_of_input_does_not_change_scores():
    a = _deal("a", "Alpha", ebitda_margin=0.30, ev_ebitda=9.0)
    b = _deal("b", "Beta", ebitda_margin=0.25, ev_ebitda=11.0)
    r1 = {r.deal_id: r.total_score for r in RankingEngine().rank([a, b])}
    r2 = {r.deal_id: r.total_score for r in RankingEngine().rank([b, a])}
    assert r1 == r2


# --------------------------------------------------------------------------- #
# Currency safety
# --------------------------------------------------------------------------- #
def test_currency_conflict_is_reported():
    usd = _deal("a", "US target", ebitda=1_000.0)
    eur = _deal("b", "EU target", ebitda=900.0, currency="EUR")
    engine = RankingEngine()
    notes = engine.currency_conflicts([usd, eur])
    assert notes, "currency conflicts must be surfaced"
    assert "EUR" in notes[0] and "USD" in notes[0]


def test_no_currency_conflict_when_single_currency():
    a = _deal("a", "A", ebitda=1.0)
    b = _deal("b", "B", ebitda=2.0)
    assert RankingEngine().currency_conflicts([a, b]) == []


def test_comparable_metric_deals_filters_to_modal_currency():
    a = _deal("a", "USD 1", ebitda=1.0)
    b = _deal("b", "USD 2", ebitda=2.0)
    c = _deal("c", "EUR", ebitda=3.0, currency="EUR")
    kept = RankingEngine().comparable_metric_deals([a, b, c], "ebitda")
    assert {d.deal_id for d in kept} == {"a", "b"}


def test_non_currency_metric_not_filtered():
    a = _deal("a", "USD", ebitda_margin=0.3)
    b = _deal("b", "EUR", ebitda_margin=0.4, currency="EUR")
    kept = RankingEngine().comparable_metric_deals([a, b], "ebitda_margin")
    assert len(kept) == 2


# --------------------------------------------------------------------------- #
# Availability reporting
# --------------------------------------------------------------------------- #
def test_metric_availability_lists_which_deals_have_data():
    a = _deal("a", "Alpha", ebitda_margin=0.30, ev_ebitda=9.0)
    b = _deal("b", "Beta", ebitda_margin=0.25)
    availability = RankingEngine().metric_availability([a, b])
    assert availability["ebitda_margin"] == ["a", "b"]
    assert availability["ev_ebitda"] == ["a"]  # Beta has no multiple


def test_empty_deal_list_returns_no_results():
    assert RankingEngine().rank([]) == []
