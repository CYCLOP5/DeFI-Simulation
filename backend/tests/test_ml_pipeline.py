"""unit tests for ml_pipeline module."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest
import polars as pl
import torch

_BACKEND = Path(__file__).resolve().parent.parent
if str(_BACKEND) not in sys.path:
    sys.path.insert(0, str(_BACKEND))

from ml_pipeline import (
    FocalLoss,
    ContagionGAT,
    build_temporal_labels,
    _compute_normalization,
    _find_optimal_threshold,
    CRASH_THRESHOLD,
    MIN_SIZE,
    FEATURE_DIM,
    HIDDEN_DIM,
)
from torch_geometric.data import Data


# ── FocalLoss tests ──────────────────────────────────────────────────


class TestFocalLoss:
    """numerical correctness of focal loss implementation."""

    def test_output_shape(self):
        criterion = FocalLoss(alpha=0.75, gamma=2.0)
        logits = torch.randn(10, 2)
        targets = torch.randint(0, 2, (10,))
        loss = criterion(logits, targets)
        assert loss.shape == ()  # scalar

    def test_positive(self):
        criterion = FocalLoss()
        logits = torch.randn(5, 2)
        targets = torch.ones(5, dtype=torch.long)
        loss = criterion(logits, targets)
        assert loss.item() > 0.0

    def test_perfect_prediction_low_loss(self):
        criterion = FocalLoss(alpha=0.75, gamma=2.0)
        # all-class-0 predictions for all-class-0 targets
        logits = torch.tensor([[10.0, -10.0]] * 20)
        targets = torch.zeros(20, dtype=torch.long)
        loss = criterion(logits, targets)
        assert loss.item() < 0.01

    def test_gradient_flows(self):
        criterion = FocalLoss()
        logits = torch.randn(8, 2, requires_grad=True)
        targets = torch.randint(0, 2, (8,))
        loss = criterion(logits, targets)
        loss.backward()
        assert logits.grad is not None
        assert logits.grad.abs().sum() > 0


# ── build_temporal_labels tests ──────────────────────────────────────


class TestBuildTemporalLabels:
    """test ground-truth crash label generation."""

    def _make_nodes_df(self) -> pl.DataFrame:
        """create a controlled dataset where one protocol crashes."""
        rows = []
        # Protocol A: 10M → 5M (50% drop > 30% threshold) → crash
        rows.append({"node_id": "A", "date": "2024-01-01", "size": 10_000_000.0,
                      "n_tokens": 3, "top_token_share": 0.5})
        rows.append({"node_id": "A", "date": "2024-01-08", "size": 5_000_000.0,
                      "n_tokens": 3, "top_token_share": 0.5})
        # Protocol B: 10M → 9M (10% drop < 30% threshold) → no crash
        rows.append({"node_id": "B", "date": "2024-01-01", "size": 10_000_000.0,
                      "n_tokens": 2, "top_token_share": 0.8})
        rows.append({"node_id": "B", "date": "2024-01-08", "size": 9_000_000.0,
                      "n_tokens": 2, "top_token_share": 0.8})
        # Protocol C: 500 → 100 (small, below MIN_SIZE) → no crash even if % big
        rows.append({"node_id": "C", "date": "2024-01-01", "size": 500.0,
                      "n_tokens": 1, "top_token_share": 1.0})
        rows.append({"node_id": "C", "date": "2024-01-08", "size": 100.0,
                      "n_tokens": 1, "top_token_share": 1.0})
        return pl.DataFrame(rows)

    def test_crash_detected(self):
        df = self._make_nodes_df()
        result = build_temporal_labels(df)
        # Protocol A at date 2024-01-08 should be labeled crashed=1
        a_row = result.filter(
            (pl.col("node_id") == "A") & (pl.col("date") == "2024-01-08")
        )
        assert len(a_row) == 1
        assert a_row["crashed"][0] == 1

    def test_no_crash_small_drop(self):
        df = self._make_nodes_df()
        result = build_temporal_labels(df)
        b_row = result.filter(
            (pl.col("node_id") == "B") & (pl.col("date") == "2024-01-08")
        )
        assert len(b_row) == 1
        assert b_row["crashed"][0] == 0

    def test_no_crash_below_min_size(self):
        df = self._make_nodes_df()
        result = build_temporal_labels(df)
        c_row = result.filter(
            (pl.col("node_id") == "C") & (pl.col("date") == "2024-01-08")
        )
        assert len(c_row) == 1
        assert c_row["crashed"][0] == 0

    def test_pct_change_column_present(self):
        df = self._make_nodes_df()
        result = build_temporal_labels(df)
        assert "pct_change" in result.columns
        assert "pct_change_lag2" in result.columns
        assert "pct_change_lag3" in result.columns


# ── _compute_normalization tests ─────────────────────────────────────


class TestComputeNormalization:
    """normalization should use only training split."""

    def _make_snapshots(self):
        # 3 fake snapshots with known features
        graphs = []
        for i in range(3):
            x = torch.tensor([[(i + 1) * 1.0] * FEATURE_DIM] * 5)
            data = Data(
                x=x,
                edge_index=torch.tensor([[0, 1], [1, 0]], dtype=torch.long),
                y=torch.zeros(5, dtype=torch.long),
                num_nodes=5,
            )
            graphs.append((f"2024-01-0{i+1}", data, {}, {}))
        return graphs

    def test_uses_only_train_split(self):
        snaps = self._make_snapshots()
        mu, std = _compute_normalization(snaps, split_end=2)
        # with split_end=2, only snaps 0 and 1 (values 1.0 and 2.0)
        expected_mean = 1.5
        assert abs(mu[0, 0].item() - expected_mean) < 0.1

    def test_std_nonzero(self):
        snaps = self._make_snapshots()
        _, std = _compute_normalization(snaps, split_end=3)
        assert (std > 0).all()


# ── _find_optimal_threshold tests ────────────────────────────────────


class TestFindOptimalThreshold:
    """threshold selection edge cases."""

    def test_all_negatives(self):
        preds = np.array([0.1, 0.2, 0.3, 0.4])
        labels = np.array([0, 0, 0, 0])
        threshold, f1 = _find_optimal_threshold(preds, labels)
        assert threshold == 0.5  # default fallback
        assert f1 == 0.0

    def test_perfect_separation(self):
        preds = np.array([0.1, 0.2, 0.8, 0.9])
        labels = np.array([0, 0, 1, 1])
        threshold, f1 = _find_optimal_threshold(preds, labels)
        assert 0.2 < threshold <= 0.8
        assert f1 > 0.8


# ── ContagionGAT model shape tests ──────────────────────────────────


class TestContagionGAT:
    """verify model architecture outputs correct shapes."""

    @pytest.fixture
    def sample_graph(self):
        n = 20
        data = Data(
            x=torch.randn(n, FEATURE_DIM),
            edge_index=torch.randint(0, n, (2, 50)),
            y=torch.randint(0, 2, (n,)),
            num_nodes=n,
        )
        return data

    def test_forward_shape(self, sample_graph):
        model = ContagionGAT(FEATURE_DIM, HIDDEN_DIM)
        out = model(sample_graph)
        assert out.shape == (sample_graph.num_nodes, 2)

    def test_embed_shape(self, sample_graph):
        model = ContagionGAT(FEATURE_DIM, HIDDEN_DIM)
        emb = model.embed(sample_graph)
        assert emb.shape == (sample_graph.num_nodes, HIDDEN_DIM)

    def test_gradient_flows(self, sample_graph):
        model = ContagionGAT(FEATURE_DIM, HIDDEN_DIM)
        out = model(sample_graph)
        loss = out.sum()
        loss.backward()
        for p in model.parameters():
            if p.requires_grad:
                assert p.grad is not None
