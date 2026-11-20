"""Whitelisted, typed eligibility rule validation and pure-Python evaluation."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any

from churnbrief_ml.schema import (
    ALLOWED_VALUES,
    MONTHLY_CHARGES_MAX,
    MONTHLY_CHARGES_MIN,
    TENURE_MAX,
    TENURE_MIN,
    TOTAL_CHARGES_MIN,
)

CATEGORICAL_OPS = frozenset({"eq", "neq", "in"})
NUMERIC_OPS = frozenset({"eq", "neq", "in", "gte", "lte", "between"})
ALL_ELIGIBILITY_OPS = NUMERIC_OPS

CATEGORICAL_FIELDS: dict[str, frozenset[str]] = {
    field: values
    for field, values in ALLOWED_VALUES.items()
    if field not in {"SeniorCitizen", "Churn"}
}

DECIMAL_FIELD_BOUNDS: dict[str, tuple[Decimal, Decimal | None]] = {
    "MonthlyCharges": (Decimal(str(MONTHLY_CHARGES_MIN)), Decimal(str(MONTHLY_CHARGES_MAX))),
    "TotalCharges": (Decimal(str(TOTAL_CHARGES_MIN)), None),
    "probability": (Decimal("0"), Decimal("1")),
}

ELIGIBILITY_WHITELIST: frozenset[str] = (
    frozenset(CATEGORICAL_FIELDS.keys())
    | frozenset({"SeniorCitizen", "tenure"})
    | frozenset(DECIMAL_FIELD_BOUNDS.keys())
)


class EligibilityValidationError(ValueError):
    """Raised when an eligibility rule violates the field, operator, or value contract."""


@dataclass(frozen=True, slots=True)
class EligibilityRule:
    """Validated, typed eligibility predicate evaluated in Python."""

    field: str
    op: str
    value: Any

    def to_json_dict(self) -> dict[str, Any]:
        """Serialize to canonical JSON-safe dict for storage and hashing."""
        return {
            "field": self.field,
            "op": self.op,
            "value": _to_json_value(self.value),
        }


def _format_canonical_decimal(value: Decimal) -> str:
    normalized = value.normalize()
    text = format(normalized, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return "0" if text in {"-0", ""} else text


def _to_json_value(value: Any) -> Any:
    if isinstance(value, Decimal):
        return _format_canonical_decimal(value)
    if isinstance(value, tuple):
        return [_to_json_value(item) for item in value]
    if isinstance(value, list):
        return [_to_json_value(item) for item in value]
    return value


def _parse_int(raw: Any, *, field: str, low: int, high: int) -> int:
    if isinstance(raw, bool) or not isinstance(raw, int):
        raise EligibilityValidationError(f"Field '{field}' requires an integer value")
    if raw < low or raw > high:
        raise EligibilityValidationError(
            f"Field '{field}' value {raw} is out of allowed range [{low}, {high}]"
        )
    return raw


def _parse_decimal(
    raw: Any,
    *,
    field: str,
    low: Decimal,
    high: Decimal | None,
) -> Decimal:
    if isinstance(raw, bool) or not isinstance(raw, (int, float, str, Decimal)):
        raise EligibilityValidationError(f"Field '{field}' requires a finite numeric value")
    try:
        dec = Decimal(str(raw))
    except InvalidOperation as exc:
        raise EligibilityValidationError(
            f"Field '{field}' value {raw!r} is not a valid decimal number"
        ) from exc
    if not dec.is_finite():
        raise EligibilityValidationError(f"Field '{field}' value must be finite")
    if dec < low or (high is not None and dec > high):
        bound = f"[{low}, {high}]" if high is not None else f">= {low}"
        raise EligibilityValidationError(
            f"Field '{field}' value {dec} is out of allowed range {bound}"
        )
    return dec


def _parse_categorical(raw: Any, *, field: str) -> str:
    if not isinstance(raw, str):
        raise EligibilityValidationError(f"Field '{field}' requires a string value")
    allowed = CATEGORICAL_FIELDS[field]
    if raw not in allowed:
        raise EligibilityValidationError(
            f"Invalid value {raw!r} for field '{field}'; allowed: {sorted(allowed)}"
        )
    return raw


def validate_eligibility_rule(raw_rule: Mapping[str, Any]) -> EligibilityRule:
    """Validate and type-check a single eligibility rule against the field whitelist."""
    if not isinstance(raw_rule, Mapping):
        raise EligibilityValidationError("Eligibility rule must be an object")

    field = raw_rule.get("field")
    op = raw_rule.get("op")
    if not isinstance(field, str) or field not in ELIGIBILITY_WHITELIST:
        raise EligibilityValidationError(
            f"Unsupported eligibility field {field!r}; must be in whitelisted customer fields"
        )
    if not isinstance(op, str) or op not in ALL_ELIGIBILITY_OPS:
        raise EligibilityValidationError(
            f"Unsupported eligibility operator {op!r}; allowed: {sorted(ALL_ELIGIBILITY_OPS)}"
        )
    if "value" not in raw_rule:
        raise EligibilityValidationError(f"Eligibility rule for '{field}' is missing 'value'")
    raw_value = raw_rule["value"]

    if field in CATEGORICAL_FIELDS:
        if op not in CATEGORICAL_OPS:
            raise EligibilityValidationError(
                f"Operator '{op}' is not allowed for categorical field '{field}'"
            )
        if op == "in":
            if not isinstance(raw_value, (list, tuple)) or len(raw_value) == 0:
                raise EligibilityValidationError(
                    f"Operator 'in' for '{field}' requires a non-empty list"
                )
            parsed_items = tuple(_parse_categorical(item, field=field) for item in raw_value)
            return EligibilityRule(field=field, op=op, value=parsed_items)
        return EligibilityRule(field=field, op=op, value=_parse_categorical(raw_value, field=field))

    if field == "SeniorCitizen":
        if op not in CATEGORICAL_OPS:
            raise EligibilityValidationError(
                f"Operator '{op}' is not allowed for binary field 'SeniorCitizen'"
            )
        if op == "in":
            if not isinstance(raw_value, (list, tuple)) or len(raw_value) == 0:
                raise EligibilityValidationError(
                    "Operator 'in' for 'SeniorCitizen' requires a non-empty list"
                )
            parsed_ints = tuple(_parse_int(item, field=field, low=0, high=1) for item in raw_value)
            return EligibilityRule(field=field, op=op, value=parsed_ints)
        return EligibilityRule(
            field=field, op=op, value=_parse_int(raw_value, field=field, low=0, high=1)
        )

    if field == "tenure":
        if op == "in":
            if not isinstance(raw_value, (list, tuple)) or len(raw_value) == 0:
                raise EligibilityValidationError(
                    "Operator 'in' for 'tenure' requires a non-empty list"
                )
            parsed_ints = tuple(
                _parse_int(item, field=field, low=TENURE_MIN, high=TENURE_MAX)
                for item in raw_value
            )
            return EligibilityRule(field=field, op=op, value=parsed_ints)
        if op == "between":
            if not isinstance(raw_value, (list, tuple)) or len(raw_value) != 2:
                raise EligibilityValidationError(
                    "Operator 'between' for 'tenure' requires a two-item [low, high] list"
                )
            lo = _parse_int(raw_value[0], field=field, low=TENURE_MIN, high=TENURE_MAX)
            hi = _parse_int(raw_value[1], field=field, low=TENURE_MIN, high=TENURE_MAX)
            if lo > hi:
                raise EligibilityValidationError(
                    f"Operator 'between' for 'tenure' requires low <= high (got [{lo}, {hi}])"
                )
            return EligibilityRule(field=field, op=op, value=(lo, hi))
        return EligibilityRule(
            field=field,
            op=op,
            value=_parse_int(raw_value, field=field, low=TENURE_MIN, high=TENURE_MAX),
        )

    # Decimal numeric fields: MonthlyCharges, TotalCharges, probability
    low_bound, high_bound = DECIMAL_FIELD_BOUNDS[field]
    if op == "in":
        if not isinstance(raw_value, (list, tuple)) or len(raw_value) == 0:
            raise EligibilityValidationError(
                f"Operator 'in' for '{field}' requires a non-empty list"
            )
        parsed_decs = tuple(
            _parse_decimal(item, field=field, low=low_bound, high=high_bound)
            for item in raw_value
        )
        return EligibilityRule(field=field, op=op, value=parsed_decs)
    if op == "between":
        if not isinstance(raw_value, (list, tuple)) or len(raw_value) != 2:
            raise EligibilityValidationError(
                f"Operator 'between' for '{field}' requires a two-item [low, high] list"
            )
        lo_d = _parse_decimal(raw_value[0], field=field, low=low_bound, high=high_bound)
        hi_d = _parse_decimal(raw_value[1], field=field, low=low_bound, high=high_bound)
        if lo_d > hi_d:
            raise EligibilityValidationError(
                f"Operator 'between' for '{field}' requires low <= high (got [{lo_d}, {hi_d}])"
            )
        return EligibilityRule(field=field, op=op, value=(lo_d, hi_d))
    return EligibilityRule(
        field=field,
        op=op,
        value=_parse_decimal(raw_value, field=field, low=low_bound, high=high_bound),
    )


def validate_eligibility_rules(
    raw_rules: Sequence[Mapping[str, Any]] | None,
) -> tuple[EligibilityRule, ...]:
    """Validate a list of AND-ed eligibility rules."""
    if raw_rules is None:
        return ()
    if not isinstance(raw_rules, Sequence) or isinstance(raw_rules, (str, bytes)):
        raise EligibilityValidationError("Eligibility rules must be a JSON list")
    return tuple(validate_eligibility_rule(rule) for rule in raw_rules)


def evaluate_eligibility(
    attributes: Mapping[str, Any],
    rules: Sequence[EligibilityRule],
) -> bool:
    """Evaluate all validated eligibility rules in Python (AND semantics)."""
    for rule in rules:
        if rule.field not in attributes:
            return False
        actual = attributes[rule.field]
        if actual is None:
            return False

        if rule.field in DECIMAL_FIELD_BOUNDS and not isinstance(actual, Decimal):
            actual = Decimal(str(actual))

        if rule.op == "eq":
            if actual != rule.value:
                return False
        elif rule.op == "neq":
            if actual == rule.value:
                return False
        elif rule.op == "in":
            if actual not in rule.value:
                return False
        elif rule.op == "gte":
            if actual < rule.value:
                return False
        elif rule.op == "lte":
            if actual > rule.value:
                return False
        elif rule.op == "between":
            lo, hi = rule.value
            if actual < lo or actual > hi:
                return False
        else:  # pragma: no cover - guarded by validation
            return False
    return True


def canonicalize_eligibility_for_hash(
    raw_rules: Sequence[Mapping[str, Any]] | None,
) -> list[dict[str, Any]]:
    """Return canonical, deterministically ordered eligibility dicts for hashing."""
    validated = validate_eligibility_rules(raw_rules)
    dicts = [rule.to_json_dict() for rule in validated]
    return sorted(dicts, key=lambda d: (d["field"], d["op"], str(d["value"])))
