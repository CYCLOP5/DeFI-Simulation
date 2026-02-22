"""
Themed DeFi Simulation PDF Report Generator.

Generates a single-column, full-page styled PDF with numbered sections,
themed color accents, and optional LLM-generated commentary via Groq.

Layout
------
- Cover banner: dark navy header with white title, institution, date
- Executive summary: AI-generated (Groq) or rule-based fallback
- Body: full-page single-column, 10.5 pt body text
- Sections: numbered headings (1. 2. 3. ...) with accent bar
- Tables: full-width, dark header, alternating row stripes
- Footer: page number + thin accent rule

All metric access uses ``dict.get()`` with safe defaults so the report
renders gracefully even when fields are absent.
"""

from __future__ import annotations

import io
import json
import logging
import os
from datetime import datetime
from pathlib import Path
from typing import Any

try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parent / ".env")
except ImportError:
    pass

LOG = logging.getLogger("report_generator")

# ---------------------------------------------------------------------------
# fpdf2
# ---------------------------------------------------------------------------
try:
    from fpdf import FPDF
    _HAS_FPDF = True
except ImportError:
    FPDF = object  # type: ignore[assignment,misc]
    _HAS_FPDF = False
    LOG.warning("fpdf2 not installed -- PDF report generation unavailable")

# ---------------------------------------------------------------------------
# litellm (optional -- for AI commentary)
# ---------------------------------------------------------------------------
try:
    import litellm
    _HAS_LITELLM = True
except ImportError:
    litellm = None  # type: ignore[assignment]
    _HAS_LITELLM = False

LLM_MODEL = "groq/openai/gpt-oss-20b"

# ---------------------------------------------------------------------------
# Font configuration (Noto Sans — full Unicode TTF)
# ---------------------------------------------------------------------------
_FONT_DIR = Path("/usr/share/fonts/noto")
_FONT_FAMILY = "NotoSans"
_FONT_FILES = {
    "":   _FONT_DIR / "NotoSans-Regular.ttf",
    "B":  _FONT_DIR / "NotoSans-Bold.ttf",
    "I":  _FONT_DIR / "NotoSans-Italic.ttf",
    "BI": _FONT_DIR / "NotoSans-BoldItalic.ttf",
}

# ---------------------------------------------------------------------------
# Theme palette
# ---------------------------------------------------------------------------
class Theme:
    """Central color palette for the report."""
    NAVY       = (20, 30, 70)       # primary dark
    NAVY_LIGHT = (35, 50, 100)      # section bar
    ACCENT     = (0, 150, 180)      # teal accent
    ACCENT_DK  = (0, 120, 150)
    WHITE      = (255, 255, 255)
    LIGHT_BG   = (242, 245, 250)    # light blue-grey for alt rows
    BODY       = (30, 30, 30)       # body text
    MUTED      = (110, 115, 130)    # secondary text
    RISK_CRIT  = (200, 30, 30)
    RISK_HIGH  = (220, 140, 0)
    RISK_MED   = (180, 170, 0)
    RISK_LOW   = (0, 155, 80)
    TABLE_HDR  = (20, 30, 70)       # same as NAVY
    RULE       = (180, 190, 210)    # light rule lines


# =========================================================================
# LLM helpers
# =========================================================================

def _llm_comment(prompt: str, max_tokens: int = 200) -> str | None:
    """Call the Groq LLM for a short analytical comment.

    Returns None on any failure so callers fall back to static text.
    """
    if not _HAS_LITELLM:
        return None
    try:
        resp = litellm.completion(
            model=LLM_MODEL,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are a concise DeFi risk analyst writing for an "
                        "institutional audit PDF. Respond in 2-4 sentences. "
                        "No markdown, no bullet points, plain prose only. "
                        "Be specific about numbers when provided."
                    ),
                },
                {"role": "user", "content": prompt},
            ],
            temperature=0.4,
            max_tokens=max_tokens,
        )
        text = resp.choices[0].message.content.strip()
        # Normalize fancy Unicode punctuation for consistent rendering
        text = text.replace("\u2014", "\u2013")   # em-dash → en-dash
        text = text.replace("\u2018", "'").replace("\u2019", "'")
        text = text.replace("\u201c", '"').replace("\u201d", '"')
        text = text.replace("\u2022", "\u2013")    # bullet → en-dash
        text = text.replace("\u2026", "...")
        return text
    except Exception as exc:
        LOG.warning("LLM comment failed: %s", exc)
        return None


def _llm_executive_summary(m: dict[str, Any]) -> str | None:
    """Ask the LLM to write a full executive summary paragraph."""
    snapshot = {
        "total_events": int(m.get("total_events", 0)),
        "max_slippage_pct": round(m.get("max_slippage", 0), 2),
        "mean_slippage_pct": round(m.get("mean_slippage", 0), 3),
        "total_breaches": int(m.get("total_breaches", 0)),
        "total_liquidations": int(m.get("total_liquidated", 0)),
        "time_to_drain_s": round(m.get("time_to_drain", 0), 1),
        "aave_events_ingested": int(m.get("aave_events_ingested", 0)),
        "contagion_cascades": int(m.get("contagion_cascades", 0)),
        "jit_events": int(m.get("jit_events", 0)),
        "mev_share_rebates_eth": round(m.get("mev_share_rebates", 0), 4),
        "bad_debt_eth": round(m.get("bad_debt_total", 0), 4),
        "impermanent_loss_pct": round(m.get("impermanent_loss_pct", 0), 4),
        "circuit_breaker_triggered": m.get("circuit_breaker_triggered", False),
        "fraud_alerts": (m.get("fraud_summary") or {}).get("total_alerts", 0),
        "ai_models_count": len(m.get("ai_models_used", [])),
        "governance_attacks": len(m.get("governance_attack_results", [])),
        "l2_downtime_windows": len(m.get("sequencer_downtime_events", [])),
        "zk_proofs_generated": len(m.get("zk_credit_proofs", [])),
    }
    prompt = (
        "Write a 4-6 sentence executive summary for a DeFi institutional "
        "risk audit report based on these simulation results:\n\n"
        f"{json.dumps(snapshot, indent=2)}\n\n"
        "Cover: what was tested, key findings (slippage, liquidations, "
        "contagion), defense effectiveness (ZK proofs, fraud detection, "
        "circuit breaker), and overall risk posture. Be professional."
    )
    return _llm_comment(prompt, max_tokens=350)


# =========================================================================
# PDF class
# =========================================================================

class ThemedReportPDF(FPDF):
    """Full-page themed PDF with accent colors and numbered sections."""

    PAGE_W = 210
    MARGIN_L = 20
    MARGIN_R = 20
    MARGIN_T = 22
    FOOTER_H = 14

    def __init__(self, title: str, institution: str = "Rust-eze Simulation Lab"):
        super().__init__(orientation="P", unit="mm", format="A4")
        self._title = title
        self._institution = institution
        self._date = datetime.utcnow().strftime("%B %d, %Y")
        self._sec_num = 0
        self._is_cover = True

        self.set_margins(self.MARGIN_L, self.MARGIN_T, self.MARGIN_R)
        self.set_auto_page_break(False)

        # Register Noto Sans TTF (full Unicode support)
        for style, fpath in _FONT_FILES.items():
            if fpath.exists():
                self.add_font(_FONT_FAMILY, style, str(fpath))
            else:
                LOG.warning("Font file missing: %s — falling back to Helvetica", fpath)
        self._font = _FONT_FAMILY if _FONT_FILES[""].exists() else "Helvetica"

    @property
    def usable_w(self) -> float:
        return self.PAGE_W - self.MARGIN_L - self.MARGIN_R

    @property
    def body_bottom(self) -> float:
        return self.h - self.FOOTER_H

    # ----- lifecycle -------------------------------------------------------

    def header(self):
        if self._is_cover:
            return
        # thin accent line at top
        self.set_draw_color(*Theme.ACCENT)
        self.set_line_width(0.6)
        self.line(self.MARGIN_L, self.MARGIN_T - 4,
                  self.PAGE_W - self.MARGIN_R, self.MARGIN_T - 4)
        # running title right-aligned
        self.set_y(self.MARGIN_T - 8)
        self.set_font(self._font, "I", 7)
        self.set_text_color(*Theme.MUTED)
        self.cell(0, 4, self._title, align="R",
                  new_x="LMARGIN", new_y="NEXT")
        self.set_y(self.MARGIN_T)

    def footer(self):
        self.set_y(-self.FOOTER_H + 2)
        self.set_draw_color(*Theme.RULE)
        self.set_line_width(0.3)
        self.line(self.MARGIN_L, self.get_y(),
                  self.PAGE_W - self.MARGIN_R, self.get_y())
        self.ln(2)
        self.set_font(self._font, "", 8)
        self.set_text_color(*Theme.MUTED)
        self.cell(0, 5, f"Page {self.page_no()}/{{nb}}", align="C")

    def _new_page(self):
        self.add_page()
        self._is_cover = False

    def _need_space(self, h: float):
        """Start a new page if not enough vertical room."""
        if self.get_y() + h > self.body_bottom:
            self._new_page()

    # ----- cover -----------------------------------------------------------

    def render_cover(self):
        self.add_page()
        # Dark banner across top third
        banner_h = 70
        self.set_fill_color(*Theme.NAVY)
        self.rect(0, 0, self.PAGE_W, banner_h, "F")

        # Accent strip at bottom of banner
        self.set_fill_color(*Theme.ACCENT)
        self.rect(0, banner_h, self.PAGE_W, 2, "F")

        # Title
        self.set_y(18)
        self.set_font(self._font, "B", 28)
        self.set_text_color(*Theme.WHITE)
        self.multi_cell(0, 12, self._title, align="C",
                        new_x="LMARGIN", new_y="NEXT")
        self.ln(4)

        # Institution
        self.set_font(self._font, "", 13)
        self.set_text_color(180, 200, 230)
        self.cell(0, 7, self._institution, align="C",
                  new_x="LMARGIN", new_y="NEXT")

        # Date
        self.set_font(self._font, "I", 11)
        self.set_text_color(140, 170, 210)
        self.cell(0, 7, self._date, align="C",
                  new_x="LMARGIN", new_y="NEXT")

        # Move below banner
        self.set_y(banner_h + 10)
        self.set_text_color(*Theme.BODY)

    # ----- section headings ------------------------------------------------

    def section(self, title: str):
        """Numbered section with accent bar."""
        self._sec_num += 1
        label = f"{self._sec_num}.  {title}"

        self._need_space(16)
        self.ln(4)

        y = self.get_y()
        # Accent bar
        self.set_fill_color(*Theme.NAVY_LIGHT)
        self.rect(self.MARGIN_L, y, self.usable_w, 8, "F")
        # Thin accent line on left
        self.set_fill_color(*Theme.ACCENT)
        self.rect(self.MARGIN_L, y, 2, 8, "F")

        self.set_y(y + 1)
        self.set_x(self.MARGIN_L + 5)
        self.set_font(self._font, "B", 11)
        self.set_text_color(*Theme.WHITE)
        self.cell(0, 6, label)
        self.set_text_color(*Theme.BODY)
        self.set_y(y + 10)
        self.ln(2)

    def subsection(self, title: str):
        """Light subsection heading."""
        self._need_space(10)
        self.ln(2)
        self.set_font(self._font, "B", 10)
        self.set_text_color(*Theme.ACCENT_DK)
        self.set_x(self.MARGIN_L)
        self.cell(0, 6, title, new_x="LMARGIN", new_y="NEXT")
        self.set_text_color(*Theme.BODY)
        self.ln(1)

    # ----- body helpers ----------------------------------------------------

    def body(self, text: str, bold: bool = False):
        self._need_space(8)
        style = "B" if bold else ""
        self.set_font(self._font, style, 10.5)
        self.set_text_color(*Theme.BODY)
        self.set_x(self.MARGIN_L)
        self.multi_cell(self.usable_w, 5, text, align="J",
                        new_x="LMARGIN", new_y="NEXT")

    def body_small(self, text: str, italic: bool = False):
        self._need_space(6)
        style = "I" if italic else ""
        self.set_font(self._font, style, 9)
        self.set_text_color(*Theme.MUTED)
        self.set_x(self.MARGIN_L)
        self.multi_cell(self.usable_w, 4.5, text, align="J",
                        new_x="LMARGIN", new_y="NEXT")
        self.set_text_color(*Theme.BODY)

    def ai_comment(self, text: str):
        """Render an AI-generated insight in a tinted box."""
        self._need_space(16)
        self.ln(2)
        y = self.get_y()

        # background box
        self.set_fill_color(230, 245, 250)
        lines = self.multi_cell(self.usable_w - 12, 5, text, align="J",
                                dry_run=True, output="LINES")
        box_h = len(lines) * 5 + 6
        self.rect(self.MARGIN_L, y, self.usable_w, box_h, "F")

        # left accent bar
        self.set_fill_color(*Theme.ACCENT)
        self.rect(self.MARGIN_L, y, 2.5, box_h, "F")

        # AI label
        self.set_y(y + 1)
        self.set_x(self.MARGIN_L + 6)
        self.set_font(self._font, "BI", 7)
        self.set_text_color(*Theme.ACCENT_DK)
        self.cell(0, 3, "AI INSIGHT", new_x="LMARGIN", new_y="NEXT")

        # text
        self.set_x(self.MARGIN_L + 6)
        self.set_font(self._font, "", 9)
        self.set_text_color(*Theme.BODY)
        self.multi_cell(self.usable_w - 12, 5, text, align="J",
                        new_x="LMARGIN", new_y="NEXT")
        self.ln(2)

    def kv(self, key: str, value: str, bold_val: bool = False):
        self._need_space(6)
        self.set_font(self._font, "B", 9.5)
        self.set_text_color(*Theme.BODY)
        kw = min(self.get_string_width(key + "  ") + 2, self.usable_w * 0.45)
        self.set_x(self.MARGIN_L)
        self.cell(kw, 5.5, key)
        style = "B" if bold_val else ""
        self.set_font(self._font, style, 9.5)
        self.cell(self.usable_w - kw, 5.5, value,
                  new_x="LMARGIN", new_y="NEXT")

    def bullet(self, text: str):
        self._need_space(6)
        self.set_font(self._font, "", 9.5)
        self.set_text_color(*Theme.BODY)
        self.set_x(self.MARGIN_L + 5)
        self.cell(4, 5, "-")
        self.multi_cell(self.usable_w - 9, 5, text, align="L",
                        new_x="LMARGIN", new_y="NEXT")

    def spacer(self, h: float = 3):
        self.ln(h)

    # ----- table -----------------------------------------------------------

    def table(self, headers: list[str], rows: list[list[str]],
              widths: list[float] | None = None,
              header_bg: tuple[int, int, int] = Theme.TABLE_HDR):
        """Full-width table with themed header and alternating rows."""
        n = len(headers)
        if widths is None:
            widths = [self.usable_w / n] * n
        else:
            # scale to fit
            total = sum(widths)
            if abs(total - self.usable_w) > 1:
                s = self.usable_w / total
                widths = [w * s for w in widths]

        row_h = 6
        needed = row_h * (1 + len(rows)) + 6
        self._need_space(min(needed, 60))  # at least try to fit header + some rows

        self.ln(2)
        x0 = self.MARGIN_L

        # header
        self.set_font(self._font, "B", 8.5)
        self.set_fill_color(*header_bg)
        self.set_text_color(*Theme.WHITE)
        self.set_x(x0)
        for i, hdr in enumerate(headers):
            self.cell(widths[i], row_h, hdr, border=0, fill=True, align="C")
        self.ln()

        # rows
        self.set_font(self._font, "", 8.5)
        self.set_text_color(*Theme.BODY)
        for r_idx, row in enumerate(rows):
            if self.get_y() + row_h > self.body_bottom:
                self._new_page()
                # re-print header on new page
                self.set_font(self._font, "B", 8.5)
                self.set_fill_color(*header_bg)
                self.set_text_color(*Theme.WHITE)
                self.set_x(x0)
                for i, hdr in enumerate(headers):
                    self.cell(widths[i], row_h, hdr, border=0, fill=True, align="C")
                self.ln()
                self.set_font(self._font, "", 8.5)
                self.set_text_color(*Theme.BODY)

            self.set_x(x0)
            if r_idx % 2 == 0:
                self.set_fill_color(*Theme.LIGHT_BG)
                fill = True
            else:
                fill = False
            for i, val in enumerate(row):
                self.cell(widths[i], row_h, str(val)[:55], border=0,
                          fill=fill, align="C")
            self.ln()

        # bottom rule
        self.set_draw_color(*Theme.RULE)
        self.set_line_width(0.3)
        self.line(x0, self.get_y(), x0 + self.usable_w, self.get_y())
        self.ln(3)

    # ----- risk badge ------------------------------------------------------

    def risk_badge(self, level: str, color: tuple[int, int, int]):
        """Big color-coded risk level display."""
        self._need_space(18)
        self.ln(3)
        y = self.get_y()

        # background strip
        self.set_fill_color(*color)
        self.rect(self.MARGIN_L, y, self.usable_w, 12, "F")

        self.set_y(y + 2)
        self.set_x(self.MARGIN_L)
        self.set_font(self._font, "B", 14)
        self.set_text_color(*Theme.WHITE)
        self.cell(self.usable_w, 8, f"OVERALL RISK LEVEL:   {level}",
                  align="C")
        self.set_text_color(*Theme.BODY)
        self.set_y(y + 15)


# =========================================================================
# Static abstract fallback (no LLM)
# =========================================================================

def _static_summary(m: dict[str, Any]) -> str:
    total_events = int(m.get("total_events", 0))
    aave = int(m.get("aave_events_ingested", 0))
    max_slip = m.get("max_slippage", 0.0)
    liq = int(m.get("total_liquidated", 0))
    cascades = int(m.get("contagion_cascades", 0))
    seq_events = m.get("sequencer_downtime_events", [])
    seq_liq = sum(int(e.get("cascade_liquidations", 0)) for e in seq_events)
    gov = len(m.get("governance_attack_results", []))

    parts = [
        f"This report presents the results of a DeFi risk simulation "
        f"processing {total_events:,} on-chain swap events"
        + (f" augmented with {aave:,} historical Aave lending records"
           if aave else "")
        + " against a local Anvil fork environment.",

        f"The adversarial stress test achieved a peak slippage of "
        f"{max_slip:.2f}%, triggering {liq} on-chain liquidation(s)"
        + (f" with {cascades} contagion cascades propagated via the "
           f"graph attention network" if cascades else "")
        + ".",
    ]
    extras = []
    if seq_liq:
        extras.append(f"L2 downtime projections indicate {seq_liq} "
                      f"additional cascade liquidations")
    if gov:
        extras.append(f"{gov} governance attack vector(s) were modeled")
    if not extras:
        extras.append("Defense mechanisms including ZK-SBT proofs and AI "
                      "fraud detection were evaluated")
    parts.append("; ".join(extras) + ".")
    return " ".join(parts)


# =========================================================================
# Section renderers
# =========================================================================

def _sec_executive_summary(pdf: ThemedReportPDF, m: dict[str, Any]):
    pdf.section("Executive Summary")

    # Try LLM first, fall back to static
    llm_text = _llm_executive_summary(m)
    if llm_text:
        pdf.body(llm_text)
        pdf.body_small("(Generated by AI analyst)", italic=True)
    else:
        pdf.body(_static_summary(m))
    pdf.spacer(3)


def _sec_introduction(pdf: ThemedReportPDF, m: dict[str, Any]):
    pdf.section("Introduction")

    ai_count = len(m.get("ai_models_used", []))
    l1 = m.get("layer1_seconds", 0)
    l2 = m.get("layer2_seconds", 0)

    pdf.body(
        "This institutional risk audit evaluates the resilience of "
        "decentralized finance protocols under adversarial conditions. "
        "The simulation replays historical on-chain data against a "
        "local Anvil fork, executing flash-loan exploits, oracle "
        "manipulation, and multi-agent MEV strategies in a controlled "
        "environment."
    )
    pdf.spacer(2)
    pdf.body(
        f"The full pipeline completed in {l1 + l2:.2f} seconds "
        f"(Layer 1: {l1:.2f}s, Layer 2: {l2:.2f}s), deploying "
        f"{ai_count} AI/ML model(s) for anomaly detection, contagion "
        f"forecasting, and fraud identification."
    )

    # AI comment
    comment = _llm_comment(
        f"A DeFi simulation processed {int(m.get('total_events', 0)):,} "
        f"events in {l1+l2:.2f}s with {ai_count} AI models. "
        f"Briefly explain why adversarial simulation matters for institutional "
        f"DeFi risk management."
    )
    if comment:
        pdf.ai_comment(comment)
    pdf.spacer(3)


def _sec_data_ingestion(pdf: ThemedReportPDF, m: dict[str, Any]):
    pdf.section("Data Ingestion & Training")

    aave_total = int(m.get("aave_events_ingested", 0))
    breakdown = m.get("aave_event_breakdown", {})

    pdf.subsection("Historical Aave Data")
    if aave_total > 0:
        pdf.body(
            f"A total of {aave_total:,} Aave V3 lending events were "
            f"ingested to train the credit scoring engine and seed the "
            f"anomaly detection pipeline."
        )
        pdf.spacer(2)
        if breakdown:
            rows = []
            for evt in ["supplies", "borrows", "repays",
                        "liquidations", "flash_loans"]:
                count = breakdown.get(evt, 0)
                pct = (count / aave_total * 100) if aave_total else 0
                rows.append([evt.replace("_", " ").title(),
                             f"{count:,}", f"{pct:.1f}%"])
            rows.append(["Total", f"{aave_total:,}", "100.0%"])
            pdf.table(["Event Type", "Count", "Share"],
                      rows, widths=[60, 50, 60])
    else:
        pdf.body("No historical Aave data was available for this run.")
    pdf.spacer(2)

    # ML models
    pdf.subsection("AI & ML Models Deployed")
    ai_models = m.get("ai_models_used", [])
    if ai_models:
        for model_name in ai_models:
            pdf.bullet(model_name)
    else:
        pdf.body("No AI models were activated.")
    pdf.spacer(2)

    # IsolationForest
    ml = m.get("ml_anomaly_summary", {})
    if ml and ml.get("fitted"):
        pdf.subsection("IsolationForest Anomaly Pipeline")
        pdf.kv("Events Scored:", f"{ml.get('events_scored', 0):,}")
        pdf.kv("Anomalies Detected:", f"{ml.get('anomalies_detected', 0):,}",
               bold_val=True)
        pdf.kv("Mean Anomaly Score:", f"{ml.get('mean_score', 0):.4f}")
        pdf.kv("Min Anomaly Score:", f"{ml.get('min_score', 0):.4f}")

        # AI comment on anomalies
        comment = _llm_comment(
            f"An IsolationForest scored {ml.get('events_scored', 0)} events "
            f"and detected {ml.get('anomalies_detected', 0)} anomalies with "
            f"mean score {ml.get('mean_score', 0):.4f}. "
            f"Give a brief risk interpretation of these anomaly stats."
        )
        if comment:
            pdf.ai_comment(comment)
    pdf.spacer(3)


def _sec_methodology(pdf: ThemedReportPDF, m: dict[str, Any]):
    pdf.section("Simulation Methodology")

    l1 = m.get("layer1_seconds", 0)
    l2 = m.get("layer2_seconds", 0)
    total_events = int(m.get("total_events", 0))

    pdf.table(
        ["Metric", "Value"],
        [
            ["Total Events Processed", f"{total_events:,}"],
            ["Layer 1 (Wind Tunnel) Time", f"{l1:.2f}s"],
            ["Layer 2 (Crash Test) Time", f"{l2:.2f}s"],
            ["Total Pipeline Time", f"{l1 + l2:.2f}s"],
        ],
        widths=[90, 80],
    )

    pdf.body(
        "The simulation pipeline runs three stages: (1) wind-tunnel replay "
        "of historical swap data through a Rust-compiled AMM with multi-tick "
        "crossing, (2) crash-test execution of slippage breaches on a forked "
        "Anvil blockchain with flash-loan exploits and compound interest "
        "accrual, and (3) post-hoc scoring via fraud detection, credit "
        "scoring, anomaly detection, and contagion propagation."
    )
    pdf.spacer(2)

    # LLM agent rounds
    agent_rounds = m.get("llm_agent_rounds") or []
    if agent_rounds:
        pdf.subsection("LLM Institutional Agent Rounds")
        pdf.kv("Total LLM Rounds:", str(len(agent_rounds)))
        pdf.spacer(1)
        rows = []
        for r in agent_rounds[:8]:
            rows.append([
                str(r.get("round", "?")),
                r.get("agent", "?")[:25],
                r.get("action", "?"),
                f"{r.get('order_amount', 0):,.0f}",
            ])
        if rows:
            pdf.table(["Round", "Agent", "Action", "Amount"], rows,
                      widths=[25, 55, 40, 50])
    pdf.spacer(3)


def _sec_results_l1(pdf: ThemedReportPDF, m: dict[str, Any]):
    pdf.section("Empirical Results -- Layer 1")

    # Main metrics table
    pdf.subsection("Slippage & Liquidations")
    pdf.table(
        ["Metric", "Value"],
        [
            ["Max Slippage", f"{m.get('max_slippage', 0):.2f}%"],
            ["Mean Slippage", f"{m.get('mean_slippage', 0):.3f}%"],
            ["Slippage Breaches (>15%)", f"{int(m.get('total_breaches', 0)):,}"],
            ["On-Chain Liquidations", f"{int(m.get('total_liquidated', 0)):,}"],
            ["Median Time-to-Drain", f"{m.get('time_to_drain', 0):.1f}s"],
            ["Total Gas Used", f"{int(m.get('total_gas', 0)):,}"],
        ],
        widths=[90, 80],
    )

    # AI interpretation
    max_s = m.get("max_slippage", 0)
    liq = int(m.get("total_liquidated", 0))
    comment = _llm_comment(
        f"A DeFi stress test found max slippage {max_s:.2f}%, "
        f"{int(m.get('total_breaches', 0))} breaches above 15%, "
        f"and {liq} on-chain liquidations with median time-to-drain "
        f"of {m.get('time_to_drain', 0):.1f}s and {int(m.get('total_gas', 0)):,} "
        f"gas consumed. Interpret the severity and implications."
    )
    if comment:
        pdf.ai_comment(comment)

    # IL & Contagion
    pdf.subsection("Impermanent Loss & Contagion")
    il_pct = m.get("impermanent_loss_pct", 0)
    il_sign = m.get("impermanent_loss_sign", "loss")
    pdf.kv("Impermanent Loss:", f"{il_pct:.4f}% ({il_sign})")
    pdf.kv("Contagion Cascades (GNN):",
           f"{int(m.get('contagion_cascades', 0)):,}")
    pdf.spacer(2)

    # MEV & JIT
    pdf.subsection("MEV & JIT Liquidity")
    pdf.table(
        ["Metric", "Value"],
        [
            ["JIT Liquidity Events", f"{int(m.get('jit_events', 0)):,}"],
            ["JIT Fees Extracted", f"{m.get('jit_fees_total', 0):.4f} ETH"],
            ["MEV-Share Rebates", f"{m.get('mev_share_rebates', 0):.4f} ETH"],
        ],
        widths=[90, 80],
    )

    # Bad Debt
    pdf.subsection("Bad Debt / Socialized Loss")
    pdf.kv("Bad Debt Total:", f"{m.get('bad_debt_total', 0):.4f} ETH")
    pdf.kv("Bad Debt Events:", f"{int(m.get('bad_debt_events', 0)):,}")
    pdf.spacer(3)


def _sec_results_l2(pdf: ThemedReportPDF, m: dict[str, Any]):
    pdf.section("Empirical Results -- Layer 2")

    seq_events = m.get("sequencer_downtime_events", [])
    pdf.subsection("L2 Sequencer Downtime Projections")

    if seq_events:
        for i, evt in enumerate(seq_events, 1):
            pdf.body(f"Downtime Window {i}", bold=True)
            pdf.table(
                ["Parameter", "Value"],
                [
                    ["Trigger Breach", str(evt.get("trigger_breach", "N/A"))[:40]],
                    ["Downtime Duration", f"{evt.get('downtime_seconds', 0):,}s"],
                    ["Stale Oracle Price", f"${evt.get('stale_oracle_price', 0):,.0f}"],
                    ["Queued Transactions", f"{int(evt.get('queued_transactions', 0)):,}"],
                    ["Cascade Liquidations", f"{int(evt.get('cascade_liquidations', 0)):,}"],
                    ["Estimated Bad Debt", f"{evt.get('estimated_bad_debt', 0):,.2f} ETH"],
                    ["Severity", str(evt.get('severity', 'N/A')).upper()],
                ],
                widths=[80, 90],
            )
        # AI interpretation of L2 events
        total_cascade = sum(int(e.get("cascade_liquidations", 0)) for e in seq_events)
        total_queued = sum(int(e.get("queued_transactions", 0)) for e in seq_events)
        comment = _llm_comment(
            f"An L2 sequencer downtime simulation across {len(seq_events)} "
            f"windows resulted in {total_queued} queued transactions and "
            f"{total_cascade} cascade liquidations. Briefly assess the "
            f"systemic risk implications for L2 DeFi protocols."
        )
        if comment:
            pdf.ai_comment(comment)
    else:
        pdf.body(
            "No L2 sequencer downtime scenarios were triggered during "
            "this simulation run."
        )
    pdf.spacer(3)


def _sec_attack_metrics(pdf: ThemedReportPDF, m: dict[str, Any]):
    pdf.section("Live Attack Metrics")

    llm_results = m.get("llm_attacker_results") or []

    pdf.subsection("Agentic LLM Attacker")
    if llm_results:
        errored = [r for r in llm_results if "error" in r]
        valid = [r for r in llm_results if "error" not in r]
        if errored:
            pdf.body_small(
                f"({len(errored)} round(s) encountered errors)", italic=True
            )
        if valid:
            rows = []
            for r in valid[:12]:
                rows.append([
                    str(r.get("round", "?")),
                    f"{r.get('slippage_pct', 0):.2f}%",
                    f"{r.get('max_slippage', 0):.2f}%",
                    f"{r.get('loan_amount', 0):,.0f}",
                    f"{int(r.get('gas_used', 0)):,}",
                    str(r.get("liquidated", 0)),
                ])
            pdf.table(
                ["Round", "Slippage", "Max Slip", "Loan Amount", "Gas", "Liq"],
                rows,
                widths=[22, 28, 28, 38, 30, 24],
            )

        # AI commentary on attacker performance
        if valid:
            best = max(valid, key=lambda r: r.get("slippage_pct", 0))
            comment = _llm_comment(
                f"An LLM-driven attacker ran {len(valid)} rounds. "
                f"Best round achieved {best.get('slippage_pct', 0):.2f}% slippage "
                f"with a {best.get('loan_amount', 0):,.0f} flash loan. "
                f"Briefly assess how effective this adversarial AI was."
            )
            if comment:
                pdf.ai_comment(comment)
    else:
        pdf.body("LLM attacker was not enabled for this run.")
    pdf.spacer(2)

    # Circuit breaker
    pdf.subsection("Circuit Breaker Status")
    cb = m.get("circuit_breaker_triggered", False)
    if cb:
        pdf.kv("Status:", "TRIGGERED", bold_val=True)
        pdf.kv("Trigger Step:", f"{m.get('circuit_breaker_step', 'N/A')}")
    else:
        pdf.kv("Status:", "Not triggered")
    pdf.spacer(3)


def _sec_governance(pdf: ThemedReportPDF, m: dict[str, Any]):
    pdf.section("Governance Attack Simulation")

    gov = m.get("governance_attack_results", [])
    if gov:
        for i, atk in enumerate(gov, 1):
            atype = atk.get("attack_type", "unknown").replace("_", " ").title()
            pdf.subsection(f"Vector {i}: {atype}")

            desc = atk.get("description", "")
            if desc:
                pdf.body(desc)
            pdf.spacer(1)

            rows = [
                ["Outcome", atk.get("proposal_outcome", "N/A")],
                ["Severity", str(atk.get("severity", "N/A")).upper()],
                ["Malicious Action", str(atk.get("malicious_action", "N/A"))[:50]],
                ["Impact", str(atk.get("impact_assessment", "N/A"))[:50]],
            ]
            if "tokens_borrowed" in atk:
                rows.append(["Tokens Borrowed", f"{atk['tokens_borrowed']:,.0f}"])
                rows.append(["Attack Cost", f"{atk.get('attack_cost_eth', 0):.4f} ETH"])
            if "voting_period_s" in atk:
                rows.append(["Voting Period", f"{atk['voting_period_s']}s"])
                rows.append(["Voter Turnout", f"{atk.get('voter_turnout_pct', 0):.1f}%"])
            pdf.table(["Parameter", "Value"], rows, widths=[70, 100])

            mitigations = atk.get("mitigation_missing", [])
            if mitigations:
                pdf.body("Missing mitigations:", bold=True)
                for mit in mitigations:
                    pdf.bullet(mit)
            pdf.spacer(2)

        # AI governance comment
        comment = _llm_comment(
            f"{len(gov)} governance attack vectors were tested: "
            + ", ".join(a.get("attack_type", "?") for a in gov[:3])
            + ". Briefly explain why these governance vulnerabilities "
            "are dangerous for DeFi DAOs."
        )
        if comment:
            pdf.ai_comment(comment)
    else:
        pdf.body(
            "No governance attack vectors were modeled during this "
            "simulation (requires >= 3 slippage breaches)."
        )
    pdf.spacer(3)


def _sec_defense(pdf: ThemedReportPDF, m: dict[str, Any]):
    pdf.section("Defense Mechanisms")

    # -- ZK-SBT --
    pdf.subsection("Zero-Knowledge SBT Proofs")
    zk_proofs = m.get("zk_credit_proofs", [])
    sbt_enabled = m.get("zk_sbt_enabled", False)
    pdf.kv("ZK-SBT Layer:", "Enabled" if sbt_enabled else "Disabled")
    if zk_proofs:
        verified = sum(1 for p in zk_proofs if p.get("verified", False))
        pdf.kv("Proofs Generated:", str(len(zk_proofs)))
        pdf.kv("Successfully Verified:", str(verified), bold_val=True)
        rate = verified / len(zk_proofs) * 100 if zk_proofs else 0
        pdf.kv("Verification Rate:", f"{rate:.1f}%")
        pdf.spacer(1)

        rows = []
        for p in zk_proofs[:10]:
            addr = str(p.get("address", "?"))
            if len(addr) > 14:
                addr = addr[:6] + ".." + addr[-4:]
            rows.append([
                addr,
                p.get("tier", "?"),
                "Yes" if p.get("verified") else "No",
                str(p.get("commitment", ""))[:16],
            ])
        if rows:
            pdf.table(
                ["Address", "Tier", "Verified", "Commitment"],
                rows, widths=[45, 30, 30, 65],
            )
    else:
        pdf.body("No ZK proofs were generated.")
    pdf.spacer(2)

    # -- Fraud Detection --
    pdf.subsection("Fraud Detection AI")
    fraud = m.get("fraud_summary", {})
    if fraud:
        pdf.table(
            ["Severity", "Count"],
            [
                ["Critical", str(fraud.get("critical_count", 0))],
                ["High", str(fraud.get("high_count", 0))],
                ["Medium", str(fraud.get("medium_count", 0))],
                ["Low", str(fraud.get("low_count", 0))],
                ["Total", str(fraud.get("total_alerts", 0))],
            ],
            widths=[85, 85],
        )

        by_type = fraud.get("alerts_by_type", {})
        if by_type:
            rows = [[k.replace("_", " ").title(), str(v)]
                    for k, v in sorted(by_type.items(), key=lambda x: -x[1])]
            pdf.table(["Alert Type", "Count"], rows, widths=[100, 70])

        alerts = fraud.get("alerts", [])
        if alerts:
            rows = []
            for a in alerts[:15]:
                rows.append([
                    a.get("alert_type", "")[:22],
                    a.get("severity", ""),
                    f"{a.get('confidence', 0):.2f}",
                    a.get("description", "")[:45],
                ])
            pdf.table(
                ["Type", "Severity", "Confidence", "Description"],
                rows, widths=[40, 25, 25, 80],
            )

        # AI fraud comment
        total_alerts = fraud.get("total_alerts", 0)
        crit = fraud.get("critical_count", 0)
        comment = _llm_comment(
            f"Fraud detection raised {total_alerts} alerts ({crit} critical). "
            f"Alert types: {dict(sorted(by_type.items(), key=lambda x: -x[1]))}. "
            f"Briefly assess the threat landscape indicated by these fraud patterns."
        )
        if comment:
            pdf.ai_comment(comment)
    else:
        pdf.body("Fraud detection module did not generate alerts.")
    pdf.spacer(2)

    # -- Credit Scores --
    pdf.subsection("Credit Score Distribution")
    credit = m.get("credit_scores", {})
    if credit:
        tiers = credit.get("tiers", {})
        if tiers:
            tier_desc = {
                "AAA": "Excellent", "AA": "Very Good", "A": "Good",
                "BBB": "Adequate", "BB": "Below Avg", "B": "Poor",
                "C": "Very Poor",
            }
            rows = []
            for tier in ["AAA", "AA", "A", "BBB", "BB", "B", "C"]:
                count = tiers.get(tier, 0)
                if count > 0:
                    rows.append([tier, tier_desc.get(tier, ""), str(count)])
            if rows:
                pdf.table(["Tier", "Rating", "Count"], rows,
                          widths=[40, 70, 60])
        pdf.kv("Total Participants:", f"{credit.get('total_participants', 0):,}")
        pdf.kv("Average Score:", f"{credit.get('avg_score', 0):.0f}")
    else:
        pdf.body("Credit scoring was not activated.")
    pdf.spacer(2)

    # -- Interest Snapshots --
    pdf.subsection("Interest Rate Snapshots")
    snapshots = m.get("interest_snapshots", [])
    if snapshots:
        rows = []
        for i, snap in enumerate(snapshots[:15]):
            util = float(snap.get("utilization_rate",
                                  snap.get("utilization", 0)))
            rate = float(snap.get("interest_rate",
                                  snap.get("rate", 0)))
            proto = snap.get("protocol", snap.get("asset", f"Step {i+1}"))
            rows.append([
                str(i + 1),
                f"{util * 100:.1f}%",
                f"{rate * 100:.2f}%",
                str(proto)[:20],
            ])
        pdf.table(["#", "Utilization", "Interest Rate", "Protocol"],
                  rows, widths=[20, 50, 50, 50])
    else:
        pdf.body("No interest rate snapshots recorded.")
    pdf.spacer(3)


def _sec_risk_assessment(pdf: ThemedReportPDF, m: dict[str, Any]):
    pdf.section("Risk Assessment")

    max_slip = m.get("max_slippage", 0)
    ttd = m.get("time_to_drain", 0)
    liquidated = int(m.get("total_liquidated", 0))
    seq_events = m.get("sequencer_downtime_events", [])
    seq_liq = sum(int(e.get("cascade_liquidations", 0)) for e in seq_events)

    if max_slip > 15 or liquidated > 0 or seq_liq > 20:
        level, color = "CRITICAL", Theme.RISK_CRIT
    elif max_slip > 5 or ttd < 5:
        level, color = "HIGH", Theme.RISK_HIGH
    elif max_slip > 2:
        level, color = "MEDIUM", Theme.RISK_MED
    else:
        level, color = "LOW", Theme.RISK_LOW

    pdf.risk_badge(level, color)
    pdf.spacer(3)

    # Warning bullets
    if max_slip > 15:
        pdf.bullet(f"Slippage exceeded 15% threshold ({max_slip:.2f}%) "
                   f"-- liquidation cascade risk.")
    if 0 < ttd < 5:
        pdf.bullet(f"Time-to-drain is {ttd:.1f}s -- attacker can "
                   f"drain the pool rapidly.")
    if liquidated > 0:
        pdf.bullet(f"{liquidated} on-chain liquidation(s) triggered "
                   f"during the simulation.")
    if seq_liq > 0:
        pdf.bullet(f"L2 sequencer downtime projected {seq_liq} "
                   f"additional cascade liquidations.")
    gov = m.get("governance_attack_results", [])
    critical_gov = [g for g in gov if g.get("severity") == "critical"]
    if critical_gov:
        pdf.bullet(f"{len(critical_gov)} critical governance attack "
                   f"vector(s) succeeded.")
    bad_debt = m.get("bad_debt_total", 0)
    if bad_debt > 0:
        pdf.bullet(f"Socialized bad debt of {bad_debt:.4f} ETH across "
                   f"{int(m.get('bad_debt_events', 0))} events.")
    if not any([max_slip > 2, liquidated, seq_liq, critical_gov, bad_debt]):
        pdf.body("No significant risk indicators were triggered.")
    pdf.spacer(2)

    # AI risk narrative
    comment = _llm_comment(
        f"Risk assessment: level={level}, max_slippage={max_slip:.2f}%, "
        f"liquidations={liquidated}, cascade_liq={seq_liq}, "
        f"time_to_drain={ttd:.1f}s, bad_debt={bad_debt:.4f} ETH, "
        f"governance_attacks={len(gov)}. "
        f"Write a brief institutional risk narrative summarizing the "
        f"overall threat posture and top recommended mitigations."
    )
    if comment:
        pdf.ai_comment(comment)
    pdf.spacer(3)


def _sec_conclusion(pdf: ThemedReportPDF, m: dict[str, Any]):
    pdf.section("Conclusion")

    total_liq = int(m.get("total_liquidated", 0))
    seq_events = m.get("sequencer_downtime_events", [])
    seq_liq = sum(int(e.get("cascade_liquidations", 0)) for e in seq_events)
    max_slip = m.get("max_slippage", 0)
    ai_count = len(m.get("ai_models_used", []))
    fraud_total = (m.get("fraud_summary") or {}).get("total_alerts", 0)

    # Try LLM for conclusion
    comment = _llm_comment(
        f"Write a concluding paragraph for a DeFi risk audit. Key findings: "
        f"{total_liq} liquidations, {seq_liq} L2 cascade liquidations, "
        f"max slippage {max_slip:.2f}%, {ai_count} AI models, "
        f"{fraud_total} fraud alerts. "
        f"Emphasize the importance of circuit breakers, time-locked "
        f"governance, and continuous monitoring. Be professional and concise.",
        max_tokens=250,
    )
    if comment:
        pdf.body(comment)
    else:
        pdf.body(
            f"The simulation identified {total_liq} direct on-chain "
            f"liquidation(s) and projected {seq_liq} additional cascade "
            f"liquidations under L2 sequencer downtime conditions. Maximum "
            f"slippage reached {max_slip:.2f}%. "
            f"{ai_count} AI/ML model(s) generated {fraud_total} fraud alert(s) "
            f"during the run. These results underscore the importance of "
            f"robust circuit breakers, time-locked governance, and continuous "
            f"on-chain monitoring to mitigate systemic DeFi risk."
        )
    pdf.spacer(4)

    # Disclaimer
    pdf.body_small(
        "Disclaimer: This report is generated from simulated DeFi market "
        "conditions and does not constitute financial advice. All metrics "
        "are derived from historical data replay against local Anvil fork "
        "environments. Results may differ under live mainnet conditions.",
        italic=True,
    )

    # Powered by line
    pdf.spacer(3)
    pdf.body_small(
        f"Generated by Rust-eze Simulation Lab on {datetime.utcnow().strftime('%B %d, %Y at %H:%M UTC')}. "
        + ("AI commentary powered by Groq LLM." if _HAS_LITELLM else ""),
        italic=True,
    )


# =========================================================================
# Public API
# =========================================================================

def generate_audit_pdf(metrics: dict[str, Any]) -> bytes:
    """Generate a themed PDF audit report from simulation metrics.

    Parameters
    ----------
    metrics : dict
        The full metrics dictionary produced by ``run_simulation()``.

    Returns
    -------
    bytes
        Raw PDF file content suitable for HTTP streaming.
    """
    if not _HAS_FPDF:
        raise RuntimeError("fpdf2 is not installed.  Run: pip install fpdf2")

    m = metrics or {}

    pdf = ThemedReportPDF(
        title="DeFi Institutional Risk Audit",
        institution="Rust-eze Simulation Lab",
    )
    pdf.alias_nb_pages()

    # Cover page
    pdf.render_cover()

    # Sections (full-page, numbered 1-10)
    _sec_executive_summary(pdf, m)
    _sec_introduction(pdf, m)
    _sec_data_ingestion(pdf, m)
    _sec_methodology(pdf, m)
    _sec_results_l1(pdf, m)
    _sec_results_l2(pdf, m)
    _sec_attack_metrics(pdf, m)
    _sec_governance(pdf, m)
    _sec_defense(pdf, m)
    _sec_risk_assessment(pdf, m)
    _sec_conclusion(pdf, m)

    pdf_bytes = pdf.output()

    # Also write a debug Markdown file alongside the PDF
    try:
        md = generate_audit_markdown(m)
        md_path = Path(__file__).resolve().parent / "report_debug.md"
        md_path.write_text(md, encoding="utf-8")
        LOG.info("debug markdown written to %s", md_path)
    except Exception as exc:
        LOG.warning("markdown debug export failed: %s", exc)

    return pdf_bytes


# =========================================================================
# Markdown Report Generator (debug mirror)
# =========================================================================

def _md_table(headers: list[str], rows: list[list[str]]) -> str:
    """Build a GitHub-flavoured Markdown table."""
    if not rows:
        return ""
    lines = ["| " + " | ".join(headers) + " |"]
    lines.append("| " + " | ".join("---" for _ in headers) + " |")
    for row in rows:
        lines.append("| " + " | ".join(str(v) for v in row) + " |")
    return "\n".join(lines)


def generate_audit_markdown(metrics: dict[str, Any]) -> str:
    """Generate a Markdown version of the audit report for debugging.

    Mirrors every section of the PDF so you can inspect the content
    without opening a PDF viewer.
    """
    m = metrics or {}
    now = datetime.utcnow().strftime("%B %d, %Y at %H:%M UTC")
    sec = 0

    def heading(title: str) -> str:
        nonlocal sec
        sec += 1
        return f"\n---\n\n## {sec}. {title}\n"

    lines: list[str] = []

    # ── Cover ──────────────────────────────────────────────────────────
    lines.append("# DeFi Institutional Risk Audit")
    lines.append("")
    lines.append("**Rust-eze Simulation Lab**")
    lines.append(f"*Generated: {now}*")
    lines.append("")

    # ── 1. Executive Summary ──────────────────────────────────────────
    lines.append(heading("Executive Summary"))
    lines.append(_static_summary(m))
    lines.append("")

    # ── 2. Introduction ───────────────────────────────────────────────
    lines.append(heading("Introduction"))
    ai_count = len(m.get("ai_models_used", []))
    l1 = m.get("layer1_seconds", 0)
    l2 = m.get("layer2_seconds", 0)
    lines.append(
        "This institutional risk audit evaluates the resilience of "
        "decentralized finance protocols under adversarial conditions. "
        "The simulation replays historical on-chain data against a "
        "local Anvil fork, executing flash-loan exploits, oracle "
        "manipulation, and multi-agent MEV strategies."
    )
    lines.append("")
    lines.append(
        f"Pipeline completed in **{l1 + l2:.2f}s** "
        f"(Layer 1: {l1:.2f}s, Layer 2: {l2:.2f}s), "
        f"deploying **{ai_count}** AI/ML model(s)."
    )
    lines.append("")

    # ── 3. Data Ingestion & Training ──────────────────────────────────
    lines.append(heading("Data Ingestion & Training"))
    aave_total = int(m.get("aave_events_ingested", 0))
    breakdown = m.get("aave_event_breakdown", {})

    lines.append("### Historical Aave Data")
    if aave_total > 0:
        lines.append(f"Total Aave events ingested: **{aave_total:,}**")
        lines.append("")
        if breakdown:
            rows = []
            for evt in ["supplies", "borrows", "repays",
                        "liquidations", "flash_loans"]:
                count = breakdown.get(evt, 0)
                pct = (count / aave_total * 100) if aave_total else 0
                rows.append([evt.replace("_", " ").title(),
                             f"{count:,}", f"{pct:.1f}%"])
            rows.append(["**Total**", f"**{aave_total:,}**", "**100.0%**"])
            lines.append(_md_table(["Event Type", "Count", "Share"], rows))
    else:
        lines.append("No historical Aave data was available for this run.")
    lines.append("")

    lines.append("### AI & ML Models Deployed")
    ai_models = m.get("ai_models_used", [])
    if ai_models:
        for model_name in ai_models:
            lines.append(f"- {model_name}")
    else:
        lines.append("No AI models were activated.")
    lines.append("")

    ml = m.get("ml_anomaly_summary", {})
    if ml and ml.get("fitted"):
        lines.append("### IsolationForest Anomaly Pipeline")
        lines.append(f"- Events Scored: {ml.get('events_scored', 0):,}")
        lines.append(f"- Anomalies Detected: **{ml.get('anomalies_detected', 0):,}**")
        lines.append(f"- Mean Anomaly Score: {ml.get('mean_score', 0):.4f}")
        lines.append(f"- Min Anomaly Score: {ml.get('min_score', 0):.4f}")
    lines.append("")

    # ── 4. Simulation Methodology ─────────────────────────────────────
    lines.append(heading("Simulation Methodology"))
    total_events = int(m.get("total_events", 0))
    lines.append(_md_table(
        ["Metric", "Value"],
        [
            ["Total Events Processed", f"{total_events:,}"],
            ["Layer 1 (Wind Tunnel) Time", f"{l1:.2f}s"],
            ["Layer 2 (Crash Test) Time", f"{l2:.2f}s"],
            ["Total Pipeline Time", f"{l1 + l2:.2f}s"],
        ],
    ))
    lines.append("")

    agent_rounds = m.get("llm_agent_rounds") or []
    if agent_rounds:
        lines.append("### LLM Institutional Agent Rounds")
        lines.append(f"Total rounds: {len(agent_rounds)}")
        lines.append("")
        rows = []
        for r in agent_rounds[:8]:
            rows.append([
                str(r.get("round", "?")),
                r.get("agent", "?")[:25],
                r.get("action", "?"),
                f"{r.get('order_amount', 0):,.0f}",
            ])
        lines.append(_md_table(["Round", "Agent", "Action", "Amount"], rows))
    lines.append("")

    # ── 5. Empirical Results -- Layer 1 ───────────────────────────────
    lines.append(heading("Empirical Results -- Layer 1"))
    lines.append("### Slippage & Liquidations")
    lines.append(_md_table(
        ["Metric", "Value"],
        [
            ["Max Slippage", f"{m.get('max_slippage', 0):.2f}%"],
            ["Mean Slippage", f"{m.get('mean_slippage', 0):.3f}%"],
            ["Slippage Breaches (>15%)", f"{int(m.get('total_breaches', 0)):,}"],
            ["On-Chain Liquidations", f"{int(m.get('total_liquidated', 0)):,}"],
            ["Median Time-to-Drain", f"{m.get('time_to_drain', 0):.1f}s"],
            ["Total Gas Used", f"{int(m.get('total_gas', 0)):,}"],
        ],
    ))
    lines.append("")

    lines.append("### Impermanent Loss & Contagion")
    il_pct = m.get("impermanent_loss_pct", 0)
    il_sign = m.get("impermanent_loss_sign", "loss")
    lines.append(f"- Impermanent Loss: {il_pct:.4f}% ({il_sign})")
    lines.append(f"- Contagion Cascades (GNN): {int(m.get('contagion_cascades', 0)):,}")
    lines.append("")

    lines.append("### MEV & JIT Liquidity")
    lines.append(_md_table(
        ["Metric", "Value"],
        [
            ["JIT Liquidity Events", f"{int(m.get('jit_events', 0)):,}"],
            ["JIT Fees Extracted", f"{m.get('jit_fees_total', 0):.4f} ETH"],
            ["MEV-Share Rebates", f"{m.get('mev_share_rebates', 0):.4f} ETH"],
        ],
    ))
    lines.append("")

    lines.append("### Bad Debt / Socialized Loss")
    lines.append(f"- Bad Debt Total: {m.get('bad_debt_total', 0):.4f} ETH")
    lines.append(f"- Bad Debt Events: {int(m.get('bad_debt_events', 0)):,}")
    lines.append("")

    # ── 6. Empirical Results -- Layer 2 ───────────────────────────────
    lines.append(heading("Empirical Results -- Layer 2"))
    lines.append("### L2 Sequencer Downtime Projections")
    seq_events = m.get("sequencer_downtime_events", [])
    if seq_events:
        for i, evt in enumerate(seq_events, 1):
            lines.append(f"**Downtime Window {i}**")
            lines.append("")
            lines.append(_md_table(
                ["Parameter", "Value"],
                [
                    ["Trigger Breach", str(evt.get("trigger_breach", "N/A"))[:40]],
                    ["Downtime Duration", f"{evt.get('downtime_seconds', 0):,}s"],
                    ["Stale Oracle Price", f"${evt.get('stale_oracle_price', 0):,.0f}"],
                    ["Queued Transactions", f"{int(evt.get('queued_transactions', 0)):,}"],
                    ["Cascade Liquidations", f"**{int(evt.get('cascade_liquidations', 0)):,}**"],
                    ["Estimated Bad Debt", f"{evt.get('estimated_bad_debt', 0):,.2f} ETH"],
                    ["Severity", str(evt.get('severity', 'N/A')).upper()],
                ],
            ))
            lines.append("")
    else:
        lines.append("No L2 sequencer downtime scenarios were triggered.")
    lines.append("")

    # ── 7. Live Attack Metrics ────────────────────────────────────────
    lines.append(heading("Live Attack Metrics"))
    lines.append("### Agentic LLM Attacker")
    llm_results = m.get("llm_attacker_results") or []
    if llm_results:
        errored = [r for r in llm_results if "error" in r]
        valid = [r for r in llm_results if "error" not in r]
        if errored:
            lines.append(f"*({len(errored)} round(s) encountered errors)*")
        if valid:
            rows = []
            for r in valid[:12]:
                rows.append([
                    str(r.get("round", "?")),
                    f"{r.get('slippage_pct', 0):.2f}%",
                    f"{r.get('max_slippage', 0):.2f}%",
                    f"{r.get('loan_amount', 0):,.0f}",
                    f"{int(r.get('gas_used', 0)):,}",
                    str(r.get("liquidated", 0)),
                ])
            lines.append(_md_table(
                ["Round", "Slippage", "Max Slip", "Loan Amount", "Gas", "Liq"],
                rows,
            ))
    else:
        lines.append("LLM attacker was not enabled for this run.")
    lines.append("")

    lines.append("### Circuit Breaker Status")
    cb = m.get("circuit_breaker_triggered", False)
    if cb:
        lines.append(f"- Status: **TRIGGERED**")
        lines.append(f"- Trigger Step: {m.get('circuit_breaker_step', 'N/A')}")
    else:
        lines.append("- Status: Not triggered")
    lines.append("")

    # ── 8. Governance Attack Simulation ───────────────────────────────
    lines.append(heading("Governance Attack Simulation"))
    gov = m.get("governance_attack_results", [])
    if gov:
        for i, atk in enumerate(gov, 1):
            atype = atk.get("attack_type", "unknown").replace("_", " ").title()
            lines.append(f"### Vector {i}: {atype}")
            desc = atk.get("description", "")
            if desc:
                lines.append(desc)
            lines.append("")
            rows = [
                ["Outcome", atk.get("proposal_outcome", "N/A")],
                ["Severity", str(atk.get("severity", "N/A")).upper()],
                ["Malicious Action", str(atk.get("malicious_action", "N/A"))[:50]],
                ["Impact", str(atk.get("impact_assessment", "N/A"))[:50]],
            ]
            if "tokens_borrowed" in atk:
                rows.append(["Tokens Borrowed", f"{atk['tokens_borrowed']:,.0f}"])
                rows.append(["Attack Cost", f"{atk.get('attack_cost_eth', 0):.4f} ETH"])
            if "voting_period_s" in atk:
                rows.append(["Voting Period", f"{atk['voting_period_s']}s"])
                rows.append(["Voter Turnout", f"{atk.get('voter_turnout_pct', 0):.1f}%"])
            lines.append(_md_table(["Parameter", "Value"], rows))
            lines.append("")

            mitigations = atk.get("mitigation_missing", [])
            if mitigations:
                lines.append("**Missing mitigations:**")
                for mit in mitigations:
                    lines.append(f"- {mit}")
            lines.append("")
    else:
        lines.append("No governance attack vectors were modeled (requires >= 3 breaches).")
    lines.append("")

    # ── 9. Defense Mechanisms ─────────────────────────────────────────
    lines.append(heading("Defense Mechanisms"))

    lines.append("### Zero-Knowledge SBT Proofs")
    zk_proofs = m.get("zk_credit_proofs", [])
    sbt_enabled = m.get("zk_sbt_enabled", False)
    lines.append(f"- ZK-SBT Layer: **{'Enabled' if sbt_enabled else 'Disabled'}**")
    if zk_proofs:
        verified = sum(1 for p in zk_proofs if p.get("verified", False))
        rate = verified / len(zk_proofs) * 100 if zk_proofs else 0
        lines.append(f"- Proofs Generated: {len(zk_proofs)}")
        lines.append(f"- Successfully Verified: **{verified}**")
        lines.append(f"- Verification Rate: {rate:.1f}%")
        lines.append("")
        rows = []
        for p in zk_proofs[:10]:
            addr = str(p.get("address", "?"))
            if len(addr) > 14:
                addr = addr[:6] + ".." + addr[-4:]
            rows.append([
                addr,
                p.get("tier", "?"),
                "Yes" if p.get("verified") else "No",
                str(p.get("commitment", ""))[:16],
            ])
        lines.append(_md_table(["Address", "Tier", "Verified", "Commitment"], rows))
    else:
        lines.append("No ZK proofs were generated.")
    lines.append("")

    lines.append("### Fraud Detection AI")
    fraud = m.get("fraud_summary", {})
    if fraud:
        lines.append(_md_table(
            ["Severity", "Count"],
            [
                ["Critical", str(fraud.get("critical_count", 0))],
                ["High", str(fraud.get("high_count", 0))],
                ["Medium", str(fraud.get("medium_count", 0))],
                ["Low", str(fraud.get("low_count", 0))],
                ["**Total**", f"**{fraud.get('total_alerts', 0)}**"],
            ],
        ))
        lines.append("")
        by_type = fraud.get("alerts_by_type", {})
        if by_type:
            rows = [[k.replace("_", " ").title(), str(v)]
                    for k, v in sorted(by_type.items(), key=lambda x: -x[1])]
            lines.append(_md_table(["Alert Type", "Count"], rows))
            lines.append("")
        alerts = fraud.get("alerts", [])
        if alerts:
            rows = []
            for a in alerts[:15]:
                rows.append([
                    a.get("alert_type", ""),
                    a.get("severity", ""),
                    f"{a.get('confidence', 0):.2f}",
                    a.get("description", "")[:50],
                ])
            lines.append(_md_table(
                ["Type", "Severity", "Confidence", "Description"], rows,
            ))
    else:
        lines.append("Fraud detection module did not generate alerts.")
    lines.append("")

    lines.append("### Credit Score Distribution")
    credit = m.get("credit_scores", {})
    if credit:
        tiers = credit.get("tiers", {})
        if tiers:
            tier_desc = {
                "AAA": "Excellent", "AA": "Very Good", "A": "Good",
                "BBB": "Adequate", "BB": "Below Avg", "B": "Poor",
                "C": "Very Poor",
            }
            rows = []
            for tier in ["AAA", "AA", "A", "BBB", "BB", "B", "C"]:
                count = tiers.get(tier, 0)
                if count > 0:
                    rows.append([tier, tier_desc.get(tier, ""), str(count)])
            lines.append(_md_table(["Tier", "Rating", "Count"], rows))
            lines.append("")
        lines.append(f"- Total Participants: {credit.get('total_participants', 0):,}")
        lines.append(f"- Average Score: {credit.get('avg_score', 0):.0f}")
    else:
        lines.append("Credit scoring was not activated.")
    lines.append("")

    lines.append("### Interest Rate Snapshots")
    snapshots = m.get("interest_snapshots", [])
    if snapshots:
        rows = []
        for i, snap in enumerate(snapshots[:15]):
            util = float(snap.get("utilization_rate",
                                  snap.get("utilization", 0)))
            rate = float(snap.get("interest_rate",
                                  snap.get("rate", 0)))
            proto = snap.get("protocol", snap.get("asset", f"Step {i+1}"))
            rows.append([
                str(i + 1),
                f"{util * 100:.1f}%",
                f"{rate * 100:.2f}%",
                str(proto)[:20],
            ])
        lines.append(_md_table(["#", "Utilization", "Interest Rate", "Protocol"], rows))
    else:
        lines.append("No interest rate snapshots recorded.")
    lines.append("")

    # ── 10. Risk Assessment ───────────────────────────────────────────
    lines.append(heading("Risk Assessment"))
    max_slip = m.get("max_slippage", 0)
    ttd = m.get("time_to_drain", 0)
    liquidated = int(m.get("total_liquidated", 0))
    seq_liq = sum(int(e.get("cascade_liquidations", 0))
                  for e in m.get("sequencer_downtime_events", []))

    if max_slip > 15 or liquidated > 0 or seq_liq > 20:
        level = "CRITICAL"
    elif max_slip > 5 or ttd < 5:
        level = "HIGH"
    elif max_slip > 2:
        level = "MEDIUM"
    else:
        level = "LOW"

    lines.append(f"> **OVERALL RISK LEVEL: {level}**")
    lines.append("")

    if max_slip > 15:
        lines.append(f"- Slippage exceeded 15% threshold ({max_slip:.2f}%) -- liquidation cascade risk.")
    if 0 < ttd < 5:
        lines.append(f"- Time-to-drain is {ttd:.1f}s -- attacker can drain the pool rapidly.")
    if liquidated > 0:
        lines.append(f"- {liquidated} on-chain liquidation(s) triggered during the simulation.")
    if seq_liq > 0:
        lines.append(f"- L2 sequencer downtime projected {seq_liq} additional cascade liquidations.")
    critical_gov = [g for g in m.get("governance_attack_results", [])
                    if g.get("severity") == "critical"]
    if critical_gov:
        lines.append(f"- {len(critical_gov)} critical governance attack vector(s) succeeded.")
    bad_debt = m.get("bad_debt_total", 0)
    if bad_debt > 0:
        lines.append(f"- Socialized bad debt of {bad_debt:.4f} ETH across "
                     f"{int(m.get('bad_debt_events', 0))} events.")
    if not any([max_slip > 2, liquidated, seq_liq, critical_gov, bad_debt]):
        lines.append("No significant risk indicators were triggered.")
    lines.append("")

    # ── 11. Conclusion ────────────────────────────────────────────────
    lines.append(heading("Conclusion"))
    total_liq = int(m.get("total_liquidated", 0))
    ai_count2 = len(m.get("ai_models_used", []))
    fraud_total = (m.get("fraud_summary") or {}).get("total_alerts", 0)
    lines.append(
        f"The simulation identified {total_liq} direct on-chain "
        f"liquidation(s) and projected {seq_liq} additional cascade "
        f"liquidations under L2 sequencer downtime conditions. Maximum "
        f"slippage reached {max_slip:.2f}%. "
        f"{ai_count2} AI/ML model(s) generated {fraud_total} fraud alert(s). "
        f"These results underscore the importance of robust circuit breakers, "
        f"time-locked governance, and continuous on-chain monitoring."
    )
    lines.append("")
    lines.append(
        f"*Disclaimer: This report is generated from simulated DeFi market "
        f"conditions and does not constitute financial advice.*"
    )
    lines.append("")
    lines.append(f"---\n*Generated by Rust-eze Simulation Lab on {now}*")

    return "\n".join(lines)
