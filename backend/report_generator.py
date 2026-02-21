"""
PDF Institutional Audit Report Generator.

Generates a formatted PDF "Institutional Risk Audit" from the last simulation
run, containing key risk metrics, slippage analysis, fraud alerts, credit score
distribution, and time-to-drain analysis.

Uses fpdf2 for PDF generation (lightweight, no system dependencies).
"""

from __future__ import annotations

import io
import logging
from datetime import datetime
from typing import Any

LOG = logging.getLogger("report_generator")

try:
    from fpdf import FPDF
    _HAS_FPDF = True
except ImportError:
    _HAS_FPDF = False
    LOG.warning("fpdf2 not installed — PDF report generation unavailable")


class AuditReportPDF(FPDF):
    """Custom PDF with header/footer for institutional audit reports."""

    def __init__(self, title: str = "DeFi Risk Audit Report"):
        super().__init__()
        self._title = title
        self._generated_at = datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC")

    def header(self):
        self.set_font("Helvetica", "B", 14)
        self.cell(0, 10, self._title, align="C", new_x="LMARGIN", new_y="NEXT")
        self.set_font("Helvetica", "", 8)
        self.set_text_color(120, 120, 120)
        self.cell(0, 5, f"Generated: {self._generated_at}", align="C", new_x="LMARGIN", new_y="NEXT")
        self.set_text_color(0, 0, 0)
        self.ln(5)

    def footer(self):
        self.set_y(-15)
        self.set_font("Helvetica", "I", 8)
        self.set_text_color(140, 140, 140)
        self.cell(0, 10, f"Page {self.page_no()}/{{nb}} | Confidential — Institutional Use Only",
                  align="C")

    def section_title(self, title: str):
        self.set_font("Helvetica", "B", 12)
        self.set_fill_color(240, 240, 250)
        self.cell(0, 8, f"  {title}", fill=True, new_x="LMARGIN", new_y="NEXT")
        self.ln(3)

    def kv_row(self, key: str, value: str, bold_value: bool = False):
        self.set_font("Helvetica", "", 10)
        self.cell(70, 6, key, new_x="RIGHT")
        self.set_font("Helvetica", "B" if bold_value else "", 10)
        self.cell(0, 6, value, new_x="LMARGIN", new_y="NEXT")

    def table_header(self, cols: list[tuple[str, int]]):
        self.set_font("Helvetica", "B", 9)
        self.set_fill_color(50, 50, 80)
        self.set_text_color(255, 255, 255)
        for label, width in cols:
            self.cell(width, 7, label, border=1, fill=True, align="C")
        self.ln()
        self.set_text_color(0, 0, 0)

    def table_row(self, values: list[str], widths: list[int], highlight: bool = False):
        self.set_font("Helvetica", "", 9)
        if highlight:
            self.set_fill_color(255, 240, 240)
        for val, w in zip(values, widths):
            self.cell(w, 6, val, border=1, fill=highlight, align="C")
        self.ln()


def generate_audit_pdf(metrics: dict[str, Any]) -> bytes:
    """Generate a PDF audit report from simulation metrics.

    Returns the raw PDF bytes suitable for streaming via HTTP.
    """
    if not _HAS_FPDF:
        raise RuntimeError("fpdf2 is not installed. Run: pip install fpdf2")

    pdf = AuditReportPDF("DeFi Institutional Risk Audit Report")
    pdf.alias_nb_pages()
    pdf.add_page()

    # ── 1. Executive Summary ──────────────────────────────────────────
    pdf.section_title("1. Executive Summary")
    pdf.kv_row("Max Slippage:", f"{metrics.get('max_slippage', 0):.2f}%", bold_value=True)
    pdf.kv_row("Mean Slippage:", f"{metrics.get('mean_slippage', 0):.3f}%")
    pdf.kv_row("Total Events Processed:", f"{int(metrics.get('total_events', 0)):,}")
    pdf.kv_row("Slippage Breaches (>15%):", f"{int(metrics.get('total_breaches', 0)):,}")
    pdf.kv_row("Liquidations Triggered:", f"{int(metrics.get('total_liquidated', 0)):,}")
    pdf.kv_row("Median Time-to-Drain:", f"{metrics.get('time_to_drain', 0):.1f}s", bold_value=True)
    pdf.kv_row("Impermanent Loss:", f"{metrics.get('impermanent_loss_pct', 0):.4f}%")
    pdf.kv_row("Contagion Cascades:", f"{int(metrics.get('contagion_cascades', 0))}")
    pdf.kv_row("Total Gas Used:", f"{int(metrics.get('total_gas', 0)):,}")
    pdf.kv_row("Simulation Time:",
               f"{metrics.get('layer1_seconds', 0):.2f}s (L1) + "
               f"{metrics.get('layer2_seconds', 0):.2f}s (L2)")
    pdf.ln(5)

    # ── 2. AI Models Used ─────────────────────────────────────────────
    ai_models = metrics.get("ai_models_used", [])
    if ai_models:
        pdf.section_title("2. AI & ML Models Deployed")
        pdf.set_font("Helvetica", "", 10)
        for model in ai_models:
            pdf.cell(0, 6, f"  • {model}", new_x="LMARGIN", new_y="NEXT")
        ml_summary = metrics.get("ml_anomaly_summary", {})
        if ml_summary and ml_summary.get("fitted"):
            pdf.ln(2)
            pdf.kv_row("IsolationForest Events Scored:", f"{ml_summary.get('events_scored', 0):,}")
            pdf.kv_row("ML Anomalies Detected:", f"{ml_summary.get('anomalies_detected', 0):,}")
            pdf.kv_row("Mean Anomaly Score:", f"{ml_summary.get('mean_score', 0):.4f}")
        pdf.ln(5)

    # ── 3. Fraud Detection Summary ────────────────────────────────────
    fraud = metrics.get("fraud_summary", {})
    if fraud:
        pdf.section_title("3. Fraud Detection Summary")
        pdf.kv_row("Total Alerts:", f"{fraud.get('total_alerts', 0)}")
        pdf.kv_row("Critical:", f"{fraud.get('critical_count', 0)}", bold_value=True)
        pdf.kv_row("High:", f"{fraud.get('high_count', 0)}")
        pdf.kv_row("Medium:", f"{fraud.get('medium_count', 0)}")
        pdf.kv_row("Low:", f"{fraud.get('low_count', 0)}")

        alerts = fraud.get("alerts", [])
        if alerts:
            pdf.ln(3)
            cols = [("Type", 40), ("Severity", 25), ("Confidence", 25), ("Description", 100)]
            pdf.table_header(cols)
            for alert in alerts[:20]:  # cap at 20 rows
                is_critical = alert.get("severity") == "critical"
                pdf.table_row(
                    [
                        alert.get("alert_type", "")[:20],
                        alert.get("severity", ""),
                        f"{alert.get('confidence', 0):.2f}",
                        alert.get("description", "")[:55],
                    ],
                    [40, 25, 25, 100],
                    highlight=is_critical,
                )
        pdf.ln(5)

    # ── 4. Credit Score Distribution ──────────────────────────────────
    credit = metrics.get("credit_scores", {})
    if credit:
        pdf.section_title("4. Credit Score Distribution")
        tiers = credit.get("tiers", {})
        if tiers:
            cols = [("Tier", 30), ("Count", 30), ("Description", 130)]
            pdf.table_header(cols)
            tier_desc = {
                "AAA": "Excellent", "AA": "Very Good", "A": "Good",
                "BBB": "Adequate", "BB": "Below Average", "B": "Poor", "C": "Very Poor",
            }
            for tier, count in sorted(tiers.items()):
                pdf.table_row(
                    [tier, str(count), tier_desc.get(tier, "")],
                    [30, 30, 130],
                )
        pdf.kv_row("Total Participants:", f"{credit.get('total_participants', 0)}")
        pdf.ln(5)

    # ── 5. ZK Proof Verification ──────────────────────────────────────
    zk_proofs = metrics.get("zk_credit_proofs", [])
    if zk_proofs:
        pdf.section_title("5. Zero-Knowledge Proof Verification")
        verified_count = sum(1 for p in zk_proofs if p.get("verified", False))
        pdf.kv_row("Total ZK Proofs Generated:", str(len(zk_proofs)))
        pdf.kv_row("Successfully Verified:", str(verified_count), bold_value=True)
        pdf.kv_row("Verification Rate:", f"{verified_count / len(zk_proofs) * 100:.1f}%")
        pdf.ln(5)

    # ── 6. Interest Rate Analysis ─────────────────────────────────────
    snapshots = metrics.get("interest_snapshots", [])
    if snapshots:
        pdf.section_title("6. Interest Rate Snapshots")
        cols = [("Step", 20), ("Utilization", 40), ("Interest Rate", 40), ("Protocol", 90)]
        pdf.table_header(cols)
        for i, snap in enumerate(snapshots[:15]):
            util = float(snap.get("utilization_rate", snap.get("utilization", 0)))
            rate = float(snap.get("interest_rate", snap.get("rate", 0)))
            proto = snap.get("protocol", snap.get("asset", f"Step {i + 1}"))
            pdf.table_row(
                [str(i + 1), f"{util * 100:.1f}%", f"{rate * 100:.2f}%", str(proto)[:50]],
                [20, 40, 40, 90],
            )
        pdf.ln(5)

    # ── 7. Risk Assessment ────────────────────────────────────────────
    pdf.section_title("7. Risk Assessment")
    max_slip = metrics.get("max_slippage", 0)
    ttd = metrics.get("time_to_drain", 0)
    liquidated = int(metrics.get("total_liquidated", 0))

    if max_slip > 15 or liquidated > 0:
        risk_level = "CRITICAL"
        risk_color = (220, 40, 40)
    elif max_slip > 5 or ttd < 5:
        risk_level = "HIGH"
        risk_color = (220, 140, 0)
    elif max_slip > 2:
        risk_level = "MEDIUM"
        risk_color = (180, 180, 0)
    else:
        risk_level = "LOW"
        risk_color = (0, 160, 0)

    pdf.set_font("Helvetica", "B", 14)
    pdf.set_text_color(*risk_color)
    pdf.cell(0, 10, f"Overall Risk Level: {risk_level}", new_x="LMARGIN", new_y="NEXT")
    pdf.set_text_color(0, 0, 0)
    pdf.set_font("Helvetica", "", 10)

    if max_slip > 15:
        pdf.cell(0, 6, "  ! Slippage exceeded 15% threshold — liquidation cascade risk",
                 new_x="LMARGIN", new_y="NEXT")
    if ttd < 5:
        pdf.cell(0, 6, f"  ! Time-to-drain is {ttd:.1f}s — attacker can drain pool rapidly",
                 new_x="LMARGIN", new_y="NEXT")
    if liquidated > 0:
        pdf.cell(0, 6, f"  ! {liquidated} on-chain liquidations triggered during simulation",
                 new_x="LMARGIN", new_y="NEXT")

    # ── Disclaimer ────────────────────────────────────────────────────
    pdf.ln(10)
    pdf.set_font("Helvetica", "I", 8)
    pdf.set_text_color(100, 100, 100)
    pdf.multi_cell(0, 4,
        "Disclaimer: This report is generated from simulated DeFi market conditions "
        "and does not constitute financial advice. All metrics are derived from "
        "historical data replay against local Anvil fork environments. "
        "Results may differ under live mainnet conditions.",
    )

    return pdf.output()
