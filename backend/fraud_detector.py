"""
DeFi Fraud and Attack Detection AI Module.

Anomaly detection engine for identifying adversarial patterns in DeFi
simulation data, including:
  - Wash trading detection (circular volume patterns)
  - Oracle manipulation detection (anomalous price updates)
  - Flash loan attack patterns (large borrows + immediate repay)
  - Liquidity poisoning (strategic LP add/remove patterns)
  - Coordinated pump-dump detection (multi-agent collusion signals)

Uses statistical anomaly scoring + rule-based heuristics operating
on the simulation event stream in real-time.
"""

from __future__ import annotations

import logging
import math
import sys
from collections import defaultdict, deque
from dataclasses import dataclass, field
from typing import Any

import numpy as np

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(message)s",
    stream=sys.stderr,
)
LOG = logging.getLogger("fraud_detector")


# ── Alert severity ────────────────────────────────────────────────────

class Severity:
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


@dataclass
class FraudAlert:
    """A single detected anomaly / attack pattern."""
    alert_type: str
    severity: str
    confidence: float          # 0.0 – 1.0
    description: str
    evidence: dict[str, Any]
    timestamp: str = ""
    actor: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "alert_type": self.alert_type,
            "severity": self.severity,
            "confidence": round(self.confidence, 4),
            "description": self.description,
            "evidence": self.evidence,
            "timestamp": self.timestamp,
            "actor": self.actor,
        }


# ── Statistical helpers ──────────────────────────────────────────────

def _zscore(value: float, mean: float, std: float) -> float:
    """Compute z-score with minimum variance floor.

    Uses a floor of 1e-6 instead of returning 0 when std ≈ 0.
    This ensures a perfectly stable oracle (std=0) that suddenly
    receives a deviant price will produce a massive z-score,
    correctly flagging the anomaly rather than silently missing it.
    """
    safe_std = max(std, 1e-6)  # prevent div-by-zero but capture anomalies
    return abs(value - mean) / safe_std


def _ewma(values: list[float], alpha: float = 0.3) -> float:
    """Exponentially weighted moving average."""
    if not values:
        return 0.0
    result = values[0]
    for v in values[1:]:
        result = alpha * v + (1 - alpha) * result
    return result


def _entropy(counts: list[int]) -> float:
    """Shannon entropy of a count distribution."""
    total = sum(counts)
    if total == 0:
        return 0.0
    probs = [c / total for c in counts if c > 0]
    return -sum(p * math.log2(p) for p in probs)


# ── Detector: Wash Trading ───────────────────────────────────────────

class WashTradingDetector:
    """Detect wash trading via circular volume patterns.

    Tracks per-actor trade direction imbalance.  A balanced actor
    (buys ≈ sells) with high volume is flagged as potential wash trading.
    """

    def __init__(self, window: int = 50, imbalance_threshold: float = 0.15,
                 entropy_threshold: float = 1.0):
        self.window = window
        self.imbalance_threshold = imbalance_threshold
        self.entropy_threshold = entropy_threshold
        # actor -> deque of (amount_in, zero_for_one)
        self._history: dict[str, deque] = defaultdict(lambda: deque(maxlen=window))
        # track unique actor counts per window for entropy analysis
        self._actor_counts: dict[str, int] = defaultdict(int)

    def ingest(self, event: dict[str, Any]) -> FraudAlert | None:
        actor = event.get("source", "unknown")
        amount = abs(event.get("amount_in", 0.0))
        direction = 1.0 if event.get("zero_for_one", True) else -1.0

        self._history[actor].append((amount, direction))
        self._actor_counts[actor] = self._actor_counts.get(actor, 0) + 1

        q = self._history[actor]
        if len(q) < self.window * 0.5:
            return None

        total_volume = sum(a for a, _ in q)
        net_direction = sum(a * d for a, d in q)

        if total_volume < 1e-9:
            return None

        imbalance = abs(net_direction) / total_volume

        # Use Shannon entropy of actor distribution: low entropy (few actors
        # dominating volume) is a strong wash-trading signal
        actor_counts_list = [c for c in self._actor_counts.values() if c > 0]
        actor_entropy = _entropy(actor_counts_list)

        if imbalance < self.imbalance_threshold and total_volume > 1e6:
            # Boost confidence when entropy is low (concentrated among few actors)
            entropy_boost = max(0.0, (self.entropy_threshold - actor_entropy) /
                                self.entropy_threshold) * 0.3
            confidence = min(1.0, (self.imbalance_threshold - imbalance) /
                             self.imbalance_threshold + entropy_boost)
            return FraudAlert(
                alert_type="wash_trading",
                severity=Severity.HIGH if confidence > 0.7 else Severity.MEDIUM,
                confidence=confidence,
                description=(
                    f"Potential wash trading detected for actor '{actor}': "
                    f"near-zero directional imbalance ({imbalance:.4f}) "
                    f"over ${total_volume:,.0f} volume "
                    f"(actor entropy={actor_entropy:.2f})"
                ),
                evidence={
                    "actor": actor,
                    "total_volume": total_volume,
                    "imbalance_ratio": imbalance,
                    "trade_count": len(q),
                    "actor_entropy": round(actor_entropy, 4),
                },
                timestamp=event.get("timestamp", ""),
                actor=actor,
            )
        return None


# ── Detector: Oracle Manipulation ────────────────────────────────────

class OracleManipulationDetector:
    """Detect anomalous oracle price changes.

    Tracks oracle price history and flags updates that deviate
    significantly from the rolling mean (z-score based).

    Calibrated to real-world oracle thresholds:
    - Chainlink deviation triggers at 0.5–1%
    - z_threshold=2.0 catches 2σ deviations (vs default 3.0)
    - Secondary pct_change check catches >2% EWMA deviation as CRITICAL
      even when z-score is moderate (e.g. gradual ramp attacks).
    """

    def __init__(self, window: int = 30, z_threshold: float = 2.0):
        self.window = window
        self.z_threshold = z_threshold
        self._prices: deque[float] = deque(maxlen=window)

    def ingest(self, oracle_price: float, timestamp: str = "") -> FraudAlert | None:
        self._prices.append(oracle_price)

        if len(self._prices) < 3:
            return None

        prices = list(self._prices)
        # Use EWMA for a recency-weighted mean — better at detecting
        # gradual manipulation ramps than a simple arithmetic mean
        mean_p = _ewma(prices[:-1], alpha=0.3)
        std_p = np.std(prices[:-1])
        z = _zscore(oracle_price, mean_p, std_p)
        pct_change = ((oracle_price - mean_p) / mean_p) * 100 if mean_p > 0 else 0
        abs_pct = abs(pct_change)

        # Two detection paths:
        # 1. Statistical: z-score exceeds threshold (catches sudden jumps)
        # 2. Percentage: >2% EWMA deviation (catches gradual ramps where
        #    std is elevated but absolute deviation is clearly anomalous)
        if z > self.z_threshold or abs_pct > 2.0:
            # severity calibration:
            #   CRITICAL: z > 4.0 OR pct > 5% (serious manipulation)
            #   HIGH:     z > 2.5 OR pct > 2% (significant deviation)
            #   MEDIUM:   anything above threshold
            if z > 4.0 or abs_pct > 5.0:
                severity = Severity.CRITICAL
            elif z > 2.5 or abs_pct > 2.0:
                severity = Severity.HIGH
            else:
                severity = Severity.MEDIUM

            confidence = min(1.0, max(z / 8.0, abs_pct / 10.0))
            return FraudAlert(
                alert_type="oracle_manipulation",
                severity=severity,
                confidence=confidence,
                description=(
                    f"Oracle price anomaly: {pct_change:+.2f}% change "
                    f"(z-score={z:.2f}), possible manipulation"
                ),
                evidence={
                    "oracle_price": oracle_price,
                    "mean_price": float(mean_p),
                    "std_price": float(std_p),
                    "z_score": z,
                    "pct_change": pct_change,
                },
                timestamp=timestamp,
            )
        return None


# ── Detector: Flash Loan Attack ──────────────────────────────────────

class FlashLoanDetector:
    """Detect flash loan attack patterns.

    A flash loan attack is characterized by:
      1. Very large borrow from pool
      2. Oracle price manipulation (large price swing)
      3. Liquidation event(s)
      4. Repayment of loan

    This detector correlates events within a time window.
    """

    def __init__(self, large_loan_threshold: float = 1e6,
                 price_swing_threshold: float = 10.0):
        self.large_loan_threshold = large_loan_threshold
        self.price_swing_threshold = price_swing_threshold
        self._recent_large_swaps: deque = deque(maxlen=20)
        self._price_swings: deque = deque(maxlen=20)

    def ingest_swap(self, event: dict[str, Any]) -> FraudAlert | None:
        amount = abs(event.get("amount_in", 0.0))
        slippage = abs(event.get("slippage_pct", 0.0))

        if amount >= self.large_loan_threshold:
            self._recent_large_swaps.append({
                "amount": amount,
                "slippage": slippage,
                "timestamp": event.get("timestamp", ""),
                "source": event.get("source", "unknown"),
            })

        if slippage >= self.price_swing_threshold:
            self._price_swings.append({
                "slippage": slippage,
                "timestamp": event.get("timestamp", ""),
            })

        # Correlate: large swap + large price swing = flash loan pattern
        if (len(self._recent_large_swaps) > 0 and
                len(self._price_swings) > 0 and
                amount >= self.large_loan_threshold and
                slippage >= self.price_swing_threshold):

            confidence = min(1.0, (slippage / 50.0) *
                             (amount / (self.large_loan_threshold * 10)))
            return FraudAlert(
                alert_type="flash_loan_attack",
                severity=Severity.CRITICAL,
                confidence=confidence,
                description=(
                    f"Flash loan attack pattern: ${amount:,.0f} swap "
                    f"caused {slippage:.2f}% slippage. "
                    f"Multiple correlated large events detected."
                ),
                evidence={
                    "loan_amount": amount,
                    "slippage_pct": slippage,
                    "recent_large_swaps": len(self._recent_large_swaps),
                    "recent_price_swings": len(self._price_swings),
                    "source": event.get("source", "unknown"),
                },
                timestamp=event.get("timestamp", ""),
                actor=event.get("source", ""),
            )
        return None


# ── Detector: Liquidity Poisoning ────────────────────────────────────

class LiquidityPoisoningDetector:
    """Detect strategic LP add/remove patterns designed to trap traders.

    A liquidity poisoning attack involves:
      1. Adding large liquidity at strategic price ranges
      2. Waiting for victim trades
      3. Removing liquidity immediately after, profiting from spread
    """

    def __init__(self, rapid_cycle_threshold: int = 3, window: int = 20):
        self.rapid_cycle_threshold = rapid_cycle_threshold
        self.window = window
        self._lp_events: dict[str, deque] = defaultdict(lambda: deque(maxlen=window))

    def ingest_lp_event(
        self,
        actor: str,
        event_type: str,  # "add" or "remove"
        amount: float,
        timestamp: str = "",
    ) -> FraudAlert | None:
        self._lp_events[actor].append({
            "type": event_type,
            "amount": amount,
            "timestamp": timestamp,
        })

        q = self._lp_events[actor]
        if len(q) < self.rapid_cycle_threshold * 2:
            return None

        # Count add/remove cycles
        recent = list(q)[-self.rapid_cycle_threshold * 2:]
        adds = sum(1 for e in recent if e["type"] == "add")
        removes = sum(1 for e in recent if e["type"] == "remove")
        total_volume = sum(e["amount"] for e in recent)

        if adds >= self.rapid_cycle_threshold and removes >= self.rapid_cycle_threshold:
            confidence = min(1.0, (adds + removes) / (self.rapid_cycle_threshold * 4))
            return FraudAlert(
                alert_type="liquidity_poisoning",
                severity=Severity.HIGH,
                confidence=confidence,
                description=(
                    f"Liquidity poisoning pattern: actor '{actor}' "
                    f"performed {adds} adds and {removes} removes "
                    f"totaling ${total_volume:,.0f} in rapid succession"
                ),
                evidence={
                    "actor": actor,
                    "add_count": adds,
                    "remove_count": removes,
                    "total_volume": total_volume,
                    "cycle_count": min(adds, removes),
                },
                timestamp=timestamp,
                actor=actor,
            )
        return None


# ── Detector: Pump-Dump Coordination ─────────────────────────────────

class PumpDumpDetector:
    """Detect coordinated pump-dump behavior.

    Monitors for synchronized buying from multiple actors followed
    by rapid selling. Uses entropy of trade directions as signal.
    """

    def __init__(self, window: int = 30, min_actors: int = 3,
                 phase_threshold: float = 0.3):
        self.window = window
        self.min_actors = min_actors
        self.phase_threshold = phase_threshold
        self._events: deque = deque(maxlen=window)

    def ingest(self, event: dict[str, Any]) -> FraudAlert | None:
        self._events.append(event)

        if len(self._events) < self.window * 0.5:
            return None

        events = list(self._events)
        half = len(events) // 2
        first_half = events[:half]
        second_half = events[half:]

        # Count buy/sell by actor in each half
        first_actors = defaultdict(lambda: {"buy": 0.0, "sell": 0.0})
        second_actors = defaultdict(lambda: {"buy": 0.0, "sell": 0.0})

        for e in first_half:
            actor = e.get("source", "unknown")
            amt = abs(e.get("amount_in", 0.0))
            if e.get("zero_for_one", True):
                first_actors[actor]["sell"] += amt
            else:
                first_actors[actor]["buy"] += amt

        for e in second_half:
            actor = e.get("source", "unknown")
            amt = abs(e.get("amount_in", 0.0))
            if e.get("zero_for_one", True):
                second_actors[actor]["sell"] += amt
            else:
                second_actors[actor]["buy"] += amt

        # Detect: multiple actors buying in first half, then selling in second
        pump_actors = []
        for actor in set(list(first_actors.keys()) + list(second_actors.keys())):
            first_buy = first_actors.get(actor, {}).get("buy", 0)
            second_sell = second_actors.get(actor, {}).get("sell", 0)
            if first_buy > 0 and second_sell > first_buy * self.phase_threshold:
                pump_actors.append(actor)

        if len(pump_actors) >= self.min_actors:
            total_volume = sum(abs(e.get("amount_in", 0)) for e in events)
            confidence = min(1.0, len(pump_actors) / (self.min_actors * 2))
            return FraudAlert(
                alert_type="pump_dump_coordination",
                severity=Severity.CRITICAL if len(pump_actors) > 5 else Severity.HIGH,
                confidence=confidence,
                description=(
                    f"Coordinated pump-dump detected: {len(pump_actors)} actors "
                    f"showing synchronized buy→sell pattern over "
                    f"${total_volume:,.0f} volume"
                ),
                evidence={
                    "coordinated_actors": pump_actors,
                    "actor_count": len(pump_actors),
                    "total_volume": total_volume,
                    "window_size": len(events),
                },
                timestamp=events[-1].get("timestamp", ""),
            )
        return None


# ── Composite Fraud Detector ─────────────────────────────────────────

class FraudDetector:
    """
    Composite DeFi fraud and attack detection engine.

    Aggregates multiple specialized detectors and provides a unified
    interface for ingesting simulation events and collecting alerts.
    """

    def __init__(
        self,
        wash_window: int = 50,
        oracle_window: int = 30,
        flash_loan_threshold: float = 1e6,
        pump_dump_window: int = 30,
    ):
        self.wash_detector = WashTradingDetector(window=wash_window)
        self.oracle_detector = OracleManipulationDetector(window=oracle_window)
        self.flash_loan_detector = FlashLoanDetector(
            large_loan_threshold=flash_loan_threshold,
        )
        self.lp_detector = LiquidityPoisoningDetector()
        self.pump_dump_detector = PumpDumpDetector(window=pump_dump_window)

        self._alerts: list[FraudAlert] = []
        self._event_count = 0

    @property
    def alerts(self) -> list[FraudAlert]:
        return self._alerts

    @property
    def alert_count(self) -> int:
        return len(self._alerts)

    def ingest_swap_event(self, event: dict[str, Any]) -> list[FraudAlert]:
        """Process a swap event through all relevant detectors."""
        self._event_count += 1
        new_alerts: list[FraudAlert] = []

        # Wash trading
        alert = self.wash_detector.ingest(event)
        if alert:
            new_alerts.append(alert)

        # Flash loan pattern
        alert = self.flash_loan_detector.ingest_swap(event)
        if alert:
            new_alerts.append(alert)

        # Pump-dump coordination
        alert = self.pump_dump_detector.ingest(event)
        if alert:
            new_alerts.append(alert)

        self._alerts.extend(new_alerts)
        return new_alerts

    def ingest_oracle_update(
        self,
        price: float,
        timestamp: str = "",
    ) -> FraudAlert | None:
        """Process an oracle price update."""
        alert = self.oracle_detector.ingest(price, timestamp)
        if alert:
            self._alerts.append(alert)
        return alert

    def ingest_lp_event(
        self,
        actor: str,
        event_type: str,
        amount: float,
        timestamp: str = "",
    ) -> FraudAlert | None:
        """Process a liquidity provider event."""
        alert = self.lp_detector.ingest_lp_event(actor, event_type, amount, timestamp)
        if alert:
            self._alerts.append(alert)
        return alert

    def get_summary(self) -> dict[str, Any]:
        """Return a summary of all detected fraud patterns."""
        by_type: dict[str, int] = defaultdict(int)
        by_severity: dict[str, int] = defaultdict(int)
        for a in self._alerts:
            by_type[a.alert_type] += 1
            by_severity[a.severity] += 1

        return {
            "total_alerts": len(self._alerts),
            "total_events_processed": self._event_count,
            "alerts_by_type": dict(by_type),
            "alerts_by_severity": dict(by_severity),
            "critical_count": by_severity.get(Severity.CRITICAL, 0),
            "high_count": by_severity.get(Severity.HIGH, 0),
            "medium_count": by_severity.get(Severity.MEDIUM, 0),
            "low_count": by_severity.get(Severity.LOW, 0),
            "alerts": [a.to_dict() for a in self._alerts[-50:]],  # last 50
        }

    def reset(self) -> None:
        """Clear all alerts and internal state."""
        self._alerts.clear()
        self._event_count = 0
        self.wash_detector = WashTradingDetector()
        self.oracle_detector = OracleManipulationDetector()
        self.flash_loan_detector = FlashLoanDetector()
        self.lp_detector = LiquidityPoisoningDetector()
        self.pump_dump_detector = PumpDumpDetector()
