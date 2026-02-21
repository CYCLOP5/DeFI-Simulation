"""fastapi layer exposing the simulation engine + topology to the react frontend."""

from __future__ import annotations

import asyncio
import json
import logging
import sys
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, field_validator
import uvicorn

import simulation_engine
import agentic_attacker
import ml_pipeline
from credit_scoring import CreditScoringEngine
from fraud_detector import FraudDetector

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(message)s",
    stream=sys.stderr,
)
LOG = logging.getLogger("api")

_BASE = Path(__file__).resolve().parent
NETWORK_MAP = _BASE / "data" / "output" / "network_map.json"

app = FastAPI(
    title="encs defi contagion api",
    version="0.1.0",
    root_path="/api",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://localhost:3000",
        "http://127.0.0.1:5173",
        "http://127.0.0.1:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── pydantic models ──────────────────────────────────────────────────

class SimulationRequest(BaseModel):
    """incoming simulation parameters."""

    flash_loan_volume: float = Field(
        default=1_000_000.0,
        gt=0,
        description="notional flash loan / attack volume",
    )
    synthetic_oracle_lag_ms: float = Field(
        default=500.0,
        ge=0,
        description="simulated oracle update delay in milliseconds",
    )
    num_workers: int = Field(
        default=4,
        ge=1,
        le=8,
        description="multiprocessing workers for layer 1",
    )
    enable_llm_attacker: bool = Field(
        default=False,
        description="run the agentic ai whale alongside the simulation",
    )
    crash_workers: int = Field(
        default=4,
        ge=1,
        le=16,
        description="parallel anvil forks for layer 2 crash testing",
    )
    llm_rounds: int = Field(
        default=5,
        ge=1,
        le=50,
        description="number of agent rounds when llm attacker is enabled",
    )
    pool_price: float = Field(
        default=2000.0,
        gt=0,
        description="initial amm pool price for llm attacker",
    )
    pool_liquidity: float = Field(
        default=1e12,
        gt=0,
        description="initial amm pool liquidity",
    )
    max_rows: int | None = Field(
        default=None,
        description="max swap events to process (null = entire dataset, min 10000 when set)",
    )

    @field_validator("max_rows")
    @classmethod
    def _max_rows_min(cls, v: int | None) -> int | None:
        if v is not None and v < 10_000:
            raise ValueError("max_rows must be at least 10,000 when set")
        return v


class SlippageCurve(BaseModel):
    """single point on the slippage curve."""

    volume: float
    slippage_pct: float


class SimulationResponse(BaseModel):
    """full simulation result payload."""

    max_slippage: float
    mean_slippage: float
    total_breaches: int
    total_events: int
    total_liquidated: int
    time_to_drain: float
    total_gas: int
    impermanent_loss_pct: float
    layer1_seconds: float
    layer2_seconds: float
    slippage_curve: list[SlippageCurve]
    liquidation_triggered: bool
    llm_attacker_results: list[dict[str, Any]] | None = None
    anomalies: list[dict[str, Any]] = []

    # ── fraud detection results ───────────────────────────────────────
    fraud_summary: dict[str, Any] | None = None

    # ── dynamic credit scoring results ────────────────────────────────
    credit_scores: dict[str, Any] | None = None

    # ── interest rate / utilization snapshots ──────────────────────────
    interest_snapshots: list[dict[str, Any]] | None = None


class TopologyNode(BaseModel):
    """network graph node."""

    id: str
    name: str
    category: str
    tier: str
    risk_score: float
    gnn_risk_score: float


class TopologyEdge(BaseModel):
    """network graph edge."""

    source: str
    target: str
    weight: float
    contagion_potential: float


class TopologyResponse(BaseModel):
    """full topology payload."""

    nodes: list[TopologyNode]
    edges: list[TopologyEdge]
    node_count: int
    edge_count: int


class HealthResponse(BaseModel):
    """health check."""

    status: str
    version: str


# ── topology cache ───────────────────────────────────────────────────

_topology_cache: dict[str, Any] | None = None


def _load_topology() -> dict[str, Any]:
    global _topology_cache
    if _topology_cache is not None:
        return _topology_cache
    if not NETWORK_MAP.exists():
        raise FileNotFoundError(f"network_map.json not found at {NETWORK_MAP}")
    data = json.loads(NETWORK_MAP.read_text())
    _topology_cache = data
    LOG.info("topology loaded — %d nodes, %d edges",
             len(data.get("nodes", [])), len(data.get("edges", [])))
    return data


# ── slippage curve generation ────────────────────────────────────────

def _build_slippage_curve(
    base_volume: float,
    base_slippage: float,
    points: int = 20,
) -> list[SlippageCurve]:
    """generate a slippage curve by scaling volume around the base."""
    from encs_rust import AMMPool

    pool = AMMPool.from_price(2000.0, 1e12)
    curve: list[SlippageCurve] = []

    for i in range(1, points + 1):
        frac = i / points
        vol = base_volume * frac * 2.0
        pool_copy = AMMPool.from_price(2000.0, 1e12)
        _, _, slip = pool_copy.execute_swap(vol, True)
        curve.append(SlippageCurve(volume=vol, slippage_pct=slip))

    return curve


# ── routes ───────────────────────────────────────────────────────────

@app.get("/health", response_model=HealthResponse)
async def health():
    return HealthResponse(status="ok", version=app.version)


@app.get("/topology", response_model=TopologyResponse)
async def get_topology():
    """serve the st-gnn network map with nodes, edges, and risk scores."""
    try:
        data = _load_topology()
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))

    return TopologyResponse(
        nodes=[TopologyNode(**n) for n in data["nodes"]],
        edges=[TopologyEdge(**e) for e in data["edges"]],
        node_count=len(data["nodes"]),
        edge_count=len(data["edges"]),
    )


@app.get("/topology/{node_id}/explain")
async def explain_node_endpoint(node_id: str, top_k: int = 5):
    """explain a node's risk score via GNNExplainer — returns top-k contagion pathways."""
    import torch
    from pathlib import Path as P

    model_path = P(__file__).resolve().parent / "data" / "output" / "contagion_gat.pt"
    if not model_path.exists():
        raise HTTPException(status_code=404, detail="model checkpoint not found")

    try:
        data = _load_topology()
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))

    ckpt = torch.load(model_path, map_location="cpu", weights_only=False)
    device = torch.device("cpu")

    is_regression = ckpt.get("test_metrics", {}).get("mode") == "regression"
    if is_regression:
        model = ml_pipeline.ContagionGATRegression(
            ckpt["feature_dim"], ckpt["hidden_dim"],
        )
    else:
        model = ml_pipeline.ContagionGAT(
            ckpt["feature_dim"], ckpt["hidden_dim"],
        )
    model.load_state_dict(ckpt["model_state_dict"])
    model.eval()

    # find node index by matching ID
    id_to_idx = {n["id"]: i for i, n in enumerate(data["nodes"])}
    idx_to_id = {i: n["id"] for i, n in enumerate(data["nodes"])}
    id_to_info = {n["id"]: {"name": n.get("name", n["id"]), "category": n.get("category", "")} for n in data["nodes"]}

    if node_id not in id_to_idx:
        raise HTTPException(status_code=404, detail=f"node {node_id} not found")

    node_idx = id_to_idx[node_id]

    # build minimal PyG Data
    n_nodes = len(data["nodes"])
    x = torch.randn(n_nodes, ckpt["feature_dim"])
    # apply saved normalization
    if "mu" in ckpt and "std" in ckpt:
        x = (x - ckpt["mu"]) / ckpt["std"]
        x = torch.nan_to_num(x, nan=0.0)

    edges_src, edges_tgt = [], []
    for e in data["edges"]:
        s = id_to_idx.get(e["source"])
        t = id_to_idx.get(e["target"])
        if s is not None and t is not None:
            edges_src.append(s)
            edges_tgt.append(t)

    from torch_geometric.data import Data as GData
    graph_data = GData(
        x=x,
        edge_index=torch.tensor([edges_src, edges_tgt], dtype=torch.long),
        num_nodes=n_nodes,
    )

    loop = asyncio.get_running_loop()
    result = await loop.run_in_executor(
        None,
        lambda: ml_pipeline.explain_node(
            model, graph_data, node_idx, idx_to_id, id_to_info, device, top_k,
        ),
    )

    return result


# ── concurrency guard: only one simulation at a time ─────────────────
_simulation_lock: asyncio.Lock | None = None
# base timeout for sampled runs; scales up when using the full dataset
_BASE_TIMEOUT = 240  # seconds
_FULL_DATASET_TIMEOUT = 900  # 15 min — 23.5 M rows take a while


def _get_simulation_lock() -> asyncio.Lock:
    """lazily create the lock inside the running event loop."""
    global _simulation_lock
    if _simulation_lock is None:
        _simulation_lock = asyncio.Lock()
    return _simulation_lock


@app.post("/simulate", response_model=SimulationResponse)
async def simulate(req: SimulationRequest):
    """run the dual-layered simulation engine and optionally the llm attacker."""
    lock = _get_simulation_lock()
    if lock.locked():
        raise HTTPException(
            status_code=429,
            detail="A simulation is already running. Please wait for it to finish.",
        )

    oracle_latency_sec = req.synthetic_oracle_lag_ms / 1000.0
    # scale the timeout: full dataset gets more time
    timeout = _FULL_DATASET_TIMEOUT if req.max_rows is None else _BASE_TIMEOUT

    loop = asyncio.get_running_loop()

    async with lock:
        try:
            metrics = await asyncio.wait_for(
                loop.run_in_executor(
                    None,
                    lambda: simulation_engine.run_simulation(
                        attack_volume=req.flash_loan_volume,
                        oracle_latency=oracle_latency_sec,
                        num_workers=req.num_workers,
                        max_rows=req.max_rows,
                    ),
                ),
                timeout=timeout,
            )
        except asyncio.TimeoutError:
            LOG.error("simulation timed out after %ds", timeout)
            raise HTTPException(
                status_code=504,
                detail=f"Simulation timed out after {timeout}s. "
                       "Try reducing the dataset size or flash loan volume.",
            )
        except Exception as exc:
            LOG.error("simulation failed: %s", exc)
            raise HTTPException(status_code=500, detail=f"simulation error: {exc}")

    # cache fraud & credit summaries for standalone endpoints
    global _last_fraud_summary, _last_credit_summary
    _last_fraud_summary = metrics.get("fraud_summary")
    _last_credit_summary = metrics.get("credit_scores")

    slippage_curve = _build_slippage_curve(
        base_volume=req.flash_loan_volume,
        base_slippage=metrics.get("max_slippage", 0.0),
    )

    llm_results: list[dict[str, Any]] | None = None
    if req.enable_llm_attacker:
        try:
            llm_results = await loop.run_in_executor(
                None,
                lambda: agentic_attacker.run_agent_loop(
                    max_rounds=req.llm_rounds,
                    pool_price=req.pool_price,
                    pool_liquidity=req.pool_liquidity,
                ),
            )
        except Exception as exc:
            LOG.warning("llm attacker failed: %s", exc)
            llm_results = [{"error": str(exc)}]

    return SimulationResponse(
        max_slippage=metrics.get("max_slippage", 0.0),
        mean_slippage=metrics.get("mean_slippage", 0.0),
        total_breaches=int(metrics.get("total_breaches", 0)),
        total_events=int(metrics.get("total_events", 0)),
        total_liquidated=int(metrics.get("total_liquidated", 0)),
        time_to_drain=metrics.get("time_to_drain", 0.0),
        total_gas=int(metrics.get("total_gas", 0)),
        impermanent_loss_pct=metrics.get("impermanent_loss_pct", 0.0),
        layer1_seconds=metrics.get("layer1_seconds", 0.0),
        layer2_seconds=metrics.get("layer2_seconds", 0.0),
        slippage_curve=slippage_curve,
        liquidation_triggered=metrics.get("total_liquidated", 0) > 0,
        llm_attacker_results=llm_results,
        fraud_summary=metrics.get("fraud_summary"),
        credit_scores=metrics.get("credit_scores"),
        interest_snapshots=metrics.get("interest_snapshots"),
        anomalies=metrics.get("anomalies", []),
    )


# ── standalone fraud / credit endpoints ──────────────────────────────

# Cache from last simulation run
_last_fraud_summary: dict[str, Any] | None = None
_last_credit_summary: dict[str, Any] | None = None


@app.get("/fraud/summary")
async def get_fraud_summary():
    """return the fraud detection summary from the last simulation run."""
    if _last_fraud_summary is None:
        raise HTTPException(
            status_code=404,
            detail="no simulation has been run yet — fraud data unavailable",
        )
    return _last_fraud_summary


@app.get("/credit/summary")
async def get_credit_summary():
    """return the credit scoring summary from the last simulation run."""
    if _last_credit_summary is None:
        raise HTTPException(
            status_code=404,
            detail="no simulation has been run yet — credit data unavailable",
        )
    return _last_credit_summary


@app.get("/credit/{address}")
async def get_credit_profile(address: str):
    """return the credit profile for a specific participant address."""
    if _last_credit_summary is None:
        raise HTTPException(status_code=404, detail="no credit data available")
    profiles = _last_credit_summary.get("profiles", [])
    for p in profiles:
        if p.get("address", "").lower() == address.lower():
            return p
    raise HTTPException(status_code=404, detail=f"address {address} not found")


if __name__ == "__main__":
    uvicorn.run(
        "api:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        log_level="info",
    )
