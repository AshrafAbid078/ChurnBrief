"""Pure-Python one-page PDF 1.4 summary report generator for approved campaigns."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class PdfActionRow:
    name: str
    cost_per_customer: str
    assumed_save_rate: str
    targeted_customers: int
    total_cost: str
    expected_net_gain: str


@dataclass(frozen=True)
class ApprovedCampaignPdfData:
    campaign_id: str
    campaign_name: str
    batch_filename: str
    model_version: str
    revision: int
    approved_by_email: str
    approved_at_utc: str
    approved_input_hash: str
    budget: str
    total_cost: str
    remaining_budget: str
    targeted_customers: int
    expected_saved_customers: str
    expected_net_gain: str
    margin: str
    horizon_months: int
    min_probability: str
    assumptions_note: str
    actions: Sequence[PdfActionRow]


def _pdf_escape(text: str, *, max_len: int | None = None) -> str:
    cleaned = " ".join(text.replace("\r", " ").replace("\n", " ").split())
    ascii_safe = cleaned.encode("ascii", errors="replace").decode("ascii")
    if max_len is not None and len(ascii_safe) > max_len:
        ascii_safe = ascii_safe[: max(1, max_len - 3)].rstrip() + "..."
    return ascii_safe.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _wrap_text(text: str, width: int, max_lines: int) -> list[str]:
    words = text.split()
    if not words:
        return ["None recorded."]
    lines: list[str] = []
    current = words[0]
    for word in words[1:]:
        if len(current) + 1 + len(word) <= width:
            current = f"{current} {word}"
        else:
            lines.append(current)
            current = word
            if len(lines) >= max_lines - 1:
                break
    remaining_idx = sum(len(line.split()) for line in lines)
    tail = " ".join(words[remaining_idx:])
    if tail:
        lines.append(tail[: width - 3].rstrip() + "..." if len(tail) > width else tail)
    return lines[:max_lines]


def _fmt_money(raw: str) -> str:
    val = Decimal(raw)
    sign = "-" if val < 0 else ""
    return f"{sign}${abs(val):,.2f}"


def _fmt_pct(raw: str) -> str:
    val = Decimal(raw) * Decimal("100")
    return f"{val:.1f}%"


def build_approved_campaign_pdf(data: ApprovedCampaignPdfData) -> bytes:
    """Render a compact, standards-compliant one-page US Letter PDF 1.4 document."""
    ops: list[str] = []

    def text(x: int, y: int, content: str, *, size: int = 10, bold: bool = False) -> None:
        font = "F2" if bold else "F1"
        ops.append(f"BT /{font} {size} Tf 1 0 0 1 {x} {y} Tm ({_pdf_escape(content)}) Tj ET")

    def hline(x1: int, x2: int, y: int, width: float = 0.6) -> None:
        ops.append(f"q {width:.2f} w 0.80 0.84 0.88 RG {x1} {y} m {x2} {y} l S Q")

    def fill_rect(x: int, y: int, w: int, h: int, r: float, g: float, b: float) -> None:
        ops.append(f"q {r:.3f} {g:.3f} {b:.3f} rg {x} {y} {w} {h} re f Q")

    # Header bar
    fill_rect(42, 720, 528, 42, 0.118, 0.251, 0.686)
    ops.append("q 1 1 1 rg")
    text(54, 744, "CHURNBRIEF - APPROVED CAMPAIGN SNAPSHOT REPORT", size=12, bold=True)
    text(
        54,
        728,
        f"Campaign: {_pdf_escape(data.campaign_name, max_len=74)}",
        size=9,
        bold=False,
    )
    ops.append("Q")

    # Approval & Model Attribution Section
    ops.append("0.06 0.09 0.16 rg")
    y = 696
    text(42, y, "1. Approval & Model Attribution (Frozen Snapshot)", size=11, bold=True)
    hline(42, 570, y - 5)
    y -= 20
    text(42, y, f"Campaign ID: {data.campaign_id}", size=9)
    text(320, y, f"Model Version (Predicted): {data.model_version}", size=9, bold=True)
    y -= 14
    text(42, y, f"Scored Batch: {_pdf_escape(data.batch_filename, max_len=42)}", size=9)
    text(320, y, f"Revision: {data.revision}", size=9)
    y -= 14
    text(42, y, f"Approved By: {_pdf_escape(data.approved_by_email, max_len=44)}", size=9)
    text(320, y, f"Approved At (UTC): {data.approved_at_utc[:19]}", size=9)
    y -= 14
    text(
        42,
        y,
        f"Approved Input SHA-256: {data.approved_input_hash[:32]}",
        size=8,
    )

    # Scenario Totals (Calculated scenario)
    y -= 24
    text(42, y, "2. Scenario Budget & Allocation Totals (Calculated scenario)", size=11, bold=True)
    hline(42, 570, y - 5)
    y -= 22
    fill_rect(42, y - 34, 528, 44, 0.96, 0.97, 0.99)
    ops.append("0.06 0.09 0.16 rg")
    text(52, y - 4, "Budget Cap", size=8)
    text(52, y - 18, _fmt_money(data.budget), size=11, bold=True)

    text(152, y - 4, "Total Spend", size=8)
    text(152, y - 18, _fmt_money(data.total_cost), size=11, bold=True)

    text(252, y - 4, "Remaining Budget", size=8)
    text(252, y - 18, _fmt_money(data.remaining_budget), size=11, bold=True)

    text(366, y - 4, "Targeted Customers", size=8)
    text(366, y - 18, f"{data.targeted_customers:,}", size=11, bold=True)

    text(468, y - 4, "Expected Net Gain", size=8)
    text(468, y - 18, _fmt_money(data.expected_net_gain), size=11, bold=True)

    y -= 48
    text(
        42,
        y,
        (
            f"Expected Saved Customers (Calculated scenario): {data.expected_saved_customers}  |  "
            "Note: Heuristic greedy scenario, not measured causal uplift."
        ),
        size=8,
    )

    # Assumptions Section (Assumed, not measured)
    y -= 24
    text(42, y, "3. Scenario Assumptions (Assumed, not measured)", size=11, bold=True)
    hline(42, 570, y - 5)
    y -= 18
    text(42, y, f"Gross Margin (Assumed, not measured): {_fmt_pct(data.margin)}", size=9)
    text(
        295,
        y,
        f"Planning Horizon (Assumed, not measured): {data.horizon_months} months",
        size=9,
    )
    y -= 14
    text(
        42,
        y,
        f"Minimum Churn Probability (Predicted threshold): {_fmt_pct(data.min_probability)}",
        size=9,
    )
    y -= 16
    text(42, y, "Analyst Note (Assumed, not measured):", size=9, bold=True)
    for line in _wrap_text(data.assumptions_note or "None recorded.", width=92, max_lines=3):
        y -= 12
        text(52, y, line, size=8)

    # Action Totals Table
    y -= 24
    text(
        42,
        y,
        "4. Action Totals (Cost & Save Rate: Assumed, not measured | Gain: Calculated scenario)",
        size=10,
        bold=True,
    )
    hline(42, 570, y - 5)
    y -= 20
    fill_rect(42, y - 5, 528, 16, 0.94, 0.96, 0.98)
    ops.append("0.06 0.09 0.16 rg")
    text(46, y, "Action Snapshot", size=8, bold=True)
    text(226, y, "Cost/Cust", size=8, bold=True)
    text(288, y, "Save Rate", size=8, bold=True)
    text(350, y, "Targeted", size=8, bold=True)
    text(412, y, "Total Spend", size=8, bold=True)
    text(492, y, "Exp Net Gain", size=8, bold=True)

    max_rows = 12
    shown_actions = list(data.actions[:max_rows])
    for row in shown_actions:
        y -= 16
        if y < 90:
            break
        text(46, y, _pdf_escape(row.name, max_len=34), size=8)
        text(226, y, _fmt_money(row.cost_per_customer), size=8)
        text(288, y, _fmt_pct(row.assumed_save_rate), size=8)
        text(350, y, f"{row.targeted_customers:,}", size=8)
        text(412, y, _fmt_money(row.total_cost), size=8)
        text(492, y, _fmt_money(row.expected_net_gain), size=8)
        hline(42, 570, y - 4, width=0.3)

    if len(data.actions) > len(shown_actions):
        y -= 14
        text(
            46,
            y,
            f"... and {len(data.actions) - len(shown_actions)} additional actions in approved CSV.",
            size=8,
        )

    # Footer Honesty Disclaimer
    hline(42, 570, 68)
    text(
        42,
        54,
        "Evidence Disclosure: Churn probabilities are Predicted from a static benchmark model. "
        "Save rates, margins, horizons, and costs are",
        size=7,
    )
    text(
        42,
        44,
        "Assumed, not measured. Budget allocation and net gain are Calculated scenarios, "
        "never observed causal treatment effects.",
        size=7,
    )

    stream_bytes = "\n".join(ops).encode("ascii")

    objects: list[bytes] = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        (
            b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Resources << /Font << /F1 4 0 R /F2 5 0 R >> >> /Contents 6 0 R >>\nendobj\n"
        ),
        b"4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
        b"5 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>\nendobj\n",
        (
            f"6 0 obj\n<< /Length {len(stream_bytes)} >>\nstream\n".encode("ascii")
            + stream_bytes
            + b"\nendstream\nendobj\n"
        ),
    ]

    buf = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets: list[int] = [0]
    for obj in objects:
        offsets.append(len(buf))
        buf.extend(obj)

    xref_pos = len(buf)
    buf.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    buf.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        buf.extend(f"{offset:010d} 00000 n \n".encode("ascii"))
    buf.extend(
        (
            f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref_pos}\n%%EOF\n"
        ).encode("ascii")
    )
    return bytes(buf)
