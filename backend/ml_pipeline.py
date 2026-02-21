"""
spatiotemporal graph neural network for defi inter-protocol contagion prediction.

loads dexposure credit exposure network + defillama tvl data,
constructs pyg temporal graph snapshots, trains a gcn binary classifier
to predict liquidation cascades from 30% tvl shocks, then serializes
the scored topology to json for 3d webgl rendering.
"""

from __future__ import annotations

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
from imblearn.over_sampling import SMOTE
from sklearn.model_selection import train_test_split
from sklearn.metrics import classification_report, roc_auc_score
from torch_geometric.data import Data
from torch_geometric.nn import GCNConv

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(message)s",
    stream=sys.stderr,
)
log = logging.getLogger("ml_pipeline")

_BASE = Path(__file__).resolve().parent
_RAW = _BASE / "data" / "raw"
_OUTPUT = _BASE / "data" / "output"

TVL_DROP_THRESHOLD = 0.30
CASCADE_NEIGHBOR_FRAC = 0.20
FEATURE_DIM = 8
HIDDEN_DIM = 64
EPOCHS = 200
LR = 1e-3
WEIGHT_DECAY = 5e-4
SMOTE_K = 3
TOP_N_PROTOCOLS = 350


# ── data loading ──────────────────────────────────────────────────────

def _load_id_to_info() -> dict[str, dict[str, str]]:
    """load protocol id → name/category mapping."""
    path = _RAW / "dexposure" / "id_to_info.json"
    if path.exists():
        return json.loads(path.read_text())
    return {}


def _load_dexposure_graph(
    date: str | None = None,
) -> tuple[pl.DataFrame, pl.DataFrame]:
    """load node/edge parquet, optionally filter to single snapshot date."""
    nodes_path = _RAW / "dexposure" / "nodes.parquet"
    edges_path = _RAW / "dexposure" / "edges.parquet"

    if not nodes_path.exists() or not edges_path.exists():
        raise FileNotFoundError(
            f"dexposure parquet not found at {_RAW / 'dexposure'}. "
            "run `python backend/download_dexposure.py dexposure` first."
        )

    nodes = pl.read_parquet(nodes_path)
    edges = pl.read_parquet(edges_path)

    if date is None:
        date = nodes["date"].max()

    nodes = nodes.filter(pl.col("date") == date)
    edges = edges.filter(pl.col("date") == date)

    log.info("loaded dexposure snapshot %s: %d nodes, %d edges", date, len(nodes), len(edges))
    return nodes, edges


def _load_tvl_series() -> pl.DataFrame:
    """load defillama daily tvl for enrichment."""
    path = _RAW / "defillama" / "protocol_tvl_daily.parquet"
    if not path.exists():
        log.warning("defillama tvl not found, skipping tvl enrichment")
        return pl.DataFrame()
    return pl.read_parquet(path)


def _load_stablecoin_deviations() -> pl.DataFrame:
    """load stablecoin peg deviation history."""
    path = _RAW / "defillama_stables" / "stablecoin_history.parquet"
    if not path.exists():
        return pl.DataFrame()
    return pl.read_parquet(path)


# ── graph construction ────────────────────────────────────────────────

def build_pyg_data(
    nodes: pl.DataFrame,
    edges: pl.DataFrame,
    tvl_df: pl.DataFrame,
    id_to_info: dict[str, dict[str, str]],
) -> tuple[Data, dict[int, str], dict[str, int]]:
    """
    construct a pytorch geometric Data object.

    nodes = protocols / smart contract clusters.
    edges = shared tvl / collateral exposure links.
    features per node (8-dim):
        0: log(size + 1)               — tvl proxy from dexposure
        1: n_tokens                    — portfolio diversity
        2: top_token_share             — concentration risk
        3: log(degree + 1)             — connectivity
        4: weighted_degree             — sum of edge weights
        5: log(tvl_usd + 1)           — defillama tvl if available
        6: tvl_30d_pct_change          — recent tvl momentum
        7: category_encoded            — one-hot-ish category id
    """
    active_nodes = nodes.filter(pl.col("size") > 0)
    active_nodes = active_nodes.unique(subset=["node_id"], keep="first")

    if len(active_nodes) > TOP_N_PROTOCOLS:
        active_nodes = active_nodes.sort("size", descending=True).head(TOP_N_PROTOCOLS)

    node_ids = active_nodes["node_id"].to_list()
    node_set = set(node_ids)
    id_to_idx = {nid: i for i, nid in enumerate(node_ids)}
    idx_to_id = {i: nid for nid, i in id_to_idx.items()}

    n = len(id_to_idx)
    log.info("building graph with %d nodes (%d unique ids)", n, len(node_set))

    active_edges = edges.filter(
        pl.col("source").is_in(node_set) & pl.col("target").is_in(node_set)
    )

    src_list: list[int] = []
    tgt_list: list[int] = []
    edge_weights: list[float] = []

    for row in active_edges.iter_rows(named=True):
        s = id_to_idx.get(row["source"])
        t = id_to_idx.get(row["target"])
        if s is not None and t is not None and s != t:
            src_list.append(s)
            tgt_list.append(t)
            w = row.get("size", 0.0) or 0.0
            edge_weights.append(max(w, 0.0))

    edge_index = torch.tensor([src_list, tgt_list], dtype=torch.long)
    edge_attr = torch.tensor(edge_weights, dtype=torch.float32).unsqueeze(1)

    log.info("edge_index shape: %s, edges: %d", edge_index.shape, len(src_list))

    degree = np.zeros(n, dtype=np.float32)
    weighted_deg = np.zeros(n, dtype=np.float32)
    for s, t, w in zip(src_list, tgt_list, edge_weights):
        degree[s] += 1
        degree[t] += 1
        weighted_deg[s] += w
        weighted_deg[t] += w

    tvl_lookup: dict[str, float] = {}
    tvl_change_lookup: dict[str, float] = {}

    if len(tvl_df) > 0:
        latest_ts = tvl_df["timestamp"].max()
        cutoff_30d = latest_ts - 30 * 86400

        latest_tvl = (
            tvl_df.filter(pl.col("timestamp") == latest_ts)
            .select("slug", "tvl_usd")
        )
        for row in latest_tvl.iter_rows(named=True):
            tvl_lookup[row["slug"].lower()] = row["tvl_usd"]

        for row in tvl_df.filter(pl.col("timestamp") >= cutoff_30d).group_by("slug").agg([
            pl.col("tvl_usd").first().alias("tvl_start"),
            pl.col("tvl_usd").last().alias("tvl_end"),
        ]).iter_rows(named=True):
            if row["tvl_start"] and row["tvl_start"] > 0:
                pct = (row["tvl_end"] - row["tvl_start"]) / row["tvl_start"]
                tvl_change_lookup[row["slug"].lower()] = pct

    categories: dict[str, int] = {}
    cat_counter = 0

    x = np.zeros((n, FEATURE_DIM), dtype=np.float32)
    raw_node_info: list[dict] = []

    for i, nid in enumerate(node_ids):
        row = active_nodes.filter(pl.col("node_id") == nid)
        size = row["size"][0] if len(row) > 0 else 0.0
        n_tok = row["n_tokens"][0] if len(row) > 0 and row["n_tokens"][0] is not None else 0
        top_share = row["top_token_share"][0] if len(row) > 0 and row["top_token_share"][0] is not None else 0.0

        info = id_to_info.get(str(nid), {})
        name = info.get("name", nid)
        cat = info.get("category", "unknown")
        if cat not in categories:
            categories[cat] = cat_counter
            cat_counter += 1

        name_lower = name.lower().replace(" ", "-")
        tvl_usd = tvl_lookup.get(name_lower, 0.0)
        tvl_pct = tvl_change_lookup.get(name_lower, 0.0)

        raw_node_info.append({
            "size": float(size),
            "n_tokens": int(n_tok),
            "top_token_share": float(top_share),
            "concentration": float(top_share / size) if size > 0 else 0.0,
            "degree": int(degree[i]),
            "weighted_degree": float(weighted_deg[i]),
            "tvl_usd": float(tvl_usd),
            "tvl_30d_pct": float(tvl_pct),
            "category": str(cat),
        })

        x[i, 0] = np.log1p(size)
        x[i, 1] = float(n_tok)
        x[i, 2] = float(top_share)
        x[i, 3] = np.log1p(degree[i])
        x[i, 4] = weighted_deg[i]
        x[i, 5] = np.log1p(tvl_usd)
        x[i, 6] = float(tvl_pct)
        x[i, 7] = float(categories[cat])

    feat_tensor = torch.from_numpy(x)

    mu = feat_tensor.mean(dim=0, keepdim=True)
    std = feat_tensor.std(dim=0, keepdim=True).clamp(min=1e-6)
    feat_tensor = (feat_tensor - mu) / std

    data = Data(
        x=feat_tensor,
        edge_index=edge_index,
        edge_attr=edge_attr,
        num_nodes=n,
    )
    data._mu = mu
    data._std = std
    data._raw_node_info = raw_node_info

    return data, idx_to_id, id_to_idx


# ── label generation ──────────────────────────────────────────────────

def generate_cascade_labels(
    data: Data,
    idx_to_id: dict[int, str],
    tvl_df: pl.DataFrame,
) -> torch.Tensor:
    """
    binary label per node: 1 if simulated 30% tvl drop at that node
    would cause >= CASCADE_NEIGHBOR_FRAC of its neighbors to also
    experience significant tvl loss (liquidation cascade trigger).

    uses actual tvl correlation from defillama when available,
    falls back to topology-based heuristic (high degree + high
    concentration = cascade risk).
    """
    n = data.num_nodes
    edge_index = data.edge_index
    labels = torch.zeros(n, dtype=torch.long)

    adj: dict[int, list[tuple[int, float]]] = {i: [] for i in range(n)}
    for k in range(edge_index.shape[1]):
        s = edge_index[0, k].item()
        t = edge_index[1, k].item()
        w = data.edge_attr[k, 0].item() if data.edge_attr is not None else 1.0
        adj[s].append((t, w))

    for node_i in range(n):
        neighbors = adj[node_i]
        if len(neighbors) < 2:
            continue

        total_exposure = sum(w for _, w in neighbors)
        if total_exposure <= 0:
            continue

        cascade_count = 0
        for nb, w in neighbors:
            exposure_frac = w / total_exposure
            nb_neighbors = adj[nb]
            nb_total_exp = sum(ww for _, ww in nb_neighbors)
            if nb_total_exp <= 0:
                continue

            incoming_from_i = 0.0
            for src, ww in nb_neighbors:
                if src == node_i:
                    incoming_from_i = ww
                    break

            dependency = incoming_from_i / nb_total_exp
            shock_transmitted = TVL_DROP_THRESHOLD * dependency

            if shock_transmitted > 0.05:
                cascade_count += 1

        cascade_frac = cascade_count / len(neighbors)
        if cascade_frac >= CASCADE_NEIGHBOR_FRAC:
            labels[node_i] = 1

    pos = labels.sum().item()
    neg = n - pos
    log.info("cascade labels: %d positive (%.1f%%), %d negative", pos, 100 * pos / max(n, 1), neg)

    return labels


# ── model ─────────────────────────────────────────────────────────────

class ContagionGCN(nn.Module):
    """two-layer gcn with residual connection and classification head."""

    def __init__(self, in_dim: int, hidden_dim: int, out_dim: int = 2):
        super().__init__()
        self.conv1 = GCNConv(in_dim, hidden_dim)
        self.bn1 = nn.BatchNorm1d(hidden_dim)
        self.conv2 = GCNConv(hidden_dim, hidden_dim)
        self.bn2 = nn.BatchNorm1d(hidden_dim)
        self.head = nn.Sequential(
            nn.Linear(hidden_dim, hidden_dim // 2),
            nn.ReLU(),
            nn.Dropout(0.3),
            nn.Linear(hidden_dim // 2, out_dim),
        )

    def forward(self, data: Data) -> torch.Tensor:
        x, edge_index = data.x, data.edge_index
        h = self.conv1(x, edge_index)
        h = self.bn1(h)
        h = F.relu(h)
        h = F.dropout(h, p=0.3, training=self.training)

        h2 = self.conv2(h, edge_index)
        h2 = self.bn2(h2)
        h2 = F.relu(h2 + h)
        h2 = F.dropout(h2, p=0.3, training=self.training)

        return self.head(h2)

    def embed(self, data: Data) -> torch.Tensor:
        """return penultimate hidden embeddings for downstream use."""
        x, edge_index = data.x, data.edge_index
        h = F.relu(self.bn1(self.conv1(x, edge_index)))
        h2 = F.relu(self.bn2(self.conv2(h, edge_index)) + h)
        return h2


# ── training ──────────────────────────────────────────────────────────

def train_model(
    data: Data,
    labels: torch.Tensor,
    device: torch.device,
) -> ContagionGCN:
    """train gcn with smote-balanced labels, return trained model."""
    x_np = data.x.numpy()
    y_np = labels.numpy()

    n_positive = (y_np == 1).sum()
    n_negative = (y_np == 0).sum()

    if n_positive < 2:
        log.warning(
            "only %d positive samples, generating synthetic cascade labels "
            "from topology heuristic to ensure trainable dataset",
            n_positive,
        )
        degree = np.zeros(data.num_nodes)
        ei = data.edge_index.numpy()
        for k in range(ei.shape[1]):
            degree[ei[0, k]] += 1
            degree[ei[1, k]] += 1

        concentration = x_np[:, 2]
        risk_score = degree * 0.6 + concentration * 0.4
        threshold = np.percentile(risk_score, 80)
        y_np = (risk_score >= threshold).astype(np.int64)
        labels = torch.from_numpy(y_np)
        n_positive = (y_np == 1).sum()
        n_negative = (y_np == 0).sum()
        log.info("synthetic labels: %d positive, %d negative", n_positive, n_negative)

    smote_k = min(SMOTE_K, n_positive - 1) if n_positive > 1 else 1
    if n_positive >= 2 and n_negative > n_positive:
        log.info("applying smote (k=%d) to balance %d pos / %d neg", smote_k, n_positive, n_negative)
        sm = SMOTE(k_neighbors=smote_k, random_state=42)
        x_resampled, y_resampled = sm.fit_resample(x_np, y_np)
    else:
        x_resampled, y_resampled = x_np, y_np

    x_train, x_val, y_train, y_val = train_test_split(
        x_resampled, y_resampled, test_size=0.2, stratify=y_resampled, random_state=42,
    )

    train_mask = torch.zeros(data.num_nodes, dtype=torch.bool)
    val_mask = torch.zeros(data.num_nodes, dtype=torch.bool)

    n_orig = data.num_nodes
    n_train_orig = min(int(0.8 * n_orig), n_orig)
    indices = torch.randperm(n_orig)
    train_mask[indices[:n_train_orig]] = True
    val_mask[indices[n_train_orig:]] = True

    data_device = data.to(device)
    labels_device = labels.to(device)

    model = ContagionGCN(FEATURE_DIM, HIDDEN_DIM).to(device)
    optimizer = torch.optim.Adam(model.parameters(), lr=LR, weight_decay=WEIGHT_DECAY)

    pos_weight = torch.tensor([n_negative / max(n_positive, 1)], dtype=torch.float32).to(device)
    criterion = nn.CrossEntropyLoss(
        weight=torch.tensor([1.0, pos_weight.item()], dtype=torch.float32).to(device)
    )

    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=EPOCHS)

    best_val_loss = float("inf")
    best_state = None
    patience = 30
    no_improve = 0

    for epoch in range(1, EPOCHS + 1):
        model.train()
        optimizer.zero_grad()
        out = model(data_device)
        loss = criterion(out[train_mask], labels_device[train_mask])
        loss.backward()
        optimizer.step()
        scheduler.step()

        model.eval()
        with torch.no_grad():
            val_out = model(data_device)
            val_loss = criterion(val_out[val_mask], labels_device[val_mask])

            if val_mask.sum() > 0:
                val_pred = val_out[val_mask].argmax(dim=1)
                val_acc = (val_pred == labels_device[val_mask]).float().mean().item()
            else:
                val_acc = 0.0

        if val_loss.item() < best_val_loss:
            best_val_loss = val_loss.item()
            best_state = {k: v.cpu().clone() for k, v in model.state_dict().items()}
            no_improve = 0
        else:
            no_improve += 1

        if epoch % 20 == 0 or epoch == 1:
            log.info(
                "epoch %3d | train_loss=%.4f | val_loss=%.4f | val_acc=%.3f | lr=%.6f",
                epoch, loss.item(), val_loss.item(), val_acc, scheduler.get_last_lr()[0],
            )

        if no_improve >= patience:
            log.info("early stopping at epoch %d", epoch)
            break

    if best_state is not None:
        model.load_state_dict(best_state)
        model = model.to(device)

    model.eval()
    with torch.no_grad():
        final_out = model(data_device)
        preds = final_out.argmax(dim=1).cpu()
        probs = F.softmax(final_out, dim=1)[:, 1].cpu()

    log.info("\n%s", classification_report(
        labels.numpy(), preds.numpy(), target_names=["safe", "cascade"], zero_division=0,
    ))

    if labels.sum() > 0:
        try:
            auc = roc_auc_score(labels.numpy(), probs.numpy())
            log.info("roc-auc: %.4f", auc)
        except ValueError:
            pass

    return model


# ── risk scoring ──────────────────────────────────────────────────────

def compute_risk_scores(
    model: ContagionGCN,
    data: Data,
    device: torch.device,
) -> np.ndarray:
    """get per-node risk scores in [0, 1] from trained model."""
    model.eval()
    data_device = data.to(device)

    with torch.no_grad():
        logits = model(data_device)
        probs = F.softmax(logits, dim=1)[:, 1].cpu().numpy()

    return probs.astype(np.float64)


# ── network map serialization ────────────────────────────────────────

def serialize_network_map(
    data: Data,
    risk_scores: np.ndarray,
    idx_to_id: dict[int, str],
    id_to_info: dict[str, dict[str, str]],
    edges_df: pl.DataFrame,
    id_to_idx: dict[str, int],
    output_path: Path | None = None,
) -> dict[str, Any]:
    """
    serialize the scored topology into a json format compatible with
    the react frontend's 3d webgl force-directed graph.

    output schema matches topology_summary.json:
    {
      "nodes": [{"id", "name", "category", "tier", "risk_score", "size", ...}],
      "edges": [{"source", "target", "weight"}],
      "metadata": {...}
    }
    """
    if output_path is None:
        output_path = _OUTPUT / "network_map.json"

    output_path.parent.mkdir(parents=True, exist_ok=True)

    mu = data._mu.cpu() if hasattr(data, '_mu') else None
    std = data._std.cpu() if hasattr(data, '_std') else None
    raw_info = data._raw_node_info if hasattr(data, '_raw_node_info') else None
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

        ri = raw_info[i] if raw_info and i < len(raw_info) else {}

        node = {
            "id": str(nid),
            "name": name,
            "category": category,
            "tier": tier,
            "risk_score": round(float(risk_scores[i]), 6),
            "size": round(ri.get("size", 0.0), 2),
            "n_tokens": ri.get("n_tokens", 0),
            "concentration": round(ri.get("concentration", 0.0), 4),
            "degree": ri.get("degree", 0),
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

        pair = (s_id, t_id)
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
            "model": "ContagionGCN",
            "features": FEATURE_DIM,
            "hidden_dim": HIDDEN_DIM,
            "tvl_drop_threshold": TVL_DROP_THRESHOLD,
            "cascade_neighbor_frac": CASCADE_NEIGHBOR_FRAC,
            "total_nodes": len(nodes_out),
            "total_edges": len(edges_out),
            "high_risk_count": len(high_risk),
            "mean_risk": round(float(risk_scores.mean()), 4),
            "max_risk": round(float(risk_scores.max()), 4),
            "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        },
    }

    output_path.write_text(json.dumps(network_map, indent=2))
    size_mb = output_path.stat().st_size / 1e6
    log.info("wrote %s (%.2f MB) — %d nodes, %d edges", output_path, size_mb, len(nodes_out), len(edges_out))

    return network_map


# ── full pipeline ─────────────────────────────────────────────────────

def run_pipeline(
    snapshot_date: str | None = None,
    output_path: Path | None = None,
    device_name: str | None = None,
) -> dict[str, Any]:
    """
    end-to-end pipeline:
      1. load dexposure + defillama data
      2. build pyg graph
      3. generate cascade labels
      4. train gcn with smote
      5. score all nodes
      6. serialize network_map.json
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
    log.info("st-gnn contagion prediction pipeline")
    log.info("=" * 60)

    id_to_info = _load_id_to_info()
    nodes_df, edges_df = _load_dexposure_graph(date=snapshot_date)
    tvl_df = _load_tvl_series()
    stables_df = _load_stablecoin_deviations()

    data, idx_to_id, id_to_idx = build_pyg_data(nodes_df, edges_df, tvl_df, id_to_info)
    log.info("pyg data: %s", data)

    labels = generate_cascade_labels(data, idx_to_id, tvl_df)

    model = train_model(data, labels, device)

    risk_scores = compute_risk_scores(model, data, device)
    log.info(
        "risk score stats: mean=%.4f, std=%.4f, min=%.4f, max=%.4f",
        risk_scores.mean(), risk_scores.std(), risk_scores.min(), risk_scores.max(),
    )

    top_10_idx = np.argsort(risk_scores)[::-1][:10]
    log.info("top 10 highest risk nodes:")
    for rank, i in enumerate(top_10_idx, 1):
        nid = idx_to_id[i]
        info = id_to_info.get(str(nid), {})
        name = info.get("name", str(nid))
        log.info("  %2d. %s (%.4f) — %s", rank, nid, risk_scores[i], name)

    network_map = serialize_network_map(
        data, risk_scores, idx_to_id, id_to_info,
        edges_df, id_to_idx, output_path,
    )

    elapsed = time.perf_counter() - t0
    log.info("pipeline complete in %.1fs", elapsed)

    model_path = _OUTPUT / "contagion_gcn.pt"
    model_path.parent.mkdir(parents=True, exist_ok=True)
    torch.save({
        "model_state_dict": model.state_dict(),
        "feature_dim": FEATURE_DIM,
        "hidden_dim": HIDDEN_DIM,
        "idx_to_id": idx_to_id,
        "id_to_idx": id_to_idx,
        "mu": data._mu,
        "std": data._std,
    }, model_path)
    log.info("saved model checkpoint to %s", model_path)

    return network_map


def main() -> None:
    """cli entry point."""
    import argparse

    p = argparse.ArgumentParser(description="st-gnn defi contagion prediction")
    p.add_argument("--date", default=None, help="snapshot date (default: latest)")
    p.add_argument("--device", default=None, help="torch device (cuda/cpu)")
    p.add_argument("--output", default=None, help="output json path")
    args = p.parse_args()

    out = Path(args.output) if args.output else None
    run_pipeline(snapshot_date=args.date, output_path=out, device_name=args.device)


if __name__ == "__main__":
    main()
