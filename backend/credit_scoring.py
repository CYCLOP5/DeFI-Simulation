"""
Dynamic Credit and Reputation Scoring Engine.

Assigns real-time credit scores to simulated DeFi participants based on:
  - Repayment behavior (on-time vs late/missed)
  - Collateral history (deposit/withdrawal patterns)
  - Exposure concentration (leverage and peak debt)
  - Interaction quality (positive vs negative outcomes)

Scores automatically adjust borrowing limits, interest rate multipliers,
and collateral requirements as simulated market conditions change.

This module provides the off-chain credit scoring logic that mirrors
the on-chain CreditScoring.sol contract, enabling high-throughput
scoring during simulation without gas costs.
"""

from __future__ import annotations

import logging
import math
import sys
from dataclasses import dataclass, field
from typing import Any

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(message)s",
    stream=sys.stderr,
)
LOG = logging.getLogger("credit_scoring")

# ── Constants ─────────────────────────────────────────────────────────

MAX_SCORE   = 1000.0
BASE_SCORE  = 500.0
MIN_SCORE   = 50.0

# Default component weights (must sum to 100)
DEFAULT_WEIGHTS = {
    "repayment":   35,
    "collateral":  25,
    "exposure":    20,
    "interaction": 20,
}


@dataclass
class CreditProfile:
    """In-memory credit profile for a simulated participant."""
    address: str
    score: float = BASE_SCORE
    total_borrows: int = 0
    total_repayments: int = 0
    late_repayments: int = 0
    liquidation_count: int = 0
    total_collateral_posted: float = 0.0
    total_collateral_withdrawn: float = 0.0
    peak_exposure: float = 0.0
    current_exposure: float = 0.0
    interaction_count: int = 0
    good_interactions: int = 0
    role: str = "unknown"
    history: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "address": self.address,
            "score": round(self.score, 2),
            "total_borrows": self.total_borrows,
            "total_repayments": self.total_repayments,
            "late_repayments": self.late_repayments,
            "liquidation_count": self.liquidation_count,
            "current_exposure": self.current_exposure,
            "peak_exposure": self.peak_exposure,
            "interaction_count": self.interaction_count,
            "good_interactions": self.good_interactions,
            "role": self.role,
            "borrow_multiplier": self.borrow_multiplier,
            "interest_multiplier": self.interest_multiplier,
            "collateral_multiplier": self.collateral_multiplier,
            "tier": self.tier,
        }

    @property
    def borrow_multiplier(self) -> float:
        """Borrow limit multiplier: 0.5x–2.0x based on score."""
        mult = 0.5 + 1.5 * (self.score / MAX_SCORE)
        return max(0.5, min(2.0, mult))

    @property
    def interest_multiplier(self) -> float:
        """Interest rate multiplier: higher score → lower rate.
        Range: 0.5x (good) – 2.0x (bad)."""
        mult = 2.0 - 1.5 * (self.score / MAX_SCORE)
        return max(0.5, min(2.0, mult))

    @property
    def collateral_multiplier(self) -> float:
        """Collateral requirement multiplier: higher score → lower requirement.
        Range: 1.0x (perfect) – 2.0x (worst)."""
        mult = 2.0 - (self.score / MAX_SCORE)
        return max(1.0, min(2.0, mult))

    @property
    def tier(self) -> str:
        """Human-readable credit tier."""
        if self.score >= 850:
            return "AAA"
        elif self.score >= 700:
            return "AA"
        elif self.score >= 550:
            return "A"
        elif self.score >= 400:
            return "BBB"
        elif self.score >= 250:
            return "BB"
        elif self.score >= 100:
            return "B"
        else:
            return "C"


class CreditScoringEngine:
    """
    Off-chain dynamic credit scoring engine for DeFi simulation.

    Mirrors the on-chain CreditScoring.sol logic but operates in-memory
    for high-throughput scoring during simulation runs.
    """

    def __init__(self, weights: dict[str, int] | None = None):
        self.weights = weights or dict(DEFAULT_WEIGHTS)
        assert sum(self.weights.values()) == 100, "Weights must sum to 100"
        self._profiles: dict[str, CreditProfile] = {}

    def _get_or_create(self, address: str) -> CreditProfile:
        if address not in self._profiles:
            self._profiles[address] = CreditProfile(address=address)
        return self._profiles[address]

    def _recompute_score(self, profile: CreditProfile) -> None:
        """Recompute composite credit score from sub-components."""
        p = profile

        # 1. Repayment sub-score (0–1000)
        if p.total_repayments + p.late_repayments > 0:
            good_rate = p.total_repayments / (p.total_repayments + p.late_repayments)
            repay_score = MAX_SCORE * good_rate
            # Penalty for liquidations
            if p.liquidation_count > 0:
                penalty = p.liquidation_count * (MAX_SCORE / 10)
                repay_score = max(MIN_SCORE, repay_score - penalty)
        else:
            repay_score = BASE_SCORE

        # 2. Collateral sub-score
        if p.total_collateral_posted > 0:
            retain = max(0, p.total_collateral_posted - p.total_collateral_withdrawn)
            retain_ratio = retain / p.total_collateral_posted
            collat_score = MAX_SCORE * retain_ratio
        else:
            collat_score = BASE_SCORE

        # 3. Exposure sub-score (lower current vs peak = better)
        if p.peak_exposure > 0:
            utilization_inv = (p.peak_exposure - p.current_exposure) / p.peak_exposure
            exposure_score = MAX_SCORE * max(0, utilization_inv)
        else:
            exposure_score = MAX_SCORE  # no exposure = perfect

        # 4. Interaction quality
        if p.interaction_count > 0:
            quality = p.good_interactions / p.interaction_count
            interact_score = MAX_SCORE * quality
        else:
            interact_score = BASE_SCORE

        # Weighted composite
        w = self.weights
        composite = (
            repay_score * w["repayment"]
            + collat_score * w["collateral"]
            + exposure_score * w["exposure"]
            + interact_score * w["interaction"]
        ) / 100.0

        profile.score = max(MIN_SCORE, min(MAX_SCORE, composite))

    # ── Event Recording ───────────────────────────────────────────────

    def record_borrow(self, address: str, amount: float, timestamp: str = "") -> CreditProfile:
        """Record a borrow event."""
        p = self._get_or_create(address)
        p.total_borrows += 1
        p.current_exposure += amount
        if p.current_exposure > p.peak_exposure:
            p.peak_exposure = p.current_exposure
        p.interaction_count += 1
        p.history.append({"type": "borrow", "amount": amount, "ts": timestamp})
        self._recompute_score(p)
        return p

    def record_repayment(
        self, address: str, amount: float,
        on_time: bool = True, timestamp: str = "",
    ) -> CreditProfile:
        """Record a repayment event."""
        p = self._get_or_create(address)
        p.total_repayments += 1
        if not on_time:
            p.late_repayments += 1
        p.good_interactions += 1 if on_time else 0
        p.interaction_count += 1
        p.current_exposure = max(0, p.current_exposure - amount)
        p.history.append({
            "type": "repayment", "amount": amount,
            "on_time": on_time, "ts": timestamp,
        })
        self._recompute_score(p)
        return p

    def record_liquidation(
        self, address: str, timestamp: str = "",
        debt_repaid: float | None = None,
        remaining_exposure: float | None = None,
    ) -> CreditProfile:
        """Record a liquidation event (negative credit event).

        When *remaining_exposure* is given and > 0, a partial liquidation
        is recorded — the profile keeps residual exposure instead of
        being wiped to zero.

        When *debt_repaid* is given (and *remaining_exposure* is not),
        exposure is reduced by that amount (clamped at 0).

        With neither parameter, exposure is zeroed (full-liquidation
        fallback compatible with existing callers).
        """
        p = self._get_or_create(address)
        p.liquidation_count += 1

        if remaining_exposure is not None:
            p.current_exposure = max(0.0, remaining_exposure)
        elif debt_repaid is not None:
            p.current_exposure = max(0.0, p.current_exposure - debt_repaid)
        else:
            p.current_exposure = 0  # full liquidation (legacy default)

        p.interaction_count += 1
        p.history.append({
            "type": "liquidation",
            "ts": timestamp,
            "partial": remaining_exposure is not None and remaining_exposure > 0,
            "debt_repaid": debt_repaid,
        })
        self._recompute_score(p)
        return p

    def record_collateral_change(
        self, address: str, amount: float,
        is_deposit: bool = True, timestamp: str = "",
    ) -> CreditProfile:
        """Record a collateral deposit or withdrawal."""
        p = self._get_or_create(address)
        if is_deposit:
            p.total_collateral_posted += amount
        else:
            p.total_collateral_withdrawn += amount
        p.interaction_count += 1
        p.good_interactions += 1 if is_deposit else 0
        p.history.append({
            "type": "collateral",
            "amount": amount,
            "is_deposit": is_deposit,
            "ts": timestamp,
        })
        self._recompute_score(p)
        return p

    def set_role(self, address: str, role: str) -> None:
        """Set the participant role (for display)."""
        p = self._get_or_create(address)
        p.role = role

    # ── Queries ───────────────────────────────────────────────────────

    def get_score(self, address: str) -> float:
        """Get current credit score for an address."""
        p = self._profiles.get(address)
        return p.score if p else BASE_SCORE

    def get_profile(self, address: str) -> dict[str, Any]:
        """Get full credit profile as dict."""
        p = self._profiles.get(address)
        if p is None:
            return CreditProfile(address=address).to_dict()
        return p.to_dict()

    def get_all_profiles(self) -> list[dict[str, Any]]:
        """Get all credit profiles sorted by score descending."""
        profiles = sorted(
            self._profiles.values(),
            key=lambda p: p.score,
            reverse=True,
        )
        return [p.to_dict() for p in profiles]

    def get_summary(self) -> dict[str, Any]:
        """Get aggregate credit scoring summary."""
        profiles = list(self._profiles.values())
        if not profiles:
            return {
                "total_participants": 0,
                "avg_score": BASE_SCORE,
                "min_score": BASE_SCORE,
                "max_score": BASE_SCORE,
                "tiers": {},
                "profiles": [],
            }

        scores = [p.score for p in profiles]
        tiers: dict[str, int] = {}
        for p in profiles:
            tiers[p.tier] = tiers.get(p.tier, 0) + 1

        return {
            "total_participants": len(profiles),
            "avg_score": round(sum(scores) / len(scores), 2),
            "min_score": round(min(scores), 2),
            "max_score": round(max(scores), 2),
            "tiers": tiers,
            "profiles": [p.to_dict() for p in sorted(
                profiles, key=lambda x: x.score, reverse=True,
            )],
        }

    def reset(self) -> None:
        """Clear all profiles."""
        self._profiles.clear()
