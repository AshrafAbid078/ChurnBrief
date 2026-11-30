"use client";

import Link from "next/link";
import { useState, type FormEvent } from "react";
import { EvidenceBadge } from "@/components/ui/Badges";
import { CloseIcon } from "@/components/ui/Icons";
import { formatApiErrorMessage } from "@/components/ui/States";
import { useCreateActionMutation } from "@/lib/api/queries";
import type {
  ActionCatalogItemResponse,
  BatchItemResponse,
  CampaignActionInput,
  CampaignDetailResponse,
  CampaignWriteRequest,
  EligibilityOp,
  EligibilityRuleSchema,
  SegmentCampaignPrefill,
} from "@/lib/api/types";
import {
  ELIGIBILITY_FIELDS,
  ELIGIBILITY_OP_LABELS,
  defaultRuleForField,
  getEligibilityFieldMeta,
} from "@/lib/campaigns/eligibility";
import { formatCurrency, formatDate, formatPercent } from "@/lib/format";
import { CAMPAIGN_LABELS, EVIDENCE_LABELS } from "@/lib/labels";

interface EditableRule {
  id: string;
  field: string;
  op: EligibilityOp;
  valueText: string;
  valueMaxText: string;
  selectedOptions: string[];
}

interface EditableAction {
  id: string;
  catalog_action_id: string | null;
  name: string;
  cost_per_customer: string;
  assumed_save_rate: string;
  max_customers: string;
  rules: EditableRule[];
}

let nextLocalId = 1;
function makeLocalId(prefix: string): string {
  nextLocalId += 1;
  return `${prefix}-${nextLocalId}`;
}

function ruleSchemaToEditable(rule: Record<string, unknown>): EditableRule {
  const field = typeof rule.field === "string" ? rule.field : "Contract";
  const op = (typeof rule.op === "string" ? rule.op : "eq") as EligibilityOp;
  const meta = getEligibilityFieldMeta(field);
  const rawValue = rule.value;

  if (op === "between" && Array.isArray(rawValue) && rawValue.length === 2) {
    return {
      id: makeLocalId("rule"),
      field,
      op,
      valueText: String(rawValue[0]),
      valueMaxText: String(rawValue[1]),
      selectedOptions: [],
    };
  }
  if (op === "in" && Array.isArray(rawValue)) {
    const asStrings = rawValue.map(String);
    return {
      id: makeLocalId("rule"),
      field,
      op,
      valueText: asStrings.join(", "),
      valueMaxText: "",
      selectedOptions: meta.options ? asStrings : [],
    };
  }
  return {
    id: makeLocalId("rule"),
    field,
    op,
    valueText: rawValue !== undefined && rawValue !== null ? String(rawValue) : "",
    valueMaxText: "",
    selectedOptions: [],
  };
}

function editableToRuleSchema(rule: EditableRule): EligibilityRuleSchema {
  const meta = getEligibilityFieldMeta(rule.field);

  if (meta.kind === "categorical") {
    if (rule.op === "in") {
      return {
        field: rule.field,
        op: "in",
        value:
          rule.selectedOptions.length > 0
            ? rule.selectedOptions
            : [String(meta.options?.[0] ?? "")],
      };
    }
    return {
      field: rule.field,
      op: rule.op,
      value: rule.valueText || String(meta.options?.[0] ?? ""),
    };
  }

  if (meta.kind === "binary") {
    if (rule.op === "in") {
      const ints = rule.selectedOptions.map((v) => Number.parseInt(v, 10));
      return {
        field: rule.field,
        op: "in",
        value: ints.length > 0 ? ints : [1],
      };
    }
    return {
      field: rule.field,
      op: rule.op,
      value: Number.parseInt(rule.valueText || "1", 10),
    };
  }

  if (meta.kind === "integer") {
    if (rule.op === "between") {
      return {
        field: rule.field,
        op: "between",
        value: [
          Number.parseInt(rule.valueText, 10),
          Number.parseInt(rule.valueMaxText, 10),
        ],
      };
    }
    if (rule.op === "in") {
      const nums = rule.valueText
        .split(",")
        .map((part) => Number.parseInt(part.trim(), 10))
        .filter((n) => !Number.isNaN(n));
      return { field: rule.field, op: "in", value: nums };
    }
    return {
      field: rule.field,
      op: rule.op,
      value: Number.parseInt(rule.valueText, 10),
    };
  }

  // Decimal fields (MonthlyCharges, TotalCharges, probability)
  if (rule.op === "between") {
    return {
      field: rule.field,
      op: "between",
      value: [rule.valueText.trim(), rule.valueMaxText.trim()],
    };
  }
  if (rule.op === "in") {
    const vals = rule.valueText
      .split(",")
      .map((part) => part.trim())
      .filter((part) => part.length > 0);
    return { field: rule.field, op: "in", value: vals };
  }
  return {
    field: rule.field,
    op: rule.op,
    value: rule.valueText.trim(),
  };
}

interface CampaignBuilderFormProps {
  mode: "create" | "edit";
  completedBatches: BatchItemResponse[];
  catalogActions: ActionCatalogItemResponse[];
  initialCampaign?: CampaignDetailResponse | null;
  segmentPrefill?: SegmentCampaignPrefill | null;
  isSubmitting: boolean;
  submitError: unknown;
  onSubmit: (payload: CampaignWriteRequest, runPreviewAfter: boolean) => void;
  onCancel?: () => void;
}

export function CampaignBuilderForm({
  mode,
  completedBatches,
  catalogActions,
  initialCampaign,
  segmentPrefill,
  isSubmitting,
  submitError,
  onSubmit,
  onCancel,
}: CampaignBuilderFormProps) {
  const [name, setName] = useState(
    initialCampaign?.name ?? segmentPrefill?.name ?? ""
  );
  const [batchId, setBatchId] = useState(
    initialCampaign?.batch_id ??
      segmentPrefill?.batch_id ??
      completedBatches[0]?.id ??
      ""
  );
  const [budget, setBudget] = useState(
    initialCampaign ? String(initialCampaign.budget) : "5000.00"
  );
  const [margin, setMargin] = useState(
    initialCampaign ? String(initialCampaign.margin) : "0.300"
  );
  const [horizonMonths, setHorizonMonths] = useState(
    initialCampaign ? String(initialCampaign.horizon_months) : "12"
  );
  const [minProbability, setMinProbability] = useState(
    initialCampaign
      ? String(initialCampaign.min_probability)
      : segmentPrefill
        ? String(segmentPrefill.min_probability)
        : "0.250"
  );
  const [assumptionsNote, setAssumptionsNote] = useState(
    initialCampaign?.assumptions_note ??
      "Save rates and margin are placeholder planning assumptions, not measured causal effects."
  );
  const [actions, setActions] = useState<EditableAction[]>(() => {
    const prefillRules = (segmentPrefill?.eligibility ?? []).map((rule) =>
      ruleSchemaToEditable(rule)
    );
    if (initialCampaign && initialCampaign.actions.length > 0) {
      return initialCampaign.actions.map((act) => ({
        id: makeLocalId("act"),
        catalog_action_id: act.catalog_action_id,
        name: act.name,
        cost_per_customer: String(act.cost_per_customer),
        assumed_save_rate: String(act.assumed_save_rate),
        max_customers:
          act.max_customers !== null ? String(act.max_customers) : "",
        rules: act.eligibility.map((rule) => ruleSchemaToEditable(rule)),
      }));
    }
    if (catalogActions.length > 0) {
      const first = catalogActions[0];
      return [
        {
          id: makeLocalId("act"),
          catalog_action_id: first.id,
          name: first.name,
          cost_per_customer: String(first.default_cost),
          assumed_save_rate: String(first.default_save_rate),
          max_customers: "",
          rules: prefillRules,
        },
      ];
    }
    return [
      {
        id: makeLocalId("act"),
        catalog_action_id: null,
        name: "Proactive support call",
        cost_per_customer: "15.00",
        assumed_save_rate: "0.150",
        max_customers: "",
        rules: prefillRules,
      },
    ];
  });
  const [clientError, setClientError] = useState<string | null>(null);

  // Collapsible catalog creator
  const [showNewCatalogForm, setShowNewCatalogForm] = useState(false);
  const [catalogName, setCatalogName] = useState("");
  const [catalogDesc, setCatalogDesc] = useState(
    "Assumed, not measured — placeholder catalog action."
  );
  const [catalogCost, setCatalogCost] = useState("25.00");
  const [catalogRate, setCatalogRate] = useState("0.180");
  const createActionMutation = useCreateActionMutation();

  function addActionFromCatalog(cat: ActionCatalogItemResponse) {
    setActions((prev) => [
      ...prev,
      {
        id: makeLocalId("act"),
        catalog_action_id: cat.id,
        name: cat.name,
        cost_per_customer: String(cat.default_cost),
        assumed_save_rate: String(cat.default_save_rate),
        max_customers: "",
        rules: [],
      },
    ]);
  }

  function addCustomAction() {
    setActions((prev) => [
      ...prev,
      {
        id: makeLocalId("act"),
        catalog_action_id: null,
        name: "",
        cost_per_customer: "20.00",
        assumed_save_rate: "0.150",
        max_customers: "",
        rules: [],
      },
    ]);
  }

  function updateAction(id: string, patch: Partial<EditableAction>) {
    setActions((prev) =>
      prev.map((item) => (item.id === id ? { ...item, ...patch } : item))
    );
  }

  function removeAction(id: string) {
    setActions((prev) => prev.filter((item) => item.id !== id));
  }

  function addRule(actionId: string) {
    const def = defaultRuleForField("Contract");
    setActions((prev) =>
      prev.map((item) =>
        item.id === actionId
          ? {
              ...item,
              rules: [
                ...item.rules,
                ruleSchemaToEditable({
                  field: def.field,
                  op: def.op,
                  value: def.value,
                }),
              ],
            }
          : item
      )
    );
  }

  function updateRule(
    actionId: string,
    ruleId: string,
    patch: Partial<EditableRule>
  ) {
    setActions((prev) =>
      prev.map((item) => {
        if (item.id !== actionId) {
          return item;
        }
        return {
          ...item,
          rules: item.rules.map((rule) =>
            rule.id === ruleId ? { ...rule, ...patch } : rule
          ),
        };
      })
    );
  }

  function handleFieldChange(actionId: string, ruleId: string, nextField: string) {
    const def = defaultRuleForField(nextField);
    const meta = getEligibilityFieldMeta(nextField);
    updateRule(actionId, ruleId, {
      field: nextField,
      op: def.op,
      valueText: String(def.value),
      valueMaxText: nextField === "probability" ? "1.0" : nextField === "tenure" ? "24" : "150",
      selectedOptions: meta.options ? [String(meta.options[0])] : [],
    });
  }

  function handleOpChange(
    actionId: string,
    ruleId: string,
    field: string,
    nextOp: EligibilityOp
  ) {
    const meta = getEligibilityFieldMeta(field);
    if (nextOp === "in" && meta.options) {
      updateRule(actionId, ruleId, {
        op: nextOp,
        selectedOptions: [String(meta.options[0])],
      });
      return;
    }
    if (nextOp === "between") {
      updateRule(actionId, ruleId, {
        op: nextOp,
        valueText: field === "probability" ? "0.4" : field === "tenure" ? "0" : "40",
        valueMaxText: field === "probability" ? "0.9" : field === "tenure" ? "24" : "120",
      });
      return;
    }
    updateRule(actionId, ruleId, { op: nextOp });
  }

  function removeRule(actionId: string, ruleId: string) {
    setActions((prev) =>
      prev.map((item) =>
        item.id === actionId
          ? { ...item, rules: item.rules.filter((r) => r.id !== ruleId) }
          : item
      )
    );
  }

  function handleCreateCatalogAction(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!catalogName.trim()) {
      return;
    }
    createActionMutation.mutate(
      {
        name: catalogName.trim(),
        description: catalogDesc.trim() || null,
        default_cost: catalogCost.trim(),
        default_save_rate: catalogRate.trim(),
      },
      {
        onSuccess: (created) => {
          addActionFromCatalog(created);
          setCatalogName("");
          setShowNewCatalogForm(false);
        },
      }
    );
  }

  function buildPayload(): CampaignWriteRequest | null {
    setClientError(null);
    if (!name.trim()) {
      setClientError("Enter a campaign name.");
      return null;
    }
    if (!batchId) {
      setClientError("Select a completed batch.");
      return null;
    }
    if (actions.length === 0) {
      setClientError("Add at least one campaign action.");
      return null;
    }

    const parsedHorizon = Number.parseInt(horizonMonths, 10);
    if (!Number.isSafeInteger(parsedHorizon) || parsedHorizon < 1) {
      setClientError("Horizon must be a positive integer number of months.");
      return null;
    }

    const actionInputs: CampaignActionInput[] = [];
    for (let i = 0; i < actions.length; i += 1) {
      const act = actions[i];
      if (!act.name.trim()) {
        setClientError(`Action #${i + 1} needs a name.`);
        return null;
      }
      const trimmedCap = act.max_customers.trim();
      let maxCust: number | null = null;
      if (trimmedCap.length > 0) {
        const parsedCap = Number.parseInt(trimmedCap, 10);
        if (!Number.isSafeInteger(parsedCap) || parsedCap < 1) {
          setClientError(
            `Max customers for "${act.name}" must be a positive whole number or left blank.`
          );
          return null;
        }
        maxCust = parsedCap;
      }

      actionInputs.push({
        catalog_action_id: act.catalog_action_id,
        name: act.name.trim(),
        cost_per_customer: act.cost_per_customer.trim(),
        assumed_save_rate: act.assumed_save_rate.trim(),
        max_customers: maxCust,
        eligibility: act.rules.map(editableToRuleSchema),
      });
    }

    return {
      name: name.trim(),
      batch_id: batchId,
      budget: budget.trim(),
      margin: margin.trim(),
      horizon_months: parsedHorizon,
      min_probability: minProbability.trim(),
      assumptions_note: assumptionsNote.trim() || null,
      actions: actionInputs,
    };
  }

  function triggerSubmit(runPreviewAfter: boolean) {
    const payload = buildPayload();
    if (!payload) {
      return;
    }
    onSubmit(payload, runPreviewAfter);
  }

  const parsedSubmitError = submitError
    ? formatApiErrorMessage(submitError)
    : null;

  return (
    <div className="space-y-6">
      {/* Step 1: Basics & Assumptions */}
      <section className="rounded-[10px] border border-[var(--border-strong)] bg-[var(--bg-surface)] p-5">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div>
            <h2 className="text-[17px] font-semibold tracking-[-0.015em] text-[var(--ink-primary)]">
              1. Campaign Basics &amp; Assumptions
            </h2>
            <p className="mt-0.5 max-w-[74ch] text-xs text-[var(--ink-muted)]">
              {CAMPAIGN_LABELS.assumptionsDisclaimer}
            </p>
          </div>
          <EvidenceBadge kind="assumed" />
        </div>

        <div className="mt-4 grid grid-cols-1 gap-4 md:grid-cols-2">
          <div>
            <label
              htmlFor="campaign-name"
              className="block text-xs font-semibold text-[var(--ink-secondary)]"
            >
              Campaign name
            </label>
            <input
              id="campaign-name"
              type="text"
              required
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="e.g. Q4 High-Risk Month-to-Month Retention"
              className="mt-1 h-11 w-full rounded-[6px] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-3 text-sm text-[var(--ink-primary)]"
            />
          </div>

          <div>
            <label
              htmlFor="campaign-batch"
              className="block text-xs font-semibold text-[var(--ink-secondary)]"
            >
              Completed batch (pins model version)
            </label>
            {completedBatches.length === 0 ? (
              <p className="mt-2 text-xs text-[var(--ink-primary)]">
                No completed batches available.{" "}
                <Link href="/batches" className="underline">
                  Upload and score a CSV batch first
                </Link>
                .
              </p>
            ) : (
              <select
                id="campaign-batch"
                value={batchId}
                onChange={(e) => setBatchId(e.target.value)}
                className="mt-1 h-11 w-full rounded-[6px] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-3 text-sm text-[var(--ink-primary)]"
              >
                {completedBatches.map((batch) => (
                  <option key={batch.id} value={batch.id}>
                    {batch.filename} ({formatDate(batch.created_at)} · Model{" "}
                    {batch.model_version ?? "—"})
                  </option>
                ))}
              </select>
            )}
          </div>
        </div>

        <div className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <div>
            <label
              htmlFor="campaign-budget"
              className="block text-xs font-semibold text-[var(--ink-secondary)]"
            >
              Budget (USD)
            </label>
            <input
              id="campaign-budget"
              type="number"
              min="0"
              step="0.01"
              required
              value={budget}
              onChange={(e) => setBudget(e.target.value)}
              className="mt-1 h-11 w-full rounded-[6px] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-3 text-sm tabular-nums text-[var(--ink-primary)]"
            />
            <p className="mt-1 text-xs text-[var(--ink-muted)]">
              Max total campaign spend
            </p>
          </div>

          <div>
            <label
              htmlFor="campaign-margin"
              className="block text-xs font-semibold text-[var(--ink-secondary)]"
            >
              Gross margin (0 to 1)
            </label>
            <input
              id="campaign-margin"
              type="number"
              min="0"
              max="1"
              step="0.01"
              required
              value={margin}
              onChange={(e) => setMargin(e.target.value)}
              className="mt-1 h-11 w-full rounded-[6px] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-3 text-sm tabular-nums text-[var(--ink-primary)]"
            />
            <p className="mt-1 text-xs text-[var(--ink-muted)]">
              {EVIDENCE_LABELS.assumed} (default 0.30)
            </p>
          </div>

          <div>
            <label
              htmlFor="campaign-horizon"
              className="block text-xs font-semibold text-[var(--ink-secondary)]"
            >
              Horizon (months)
            </label>
            <input
              id="campaign-horizon"
              type="number"
              min="1"
              max="120"
              step="1"
              required
              value={horizonMonths}
              onChange={(e) => setHorizonMonths(e.target.value)}
              className="mt-1 h-11 w-full rounded-[6px] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-3 text-sm tabular-nums text-[var(--ink-primary)]"
            />
            <p className="mt-1 text-xs text-[var(--ink-muted)]">
              {EVIDENCE_LABELS.assumed} (default 12)
            </p>
          </div>

          <div>
            <label
              htmlFor="campaign-min-prob"
              className="block text-xs font-semibold text-[var(--ink-secondary)]"
            >
              Min churn probability (0 to 1)
            </label>
            <input
              id="campaign-min-prob"
              type="number"
              min="0"
              max="1"
              step="0.01"
              required
              value={minProbability}
              onChange={(e) => setMinProbability(e.target.value)}
              className="mt-1 h-11 w-full rounded-[6px] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-3 text-sm tabular-nums text-[var(--ink-primary)]"
            />
            <p className="mt-1 text-xs text-[var(--ink-muted)]">
              {EVIDENCE_LABELS.predicted} eligibility cutoff
            </p>
          </div>
        </div>

        <div className="mt-4">
          <label
            htmlFor="campaign-note"
            className="block text-xs font-semibold text-[var(--ink-secondary)]"
          >
            Assumptions note (included in campaign view and approved CSV export)
          </label>
          <textarea
            id="campaign-note"
            rows={2}
            value={assumptionsNote}
            onChange={(e) => setAssumptionsNote(e.target.value)}
            className="mt-1 w-full rounded-[6px] border border-[var(--border-strong)] bg-[var(--bg-surface)] p-3 text-sm text-[var(--ink-primary)]"
          />
        </div>
      </section>

      {/* Step 2: Actions & Eligibility */}
      <section className="rounded-[10px] border border-[var(--border-strong)] bg-[var(--bg-surface)] p-5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 className="text-[17px] font-semibold tracking-[-0.015em] text-[var(--ink-primary)]">
              2. Actions &amp; Eligibility Rules
            </h2>
            <p className="mt-0.5 max-w-[74ch] text-xs text-[var(--ink-muted)]">
              {CAMPAIGN_LABELS.actionCostHint} Adding from the catalog snapshots
              cost and save rate onto this campaign.
            </p>
          </div>
          <EvidenceBadge kind="assumed" />
        </div>

        {/* Catalog quick-add */}
        <div className="mt-4 rounded-[8px] border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-3.5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-xs font-semibold text-[var(--ink-secondary)]">
              Add from Action Catalog ({EVIDENCE_LABELS.assumed})
            </span>
            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={() => setShowNewCatalogForm((v) => !v)}
                className="workspace-button inline-flex min-h-11 items-center rounded-[6px] px-3 text-xs font-semibold"
              >
                {showNewCatalogForm ? "Hide catalog form" : "+ New catalog action"}
              </button>
              <button
                type="button"
                onClick={addCustomAction}
                className="workspace-button inline-flex min-h-11 items-center rounded-[6px] px-3 text-xs font-semibold"
              >
                + Add custom action
              </button>
            </div>
          </div>

          {catalogActions.length > 0 && (
            <div className="mt-3 flex flex-wrap gap-2">
              {catalogActions.map((cat) => (
                <button
                  key={cat.id}
                  type="button"
                  onClick={() => addActionFromCatalog(cat)}
                  className="workspace-button inline-flex min-h-11 items-center gap-1.5 rounded-[6px] px-3 text-xs font-medium"
                >
                  <span>+ {cat.name}</span>
                  <span className="font-mono text-xs tabular-nums text-[var(--ink-muted)]">
                    ({formatCurrency(cat.default_cost)} ·{" "}
                    {formatPercent(cat.default_save_rate, 0)})
                  </span>
                </button>
              ))}
            </div>
          )}

          {showNewCatalogForm && (
            <form
              onSubmit={handleCreateCatalogAction}
              className="mt-3 space-y-3 rounded-[8px] border border-[var(--border-strong)] bg-[var(--bg-surface)] p-4"
            >
              <div className="flex items-center justify-between gap-2">
                <h3 className="text-xs font-semibold text-[var(--ink-primary)]">
                  Create Reusable Catalog Action ({EVIDENCE_LABELS.assumed})
                </h3>
              </div>
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                <input
                  type="text"
                  required
                  value={catalogName}
                  onChange={(e) => setCatalogName(e.target.value)}
                  placeholder="Action name"
                  aria-label="New catalog action name"
                  className="h-11 rounded-[6px] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-3 text-sm"
                />
                <input
                  type="number"
                  min="0"
                  step="0.01"
                  required
                  value={catalogCost}
                  onChange={(e) => setCatalogCost(e.target.value)}
                  placeholder="Default cost ($)"
                  aria-label="New catalog default cost"
                  className="h-11 rounded-[6px] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-3 text-sm tabular-nums"
                />
                <input
                  type="number"
                  min="0"
                  max="1"
                  step="0.01"
                  required
                  value={catalogRate}
                  onChange={(e) => setCatalogRate(e.target.value)}
                  placeholder="Default save rate (0-1)"
                  aria-label="New catalog default save rate"
                  className="h-11 rounded-[6px] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-3 text-sm tabular-nums"
                />
              </div>
              <div className="flex flex-wrap items-center gap-3">
                <input
                  type="text"
                  value={catalogDesc}
                  onChange={(e) => setCatalogDesc(e.target.value)}
                  placeholder="Description"
                  aria-label="New catalog action description"
                  className="h-11 flex-1 min-w-[200px] rounded-[6px] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-3 text-sm"
                />
                <button
                  type="submit"
                  disabled={createActionMutation.isPending}
                  className="inline-flex min-h-11 items-center rounded-[6px] bg-[var(--accent-primary)] px-4 text-xs font-semibold text-[var(--on-accent)] hover:bg-[var(--accent-primary-hover)] disabled:opacity-60"
                >
                  {createActionMutation.isPending
                    ? "Saving..."
                    : "Save to catalog & add"}
                </button>
              </div>
              {createActionMutation.isError && (
                <p role="alert" className="text-xs text-[var(--ink-primary)]">
                  {formatApiErrorMessage(createActionMutation.error).description}
                </p>
              )}
            </form>
          )}
        </div>

        {/* Campaign-owned actions list */}
        <div className="mt-4 space-y-4">
          {actions.map((act, actIdx) => (
            <div
              key={act.id}
              className="rounded-[8px] border border-[var(--border-strong)] bg-[var(--bg-canvas)] p-4"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="text-sm font-semibold text-[var(--ink-primary)]">
                  Action #{actIdx + 1}
                  {act.catalog_action_id ? (
                    <span className="ml-2 rounded bg-[var(--bg-surface)] px-2 py-0.5 text-xs font-medium text-[var(--ink-muted)] ring-1 ring-inset ring-[var(--border-subtle)]">
                      Catalog snapshot
                    </span>
                  ) : null}
                </h3>
                {actions.length > 1 && (
                  <button
                    type="button"
                    onClick={() => removeAction(act.id)}
                    className="inline-flex min-h-11 items-center gap-1 rounded-[6px] border border-[var(--control-border)] bg-[var(--bg-chrome)] px-2.5 text-xs font-semibold text-[var(--ink-primary)] hover:bg-[var(--bg-hover)]"
                  >
                    <CloseIcon className="h-3.5 w-3.5" />
                    <span>Remove</span>
                  </button>
                )}
              </div>

              <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
                <div>
                  <label
                    htmlFor={`${act.id}-name`}
                    className="block text-xs font-medium text-[var(--ink-secondary)]"
                  >
                    Action name
                  </label>
                  <input
                    id={`${act.id}-name`}
                    type="text"
                    required
                    value={act.name}
                    onChange={(e) =>
                      updateAction(act.id, { name: e.target.value })
                    }
                    className="mt-1 h-11 w-full rounded-[6px] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-3 text-sm text-[var(--ink-primary)]"
                  />
                </div>

                <div>
                  <label
                    htmlFor={`${act.id}-cost`}
                    className="block text-xs font-medium text-[var(--ink-secondary)]"
                  >
                    Cost / customer ($)
                  </label>
                  <input
                    id={`${act.id}-cost`}
                    type="number"
                    min="0"
                    step="0.01"
                    required
                    value={act.cost_per_customer}
                    onChange={(e) =>
                      updateAction(act.id, { cost_per_customer: e.target.value })
                    }
                    className="mt-1 h-11 w-full rounded-[6px] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-3 text-sm tabular-nums text-[var(--ink-primary)]"
                  />
                </div>

                <div>
                  <label
                    htmlFor={`${act.id}-rate`}
                    className="block text-xs font-medium text-[var(--ink-secondary)]"
                  >
                    Save rate ({EVIDENCE_LABELS.assumed})
                  </label>
                  <input
                    id={`${act.id}-rate`}
                    type="number"
                    min="0"
                    max="1"
                    step="0.01"
                    required
                    value={act.assumed_save_rate}
                    onChange={(e) =>
                      updateAction(act.id, { assumed_save_rate: e.target.value })
                    }
                    className="mt-1 h-11 w-full rounded-[6px] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-3 text-sm tabular-nums text-[var(--ink-primary)]"
                  />
                </div>

                <div>
                  <label
                    htmlFor={`${act.id}-cap`}
                    className="block text-xs font-medium text-[var(--ink-secondary)]"
                  >
                    Max customers (optional)
                  </label>
                  <input
                    id={`${act.id}-cap`}
                    type="number"
                    min="1"
                    step="1"
                    placeholder="Unlimited"
                    value={act.max_customers}
                    onChange={(e) =>
                      updateAction(act.id, { max_customers: e.target.value })
                    }
                    className="mt-1 h-11 w-full rounded-[6px] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-3 text-sm tabular-nums text-[var(--ink-primary)]"
                  />
                </div>
              </div>

              {/* Eligibility Rules */}
              <div className="mt-4 border-t border-[var(--border-subtle)] pt-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-xs font-semibold text-[var(--ink-secondary)]">
                    Eligibility conditions (all must hold — AND)
                  </span>
                  <button
                    type="button"
                    onClick={() => addRule(act.id)}
                    className="workspace-button inline-flex min-h-11 items-center rounded-[6px] px-3 text-xs font-medium"
                  >
                    + Add eligibility rule
                  </button>
                </div>

                {act.rules.length === 0 ? (
                  <p className="mt-2 text-xs text-[var(--ink-muted)]">
                    No extra filter rules — all customers meeting the campaign
                    minimum churn probability are eligible for this action.
                  </p>
                ) : (
                  <div className="mt-2 space-y-2.5">
                    {act.rules.map((rule) => {
                      const meta = getEligibilityFieldMeta(rule.field);
                      return (
                        <div
                          key={rule.id}
                          className="flex flex-wrap items-center gap-2 rounded-[6px] border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-2.5"
                        >
                          <select
                            aria-label="Eligibility field"
                            value={rule.field}
                            onChange={(e) =>
                              handleFieldChange(act.id, rule.id, e.target.value)
                            }
                            className="h-11 rounded-[6px] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-2.5 text-xs font-medium text-[var(--ink-primary)]"
                          >
                            {ELIGIBILITY_FIELDS.map((f) => (
                              <option key={f.field} value={f.field}>
                                {f.label}
                              </option>
                            ))}
                          </select>

                          <select
                            aria-label="Eligibility operator"
                            value={rule.op}
                            onChange={(e) =>
                              handleOpChange(
                                act.id,
                                rule.id,
                                rule.field,
                                e.target.value as EligibilityOp
                              )
                            }
                            className="h-11 rounded-[6px] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-2.5 text-xs text-[var(--ink-primary)]"
                          >
                            {meta.allowedOps.map((op) => (
                              <option key={op} value={op}>
                                {ELIGIBILITY_OP_LABELS[op]}
                              </option>
                            ))}
                          </select>

                          {meta.options && rule.op !== "in" ? (
                            <select
                              aria-label="Eligibility value"
                              value={rule.valueText}
                              onChange={(e) =>
                                updateRule(act.id, rule.id, {
                                  valueText: e.target.value,
                                })
                              }
                              className="h-11 min-w-[160px] rounded-[6px] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-2.5 text-xs text-[var(--ink-primary)]"
                            >
                              {meta.options.map((opt) => (
                                <option key={String(opt)} value={String(opt)}>
                                  {String(opt)}
                                </option>
                              ))}
                            </select>
                          ) : meta.options && rule.op === "in" ? (
                            <div className="flex flex-wrap items-center gap-1.5">
                              {meta.options.map((opt) => {
                                const val = String(opt);
                                const checked =
                                  rule.selectedOptions.includes(val);
                                return (
                                  <label
                                    key={val}
                                    className={`inline-flex min-h-10 cursor-pointer items-center gap-1.5 rounded-[6px] border px-2.5 text-xs ${
                                      checked
                                        ? "border-[var(--accent-primary)] bg-[var(--accent-soft)] font-semibold text-[var(--accent-primary)]"
                                        : "border-[var(--border-strong)] bg-[var(--bg-surface)] text-[var(--ink-secondary)]"
                                    }`}
                                  >
                                    <input
                                      type="checkbox"
                                      checked={checked}
                                      onChange={() => {
                                        const next = checked
                                          ? rule.selectedOptions.filter(
                                              (s) => s !== val
                                            )
                                          : [...rule.selectedOptions, val];
                                        updateRule(act.id, rule.id, {
                                          selectedOptions: next,
                                        });
                                      }}
                                    />
                                    <span>{val}</span>
                                  </label>
                                );
                              })}
                            </div>
                          ) : rule.op === "between" ? (
                            <div className="flex items-center gap-1.5">
                              <input
                                type="number"
                                aria-label="Minimum value"
                                min={meta.min}
                                max={meta.max}
                                step={meta.step ?? "any"}
                                value={rule.valueText}
                                onChange={(e) =>
                                  updateRule(act.id, rule.id, {
                                    valueText: e.target.value,
                                  })
                                }
                                className="h-11 w-24 rounded-[6px] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-2.5 text-xs tabular-nums"
                              />
                              <span className="text-xs text-[var(--ink-muted)]">
                                to
                              </span>
                              <input
                                type="number"
                                aria-label="Maximum value"
                                min={meta.min}
                                max={meta.max}
                                step={meta.step ?? "any"}
                                value={rule.valueMaxText}
                                onChange={(e) =>
                                  updateRule(act.id, rule.id, {
                                    valueMaxText: e.target.value,
                                  })
                                }
                                className="h-11 w-24 rounded-[6px] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-2.5 text-xs tabular-nums"
                              />
                            </div>
                          ) : (
                            <input
                              type={rule.op === "in" ? "text" : "number"}
                              aria-label="Eligibility value"
                              min={rule.op === "in" ? undefined : meta.min}
                              max={rule.op === "in" ? undefined : meta.max}
                              step={rule.op === "in" ? undefined : meta.step ?? "any"}
                              placeholder={
                                rule.op === "in" ? "Comma-separated values" : ""
                              }
                              value={rule.valueText}
                              onChange={(e) =>
                                updateRule(act.id, rule.id, {
                                  valueText: e.target.value,
                                })
                              }
                              className="h-11 w-36 rounded-[6px] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-2.5 text-xs tabular-nums"
                            />
                          )}

                          <button
                            type="button"
                            onClick={() => removeRule(act.id, rule.id)}
                            aria-label="Remove eligibility rule"
                            className="ml-auto inline-flex h-11 w-11 items-center justify-center rounded-[6px] border border-[var(--border-subtle)] text-[var(--ink-muted)] hover:bg-[var(--bg-hover)] hover:text-[var(--ink-primary)]"
                          >
                            <CloseIcon className="h-4 w-4" />
                          </button>
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>
            </div>
          ))}
        </div>
      </section>

      {clientError && (
        <div
          role="alert"
          className="rounded-[8px] border border-[var(--control-border)] bg-[var(--bg-chrome)] px-4 py-3 text-sm text-[var(--ink-primary)]"
        >
          {clientError}
        </div>
      )}

      {parsedSubmitError && (
        <div
          role="alert"
          className="rounded-[8px] border border-[var(--control-border)] bg-[var(--bg-chrome)] px-4 py-3 text-sm text-[var(--ink-primary)]"
        >
          <p className="font-semibold">{parsedSubmitError.title}</p>
          <p className="mt-0.5 text-xs">{parsedSubmitError.description}</p>
        </div>
      )}

      <div className="flex flex-wrap items-center justify-between gap-3 rounded-[10px] border border-[var(--border-strong)] bg-[var(--bg-surface)] p-4">
        <p className="text-xs text-[var(--ink-muted)]">
          {mode === "edit"
            ? "Saving edits increments campaign revision and clears any prior preview snapshot."
            : "Preview freezes eligible customer assignments under the selected batch and pinned model."}
        </p>

        <div className="flex flex-wrap items-center gap-2">
          {onCancel && (
            <button
              type="button"
              onClick={onCancel}
              disabled={isSubmitting}
              className="workspace-button inline-flex min-h-11 items-center rounded-[6px] px-3.5 text-sm font-medium"
            >
              Cancel
            </button>
          )}

          <button
            type="button"
            disabled={isSubmitting || completedBatches.length === 0}
            onClick={() => triggerSubmit(false)}
            className="workspace-button inline-flex min-h-11 items-center rounded-[6px] px-4 text-sm font-semibold disabled:cursor-not-allowed disabled:opacity-50"
          >
            {mode === "edit" ? "Save edits" : "Save draft"}
          </button>

          <button
            type="button"
            disabled={isSubmitting || completedBatches.length === 0}
            onClick={() => triggerSubmit(true)}
            className="inline-flex min-h-11 items-center rounded-[6px] bg-[var(--accent-primary)] px-4 text-sm font-semibold text-[var(--on-accent)] transition-colors duration-150 hover:bg-[var(--accent-primary-hover)] disabled:cursor-not-allowed disabled:opacity-50"
          >
            {isSubmitting
              ? "Running preview..."
              : mode === "edit"
                ? "Save edits & re-preview"
                : "Save & run preview"}
          </button>
        </div>
      </div>
    </div>
  );
}
