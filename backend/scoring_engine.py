"""dynamic scoring engine for credit and anomaly detection.

combines per-participant reputation tracking with transaction-level
anomaly detection, treating participants and protocols as entities with
behavior histories.  includes an ML-based Isolation Forest layer for
unsupervised anomaly scoring alongside the rule-based heuristics.
"""

from __future__ import annotations

import logging
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any

import numpy as np

LOG = logging.getLogger("scoring_engine")

# ── optional sklearn import ──────────────────────────────────────────
try:
    from sklearn.ensemble import IsolationForest
    _HAS_SKLEARN = True
except ImportError:
    _HAS_SKLEARN = False
    LOG.warning("sklearn not installed — IsolationForest anomaly layer disabled")


@dataclass
class ParticipantState:
    address: str
    total_deposits: float = 0.0
    total_borrows: float = 0.0
    total_repays: float = 0.0
    liquidations_suffered: int = 0
    liquidations_performed: int = 0
    total_swap_volume: float = 0.0
    credit_score: float = 1.0  # 0.0 to 1.0 (1.0 = perfect)


class CreditScoringEngine:
    """maintains dynamic credit scores based on behavior history."""
    def __init__(self):
        self.participants: dict[str, ParticipantState] = {}

    def _get_or_create(self, address: str) -> ParticipantState:
        if address not in self.participants:
            self.participants[address] = ParticipantState(address=address)
        return self.participants[address]

    def process_event(self, event: dict[str, Any]) -> None:
        """update state based on lending or trading event."""
        event_type = event.get("type")
        if not event_type:
            return

        p = self._get_or_create(event["user"])

        if event_type == "deposit":
            p.total_deposits += event["amount"]
        elif event_type == "borrow":
            p.total_borrows += event["amount"]
        elif event_type == "repay":
            p.total_repays += event["amount"]
            p.total_borrows = max(0.0, p.total_borrows - event["amount"])
            # note: score is fully recalculated in _recalculate_score below,
            # so per-event bonuses would be overwritten — repayment reward
            # is handled via the repay_ratio check in _recalculate_score
        elif event_type == "withdraw":
            p.total_deposits = max(0.0, p.total_deposits - event["amount"])
        elif event_type == "liquidation":
            # the user got liquidated
            p.liquidations_suffered += 1
            # penalty is applied via liquidations_suffered in _recalculate_score
            
            # reward the liquidator
            liq = self._get_or_create(event["liquidator"])
            liq.liquidations_performed += 1
            self._recalculate_score(liq)
        elif event_type == "swap":
            p.total_swap_volume += event["amount"]

        self._recalculate_score(p)

    def _recalculate_score(self, p: ParticipantState) -> None:
        """derive credit score from current state."""
        # start from base score 1.0
        score = 1.0
        
        # penalty for getting liquidated
        score -= p.liquidations_suffered * 0.3
        
        # penalty for high utilization (borrowing too much relative to deposits)
        # assuming collateral factor is 150%, max borrow is 66% of deposit
        if p.total_deposits > 0:
            utilization = p.total_borrows / p.total_deposits
            if utilization > 0.6:
                score -= 0.1
        elif p.total_borrows > 0:
            score -= 0.5 # borrowed without deposit? shouldn't happen but bad
            
        # reward for history of repayment
        if p.total_borrows > 0:
            repay_ratio = p.total_repays / p.total_borrows
            if repay_ratio > 0.5:
                score += 0.1
                
        p.credit_score = max(0.0, min(1.0, score))


class AnomalyDetectionEngine:
    """detects transaction patterns indicating fraud or manipulation.

    Combines rule-based heuristics with an unsupervised Isolation Forest
    model that learns the normal feature distribution from the first
    ``warmup_size`` events, then scores every subsequent event for anomaly.
    """
    def __init__(self, warmup_size: int = 200):
        # track recent swaps per user to detect wash trading
        self.recent_swaps: dict[str, list[dict[str, Any]]] = defaultdict(list)
        self.detected_anomalies: list[dict[str, Any]] = []

        # ── Isolation Forest ML layer ────────────────────────────────
        self._warmup_size = warmup_size
        self._feature_buffer: list[list[float]] = []
        self._iso_forest: "IsolationForest | None" = None
        self._ml_fitted = False
        self._ml_anomaly_scores: list[float] = []
        self._last_event_ts: float = 0.0

    def process_event(self, event: dict[str, Any]) -> dict[str, Any] | None:
        """evaluate event for anomalous patterns. returns anomaly dict if found."""
        event_type = event.get("type")
        anomaly = None

        if event_type == "swap":
            anomaly = self._check_wash_trading(event)
        elif event_type == "flash_loan":
            anomaly = self._check_flash_loan_attack(event)
        elif event_type == "oracle_update":
            anomaly = self._check_price_manipulation(event)

        # ── ML anomaly scoring (all event types) ─────────────────────
        ml_anomaly = self._check_ml_anomaly(event)
        if ml_anomaly and anomaly is None:
            anomaly = ml_anomaly
        elif ml_anomaly and anomaly is not None:
            # merge ML score into the rule-based anomaly
            anomaly["ml_anomaly_score"] = ml_anomaly.get("ml_anomaly_score", 0.0)

        if anomaly:
            self.detected_anomalies.append(anomaly)

        return anomaly

    def _extract_features(self, event: dict[str, Any]) -> list[float]:
        """Extract a 4-d feature vector from an event for IsolationForest.

        Features: [amount, time_delta_ms, price_impact, gas_price]
        """
        ts = float(event.get("timestamp_ms", 0))
        time_delta = (ts - self._last_event_ts) if self._last_event_ts > 0 else 0.0
        self._last_event_ts = ts

        amount = abs(float(event.get("amount", 0)))
        price_impact = abs(float(event.get("slippage_pct", event.get("price_impact", 0))))
        fee = abs(float(event.get("fee", event.get("gas_price", 0))))
        return [amount, time_delta, price_impact, fee]

    def _check_ml_anomaly(self, event: dict[str, Any]) -> dict[str, Any] | None:
        """Score the event with an Isolation Forest.

        During warm-up (first ``warmup_size`` events), features are
        buffered.  After warm-up the model is fitted once and used to
        score all subsequent events.  An anomaly is flagged when the
        IsolationForest raw score < -0.3 (the sklearn convention where
        negatives are anomalous).
        """
        if not _HAS_SKLEARN:
            return None

        features = self._extract_features(event)

        if not self._ml_fitted:
            self._feature_buffer.append(features)
            if len(self._feature_buffer) >= self._warmup_size:
                try:
                    X = np.array(self._feature_buffer, dtype=np.float64)
                    self._iso_forest = IsolationForest(
                        n_estimators=100,
                        contamination=0.05,
                        random_state=42,
                    )
                    self._iso_forest.fit(X)
                    self._ml_fitted = True
                    LOG.info("IsolationForest fitted on %d warm-up events", len(X))
                except Exception as exc:
                    LOG.warning("IsolationForest fitting failed: %s", exc)
            return None

        # model is fitted — score the event
        try:
            X = np.array([features], dtype=np.float64)
            raw_score = float(self._iso_forest.score_samples(X)[0])
            self._ml_anomaly_scores.append(raw_score)

            if raw_score < -0.3:
                return {
                    "type": "ml_anomaly",
                    "severity": "critical" if raw_score < -0.5 else "high",
                    "user": event.get("user", "unknown"),
                    "reason": (
                        f"IsolationForest anomaly (score={raw_score:.3f}): "
                        f"event deviates from learned distribution"
                    ),
                    "ml_anomaly_score": raw_score,
                    "event": event,
                }
        except Exception:
            pass
        return None

    def get_ml_summary(self) -> dict[str, Any]:
        """Return summary statistics for the ML anomaly layer.

        Includes per-event score data for frontend scatter plot visualization.
        """
        raw_scores = self._ml_anomaly_scores
        anomaly_threshold = -0.3

        # build per-event score array for the frontend scatter plot
        # each entry: { amount, score, label } where label = 1 (normal) or -1 (anomaly)
        score_points: list[dict] = []
        for i, s in enumerate(raw_scores[-500:]):  # cap at 500 for payload size
            # retrieve the corresponding event amount from _feature_buffer if available
            amount = 0.0
            buf_idx = len(raw_scores) - len(raw_scores[-500:]) + i
            if buf_idx < len(self._feature_buffer):
                amount = abs(self._feature_buffer[buf_idx][0])  # [0] is the amount
            score_points.append({
                "amount": amount,
                "score": float(s),
                "label": -1 if s < anomaly_threshold else 1,
            })

        return {
            "model": "IsolationForest" if _HAS_SKLEARN else "unavailable",
            "fitted": self._ml_fitted,
            "warmup_size": self._warmup_size,
            "total_scored": len(raw_scores),
            "events_scored": len(raw_scores),
            "mean_score": float(np.mean(raw_scores)) if raw_scores else 0.0,
            "min_score": float(min(raw_scores)) if raw_scores else 0.0,
            "anomaly_count": sum(1 for s in raw_scores if s < anomaly_threshold),
            "anomalies_detected": sum(1 for s in raw_scores if s < anomaly_threshold),
            "contamination": 0.05,
            "scores": score_points,
        }

    def _check_wash_trading(self, current_swap: dict[str, Any]) -> dict[str, Any] | None:
        """detect if user is rapidly trading back and forth."""
        user = current_swap["user"]
        history = self.recent_swaps[user]
        
        # keep last 5 swaps
        history.append(current_swap)
        if len(history) > 5:
            history.pop(0)
            
        if len(history) >= 2:
            prev = history[-2]
            # if directions are opposite, sizes are similar, and time is close
            if prev["zero_for_one"] != current_swap["zero_for_one"]:
                size_ratio = min(prev["amount"], current_swap["amount"]) / max(prev["amount"], current_swap["amount"], 1e-9)
                if size_ratio > 0.9: # within 10% size
                    time_diff = current_swap.get("timestamp_ms", 0) - prev.get("timestamp_ms", 0)
                    if time_diff < 1000: # within 1 second
                        return {
                            "type": "wash_trading",
                            "severity": "high",
                            "user": user,
                            "reason": f"rapid back-and-forth trading of similar sizes ({size_ratio:.2f} match)",
                            "event": current_swap
                        }
        return None

    def _check_flash_loan_attack(self, event: dict[str, Any]) -> dict[str, Any] | None:
        """flag large uncollateralized borrowing + rapid repayment."""
        # simplistic heuristic for now
        amount = event.get("amount", 0)
        if amount > 10**21:  # 1000 eth equivalent flash loan is suspicious
            return {
                "type": "flash_loan_attack",
                "severity": "critical",
                "user": event["user"],
                "reason": "massive flash loan borrowing",
                "event": event
            }
        return None

    def _check_price_manipulation(self, event: dict[str, Any]) -> dict[str, Any] | None:
        """flag drastic oracle price changes."""
        old_price = event.get("old_price", 0)
        new_price = event.get("new_price", 0)
        
        if old_price > 0:
            change_pct = abs(new_price - old_price) / old_price
            if change_pct > 0.2: # 20% instant move
                return {
                    "type": "price_manipulation",
                    "severity": "high",
                    "user": event.get("user", "unknown"),
                    "reason": f"drastic oracle price shift by {change_pct*100:.1f}%",
                    "event": event
                }
        return None
