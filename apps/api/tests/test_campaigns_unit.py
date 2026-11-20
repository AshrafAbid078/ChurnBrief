"""Unit and Hypothesis property tests for P11 campaign eligibility and greedy optimizer."""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any

import pytest
from hypothesis import given
from hypothesis import settings as hypothesis_settings
from hypothesis import strategies as st

from app.modules.campaigns.eligibility import (
    EligibilityValidationError,
    evaluate_eligibility,
    validate_eligibility_rules,
)
from app.modules.campaigns.optimizer import (
    ActionSpec,
    CustomerCandidate,
    OptimizationParams,
    run_greedy_selection,
)


def _make_customer(
    *,
    customer_id: uuid.UUID | None = None,
    external_id: str = "CUST-1",
    monthly_charges: str = "100.00",
    probability: str = "0.80000",
    contract: str = "Month-to-month",
    tenure: int = 12,
    internet_service: str = "Fiber optic",
    senior_citizen: int = 0,
    total_charges: str = "1200.00",
) -> CustomerCandidate:
    prob = Decimal(probability)
    mc = Decimal(monthly_charges)
    tc = Decimal(total_charges)
    return CustomerCandidate(
        customer_id=customer_id or uuid.uuid4(),
        external_id=external_id,
        monthly_charges=mc,
        probability=prob,
        attributes={
            "gender": "Female",
            "SeniorCitizen": senior_citizen,
            "Partner": "No",
            "Dependents": "No",
            "tenure": tenure,
            "PhoneService": "Yes",
            "MultipleLines": "No",
            "InternetService": internet_service,
            "OnlineSecurity": "No",
            "OnlineBackup": "No",
            "DeviceProtection": "No",
            "TechSupport": "No",
            "StreamingTV": "No",
            "StreamingMovies": "No",
            "Contract": contract,
            "PaperlessBilling": "Yes",
            "PaymentMethod": "Electronic check",
            "MonthlyCharges": mc,
            "TotalCharges": tc,
            "probability": prob,
        },
    )


def _make_action(
    *,
    action_id: uuid.UUID | None = None,
    name: str = "Offer A",
    cost: str = "20.00",
    save_rate: str = "0.250",
    eligibility: list[dict[str, Any]] | None = None,
    max_customers: int | None = None,
) -> ActionSpec:
    rules = validate_eligibility_rules(eligibility or [])
    return ActionSpec(
        action_id=action_id or uuid.uuid4(),
        name=name,
        cost_per_customer=Decimal(cost),
        assumed_save_rate=Decimal(save_rate),
        eligibility=rules,
        max_customers=max_customers,
    )


class TestEligibility:
    def test_valid_operators_and_evaluation(self) -> None:
        rules = validate_eligibility_rules(
            [
                {"field": "Contract", "op": "eq", "value": "Month-to-month"},
                {"field": "InternetService", "op": "neq", "value": "No"},
                {
                    "field": "PaymentMethod",
                    "op": "in",
                    "value": ["Electronic check", "Mailed check"],
                },
                {"field": "tenure", "op": "gte", "value": 6},
                {"field": "MonthlyCharges", "op": "lte", "value": 120},
                {"field": "probability", "op": "between", "value": [0.5, 0.9]},
            ]
        )
        matching = _make_customer(tenure=12, monthly_charges="99.50", probability="0.75000")
        low_tenure = _make_customer(tenure=3, monthly_charges="99.50", probability="0.75000")
        high_prob = _make_customer(tenure=12, monthly_charges="99.50", probability="0.95000")

        assert evaluate_eligibility(matching.attributes, rules) is True
        assert evaluate_eligibility(low_tenure.attributes, rules) is False
        assert evaluate_eligibility(high_prob.attributes, rules) is False

    @pytest.mark.parametrize(
        "bad_rule",
        [
            {"field": "unknown_col", "op": "eq", "value": "x"},
            {"field": "Contract", "op": "gte", "value": "Month-to-month"},
            {"field": "Contract", "op": "eq", "value": "Weekly"},
            {"field": "Contract", "op": "in", "value": []},
            {"field": "tenure", "op": "between", "value": [20, 10]},
            {"field": "tenure", "op": "eq", "value": True},
            {"field": "SeniorCitizen", "op": "eq", "value": 2},
            {"field": "probability", "op": "gte", "value": 1.5},
            {"field": "MonthlyCharges", "op": "lte", "value": -1},
            {"field": "Contract", "op": "like", "value": "%month%"},
        ],
    )
    def test_rejects_disallowed_fields_ops_and_values(self, bad_rule: dict[str, Any]) -> None:
        with pytest.raises(EligibilityValidationError):
            validate_eligibility_rules([bad_rule])


class TestOptimizerCases:
    def test_cheaper_after_expensive_continues_never_breaks(self) -> None:
        # Customer A with Expensive Action has higher gain/cost (100/80 = 1.25) than
        # Customer B with Cheap Action (40/40 = 1.0), wait: budget is 60!
        # Expensive Action costs 80 > budget 60 -> MUST continue and pick Customer B (cost 40).
        c_exp = _make_customer(external_id="EXP", monthly_charges="200.00", probability="0.90000")
        c_cheap = _make_customer(
            external_id="CHEAP", monthly_charges="100.00", probability="0.80000"
        )

        # Value(EXP)=1200, gain=190 (ratio 2.375); Value(CHEAP)=600, gain=80 (ratio 2.0)
        act_exp = _make_action(
            name="Expensive",
            cost="80.00",
            save_rate="0.250",
            eligibility=[{"field": "MonthlyCharges", "op": "gte", "value": 150}],
        )
        act_cheap = _make_action(
            name="Cheap",
            cost="40.00",
            save_rate="0.250",
            eligibility=[{"field": "MonthlyCharges", "op": "lte", "value": 120}],
        )

        result = run_greedy_selection(
            customers=[c_exp, c_cheap],
            actions=[act_exp, act_cheap],
            params=OptimizationParams(
                budget=Decimal("60.00"),
                margin=Decimal("0.500"),
                horizon_months=12,
                min_probability=Decimal("0.000"),
            ),
        )
        assert len(result.assignments) == 1
        assert result.assignments[0].customer_id == c_cheap.customer_id
        assert result.assignments[0].action_id == act_cheap.action_id
        assert result.total_cost == Decimal("40.00")
        assert result.remaining_budget == Decimal("20.00")

    def test_best_action_capacity_fallback_assigns_alternate_action(self) -> None:
        c1 = _make_customer(
            customer_id=uuid.UUID("00000000-0000-0000-0000-000000000001"),
            external_id="C1",
            monthly_charges="100.00",
            probability="0.90000",
        )
        c2 = _make_customer(
            customer_id=uuid.UUID("00000000-0000-0000-0000-000000000002"),
            external_id="C2",
            monthly_charges="100.00",
            probability="0.80000",
        )
        best_capped = _make_action(
            name="Best Capped", cost="10.00", save_rate="0.300", max_customers=1
        )
        alt_action = _make_action(
            name="Alternate", cost="20.00", save_rate="0.250", max_customers=5
        )

        result = run_greedy_selection(
            customers=[c1, c2],
            actions=[best_capped, alt_action],
            params=OptimizationParams(
                budget=Decimal("100.00"),
                margin=Decimal("0.300"),
                horizon_months=12,
                min_probability=Decimal("0.000"),
            ),
        )
        assert len(result.assignments) == 2
        by_cust = {a.customer_id: a.action_id for a in result.assignments}
        assert by_cust[c1.customer_id] == best_capped.action_id
        assert by_cust[c2.customer_id] == alt_action.action_id

    def test_zero_cost_actions_sorted_first_without_div_by_zero(self) -> None:
        c1 = _make_customer(external_id="C1", monthly_charges="50.00", probability="0.50000")
        c2 = _make_customer(external_id="C2", monthly_charges="120.00", probability="0.90000")
        free_action = _make_action(name="Free Nudge", cost="0.00", save_rate="0.100")
        paid_action = _make_action(name="Paid Offer", cost="10.00", save_rate="0.400")

        result = run_greedy_selection(
            customers=[c1, c2],
            actions=[paid_action, free_action],
            params=OptimizationParams(
                budget=Decimal("100.00"),
                margin=Decimal("0.300"),
                horizon_months=12,
                min_probability=Decimal("0.000"),
            ),
        )
        # Zero-cost actions come first (descending gain), so both customers get free_action
        # with c2 ranked #1 (higher gain) and c1 ranked #2, spending $0.00.
        assert [a.customer_id for a in result.assignments] == [c2.customer_id, c1.customer_id]
        assert all(a.action_id == free_action.action_id for a in result.assignments)
        assert result.total_cost == Decimal("0.00")

    def test_nonpositive_gains_excluded_and_zero_result_reasons(self) -> None:
        c = _make_customer(monthly_charges="20.00", probability="0.10000")
        expensive = _make_action(name="Too Expensive", cost="50.00", save_rate="0.200")
        # value = 20 * 0.3 * 12 = 72; gain = 0.1 * 0.2 * 72 - 50 = -48.56 <= 0
        res_neg = run_greedy_selection(
            customers=[c],
            actions=[expensive],
            params=OptimizationParams(
                budget=Decimal("500.00"),
                margin=Decimal("0.300"),
                horizon_months=12,
                min_probability=Decimal("0.050"),
            ),
        )
        assert res_neg.assignments == ()
        assert res_neg.zero_result_reason is not None
        assert "positive" in res_neg.zero_result_reason.lower()

        # Insufficient budget reason
        c_hi = _make_customer(monthly_charges="100.00", probability="0.90000")
        res_budget = run_greedy_selection(
            customers=[c_hi],
            actions=[expensive],
            params=OptimizationParams(
                budget=Decimal("10.00"),
                margin=Decimal("0.500"),
                horizon_months=12,
                min_probability=Decimal("0.000"),
            ),
        )
        assert res_budget.assignments == ()
        assert res_budget.zero_result_reason is not None
        assert "budget" in res_budget.zero_result_reason.lower()

    def test_deterministic_tie_breaking_and_decimal_rounding(self) -> None:
        id_a = uuid.UUID("00000000-0000-0000-0000-00000000000a")
        id_b = uuid.UUID("00000000-0000-0000-0000-00000000000b")
        c_b = _make_customer(customer_id=id_b, monthly_charges="33.33", probability="0.55555")
        c_a = _make_customer(customer_id=id_a, monthly_charges="33.33", probability="0.55555")
        act = _make_action(name="Tie Action", cost="10.00", save_rate="0.333")

        params = OptimizationParams(
            budget=Decimal("50.00"),
            margin=Decimal("0.333"),
            horizon_months=12,
            min_probability=Decimal("0.000"),
        )
        r1 = run_greedy_selection(customers=[c_b, c_a], actions=[act], params=params)
        r2 = run_greedy_selection(customers=[c_a, c_b], actions=[act], params=params)
        assert [a.customer_id for a in r1.assignments] == [id_a, id_b]
        assert r1 == r2
        # Stored totals equal exact sum of quantized assignment rows
        assert r1.expected_net_gain == sum(
            (a.expected_gain for a in r1.assignments), Decimal("0.00")
        )
        assert r1.total_cost == sum((a.cost for a in r1.assignments), Decimal("0.00"))


@hypothesis_settings(max_examples=75, deadline=None)
@given(
    budget=st.decimals(min_value=Decimal("0"), max_value=Decimal("500"), places=2),
    margin=st.decimals(min_value=Decimal("0.05"), max_value=Decimal("1.00"), places=3),
    horizon=st.integers(min_value=1, max_value=24),
    min_prob=st.decimals(min_value=Decimal("0.00"), max_value=Decimal("0.80"), places=3),
    customer_specs=st.lists(
        st.tuples(
            st.decimals(min_value=Decimal("10.00"), max_value=Decimal("200.00"), places=2),
            st.decimals(min_value=Decimal("0.00000"), max_value=Decimal("1.00000"), places=5),
            st.sampled_from(["Month-to-month", "One year", "Two year"]),
        ),
        min_size=1,
        max_size=12,
    ),
    action_specs=st.lists(
        st.tuples(
            st.decimals(min_value=Decimal("0.00"), max_value=Decimal("120.00"), places=2),
            st.decimals(min_value=Decimal("0.000"), max_value=Decimal("0.800"), places=3),
            st.one_of(st.none(), st.integers(min_value=1, max_value=6)),
            st.sampled_from([None, "Month-to-month", "One year"]),
        ),
        min_size=1,
        max_size=4,
    ),
)
def test_hypothesis_greedy_invariants_and_determinism(
    budget: Decimal,
    margin: Decimal,
    horizon: int,
    min_prob: Decimal,
    customer_specs: list[tuple[Decimal, Decimal, str]],
    action_specs: list[tuple[Decimal, Decimal, int | None, str | None]],
) -> None:
    customers = [
        _make_customer(
            customer_id=uuid.UUID(int=1000 + i),
            external_id=f"H-{i}",
            monthly_charges=str(mc),
            probability=str(prob),
            contract=contract,
        )
        for i, (mc, prob, contract) in enumerate(customer_specs)
    ]
    actions = [
        _make_action(
            action_id=uuid.UUID(int=5000 + j),
            name=f"Act-{j}",
            cost=str(cost),
            save_rate=str(rate),
            max_customers=cap,
            eligibility=(
                [{"field": "Contract", "op": "eq", "value": contract_filter}]
                if contract_filter
                else []
            ),
        )
        for j, (cost, rate, cap, contract_filter) in enumerate(action_specs)
    ]
    params = OptimizationParams(
        budget=budget,
        margin=margin,
        horizon_months=horizon,
        min_probability=min_prob,
    )

    res = run_greedy_selection(customers=customers, actions=actions, params=params)
    res_reversed = run_greedy_selection(
        customers=list(reversed(customers)),
        actions=list(reversed(actions)),
        params=params,
    )

    # 1. Determinism under input permutation
    assert [(a.customer_id, a.action_id, a.rank) for a in res.assignments] == [
        (a.customer_id, a.action_id, a.rank) for a in res_reversed.assignments
    ]
    # 2. Budget respected
    assert res.total_cost <= budget
    assert res.total_cost + res.remaining_budget == budget
    # 3. At most one action per customer
    customer_ids = [a.customer_id for a in res.assignments]
    assert len(customer_ids) == len(set(customer_ids))
    # 4. Action capacities respected
    action_map = {a.action_id: a for a in actions}
    counts: dict[uuid.UUID, int] = {}
    for item in res.assignments:
        counts[item.action_id] = counts.get(item.action_id, 0) + 1
    for action_id, cnt in counts.items():
        cap = action_map[action_id].max_customers
        if cap is not None:
            assert cnt <= cap
    # 5. All selected rows meet min_probability and strictly positive unrounded gain
    cust_map = {c.customer_id: c for c in customers}
    for item in res.assignments:
        cust = cust_map[item.customer_id]
        act = action_map[item.action_id]
        assert cust.probability >= min_prob
        raw_val = cust.monthly_charges * margin * Decimal(horizon)
        raw_gain = cust.probability * act.assumed_save_rate * raw_val - act.cost_per_customer
        assert raw_gain > Decimal("0")
