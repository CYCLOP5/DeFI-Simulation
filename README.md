<p align="center">
  <img src="https://img.shields.io/badge/Rust-000000?logo=rust&logoColor=white" />
  <img src="https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white" />
  <img src="https://img.shields.io/badge/Solidity-^0.8.24-363636?logo=solidity&logoColor=white" />
  <img src="https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black" />
  <img src="https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white" />
  <img src="https://img.shields.io/badge/Foundry-Forge%20%2B%20Anvil-orange" />
  <img src="https://img.shields.io/badge/ZK-Groth16%20%2B%20Circom-blueviolet" />
  <img src="https://img.shields.io/badge/fpdf2-Themed%20PDF%20%2B%20Markdown-green" />
  <img src="https://img.shields.io/badge/License-MIT-blue" />
</p>

# Rust-eze — DeFi Risk & Liquidity Simulation Lab

> **Final Release — February 2026**

A full-stack adversarial simulation platform that stress-tests DeFi protocols against flash-loan exploits, oracle manipulation, and LLM-driven MEV attacks. The engine replays real on-chain data through a Rust-compiled concentrated-liquidity AMM core with multi-tick crossing, triggers on-chain liquidations on a local Anvil blockchain with compound interest accrual and circuit breakers, trains Graph Attention Networks on 283 weeks of historical DeFi topology data to predict contagion cascades, and protects order flow and credit scores with Groth16 zero-knowledge proofs. A full derivatives suite (perpetual futures with funding rates, options with Black-Scholes pricing) extends the on-chain attack surface, while JIT liquidity provision and MEV-Share rebate mechanisms model real-world Ethereum block-building dynamics. A themed PDF report generator with LLM-powered AI Insight commentary (Groq `gpt-oss-20b`) produces institutional-grade audit documents with a companion debug Markdown file from every simulation run.

> **Team LowerTaperFade — Spit Hack 2026**

---

## Table of Contents

- [System Architecture](#system-architecture)
- [Tech Stack](#tech-stack)
- [Project Structure](#project-structure)
- [Simulation Engine](#simulation-engine)
  - [Layer 1 — Wind Tunnel (Rust AMM)](#layer-1--wind-tunnel-rust-amm)
  - [Layer 2 — Crash Test (On-Chain)](#layer-2--crash-test-on-chain)
  - [Layer 3 — Scoring & Anomaly Detection](#layer-3--scoring--anomaly-detection)
  - [Agent Archetypes](#agent-archetypes)
  - [Cross-Protocol Contagion](#cross-protocol-contagion)
- [Smart Contracts](#smart-contracts)
- [Zero-Knowledge Proofs](#zero-knowledge-proofs)
- [Machine Learning Pipeline](#machine-learning-pipeline)
- [Fraud Detection](#fraud-detection)
- [Credit Scoring](#credit-scoring)
- [Agentic Attacker (LLM-MEV Bot)](#agentic-attacker-llm-mev-bot)
- [PDF & Markdown Report Generator](#pdf--markdown-report-generator)
- [ETL Pipeline](#etl-pipeline)
- [API Reference](#api-reference)
- [Frontend](#frontend)
- [Data Sources](#data-sources)
- [Getting Started](#getting-started)
- [Memory Safety & Performance](#memory-safety--performance)
- [Running Tests](#running-tests)
- [Environment Variables](#environment-variables)
- [License](#license)

---

## System Architecture

```
┌──────────────────────────────────────────────────────────────────────────────┐
│                                                                              │
│   Frontend  (React 19 · Vite 6 · Tailwind 4 · Three.js · Recharts)          │
│   ├── Landing            hero globe, platform stats, feature cards           │
│   ├── Simulation         flash loan / oracle / LLM attacker controls         │
│   │   ├── Slippage & IL charts  (V3 concentrated-liquidity IL)               │
│   │   ├── Credit score profiles (tier + multiplier + ZK-Verified badges)  │
│   │   ├── Interest snapshots    (utilization + rate timeline)                │
│   │   ├── Advanced metrics      (contagion · JIT · MEV-Share)                │
│   │   ├── Governance attacks    (vote hijacking · short-window surprise)     │
│   │   ├── Sequencer downtime    (L2 offline · cascade liquidations)         │
│   │   └── Detailed analysis     (per-agent heatmaps, event logs)             │
│   ├── 3D Network Graph   GNN-risk-colored protocol topology (force-graph)    │
│   ├── Protocol Explorer  sortable table with risk badges (TanStack Table)    │
│   ├── Benchmarking       side-by-side scenario comparison (pre-computed)     │
│   ├── Methodology        mathematical foundations (KaTeX rendering)          │
│   └── Terminology        41-term DeFi glossary                               │
│   └── How To Use         simulation parameter guide + preset scenarios       │
│                                                                              │
├────────────────────── HTTP / JSON ───────────────────────────────────────────┤
│                                                                              │
│   FastAPI Backend  (Python 3.11 · Pydantic · Uvicorn · MLflow)               │
│   ├── POST /simulate           dual-layer engine + optional LLM attacker     │
│   ├── POST /chat               LLM-powered result explanation                │
│   ├── GET  /topology           GNN-scored protocol graph (nodes + edges)     │
│   ├── GET  /topology/{id}/explain   GNNExplainer contagion pathways          │
│   ├── GET  /fraud/summary      fraud detection alerts from last run          │
│   ├── GET  /credit/summary     credit scoring profiles from last run         │
│   ├── GET  /credit/{addr}      individual participant credit profile         │
│   ├── GET  /credit/{addr}/zk-proof  ZK credit score privacy proof            │
│   ├── GET  /report/pdf         themed PDF audit report download                │
│   └── GET  /health             liveness probe                                │
│                                                                              │
├──────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│   Simulation Engine (simulation_engine.py)                                    │
│   ┌─────────────────┐  ┌──────────────────┐  ┌─────────────────────────┐     │
│   │  Layer 1         │  │  Layer 2          │  │  Layer 3                │     │
│   │  Wind Tunnel     │  │  Crash Test       │  │  Scoring & Anomalies   │     │
│   │  ─────────────── │  │  ──────────────── │  │  ───────────────────── │     │
│   │  Rust AMM (PyO3) │  │  Anvil fork pool  │  │  FraudDetector         │     │
│   │  Polars parquet  │  │  Oracle manip     │  │  CreditScoringEngine   │     │
│   │  multiprocessing │  │  Compound interest│  │  AnomalyDetection      │     │
│   │  V3 conc. IL     │  │  Circuit breaker  │  │  V3 impermanent loss   │     │
│   │  Multi-tick xing │  │  CreditScoring    │  │  ZK credit proofs      │     │
│   │  JIT liquidity   │  │  Liquidation      │  │  L2 Seq. Downtime      │     │
│   │  MEV-Share       │  │  ThreadPoolExec   │  │  Governance Attacks    │     │
│   │  Contagion edges │  │  Derivatives      │  │  Bad Debt Tracking     │     │
│   └────────┬────────┘  └────────┬─────────┘  └─────────────────────────┘     │
│            │ breaches > 15%     │                                             │
│            └────────────────────┘                                             │
│                                                                              │
├──────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│   Report Generator (report_generator.py)                                     │
│   ├── Themed single-column PDF (Noto Sans TTF, navy/teal palette)            │
│   ├── 11 numbered sections with LLM-powered AI Insight boxes (Groq)          │
│   ├── Companion debug Markdown (.md) auto-generated alongside PDF            │
│   ├── Aave event breakdown, L2 downtime projections, governance vectors      │
│   └── Downloadable via GET /report/pdf                                       │
│                                                                              │
├──────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│   On-Chain Layer  (Foundry · Solidity ^0.8.24 · Anvil ephemeral chain)       │
│   ├── VulnerableLendingPool   timestamp interest (rpow), circuit breaker,    │
│   │                            intra-block flash loan detection, credit      │
│   │                            scoring integration, normalized health factor │
│   ├── PerpetualFutures        funding rate, mark/index price, liquidation    │
│   ├── OptionsVault            Black-Scholes pricing, Greeks, calls/puts      │
│   ├── FlashLoanExploit        5-step oracle manipulation attack              │
│   ├── IdentityRegistry        RBAC / KYC roles (OpenZeppelin AccessControl)  │
│   ├── CreditScoring           on-chain dynamic credit scoring (0–1000)       │
│   ├── PrivateOrderRouter      commit-reveal + ZK proof (front-run defense)   │
│   ├── ZKSoulboundToken        non-transferable ERC-721 minted via ZK proof   │
│   ├── GovernanceDAO           minimal governance with attack surfaces         │
│   ├── GovernanceToken         ERC-20 voting token for DAO proposals           │
│   └── Groth16Verifier         on-chain BN254 pairing verification            │
│                                                                              │
├──────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│   ZK Layer  (Circom 2.1.0 · snarkjs · Poseidon hash · Groth16)              │
│   ├── order_commit.circom     commitment = Poseidon(orderSize, salt)         │
│   ├── zk_prover.py            order proofs + credit score privacy proofs     │
│   └── poseidon_hash.mjs       circomlibjs Poseidon helper                    │
│                                                                              │
├──────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│   ML Layer  (PyTorch · PyTorch Geometric · MLflow)                           │
│   ├── ContagionGAT             3-layer GAT, 4 heads, focal loss              │
│   ├── ContagionGATRegression   bounded [0,1] TVL drop prediction             │
│   ├── GNNExplainer             top-k contagion pathway visualization         │
│   └── 283 weekly snapshots     DExposure temporal graph (2020–2025)          │
│                                                                              │
├──────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│   Data Layer                                                                 │
│   ├── ETL Pipeline      The Graph (Aave V3 + Uniswap V3) → Parquet          │
│   ├── DExposure          inter-protocol credit exposure network              │
│   ├── DeFi Llama         daily TVL per protocol + stablecoin peg data        │
│   └── data_output/       checkpointed Parquet partitions                     │
│                                                                              │
└──────────────────────────────────────────────────────────────────────────────┘
```

---

## Tech Stack

| Layer | Technologies |
|:---|:---|
| **AMM Core** | Rust (edition 2024), PyO3 0.23, Rayon 1.10, rand 0.8, BTreeMap tick-indexed liquidity — compiled to native via Maturin |
| **Simulation** | Python 3.11, Polars (lazy parquet scan), `multiprocessing` + `ThreadPoolExecutor`, JIT liquidity + MEV-Share models |
| **Agentic AI** | LiteLLM → Groq (`groq/openai/gpt-oss-20b`), iterative observe→plan→execute→evaluate loop |
| **ML** | PyTorch, PyTorch Geometric (`GATConv`), MLflow experiment tracking, scikit-learn, imbalanced-learn |
| **Blockchain** | Solidity ^0.8.24, Foundry (Forge + Anvil), OpenZeppelin AccessControl, PRBMath-style `rpow` |
| **Derivatives** | PerpetualFutures (funding rate, mark/index price), OptionsVault (Black-Scholes, Greeks, calls/puts) |
| **Zero-Knowledge** | Circom 2.1.0, snarkjs, circomlib (Poseidon + LessEqThan), Groth16 proving system, credit score privacy proofs |
| **API** | FastAPI, Pydantic, Uvicorn, pydantic-settings, LLM-powered `/chat` endpoint |
| **Report Generation** | fpdf2 — themed single-column PDF with Noto Sans TTF font, LLM-powered AI Insight commentary (Groq `gpt-oss-20b`), 11 numbered sections, and companion debug Markdown export |
| **ETL** | aiohttp, The Graph (GraphQL), Polars (Parquet export), ijson |
| **Frontend** | React 19, Vite 6.1, Tailwind CSS 4, Framer Motion 11, GSAP 3.12 |
| **3D Visualization** | Three.js 0.171, @react-three/fiber 9, @react-three/drei 10, react-force-graph-3d |
| **Charts** | Recharts 2.15, Plotly.js 2.35 |
| **Math Rendering** | KaTeX 0.16 (remark-math + rehype-katex) |

---

## Project Structure

```
low-taper-fade/
├── README.md
│
├── scripts/
│   ├── setup.sh                 full environment bootstrap (conda + maturin + forge + npm)
│   ├── run-dev.sh               start backend + frontend in parallel
│   ├── run-backend.sh           anvil + uvicorn on :8000
│   ├── run-frontend.sh          vite dev server on :5173
│   ├── build-frontend.sh        production build → frontend/dist/
│   ├── build-rust.sh            compile Rust AMM wheel via maturin
│   ├── deploy-contracts.sh      deploy Solidity contracts to Anvil
│   ├── run-etl.sh               ETL pipeline (The Graph → Parquet)
│   ├── run-train.sh             train GNN contagion model
│   ├── run-tests.sh             all tests (forge + pytest + cargo)
│   └── run-simulation.sh        headless simulation run
│
├── backend/
│   ├── api.py                   FastAPI endpoints (10 routes, inc. PDF report)
│   ├── simulation_engine.py     dual-layer simulation engine
│   ├── report_generator.py      themed PDF + Markdown report generator
│   ├── agentic_attacker.py      LLM-driven adversarial MEV bot
│   ├── ml_pipeline.py           GAT contagion model training
│   ├── fraud_detector.py        5-pattern fraud detection engine
│   ├── credit_scoring.py        dynamic credit/reputation scoring
│   ├── scoring_engine.py        credit + anomaly detection engine
│   ├── web3_client.py           Anvil blockchain client
│   ├── zk_prover.py             Groth16 ZK proof generator (order + credit)
│   ├── download_dexposure.py    DExposure / DeFi Llama data downloader
│   ├── debug_simulation.py      memory profiling / OOM debug script
│   ├── environment.yml          conda env spec (rust_eze_sim)
│   ├── requirements-dev.txt     pytest, httpx, pytest-asyncio, fpdf2
│   │
│   ├── encs_rust/               Rust PyO3 AMM extension
│   │   ├── Cargo.toml           pyo3 0.23, rayon 1.10, rand 0.8
│   │   └── src/lib.rs           AMMPool struct (18 inline tests)
│   │
│   ├── blockchain/              Foundry project
│   │   ├── foundry.toml
│   │   ├── src/
│   │   │   ├── VulnerableLendingPool.sol   lending pool with timestamp interest + circuit breaker
│   │   │   ├── PerpetualFutures.sol        perpetual futures with funding rate engine
│   │   │   ├── OptionsVault.sol            European options with Black-Scholes pricing
│   │   │   ├── FlashLoanExploit.sol        5-step flash loan attack
│   │   │   ├── IdentityRegistry.sol        RBAC / KYC with 8 roles
│   │   │   ├── CreditScoring.sol           on-chain credit scoring (0–1000)
│   │   │   ├── PrivateOrderRouter.sol      commit-reveal + ZK verification
│   │   │   ├── ZKSoulboundToken.sol        non-transferable ERC-721 via ZK proof
│   │   │   ├── GovernanceDAO.sol           minimal governance with attack surfaces
│   │   │   ├── GovernanceToken.sol         ERC-20 voting token for DAO
│   │   │   └── Groth16Verifier.sol         auto-generated BN254 verifier
│   │   ├── test/
│   │   │   ├── VulnerableLendingPool.t.sol timestamp interest, HF normalization, flash loan CB
│   │   │   ├── PerpetualFutures.t.sol      funding rate, liquidation, mark price
│   │   │   ├── OptionsVault.t.sol          Black-Scholes, Greeks, settlement
│   │   │   └── IdentityRegistry.t.sol      RBAC, KYC, role management
│   │   ├── circuits/
│   │   │   ├── order_commit.circom         ZK circuit (Poseidon + range check)
│   │   │   ├── poseidon_hash.mjs           circomlibjs Poseidon helper
│   │   │   └── build/                      compiled WASM, zkey, verification key
│   │   ├── script/Deploy.s.sol
│   │   └── lib/                            forge-std, openzeppelin-contracts
│   │
│   ├── app/etl/                 ETL pipeline modules
│   │   ├── main.py              CLI entry point (--dry-run, --uniswap-only, --aave-only)
│   │   ├── config.py            PipelineSettings (pydantic-settings)
│   │   ├── client.py            SubgraphClient (aiohttp + GraphQL)
│   │   ├── extractors.py        extract_aave(), extract_uniswap()
│   │   ├── parsers.py           event parsers
│   │   ├── processor.py         BatchProcessor
│   │   ├── queries.py           GraphQL query templates
│   │   ├── checkpoint.py        CheckpointStore (incremental state)
│   │   └── exporter.py          ParquetExporter
│   │
│   ├── tests/
│   │   ├── conftest.py          shared fixtures (swap rows, pool params, web3 mocks)
│   │   ├── test_simulation_engine.py   15 tests (median, agents, wind tunnel, crash test)
│   │   ├── test_ml_pipeline.py         15 tests (focal loss, GAT shape, normalization)
│   │   └── test_new_features.py        30 tests (JIT, MEV, contagion, V3 IL, ZK, API, governance)
│   │
│   ├── data/
│   │   ├── output/              model checkpoints (contagion_gat.pt, contagion_gcn.pt)
│   │   └── raw/                 dexposure/, defillama/, defillama_stables/
│   │
│   └── data_output/             ETL parquet output
│       ├── checkpoint.json
│       ├── manifest.json
│       ├── aave/                borrows/, flash_loans/, liquidations/, repays/, supplies/
│       └── uniswap/             burns/, mints/, swaps/
│
└── frontend/
    ├── package.json             encs-frontend v1.0.0 (React 19, Three.js, Recharts, Plotly)
    ├── vite.config.js
    ├── vercel.json              deployment config
    ├── index.html
    └── src/
        ├── App.jsx              8 routes
        ├── main.jsx
        ├── index.css
        ├── pages/               Landing, Simulation, BankExplorer, Benchmarking,
        │                        Methodology, Implementation, Terminology, HowToUse
        ├── components/          Navbar, Layout, NetworkGraph3D, HeroGlobe, Chatbot,
        │                        DetailedAnalysis, FeatureCard, GlassPanel, MetricCard
        ├── services/            api.js, topologyCache.js
        ├── lib/utils.js
        └── data/                static JSON (asset_distribution, tier_breakdown, etc.)
```

---

## Simulation Engine

The simulation engine (`simulation_engine.py`) runs a three-layer pipeline, orchestrated by `run_simulation()` and tracked via MLflow. It produces a comprehensive metrics dictionary consumed by the API, frontend, and PDF report generator.

### Layer 1 — Wind Tunnel (Rust AMM)

Replays historical Uniswap V3 swap events through a **Rust-native `AMMPool`** compiled via PyO3. Each swap computes execution price and slippage using the concentrated-liquidity invariant ($x \cdot y = L^2$) with **multi-tick crossing** via a BTreeMap-indexed tick registry.

- **Data**: Lazy Polars scan of `data_output/uniswap/swaps/*.parquet` (configurable, 1,000–5,000,000 rows — default 500,000)
- **Liquidity**: Read from parquet pool metadata; falls back to `DEFAULT_LIQUIDITY = 1e12` when absent
- **Parallelism**: `multiprocessing.Pool` with configurable worker count
- **Threshold**: Slippage breaches above `SLIPPAGE_THRESHOLD = 15.0%` are forwarded to Layer 2
- **Event Cap**: Each worker stops after `MAX_EVENTS_PER_WORKER = 20,000` events to prevent memory exhaustion
- **Worker Auto-Scaling**: Workers are auto-scaled based on dataset size — ≤2K rows → 1 worker, ≤10K → 2, ≤50K → 4 — overriding the user-supplied `num_workers` for small datasets
- **JIT Liquidity**: `JITLiquidityProvider` injects just-in-time liquidity around large swaps, earning fees and reducing slippage
- **MEV-Share**: `MEVActor` generates backrun bids via `generate_backrun_bid()` and optionally participates in the MEV-Share rebate protocol
- **Contagion**: When `network_map.json` is present, inter-protocol edges amplify slippage through contagion cascades

**Rust AMM Core** (`encs_rust/src/lib.rs`):

| Method | Description |
|:---|:---|
| `AMMPool.new(sqrt_price_x96, tick, liquidity, tick_lower?, tick_upper?)` | Initialize pool with Uniswap V3 parameters (optional tick range) |
| `AMMPool.from_price(price, liquidity, tick_lower?, tick_upper?)` | Construct from human-readable price (optional tick range) |
| `AMMPool.execute_swap(amount_in, zero_for_one)` | Execute swap with multi-tick crossing, return `(amount_out, exec_price, slippage_pct)` |
| `AMMPool.simulate_flash_crash(drain_pct, n_sims)` | Monte Carlo flash crash via Rayon parallel threads |
| `AMMPool.liquidity_depth_curve(n_points, max_frac)` | Generate `(trade_size, amount_out, slippage)` curve |
| `AMMPool.stress_test_withdrawal(drain_rate, swap, threshold, max_steps)` | Progressive drain until slippage threshold |
| `AMMPool.impermanent_loss()` | V2 constant-product IL |
| `AMMPool.impermanent_loss_v3()` | V3 concentrated-liquidity IL using tick-range-aware valuation |
| `AMMPool.pool_metrics()` | Current state snapshot as dict |
| `AMMPool.set_tick_liquidity(tick_idx, liquidity_net)` | Register a tick's net liquidity in the BTreeMap for multi-tick crossing |
| `AMMPool.get_tick_liquidity(tick_idx)` | Query net liquidity at a specific tick index |
| `AMMPool.seed_tick_map(lower, upper, tick_spacing, total_liquidity)` | Populate tick map with evenly distributed liquidity across a range |
| `AMMPool.drain_liquidity(fraction)` | Remove a fraction of pool liquidity (simulates withdrawal pressure) |
| `AMMPool.price()` | Current pool price as human-readable float |
| `AMMPool.reset()` | Restore pool to its initial state |

**Uniswap V3 Impermanent Loss Formula**:

For a concentrated LP position in the range $[p_l, p_u]$ (expressed as $[\sqrt{p_l}, \sqrt{p_u}]$), impermanent loss is computed as:

$$IL = 1 - \frac{V(p_{now})}{V(p_{init})}$$

where the position value function $V(p)$ for one unit of liquidity is:

$$V(p) = \begin{cases}
\frac{p}{\sqrt{p_l}} - \frac{p}{\sqrt{p_u}} & \text{if } \sqrt{p} \le \sqrt{p_l} \\[6pt]
\sqrt{p} - \sqrt{p_l} + \frac{p}{\sqrt{p}} - \frac{p}{\sqrt{p_u}} & \text{if } \sqrt{p_l} < \sqrt{p} < \sqrt{p_u} \\[6pt]
\sqrt{p_u} - \sqrt{p_l} & \text{if } \sqrt{p} \ge \sqrt{p_u}
\end{cases}$$

### Layer 2 — Crash Test (On-Chain)

Each slippage breach spawns a real Web3 transaction pipeline against an **Anvil ephemeral fork**:

1. Deploy the full contract stack (`IdentityRegistry` → `CreditScoring` → `VulnerableLendingPool` → `FlashLoanExploit` → ZK contracts → `ZKSoulboundToken` → `GovernanceDAO`)
2. Bootstrap a victim with KYC, deposit, collateral, and borrow
3. **Crash the oracle** to `breach.slippage_pct`% of original price
4. Attempt liquidation and measure health factor, gas usage, time-to-drain
5. **Restore oracle** before re-establishing the position
6. Record credit events on-chain and advance `TIME_ADVANCE_PER_BREACH = 2400` seconds for compound interest accrual
7. Query `utilizationRate()` and `currentInterestRate()` for interest snapshots
8. Track bad debt events when liquidation leaves residual uncollateralized debt

**Timestamp-Based Interest**: The lending pool uses `block.timestamp` for interest accrual (instead of `block.number`), making APY calculations deterministic regardless of Anvil block speed:

$$debt_{new} = debt_{old} \times \left(1 + \frac{r}{seconds\_per\_year}\right)^{\Delta t}$$

where $\Delta t = block.timestamp_{now} - lastInterestTimestamp$ and $seconds\_per\_year = 31{,}536{,}000$.

**Normalized Health Factor**: Health factor is normalized against the collateral factor so that `HF < 1.0` **always** means liquidatable:

$$HF = \frac{collateralValue \times 100}{debt \times collateralFactor}$$

At `collateralFactor = 150%`, a position with `collateral = 1.2 × debt` yields `HF = 0.8` (underwater), correctly triggering liquidation.

**Circuit Breaker**: Intra-block flash loan protection tracks `_blockStartLiquidity` per block. When utilization exceeds 95%, the pool enters a frozen state. Flash loans now temporarily reduce `totalPoolLiquidity` before the circuit breaker check, preventing same-block bypass.

### Layer 3 — Scoring & Anomaly Detection

After layers 1 and 2 complete, the engine runs post-hoc analysis:

- **Stride-Sampled Post-Processing**: When Layer 1 produces more than `MAX_POST_PROCESS_EVENTS = 10,000` events, results are stride-sampled (every Nth event) to cap memory during fraud/anomaly analysis while preserving temporal distribution
- **Fraud Detection**: Ingests stride-sampled swap events, oracle updates, and LP mint/burn data into `FraudDetector` (5 detection patterns, 4 severity levels)
- **Credit Scoring**: Merges per-batch `CreditScoringEngine` summaries across all crash test batches; profiles carry tier (AAA–C), borrow multiplier, interest multiplier
- **Anomaly Detection**: Feeds stride-sampled events through `AnomalyDetectionEngine` (IsolationForest ML + rule-based detectors for wash trading, flash loans, price manipulation)
- **Aave Data Ingestion**: Loads historical Aave V3 supplies, borrows, repays, liquidations, and flash loans from parquet into both credit scoring and anomaly engines, capped at **10,000 rows per dataset type** to bound memory. The per-type breakdown is exposed in the metrics and rendered in the PDF report
- **Impermanent Loss**: Computes V3 concentrated-liquidity IL from the pool's tick range
- **ZK Credit Proofs**: For each credit-scored participant, generates a Groth16 proof attesting their tier without revealing the raw score
- **L2 Sequencer Downtime Simulation**: Models what happens when an L2 sequencer goes offline — projects queued transactions, stale oracle prices, and cascade liquidation counts (e.g., 150 queued TXs leading to 60 cascade liquidations)
- **Governance Attack Modeling**: When >= 3 slippage breaches occur, models two governance attack vectors:
  - *Flash-Loan Vote Hijacking*: Borrowing 51% of governance tokens in a single TX to pass malicious proposals
  - *Short-Window Surprise*: Proposals with 10-second voting periods that pass before the community can react
- **Bad Debt Tracking**: Events where liquidation leaves residual uncollateralized debt, summed as socialized loss

### Agent Archetypes

The wind tunnel injects traffic from six agent types:

| Agent | Behavior | Parameters |
|:---|:---|:---|
| `RetailAgent` | Small randomized non-directional flow | `max_trade_size` |
| `PredatoryLiquidator` | Large directional swaps to crash price; liquidates when slippage > threshold | `attack_volume` |
| `ArbitrageBot` | Exploits price divergence between pool and reference oracle | `reference_price` |
| `MEVActor` | Frontrunning / sandwich attacks with optional MEV-Share backrun bidding | `victim_amount`, `victim_zfo`, `mev_share_enabled` |
| `JITLiquidityProvider` | Injects concentrated liquidity around large swaps, earns fees, withdraws after | `min_swap_size`, `range_ticks`, `liquidity_amount` |
| `LLMInstitutionalAgent` | LLM-driven institutional whale that observes market state and generates supply/withdraw/borrow/hold orders via `groq/openai/gpt-oss-20b` | `pool_snapshot`, `lending_snapshot` |

### Cross-Protocol Contagion

When `data/output/network_map.json` is present (generated by the ML pipeline from DExposure data), the engine loads inter-protocol credit exposure edges. During each wind tunnel round, the maximum contagion weight $w_{max} \in [0, 1]$ from neighboring protocols is used to amplify slippage:

$$slippage_{effective} = slippage_{base} \times (1 + w_{max})$$

This models cascading failures where distress in one protocol propagates through shared collateral and lending relationships.

---

## Smart Contracts

Eleven Solidity contracts deployed to Anvil for simulation:

### VulnerableLendingPool.sol

Collateralized lending market with **intentional vulnerabilities** for adversarial testing:

- **Timestamp-Based Interest**: Uses `rpow()` (PRBMath exponentiation-by-squaring) for continuous compounding based on `block.timestamp`
  - Base rate + slope model below optimal utilization, jump rate above
  - $debt \times rpow(1 + r_{second}, \Delta t, 10^{18})$ where $\Delta t$ is in seconds
  - `SECONDS_PER_YEAR = 31,536,000` for deterministic APY regardless of block speed
- **Normalized Health Factor**: `HF = (collateralValue × 100) / (debt × collateralFactor)` — HF < 1.0 **always** means liquidatable
- **Circuit Breaker**: Intra-block flash loan protection via `_blockStartLiquidity`; blocks all new borrows while active
- **Credit Scoring Integration**: Optional `CreditScoring` contract reference; borrow amounts scaled by `borrowMultiplier`
- **Partial Liquidation**: Seizes 50% of collateral + configurable bonus (default 5%), clears proportional debt
- **Flash Loans**: No fee, no access control — exploitable by design
- **Oracle**: `updateOraclePrice()` has **no access control** — anyone can manipulate

### PerpetualFutures.sol

On-chain perpetual futures exchange with real funding rate mechanics:

- **Position Management**: Open long/short positions with configurable leverage (up to 20x)
- **Funding Rate Engine**: Hourly funding payments: $r_{funding} = clamp\left(\frac{p_{mark} - p_{index}}{p_{index}}, -0.1\%, +0.1\%\right)$
- **Mark Price Oracle**: Owner-set mark price drives P&L and liquidation
- **Liquidation**: Positions below 5% maintenance margin are liquidated with 1% penalty

### OptionsVault.sol

European-style options vault with on-chain Black-Scholes pricing:

- **Black-Scholes**: $C = S \cdot \Phi(d_1) - K \cdot e^{-rT} \cdot \Phi(d_2)$ with Abramowitz & Stegun CDF approximation
- **Greeks**: On-chain delta ($\Delta$) computation for position hedging
- **Settlement**: Cash-settled at expiry; ITM payoff = intrinsic value

### FlashLoanExploit.sol

Multi-step flash loan attack: `flashLoan → crashOracle → liquidateVictim → restoreOracle → repay`

### IdentityRegistry.sol

RBAC contract (OpenZeppelin `AccessControl`) with 8 roles: `ADMIN`, `RETAIL`, `WHALE`, `LIQUIDATOR`, `AUDITOR`, `INSTITUTIONAL_LENDER`, `BORROWER`, `ARBITRAGEUR`. Tracks KYC labels, onboarding timestamps.

### CreditScoring.sol

On-chain dynamic credit scoring (0–1000) with 4 weighted components (repayment 35%, collateral 25%, exposure 20%, interaction 20%). Derives `borrowMultiplier` (0.5x–2.0x) and `interestMultiplier` (0.5x–2.0x).

### PrivateOrderRouter.sol

Commit-reveal privacy layer using Groth16 ZK proofs to prevent MEV front-running. Two-phase: `commit(commitment, maxAllowed)` then `revealAndExecute(orderSize, salt, proof)`.

### ZKSoulboundToken.sol

Non-transferable ERC-721 (Soulbound Token) minted only upon valid Groth16 proof. Overrides `_update()` to block transfers. Tracks Poseidon commitments, prevents proof replay. Admin-revocable.

### GovernanceDAO.sol & GovernanceToken.sol

Minimal governance with **deliberate attack surfaces**: no snapshot (flash-loan voting), 10-second voting period, no quorum, no timelock. `GovernanceToken` is a simple ERC-20 with 1M initial supply.

### Groth16Verifier.sol

Auto-generated BN254 pairing verifier by snarkjs. Hardcoded verification key constants.

---

## Zero-Knowledge Proofs

The ZK layer implements two privacy mechanisms using Groth16:

### Private Order Commitments

**Circuit** (`order_commit.circom`): `Poseidon(orderSize, salt) === commitment AND orderSize <= maxAllowed`

**Build pipeline** (`build_circuit.sh`): Circom → WASM + R1CS → Powers of Tau → zkey → Solidity verifier

### Credit Score Privacy Proofs

ZK proofs that attest a participant's credit tier (AAA/AA/A/BBB/BB/B/C) without revealing the underlying numeric score:

| Tier | Score Range | Borrow Multiplier |
|:---|:---|:---|
| AAA | 850–1000 | 2.0x |
| AA | 700–849 | 1.6x |
| A | 550–699 | 1.3x |
| BBB | 400–549 | 1.0x |
| BB | 250–399 | 0.7x |
| B | 100–249 | 0.5x |
| C | 0–99 | 0.3x |

Proofs are included in the simulation response (`zk_credit_proofs`) and queryable per-address via `GET /credit/{address}/zk-proof`.

---

## Machine Learning Pipeline

**Model**: `ContagionGAT` — 3-layer Graph Attention Network (`ml_pipeline.py`)

| Parameter | Value |
|:---|:---|
| Feature dimension | 14 |
| Hidden dimension | 128 |
| Attention heads | 4 |
| Loss function | Focal Loss ($\alpha = 0.75$, $\gamma = 2.0$) |
| Learning rate | $5 \times 10^{-4}$ with weight decay $10^{-4}$ |
| Epochs | 300 (early stopping, patience = 40) |
| Dropout | $p = 0.4$ (halved in final classifier layer) |
| Train / Val / Test | 70% / 15% / 15% (temporal split) |

**Architecture**:

```
Input (14-d features)
  → GATConv(14, 32×4=128, heads=4) → BatchNorm → ELU → Dropout(0.4)
  → GATConv(128, 32×4=128, heads=4) → BatchNorm → ELU → Dropout(0.4) + Residual
  → GATConv(128, 32×4=128, heads=4) → BatchNorm → ELU + Residual
  → Linear(128, 64) → ReLU → Dropout(0.4)
  → Linear(64, 32) → ReLU → Dropout(0.2)
  → Linear(32, 2) → output
```

**Focal Loss**: $FL(p_t) = -\alpha_t \cdot (1 - p_t)^\gamma \cdot \log(p_t)$ — handles extreme class imbalance in crash prediction.

**Variants**: `ContagionGAT` (binary classification) and `ContagionGATRegression` (bounded [0,1] TVL drop, sigmoid + Huber loss).

**Data**: 283 weekly snapshots from DExposure temporal graph (2020–2025), `MIN_NODE_APPEARANCES = 20`. Labels from TVL drops > 30% on pools with TVL > $1M.

**GNNExplainer**: Identifies top-k contagion pathways from any node, returning edge importance scores and neighboring protocol contagion potential. Accessible via `GET /topology/{node_id}/explain`.

---

## Fraud Detection

`FraudDetector` (`fraud_detector.py`) implements five detection patterns:

| Pattern | Method | Signal |
|:---|:---|:---|
| **Wash Trading** | Circular volume analysis, self-referencing flows | Repeated same-size trades in short windows |
| **Oracle Manipulation** | Z-score on price update series | Anomalous price deviations ($\|z\| > 3\sigma$) |
| **Flash Loan Attack** | Large borrow + immediate repay detection | Volume spike + zero net position change |
| **Liquidity Poisoning** | Strategic LP add/remove pattern detection | High-frequency mint/burn from same actor |
| **Coordinated Pump-Dump** | Multi-agent collusion detection | Synchronized directional volume across actors |

**Severity levels**: `LOW`, `MEDIUM`, `HIGH`, `CRITICAL`

Each alert includes: `alert_type`, `severity`, `confidence` (0–1), `description`, `evidence`, `timestamp`, `actor`.

The summary exposes counts by severity and type, plus the last 50 individual alerts — all rendered in the PDF report's "Defense Mechanisms" section.

---

## Credit Scoring

Dual-layer credit scoring system (on-chain + off-chain) with ZK privacy:

**Off-chain** (`credit_scoring.py`):

- Score range: `MIN_SCORE = 50` to `MAX_SCORE = 1000`, starting at `BASE_SCORE = 500`
- `CreditProfile` tracks: borrows, repayments, late repayments, liquidations, collateral posted/withdrawn, peak/current exposure, interaction count, good interactions
- 4 weighted sub-components: repayment (35), collateral (25), exposure (20), interaction (20)
- Dynamic multipliers: `borrowMultiplier` (0.5x–2.0x), `interestMultiplier` (0.5x–2.0x), `collateralMultiplier` (1.0x–2.0x)

**On-chain** (`CreditScoring.sol`):

- Events: `ScoreUpdated`, `RepaymentRecorded`, `LiquidationRecorded`, `CollateralChanged`, `BorrowRecorded`
- `VulnerableLendingPool` optionally queries `CreditScoring` to cap borrows

---

## Agentic Attacker (LLM-MEV Bot)

`agentic_attacker.py` implements an LLM-driven adversarial agent that iteratively discovers and executes MEV strategies:

```
for round in 1..MAX_ROUNDS:
    1. Observe   → snapshot pool state (price, liquidity, tick)
                 → snapshot lending state (oracle, collateral, health factor)
    2. Plan      → LLM generates JSON attack strategy
                    {target_token, loan_amount, oracle_latency_injection_ms}
    3. Execute   → simulate in Rust AMM → check slippage breach
                 → if breach: execute on-chain (oracle manip → liquidation)
    4. Evaluate  → log results, feed back to LLM for next round
```

**Model**: `groq/openai/gpt-oss-20b` via LiteLLM (configurable — supports Groq, OpenAI, Anthropic backends)

**Per-round output**: `slippage_pct`, `max_slippage`, `median_ttd`, `breach`, `liquidated`, `gas_used`, `loan_amount` — all rendered in the PDF report's "Live Attack Metrics" table.

---

## PDF & Markdown Report Generator

`report_generator.py` generates an institutional-grade themed PDF audit report with LLM-powered AI Insight commentary, plus a companion debug Markdown file, from every simulation run. Accessible via `GET /report/pdf`.

### Design

- **Cover banner**: Dark navy header with 28pt white title, institution name, and date
- **Typography**: **Noto Sans** TTF font (Regular, Bold, Italic, Bold-Italic) with full Unicode support — no more `?` artifacts from LLM responses
- **Layout**: Single-column, full-page A4 with accent bars, alternating-row tables, and tinted AI Insight boxes
- **Theme**: Navy/teal color palette throughout — section bars, table headers, risk badges, accent rules
- **LLM AI Insights**: Each section optionally includes an "AI INSIGHT" box generated by `groq/openai/gpt-oss-20b` via LiteLLM. Falls back gracefully to static text when the LLM is unavailable
- **Debug Markdown**: A `report_debug.md` file is auto-generated alongside every PDF, mirroring all 11 sections in GitHub-flavoured Markdown for easy inspection without a PDF viewer

### Eleven Sections (Complete Metric Coverage)

| Section | Key Data |
|:---|:---|
| **1. Executive Summary** | LLM-generated or rule-based summary of all simulation results |
| **2. Introduction** | Simulation purpose, pipeline timing, AI model count |
| **3. Data Ingestion & Training** | Aave event breakdown table (supplies/borrows/repays/liquidations/flash_loans), AI models list, IsolationForest stats |
| **4. Simulation Methodology** | Total events, L1/L2 timing, LLM institutional agent rounds table |
| **5. Empirical Results — Layer 1** | Max/mean slippage, breaches, liquidations, time-to-drain, gas, IL, contagion, JIT events/fees, MEV-Share rebates, bad debt |
| **6. Empirical Results — Layer 2** | L2 sequencer downtime: queued TXs, cascade liquidations, stale oracle price, estimated bad debt, severity |
| **7. Live Attack Metrics** | LLM attacker per-round table (slippage, loan, gas, liquidations), circuit breaker status |
| **8. Governance Attack Simulation** | Flash-loan vote hijacking, short-window surprise, missing mitigations list |
| **9. Defense Mechanisms** | ZK-SBT proofs table (address, tier, verified, commitment), fraud detection alerts (by-type + individual), credit score tiers, interest rate snapshots |
| **10. Risk Assessment** | Color-coded risk badge (CRITICAL/HIGH/MEDIUM/LOW) with specific warning bullets |
| **11. Conclusion** | Summarized findings, disclaimer |

### Graceful Degradation

All metric access uses `dict.get()` with safe defaults. The report renders cleanly with an empty metrics dict (e.g., before any simulation has been run), progressively populating sections as data becomes available.

---

## ETL Pipeline

Extracts on-chain data from The Graph subgraphs into partitioned Parquet files:

```bash
python -m backend.app.etl.main [--dry-run] [--uniswap-only] [--aave-only]
```

| Protocol | Events | Source |
|:---|:---|:---|
| **Uniswap V3** | Swaps, Mints, Burns (top 50 pools by TVL) | The Graph subgraph |
| **Aave V3** | Supplies, Borrows, Repays, Liquidations, Flash Loans | The Graph subgraph |

**Configuration** (`PipelineSettings`): `max_concurrency=5`, `max_retries=6` (exponential backoff), `page_size=1000`, `top_pools=50`, `lookback_days=365`, `chunk_rows=500000`

**Output**: `backend/data_output/` with `checkpoint.json` for incremental runs and `manifest.json` for partition metadata.

---

## API Reference

### `GET /health`

Liveness probe. Returns `{"status": "ok", "version": "0.1.0"}`.

### `POST /simulate`

Run the full simulation pipeline.

**Request body** (`SimulationRequest`):

| Field | Type | Default | Description |
|:---|:---|:---|:---|
| `flash_loan_volume` | `float` | `1,000,000` | Attack volume injected by predatory agents |
| `synthetic_oracle_lag_ms` | `float` | `500` | Simulated oracle update delay in milliseconds |
| `num_workers` | `int` | `4` | Multiprocessing workers for Layer 1 (auto-scaled for small datasets) |
| `crash_workers` | `int` | `4` | Thread pool size for Layer 2 |
| `enable_llm_attacker` | `bool` | `false` | Enable LLM-driven agentic attacker |
| `enable_llm_agents` | `bool` | `false` | Enable LLM institutional agent rounds |
| `llm_rounds` | `int` | `5` | Number of LLM attack rounds |
| `pool_price` | `float` | `2000.0` | Initial AMM pool price |
| `pool_liquidity` | `float` | `1e12` | Initial pool liquidity |
| `max_rows` | `int` | `500,000` | Max swap events to process (1,000–5,000,000) |
| `attack_type` | `str \| null` | `null` | Attack scenario: `flash_loan_drain`, `oracle_manipulation`, `high_liquidity`, `agentic_whale`, `sandwich` |

**Response body** (`SimulationResponse`) — 35+ fields:

| Field | Type | Description |
|:---|:---|:---|
| `max_slippage` | `float` | Maximum observed slippage (%) |
| `mean_slippage` | `float` | Average slippage across all events |
| `total_breaches` | `int` | Slippage breaches above 15% |
| `total_events` | `int` | Total swap events processed |
| `total_liquidated` | `int` | Successful on-chain liquidations |
| `time_to_drain` | `float` | Median time-to-drain (seconds) |
| `total_gas` | `int` | Total gas consumed |
| `impermanent_loss_pct` | `float` | V3 concentrated-liquidity impermanent loss (%) |
| `layer1_seconds` | `float` | Wind tunnel execution time |
| `layer2_seconds` | `float` | Crash test execution time |
| `slippage_curve` | `SlippageCurve[]` | Volume vs slippage data points |
| `liquidation_triggered` | `bool` | Whether any on-chain liquidation succeeded |
| `llm_attacker_results` | `dict[] \| null` | Per-round LLM attacker results |
| `anomalies` | `dict[]` | Detected anomalies |
| `fraud_summary` | `dict \| null` | Fraud detection summary with alerts by type/severity |
| `credit_scores` | `dict \| null` | Credit scoring profiles with tier multipliers |
| `interest_snapshots` | `dict[] \| null` | Utilization / interest rate history per breach |
| `zk_credit_proofs` | `dict[]` | ZK tier proofs for each scored participant |
| `contagion_cascades` | `int` | GNN contagion-amplified breach count |
| `jit_events` | `int` | JIT liquidity provision events |
| `jit_fees_total` | `float` | Total fees earned by JIT providers (ETH) |
| `mev_share_rebates` | `float` | Total MEV-Share rebates paid to users (ETH) |
| `circuit_breaker_triggered` | `bool` | Whether the circuit breaker activated |
| `circuit_breaker_step` | `int \| null` | Breach index that triggered the circuit breaker |
| `ai_models_used` | `str[]` | List of AI/ML models deployed |
| `ml_anomaly_summary` | `dict \| null` | IsolationForest pipeline stats |
| `llm_agent_rounds` | `dict[] \| null` | LLM institutional agent rounds |
| `bad_debt_total` | `float` | Socialized bad debt (ETH) |
| `bad_debt_events` | `int` | Number of bad debt events |
| `sequencer_downtime_events` | `dict[]` | L2 sequencer downtime projections |
| `governance_attack_results` | `dict[]` | Governance attack vectors modeled |
| `zk_sbt_enabled` | `bool` | Whether ZK-SBT layer was active |
| `aave_events_ingested` | `int` | Total Aave events used for training |
| `aave_event_breakdown` | `dict[str,int]` | Per-type Aave event counts (supplies, borrows, repays, liquidations, flash_loans) |
| `attack_type` | `str` | Attack scenario used (flash_loan_drain, oracle_manipulation, etc.) |
| `slippage_threshold` | `float` | Effective slippage threshold (%) |
| `total_value_lost` | `float` | Estimated total value lost (ETH) |
| `anomalies_count` | `int` | Total anomalies detected |

### `POST /chat`

LLM-powered conversational explanation of simulation results.

### `GET /topology`

GNN-scored DeFi protocol network with nodes (risk scores, tiers), edges (contagion potential), and metadata.

### `GET /topology/{node_id}/explain`

GNNExplainer analysis: top-k contagion pathways with edge importance scores.

### `GET /fraud/summary` · `GET /credit/summary` · `GET /credit/{address}`

Fraud detection, credit scoring summary, and individual profile lookup from the most recent simulation run.

### `GET /credit/{address}/zk-proof`

Generate a ZK privacy proof for a participant's credit tier without revealing the raw score.

### `GET /report/pdf`

Download the themed PDF audit report from the most recent simulation run. Returns `application/pdf` bytes. A companion `report_debug.md` Markdown file is also written to the backend directory. Returns `404` if no simulation has been run yet.

---

## Frontend

Eight-page React SPA with 3D visualizations:

| Route | Page | Features |
|:---|:---|:---|
| `/` | **Landing** | Animated hero globe (Three.js), platform stats, 12 feature cards |
| `/simulation` | **Simulation** | Parameter controls, slippage/IL charts, LLM attacker log, credit score profiles with ZK-Verified badges, interest snapshots, governance attack vectors, L2 sequencer downtime, advanced metrics (contagion · JIT · MEV-Share), detailed analysis modal |
| `/protocols` | **Protocol Explorer** | Sortable/filterable table with risk tier badges (TanStack Table) |
| `/benchmarking` | **Benchmarking** | Side-by-side scenario comparison with **pre-computed results** (no backend call — instant) |
| `/methodology` | **Methodology** | Mathematical foundations (KaTeX), AMM invariants, GNN architecture, Black-Scholes pricing, funding rate formulas |
| `/implementation` | **Implementation** | Live 3D network topology (react-force-graph-3d), system architecture |
| `/terminology` | **Terminology** | 41-term DeFi glossary with expandable definitions |
| `/how-to-use` | **How To Use** | Simulation parameter guide + preset attack scenarios |

### Simulation Dashboard Panels

| Panel | Data Source |
|:---|:---|
| **Metrics Bar** | `max_slippage`, `total_breaches`, `total_liquidated`, `time_to_drain`, `total_gas`, `impermanent_loss_pct` |
| **Slippage Chart** | `slippage_curve[]` — volume vs slippage (Recharts area chart) |
| **IL Chart** | V3 concentrated-liquidity IL timeline |
| **LLM Attacker Log** | `llm_attacker_results[]` — per-round strategy, profit, slippage |
| **Credit Scores** | `credit_scores.profiles[]` — tier badge, score bar, multiplier display, **ZK-Verified ShieldCheck badges** for participants with ZK-SBT proofs |
| **Interest Snapshots** | `interest_snapshots[]` — utilization vs interest rate timeline |
| **Governance Attacks** | `governance_attack_results[]` — flash-loan vote hijacking & short-window surprise vectors with severity badges, cost estimates, and missing mitigation flags |
| **Sequencer Downtime** | `sequencer_downtime_events[]` — L2 sequencer offline projections: queued TXs, cascade liquidations, stale oracle price, estimated bad debt |
| **Advanced Metrics** | `contagion_cascades`, `jit_events`, `mev_share_rebates` |
| **Circuit Breaker** | `circuit_breaker_triggered`, `circuit_breaker_step` |
| **Detailed Analysis** | Per-agent heatmaps, event logs, DeFi event breakdown |

---

## Data Sources

| Source | Data | Usage |
|:---|:---|:---|
| **DExposure** | 283 weekly inter-protocol exposure snapshots (2020–2025) | GNN training, contagion edges |
| **DeFi Llama** | Daily TVL per protocol, metadata | Node features, crash labels |
| **DeFi Llama Stables** | Stablecoin market cap + peg deviation | Stability analysis |
| **Uniswap V3** (The Graph) | Swaps, Mints, Burns (top 50 pools) | Wind tunnel replay, fraud detection |
| **Aave V3** (The Graph) | Supplies, Borrows, Repays, Liquidations, Flash Loans | Credit scoring training, anomaly detection |

---

## Getting Started

### Prerequisites

- **Conda** (Miniconda or Miniforge)
- **Rust** toolchain (`rustup`)
- **Foundry** (`curl -L https://foundry.paradigm.xyz | bash && foundryup`)
- **Node.js** >= 18

### One-command setup

```bash
./scripts/setup.sh
```

This will:

1. Create the `rust_eze_sim` conda environment (Python 3.11 + all deps)
2. Compile the Rust AMM extension via `maturin develop --release`
3. Install Foundry dependencies (`forge install`)
4. Install frontend dependencies (`npm install`)

### Running

```bash
# Start everything (backend + frontend)
./scripts/run-dev.sh

# Or individually:
./scripts/run-backend.sh      # Anvil on :8545 + Uvicorn on :8000
./scripts/run-frontend.sh     # Vite on :5173

# Build Rust AMM wheel
./scripts/build-rust.sh

# Deploy contracts to Anvil
./scripts/deploy-contracts.sh

# ETL pipeline (requires THEGRAPH_API_KEY)
./scripts/run-etl.sh

# Train GNN contagion model
./scripts/run-train.sh

# Headless simulation
./scripts/run-simulation.sh

# Download PDF report (after running a simulation)
curl http://localhost:8000/report/pdf -o audit_report.pdf
# Debug markdown is also written to backend/report_debug.md
```

### Manual build

```bash
# Rust AMM
cd backend/encs_rust && maturin develop --release

# Solidity contracts
cd backend/blockchain && forge build

# ZK circuit (requires circom + snarkjs)
cd backend/blockchain/circuits && bash build_circuit.sh

# Frontend production build
cd frontend && npm run build
```

---

## Memory Safety & Performance

The simulation engine includes layered memory safety guards to prevent OOM crashes on consumer hardware (8–16 GB RAM):

| Guard | Constant | Value | Effect |
|:---|:---|:---|:---|
| **Default Dataset** | `max_rows` default | `500,000` | Default for production runs. Frontend presets range from 1K (fast demo) to 5M |
| **Event Cap Per Worker** | `MAX_EVENTS_PER_WORKER` | `20,000` | Each multiprocessing worker stops producing events after this limit, preventing unbounded list growth |
| **Worker Auto-Scaling** | — | Based on `max_rows` | ≤2K → 1 worker, ≤10K → 2, ≤50K → 4. Overrides `num_workers` for small datasets to avoid multiprocessing overhead |
| **Post-Processing Cap** | `MAX_POST_PROCESS_EVENTS` | `10,000` | Fraud detection and anomaly analysis receive stride-sampled events (every Nth) to cap memory while preserving temporal distribution |
| **Aave Ingestion Cap** | `.head(10_000)` | `10,000` per type | Aave supplies, borrows, repays, liquidations, and flash loans each capped at 10K rows during ingestion |
| **Benchmarking** | Pre-computed | — | Benchmarking page uses hardcoded results — no backend simulation calls, renders instantly |

**Recommended presets for different hardware**:

| RAM | Suggested `max_rows` | Expected Time |
|:---|:---|:---|
| 8 GB | 1K–5K | ~5–20s |
| 16 GB | 10K–50K | ~30–90s |
| 32 GB+ | 100K–500K | ~3–10 min |

---

## Running Tests

```bash
# All tests (71 Solidity + 60 Python + 18 Rust = 149 total)
./scripts/run-tests.sh

# Solidity (71 tests)
cd backend/blockchain && forge test -vv

# Python (60 tests)
cd backend && conda run -n rust_eze_sim python -m pytest tests/ -v

# Rust (18 tests)
cd backend/encs_rust && cargo test

# ZK prover self-test
cd backend && conda run -n rust_eze_sim python zk_prover.py
```

**Test breakdown**:

| Suite | Count | Coverage |
|:---|:---|:---|
| `VulnerableLendingPool.t.sol` | 26 | Timestamp interest, normalized HF, circuit breaker, flash loan bypass, partial/full liquidation |
| `PerpetualFutures.t.sol` | 15+ | Position open/close, funding rate, mark price, liquidation, leverage limits |
| `OptionsVault.t.sol` | 15+ | Black-Scholes pricing, delta, settlement, call/put parity, volatility |
| `IdentityRegistry.t.sol` | 8 | RBAC, KYC, role assignment, multi-role management |
| `test_simulation_engine.py` | 15 | Median, wind tunnel, crash test, agent behavior, scoring |
| `test_ml_pipeline.py` | 15 | Focal loss, GAT shape, normalization, temporal split |
| `test_new_features.py` | 30 | JIT, MEV-Share, contagion, V3 IL, ZK, API, governance, L2 downtime |
| `lib.rs` (inline) | 18 | Swap execution, slippage, flash crash, V3 IL, tick crossing |

**Total**: 71 Solidity + 60 Python + 18 Rust = **149 tests**

---

## Metrics Dictionary Reference

Complete reference for the simulation metrics dictionary consumed by the PDF report generator and API response. This is useful when extending the report or building the presentation.

| Key | Type | Description | Example |
|:---|:---|:---|:---|
| `max_slippage` | `float` | Peak slippage % across all swaps | `18.42` |
| `mean_slippage` | `float` | Average slippage % | `3.21` |
| `total_breaches` | `int` | Swaps exceeding 15% slippage | `7` |
| `total_events` | `int` | Total swap events processed | `500,000` |
| `total_liquidated` | `int` | On-chain liquidations triggered | `11` |
| `time_to_drain` | `float` | Median seconds to drain pool | `3.2` |
| `total_gas` | `int` | Cumulative gas used | `4,500,000` |
| `impermanent_loss_pct` | `float` | V3 IL percentage | `0.0312` |
| `layer1_seconds` | `float` | Wind tunnel wall time | `12.5` |
| `layer2_seconds` | `float` | Crash test wall time | `4.8` |
| `aave_events_ingested` | `int` | Total Aave events loaded | `1,008,023` |
| `aave_event_breakdown` | `dict[str,int]` | Per-type Aave counts | `{supplies: 500000, borrows: 300000, repays: 200000, liquidations: 23, flash_loans: 8000}` |
| `contagion_cascades` | `int` | GNN contagion events | `42` |
| `jit_events` | `int` | JIT liquidity injections | `15` |
| `jit_fees_total` | `float` | JIT fees earned (ETH) | `0.234` |
| `mev_share_rebates` | `float` | MEV-Share rebates (ETH) | `0.089` |
| `bad_debt_total` | `float` | Socialized bad debt (ETH) | `1.234` |
| `bad_debt_events` | `int` | Bad debt event count | `3` |
| `circuit_breaker_triggered` | `bool` | CB fired | `true` |
| `circuit_breaker_step` | `int\|null` | Breach index of CB trigger | `7` |
| `fraud_summary` | `dict` | Alerts by severity/type + last 50 individual alerts | — |
| `credit_scores` | `dict` | Tier distribution, avg/min/max score, profiles | — |
| `ml_anomaly_summary` | `dict` | IsolationForest stats: events_scored, anomalies_detected, mean_score | — |
| `zk_credit_proofs` | `list[dict]` | Per-participant: address, tier, verified, commitment | — |
| `interest_snapshots` | `list[dict]` | Per-breach: utilization_rate, interest_rate, protocol | — |
| `sequencer_downtime_events` | `list[dict]` | Per-window: queued_transactions, cascade_liquidations, estimated_bad_debt, severity | — |
| `governance_attack_results` | `list[dict]` | Per-vector: attack_type, outcome, severity, mitigation_missing | — |
| `llm_attacker_results` | `list[dict]\|null` | Per-round: slippage_pct, loan_amount, gas_used, liquidated | — |
| `llm_agent_rounds` | `list[dict]\|null` | Per-round: agent, action, order_amount, reasoning | — |
| `ai_models_used` | `list[str]` | Model names/descriptions | — |
| `zk_sbt_enabled` | `bool` | Whether ZK-SBT proofs were generated | `true` |
| `attack_type` | `str` | Attack scenario used | `"flash_loan_drain"` |
| `slippage_threshold` | `float` | Effective slippage threshold (%) | `15.0` |
| `total_value_lost` | `float` | Estimated total value lost (ETH) | `2.5` |
| `anomalies_count` | `int` | Total anomalies detected | `8` |

---

## Environment Variables

| Variable | Required | Source | Purpose |
|:---|:---|:---|:---|
| `THEGRAPH_API_KEY` | For ETL | [The Graph Studio](https://thegraph.com/studio/) | Subgraph API authentication |
| `GROQ_API_KEY` | For LLM attacker + `/chat` | [Groq Console](https://console.groq.com/) | LiteLLM → Groq backend |
| `OPENAI_API_KEY` | Alternative | [OpenAI](https://platform.openai.com/) | LiteLLM → OpenAI backend |

```bash
cp .env.example .env
```

---

## License

MIT
