<p align="center">
  <img src="https://img.shields.io/badge/Rust-000000?logo=rust&logoColor=white" />
  <img src="https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white" />
  <img src="https://img.shields.io/badge/Solidity-^0.8.24-363636?logo=solidity&logoColor=white" />
  <img src="https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black" />
  <img src="https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white" />
  <img src="https://img.shields.io/badge/Foundry-Forge%20%2B%20Anvil-orange" />
  <img src="https://img.shields.io/badge/ZK-Groth16%20%2B%20Circom-blueviolet" />
  <img src="https://img.shields.io/badge/License-MIT-blue" />
</p>

# Rust-eze — DeFi Risk & Liquidity Simulation Lab

A full-stack adversarial simulation platform that stress-tests DeFi protocols against flash loan exploits, oracle manipulation, and LLM-driven MEV attacks. The engine replays real on-chain data through a Rust-compiled concentrated-liquidity AMM core with multi-tick crossing, triggers on-chain liquidations on a local Anvil blockchain with compound interest accrual and circuit breakers, trains Graph Attention Networks on 283 weeks of historical DeFi topology data to predict contagion cascades, and protects order flow and credit scores with Groth16 zero-knowledge proofs. A full derivatives suite (perpetual futures with funding rates, options with Black-Scholes pricing) extends the on-chain attack surface, while JIT liquidity provision and MEV-Share rebate mechanisms model real-world Ethereum block-building dynamics.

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
- [ETL Pipeline](#etl-pipeline)
- [API Reference](#api-reference)
- [Frontend](#frontend)
- [Data Sources](#data-sources)
- [Getting Started](#getting-started)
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
│   │   ├── Credit score profiles (tier + multiplier display)                  │
│   │   ├── Interest snapshots    (utilization + rate timeline)                │
│   │   ├── Advanced metrics      (contagion · JIT · MEV-Share)                │
│   │   └── Detailed analysis     (per-agent heatmaps, event logs)             │
│   ├── 3D Network Graph   GNN-risk-colored protocol topology (force-graph)    │
│   ├── Protocol Explorer  sortable table with risk badges (TanStack Table)    │
│   ├── Benchmarking       side-by-side scenario comparison                    │
│   ├── Methodology        mathematical foundations (KaTeX rendering)          │
│   ├── Terminology        28-term DeFi glossary                               │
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
│   └── GET  /health             liveness probe                                │
│                                                                              │
├──────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│   Simulation Engine (simulation_engine.py — 1,750+ lines)                    │
│   ┌─────────────────┐  ┌──────────────────┐  ┌─────────────────────────┐     │
│   │  Layer 1         │  │  Layer 2          │  │  Layer 3                │     │
│   │  Wind Tunnel     │  │  Crash Test       │  │  Scoring & Anomalies   │     │
│   │  ─────────────── │  │  ──────────────── │  │  ───────────────────── │     │
│   │  Rust AMM (PyO3) │  │  Anvil fork pool  │  │  FraudDetector         │     │
│   │  Polars parquet  │  │  Oracle manip     │  │  CreditScoringEngine   │     │
│   │  multiprocessing │  │  Compound interest│  │  AnomalyDetection      │     │
│   │  V3 conc. IL     │  │  Circuit breaker  │  │  V3 impermanent loss   │     │
│   │  Multi-tick xing │  │  CreditScoring    │  │  ZK credit proofs      │     │
│   │  JIT liquidity   │  │  Liquidation      │  │                         │     │
│   │  MEV-Share       │  │  ThreadPoolExec   │  │                         │     │
│   │  Contagion edges │  │                    │  │                         │     │
│   └────────┬────────┘  └────────┬─────────┘  └─────────────────────────┘     │
│            │ breaches > 15%     │                                             │
│            └────────────────────┘                                             │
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
| **Agentic AI** | LiteLLM → Groq (`groq/llama-3.1-8b-instant`), iterative observe→plan→execute→evaluate loop |
| **ML** | PyTorch, PyTorch Geometric (`GATConv`), MLflow experiment tracking, scikit-learn, imbalanced-learn |
| **Blockchain** | Solidity ^0.8.24, Foundry (Forge + Anvil), OpenZeppelin AccessControl, PRBMath-style `rpow` |
| **Derivatives** | PerpetualFutures (funding rate, mark/index price), OptionsVault (Black-Scholes, Greeks, calls/puts) |
| **Zero-Knowledge** | Circom 2.1.0, snarkjs, circomlib (Poseidon + LessEqThan), Groth16 proving system, credit score privacy proofs |
| **API** | FastAPI, Pydantic, Uvicorn, pydantic-settings, LLM-powered `/chat` endpoint |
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
├── codebase_enhancements.md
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
│   ├── api.py                   FastAPI endpoints (10 routes)
│   ├── simulation_engine.py     dual-layer simulation engine (1,750+ lines)
│   ├── agentic_attacker.py      LLM-driven adversarial MEV bot
│   ├── ml_pipeline.py           GAT contagion model training (1,296 lines)
│   ├── fraud_detector.py        5-pattern fraud detection engine
│   ├── credit_scoring.py        dynamic credit/reputation scoring
│   ├── scoring_engine.py        credit + anomaly detection engine
│   ├── web3_client.py           Anvil blockchain client
│   ├── zk_prover.py             Groth16 ZK proof generator (order + credit)
│   ├── download_dexposure.py    DExposure / DeFi Llama data downloader
│   ├── environment.yml          conda env spec (rust_eze_sim)
│   ├── requirements-dev.txt     pytest, httpx, pytest-asyncio
│   │
│   ├── encs_rust/               Rust PyO3 AMM extension
│   │   ├── Cargo.toml           pyo3 0.23, rayon 1.10, rand 0.8
│   │   └── src/lib.rs           AMMPool struct (868 lines, 18 inline tests)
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
│   │   ├── test_simulation_engine.py   18 tests (median, agents, wind tunnel, crash test)
│   │   ├── test_ml_pipeline.py         12 tests (focal loss, GAT shape, normalization)
│   │   └── test_new_features.py        22 tests (JIT, MEV, contagion, V3 IL, ZK, API)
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

The simulation engine (`simulation_engine.py`) runs a three-layer pipeline, orchestrated by `run_simulation()` and tracked via MLflow.

### Layer 1 — Wind Tunnel (Rust AMM)

Replays historical Uniswap V3 swap events through a **Rust-native `AMMPool`** compiled via PyO3. Each swap computes execution price and slippage using the concentrated-liquidity invariant ($x \cdot y = L^2$) with **multi-tick crossing** via a BTreeMap-indexed tick registry.

- **Data**: Lazy Polars scan of `data_output/uniswap/swaps/*.parquet` (configurable, up to 5,000,000 rows — default 10,000 for fast demo)
- **Liquidity**: Read from parquet pool metadata; falls back to `DEFAULT_LIQUIDITY = 1e12` when absent
- **Parallelism**: `multiprocessing.Pool` with configurable worker count
- **Threshold**: Slippage breaches above `SLIPPAGE_THRESHOLD = 15.0%` are forwarded to Layer 2
- **Cap**: Breaches are capped at `MAX_LAYER2_BREACHES = 10` to bound on-chain execution time
- **JIT Liquidity**: `JITLiquidityProvider` injects just-in-time liquidity around large swaps, earning fees and reducing slippage
- **MEV-Share**: `MEVActor` generates backrun bids via `generate_backrun_bid()` and optionally participates in the MEV-Share rebate protocol
- **Contagion**: When `network_map.json` is present, inter-protocol edges amplify slippage through contagion cascades

**Rust AMM Core** (`encs_rust/src/lib.rs` — 868 lines):

| Method | Description |
|:---|:---|
| `AMMPool.new(sqrt_price_x96, tick, liquidity)` | Initialize pool with Uniswap V3 parameters |
| `AMMPool.new_with_ticks(sqrt_price_x96, tick, liquidity, tick_lower, tick_upper)` | Initialize with explicit concentrated-liquidity tick range |
| `AMMPool.from_price(price, liquidity)` | Construct from human-readable price |
| `AMMPool.execute_swap(amount_in, zero_for_one)` | Execute swap with multi-tick crossing, return `(amount_out, exec_price, slippage_pct)` |
| `AMMPool.simulate_flash_crash(drain_pct, n_sims)` | Monte Carlo flash crash via Rayon parallel threads |
| `AMMPool.liquidity_depth_curve(n_points, max_frac)` | Generate `(trade_size, amount_out, slippage)` curve |
| `AMMPool.stress_test_withdrawal(drain_rate, swap, threshold, max_steps)` | Progressive drain until slippage threshold |
| `AMMPool.impermanent_loss()` | V3 concentrated-liquidity IL using tick-range-aware valuation (see formula below) |
| `AMMPool.pool_metrics()` | Current state snapshot as dict |
| `AMMPool.add_tick_liquidity(tick_index, liquidity_net, liquidity_gross)` | Register a tick in the BTreeMap for multi-tick crossing |
| `AMMPool.clear_ticks()` | Reset tick registry |

**Uniswap V3 Impermanent Loss Formula**:

For a concentrated LP position in the range $[p_l, p_u]$ (expressed as $[\sqrt{p_l}, \sqrt{p_u}]$), impermanent loss is computed as:

$$IL = 1 - \frac{V(p_{now})}{V(p_{init})}$$

where the position value function $V(p)$ for one unit of liquidity is:

$$V(p) = \begin{cases}
\frac{p}{\sqrt{p_l}} - \frac{p}{\sqrt{p_u}} & \text{if } \sqrt{p} \le \sqrt{p_l} \\[6pt]
\sqrt{p} - \sqrt{p_l} + \frac{p}{\sqrt{p}} - \frac{p}{\sqrt{p_u}} & \text{if } \sqrt{p_l} < \sqrt{p} < \sqrt{p_u} \\[6pt]
\sqrt{p_u} - \sqrt{p_l} & \text{if } \sqrt{p} \ge \sqrt{p_u}
\end{cases}$$

This replaces the classic V2 formula $1 - \frac{2\sqrt{r}}{1+r}$ with a proper concentrated-liquidity valuation accounting for the LP's chosen tick range.

### Layer 2 — Crash Test (On-Chain)

Each slippage breach spawns a real Web3 transaction pipeline against an **Anvil ephemeral fork**:

1. Deploy the full contract stack (`IdentityRegistry` → `CreditScoring` → `VulnerableLendingPool` → `FlashLoanExploit` → ZK contracts → `ZKSoulboundToken` → `GovernanceDAO`)
2. Bootstrap a victim with KYC, deposit, collateral, and borrow
3. **Crash the oracle** to `breach.slippage_pct`% of original price
4. Attempt liquidation and measure health factor, gas usage, time-to-drain
5. **Restore oracle** before re-establishing the position
6. Record credit events on-chain and advance `TIME_ADVANCE_PER_BREACH = 2400` seconds for compound interest accrual
7. Query `utilizationRate()` and `currentInterestRate()` for interest snapshots

**Timestamp-Based Interest**: The lending pool uses `block.timestamp` for interest accrual (instead of `block.number`), making APY calculations deterministic regardless of Anvil block speed:

$$debt_{new} = debt_{old} \times \left(1 + \frac{r}{seconds\_per\_year}\right)^{\Delta t}$$

where $\Delta t = block.timestamp_{now} - lastInterestTimestamp$ and $seconds\_per\_year = 31{,}536{,}000$.

**Normalized Health Factor**: Health factor is normalized against the collateral factor so that `HF < 1.0` **always** means liquidatable:

$$HF = \frac{collateralValue \times 100}{debt \times collateralFactor}$$

At `collateralFactor = 150%`, a position with `collateral = 1.2 × debt` yields `HF = 0.8` (underwater), correctly triggering liquidation.

**Circuit Breaker**: Intra-block flash loan protection tracks `_blockStartLiquidity` per block. When utilization exceeds 95%, the pool enters a frozen state. Flash loans now temporarily reduce `totalPoolLiquidity` before the circuit breaker check, preventing same-block bypass.

**Parallelism**: `ThreadPoolExecutor` with configurable `crash_workers`

### Layer 3 — Scoring & Anomaly Detection

After layers 1 and 2 complete, the engine runs post-hoc analysis:

- **Fraud Detection**: Ingests all swap events, oracle updates, and LP mint/burn data into `FraudDetector`
- **Credit Scoring**: Merges per-batch `CreditScoringEngine` summaries across all crash test batches
- **Anomaly Detection**: Feeds events through `AnomalyDetectionEngine` (IsolationForest, wash trading, flash loan, price manipulation) with per-event scatter plot data
- **Impermanent Loss**: Computes V3 concentrated-liquidity IL from the pool's tick range using `concentrated_position_value()`
- **ZK Credit Proofs**: For each credit-scored participant, generates a Groth16 proof attesting their tier (AAA/AA/A/BBB/BB/B) without revealing the raw score
- **L2 Sequencer Downtime**: Simulates oracle staleness during sequencer outages and estimates cascading liquidation impact
- **Governance Attack Modeling**: Models flash-loan vote hijacking and short-window surprise proposal attacks

### Agent Archetypes

The wind tunnel injects traffic from six agent types:

| Agent | Behavior | Parameters |
|:---|:---|:---|
| `RetailAgent` | Small randomized non-directional flow | `max_trade_size` |
| `PredatoryLiquidator` | Large directional swaps to crash price; liquidates when slippage > threshold | `attack_volume` |
| `ArbitrageBot` | Exploits price divergence between pool and reference oracle | `reference_price` |
| `MEVActor` | Frontrunning / sandwich attacks with optional MEV-Share backrun bidding | `victim_amount`, `victim_zfo`, `mev_share_enabled` |
| `JITLiquidityProvider` | Injects concentrated liquidity around large swaps, earns fees, withdraws after | `min_swap_size`, `range_ticks`, `liquidity_amount` |
| `ContagionAmplifier` | Inter-protocol edge weight amplifies slippage when contagion edges are loaded | `network_map.json` edges |

### Cross-Protocol Contagion

When `data/output/network_map.json` is present (generated by the ML pipeline from DExposure data), the engine loads inter-protocol credit exposure edges. During each wind tunnel round, the maximum contagion weight $w_{max} \in [0, 1]$ from neighboring protocols is used to amplify slippage:

$$slippage_{effective} = slippage_{base} \times (1 + w_{max})$$

This models cascading failures where distress in one protocol propagates through shared collateral and lending relationships.

---

## Smart Contracts

Eight Solidity contracts deployed to Anvil for simulation (plus three new governance/identity contracts):

### VulnerableLendingPool.sol

Collateralized lending market with **intentional vulnerabilities** for adversarial testing:

- **Timestamp-Based Interest**: Uses `rpow()` (PRBMath exponentiation-by-squaring) for continuous compounding based on `block.timestamp`:
  - Base rate + slope model below optimal utilization, jump rate above
  - Time-based: $debt \times rpow(1 + r_{second}, \Delta t, 10^{18})$ where $\Delta t$ is in seconds
  - `SECONDS_PER_YEAR = 31,536,000` for deterministic APY regardless of block speed
  - Configurable: `baseInterestRate`, `slopeRate`, `optimalUtilization`, `jumpMultiplier`
- **Normalized Health Factor**: `HF = (collateralValue × 100) / (debt × collateralFactor)` — HF < 1.0 **always** means liquidatable
- **Circuit Breaker**: Intra-block flash loan protection via `_blockStartLiquidity`
  - Tracks per-block liquidity snapshots to detect within-block manipulation
  - Flash loans temporarily reduce `totalPoolLiquidity` before CB check
  - `circuitBreakerTriggered` flag, blocks all new borrows while active
- **Credit Scoring Integration**: Optional `CreditScoring` contract reference
  - Borrow amounts scaled by `borrowMultiplier` based on participant credit score
  - Credit events (`recordBorrow`, `recordRepayment`, `recordLiquidation`) recorded on-chain
- **Partial Liquidation**: Seizes 50% of collateral + configurable bonus (default 5%), clears proportional debt
- **Full Liquidation**: Fallback when `partialLiquidation = false`
- **Flash Loans**: No fee, no access control — exploitable by design
- **Oracle**: `updateOraclePrice()` has **no access control** — anyone can manipulate
- **Borrowing Cap**: Optional max total borrows across all users

### PerpetualFutures.sol

On-chain perpetual futures exchange with real funding rate mechanics:

- **Position Management**: Open long/short positions with configurable leverage (up to `maxLeverage`, default 20x)
- **Funding Rate Engine**: Hourly funding payments computed from mark-index price divergence
  - $r_{funding} = clamp\left(\frac{p_{mark} - p_{index}}{p_{index}}, -0.1\%, +0.1\%\right)$
  - Longs pay shorts when $p_{mark} > p_{index}$ and vice versa
- **Mark Price Oracle**: Owner-set mark price drives P&L and liquidation calculations
- **Liquidation**: Positions whose margin falls below maintenance requirement (5% of notional) are liquidated with a 1% penalty
- **P&L Tracking**: Unrealized P&L computed from entry price vs. current mark price with leverage scaling
- **Events**: `PositionOpened`, `PositionClosed`, `PositionLiquidated`, `FundingPaid`, `MarkPriceUpdated`

### OptionsVault.sol

European-style options vault with on-chain Black-Scholes pricing:

- **Option Types**: Calls and puts with configurable strike, expiry, and implied volatility
- **Black-Scholes Pricing**: Approximated on-chain using Abramowitz & Stegun CDF estimation:
  - $C = S \cdot \Phi(d_1) - K \cdot e^{-rT} \cdot \Phi(d_2)$
  - $P = K \cdot e^{-rT} \cdot \Phi(-d_2) - S \cdot \Phi(-d_1)$
  - where $d_1 = \frac{\ln(S/K) + (r + \sigma^2/2)T}{\sigma\sqrt{T}},\quad d_2 = d_1 - \sigma\sqrt{T}$
- **Greeks**: On-chain computation of delta ($\Delta$) for position hedging
- **Settlement**: Cash-settled at expiry; ITM payoff = intrinsic value
- **Configurable**: `riskFreeRate`, initial `impliedVolatility`, premium tracking
- **Events**: `OptionWritten`, `OptionBought`, `OptionSettled`, `VolatilityUpdated`

### FlashLoanExploit.sol

Multi-step flash loan attack contract:

```
1. flashLoan(amount)      → borrow pool funds
2. updateOraclePrice(1)   → crash oracle to near-zero
3. liquidate(victim)      → seize undercollateralized position
4. updateOraclePrice(old) → restore oracle
5. repay flash loan       → pocket seized collateral as profit
```

### IdentityRegistry.sol

RBAC contract (extends OpenZeppelin `AccessControl`) with 8 roles:

| Role | Purpose |
|:---|:---|
| `ADMIN_ROLE` | Contract owner, can assign/revoke roles |
| `RETAIL_ROLE` | Standard retail participant |
| `WHALE_ROLE` | High-volume participant |
| `LIQUIDATOR_ROLE` | Authorized to liquidate positions |
| `AUDITOR_ROLE` | Read-only compliance role |
| `INSTITUTIONAL_LENDER_ROLE` | Institutional DeFi onboarding |
| `BORROWER_ROLE` | Borrowing authorization |
| `ARBITRAGEUR_ROLE` | Arbitrage bot authorization |

Tracks: `kycLabel`, `onboardedAt` (block number), `institutionName`, `totalOnboarded`.

### CreditScoring.sol

On-chain dynamic credit scoring (mirrors `credit_scoring.py`):

- **Score range**: 0–1000 (scaled `1e18`)
- **Four weighted components**: repayment (35), collateral (25), exposure (20), interaction (20)
- **Derived limits**:
  - $\text{borrowMultiplier} = \frac{score}{BASE\_SCORE}$ — range 0.5x–2.0x
  - $\text{interestMultiplier} = 2.0 - \frac{score}{MAX\_SCORE}$ — range 0.5x–2.0x (lower score = higher rate)
- **Events**: `ScoreUpdated`, `RepaymentRecorded`, `LiquidationRecorded`, `CollateralChanged`, `BorrowRecorded`

### PrivateOrderRouter.sol

Commit-reveal privacy layer using ZK proofs to prevent MEV front-running:

```
Phase 1: commit(commitment, maxAllowed)
    → stores hash on-chain, hides actual order size
    → MIN_COMMIT_DELAY = 1 block

Phase 2: revealAndExecute(orderSize, salt, proof)
    → Groth16Verifier checks: Poseidon(orderSize, salt) == commitment
                           AND orderSize ≤ maxAllowed
    → forwards borrow() to lending pool on success
```

### Groth16Verifier.sol

Auto-generated by snarkjs. BN254 elliptic curve pairing for on-chain Groth16 proof verification. Contains hardcoded verification key constants (alpha, beta, gamma, delta, IC points).

### ZKSoulboundToken.sol

Non-transferable ERC-721 (Soulbound Token) minted only upon successful zero-knowledge proof verification:

- **SBT Model**: Overrides `_update()` to block all transfers — tokens are permanently bound to the minting address
- **ZK-Gated Minting**: `mint()` requires a valid Groth16 proof via the deployed `Groth16Verifier`
- **Commitment Tracking**: Stores Poseidon hash commitment on-chain (no plaintext credit data)
- **Replay Protection**: Tracks used commitments to prevent proof reuse
- **Re-Minting**: Existing SBT is burned and replaced when a new proof is submitted
- **Revocation**: Admin can revoke SBTs (e.g., KYC expiry)
- **Events**: `SBTMinted`, `SBTRevoked`

### GovernanceDAO.sol

Minimal on-chain governance with **deliberately exposed attack surfaces** for simulation:

- **Flash-Loan Voting** (vulnerability): No snapshot — token balance at vote-time determines weight
- **Short Voting Period** (vulnerability): `VOTING_PERIOD = 10` seconds — proposals pass before community reacts
- **No Quorum** (vulnerability): A single large balance can pass any proposal
- **No Timelock** (vulnerability): Proposals execute immediately after passing
- **Proposal Lifecycle**: Create → Vote → Finalize → Execute
- **Events**: `ProposalCreated`, `Voted`, `ProposalExecuted`, `ParameterChanged`

### GovernanceToken.sol

Simple ERC-20 governance token with owner-controlled minting. Initial supply of 1M GOV tokens.

---

## Zero-Knowledge Proofs

The ZK layer implements two privacy mechanisms using the Groth16 proving system:

### Private Order Commitments

**Circuit** (`order_commit.circom`):

```circom
template OrderCommitment() {
    signal input orderSize;       // private
    signal input salt;            // private
    signal input commitment;      // public
    signal input maxAllowed;      // public

    Poseidon(orderSize, salt) === commitment    // binding
    orderSize <= maxAllowed                     // range check (252-bit)
}
```

**Build pipeline** (`build_circuit.sh`):

1. Compile circom → WASM + R1CS
2. Powers of Tau ceremony (BN128, 2^14 constraints)
3. Circuit-specific zkey generation
4. Verification key export
5. Solidity verifier export → `Groth16Verifier.sol`

**Python prover** (`zk_prover.py`):

```python
from zk_prover import ZKProver

prover = ZKProver()
result = prover.generate_proof(order_size=3e18, max_allowed=5e18)
# result: {commitment, salt, proof: {a, b, c}, public_inputs, verified: True}
```

### Credit Score Privacy Proofs

ZK proofs that attest a participant's credit tier (AAA/AA/A/BBB/BB/B) without revealing the underlying numeric score. This enables privacy-preserving lending:

```python
from zk_prover import generate_credit_proof

proof = generate_credit_proof(score=750, address="0x1234...")
# proof: {address, tier: "AAA", proof_valid: True, commitment, ...}
```

**Tier thresholds**:

| Tier | Score Range | Borrow Multiplier |
|:---|:---|:---|
| AAA | ≥ 800 | 2.0x |
| AA | ≥ 700 | 1.6x |
| A | ≥ 600 | 1.3x |
| BBB | ≥ 500 | 1.0x |
| BB | ≥ 350 | 0.7x |
| B | < 350 | 0.5x |

The proof is included in the simulation response under `zk_credit_proofs` and is queryable per-address via `GET /credit/{address}/zk-proof`.

Poseidon hash computation uses `circomlibjs` via a Node.js helper (`poseidon_hash.mjs`).

---

## Machine Learning Pipeline

**Model**: `ContagionGAT` — 3-layer Graph Attention Network

| Parameter | Value |
|:---|:---|
| Feature dimension | 14 |
| Hidden dimension | 128 |
| Attention heads | 4 |
| Loss function | Focal Loss ($\alpha = 0.75$, $\gamma = 2.0$) |
| Learning rate | $5 \times 10^{-4}$ with weight decay $10^{-4}$ |
| Epochs | 300 (early stopping, patience = 40) |
| Train / Val / Test | 70% / 15% / 15% (temporal split) |

**Architecture**:

```
Input (14-d features)
  → GATConv(14, 128, heads=4) → BatchNorm → ELU → Dropout(0.3)
  → GATConv(512, 128, heads=4) → BatchNorm → ELU → Dropout(0.3) + Residual
  → GATConv(512, 128, heads=1)  → BatchNorm → ELU
  → Linear(128, 64) → ReLU → Dropout(0.3)
  → Linear(64, 32) → ReLU → Dropout(0.3)
  → Linear(32, 2) → output
```

**Focal Loss** handles extreme class imbalance in crash prediction:

$$FL(p_t) = -\alpha_t \cdot (1 - p_t)^\gamma \cdot \log(p_t)$$

**Variants**:
- `ContagionGAT` — binary classification (crash / no crash)
- `ContagionGATRegression` — bounded $[0, 1]$ TVL drop prediction (sigmoid output)

**Data**: 283 weekly snapshots from DExposure temporal graph (2020–2025), requiring `MIN_NODE_APPEARANCES = 20` for inclusion. Labels generated from historical TVL drops exceeding `CRASH_THRESHOLD = 30%` on pools with `MIN_SIZE = 1,000,000`.

**GNNExplainer**: Identifies top-k contagion pathways from any node, returning edge importance scores and neighboring protocol contagion potential.

---

## Fraud Detection

`FraudDetector` (`fraud_detector.py`) implements five detection patterns:

| Pattern | Method | Signal |
|:---|:---|:---|
| **Wash Trading** | Circular volume analysis, self-referencing flows | Repeated same-size trades in short windows |
| **Oracle Manipulation** | Z-score on price update series | Anomalous price deviations ($\|z\| > 3\sigma$) |
| **Flash Loan Attack** | Large borrow + immediate repay within single tx context | Volume spike + zero net position change |
| **Liquidity Poisoning** | Strategic LP add/remove pattern detection | High-frequency mint/burn from same actor |
| **Coordinated Pump-Dump** | Multi-agent collusion detection | Synchronized directional volume across actors |

**Severity levels**: `LOW`, `MEDIUM`, `HIGH`, `CRITICAL`

Each alert includes: `alert_type`, `severity`, `confidence` (0–1), `description`, `evidence`, `timestamp`, `actor`.

---

## Credit Scoring

Dual-layer credit scoring system (on-chain + off-chain) with ZK privacy:

**Off-chain** (`credit_scoring.py`):

- Score range: `MIN_SCORE = 50` to `MAX_SCORE = 1000`, starting at `BASE_SCORE = 500`
- `CreditProfile` tracks: borrows, repayments, late repayments, liquidations, collateral posted/withdrawn, peak/current exposure, interaction history
- Dynamic multipliers adjust borrowing limits and interest rates based on score
- ZK tier proofs generated post-scoring for privacy-preserving attestation

**On-chain** (`CreditScoring.sol`):

- Events recorded: `recordBorrow`, `recordRepayment`, `recordLiquidation`, `recordCollateralChange`
- Score recalculated on every event with 4 weighted components
- Derived `borrowMultiplier` and `interestMultiplier` readable by lending pool
- `VulnerableLendingPool` optionally queries `CreditScoring` to cap borrows

---

## Agentic Attacker (LLM-MEV Bot)

`agentic_attacker.py` implements an LLM-driven adversarial agent that iteratively discovers and executes MEV strategies:

**Loop** (`run_agent_loop`):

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

**Model**: `groq/llama-3.1-8b-instant` via LiteLLM (configurable — supports Groq / OpenAI backends)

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

**Configuration** (`PipelineSettings`):

| Setting | Default |
|:---|:---|
| `max_concurrency` | 5 |
| `max_retries` | 6 (exponential backoff, base 1.5s) |
| `page_size` | 1,000 |
| `top_pools` | 50 |
| `lookback_days` | 365 |
| `chunk_rows` | 500,000 |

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
| `num_workers` | `int` | `4` | Multiprocessing workers for Layer 1 |
| `crash_workers` | `int` | `4` | Thread pool size for Layer 2 |
| `enable_llm_attacker` | `bool` | `false` | Enable LLM-driven agentic attacker |
| `llm_rounds` | `int` | `5` | Number of LLM attack rounds |
| `pool_price` | `float` | `2000.0` | Initial AMM pool price |
| `pool_liquidity` | `float` | `1e12` | Initial pool liquidity (read from parquet when available) |
| `max_rows` | `int` | `10,000` | Max swap events to process (range: 1,000–500,000) |

**Response body** (`SimulationResponse`):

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
| `anomalies_count` | `int` | Total anomaly count |
| `fraud_summary` | `dict \| null` | Fraud detection summary |
| `credit_scores` | `dict \| null` | Credit scoring profiles with tier multipliers |
| `interest_snapshots` | `dict[] \| null` | Utilization / interest rate history per breach |
| `zk_credit_proofs` | `dict[]` | ZK tier proofs for each scored participant |
| `contagion_cascades` | `int` | Number of contagion-amplified breaches |
| `jit_events` | `int` | JIT liquidity provision events |
| `jit_fees_total` | `float` | Total fees earned by JIT providers |
| `mev_share_rebates` | `float` | Total MEV-Share rebates paid to users |
| `circuit_breaker_triggered` | `bool` | Whether the circuit breaker activated |
| `circuit_breaker_step` | `int \| null` | Breach index that triggered the circuit breaker |

### `POST /chat`

LLM-powered conversational explanation of simulation results.

**Request body** (`ChatRequest`):

| Field | Type | Description |
|:---|:---|:---|
| `message` | `str` | User question about the simulation |

**Response body** (`ChatResponse`):

| Field | Type | Description |
|:---|:---|:---|
| `response` | `str` | LLM-generated explanation |
| `evidence` | `list[str]` | Supporting data points |

### `GET /topology`

GNN-scored DeFi protocol network with nodes, edges, and risk scores.

### `GET /topology/{node_id}/explain`

GNNExplainer analysis: top-k contagion pathways with edge importance scores.

### `GET /fraud/summary` · `GET /credit/summary` · `GET /credit/{address}`

Fraud detection, credit scoring summary, and individual profile lookup from the most recent simulation run.

### `GET /credit/{address}/zk-proof`

Generate a ZK privacy proof for a participant's credit tier. Returns the tier (AAA–B), proof commitment, and verification status without revealing the raw numeric score.

---

## Frontend

Eight-page React SPA with 3D visualizations:

| Route | Page | Features |
|:---|:---|:---|
| `/` | **Landing** | Animated hero globe (Three.js), platform stats, feature cards |
| `/simulation` | **Simulation** | Parameter controls, slippage/IL charts, LLM attacker log, credit score profiles, interest snapshots, advanced metrics (contagion · JIT · MEV-Share), detailed analysis modal |
| `/protocols` | **Protocol Explorer** | Sortable/filterable table with risk tier badges |
| `/benchmarking` | **Benchmarking** | Side-by-side scenario comparison (Plotly) |
| `/methodology` | **Methodology** | Mathematical foundations (KaTeX), AMM invariants, GNN architecture |
| `/implementation` | **Implementation** | Live 3D network topology, system architecture |
| `/terminology` | **Terminology** | 28-term DeFi glossary with expandable definitions |
| `/how-to-use` | **How To Use** | Simulation parameter guide + preset attack scenarios |

### Simulation Dashboard

The simulation page renders the full `SimulationResponse` payload:

| Panel | Data Source |
|:---|:---|
| **Metrics Bar** | `max_slippage`, `total_breaches`, `total_liquidated`, `time_to_drain`, `total_gas`, `impermanent_loss_pct` |
| **Slippage Chart** | `slippage_curve[]` — volume vs slippage percentage (Recharts area chart) |
| **IL Chart** | `slippage_curve[]` — cumulative V3 impermanent loss timeline |
| **LLM Attacker Log** | `llm_attacker_results[]` — per-round strategy, profit, slippage, amount |
| **Credit Scores** | `credit_scores.profiles[]` — tier badge, score bar, multiplier display |
| **Interest Snapshots** | `interest_snapshots[]` — utilization rate vs interest rate timeline |
| **Advanced Metrics** | `contagion_cascades`, `jit_events`, `mev_share_rebates` |
| **Circuit Breaker** | `circuit_breaker_triggered`, `circuit_breaker_step` |
| **Anomalies** | `anomalies[]`, `anomalies_count` |
| **Detailed Analysis** | Post-simulation modal with DeFi event breakdown, per-agent heatmaps |

---

## Data Sources

| Source | Data |
|:---|:---|
| **DExposure** (`github.com/dthinkr/DeXposure`) | 283 weekly inter-protocol credit exposure snapshots (2020–2025) |
| **DeFi Llama** (`api.llama.fi`) | Daily TVL per protocol, protocol metadata |
| **DeFi Llama Stables** (`stablecoins.llama.fi`) | Stablecoin market cap and peg deviation time series |
| **Uniswap V3** (The Graph) | Swap, Mint, Burn events from top 50 pools |
| **Aave V3** (The Graph) | Supply, Borrow, Repay, Liquidation, Flash Loan events |

---

## Getting Started

### Prerequisites

- **Conda** (Miniconda or Miniforge)
- **Rust** toolchain (`rustup`)
- **Foundry** (`curl -L https://foundry.paradigm.xyz | bash && foundryup`)
- **Node.js** ≥ 18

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

## Running Tests

```bash
# All tests (71 Solidity + 52 Python + 18 Rust = 141 total)
./scripts/run-tests.sh

# Solidity (71 tests — lending pool, perpetual futures, options vault, identity registry)
cd backend/blockchain && forge test -vv

# Python (52 tests — simulation engine, ML pipeline, new features)
cd backend && conda run -n rust_eze_sim python -m pytest tests/ -v

# Rust (18 tests — AMM core, V3 IL, multi-tick crossing, concentrated positions)
cd backend/encs_rust && cargo test

# ZK prover self-test
cd backend && conda run -n rust_eze_sim python zk_prover.py
```

**Test breakdown**:

| Suite | Count | Coverage |
|:---|:---|:---|
| `VulnerableLendingPool.t.sol` | 26 | Timestamp interest (`vm.warp`), normalized HF, intra-block circuit breaker, flash loan CB bypass, partial/full liquidation |
| `PerpetualFutures.t.sol` | 15+ | Position open/close, funding rate, mark price, liquidation, leverage limits |
| `OptionsVault.t.sol` | 15+ | Black-Scholes pricing, delta, settlement, call/put parity, volatility updates |
| `IdentityRegistry.t.sol` | 8 | RBAC, KYC, role assignment, multi-role management |
| `test_simulation_engine.py` | 18 | Median, wind tunnel, crash test, agent behavior, scoring |
| `test_ml_pipeline.py` | 12 | Focal loss, GAT shape, normalization, temporal split |
| `test_new_features.py` | 22 | JIT liquidity (5), MEV-Share (4), contagion (4), V3 IL (4), ZK proofs (3), API model (2) |
| `lib.rs` (inline) | 18 | Swap execution, slippage, flash crash, V3 IL, concentrated positions, tick crossing |

---

## Environment Variables

| Variable | Required | Source | Purpose |
|:---|:---|:---|:---|
| `THEGRAPH_API_KEY` | For ETL | [The Graph Studio](https://thegraph.com/studio/) | Subgraph API authentication |
| `GROQ_API_KEY` | For LLM attacker + `/chat` | [Groq Console](https://console.groq.com/) | LiteLLM → Groq backend |
| `OPENAI_API_KEY` | Alternative | [OpenAI](https://platform.openai.com/) | LiteLLM → OpenAI backend |

Copy `.env.example` to `.env` and fill in values:

```bash
cp .env.example .env
```

---

## License

MIT
