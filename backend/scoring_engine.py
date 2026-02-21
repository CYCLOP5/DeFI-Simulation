"""dynamic scoring engine for credit and anomaly detection.

combines per-participant reputation tracking with transaction-level
anomaly detection, treating participants and protocols as entities with
behavior histories.
"""

from __future__ import annotations

import logging
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any

LOG = logging.getLogger("scoring_engine")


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
            # repayment boosts score slightly
            p.credit_score = min(1.0, p.credit_score + 0.05)
        elif event_type == "liquidation":
            # the user got liquidated
            p.liquidations_suffered += 1
            # massive penalty for being liquidated
            p.credit_score = max(0.0, p.credit_score - 0.3)
            
            # reward the liquidator
            liq = self._get_or_create(event["liquidator"])
            liq.liquidations_performed += 1
            liq.credit_score = min(1.0, liq.credit_score + 0.02)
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
    """detects transaction patterns indicating fraud or manipulation."""
    def __init__(self):
        # track recent swaps per user to detect wash trading
        self.recent_swaps: dict[str, list[dict[str, Any]]] = defaultdict(list)
        self.detected_anomalies: list[dict[str, Any]] = []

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

        if anomaly:
            self.detected_anomalies.append(anomaly)

        return anomaly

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
                size_ratio = min(prev["amount"], current_swap["amount"]) / max(prev["amount"], current_swap["amount"] + 1e-9)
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
