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

A full-stack adversarial simulation platform that stress-tests DeFi protocols against flash loan exploits, oracle manipulation, and LLM-driven MEV attacks. The engine replays real on-chain data through a Rust-compiled AMM core, triggers on-chain liquidations on a local Anvil blockchain, trains Graph Attention Networks on 283 weeks of historical DeFi topology data to predict contagion cascades, and protects order flow with Groth16 zero-knowledge proofs.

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
│   ├── POST /simulate       dual-layer engine + optional LLM attacker         │
│   ├── GET  /topology       GNN-scored protocol graph (nodes + edges)         │
│   ├── GET  /topology/{id}/explain   GNNExplainer contagion pathways          │
│   ├── GET  /fraud/summary  fraud detection alerts from last run              │
│   ├── GET  /credit/summary credit scoring profiles from last run             │
│   ├── GET  /credit/{addr}  individual participant credit profile             │
│   └── GET  /health         liveness probe                                    │
│                                                                              │
├──────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│   Simulation Engine (simulation_engine.py — 998 lines)                       │
│   ┌─────────────────┐  ┌──────────────────┐  ┌─────────────────────────┐     │
│   │  Layer 1         │  │  Layer 2          │  │  Layer 3                │     │
│   │  Wind Tunnel     │  │  Crash Test       │  │  Scoring & Anomalies   │     │
│   │  ─────────────── │  │  ──────────────── │  │  ───────────────────── │     │
│   │  Rust AMM (PyO3) │  │  Anvil fork pool  │  │  FraudDetector         │     │
│   │  Polars parquet  │  │  Oracle manip     │  │  CreditScoringEngine   │     │
│   │  multiprocessing │  │  ThreadPoolExec   │  │  AnomalyDetection      │     │
│   │  slippage calc   │  │  Liquidation      │  │  Impermanent loss      │     │
│   │  agent archetypes│  │  Interest accrual │  │                         │     │
│   └────────┬────────┘  └────────┬─────────┘  └─────────────────────────┘     │
│            │ breaches > 15%     │                                             │
│            └────────────────────┘                                             │
│                                                                              │
├──────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│   On-Chain Layer  (Foundry · Solidity ^0.8.24 · Anvil ephemeral chain)       │
│   ├── VulnerableLendingPool   collateral, borrow, liquidate, flash loan      │
│   ├── FlashLoanExploit        5-step oracle manipulation attack              │
│   ├── IdentityRegistry        RBAC / KYC roles (OpenZeppelin AccessControl)  │
│   ├── CreditScoring           on-chain dynamic credit scoring (0–1000)       │
│   ├── PrivateOrderRouter      commit-reveal + ZK proof (front-run defense)   │
│   └── Groth16Verifier         on-chain BN254 pairing verification            │
│                                                                              │
├──────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│   ZK Layer  (Circom 2.1.0 · snarkjs · Poseidon hash · Groth16)              │
│   ├── order_commit.circom     commitment = Poseidon(orderSize, salt)         │
│   ├── zk_prover.py            Python proof generation (subprocess → snarkjs) │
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
| **AMM Core** | Rust (edition 2024), PyO3 0.23, Rayon 1.10, rand 0.8 — compiled to native via Maturin |
| **Simulation** | Python 3.11, Polars (lazy parquet scan), `multiprocessing` + `ThreadPoolExecutor` |
| **Agentic AI** | LiteLLM → Groq / OpenAI (`openai/gpt-oss-120b`), iterative observe→plan→execute→evaluate loop |
| **ML** | PyTorch, PyTorch Geometric (`GATConv`), MLflow experiment tracking, scikit-learn, imbalanced-learn |
| **Blockchain** | Solidity ^0.8.24, Foundry (Forge + Anvil), OpenZeppelin AccessControl |
| **Zero-Knowledge** | Circom 2.1.0, snarkjs, circomlib (Poseidon + LessEqThan), Groth16 proving system |
| **API** | FastAPI, Pydantic, Uvicorn, pydantic-settings |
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
│   ├── run-etl.sh               ETL pipeline (The Graph → Parquet)
│   ├── run-train.sh             train GNN contagion model
│   └── run-tests.sh             forge test -vv
│
├── backend/
│   ├── api.py                   FastAPI endpoints (7 routes)
│   ├── simulation_engine.py     dual-layer simulation engine (998 lines)
│   ├── agentic_attacker.py      LLM-driven adversarial MEV bot
│   ├── ml_pipeline.py           GAT contagion model training (1296 lines)
│   ├── fraud_detector.py        5-pattern fraud detection engine
│   ├── credit_scoring.py        dynamic credit/reputation scoring
│   ├── scoring_engine.py        credit + anomaly detection engine
│   ├── web3_client.py           Anvil blockchain client
│   ├── zk_prover.py             Groth16 ZK proof generator
│   ├── download_dexposure.py    DExposure / DeFi Llama data downloader
│   ├── environment.yml          conda env spec (rust_eze_sim)
│   ├── requirements-dev.txt     pytest, httpx, pytest-asyncio
│   │
│   ├── encs_rust/               Rust PyO3 AMM extension
│   │   ├── Cargo.toml           pyo3 0.23, rayon 1.10, rand 0.8
│   │   └── src/lib.rs           AMMPool struct (498 lines, 7 inline tests)
│   │
│   ├── blockchain/              Foundry project
│   │   ├── foundry.toml
│   │   ├── src/
│   │   │   ├── VulnerableLendingPool.sol   lending pool with interest curves
│   │   │   ├── FlashLoanExploit.sol        5-step flash loan attack
│   │   │   ├── IdentityRegistry.sol        RBAC / KYC with 8 roles
│   │   │   ├── CreditScoring.sol           on-chain credit scoring (0–1000)
│   │   │   ├── PrivateOrderRouter.sol      commit-reveal + ZK verification
│   │   │   └── Groth16Verifier.sol         auto-generated BN254 verifier
│   │   ├── test/
│   │   │   ├── VulnerableLendingPool.t.sol 13 tests
│   │   │   └── IdentityRegistry.t.sol      8 tests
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
│   │   └── test_ml_pipeline.py         12 tests (focal loss, GAT shape, normalization)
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

Replays historical Uniswap V3 swap events through a **Rust-native `AMMPool`** compiled via PyO3. Each swap computes execution price and slippage at nanosecond throughput using constant-product AMM math ($x \cdot y = L^2$).

- **Data**: Lazy Polars scan of `data_output/uniswap/swaps/*.parquet` (up to 50,000 rows)
- **Parallelism**: `multiprocessing.Pool` with configurable worker count
- **Threshold**: Slippage breaches above `SLIPPAGE_THRESHOLD = 15.0%` are forwarded to Layer 2
- **Cap**: Breaches are capped at `MAX_LAYER2_BREACHES = 10` to bound on-chain execution time

**Rust AMM Core** (`encs_rust/src/lib.rs` — 498 lines):

| Method | Description |
|:---|:---|
| `AMMPool.new(sqrt_price_x96, tick, liquidity)` | Initialize pool with Uniswap V3 parameters |
| `AMMPool.from_price(price, liquidity)` | Construct from human-readable price |
| `AMMPool.execute_swap(amount_in, zero_for_one)` | Execute swap, return `(amount_out, exec_price, slippage_pct)` |
| `AMMPool.simulate_flash_crash(drain_pct, n_sims)` | Monte Carlo flash crash via Rayon parallel threads |
| `AMMPool.liquidity_depth_curve(n_points, max_frac)` | Generate `(trade_size, amount_out, slippage)` curve |
| `AMMPool.stress_test_withdrawal(drain_rate, swap, threshold, max_steps)` | Progressive drain until slippage threshold |
| `AMMPool.impermanent_loss()` | IL as percentage: $1 - \frac{2\sqrt{r}}{1+r}$ where $r = p_{now}/p_{init}$ |
| `AMMPool.pool_metrics()` | Current state snapshot as dict |

### Layer 2 — Crash Test (On-Chain)

Each slippage breach spawns a real Web3 transaction pipeline against an **Anvil ephemeral fork**:

1. Deploy the full contract stack (`IdentityRegistry` → `CreditScoring` → `VulnerableLendingPool` → `FlashLoanExploit` → ZK contracts)
2. Bootstrap a victim with KYC, deposit, collateral, and borrow
3. **Crash the oracle** to `breach.slippage_pct`% of original price
4. Attempt liquidation and measure health factor, gas usage, time-to-drain
5. **Restore oracle** before re-establishing the position
6. Record credit events on-chain and advance `BLOCK_ADVANCE_PER_BREACH = 200` blocks for interest accrual
7. Query `utilizationRate()` and `currentInterestRate()` for interest snapshots

**Parallelism**: `ThreadPoolExecutor` with configurable `crash_workers`

### Layer 3 — Scoring & Anomaly Detection

After layers 1 and 2 complete, the engine runs post-hoc analysis:

- **Fraud Detection**: Ingests all swap events, oracle updates, and LP mint/burn data into `FraudDetector`
- **Credit Scoring**: Merges per-batch `CreditScoringEngine` summaries across all crash test batches
- **Anomaly Detection**: Feeds events through `AnomalyDetectionEngine` (wash trading, flash loan, price manipulation)
- **Impermanent Loss**: Computes IL from first/last pool price using the standard formula

### Agent Archetypes

The wind tunnel injects traffic from four agent types:

| Agent | Behavior | Parameters |
|:---|:---|:---|
| `RetailAgent` | Small randomized non-directional flow | `max_trade_size` |
| `PredatoryLiquidator` | Large directional swaps to crash price; liquidates when slippage > threshold | `attack_volume` |
| `ArbitrageBot` | Exploits price divergence between pool and reference oracle | `reference_price` |
| `MEVActor` | Frontrunning / sandwich attacks (frontrun + victim + backrun) | `victim_amount`, `victim_zfo` |

---

## Smart Contracts

Six Solidity contracts deployed to Anvil for simulation:

### VulnerableLendingPool.sol

Collateralized lending market with **intentional vulnerabilities** for adversarial testing:

- **Interest Rate Model**: $r = r_{base} + r_{slope} \times u$ below optimal utilization, jump rate above
  - Configurable: `baseInterestRate`, `slopeRate`, `optimalUtilization`
  - Interest accrues per-block: $I = \frac{debt \times rate \times blocks}{2{,}628{,}000 \times 10^{18}}$
- **Partial Liquidation**: Seizes 50% of collateral + configurable bonus (default 5%), clears proportional debt
- **Full Liquidation**: Fallback when `partialLiquidation = false`
- **Flash Loans**: No fee, no access control — exploitable by design
- **Oracle**: `updateOraclePrice()` has **no access control** — anyone can manipulate
- **Borrowing Cap**: Optional max total borrows across all users
- **Position struct**: `{collateral, debt, lastInterestBlock}`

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

---

## Zero-Knowledge Proofs

The ZK layer implements **private order commitments** using the Groth16 proving system:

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

Dual-layer credit scoring system (on-chain + off-chain):

**Off-chain** (`credit_scoring.py`):

- Score range: `MIN_SCORE = 50` to `MAX_SCORE = 1000`, starting at `BASE_SCORE = 500`
- `CreditProfile` tracks: borrows, repayments, late repayments, liquidations, collateral posted/withdrawn, peak/current exposure, interaction history
- Dynamic multipliers adjust borrowing limits and interest rates based on score

**On-chain** (`CreditScoring.sol`):

- Events recorded: `recordBorrow`, `recordRepayment`, `recordLiquidation`, `recordCollateralChange`
- Score recalculated on every event with 4 weighted components
- Derived `borrowMultiplier` and `interestMultiplier` readable by lending pool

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

**Model**: `openai/gpt-oss-120b` via LiteLLM (supports Groq / OpenAI backends)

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
| `synthetic_oracle_lag_ms` | `float` | `500` | Simulated oracle latency in milliseconds |
| `num_workers` | `int` | `4` | Multiprocessing workers for Layer 1 |
| `crash_workers` | `int` | `2` | Thread pool size for Layer 2 |
| `enable_llm_attacker` | `bool` | `false` | Enable LLM-driven agentic attacker |
| `llm_rounds` | `int` | `5` | Number of LLM attack rounds |
| `pool_price` | `float` | `500.0` | Initial AMM pool price |
| `pool_liquidity` | `float` | `1e12` | Initial pool liquidity |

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
| `impermanent_loss_pct` | `float` | Impermanent loss percentage |
| `slippage_curve` | `SlippageCurve[]` | Volume vs slippage data points |
| `anomalies` | `dict[]` | Detected anomalies |
| `fraud_summary` | `dict \| null` | Fraud detection summary |
| `credit_scores` | `dict \| null` | Credit scoring profiles |
| `interest_snapshots` | `dict[] \| null` | Utilization / interest rate history |

### `GET /topology`

GNN-scored DeFi protocol network with nodes, edges, and risk scores.

### `GET /topology/{node_id}/explain`

GNNExplainer analysis: top-k contagion pathways with edge importance scores.

### `GET /fraud/summary` · `GET /credit/summary` · `GET /credit/{address}`

Fraud detection, credit scoring summary, and individual profile lookup from the most recent simulation run.

---

## Frontend

Eight-page React SPA with 3D visualizations:

| Route | Page | Features |
|:---|:---|:---|
| `/` | **Landing** | Animated hero globe (Three.js), platform stats, feature cards |
| `/simulation` | **Simulation** | Parameter controls, real-time slippage/liquidation charts, LLM attacker toggle |
| `/protocols` | **Protocol Explorer** | Sortable/filterable table with risk tier badges |
| `/benchmarking` | **Benchmarking** | Side-by-side scenario comparison (Plotly) |
| `/methodology` | **Methodology** | Mathematical foundations (KaTeX), AMM invariants, GNN architecture |
| `/implementation` | **Implementation** | Live 3D network topology, system architecture |
| `/terminology` | **Terminology** | 28-term DeFi glossary with expandable definitions |
| `/how-to-use` | **How To Use** | Simulation parameter guide + preset attack scenarios |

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

# ETL pipeline (requires THEGRAPH_API_KEY)
./scripts/run-etl.sh

# Train GNN contagion model
./scripts/run-train.sh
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
# Solidity (21 tests — 13 lending pool + 8 identity registry)
cd backend/blockchain && forge test -vv

# Python (30 tests — simulation engine + ML pipeline)
cd backend && conda run -n rust_eze_sim python -m pytest tests/ -v

# Rust (7 tests — AMM core)
cd backend/encs_rust && cargo test

# ZK prover self-test
cd backend && conda run -n rust_eze_sim python zk_prover.py
```

---

## Environment Variables

| Variable | Required | Source | Purpose |
|:---|:---|:---|:---|
| `THEGRAPH_API_KEY` | For ETL | [The Graph Studio](https://thegraph.com/studio/) | Subgraph API authentication |
| `GROQ_API_KEY` | For LLM attacker | [Groq Console](https://console.groq.com/) | LiteLLM → Groq backend |
| `OPENAI_API_KEY` | Alternative | [OpenAI](https://platform.openai.com/) | LiteLLM → OpenAI backend |

Copy `.env.example` to `.env` and fill in values:

```bash
cp .env.example .env
```

---

## License

MIT