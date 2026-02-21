<p align="center">
  <img src="https://img.shields.io/badge/Rust-000000?logo=rust&logoColor=white" />
  <img src="https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white" />
  <img src="https://img.shields.io/badge/Solidity-^0.8.24-363636?logo=solidity&logoColor=white" />
  <img src="https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black" />
  <img src="https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white" />
  <img src="https://img.shields.io/badge/Foundry-Forge-orange" />
  <img src="https://img.shields.io/badge/License-MIT-blue" />
</p>

# Rust-eze — DeFi Risk & Liquidity Simulation Lab

A full-stack adversarial simulation platform that stress-tests DeFi protocols against flash loan exploits, oracle manipulation, and LLM-driven MEV attacks. The engine replays real on-chain data through a Rust-compiled AMM core, triggers on-chain liquidations on a local Anvil blockchain, and trains Graph Attention Networks on 283 weeks of historical DeFi topology data to predict contagion cascades.

---

## Architecture

```
┌─────────────────────────────────────────────────────────────────────┐
│  Frontend  (React 19 · Vite · Tailwind · Three.js · Recharts)      │
│  ├── Simulation page       flash loan / oracle / LLM attacker UI   │
│  ├── 3D Network Graph      GNN-risk-colored protocol topology      │
│  ├── Protocol Explorer     sortable table of all DeFi protocols    │
│  ├── Benchmarking          side-by-side scenario comparison        │
│  └── Chatbot               Rust-eze Assistant (LLM-powered)        │
├─────────────────────────────────────────────────────────────────────┤
│  FastAPI Backend  (Python 3.11 · Pydantic · Uvicorn)                │
│  ├── POST /simulate        run flash-loan / agentic attack sim     │
│  ├── GET  /topology         DeFi protocol graph (nodes + edges)    │
│  ├── POST /chat             LLM chatbot with simulation context    │
│  └── GET  /health           liveness probe                         │
├─────────────────────────────────────────────────────────────────────┤
│  Simulation Engine                                                  │
│  ├── encs_rust (PyO3)      constant-product AMM at native speed    │
│  ├── simulation_engine     dual-layer wind tunnel + crash test     │
│  ├── agentic_attacker      LLM-driven adversarial MEV bot          │
│  └── web3_client           Anvil deploy / transact / liquidate     │
├─────────────────────────────────────────────────────────────────────┤
│  On-Chain Layer  (Foundry · Solidity ^0.8.24)                       │
│  ├── VulnerableLendingPool collateral / borrow / flash-loan pool   │
│  ├── FlashLoanExploit      multi-step oracle-manipulation attack   │
│  └── IdentityRegistry      on-chain identity mapping               │
├─────────────────────────────────────────────────────────────────────┤
│  ML Pipeline  (PyTorch · PyG · MLflow)                              │
│  ├── GAT contagion model   4-head attention, focal loss, 14-D feat │
│  └── Temporal train/val    283-week DeFi snapshots (2020-2025)     │
├─────────────────────────────────────────────────────────────────────┤
│  ETL Pipeline  (Polars · aiohttp · The Graph)                       │
│  ├── Uniswap V3            swaps / mints / burns                   │
│  └── Aave V3               supplies / borrows / liquidations       │
└─────────────────────────────────────────────────────────────────────┘
```

---

## Quick Start

### Prerequisites

| Tool | Version | Purpose |
|------|---------|---------|
| [Miniforge](https://github.com/conda-forge/miniforge) | any | Conda environment management |
| [Rust](https://rustup.rs/) | stable | PyO3 AMM extension compilation |
| [Node.js](https://nodejs.org/) | ≥ 18 | Frontend build tooling |
| [Foundry](https://book.getfoundry.sh/) | latest | Solidity compilation + Anvil |

### 1. Clone & Setup

```bash
git clone https://github.com/SPIT-Hackathon-2026/low-taper-fade.git
cd low-taper-fade
chmod +x scripts/*.sh
./scripts/setup.sh
```

This will:
- Create the `rust_eze_sim` conda environment from `environment.yml`
- Copy `.env.example` → `.env` (fill in your API keys)
- Compile the Rust PyO3 AMM extension via `maturin develop --release`
- Install Foundry smart-contract dependencies
- Run `npm install` for the frontend

### 2. Configure API Keys

```bash
# Edit backend/.env
THEGRAPH_API_KEY=your-key-here    # https://thegraph.com/studio/
GROQ_API_KEY=your-key-here        # https://console.groq.com/
```

### 3. Run

```bash
# Both backend + frontend in one terminal:
./scripts/run-dev.sh

# Or separately:
./scripts/run-backend.sh     # FastAPI on http://localhost:8000
./scripts/run-frontend.sh    # Vite dev on http://localhost:5173
```

Open **http://localhost:5173** in your browser.

---

## Scripts

All scripts are in the `scripts/` directory and are self-contained:

| Script | Description |
|--------|-------------|
| `setup.sh` | Full environment setup (conda + Rust + Foundry + npm) |
| `run-dev.sh` | Start backend + frontend in parallel (Ctrl-C kills both) |
| `run-backend.sh` | FastAPI server (`uvicorn api:app --reload`) |
| `run-frontend.sh` | Vite dev server with HMR |
| `build-frontend.sh` | Production build (`vite build`) |
| `run-etl.sh` | Run the on-chain data ETL pipeline (Uniswap + Aave) |
| `run-train.sh` | Train the GAT contagion model (MLflow tracked) |
| `run-tests.sh` | Run Foundry smart-contract tests (`forge test`) |

---

## Simulation Engine

### Dual-Layer Architecture

**Layer 1 — Wind Tunnel**: Replays historical Uniswap swap events through the Rust-native `AMMPool.execute_swap()` at nanosecond throughput. Detects slippage breaches in parallel across multiprocessing workers.

**Layer 2 — Crash Test**: When slippage exceeds the 15% threshold, fires real Web3 transactions against the Anvil-hosted `VulnerableLendingPool` to trigger on-chain liquidation and measure time-to-drain.

### Simulation Parameters

| Parameter | Type | Description |
|-----------|------|-------------|
| `flash_loan_volume` | float | Dollar amount of the uncollateralised flash loan |
| `synthetic_oracle_lag_ms` | int | Oracle price feed delay in milliseconds |
| `num_workers` | int | Parallel simulation threads |
| `enable_llm_attacker` | bool | Toggle the agentic AI adversary |
| `llm_rounds` | int | Number of LLM strategy refinement iterations |
| `pool_price` | float | Starting AMM pool price |
| `pool_liquidity` | float | Total pool liquidity (reserve size) |

### Simulation Output

| Metric | Description |
|--------|-------------|
| `max_slippage` | Peak price impact observed |
| `mean_slippage` | Average slippage across all events |
| `total_breaches` | Number of positions exceeding threshold |
| `total_liquidated` | Cumulative USD value force-liquidated |
| `time_to_drain` | Blocks required to drain exploitable value |
| `total_gas` | Estimated gas cost of the attack |
| `slippage_curve[]` | Price impact across trade sizes |
| `liquidation_triggered` | Whether on-chain liquidation fired |
| `llm_attacker_results[]` | Per-round agentic attack outcomes |

---

## Agentic AI Attacker

An autonomous LLM-driven MEV bot that iteratively refines exploit strategies:

```
Observe pool state → Plan attack (LLM) → Execute on AMM → Evaluate outcome → Iterate
```

Each round the agent receives the current pool snapshot (price, liquidity, reserves, oracle lag) and proposes a JSON attack payload with `loan_amount`, `target_token`, and `oracle_latency_injection_ms`. The engine executes the strategy and feeds results back for the next round.

---

## ML Pipeline

### Graph Attention Network (GAT)

Trained on the DeFi protocol topology to predict contagion risk:

- **Input**: 14-dimensional node feature vectors (TVL, category, degree, neighbor crash rate, temporal lag features)
- **Architecture**: 4-head GAT → 128-dim hidden → binary classification (crash / no-crash)
- **Loss**: Focal loss for extreme class imbalance handling
- **Data**: 283 weekly snapshots from DExposure temporal graph (2020–2025)
- **Split**: Strict temporal train/val/test to prevent data leakage

Trained checkpoints are saved to `backend/data/output/`:
- `contagion_gat.pt` — Graph Attention Network
- `contagion_gcn.pt` — Graph Convolutional Network (baseline)

---

## Smart Contracts

Built with [Foundry](https://book.getfoundry.sh/) (Solidity ^0.8.24):

| Contract | Purpose |
|----------|---------|
| `VulnerableLendingPool.sol` | Collateralised lending pool with flash loan support and manipulable oracle |
| `FlashLoanExploit.sol` | Multi-step attack: flash loan → oracle manipulation → liquidation → repay |
| `IdentityRegistry.sol` | On-chain identity mapping for protocol participants |

```bash
# Compile & test
cd backend/blockchain
forge build
forge test -vvv
```

---

## ETL Pipeline

Pulls on-chain data from [The Graph](https://thegraph.com/) subgraphs:

| Source | Events |
|--------|--------|
| **Uniswap V3** | Swaps, Mints, Burns |
| **Aave V3** | Supplies, Borrows, Repays, Liquidations, Flash Loans |

Data is exported as Parquet files with incremental checkpointing to `backend/data_output/`.

```bash
./scripts/run-etl.sh
```

---

## Frontend Pages

| Route | Page | Description |
|-------|------|-------------|
| `/` | Landing | Hero globe, platform stats, feature cards |
| `/simulation` | Simulation | Flash loan / oracle / LLM attacker controls, real-time charts |
| `/protocols` | Protocol Explorer | Sortable table of all DeFi protocols with risk badges |
| `/benchmarking` | Benchmarking | Side-by-side scenario comparison (Flash Loan Default vs Agentic Whale) |
| `/methodology` | Methodology | Mathematical foundations (AMM invariants, GNN, agentic AI) |
| `/implementation` | Implementation | System architecture, live topology graph, Rust AMM engine |
| `/terminology` | Terminology | 28-term DeFi glossary with expandable definitions |
| `/how-to-use` | How to Use | Simulation parameter guide with preset scenarios |

---

## Project Structure

```
low-taper-fade/
├── scripts/
│   ├── setup.sh                 # Full environment setup
│   ├── run-dev.sh               # Start backend + frontend
│   ├── run-backend.sh           # FastAPI server
│   ├── run-frontend.sh          # Vite dev server
│   ├── build-frontend.sh        # Production build
│   ├── run-etl.sh               # On-chain data pipeline
│   ├── run-train.sh             # Train GAT model
│   └── run-tests.sh             # Foundry contract tests
├── backend/
│   ├── api.py                   # FastAPI endpoints
│   ├── simulation_engine.py     # Dual-layer simulation engine
│   ├── agentic_attacker.py      # LLM-driven MEV bot
│   ├── ml_pipeline.py           # GAT contagion model training
│   ├── web3_client.py           # Anvil blockchain client
│   ├── download_dexposure.py    # DExposure data downloader
│   ├── environment.yml          # Conda environment spec
│   ├── .env.example             # API key template
│   ├── encs_rust/               # Rust PyO3 AMM extension
│   │   ├── Cargo.toml
│   │   └── src/lib.rs           # AMMPool constant-product engine
│   ├── blockchain/              # Foundry project
│   │   ├── src/
│   │   │   ├── VulnerableLendingPool.sol
│   │   │   ├── FlashLoanExploit.sol
│   │   │   └── IdentityRegistry.sol
│   │   └── test/
│   ├── app/etl/                 # ETL pipeline modules
│   │   ├── main.py              # Pipeline entry point
│   │   ├── extractors.py        # GraphQL extractors
│   │   ├── parsers.py           # Event parsers
│   │   ├── processor.py         # Data processor
│   │   └── queries.py           # GraphQL queries
│   └── data/
│       ├── output/              # Model checkpoints + topology
│       └── raw/                 # Raw data from subgraphs
├── frontend/
│   ├── src/
│   │   ├── App.jsx              # Router
│   │   ├── pages/
│   │   │   ├── Landing.jsx
│   │   │   ├── Simulation.jsx
│   │   │   ├── BankExplorer.jsx # → Protocol Explorer
│   │   │   ├── Benchmarking.jsx
│   │   │   ├── Methodology.jsx
│   │   │   ├── Implementation.jsx
│   │   │   ├── Terminology.jsx
│   │   │   └── HowToUse.jsx
│   │   ├── components/
│   │   │   ├── Navbar.jsx
│   │   │   ├── NetworkGraph3D.jsx
│   │   │   ├── Chatbot.jsx
│   │   │   ├── HeroGlobe.jsx
│   │   │   └── ...
│   │   └── services/
│   │       ├── api.js           # API service layer
│   │       └── topologyCache.js
│   ├── package.json
│   └── vite.config.js
└── README.md
```

---

## Tech Stack

| Layer | Technology |
|-------|-----------|
| **AMM Core** | Rust + PyO3 (constant-product `x·y=k` at native speed) |
| **Simulation** | Python 3.11, Polars, multiprocessing |
| **Agentic AI** | LiteLLM → Groq / OpenAI (iterative strategy loop) |
| **ML** | PyTorch, PyTorch Geometric, MLflow |
| **Blockchain** | Solidity ^0.8.24, Foundry, Anvil |
| **API** | FastAPI, Pydantic, Uvicorn |
| **ETL** | aiohttp, The Graph (GraphQL), Polars (Parquet) |
| **Frontend** | React 19, Vite, Tailwind CSS, Framer Motion |
| **3D Viz** | Three.js, react-force-graph-3d |
| **Charts** | Recharts, Plotly.js |
| **Math** | KaTeX (LaTeX rendering) |

---

## License

MIT
