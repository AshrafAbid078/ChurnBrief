"""Pydantic v2 request and response schemas for action catalog and campaign endpoints."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.modules.campaigns.eligibility import (
    EligibilityValidationError,
    validate_eligibility_rule,
)

CampaignStatus = Literal["draft", "previewed", "approved", "archived"]
ComparisonPreviewState = Literal["ready", "running", "missing", "stale"]
EligibilityOp = Literal["eq", "neq", "in", "gte", "lte", "between"]


def _parse_finite_decimal(
    value: Any,
    *,
    field_name: str,
    low: Decimal,
    high: Decimal | None,
    quant: Decimal,
) -> Decimal:
    if isinstance(value, bool):
        raise ValueError(f"{field_name} must be a finite number")
    try:
        dec = Decimal(str(value))
    except InvalidOperation as exc:
        raise ValueError(f"{field_name} must be a valid decimal number") from exc
    if not dec.is_finite():
        raise ValueError(f"{field_name} must be finite")
    if dec < low or (high is not None and dec > high):
        bound = f"[{low}, {high}]" if high is not None else f">= {low}"
        raise ValueError(f"{field_name} must be in {bound}")
    return dec.quantize(quant, rounding=ROUND_HALF_UP)


class ActionCatalogCreateRequest(BaseModel):
    """Payload to add a placeholder action to the catalog (analyst only)."""

    name: str = Field(..., min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=500)
    default_cost: Decimal
    default_save_rate: Decimal

    @field_validator("name")
    @classmethod
    def _clean_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Action name cannot be blank")
        return cleaned

    @field_validator("default_cost", mode="before")
    @classmethod
    def _check_cost(cls, value: Any) -> Decimal:
        return _parse_finite_decimal(
            value,
            field_name="default_cost",
            low=Decimal("0"),
            high=Decimal("99999999.99"),
            quant=Decimal("0.01"),
        )

    @field_validator("default_save_rate", mode="before")
    @classmethod
    def _check_save_rate(cls, value: Any) -> Decimal:
        return _parse_finite_decimal(
            value,
            field_name="default_save_rate",
            low=Decimal("0"),
            high=Decimal("1"),
            quant=Decimal("0.001"),
        )


class ActionCatalogItemResponse(BaseModel):
    """Catalog action entry (Assumed, not measured)."""

    id: uuid.UUID
    name: str
    description: str | None
    default_cost: float
    default_save_rate: float
    is_active: bool
    evidence_label: str = "Assumed, not measured"


class ActionCatalogListResponse(BaseModel):
    """List of active catalog actions."""

    items: list[ActionCatalogItemResponse]


class EligibilityRuleSchema(BaseModel):
    """Single whitelisted eligibility condition."""

    field: str
    op: EligibilityOp
    value: Any

    @model_validator(mode="after")
    def _validate_rule(self) -> EligibilityRuleSchema:
        try:
            validated = validate_eligibility_rule(
                {"field": self.field, "op": self.op, "value": self.value}
            )
        except EligibilityValidationError as exc:
            raise ValueError(str(exc)) from exc
        normalized = validated.to_json_dict()
        self.field = normalized["field"]
        self.op = normalized["op"]
        self.value = normalized["value"]
        return self


class CampaignActionInput(BaseModel):
    """Campaign-owned action snapshot input (optionally initialized from catalog)."""

    catalog_action_id: uuid.UUID | None = None
    name: str | None = Field(default=None, max_length=120)
    cost_per_customer: Decimal | None = None
    assumed_save_rate: Decimal | None = None
    eligibility: list[EligibilityRuleSchema] = Field(default_factory=list)
    max_customers: int | None = Field(default=None, ge=1)

    @field_validator("name")
    @classmethod
    def _clean_optional_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Action name cannot be blank")
        return cleaned

    @field_validator("cost_per_customer", mode="before")
    @classmethod
    def _check_optional_cost(cls, value: Any) -> Decimal | None:
        if value is None:
            return None
        return _parse_finite_decimal(
            value,
            field_name="cost_per_customer",
            low=Decimal("0"),
            high=Decimal("99999999.99"),
            quant=Decimal("0.01"),
        )

    @field_validator("assumed_save_rate", mode="before")
    @classmethod
    def _check_optional_save_rate(cls, value: Any) -> Decimal | None:
        if value is None:
            return None
        return _parse_finite_decimal(
            value,
            field_name="assumed_save_rate",
            low=Decimal("0"),
            high=Decimal("1"),
            quant=Decimal("0.001"),
        )

    @model_validator(mode="after")
    def _require_fields_without_catalog(self) -> CampaignActionInput:
        if self.catalog_action_id is None:
            if not self.name:
                raise ValueError("name is required when catalog_action_id is omitted")
            if self.cost_per_customer is None:
                raise ValueError(
                    "cost_per_customer is required when catalog_action_id is omitted"
                )
            if self.assumed_save_rate is None:
                raise ValueError(
                    "assumed_save_rate is required when catalog_action_id is omitted"
                )
        return self


class CampaignWriteRequest(BaseModel):
    """Create or edit campaign payload (analyst only)."""

    name: str = Field(..., min_length=1, max_length=200)
    batch_id: uuid.UUID
    budget: Decimal
    margin: Decimal = Decimal("0.300")
    horizon_months: int = Field(default=12, ge=1, le=120)
    min_probability: Decimal = Decimal("0.000")
    assumptions_note: str | None = Field(default=None, max_length=2000)
    actions: list[CampaignActionInput] = Field(..., min_length=1, max_length=50)

    @field_validator("name")
    @classmethod
    def _clean_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Campaign name cannot be blank")
        return cleaned

    @field_validator("budget", mode="before")
    @classmethod
    def _check_budget(cls, value: Any) -> Decimal:
        return _parse_finite_decimal(
            value,
            field_name="budget",
            low=Decimal("0"),
            high=Decimal("9999999999.99"),
            quant=Decimal("0.01"),
        )

    @field_validator("margin", mode="before")
    @classmethod
    def _check_margin(cls, value: Any) -> Decimal:
        return _parse_finite_decimal(
            value,
            field_name="margin",
            low=Decimal("0"),
            high=Decimal("1"),
            quant=Decimal("0.001"),
        )

    @field_validator("min_probability", mode="before")
    @classmethod
    def _check_min_probability(cls, value: Any) -> Decimal:
        return _parse_finite_decimal(
            value,
            field_name="min_probability",
            low=Decimal("0"),
            high=Decimal("1"),
            quant=Decimal("0.001"),
        )


class CampaignApproveRequest(BaseModel):
    """Optional optimistic-concurrency check fields on manager approval."""

    revision: int | None = Field(default=None, ge=1)
    preview_input_hash: str | None = None


class CampaignReturnRequest(BaseModel):
    """Manager feedback payload when returning a previewed campaign for revision."""

    comment: str = Field(..., min_length=1, max_length=2000)
    revision: int | None = Field(default=None, ge=1)

    @field_validator("comment")
    @classmethod
    def _clean_comment(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Return comment cannot be blank")
        return cleaned


class CampaignDuplicateRequest(BaseModel):
    """Optional override name when duplicating a campaign into a new draft."""

    name: str | None = Field(default=None, min_length=1, max_length=200)

    @field_validator("name")
    @classmethod
    def _clean_optional_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Campaign name cannot be blank")
        return cleaned


class CampaignActionResponse(BaseModel):
    """Campaign-owned action snapshot."""

    id: uuid.UUID
    catalog_action_id: uuid.UUID | None
    name: str
    cost_per_customer: float
    assumed_save_rate: float
    eligibility: list[dict[str, Any]]
    max_customers: int | None


class CampaignActionSummaryItem(BaseModel):
    """Per-action scenario allocation totals."""

    campaign_action_id: uuid.UUID
    name: str
    targeted_customers: int
    total_cost: float
    expected_net_gain: float
    expected_saved_customers: float
    cost_per_customer: float
    assumed_save_rate: float
    max_customers: int | None


class CampaignPreviewTotalsResponse(BaseModel):
    """Calculated scenario totals recomputed from frozen stored assignments."""

    targeted_customers: int
    total_cost: float
    remaining_budget: float
    expected_net_gain: float
    expected_saved_customers: float
    by_action: list[CampaignActionSummaryItem]
    zero_result_reason: str | None = None
    evidence_label: str = "Calculated scenario"


class CampaignAssignmentResponse(BaseModel):
    """Frozen assignment row from the latest preview or approved snapshot."""

    id: uuid.UUID
    selection_run_id: uuid.UUID
    customer_id: uuid.UUID
    customer_external_id: str
    campaign_action_id: uuid.UUID
    action_name: str
    probability: float
    assumed_save_rate: float
    customer_value: float
    expected_gain: float
    cost: float
    rank: int


class CampaignAssignmentPage(BaseModel):
    """Page of frozen assignments for one selection run."""

    items: list[CampaignAssignmentResponse]
    total: int
    page: int
    page_size: int


class CampaignListItemResponse(BaseModel):
    """Summary row for GET /campaigns."""

    id: uuid.UUID
    name: str
    batch_id: uuid.UUID
    batch_filename: str
    model_version: str | None
    status: CampaignStatus
    budget: float
    margin: float
    horizon_months: int
    min_probability: float
    revision: int
    preview_revision: int | None
    targeted_customers: int | None
    total_cost: float | None
    expected_net_gain: float | None
    expected_saved_customers: float | None
    created_at: datetime
    approved_at: datetime | None
    archived_at: datetime | None
    returned_at: datetime | None = None
    return_comment: str | None = None


class CampaignListResponse(BaseModel):
    """Paginated list of campaigns."""

    items: list[CampaignListItemResponse]
    total: int
    page: int
    page_size: int


class CampaignDetailResponse(BaseModel):
    """Full campaign record including assumptions, actions, preview totals, and assignments."""

    id: uuid.UUID
    name: str
    batch_id: uuid.UUID
    batch_filename: str
    model_version_id: uuid.UUID | None
    model_version: str | None
    created_by: uuid.UUID
    created_by_email: str | None
    approved_by: uuid.UUID | None
    approved_by_email: str | None
    status: CampaignStatus
    budget: float
    margin: float
    horizon_months: int
    min_probability: float
    assumptions_note: str | None
    revision: int
    preview_revision: int | None
    preview_input_hash: str | None
    preview_job_id: uuid.UUID | None
    preview_job_error: str | None
    selection_run_id: uuid.UUID | None
    approved_input_hash: str | None
    returned_by: uuid.UUID | None = None
    returned_by_email: str | None = None
    returned_at: datetime | None = None
    return_comment: str | None = None
    return_revision: int | None = None
    holdout_rate: float | None = None
    holdout_seed: int | None = None
    followup_window_days: int | None = None
    created_at: datetime
    approved_at: datetime | None
    archived_at: datetime | None
    actions: list[CampaignActionResponse]
    preview_totals: CampaignPreviewTotalsResponse | None
    assignments: list[CampaignAssignmentResponse]


class CampaignComparisonSideResponse(BaseModel):
    """Snapshot metadata, assumptions, and preview readiness for one side of a comparison."""

    id: uuid.UUID
    name: str
    status: CampaignStatus
    batch_id: uuid.UUID
    batch_filename: str
    model_version_id: uuid.UUID | None
    model_version: str | None
    revision: int
    preview_revision: int | None
    selection_run_id: uuid.UUID | None
    preview_job_id: uuid.UUID | None
    preview_job_error: str | None
    created_at: datetime
    created_by_email: str | None
    approved_at: datetime | None
    approved_by_email: str | None
    budget: float
    margin: float
    horizon_months: int
    min_probability: float
    assumptions_note: str | None
    preview_state: ComparisonPreviewState
    needs_preview: bool
    preview_issue: str | None
    actions: list[CampaignActionResponse]
    preview_totals: CampaignPreviewTotalsResponse | None


class CampaignComparisonDeltaResponse(BaseModel):
    """Calculated differences (right minus left) between two comparable previews."""

    budget_delta: float
    targeted_customers_delta: int
    total_cost_delta: float
    remaining_budget_delta: float
    expected_net_gain_delta: float
    expected_saved_customers_delta: float
    evidence_label: str = "Calculated scenario"


class CampaignComparisonActionMetrics(BaseModel):
    """Per-action scenario metrics and snapshotted assumptions for one side."""

    campaign_action_id: uuid.UUID
    targeted_customers: int
    total_cost: float
    expected_net_gain: float
    expected_saved_customers: float
    cost_per_customer: float
    assumed_save_rate: float
    max_customers: int | None
    eligibility: list[dict[str, Any]]


class CampaignComparisonActionRow(BaseModel):
    """Side-by-side action breakdown row aligned across both compared campaigns."""

    action_name: str
    left: CampaignComparisonActionMetrics | None
    right: CampaignComparisonActionMetrics | None
    targeted_customers_delta: int
    total_cost_delta: float
    expected_net_gain_delta: float
    expected_saved_customers_delta: float
    assumptions_differ: bool


class CampaignComparisonOverlapResponse(BaseModel):
    """Customer reach overlap between two frozen preview snapshots."""

    shared_customers: int
    left_only_customers: int
    right_only_customers: int
    same_action_customers: int
    evidence_label: str = "Calculated scenario"


class CampaignComparisonResponse(BaseModel):
    """Side-by-side comparison of two campaigns sharing a batch and pinned model version."""

    comparable: bool
    same_batch: bool
    same_model_version: bool
    blocking_reasons: list[str]
    left: CampaignComparisonSideResponse
    right: CampaignComparisonSideResponse
    deltas: CampaignComparisonDeltaResponse | None
    by_action: list[CampaignComparisonActionRow]
    overlap: CampaignComparisonOverlapResponse | None
    assumptions_evidence_label: str = "Assumed, not measured"
    scenario_evidence_label: str = "Calculated scenario"


OutcomeCohort = Literal["treatment", "holdout"]
OutcomeFilterStatus = Literal["pending", "contacted", "accepted", "churned", "retained"]


class CampaignOutcomeInitializeRequest(BaseModel):
    """Configure pilot outcome tracking and randomized holdout assignment before outreach."""

    holdout_rate: Decimal = Decimal("0.100")
    holdout_seed: int = Field(default=42, ge=0, le=2_147_483_647)
    followup_window_days: int = Field(default=30, ge=1, le=365)

    @field_validator("holdout_rate", mode="before")
    @classmethod
    def _check_holdout_rate(cls, value: Any) -> Decimal:
        return _parse_finite_decimal(
            value,
            field_name="holdout_rate",
            low=Decimal("0"),
            high=Decimal("0.5"),
            quant=Decimal("0.001"),
        )


class CampaignOutcomeUpdateRequest(BaseModel):
    """Update pilot outreach, acceptance, and follow-up churn fields for one customer."""

    contacted: bool | None = None
    contacted_at: datetime | None = None
    accepted: bool | None = None
    accepted_at: datetime | None = None
    churned: bool | None = None
    followup_date: datetime | None = None
    notes: str | None = Field(default=None, max_length=1000)


class CampaignOutcomeCohortStats(BaseModel):
    """Aggregated observed pilot counts and churn rate for one cohort."""

    assigned_count: int
    contacted_count: int
    accepted_count: int
    observed_followup_count: int
    churned_count: int
    retained_count: int
    observed_churn_rate: float | None


class CampaignOutcomeSummaryResponse(BaseModel):
    """Pilot tracking summary contrasting treatment and holdout cohorts."""

    initialized: bool
    model_version: str | None
    selection_run_id: uuid.UUID | None
    holdout_rate: float | None
    holdout_seed: int | None
    followup_window_days: int | None
    treatment: CampaignOutcomeCohortStats
    holdout: CampaignOutcomeCohortStats
    observed_retention_lift: float | None
    pilot_disclaimer: str


class CampaignOutcomeItemResponse(BaseModel):
    """Single customer pilot outcome record preserving campaign and model attribution."""

    id: uuid.UUID
    campaign_id: uuid.UUID
    customer_id: uuid.UUID
    customer_external_id: str
    campaign_action_id: uuid.UUID
    action_name: str
    model_version_id: uuid.UUID
    model_version: str
    selection_run_id: uuid.UUID
    cohort: OutcomeCohort
    contacted: bool
    contacted_at: datetime | None
    accepted: bool
    accepted_at: datetime | None
    churned: bool | None
    followup_date: datetime | None
    notes: str | None
    updated_at: datetime


class CampaignOutcomeListResponse(BaseModel):
    """Paginated list of pilot outcome records plus cohort summary."""

    summary: CampaignOutcomeSummaryResponse
    items: list[CampaignOutcomeItemResponse]
    total: int
    page: int
    page_size: int
