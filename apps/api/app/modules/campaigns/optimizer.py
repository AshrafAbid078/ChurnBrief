"""Pure-function Decimal greedy campaign selection optimizer (DESIGN.md section 5.5)."""

from __future__ import annotations

import uuid
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction
from typing import Any

from app.modules.campaigns.eligibility import EligibilityRule, evaluate_eligibility

CENTS_QUANT = Decimal("0.01")
PROB_QUANT = Decimal("0.00001")
SAVED_QUANT = Decimal("0.0001")


def quantize_cents(value: Decimal) -> Decimal:
    """Round a monetary Decimal to exact cents using ROUND_HALF_UP."""
    return value.quantize(CENTS_QUANT, rounding=ROUND_HALF_UP)


def quantize_probability(value: Decimal) -> Decimal:
    """Round a probability Decimal to 5 decimal places matching Numeric(6, 5)."""
    return value.quantize(PROB_QUANT, rounding=ROUND_HALF_UP)


def quantize_saved_customers(value: Decimal) -> Decimal:
    """Round expected saved customers to 4 decimal places using ROUND_HALF_UP."""
    return value.quantize(SAVED_QUANT, rounding=ROUND_HALF_UP)


@dataclass(frozen=True, slots=True)
class CustomerCandidate:
    """Immutable customer + predicted probability input for selection."""

    customer_id: uuid.UUID
    external_id: str
    monthly_charges: Decimal
    probability: Decimal
    attributes: Mapping[str, Any]


@dataclass(frozen=True, slots=True)
class ActionSpec:
    """Immutable campaign-owned action snapshot input for selection."""

    action_id: uuid.UUID
    name: str
    cost_per_customer: Decimal
    assumed_save_rate: Decimal
    eligibility: tuple[EligibilityRule, ...]
    max_customers: int | None


@dataclass(frozen=True, slots=True)
class OptimizationParams:
    """Campaign scenario parameters (budget, margin, horizon, minimum probability)."""

    budget: Decimal
    margin: Decimal
    horizon_months: int
    min_probability: Decimal


@dataclass(frozen=True, slots=True)
class SelectedAssignment:
    """Frozen quantized assignment row produced by the greedy optimizer."""

    customer_id: uuid.UUID
    external_id: str
    action_id: uuid.UUID
    action_name: str
    probability: Decimal
    assumed_save_rate: Decimal
    customer_value: Decimal
    expected_gain: Decimal
    cost: Decimal
    rank: int


@dataclass(frozen=True, slots=True)
class ActionBreakdown:
    """Aggregated scenario totals for one campaign action."""

    action_id: uuid.UUID
    name: str
    targeted_customers: int
    total_cost: Decimal
    expected_net_gain: Decimal
    expected_saved_customers: Decimal
    cost_per_customer: Decimal
    assumed_save_rate: Decimal
    max_customers: int | None


@dataclass(frozen=True, slots=True)
class OptimizationResult:
    """Complete deterministic greedy selection output and totals recomputed from stored rows."""

    assignments: tuple[SelectedAssignment, ...]
    targeted_customers: int
    total_cost: Decimal
    remaining_budget: Decimal
    expected_net_gain: Decimal
    expected_saved_customers: Decimal
    by_action: tuple[ActionBreakdown, ...]
    zero_result_reason: str | None


@dataclass(frozen=True, slots=True)
class _CandidatePair:
    customer: CustomerCandidate
    action: ActionSpec
    customer_value_raw: Decimal
    expected_gain_raw: Decimal
    cost_cents: Decimal


def _candidate_sort_key(
    pair: _CandidatePair,
) -> tuple[int, Fraction, Decimal, str, str]:
    """Deterministic DESIGN 5.5 sort key with exact rational gain/cost comparison.

    Order:
    1. Zero-cost positive-gain actions first (0 before 1).
    2. Positive-cost pairs by gain/cost descending (exact Fraction, no float drift).
    3. Unrounded expected_gain descending.
    4. customer_id ascending, then action_id ascending.
    """
    if pair.cost_cents == Decimal("0.00"):
        return (
            0,
            Fraction(0),
            -pair.expected_gain_raw,
            str(pair.customer.customer_id),
            str(pair.action.action_id),
        )
    neg_ratio = -(Fraction(pair.expected_gain_raw) / Fraction(pair.cost_cents))
    return (
        1,
        neg_ratio,
        -pair.expected_gain_raw,
        str(pair.customer.customer_id),
        str(pair.action.action_id),
    )


def run_greedy_selection(
    *,
    customers: Sequence[CustomerCandidate],
    actions: Sequence[ActionSpec],
    params: OptimizationParams,
) -> OptimizationResult:
    """Run deterministic greedy selection across all eligible customer-action pairs.

    Enforces:
    - Only pairs with unrounded expected_gain > 0 are candidates.
    - At most one action per customer.
    - Per-action max_customers capacities.
    - Total cost <= budget (using Decimal cents; skips over-budget candidates with continue).
    - Final totals recomputed from quantized stored assignment rows.
    """
    budget_cents = quantize_cents(params.budget)
    horizon_dec = Decimal(params.horizon_months)

    customers_meeting_prob = 0
    eligible_pairs = 0
    positive_candidates: list[_CandidatePair] = []

    for customer in customers:
        if customer.probability < params.min_probability:
            continue
        customers_meeting_prob += 1
        customer_value_raw = customer.monthly_charges * params.margin * horizon_dec

        for action in actions:
            if not evaluate_eligibility(customer.attributes, action.eligibility):
                continue
            eligible_pairs += 1
            cost_cents = quantize_cents(action.cost_per_customer)
            expected_gain_raw = (
                customer.probability * action.assumed_save_rate * customer_value_raw - cost_cents
            )
            if expected_gain_raw <= Decimal("0"):
                continue
            positive_candidates.append(
                _CandidatePair(
                    customer=customer,
                    action=action,
                    customer_value_raw=customer_value_raw,
                    expected_gain_raw=expected_gain_raw,
                    cost_cents=cost_cents,
                )
            )

    positive_candidates.sort(key=_candidate_sort_key)

    remaining_budget = budget_cents
    assigned_customers: set[uuid.UUID] = set()
    action_counts: dict[uuid.UUID, int] = defaultdict(int)
    selected: list[SelectedAssignment] = []

    for pair in positive_candidates:
        cid = pair.customer.customer_id
        aid = pair.action.action_id
        if cid in assigned_customers:
            continue
        if (
            pair.action.max_customers is not None
            and action_counts[aid] >= pair.action.max_customers
        ):
            continue
        if pair.cost_cents > remaining_budget:
            # Never break on an unaffordable candidate; cheaper pairs may still fit.
            continue

        assigned_customers.add(cid)
        action_counts[aid] += 1
        remaining_budget -= pair.cost_cents
        selected.append(
            SelectedAssignment(
                customer_id=cid,
                external_id=pair.customer.external_id,
                action_id=aid,
                action_name=pair.action.name,
                probability=quantize_probability(pair.customer.probability),
                assumed_save_rate=pair.action.assumed_save_rate,
                customer_value=quantize_cents(pair.customer_value_raw),
                expected_gain=quantize_cents(pair.expected_gain_raw),
                cost=pair.cost_cents,
                rank=len(selected) + 1,
            )
        )

    # Recompute all totals strictly from quantized frozen assignment rows (SPEC-ERRATA E11).
    total_cost = sum((item.cost for item in selected), Decimal("0.00"))
    final_remaining_budget = budget_cents - total_cost
    expected_net_gain = sum((item.expected_gain for item in selected), Decimal("0.00"))
    expected_saved_raw = sum(
        (item.probability * item.assumed_save_rate for item in selected),
        Decimal("0"),
    )
    expected_saved_customers = quantize_saved_customers(expected_saved_raw)

    by_action_rows: dict[uuid.UUID, list[SelectedAssignment]] = defaultdict(list)
    for item in selected:
        by_action_rows[item.action_id].append(item)

    by_action = tuple(
        ActionBreakdown(
            action_id=action.action_id,
            name=action.name,
            targeted_customers=len(by_action_rows[action.action_id]),
            total_cost=sum((row.cost for row in by_action_rows[action.action_id]), Decimal("0.00")),
            expected_net_gain=sum(
                (row.expected_gain for row in by_action_rows[action.action_id]), Decimal("0.00")
            ),
            expected_saved_customers=quantize_saved_customers(
                sum(
                    (
                        row.probability * action.assumed_save_rate
                        for row in by_action_rows[action.action_id]
                    ),
                    Decimal("0"),
                )
            ),
            cost_per_customer=quantize_cents(action.cost_per_customer),
            assumed_save_rate=action.assumed_save_rate,
            max_customers=action.max_customers,
        )
        for action in sorted(actions, key=lambda a: (a.name, str(a.action_id)))
    )

    zero_result_reason: str | None = None
    if len(selected) == 0:
        if customers_meeting_prob == 0 or eligible_pairs == 0:
            zero_result_reason = (
                "No customers met the minimum churn probability and action eligibility rules."
            )
        elif len(positive_candidates) == 0:
            zero_result_reason = (
                "Eligible customers were found, but no customer-action pair produced a positive "
                "expected net gain under the current assumptions."
            )
        else:
            zero_result_reason = (
                "Positive-gain candidates were found, but none fit within the remaining campaign "
                "budget."
            )

    return OptimizationResult(
        assignments=tuple(selected),
        targeted_customers=len(selected),
        total_cost=total_cost,
        remaining_budget=final_remaining_budget,
        expected_net_gain=expected_net_gain,
        expected_saved_customers=expected_saved_customers,
        by_action=by_action,
        zero_result_reason=zero_result_reason,
    )
