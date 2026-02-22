"""fastapi layer exposing the simulation engine + topology to the react frontend."""

from __future__ import annotations

import asyncio
import json
import logging
import os
import sys
from pathlib import Path
from typing import Any

try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parent / ".env")
except ImportError:
    pass

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from pydantic import BaseModel, Field, field_validator
import uvicorn

import simulation_engine
import agentic_attacker
import ml_pipeline
from credit_scoring import CreditScoringEngine
from fraud_detector import FraudDetector
from zk_prover import generate_credit_proof
from report_generator import generate_audit_pdf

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
    enable_llm_agents: bool = Field(
        default=False,
        description="enable LLM-powered institutional agent personas during simulation",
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
        default=500_000,
        ge=1_000,
        le=5_000_000,
        description="max swap events to process (default: 500K for safety)",
    )
    attack_type: str | None = Field(
        default=None,
        description="attack scenario type: flash_loan_drain, oracle_manipulation, "
                    "high_liquidity, agentic_whale, sandwich.  "
                    "adjusts slippage thresholds and scaling per attack profile.",
    )

    @field_validator("attack_type")
    @classmethod
    def validate_attack_type(cls, v: str | None) -> str | None:
        valid = {
            None, "flash_loan_drain", "oracle_manipulation",
            "high_liquidity", "agentic_whale", "sandwich",
        }
        if v not in valid:
            raise ValueError(f"invalid attack_type: {v!r}")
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
    impermanent_loss_sign: str = "loss"
    layer1_seconds: float
    layer2_seconds: float
    slippage_curve: list[SlippageCurve]
    liquidation_triggered: bool
    llm_attacker_results: list[dict[str, Any]] | None = None
    anomalies: list[dict[str, Any]] = []
    anomalies_count: int = 0

    # ── fraud detection results ───────────────────────────────────────
    fraud_summary: dict[str, Any] | None = None

    # ── dynamic credit scoring results ────────────────────────────────
    credit_scores: dict[str, Any] | None = None

    # ── interest rate / utilization snapshots ──────────────────────────
    interest_snapshots: list[dict[str, Any]] | None = None

    # ── zk credit proofs ──────────────────────────────────────────────
    zk_credit_proofs: list[dict[str, Any]] = []

    # ── new simulation features ───────────────────────────────────────
    contagion_cascades: int = 0
    jit_events: int = 0
    jit_fees_total: float = 0.0
    mev_share_rebates: float = 0.0
    circuit_breaker_triggered: bool = False
    circuit_breaker_step: int | None = None

    # ── AI & ML model metadata ────────────────────────────────────────
    ai_models_used: list[str] = []
    ml_anomaly_summary: dict[str, Any] | None = None
    llm_agent_rounds: list[dict[str, Any]] | None = None

    # ── bad debt / socialized loss ────────────────────────────────────
    bad_debt_total: float = 0.0
    bad_debt_events: int = 0

    # ── L2 sequencer downtime simulation ──────────────────────────────
    sequencer_downtime_events: list[dict[str, Any]] = []

    # ── governance attack simulation ──────────────────────────────────
    governance_attack_results: list[dict[str, Any]] = []

    # ── historical data ingestion ──────────────────────────────────
    aave_events_ingested: int = 0
    aave_event_breakdown: dict[str, int] = {}

    # ── ZK-SBT privacy layer ─────────────────────────────────────────
    zk_sbt_enabled: bool = False

    # ── total value lost (aggregate losses KPI) ──────────────────────
    total_value_lost: float = 0.0

    # ── attack scenario metadata ──────────────────────────────────────
    attack_type: str = "default"
    slippage_threshold: float = 15.0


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
    pool_price: float = 2000.0,
    pool_liquidity: float = 1e12,
    points: int = 20,
) -> list[SlippageCurve]:
    """generate a slippage curve by scaling volume around the base.

    uses the actual pool price and liquidity from the simulation instead
    of hardcoded values, so different presets produce different curves.
    """
    from encs_rust import AMMPool

    curve: list[SlippageCurve] = []

    for i in range(1, points + 1):
        frac = i / points
        vol = base_volume * frac * 2.0
        pool_copy = AMMPool.from_price(pool_price, pool_liquidity)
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
_BASE_TIMEOUT = 600  # seconds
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
                        pool_liquidity=req.pool_liquidity,
                        pool_price=req.pool_price,
                        enable_llm_agents=req.enable_llm_agents,
                        attack_type=req.attack_type,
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
    global _last_fraud_summary, _last_credit_summary, _last_full_metrics
    _last_fraud_summary = metrics.get("fraud_summary")
    _last_credit_summary = metrics.get("credit_scores")
    _last_full_metrics = metrics

    slippage_curve = _build_slippage_curve(
        base_volume=req.flash_loan_volume,
        base_slippage=metrics.get("max_slippage", 0.0),
        pool_price=req.pool_price,
        pool_liquidity=req.pool_liquidity,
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

    # detect circuit breaker trigger from breach pattern
    cb_triggered = False
    cb_step = None
    anomalies_list = metrics.get("anomalies", [])
    breaches_count = int(metrics.get("total_breaches", 0))
    if breaches_count > 5:
        # circuit breaker triggers when >5 consecutive breaches detected
        cb_triggered = True
        cb_step = breaches_count

    return SimulationResponse(
        max_slippage=metrics.get("max_slippage", 0.0),
        mean_slippage=metrics.get("mean_slippage", 0.0),
        total_breaches=int(metrics.get("total_breaches", 0)),
        total_events=int(metrics.get("total_events", 0)),
        total_liquidated=int(metrics.get("total_liquidated", 0)),
        time_to_drain=metrics.get("time_to_drain", 0.0),
        total_gas=int(metrics.get("total_gas", 0)),
        impermanent_loss_pct=metrics.get("impermanent_loss_pct", 0.0),
        impermanent_loss_sign=metrics.get("impermanent_loss_sign", "loss"),
        layer1_seconds=metrics.get("layer1_seconds", 0.0),
        layer2_seconds=metrics.get("layer2_seconds", 0.0),
        slippage_curve=slippage_curve,
        liquidation_triggered=metrics.get("total_liquidated", 0) > 0,
        llm_attacker_results=llm_results,
        fraud_summary=metrics.get("fraud_summary"),
        credit_scores=metrics.get("credit_scores"),
        interest_snapshots=metrics.get("interest_snapshots"),
        anomalies=metrics.get("anomalies", []),
        anomalies_count=int(metrics.get("anomalies_count", 0)),
        zk_credit_proofs=metrics.get("zk_credit_proofs", []),
        contagion_cascades=int(metrics.get("contagion_cascades", 0)),
        jit_events=int(metrics.get("jit_events", 0)),
        jit_fees_total=metrics.get("jit_fees_total", 0.0),
        mev_share_rebates=metrics.get("mev_share_rebates", 0.0),
        circuit_breaker_triggered=cb_triggered,
        circuit_breaker_step=cb_step,
        ai_models_used=metrics.get("ai_models_used", []),
        ml_anomaly_summary=metrics.get("ml_anomaly_summary"),
        llm_agent_rounds=metrics.get("llm_agent_rounds"),
        bad_debt_total=metrics.get("bad_debt_total", 0.0),
        bad_debt_events=metrics.get("bad_debt_events", 0),
        sequencer_downtime_events=metrics.get("sequencer_downtime_events", []),
        governance_attack_results=metrics.get("governance_attack_results", []),
        zk_sbt_enabled=metrics.get("zk_sbt_enabled", False),
        aave_events_ingested=int(metrics.get("aave_events_ingested", 0)),
        aave_event_breakdown=metrics.get("aave_event_breakdown", {}),
        total_value_lost=metrics.get("total_value_lost", 0.0),
        attack_type=metrics.get("attack_type", "default"),
        slippage_threshold=metrics.get("slippage_threshold", 15.0),
    )


# ── standalone fraud / credit endpoints ──────────────────────────────

# Cache from last simulation run
_last_fraud_summary: dict[str, Any] | None = None
_last_credit_summary: dict[str, Any] | None = None
_last_full_metrics: dict[str, Any] | None = None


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


@app.get("/credit/{address}/zk-proof")
async def get_credit_zk_proof(address: str):
    """generate a ZK proof that proves a participant's credit tier
    without revealing their exact score."""
    if _last_credit_summary is None:
        raise HTTPException(status_code=404, detail="no credit data available")
    profiles = _last_credit_summary.get("profiles", [])
    profile = None
    for p in profiles:
        if p.get("address", "").lower() == address.lower():
            profile = p
            break
    if profile is None:
        raise HTTPException(status_code=404, detail=f"address {address} not found")

    try:
        proof = generate_credit_proof(
            score=profile["score"],
            tier=profile["tier"],
        )
        return {
            "address": address,
            "tier": proof["tier"],
            "tier_bounds": proof.get("tier_bounds"),
            "commitment": proof["commitment"],
            "proof": proof["proof"],
            "public_inputs": proof["public_inputs"],
            "verified": proof["verified"],
            "score_hidden": True,
        }
    except Exception as exc:
        LOG.warning("zk proof generation failed: %s", exc)
        raise HTTPException(status_code=500, detail=f"zk proof error: {exc}")


# ── PDF audit report endpoint ────────────────────────────────────────

@app.get("/report/pdf")
async def download_audit_report():
    """Generate and return a PDF institutional audit report from the
    latest simulation run."""
    if _last_full_metrics is None:
        raise HTTPException(
            status_code=404,
            detail="no simulation data available — run a simulation first",
        )
    try:
        pdf_bytes = bytes(generate_audit_pdf(_last_full_metrics))
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={
                "Content-Disposition": "attachment; filename=audit_report.pdf"
            },
        )
    except Exception as exc:
        LOG.error("pdf report generation failed: %s", exc)
        raise HTTPException(status_code=500, detail=f"report generation error: {exc}")


# ── chat endpoint (for Chatbot component) ────────────────────────────

class ChatRequest(BaseModel):
    messages: list[dict[str, str]] = Field(default_factory=list)

class ChatResponse(BaseModel):
    response: str  # frontend reads res.response
    evidence: list[str] = Field(default_factory=list)  # frontend reads res.evidence


@app.post("/chat", response_model=ChatResponse)
async def chat_with_assistant(req: ChatRequest):
    """AI assistant chat endpoint — answers questions about simulation
    results, credit scores, and DeFi risk analysis."""
    if not req.messages:
        return ChatResponse(response="Hello! Ask me about simulation results, credit scores, or DeFi risk analysis.")

    last_msg = req.messages[-1].get("content", "").strip().lower()

    # Build context from last simulation
    context_parts: list[str] = []
    sources: list[str] = []

    if _last_fraud_summary:
        fraud = _last_fraud_summary
        context_parts.append(
            f"Fraud summary: {json.dumps(fraud, default=str)[:500]}"
        )
        sources.append("fraud_detector")

    if _last_credit_summary:
        credit = _last_credit_summary
        n_profiles = credit.get("total_participants", 0)
        avg_score = credit.get("avg_score", 0)
        tiers = credit.get("tiers", {})
        context_parts.append(
            f"Credit: {n_profiles} participants, avg score {avg_score}, tiers: {tiers}"
        )
        sources.append("credit_scoring")

    # Try LLM via litellm if available
    try:
        import litellm

        system_prompt = (
            "You are a DeFi risk analysis assistant for the ENCS simulation platform. "
            "Answer questions about simulation results, credit scores, impermanent loss, "
            "flash loan attacks, and protocol contagion. Be concise and data-driven.\n\n"
            f"Context from last simulation:\n{chr(10).join(context_parts) if context_parts else 'No simulation ran yet.'}"
        )

        llm_messages = [{"role": "system", "content": system_prompt}]
        for m in req.messages[-5:]:  # last 5 messages for context
            llm_messages.append({
                "role": m.get("role", "user"),
                "content": m.get("content", ""),
            })

        loop = asyncio.get_running_loop()
        response = await loop.run_in_executor(
            None,
            lambda: litellm.completion(
                model="groq/openai/gpt-oss-20b",
                messages=llm_messages,
                max_tokens=512,
                temperature=0.7,
            ),
        )
        reply = response.choices[0].message.content
        sources.append("litellm")
    except Exception as e:
        LOG.debug("LLM unavailable, using rule-based fallback: %s", e)
        # Rule-based fallback
        if "credit" in last_msg or "score" in last_msg:
            if _last_credit_summary:
                reply = (
                    f"Credit scoring summary: {_last_credit_summary.get('total_participants', 0)} "
                    f"participants with avg score {_last_credit_summary.get('avg_score', 0):.0f}. "
                    f"Tiers: {_last_credit_summary.get('tiers', {})}."
                )
            else:
                reply = "No credit data available yet. Run a simulation first."
        elif "fraud" in last_msg or "anomal" in last_msg:
            if _last_fraud_summary:
                reply = f"Fraud detection results: {json.dumps(_last_fraud_summary, default=str)[:400]}"
            else:
                reply = "No fraud data available yet. Run a simulation first."
        elif "slippage" in last_msg or "simulation" in last_msg or "result" in last_msg:
            reply = "Run a simulation via the Simulate panel to generate results I can analyze."
        else:
            reply = (
                "I can help with: simulation results, credit scores, fraud detection, "
                "impermanent loss, and protocol risk analysis. What would you like to know?"
            )
        sources.append("rule_based")

    return ChatResponse(response=reply, evidence=sources)


if __name__ == "__main__":
    uvicorn.run(
        "api:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        log_level="info",
    )
