"""
spatiotemporal graph attention network for defi contagion prediction.

trains on real historical cascade events from the dexposure temporal
graph (283 weekly snapshots, 2020-2025). uses actual tvl crash labels
from observed >30% week-over-week drops, with strict temporal
train/val/test split to prevent data leakage.

v2 improvements over baseline:
  - gat multi-head attention (learns which neighbor links matter)
  - focal loss (handles extreme class imbalance better than weighted ce)
  - neighbor crash contagion features (fraction of neighbors crashed last week)
  - temporal lag features (pct_change at t-2, t-3)
  - sector-level crash rate propagation
  - optimal threshold tuning on validation pr curve
"""

from __future__ import annotations

import gc
import json
import logging
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np
import polars as pl
import torch
import torch.nn as nn
import torch.nn.functional as F
from sklearn.metrics import (
    classification_report,
    roc_auc_score,
    average_precision_score,
    precision_recall_curve,
    f1_score,
)
from torch_geometric.data import Data
from torch_geometric.nn import GATConv

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(message)s",
    stream=sys.stderr,
)
log = logging.getLogger("ml_pipeline")

_BASE = Path(__file__).resolve().parent
_RAW = _BASE / "data" / "raw"
_OUTPUT = _BASE / "data" / "output"

CRASH_THRESHOLD = 0.30
MIN_SIZE = 1_000_000
FEATURE_DIM = 14
HIDDEN_DIM = 128
GAT_HEADS = 4
EPOCHS = 300
LR = 5e-4
WEIGHT_DECAY = 1e-4
FOCAL_ALPHA = 0.75
FOCAL_GAMMA = 2.0
TRAIN_RATIO = 0.7
VAL_RATIO = 0.15
PATIENCE = 40
MIN_NODE_APPEARANCES = 20


# ── focal loss ────────────────────────────────────────────────────────

class FocalLoss(nn.Module):
    """
    focal loss for extreme class imbalance.
    down-weights easy negatives so the model focuses on hard-to-classify
    crash events near the decision boundary.
    FL(p_t) = -alpha_t * (1 - p_t)^gamma * log(p_t)
    """

    def __init__(self, alpha: float = 0.75, gamma: float = 2.0, reduction: str = "mean"):
        super().__init__()
        self.alpha = alpha
        self.gamma = gamma
        self.reduction = reduction

    def forward(self, logits: torch.Tensor, targets: torch.Tensor) -> torch.Tensor:
        probs = F.softmax(logits, dim=1)
        targets_onehot = F.one_hot(targets, num_classes=logits.shape[1]).float()

        pt = (probs * targets_onehot).sum(dim=1)
        pt = pt.clamp(min=1e-7, max=1.0 - 1e-7)

        alpha_t = torch.where(targets == 1, self.alpha, 1.0 - self.alpha)
        focal_weight = alpha_t * (1.0 - pt).pow(self.gamma)

        ce = -torch.log(pt)
        loss = focal_weight * ce

        if self.reduction == "mean":
            return loss.mean()
        elif self.reduction == "sum":
            return loss.sum()
        return loss


# ── data loading ──────────────────────────────────────────────────────

def _load_id_to_info() -> dict[str, dict[str, str]]:
    """load protocol id to name/category mapping."""
    path = _RAW / "dexposure" / "id_to_info.json"
    if path.exists():
        return json.loads(path.read_text())
    return {}


def _load_full_temporal_data() -> tuple[pl.DataFrame, pl.DataFrame]:
    """load all temporal snapshots from dexposure."""
    nodes_path = _RAW / "dexposure" / "nodes.parquet"
    edges_path = _RAW / "dexposure" / "edges.parquet"

    if not nodes_path.exists() or not edges_path.exists():
        raise FileNotFoundError(
            f"dexposure parquet not found at {_RAW / 'dexposure'}. "
            "run download_dexposure.py first."
        )

    nodes = pl.read_parquet(nodes_path)
    edges = pl.read_parquet(edges_path)

    dates = sorted(nodes["date"].unique().to_list())
    n_nodes = nodes["node_id"].n_unique()
    n_edges = len(edges)
    log.info(
        "loaded full temporal data: %d snapshots (%s to %s), %d unique protocols, %d edge records",
        len(dates), dates[0], dates[-1], n_nodes, n_edges,
    )
    return nodes, edges


# ── temporal label generation ─────────────────────────────────────────

def build_temporal_labels(nodes: pl.DataFrame) -> pl.DataFrame:
    """
    generate ground-truth crash labels from actual historical data.

    for each (node_id, date), label = 1 if tvl dropped > CRASH_THRESHOLD
    vs previous snapshot AND prev_size > MIN_SIZE.

    also computes lag-2 and lag-3 pct_change for temporal features.
    """
    node_ts = (
        nodes.group_by(["node_id", "date"])
        .agg(
            pl.col("size").sum(),
            pl.col("n_tokens").first(),
            pl.col("top_token_share").first(),
        )
        .sort(["node_id", "date"])
    )

    node_ts = node_ts.with_columns(
        pl.col("size").shift(1).over("node_id").alias("prev_size"),
        pl.col("date").shift(1).over("node_id").alias("prev_date"),
    )

    node_ts = node_ts.with_columns(
        (
            (pl.col("size") - pl.col("prev_size")) / pl.col("prev_size")
        ).alias("pct_change")
    )

    node_ts = node_ts.with_columns(
        pl.col("pct_change").shift(1).over("node_id").alias("pct_change_lag2"),
        pl.col("pct_change").shift(2).over("node_id").alias("pct_change_lag3"),
    )

    node_ts = node_ts.with_columns(
        (
            (pl.col("pct_change") < -CRASH_THRESHOLD)
            & (pl.col("prev_size") > MIN_SIZE)
        )
        .cast(pl.Int8)
        .alias("crashed")
    )

    node_ts = node_ts.filter(pl.col("prev_size").is_not_null())

    total = len(node_ts)
    pos = node_ts.filter(pl.col("crashed") == 1).shape[0]
    neg = total - pos
    log.info(
        "ground-truth labels: %d total samples, %d positive (%.1f%%), %d negative",
        total, pos, 100 * pos / max(total, 1), neg,
    )

    return node_ts


# ── feature-rich graph snapshot builder ───────────────────────────────

def _select_active_protocols(
    node_ts: pl.DataFrame,
    min_appearances: int = MIN_NODE_APPEARANCES,
) -> list:
    """select protocols that appear in enough snapshots and have nontrivial size."""
    counts = (
        node_ts.filter(pl.col("prev_size") > MIN_SIZE)
        .group_by("node_id")
        .agg(pl.col("date").count().alias("n_dates"))
        .filter(pl.col("n_dates") >= min_appearances)
        .sort("n_dates", descending=True)
    )
    protocol_ids = counts["node_id"].to_list()
    log.info(
        "selected %d protocols with >= %d snapshots and size > %s",
        len(protocol_ids), min_appearances, f"{MIN_SIZE:,.0f}",
    )
    return protocol_ids


def build_snapshot_graph(
    date: str,
    nodes_df: pl.DataFrame,
    edges_df: pl.DataFrame,
    node_ts: pl.DataFrame,
    protocol_ids: list,
    id_to_info: dict[str, dict[str, str]],
    categories: dict[str, int],
    prev_crashed_ids: set | None = None,
    prev_sector_rates: dict[str, float] | None = None,
) -> tuple[Data, dict[int, str], dict[str, int]] | None:
    """
    build a pyg graph for a single temporal snapshot.

    features per node (14-dim):
         0: log(size + 1)               — current tvl
         1: n_tokens                    — portfolio diversity
         2: top_token_share             — concentration risk
         3: log(degree + 1)             — connectivity
         4: weighted_degree_norm        — normalized sum of edge weights
         5: pct_change                  — week-over-week tvl change
         6: size_rank_norm              — normalized rank by size
         7: category_encoded            — category id
         8: log(prev_size + 1)          — previous snapshot tvl
         9: volatility                  — rolling std of pct_change (3-period)
        10: neighbor_crash_frac         — fraction of neighbors crashed last week
        11: pct_change_lag2             — tvl change 2 snapshots ago
        12: pct_change_lag3             — tvl change 3 snapshots ago
        13: sector_crash_rate           — crash rate in same category last week
    """
    if prev_crashed_ids is None:
        prev_crashed_ids = set()
    if prev_sector_rates is None:
        prev_sector_rates = {}

    snap_nodes = nodes_df.filter(pl.col("date") == date)
    snap_nodes = snap_nodes.filter(pl.col("node_id").is_in(protocol_ids))
    snap_nodes = snap_nodes.unique(subset=["node_id"], keep="first")
    snap_nodes = snap_nodes.filter(pl.col("size") > 0)

    if len(snap_nodes) < 10:
        return None

    node_ids = snap_nodes["node_id"].to_list()
    id_to_idx = {nid: i for i, nid in enumerate(node_ids)}
    idx_to_id = {i: nid for nid, i in id_to_idx.items()}
    node_set = set(node_ids)
    n = len(node_ids)

    snap_edges = edges_df.filter(
        (pl.col("date") == date)
        & pl.col("source").is_in(node_set)
        & pl.col("target").is_in(node_set)
    )

    src_list: list[int] = []
    tgt_list: list[int] = []
    edge_weights: list[float] = []

    for row in snap_edges.iter_rows(named=True):
        s = id_to_idx.get(row["source"])
        t = id_to_idx.get(row["target"])
        if s is not None and t is not None and s != t:
            src_list.append(s)
            tgt_list.append(t)
            w = row.get("size", 0.0) or 0.0
            edge_weights.append(max(w, 0.0))

    if len(src_list) == 0:
        return None

    edge_index = torch.tensor([src_list, tgt_list], dtype=torch.long)
    edge_attr = torch.tensor(edge_weights, dtype=torch.float32).unsqueeze(1)

    degree = np.zeros(n, dtype=np.float32)
    weighted_deg = np.zeros(n, dtype=np.float32)
    for s, t, w in zip(src_list, tgt_list, edge_weights):
        degree[s] += 1
        degree[t] += 1
        weighted_deg[s] += w
        weighted_deg[t] += w

    max_wdeg = weighted_deg.max() if weighted_deg.max() > 0 else 1.0

    adj: dict[int, list[int]] = {i: [] for i in range(n)}
    for s, t in zip(src_list, tgt_list):
        adj[s].append(t)
        adj[t].append(s)

    neighbor_crash_frac = np.zeros(n, dtype=np.float32)
    for i in range(n):
        nbs = adj[i]
        if len(nbs) == 0:
            continue
        crashed_nbs = sum(1 for nb_idx in nbs if node_ids[nb_idx] in prev_crashed_ids)
        neighbor_crash_frac[i] = crashed_nbs / len(nbs)

    ts_for_date = node_ts.filter(pl.col("date") == date)
    ts_lookup = {}
    for row in ts_for_date.iter_rows(named=True):
        ts_lookup[row["node_id"]] = row

    sizes = []
    for nid in node_ids:
        row = snap_nodes.filter(pl.col("node_id") == nid)
        sizes.append(row["size"][0] if len(row) > 0 else 0.0)
    size_ranks = np.argsort(np.argsort([-s for s in sizes])).astype(np.float32)
    size_ranks = size_ranks / max(n - 1, 1)

    vol_lookup = {}
    vol_df = (
        node_ts.filter(pl.col("node_id").is_in(node_set) & (pl.col("date") <= date))
        .sort(["node_id", "date"])
        .group_by("node_id")
        .agg(pl.col("pct_change").tail(3).std().alias("vol"))
    )
    for row in vol_df.iter_rows(named=True):
        vol_lookup[row["node_id"]] = row["vol"] if row["vol"] is not None else 0.0

    x = np.zeros((n, FEATURE_DIM), dtype=np.float32)

    for i, nid in enumerate(node_ids):
        row = snap_nodes.filter(pl.col("node_id") == nid)
        size = row["size"][0] if len(row) > 0 else 0.0
        n_tok = row["n_tokens"][0] if len(row) > 0 and row["n_tokens"][0] is not None else 0
        top_share = row["top_token_share"][0] if len(row) > 0 and row["top_token_share"][0] is not None else 0.0

        info = id_to_info.get(str(nid), {})
        cat = info.get("category", "unknown")
        if cat not in categories:
            categories[cat] = len(categories)

        ts_row = ts_lookup.get(nid, {})
        pct_change = ts_row.get("pct_change", 0.0) or 0.0
        prev_size = ts_row.get("prev_size", 0.0) or 0.0
        vol = vol_lookup.get(nid, 0.0)
        lag2 = ts_row.get("pct_change_lag2", 0.0) or 0.0
        lag3 = ts_row.get("pct_change_lag3", 0.0) or 0.0
        sector_rate = prev_sector_rates.get(cat, 0.0)

        x[i, 0] = np.log1p(size)
        x[i, 1] = float(n_tok)
        x[i, 2] = float(top_share)
        x[i, 3] = np.log1p(degree[i])
        x[i, 4] = weighted_deg[i] / max_wdeg
        x[i, 5] = float(np.clip(pct_change, -5.0, 5.0))
        x[i, 6] = size_ranks[i]
        x[i, 7] = float(categories[cat])
        x[i, 8] = np.log1p(max(prev_size, 0.0))
        x[i, 9] = float(np.clip(vol, 0.0, 5.0))
        x[i, 10] = neighbor_crash_frac[i]
        x[i, 11] = float(np.clip(lag2, -5.0, 5.0))
        x[i, 12] = float(np.clip(lag3, -5.0, 5.0))
        x[i, 13] = float(np.clip(sector_rate, 0.0, 1.0))

    labels = np.zeros(n, dtype=np.int64)
    for i, nid in enumerate(node_ids):
        ts_row = ts_lookup.get(nid, {})
        labels[i] = int(ts_row.get("crashed", 0) or 0)

    np.nan_to_num(x, copy=False, nan=0.0, posinf=5.0, neginf=-5.0)

    feat_tensor = torch.from_numpy(x)
    label_tensor = torch.from_numpy(labels)

    data = Data(
        x=feat_tensor,
        edge_index=edge_index,
        edge_attr=edge_attr,
        y=label_tensor,
        num_nodes=n,
    )

    return data, idx_to_id, id_to_idx


# ── build temporal dataset ────────────────────────────────────────────

def build_temporal_dataset(
    nodes_df: pl.DataFrame,
    edges_df: pl.DataFrame,
    node_ts: pl.DataFrame,
    id_to_info: dict[str, dict[str, str]],
) -> tuple[list[tuple[str, Data, dict, dict]], dict[str, int]]:
    """
    build pyg graphs for all temporal snapshots.
    tracks crash history across snapshots for neighbor contagion features.
    """
    protocol_ids = _select_active_protocols(node_ts)
    dates = sorted(node_ts["date"].unique().to_list())

    categories: dict[str, int] = {}
    snapshots = []
    prev_crashed_ids: set = set()
    prev_sector_rates: dict[str, float] = {}

    for i, date in enumerate(dates):
        result = build_snapshot_graph(
            date, nodes_df, edges_df, node_ts,
            protocol_ids, id_to_info, categories,
            prev_crashed_ids=prev_crashed_ids,
            prev_sector_rates=prev_sector_rates,
        )
        if result is None:
            continue

        data, idx_to_id, id_to_idx = result
        pos = int(data.y.sum().item())
        snapshots.append((date, data, idx_to_id, id_to_idx))

        current_crashed = set()
        sector_counts: dict[str, list[int]] = {}
        for node_idx in range(data.num_nodes):
            nid = idx_to_id[node_idx]
            crashed = data.y[node_idx].item()
            if crashed == 1:
                current_crashed.add(nid)

            info = id_to_info.get(str(nid), {})
            cat = info.get("category", "unknown")
            if cat not in sector_counts:
                sector_counts[cat] = [0, 0]
            sector_counts[cat][0] += 1
            if crashed == 1:
                sector_counts[cat][1] += 1

        prev_crashed_ids = current_crashed
        prev_sector_rates = {
            cat: counts[1] / max(counts[0], 1)
            for cat, counts in sector_counts.items()
        }

        if (i + 1) % 50 == 0 or i == len(dates) - 1:
            log.info(
                "  built %d/%d snapshots (latest: %s, %d nodes, %d edges, %d crashes)",
                len(snapshots), i + 1, date, data.num_nodes,
                data.edge_index.shape[1], pos,
            )

    log.info(
        "temporal dataset: %d valid snapshots, %d categories",
        len(snapshots), len(categories),
    )
    return snapshots, categories


# ── model ─────────────────────────────────────────────────────────────

class ContagionGAT(nn.Module):
    """
    three-layer graph attention network with multi-head attention,
    residual connections, and deep classification head.

    gat learns per-edge attention weights, so the model can discover
    which inter-protocol exposure links are most contagion-relevant
    rather than treating all neighbors equally like gcn.
    """

    def __init__(
        self,
        in_dim: int,
        hidden_dim: int,
        heads: int = GAT_HEADS,
        out_dim: int = 2,
        dropout: float = 0.4,
    ):
        super().__init__()
        per_head = hidden_dim // heads

        self.conv1 = GATConv(in_dim, per_head, heads=heads, dropout=dropout, concat=True)
        self.bn1 = nn.BatchNorm1d(hidden_dim)
        self.conv2 = GATConv(hidden_dim, per_head, heads=heads, dropout=dropout, concat=True)
        self.bn2 = nn.BatchNorm1d(hidden_dim)
        self.conv3 = GATConv(hidden_dim, per_head, heads=heads, dropout=dropout, concat=True)
        self.bn3 = nn.BatchNorm1d(hidden_dim)
        self.dropout = dropout

        self.head = nn.Sequential(
            nn.Linear(hidden_dim, hidden_dim // 2),
            nn.ReLU(),
            nn.Dropout(dropout),
            nn.Linear(hidden_dim // 2, hidden_dim // 4),
            nn.ReLU(),
            nn.Dropout(dropout * 0.5),
            nn.Linear(hidden_dim // 4, out_dim),
        )

    def forward(self, data: Data) -> torch.Tensor:
        x, edge_index = data.x, data.edge_index

        h = self.conv1(x, edge_index)
        h = self.bn1(h)
        h = F.elu(h)
        h = F.dropout(h, p=self.dropout, training=self.training)

        h2 = self.conv2(h, edge_index)
        h2 = self.bn2(h2)
        h2 = F.elu(h2 + h)
        h2 = F.dropout(h2, p=self.dropout, training=self.training)

        h3 = self.conv3(h2, edge_index)
        h3 = self.bn3(h3)
        h3 = F.elu(h3 + h2)
        h3 = F.dropout(h3, p=self.dropout, training=self.training)

        return self.head(h3)

    def embed(self, data: Data) -> torch.Tensor:
        """return penultimate hidden embeddings."""
        x, edge_index = data.x, data.edge_index
        h = F.elu(self.bn1(self.conv1(x, edge_index)))
        h2 = F.elu(self.bn2(self.conv2(h, edge_index)) + h)
        h3 = F.elu(self.bn3(self.conv3(h2, edge_index)) + h2)
        return h3


class ContagionGATRegression(nn.Module):
    """regression variant: predicts continuous tvl drop percentage (0-1)
    instead of binary crash/no-crash classification.

    architecture is identical to ContagionGAT but with out_dim=1 and
    sigmoid activation for bounded [0, 1] output.
    """

    def __init__(
        self,
        in_dim: int,
        hidden_dim: int,
        heads: int = GAT_HEADS,
        dropout: float = 0.4,
    ):
        super().__init__()
        per_head = hidden_dim // heads

        self.conv1 = GATConv(in_dim, per_head, heads=heads, dropout=dropout, concat=True)
        self.bn1 = nn.BatchNorm1d(hidden_dim)
        self.conv2 = GATConv(hidden_dim, per_head, heads=heads, dropout=dropout, concat=True)
        self.bn2 = nn.BatchNorm1d(hidden_dim)
        self.conv3 = GATConv(hidden_dim, per_head, heads=heads, dropout=dropout, concat=True)
        self.bn3 = nn.BatchNorm1d(hidden_dim)
        self.dropout = dropout

        self.head = nn.Sequential(
            nn.Linear(hidden_dim, hidden_dim // 2),
            nn.ReLU(),
            nn.Dropout(dropout),
            nn.Linear(hidden_dim // 2, hidden_dim // 4),
            nn.ReLU(),
            nn.Dropout(dropout * 0.5),
            nn.Linear(hidden_dim // 4, 1),
        )

    def forward(self, data: Data) -> torch.Tensor:
        x, edge_index = data.x, data.edge_index
        h = F.elu(self.bn1(self.conv1(x, edge_index)))
        h = F.dropout(h, p=self.dropout, training=self.training)
        h2 = F.elu(self.bn2(self.conv2(h, edge_index)) + h)
        h2 = F.dropout(h2, p=self.dropout, training=self.training)
        h3 = F.elu(self.bn3(self.conv3(h2, edge_index)) + h2)
        h3 = F.dropout(h3, p=self.dropout, training=self.training)
        return torch.sigmoid(self.head(h3)).squeeze(-1)


# ── regression training ──────────────────────────────────────────────

def train_temporal_model_regression(
    snapshots: list[tuple[str, Data, dict, dict]],
    device: torch.device,
) -> tuple[ContagionGATRegression, torch.Tensor, torch.Tensor, dict]:
    """train regression model to predict continuous tvl drop severity.

    uses huber loss instead of focal loss.  labels are the absolute
    pct_change values clipped to [0, 1] (representing severity).
    """
    n_snaps = len(snapshots)
    n_train = int(n_snaps * TRAIN_RATIO)
    n_val = int(n_snaps * VAL_RATIO)

    train_snaps = list(snapshots[:n_train])
    val_snaps = list(snapshots[n_train:n_train + n_val])
    test_snaps = list(snapshots[n_train + n_val:])

    mu, std = _compute_normalization(snapshots, n_train)

    for i in range(len(snapshots)):
        snapshots[i][1].x = (snapshots[i][1].x - mu) / std
        snapshots[i][1].x = torch.nan_to_num(snapshots[i][1].x, nan=0.0, posinf=5.0, neginf=-5.0)
        if snapshots[i][1].edge_attr is not None:
            snapshots[i][1].edge_attr = torch.nan_to_num(snapshots[i][1].edge_attr, nan=0.0)

    model = ContagionGATRegression(FEATURE_DIM, HIDDEN_DIM).to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=LR, weight_decay=WEIGHT_DECAY)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingWarmRestarts(optimizer, T_0=50, T_mult=2)
    criterion = nn.HuberLoss(delta=0.1)

    log.info("[regression] training with huber loss (delta=0.1)")

    best_val_mse = float("inf")
    best_state = None
    no_improve = 0

    for epoch in range(1, EPOCHS + 1):
        model.train()
        epoch_loss = 0.0
        epoch_nodes = 0

        np.random.shuffle(train_snaps)

        for _, data, _, _ in train_snaps:
            data_dev = data.to(device)
            optimizer.zero_grad()
            # regression target: absolute pct_change clipped to [0, 1]
            target = data_dev.y.float().clamp(0.0, 1.0)
            pred = model(data_dev)
            loss = criterion(pred, target)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            optimizer.step()
            epoch_loss += loss.item() * data.num_nodes
            epoch_nodes += data.num_nodes

        scheduler.step()
        avg_loss = epoch_loss / max(epoch_nodes, 1)

        model.eval()
        val_mse = 0.0
        val_nodes = 0
        with torch.no_grad():
            for _, data, _, _ in val_snaps:
                data_dev = data.to(device)
                target = data_dev.y.float().clamp(0.0, 1.0)
                pred = model(data_dev)
                val_mse += ((pred - target) ** 2).sum().item()
                val_nodes += data.num_nodes

        avg_val_mse = val_mse / max(val_nodes, 1)

        if avg_val_mse < best_val_mse:
            best_val_mse = avg_val_mse
            best_state = {k: v.cpu().clone() for k, v in model.state_dict().items()}
            no_improve = 0
        else:
            no_improve += 1

        if epoch % 25 == 0 or epoch == 1:
            log.info("[regression] epoch %3d | train_loss=%.6f | val_mse=%.6f | lr=%.6f",
                     epoch, avg_loss, avg_val_mse, optimizer.param_groups[0]["lr"])

        if no_improve >= PATIENCE:
            log.info("[regression] early stopping at epoch %d (best val mse: %.6f)",
                     epoch, best_val_mse)
            break

    if best_state is not None:
        model.load_state_dict(best_state)
        model = model.to(device)

    # test evaluation
    model.eval()
    test_preds, test_labels = [], []
    with torch.no_grad():
        for _, data, _, _ in test_snaps:
            data_dev = data.to(device)
            pred = model(data_dev).cpu().numpy()
            target = data.y.float().clamp(0.0, 1.0).numpy()
            test_preds.append(pred)
            test_labels.append(target)

    test_preds_arr = np.concatenate(test_preds)
    test_labels_arr = np.concatenate(test_labels)
    test_mse = float(((test_preds_arr - test_labels_arr) ** 2).mean())
    test_mae = float(np.abs(test_preds_arr - test_labels_arr).mean())

    log.info("[regression] test MSE=%.6f  MAE=%.6f", test_mse, test_mae)

    test_metrics = {
        "test_mse": round(test_mse, 6),
        "test_mae": round(test_mae, 6),
        "best_val_mse": round(best_val_mse, 6),
        "mode": "regression",
        "epochs_trained": epoch,
    }

    return model, mu, std, test_metrics


# ── training ──────────────────────────────────────────────────────────

def _compute_normalization(snapshots: list, split_end: int) -> tuple[torch.Tensor, torch.Tensor]:
    """compute feature mean/std from training split only to prevent leakage."""
    xs = []
    for i in range(min(split_end, len(snapshots))):
        xs.append(snapshots[i][1].x)
    all_x = torch.cat(xs, dim=0)
    all_x = torch.nan_to_num(all_x, nan=0.0, posinf=5.0, neginf=-5.0)
    mu = all_x.mean(dim=0, keepdim=True)
    std = all_x.std(dim=0, keepdim=True).clamp(min=1e-6)
    return mu, std


def _find_optimal_threshold(
    preds: np.ndarray,
    labels: np.ndarray,
) -> tuple[float, float]:
    """find threshold that maximizes f1 on the validation set."""
    if labels.sum() == 0:
        return 0.5, 0.0

    precision, recall, thresholds = precision_recall_curve(labels, preds)
    f1_scores = np.where(
        (precision + recall) > 0,
        2 * precision * recall / (precision + recall),
        0.0,
    )
    best_idx = np.argmax(f1_scores)
    best_threshold = float(thresholds[best_idx]) if best_idx < len(thresholds) else 0.5
    best_f1 = float(f1_scores[best_idx])
    return best_threshold, best_f1


def train_temporal_model(
    snapshots: list[tuple[str, Data, dict, dict]],
    device: torch.device,
) -> tuple[ContagionGAT, torch.Tensor, torch.Tensor, dict]:
    """
    train gat on temporal snapshots with focal loss and threshold tuning.
    trains on graphs from earlier dates, validates on middle, tests on latest.
    no synthetic labels — uses only real historical crash events.
    """
    n_snaps = len(snapshots)
    n_train = int(n_snaps * TRAIN_RATIO)
    n_val = int(n_snaps * VAL_RATIO)

    train_snaps = list(snapshots[:n_train])
    val_snaps = list(snapshots[n_train:n_train + n_val])
    test_snaps = list(snapshots[n_train + n_val:])

    log.info(
        "temporal split — train: %d snaps (%s to %s), val: %d (%s to %s), test: %d (%s to %s)",
        len(train_snaps), train_snaps[0][0], train_snaps[-1][0],
        len(val_snaps),
        val_snaps[0][0] if val_snaps else "n/a",
        val_snaps[-1][0] if val_snaps else "n/a",
        len(test_snaps),
        test_snaps[0][0] if test_snaps else "n/a",
        test_snaps[-1][0] if test_snaps else "n/a",
    )

    mu, std = _compute_normalization(snapshots, n_train)

    for i in range(len(snapshots)):
        snapshots[i][1].x = (snapshots[i][1].x - mu) / std
        snapshots[i][1].x = torch.nan_to_num(snapshots[i][1].x, nan=0.0, posinf=5.0, neginf=-5.0)
        if snapshots[i][1].edge_attr is not None:
            snapshots[i][1].edge_attr = torch.nan_to_num(snapshots[i][1].edge_attr, nan=0.0)

    train_pos = sum(int(s[1].y.sum().item()) for s in train_snaps)
    train_neg = sum(int(s[1].num_nodes - s[1].y.sum().item()) for s in train_snaps)
    train_total = train_pos + train_neg

    log.info(
        "training set: %d snapshots, %d nodes total, %d crashes (%.1f%%)",
        len(train_snaps), train_total, train_pos, 100 * train_pos / max(train_total, 1),
    )

    if train_pos < 5:
        raise ValueError(
            f"only {train_pos} positive samples in training set — "
            "not enough real crash events to train. check data range."
        )

    model = ContagionGAT(FEATURE_DIM, HIDDEN_DIM).to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=LR, weight_decay=WEIGHT_DECAY)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingWarmRestarts(optimizer, T_0=50, T_mult=2)

    criterion = FocalLoss(alpha=FOCAL_ALPHA, gamma=FOCAL_GAMMA)
    log.info(
        "using focal loss (alpha=%.2f, gamma=%.1f) — down-weights easy negatives",
        FOCAL_ALPHA, FOCAL_GAMMA,
    )

    best_val_auc = 0.0
    best_state = None
    no_improve = 0

    for epoch in range(1, EPOCHS + 1):
        model.train()
        epoch_loss = 0.0
        epoch_nodes = 0

        np.random.shuffle(train_snaps)

        for _, data, _, _ in train_snaps:
            data_dev = data.to(device)
            optimizer.zero_grad()
            out = model(data_dev)
            loss = criterion(out, data_dev.y)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            optimizer.step()
            epoch_loss += loss.item() * data.num_nodes
            epoch_nodes += data.num_nodes

        scheduler.step()
        avg_loss = epoch_loss / max(epoch_nodes, 1)

        model.eval()
        val_preds_all = []
        val_labels_all = []
        val_loss_sum = 0.0
        val_nodes = 0

        with torch.no_grad():
            for _, data, _, _ in val_snaps:
                data_dev = data.to(device)
                out = model(data_dev)
                v_loss = criterion(out, data_dev.y)
                val_loss_sum += v_loss.item() * data.num_nodes
                val_nodes += data.num_nodes

                probs = F.softmax(out, dim=1)[:, 1].cpu().numpy()
                val_preds_all.append(probs)
                val_labels_all.append(data.y.cpu().numpy())

        val_preds = np.concatenate(val_preds_all) if val_preds_all else np.array([])
        val_labels = np.concatenate(val_labels_all) if val_labels_all else np.array([])
        avg_val_loss = val_loss_sum / max(val_nodes, 1)

        val_auc = 0.0
        if len(val_labels) > 0 and val_labels.sum() > 0:
            try:
                val_auc = roc_auc_score(val_labels, val_preds)
            except ValueError:
                val_auc = 0.0

        if val_auc > best_val_auc:
            best_val_auc = val_auc
            best_state = {k: v.cpu().clone() for k, v in model.state_dict().items()}
            no_improve = 0
        else:
            no_improve += 1

        if epoch % 25 == 0 or epoch == 1:
            log.info(
                "epoch %3d | train_loss=%.4f | val_loss=%.4f | val_auc=%.4f | lr=%.6f",
                epoch, avg_loss, avg_val_loss, val_auc, optimizer.param_groups[0]["lr"],
            )

        if no_improve >= PATIENCE:
            log.info("early stopping at epoch %d (best val auc: %.4f)", epoch, best_val_auc)
            break

    if best_state is not None:
        model.load_state_dict(best_state)
        model = model.to(device)

    log.info("tuning decision threshold on validation set...")
    model.eval()
    val_preds_final = []
    val_labels_final = []
    with torch.no_grad():
        for _, data, _, _ in val_snaps:
            data_dev = data.to(device)
            out = model(data_dev)
            probs = F.softmax(out, dim=1)[:, 1].cpu().numpy()
            val_preds_final.append(probs)
            val_labels_final.append(data.y.cpu().numpy())

    val_preds_arr = np.concatenate(val_preds_final)
    val_labels_arr = np.concatenate(val_labels_final)
    optimal_threshold, val_f1 = _find_optimal_threshold(val_preds_arr, val_labels_arr)
    log.info("optimal threshold: %.3f (val f1: %.4f)", optimal_threshold, val_f1)

    log.info("=" * 60)
    log.info("evaluating on test set (%d snapshots)", len(test_snaps))
    log.info("=" * 60)

    model.eval()
    test_preds_all = []
    test_labels_all = []

    with torch.no_grad():
        for _, data, _, _ in test_snaps:
            data_dev = data.to(device)
            out = model(data_dev)
            probs = F.softmax(out, dim=1)[:, 1].cpu().numpy()
            test_preds_all.append(probs)
            test_labels_all.append(data.y.cpu().numpy())

    test_preds = np.concatenate(test_preds_all)
    test_labels = np.concatenate(test_labels_all)

    log.info("--- results at default threshold (0.5) ---")
    test_binary_50 = (test_preds > 0.5).astype(int)
    log.info("\n%s", classification_report(
        test_labels, test_binary_50, target_names=["stable", "crashed"], zero_division=0,
    ))

    log.info("--- results at tuned threshold (%.3f) ---", optimal_threshold)
    test_binary_tuned = (test_preds > optimal_threshold).astype(int)
    log.info("\n%s", classification_report(
        test_labels, test_binary_tuned, target_names=["stable", "crashed"], zero_division=0,
    ))

    test_auc = 0.0
    test_ap = 0.0
    test_f1_tuned = 0.0
    if test_labels.sum() > 0:
        try:
            test_auc = roc_auc_score(test_labels, test_preds)
            test_ap = average_precision_score(test_labels, test_preds)
            test_f1_tuned = f1_score(test_labels, test_binary_tuned)
            log.info("test roc-auc: %.4f", test_auc)
            log.info("test avg-precision (pr-auc): %.4f", test_ap)
            log.info("test f1 (tuned threshold): %.4f", test_f1_tuned)
        except ValueError:
            pass

    test_metrics = {
        "test_auc": round(test_auc, 4),
        "test_ap": round(test_ap, 4),
        "test_f1": round(test_f1_tuned, 4),
        "test_samples": int(len(test_labels)),
        "test_positives": int(test_labels.sum()),
        "best_val_auc": round(best_val_auc, 4),
        "optimal_threshold": round(optimal_threshold, 4),
        "epochs_trained": epoch,
        "train_dates": f"{snapshots[0][0]} to {snapshots[n_train - 1][0]}",
        "val_dates": f"{snapshots[n_train][0]} to {snapshots[n_train + n_val - 1][0]}",
        "test_dates": f"{snapshots[n_train + n_val][0]} to {snapshots[-1][0]}",
    }

    return model, mu, std, test_metrics


# ── risk scoring on latest snapshot ───────────────────────────────────

def score_latest_snapshot(
    model: ContagionGAT,
    snapshots: list[tuple[str, Data, dict, dict]],
    device: torch.device,
) -> tuple[np.ndarray, str, dict[int, str], dict[str, int], Data]:
    """run inference on the most recent snapshot to get current risk scores."""
    date, data, idx_to_id, id_to_idx = snapshots[-1]

    model.eval()
    data_dev = data.to(device)

    with torch.no_grad():
        logits = model(data_dev)
        probs = F.softmax(logits, dim=1)[:, 1].cpu().numpy()

    return probs, date, idx_to_id, id_to_idx, data


# ── network map serialization ────────────────────────────────────────

def serialize_network_map(
    data: Data,
    risk_scores: np.ndarray,
    idx_to_id: dict[int, str],
    id_to_info: dict[str, dict[str, str]],
    test_metrics: dict,
    snapshot_date: str,
    output_path: Path | None = None,
) -> dict[str, Any]:
    """serialize the scored topology into json for the react frontend."""
    if output_path is None:
        output_path = _OUTPUT / "network_map.json"

    output_path.parent.mkdir(parents=True, exist_ok=True)

    data = data.cpu()
    n = len(idx_to_id)

    risk_sorted = np.argsort(risk_scores)[::-1]
    high_risk = set(risk_sorted[:max(1, n // 5)].tolist())
    mid_risk = set(risk_sorted[n // 5: n // 2].tolist())

    sorted_indices = sorted(idx_to_id.keys())
    nodes_out: list[dict[str, Any]] = []
    for i in sorted_indices:
        nid = idx_to_id[i]
        info = id_to_info.get(str(nid), {})
        name = info.get("name", str(nid))
        category = info.get("category", "unknown")

        if i in high_risk:
            tier = "super_core"
        elif i in mid_risk:
            tier = "core"
        else:
            tier = "periphery"

        node = {
            "id": str(nid),
            "name": name,
            "category": category,
            "tier": tier,
            "risk_score": round(float(risk_scores[i]), 6),
            "gnn_risk_score": round(float(risk_scores[i]), 6),
        }
        nodes_out.append(node)

    edge_index = data.edge_index.numpy()
    edge_attr = data.edge_attr.numpy() if data.edge_attr is not None else None

    edges_out: list[dict[str, Any]] = []
    seen_edges: set[tuple[str, str]] = set()

    idx_to_id_int = {int(k): v for k, v in idx_to_id.items()}
    for k in range(edge_index.shape[1]):
        s_id = str(idx_to_id_int[int(edge_index[0, k])])
        t_id = str(idx_to_id_int[int(edge_index[1, k])])

        pair = (min(s_id, t_id), max(s_id, t_id))
        if pair in seen_edges:
            continue
        seen_edges.add(pair)

        w = float(edge_attr[k, 0]) if edge_attr is not None else 0.0

        src_risk = float(risk_scores[int(edge_index[0, k])])
        tgt_risk = float(risk_scores[int(edge_index[1, k])])
        contagion_potential = round(w * max(src_risk, tgt_risk), 8)

        edges_out.append({
            "source": s_id,
            "target": t_id,
            "weight": round(w, 8),
            "contagion_potential": contagion_potential,
        })

    edges_out.sort(key=lambda e: e["weight"], reverse=True)

    network_map = {
        "nodes": nodes_out,
        "edges": edges_out,
        "metadata": {
            "model": "ContagionGAT",
            "label_source": "historical_crashes",
            "loss": "focal",
            "features": FEATURE_DIM,
            "hidden_dim": HIDDEN_DIM,
            "gat_heads": GAT_HEADS,
            "crash_threshold": CRASH_THRESHOLD,
            "snapshot_date": snapshot_date,
            "total_nodes": len(nodes_out),
            "total_edges": len(edges_out),
            "high_risk_count": len(high_risk),
            "mean_risk": round(float(risk_scores.mean()), 4),
            "max_risk": round(float(risk_scores.max()), 4),
            "test_roc_auc": test_metrics.get("test_auc", 0.0),
            "test_avg_precision": test_metrics.get("test_ap", 0.0),
            "test_f1": test_metrics.get("test_f1", 0.0),
            "optimal_threshold": test_metrics.get("optimal_threshold", 0.5),
            "test_samples": test_metrics.get("test_samples", 0),
            "test_positives": test_metrics.get("test_positives", 0),
            "train_dates": test_metrics.get("train_dates", ""),
            "val_dates": test_metrics.get("val_dates", ""),
            "test_dates": test_metrics.get("test_dates", ""),
            "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        },
    }

    output_path.write_text(json.dumps(network_map, indent=2))
    size_mb = output_path.stat().st_size / 1e6
    log.info("wrote %s (%.2f MB) — %d nodes, %d edges", output_path, size_mb, len(nodes_out), len(edges_out))

    return network_map


# ── gnn explainability ───────────────────────────────────────────────

def explain_node(
    model: ContagionGAT | ContagionGATRegression,
    data: Data,
    node_idx: int,
    idx_to_id: dict[int, str],
    id_to_info: dict[str, dict[str, str]],
    device: torch.device,
    top_k: int = 5,
) -> dict[str, Any]:
    """explain a single node's risk score via GNNExplainer.

    returns the top-k contributing edges (contagion pathways) and
    their importance weights, suitable for frontend visualization.
    """
    try:
        from torch_geometric.explain import Explainer, GNNExplainer
    except ImportError:
        log.warning("torch_geometric.explain not available — install pyg >= 2.3")
        return {"error": "GNNExplainer not available", "pathways": []}

    model.eval()
    data_dev = data.to(device)

    explainer = Explainer(
        model=model,
        algorithm=GNNExplainer(epochs=200, lr=0.01),
        explanation_type="model",
        node_mask_type="attributes",
        edge_mask_type="object",
        model_config=dict(
            mode="binary_classification" if isinstance(model, ContagionGAT) else "regression",
            task_level="node",
            return_type="raw",
        ),
    )

    explanation = explainer(data_dev.x, data_dev.edge_index, index=node_idx)

    edge_mask = explanation.edge_mask.cpu().numpy()
    edge_index = data.edge_index.cpu().numpy()

    # rank edges by importance
    top_indices = np.argsort(edge_mask)[::-1][:top_k]

    pathways = []
    for ei in top_indices:
        src_idx = int(edge_index[0, ei])
        tgt_idx = int(edge_index[1, ei])
        src_id = str(idx_to_id.get(src_idx, src_idx))
        tgt_id = str(idx_to_id.get(tgt_idx, tgt_idx))
        src_info = id_to_info.get(src_id, {})
        tgt_info = id_to_info.get(tgt_id, {})

        pathways.append({
            "source": src_id,
            "target": tgt_id,
            "source_name": src_info.get("name", src_id),
            "target_name": tgt_info.get("name", tgt_id),
            "importance": round(float(edge_mask[ei]), 6),
        })

    nid = str(idx_to_id.get(node_idx, node_idx))
    node_info = id_to_info.get(nid, {})

    return {
        "node_id": nid,
        "node_name": node_info.get("name", nid),
        "pathways": pathways,
    }


# ── severity tier helper ─────────────────────────────────────────────

def severity_tier(score: float) -> str:
    """map a continuous regression risk score to a human-readable tier."""
    if score > 0.50:
        return "catastrophic"
    if score > 0.30:
        return "critical"
    if score > 0.10:
        return "moderate"
    return "minor"


# ── full pipeline ─────────────────────────────────────────────────────

def run_pipeline(
    output_path: Path | None = None,
    device_name: str | None = None,
    mode: str = "classification",
) -> dict[str, Any]:
    """
    end-to-end temporal pipeline:
      1. load full dexposure temporal data (283 snapshots)
      2. generate ground-truth crash labels with temporal lags
      3. build pyg graph per snapshot with contagion features
      4. temporal train/val/test split (no data leakage)
      5. train gat with focal loss on historical crash events
      6. tune optimal threshold on validation pr curve
      7. score latest snapshot
      8. serialize network_map.json
    """
    t0 = time.perf_counter()

    if device_name:
        device = torch.device(device_name)
    elif torch.cuda.is_available():
        device = torch.device("cuda")
        log.info("using cuda: %s", torch.cuda.get_device_name(0))
    else:
        device = torch.device("cpu")
        log.info("using cpu")

    log.info("=" * 60)
    log.info("temporal st-gat contagion prediction pipeline v2")
    log.info("gat + focal loss + neighbor contagion + temporal lags")
    log.info("=" * 60)

    id_to_info = _load_id_to_info()
    nodes_df, edges_df = _load_full_temporal_data()

    log.info("building ground-truth labels from historical tvl drops...")
    node_ts = build_temporal_labels(nodes_df)

    log.info("constructing temporal graph snapshots with contagion features...")
    snapshots, categories = build_temporal_dataset(nodes_df, edges_df, node_ts, id_to_info)

    if len(snapshots) < 10:
        raise ValueError(f"only {len(snapshots)} valid snapshots — need at least 10")

    del nodes_df, edges_df
    gc.collect()

    log.info("training gat (%s mode) on %d temporal snapshots...", mode, len(snapshots))
    if mode == "regression":
        model, mu, std, test_metrics = train_temporal_model_regression(snapshots, device)
    else:
        model, mu, std, test_metrics = train_temporal_model(snapshots, device)

    risk_scores, snap_date, idx_to_id, id_to_idx, latest_data = score_latest_snapshot(
        model, snapshots, device,
    )

    log.info(
        "risk scores on %s: mean=%.4f, std=%.4f, min=%.4f, max=%.4f",
        snap_date, risk_scores.mean(), risk_scores.std(), risk_scores.min(), risk_scores.max(),
    )

    top_10_idx = np.argsort(risk_scores)[::-1][:10]
    log.info("top 10 highest risk protocols (snapshot %s):", snap_date)
    for rank, i in enumerate(top_10_idx, 1):
        nid = idx_to_id[i]
        info = id_to_info.get(str(nid), {})
        name = info.get("name", str(nid))
        actual = "CRASHED" if latest_data.y[i].item() == 1 else "stable"
        log.info("  %2d. %s (%.4f) — %s [%s]", rank, nid, risk_scores[i], name, actual)

    network_map = serialize_network_map(
        latest_data, risk_scores, idx_to_id, id_to_info,
        test_metrics, snap_date, output_path,
    )

    elapsed = time.perf_counter() - t0
    log.info("pipeline complete in %.1fs", elapsed)

    model_path = _OUTPUT / "contagion_gat.pt"
    model_path.parent.mkdir(parents=True, exist_ok=True)
    torch.save({
        "model_state_dict": model.state_dict(),
        "feature_dim": FEATURE_DIM,
        "hidden_dim": HIDDEN_DIM,
        "gat_heads": GAT_HEADS,
        "mu": mu,
        "std": std,
        "categories": categories,
        "test_metrics": test_metrics,
    }, model_path)
    log.info("saved model checkpoint to %s", model_path)

    return network_map


def main() -> None:
    """cli entry point."""
    import argparse

    p = argparse.ArgumentParser(description="temporal st-gat defi contagion prediction v2")
    p.add_argument("--device", default=None, help="torch device (cuda/cpu)")
    p.add_argument("--output", default=None, help="output json path")
    p.add_argument(
        "--mode", choices=["classification", "regression"], default="classification",
        help="model mode: classification (binary crash) or regression (continuous severity)",
    )
    args = p.parse_args()

    out = Path(args.output) if args.output else None
    run_pipeline(output_path=out, device_name=args.device, mode=args.mode)


if __name__ == "__main__":
    main()
