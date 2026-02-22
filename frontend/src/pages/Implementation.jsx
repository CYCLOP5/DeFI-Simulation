import React, { useMemo, useState, useEffect } from "react";
import { motion } from "framer-motion";
import {
  Database,
  Network,
  Cpu,
  Terminal,
  Layers,
  Code,
  Zap,
  Activity,
  Server,
  Workflow,
  GitBranch,
  ShieldAlert,
  Bot,
  Shield,
  ShieldCheck,
  AlertTriangle,
  Lock,
  FileText,
  MessageSquare,
  Users,
  Blocks,
} from "lucide-react";
import ForceGraph3D from "react-force-graph-3d";
import GlassPanel from "../components/GlassPanel";
import katex from "katex";
import { fetchTopology } from "../services/api";

// ── Data Mocking (Aligning with README Metrics) ──────────────────────────────
const statsData = {
  total_records: "24,000,000+",
  node_count: 350,
  edge_count: 1264,
  roc_auc: 0.977,
  rust_performance: "< 2s",
  total_tvl_monitored: "$85B+"
};

// ── LaTeX Helper ─────────────────────────────────────────────────────────────
function Tex({ children, display = false }) {
  const html = katex.renderToString(children, {
    throwOnError: false,
    displayMode: display,
  });
  return <span dangerouslySetInnerHTML={{ __html: html }} />;
}

// ── Risk Helper ─────────────────────────────────────────────────────────────
function riskColor(score) {
  if (score >= 0.8) return "#cc0000"; // deep red
  if (score >= 0.6) return "#ff2a6d"; // red
  if (score >= 0.4) return "#ff8c00"; // orange
  if (score >= 0.2) return "#ffd700"; // yellow
  return "#00e676"; // green
}

// ── Components ───────────────────────────────────────────────────────────────

function SectionHeader({ icon: Icon, title, subtitle }) {
  return (
    <div className="flex items-start gap-4 mb-8">
      <div className="p-3 rounded-xl bg-white/5 border border-white/10">
        <Icon className="w-6 h-6 text-stability-green" />
      </div>
      <div>
        <h2 className="text-2xl font-bold font-display text-text-primary">
          {title}
        </h2>
        <p className="text-text-secondary mt-1 max-w-2xl">{subtitle}</p>
      </div>
    </div>
  );
}

function TechBadge({ children }) {
  return (
    <span className="px-2 py-0.5 rounded text-[10px] font-mono font-medium bg-white/5 border border-white/10 text-text-muted uppercase tracking-wider mx-1">
      {children}
    </span>
  );
}

function CodeSnippet({ code, lang = "python" }) {
  return (
    <div className="my-6 rounded-lg overflow-hidden border border-white/10 bg-[#0d1117]">
      <div className="flex items-center justify-between px-3 py-1.5 border-b border-white/5 bg-white/[0.02]">
        <div className="flex gap-1.5">
          <div className="w-2.5 h-2.5 rounded-full bg-white/10" />
          <div className="w-2.5 h-2.5 rounded-full bg-white/10" />
        </div>
        <span className="text-xs text-text-muted font-mono">{lang}</span>
      </div>
      <pre className="p-4 overflow-x-auto text-xs text-text-secondary font-mono leading-relaxed">
        <code>{code}</code>
      </pre>
    </div>
  );
}

export default function Implementation() {
  const [topology, setTopology] = useState(null);

  useEffect(() => {
    fetchTopology().then(setTopology).catch(() => { });
  }, []);

  const graphData = useMemo(() => {
    if (!topology) return { nodes: [], links: [] };
    const nodes = (topology.nodes || []).slice(0, 60);
    const nodeIds = new Set(nodes.map((n) => n.id));
    const links = (topology.edges || [])
      .filter((e) => nodeIds.has(e.source) && nodeIds.has(e.target))
      .map((e) => ({ source: e.source, target: e.target, value: e.weight }));
    return { nodes, links };
  }, [topology]);

  return (
    <div className="min-h-screen w-full bg-void-void text-text-primary px-6 py-24 font-[family-name:var(--font-sans)] selection:bg-stability-green/30 selection:text-stability-green">
      {/* Background Gradients */}
      <div className="fixed inset-0 z-0 pointer-events-none">
        <div className="absolute top-[-10%] left-[-10%] w-[40%] h-[40%] bg-data-blue/10 rounded-full blur-[100px] animate-pulse" />
        <div
          className="absolute bottom-[-10%] right-[-10%] w-[40%] h-[40%] bg-stability-green/10 rounded-full blur-[100px] animate-pulse"
          style={{ animationDelay: "2s" }}
        />
      </div>

      <div className="relative z-10 max-w-6xl mx-auto space-y-24">
        {/* Header */}
        <motion.div
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          className="text-center space-y-4"
        >
          <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-white/5 border border-white/10 mb-4">
            <span className="relative flex h-2 w-2">
              <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-data-blue opacity-75" />
              <span className="relative inline-flex rounded-full h-2 w-2 bg-data-blue" />
            </span>
            <span className="text-xs font-medium text-data-blue tracking-wider font-[family-name:var(--font-mono)]">
              SYSTEM ARCHITECTURE
            </span>
          </div>
          <h1 className="text-4xl md:text-6xl font-bold bg-clip-text text-transparent bg-gradient-to-r from-white via-white to-white/60">
            Engineered for Stability
          </h1>
          <p className="text-text-secondary text-lg max-w-2xl mx-auto">
            REDLINE is a dual-layered DeFi stress-testing environment combining
            high-performance Rust kernels with agentic AI verification.
          </p>
        </motion.div>

        {/* Layer 1: The Liquidity Engine */}
        <section>
          <SectionHeader
            icon={Cpu}
            title="Layer 1.1: The Rust Liquidity Kernel"
            subtitle="Deterministic AMM modeling replaying millions of Mainnet swaps in sub-second time."
          />

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-8">
            <GlassPanel className="space-y-6">
              <p className="text-text-secondary leading-relaxed text-sm">
                The core of REDLINE is a <TechBadge>Rust</TechBadge> analytical engine accessible via
                <TechBadge>PyO3</TechBadge>. It avoids the overhead of EVM execution by implementing
                a high-fidelity Constant Product AMM (x · y = k) directly in machine code.
              </p>

              <div className="space-y-4">
                <div className="flex items-center justify-between p-3 bg-white/5 rounded-lg border border-white/10">
                  <span className="text-xs text-text-muted">Processing Throughput</span>
                  <span className="text-sm font-mono text-stability-green">100k events / sec</span>
                </div>
                <div className="flex items-center justify-between p-3 bg-white/5 rounded-lg border border-white/10">
                  <span className="text-xs text-text-muted">Memory Safety</span>
                  <span className="text-sm font-mono text-stability-green">Zero-Copy Slicing</span>
                </div>
              </div>

              <CodeSnippet lang="rust" code={`// backend/encs_rust/src/lib.rs
pub struct AMMPool {
    pub reserve_x: f64,
    pub reserve_y: f64,
}
`} />
            </GlassPanel>

            <GlassPanel className="space-y-6">
              <p className="text-lg text-text-secondary leading-relaxed">
                The Rust-eze platform ingests <strong>{topology?.node_count ?? "4,500+"} DeFi protocols</strong>,
                maps cross-protocol dependency topology, and runs flash loan / AMM /
                agentic attack simulations using a hybrid <strong>Python + Rust</strong> pipeline.
              </p>
            </GlassPanel>
          </div>
        </section>

        {/* Layer 1: Data Ingestion */}
        <section className="mb-24">
          <SectionHeader
            icon={Database}
            title="Layer 1.2: On-Chain Data Ingestion"
            subtitle="Protocol metadata, TVL, and cross-chain dependency mapping from DeFiLlama, Dexposure, and Aave/Uniswap subgraphs."
          />

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-8">
            <GlassPanel className="space-y-6">
              <p className="text-text-secondary leading-relaxed">
                We ingest protocol data from <TechBadge>DeFiLlama</TechBadge> TVL feeds,
                <TechBadge>Dexposure</TechBadge> dependency graphs, and on-chain
                subgraph queries for <TechBadge>Aave</TechBadge> and{" "}
                <TechBadge>Uniswap</TechBadge>. The ETL pipeline extracts protocol
                metadata, liquidity depth, cross-protocol composability edges, and
                historical exploit events.
              </p>

              <h3 className="text-sm font-bold text-white mt-4 flex items-center gap-2">
                <Layers className="w-4 h-4 text-data-blue" />
                ETL Pipeline Sources
              </h3>
              <p className="text-sm text-text-secondary mb-2">
                The data pipeline processes multiple on-chain and off-chain sources:
              </p>
              <div className="grid grid-cols-2 sm:grid-cols-3 gap-2 text-[11px] font-mono text-text-muted">
                <div className="p-2 bg-white/5 rounded border border-white/5">
                  <span className="text-data-blue">Aave</span> — Borrows, Supplies, Flash Loans
                </div>
                <div className="p-2 bg-white/5 rounded border border-white/5">
                  <span className="text-data-blue">Uniswap</span> — Swaps, Mints, Burns
                </div>
                <div className="p-2 bg-white/5 rounded border border-white/5">
                  <span className="text-data-blue">DeFiLlama</span> — TVL, Stablecoins
                </div>
                <div className="p-2 bg-white/5 rounded border border-white/5">
                  <span className="text-data-blue">Dexposure</span> — Protocol Dependencies
                </div>
                <div className="p-2 bg-white/5 rounded border border-white/5">
                  <span className="text-data-blue">Subgraphs</span> — Liquidations, Repays
                </div>
                <div className="p-2 bg-white/5 rounded border border-white/5">
                  <span className="text-data-blue">Foundry</span> — Smart Contract Testing
                </div>
              </div>

              <div className="grid grid-cols-2 gap-4">
                <div className="p-4 rounded-lg bg-white/5 border border-white/10">
                  <div className="text-xs text-text-muted mb-1">Protocols Mapped</div>
                  <div className="text-2xl font-mono text-stability-green">
                    {topology?.node_count ?? "4,500+"}
                  </div>
                </div>
                <div className="p-4 rounded-lg bg-white/5 border border-white/10">
                  <div className="text-xs text-text-muted mb-1">Dependency Edges</div>
                  <div className="text-2xl font-mono text-data-blue">
                    {topology?.edge_count ?? "15,000+"}
                  </div>
                </div>
              </div>

              <h3 className="text-sm font-bold text-white mt-4 flex items-center gap-2">
                <Code className="w-4 h-4 text-stability-green" />
                Checkpoint-Based ETL
              </h3>
              <p className="text-sm text-text-secondary">
                The ingestion pipeline uses incremental checkpointing with block-number
                cursors to avoid re-processing historical data. Each source produces
                Parquet files partitioned by protocol and event type, enabling efficient
                downstream analytics.
              </p>
            </GlassPanel>

            <GlassPanel title="Protocol Category Distribution">
              <div className="px-2 pt-4 space-y-3">
                {[
                  { name: "Trading & Exchanges", pct: 35, color: "#00e5ff" },
                  { name: "Lending & Borrowing", pct: 25, color: "#7c4dff" },
                  { name: "Bridges & Cross-Chain", pct: 15, color: "#ff2a6d" },
                  { name: "Stablecoins & Payments", pct: 12, color: "#ffd700" },
                  { name: "Derivatives & Options", pct: 8, color: "#00e676" },
                  { name: "Other", pct: 5, color: "#888" },
                ].map((cat) => (
                  <div key={cat.name} className="space-y-1">
                    <div className="flex justify-between text-xs">
                      <span className="text-text-secondary">{cat.name}</span>
                      <span className="text-text-muted font-mono">{cat.pct}%</span>
                    </div>
                    <div className="h-2 w-full bg-white/5 rounded-full overflow-hidden">
                      <div
                        className="h-full rounded-full transition-all"
                        style={{ width: `${cat.pct}%`, backgroundColor: cat.color }}
                      />
                    </div>
                  </div>
                ))}
              </div>
              <p className="text-xs text-center text-text-muted mt-4">
                Distribution of 4,500+ DeFi protocols by category
              </p>
            </GlassPanel>
          </div>
        </section>

        {/* Layer 2: Topology */}
        <section className="mb-24">
          <SectionHeader
            icon={Network}
            title="Layer 2.1: DeFi Topology Graph"
            subtitle="Cross-protocol dependency mapping with GNN-based risk scoring."
          />

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-8">
            <div className="order-2 lg:order-1 h-[400px] rounded-2xl overflow-hidden border border-white/10 relative group">
              <div className="absolute inset-0 bg-black">
                {graphData.nodes.length > 0 && (
                  <ForceGraph3D
                    graphData={graphData}
                    nodeLabel="name"
                    nodeColor={(node) => riskColor(node.gnn_risk_score ?? node.risk_score ?? 0.3)}
                    nodeVal={(node) => ((node.gnn_risk_score ?? node.risk_score ?? 0.3) * 3 + 0.6)}
                    linkColor={() => "rgba(255,255,255,0.08)"}
                    backgroundColor="#000000"
                    showNavInfo={false}
                  />
                )}
              </div>
              <div className="absolute bottom-4 left-4 bg-black/80 p-2 rounded text-xs text-white backdrop-blur">
                Interactive DeFi Protocol Graph (Top 60 Nodes by Risk)
              </div>
            </div>

            <GlassPanel className="order-1 lg:order-2 space-y-6">
              <h3 className="text-lg font-bold text-white">GNN Risk-Scored Protocol Graph</h3>
              <p className="text-text-secondary text-sm leading-relaxed">
                The DeFi topology is constructed from <strong>Dexposure</strong> dependency
                data, where edges represent composability relationships between protocols
                (e.g., a lending protocol using a DEX for liquidations). Each node is
                enriched with a <strong className="text-stability-green">GNN risk score</strong>{" "}
                computed by the ContagionGAT model from Layer 2 of the methodology.
              </p>
              <p className="text-text-secondary text-sm leading-relaxed">
                Node categories include Trading &amp; Exchanges, Lending, Bridges,
                Stablecoins, and Derivatives. The graph reveals structural vulnerabilities:
                protocols with high centrality and many dependents pose systemic
                contagion risk if exploited.
              </p>
              <div className="p-4 bg-black/30 rounded-lg border border-white/5 my-4">
                <Tex display>
                  {"\\text{Risk}_{\\text{GNN}}(v) = \\sigma\\Big(W \\cdot \\text{AGG}_{\\mathcal{N}(v)} \\mathbf{h}^{(L)}\\Big) \\in [0, 1]"}
                </Tex>
              </div>
              <p className="text-text-secondary text-sm">
                Nodes are colored by GNN risk score: <span className="text-[#00e676]">green</span>{" "}
                (low risk) → <span className="text-[#ffd700]">yellow</span> →{" "}
                <span className="text-[#ff8c00]">orange</span> →{" "}
                <span className="text-[#ff2a6d]">red</span> →{" "}
                <span className="text-[#cc0000]">deep red</span> (critical risk).
              </p>
              <div className="flex gap-4 text-xs font-mono text-text-muted mt-2">
                <div className="flex items-center gap-1">
                  <div className="w-2 h-2 rounded-full bg-[#00e676]" />
                  Low Risk (&lt;0.2)
                </div>
                <div className="flex items-center gap-1">
                  <div className="w-2 h-2 rounded-full bg-[#ff8c00]" />
                  Medium (0.4–0.6)
                </div>
                <div className="flex items-center gap-1">
                  <div className="w-2 h-2 rounded-full bg-[#cc0000]" />
                  Critical (&gt;0.8)
                </div>
              </div>
            </GlassPanel>
          </div>

          {/* Topology Details */}
          <div className="mt-8">
            <GlassPanel className="space-y-6">
              <h3 className="text-lg font-bold text-white flex items-center gap-2">
                <Activity className="w-5 h-5 text-neon-purple" />
                Protocol Interconnections
              </h3>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
                <div className="p-4 bg-white/5 rounded-lg border border-white/10">
                  <h4 className="font-mono text-sm text-data-blue mb-2">Composability Edges</h4>
                  <p className="text-sm text-text-secondary leading-relaxed">
                    When Protocol A integrates Protocol B (e.g., using its oracle or
                    liquidity pool), a directed dependency edge is created. If Protocol B
                    is exploited, all protocols downstream in the dependency graph are
                    at risk — creating <strong className="text-crisis-red">contagion channels</strong>.
                  </p>
                </div>
                <div className="p-4 bg-white/5 rounded-lg border border-white/10">
                  <h4 className="font-mono text-sm text-crisis-red mb-2">Contagion Potential</h4>
                  <p className="text-sm text-text-secondary leading-relaxed">
                    Each edge carries a <strong className="text-white">contagion_potential</strong>{" "}
                    weight derived from the TVL at stake and the tightness of integration.
                    High contagion potential edges are highlighted in the 3D graph and
                    factor into the GNN risk score computation.
                  </p>
                </div>
              </div>
            </GlassPanel>
          </div>
        </section>

        {/* Layer 3: Simulation Engine */}
        <section className="mb-24">
          <SectionHeader
            icon={Cpu}
            title="Layer 3.1: Simulation Engine (Rust + Python)"
            subtitle="Hybrid runtime for Flash Loan simulation, AMM slippage, and agentic AI attacks."
          />

          <div className="grid grid-cols-1 xl:grid-cols-3 gap-8">
            <div className="xl:col-span-2 space-y-8">
              <GlassPanel>
                <h3 className="text-lg font-bold mb-4 flex items-center gap-2">
                  <Server className="w-5 h-5 text-crisis-red" />
                  Rust FFI — AMM Pool Engine
                </h3>
                <p className="text-text-secondary mb-4">
                  The core AMM constant-product simulation is offloaded to Rust via{" "}
                  <TechBadge>PyO3</TechBadge> for sub-millisecond slippage curve computation.
                </p>
                <CodeSnippet code={`# backend/simulation_engine.py — Rust AMM integration
from encs_rust import AMMPool

pool = AMMPool.from_price(pool_price, pool_liquidity)
curve = pool.liquidity_depth_curve(n_points=200, max_frac=0.5)

# Returns: [(trade_size, amount_out, slippage_pct), ...]
# Also: pool.execute_swap(amount_in, zero_for_one)
#        pool.impermanent_loss()  # V3 tick-range-aware`} />
                <p className="text-text-secondary mt-4">
                  The Rust engine computes the complete slippage curve:
                </p>
                <div className="py-4 overflow-x-auto">
                  <Tex display>
                    {"S(\\Delta x) = \\frac{\\Delta x}{x + \\Delta x}, \\quad \\Delta y = \\frac{y \\cdot \\Delta x}{x + \\Delta x}"}
                  </Tex>
                </div>
                <p className="text-xs text-text-muted text-center">
                  Where <Tex>{"x, y"}</Tex> are pool reserves and <Tex>{"k = x \\cdot y"}</Tex> is
                  the constant product.
                </p>

                <div className="mt-6 p-4 bg-white/5 rounded-lg border border-white/10">
                  <h4 className="font-mono text-sm text-crisis-red mb-2">Flash Loan Impact Simulation</h4>
                  <p className="text-sm text-text-secondary mb-3">
                    The engine simulates a flash loan of configurable volume hitting the
                    AMM pool. It calculates max slippage, mean slippage across the curve,
                    whether liquidation thresholds are breached, and total gas cost:
                  </p>
                  <div className="py-2 overflow-x-auto">
                    <Tex display>
                      {"\\text{max\\_slippage} = S(V_{\\text{FL}} / P_{\\text{pool}})"}
                    </Tex>
                  </div>
                  <p className="text-xs text-text-muted mt-2">
                    Where <Tex>{"V_{\\text{FL}}"}</Tex> is the flash loan volume and{" "}
                    <Tex>{"P_{\\text{pool}}"}</Tex> is the initial pool price.
                  </p>
                </div>
              </GlassPanel>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <GlassPanel className="flex flex-col justify-center items-center text-center p-6">
                  <Activity className="w-8 h-8 text-crisis-red mb-4" />
                  <div className="text-2xl font-bold text-white mb-1">{statsData.total_records}</div>
                  <div className="text-[10px] text-text-muted uppercase tracking-widest">Mainnet Swaps Replayed</div>
                </GlassPanel>
                <GlassPanel className="flex flex-col justify-center items-center text-center p-6">
                  <Zap className="w-8 h-8 text-stability-green mb-4" />
                  <div className="text-2xl font-bold text-white mb-1">{statsData.rust_performance}</div>
                  <div className="text-[10px] text-text-muted uppercase tracking-widest">Inference Latency</div>
                </GlassPanel>
                <div className="md:col-span-2">
                  <GlassPanel title="System Flow" className="h-full">
                    <div className="flex items-center justify-center p-8">
                      <Workflow className="w-12 h-12 text-data-blue animate-pulse" />
                      <div className="h-px w-12 bg-gradient-to-r from-data-blue to-stability-green mx-4" />
                      <Server className="w-12 h-12 text-stability-green" />
                    </div>
                    <p className="text-center text-xs text-text-muted">
                      Data is streamed from historical JSON snapshots into the Rust kernel,
                      then surfaced via FastAPI to this React frontend.
                    </p>
                  </GlassPanel>
                </div>
              </div>
            </div>
          </div>
        </section>

        {/* Layer 2: Contagion GNN */}
        <section>
          <SectionHeader
            icon={GitBranch}
            title="Layer 2.2: GNN Contagion Modeling"
            subtitle="Predicting systemic risk cascades through the DeFi inter-protocol graph."
          />

          <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">
            <GlassPanel className="lg:col-span-2 space-y-6">
              <p className="text-text-secondary text-sm">
                We model DeFi as a directed graph $G=(V, E)$ where protocols are nodes and
                liquidity channels (shared collateral) are edges. A <TechBadge>PNAConv</TechBadge>
                Graph Neural Network identifies latent risk propagation patterns.
              </p>
              <div className="bg-[#0d1117] p-6 rounded-lg border border-white/5 font-mono text-xs flex justify-center py-10">
                <Tex display>{"Risk_{i,t} = \\sigma(W \\cdot \\text{AGG}_{j \\in \\mathcal{N}(i)} (S_{j,t} \\cdot E_{ji}))"}</Tex>
              </div>
              <div className="grid grid-cols-2 gap-4">
                <div className="p-4 bg-white/5 border border-white/10 rounded-lg">
                  <div className="text-xs font-bold text-white mb-2 underline decoration-data-blue decoration-2 underline-offset-4">Topological Features</div>
                  <ul className="text-[10px] text-text-muted space-y-1">
                    <li>• Node Centrality & Cluster Coefficients</li>
                    <li>• Protocol TVL & Liquidity Concentration</li>
                    <li>• Inter-protocol Debt Obligations</li>
                  </ul>
                </div>
                <div className="p-4 bg-white/5 border border-white/10 rounded-lg">
                  <div className="text-xs font-bold text-white mb-2 underline decoration-stability-green decoration-2 underline-offset-4">Model Performance</div>
                  <ul className="text-[10px] text-text-muted space-y-1">
                    <li>• ROC-AUC: <span className="text-stability-green">{statsData.roc_auc}</span></li>
                    <li>• SMOTE Class Balancing (k=3)</li>
                    <li>• 5-Layer Deep PNAConv Architecture</li>
                  </ul>
                </div>
              </div>
            </GlassPanel>

            <GlassPanel title="Protocol Risk Ranking" className="relative group">
              <div className="space-y-4 mt-6">
                {[
                  { name: "Lido", score: 0.94, cat: "Asset Management" },
                  { name: "Aave", score: 0.81, cat: "Lending" },
                  { name: "Curve", score: 0.76, cat: "AMM" },
                  { name: "MakerDAO", score: 0.62, cat: "Stablecoin" },
                ].map((protocol) => (
                  <div key={protocol.name} className="space-y-1.5">
                    <div className="flex justify-between text-[10px] font-mono">
                      <span className="text-white">{protocol.name}</span>
                      <span className="text-text-muted uppercase tracking-widest">{protocol.cat}</span>
                    </div>
                    <div className="h-1.5 w-full bg-white/5 rounded-full overflow-hidden">
                      <motion.div
                        initial={{ width: 0 }}
                        animate={{ width: `${protocol.score * 100}%` }}
                        transition={{ duration: 1, ease: "easeOut" }}
                        className="h-full bg-gradient-to-r from-data-blue to-stability-green"
                      />
                    </div>
                  </div>
                ))}
              </div>
              <div className="mt-8 p-3 rounded bg-crisis-red/5 border border-crisis-red/10 text-[10px] text-text-muted italic">
                *Scores represent the probability of insolvency under a -20% global collateral shock.
              </div>
            </GlassPanel>
          </div>
        </section>

        {/* Layer 3: Adversarial AI Whale */}
        <section>
          <SectionHeader
            icon={Zap}
            title="Layer 3.2: Agentic Adversarial AI"
            subtitle="Autonomous LLM agents attempting to solve for the most profitable exploit vectors."
          />

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-8">
            <GlassPanel className="relative overflow-hidden group">
              <div className="absolute top-0 right-0 p-8 opacity-5 group-hover:opacity-10 transition-opacity">
                <Server className="w-32 h-32" />
              </div>
              <div className="space-y-6 relative">
                <p className="text-text-secondary text-sm">
                  Rather than fixed scripts, REDLINE deploys a GPT-4o class <strong>"Agentic Whale"</strong>.
                  The agent views the current pool state, reasoning round-by-round to find
                  multi-step oracle-skew and sandwich attacks.
                </p>

                <div className="p-4 bg-void/50 border border-white/10 rounded-lg font-mono text-[11px] space-y-2">
                  <div className="text-stability-green">{"> Thinking (Round 3)..."}</div>
                  <div className="text-text-muted">Analyzing Curve pool depth at tick 2800...</div>
                  <div className="text-text-muted">Simulating Flash Loan: $50M on WETH/USDC...</div>
                  <div className="text-crisis-red font-bold">Inferred Profit: 2,400 ETH (Target Locked)</div>
                </div>
              </div>
            </GlassPanel>

            <GlassPanel title="Adversarial Verification Suite">
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4 mt-4">
                <div className="p-4 bg-white/5 border border-white/10 rounded-lg hover:border-crisis-red/30 transition-colors">
                  <ShieldAlert className="w-5 h-5 text-crisis-red mb-2" />
                  <div className="text-xs font-bold text-white mb-1">Oracle Front-Running</div>
                  <p className="text-[10px] text-text-muted leading-relaxed">Agent exploits sub-second latency gaps between the Rust CPMM and simulated price feeds.</p>
                </div>
                <div className="p-4 bg-white/5 border border-white/10 rounded-lg hover:border-data-blue/30 transition-colors">
                  <Network className="w-5 h-5 text-data-blue mb-2" />
                  <div className="text-xs font-bold text-white mb-1">Liquidation Cascades</div>
                  <p className="text-[10px] text-text-muted leading-relaxed">AI coordinates predatory sell-offs to trigger margin calls on recursive-looping positions.</p>
                </div>
              </div>
            </GlassPanel>
          </div>
        </section>

        {/* Layer 4: Crash Test (On-Chain) */}
        <section className="mb-24">
          <SectionHeader
            icon={Shield}
            title="Layer 4: Crash Test (On-Chain)"
            subtitle="Ephemeral Anvil fork testing with real smart contract interactions — oracle manipulation, liquidation triggers, and circuit breaker verification."
          />

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-8">
            <GlassPanel className="space-y-4">
              <h3 className="text-lg font-bold text-white">Anvil Fork Pipeline</h3>
              <p className="text-text-secondary text-sm leading-relaxed">
                When Layer 3 detects a slippage breach ≥ 15%, the breach event is forwarded to
                Layer 4 which spins up an ephemeral <TechBadge>Anvil</TechBadge> fork and executes
                real smart contract transactions to measure on-chain impact:
              </p>
              <div className="space-y-2 text-sm text-text-secondary font-mono">
                {[
                  "1. Deploy VulnerableLendingPool + FlashLoanExploit",
                  "2. Deposit collateral at pre-breach prices",
                  "3. Set stale oracle price (simulating oracle lag)",
                  "4. Execute flash loan exploit transaction",
                  "5. Trigger liquidation cascade on underwater positions",
                  "6. Measure normalised health factor",
                  "7. Advance timestamp — accumulate compound interest",
                  "8. Test circuit breaker halt + recovery",
                ].map((step) => (
                  <div key={step} className="p-2 bg-white/5 rounded border border-white/5">
                    {step}
                  </div>
                ))}
              </div>
            </GlassPanel>

            <GlassPanel className="space-y-4">
              <h3 className="text-lg font-bold text-white">On-Chain Metrics</h3>
              <p className="text-text-secondary text-sm leading-relaxed mb-4">
                Each crash test produces granular on-chain metrics:
              </p>
              <div className="grid grid-cols-2 gap-3">
                {[
                  { metric: "Health Factor", desc: "Normalised HF post-exploit", color: "text-crisis-red" },
                  { metric: "Interest Rate", desc: "Compound interest at util. rate", color: "text-data-blue" },
                  { metric: "Circuit Breaker", desc: "Halt triggered? Recovery time", color: "text-stability-green" },
                  { metric: "Liquidation P&L", desc: "Collateral seized vs debt repaid", color: "text-neon-purple" },
                  { metric: "Gas Cost", desc: "Transaction gas for exploit", color: "text-amber-400" },
                  { metric: "Bad Debt", desc: "Residual uncollateralized debt", color: "text-crisis-red" },
                ].map(({ metric, desc, color }) => (
                  <div key={metric} className="p-3 bg-white/5 rounded-lg border border-white/10">
                    <span className={`text-xs font-mono font-bold ${color}`}>{metric}</span>
                    <p className="text-[11px] text-text-muted mt-1">{desc}</p>
                  </div>
                ))}
              </div>
              <div className="py-3 overflow-x-auto">
                <Tex display>
                  {"\\text{HF}_{\\text{norm}} = \\frac{\\text{Collateral} \\times P'}{\\text{Debt}} \\times (1 + r_t)^{-\\Delta t}"}
                </Tex>
              </div>
            </GlassPanel>
          </div>
        </section>

        {/* Smart Contract Suite */}
        <section className="mb-24">
          <SectionHeader
            icon={Blocks}
            title="Smart Contract Suite (11 Contracts)"
            subtitle="Solidity contracts deployed via Foundry for on-chain simulation, derivatives, governance, identity, and ZK verification."
          />

          <GlassPanel>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
              {[
                { name: "VulnerableLendingPool", desc: "Timestamp interest, circuit breaker, flash loan target", color: "text-crisis-red" },
                { name: "FlashLoanExploit", desc: "Uncollateralized borrow + oracle lag exploit", color: "text-crisis-red" },
                { name: "CreditScoring", desc: "On-chain dynamic credit tier registry (AAA–C)", color: "text-stability-green" },
                { name: "PerpetualFutures", desc: "20x leverage, hourly funding rates, liquidation engine", color: "text-data-blue" },
                { name: "OptionsVault", desc: "European options with on-chain Black-Scholes Greeks", color: "text-data-blue" },
                { name: "IdentityRegistry", desc: "8 RBAC roles: admin, retail, whale, liquidator, auditor, lender, borrower, arbitrageur", color: "text-neon-purple" },
                { name: "GovernanceDAO", desc: "Minimal governance with deliberate attack surfaces (no timelock, no quorum)", color: "text-neon-purple" },
                { name: "GovernanceToken", desc: "ERC-20 voting token (1M supply) for DAO proposals", color: "text-neon-purple" },
                { name: "PrivateOrderRouter", desc: "Commit-reveal + Poseidon hash based dark pool", color: "text-amber-400" },
                { name: "ZKSoulboundToken", desc: "Non-transferable credential verified by Groth16", color: "text-amber-400" },
                { name: "Groth16Verifier", desc: "On-chain ZK proof verification (~200K gas)", color: "text-amber-400" },
              ].map(({ name, desc, color }) => (
                <div key={name} className="p-3 bg-white/5 rounded-lg border border-white/10">
                  <span className={`text-xs font-mono font-bold ${color}`}>{name}</span>
                  <p className="text-[11px] text-text-muted mt-1">{desc}</p>
                </div>
              ))}
            </div>
          </GlassPanel>
        </section>

        {/* Credit, Fraud, ZK, Agents Row */}
        <section className="mb-24">
          <SectionHeader
            icon={ShieldCheck}
            title="Scoring, Detection & Privacy"
            subtitle="Credit scoring, fraud detection, zero-knowledge proofs, and multi-agent simulation."
          />

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-8">
            <GlassPanel className="space-y-4">
              <h3 className="text-lg font-bold text-white flex items-center gap-2">
                <ShieldCheck className="w-5 h-5 text-stability-green" />
                Dynamic Credit Scoring
              </h3>
              <p className="text-text-secondary text-sm leading-relaxed">
                Off-chain 4-component weighted model (repayment 35%, collateral 25%,
                exposure 20%, interaction 20%) producing 7 tiers from AAA to C. Published
                on-chain via CreditScoring.sol with dynamic borrow/interest/collateral
                multipliers. Integrated with Aave event ingestion for real credit histories.
              </p>
            </GlassPanel>

            <GlassPanel className="space-y-4">
              <h3 className="text-lg font-bold text-white flex items-center gap-2">
                <AlertTriangle className="w-5 h-5 text-crisis-red" />
                5-Pattern Fraud Detection
              </h3>
              <p className="text-text-secondary text-sm leading-relaxed">
                Wash trading (Shannon entropy), oracle manipulation (z-score + EWMA),
                flash loan attacks (temporal clustering), liquidity poisoning (JIT timing),
                and coordinated pump-dump (IsolationForest ML). Alerts are severity-classified
                and feed back into credit scoring as negative signals.
              </p>
            </GlassPanel>

            <GlassPanel className="space-y-4">
              <h3 className="text-lg font-bold text-white flex items-center gap-2">
                <Lock className="w-5 h-5 text-neon-purple" />
                Zero-Knowledge Proof System
              </h3>
              <p className="text-text-secondary text-sm leading-relaxed">
                Groth16 proofs via Circom 2.1.0 circuits + snarkjs. Private order
                commitments (Poseidon hash → commit-reveal dark pool) and credit tier
                privacy (prove tier ≥ threshold without revealing score). On-chain
                verification via Groth16Verifier.sol, credential issuance via
                ZKSoulboundToken.sol (non-transferable).
              </p>
            </GlassPanel>

            <GlassPanel className="space-y-4">
              <h3 className="text-lg font-bold text-white flex items-center gap-2">
                <Users className="w-5 h-5 text-data-blue" />
                6 Agent Archetypes
              </h3>
              <p className="text-text-secondary text-sm leading-relaxed mb-3">
                The simulation populates the market with diverse agent archetypes:
              </p>
              <div className="grid grid-cols-2 gap-2 text-[11px] font-mono text-text-muted">
                {[
                  { name: "RetailAgent", desc: "Random rebalances every 5th event" },
                  { name: "PredatoryLiquidator", desc: "Pounces when slippage > threshold" },
                  { name: "ArbitrageBot", desc: "Arbs when price diverges from history" },
                  { name: "MEVActor", desc: "Front-run + back-run sandwiches" },
                  { name: "JITLiquidityProvider", desc: "Concentrated JIT LP around large swaps" },
                  { name: "LLMInstitutionalAgent", desc: "LLM-powered multi-round strategy" },
                ].map(({ name, desc }) => (
                  <div key={name} className="p-2 bg-white/5 rounded border border-white/5">
                    <span className="text-data-blue">{name}</span>
                    <p className="mt-0.5">{desc}</p>
                  </div>
                ))}
              </div>
            </GlassPanel>
          </div>
        </section>

        {/* Cross-Protocol Contagion */}
        <section className="mb-24">
          <SectionHeader
            icon={Network}
            title="Cross-Protocol Contagion & Reports"
            subtitle="Contagion cascading, AI reports, and the full API surface."
          />

          <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">
            <GlassPanel className="space-y-4">
              <h3 className="text-sm font-bold text-white flex items-center gap-2">
                <Network className="w-4 h-4 text-crisis-red" />
                Contagion Cascading
              </h3>
              <p className="text-text-secondary text-sm leading-relaxed">
                When a breach occurs, slippage is amplified across contagion edges
                from network_map.json:
              </p>
              <div className="py-2 overflow-x-auto">
                <Tex display>
                  {"S_{\\text{eff}} = S_{\\text{base}} \\times (1 + w_{\\max})"}
                </Tex>
              </div>
              <p className="text-text-muted text-xs">
                Additional features: L2 sequencer downtime, governance attack modelling,
                bad debt / socialized loss tracking, JIT liquidity + MEV-Share rebates.
              </p>
            </GlassPanel>

            <GlassPanel className="space-y-4">
              <h3 className="text-sm font-bold text-white flex items-center gap-2">
                <FileText className="w-4 h-4 text-stability-green" />
                AI Audit Reports
              </h3>
              <p className="text-text-secondary text-sm leading-relaxed">
                1,650-line themed PDF report generator with 11 sections, LLM-powered
                AI Insight commentary, and companion Markdown. Covers executive summary,
                flash loan analysis, GNN results, credit scores, fraud alerts, ZK proofs,
                agent logs, and recommendations.
              </p>
            </GlassPanel>

            <GlassPanel className="space-y-4">
              <h3 className="text-sm font-bold text-white flex items-center gap-2">
                <MessageSquare className="w-4 h-4 text-data-blue" />
                AI Chat + API
              </h3>
              <p className="text-text-secondary text-sm leading-relaxed mb-3">
                LLM-powered chat assistant contextualises simulation results. Full API surface:
              </p>
              <div className="space-y-1 text-[10px] font-mono text-text-muted">
                {[
                  "POST /simulate",
                  "POST /chat",
                  "GET  /topology",
                  "GET  /topology/{id}/explain",
                  "GET  /fraud/summary",
                  "GET  /credit/summary",
                  "GET  /credit/{addr}",
                  "GET  /credit/{addr}/zk-proof",
                  "GET  /report/pdf",
                  "GET  /health",
                ].map((route) => (
                  <div key={route} className="p-1.5 bg-white/5 rounded border border-white/5">
                    {route}
                  </div>
                ))}
              </div>
            </GlassPanel>
          </div>
        </section>

        {/* Footer / Stats */}
        <section>
          <div className="border-t border-white/10 pt-16 mt-16 text-center">
            <div className="inline-flex items-center gap-2 text-text-muted mb-4">
              <Code className="w-4 h-4" />
              <span className="text-sm font-mono">
                Engine Build: {topology?.node_count ?? "4,500+"} Protocols / {topology?.edge_count ?? "15,000+"} Edges
              </span>
            </div>
            <p className="text-text-secondary max-w-2xl mx-auto">
              Rust-eze DeFi Risk &amp; Liquidity Simulation Lab <br />
              Stack: React (Vite) &bull; Python (FastAPI) &bull; Rust (PyO3 + Polars) &bull; PyTorch (GAT) &bull; Solidity (Foundry/Anvil) &bull; Circom/snarkjs (ZK) &bull; MLflow &bull; fpdf2 &bull; litellm/Groq &bull; Polars &bull; KaTeX
            </p>
          </div>
        </section>

        <section className="mb-24">
          <SectionHeader
            icon={Network}
            title="Cross-Protocol Contagion & Reports"
            subtitle="Contagion cascading, AI reports, and the full API surface."
          />

          <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">
            <GlassPanel className="space-y-4">
              <h3 className="text-sm font-bold text-white flex items-center gap-2">
                <Network className="w-4 h-4 text-crisis-red" />
                Contagion Cascading
              </h3>
              <p className="text-text-secondary text-sm leading-relaxed">
                When a breach occurs, slippage is amplified across contagion edges
                from network_map.json:
              </p>
              <div className="py-2 overflow-x-auto">
                <Tex display>
                  {"S_{\\text{eff}} = S_{\\text{base}} \\times (1 + w_{\\max})"}
                </Tex>
              </div>
              <p className="text-text-muted text-xs">
                Additional features: L2 sequencer downtime, governance attack modelling,
                bad debt / socialized loss tracking, JIT liquidity + MEV-Share rebates.
              </p>
            </GlassPanel>

            <GlassPanel className="space-y-4">
              <h3 className="text-sm font-bold text-white flex items-center gap-2">
                <FileText className="w-4 h-4 text-stability-green" />
                AI Audit Reports
              </h3>
              <p className="text-text-secondary text-sm leading-relaxed">
                Themed PDF report generator with 11 sections, LLM-powered
                AI Insight commentary, and companion Markdown. Covers executive summary,
                flash loan analysis, GNN results, credit scores, fraud alerts, ZK proofs,
                agent logs, and recommendations.
              </p>
            </GlassPanel>

            <GlassPanel className="space-y-4">
              <h3 className="text-sm font-bold text-white flex items-center gap-2">
                <MessageSquare className="w-4 h-4 text-data-blue" />
                AI Chat + API
              </h3>
              <p className="text-text-secondary text-sm leading-relaxed mb-3">
                LLM-powered chat assistant contextualises simulation results. Full API surface:
              </p>
              <div className="space-y-1 text-[10px] font-mono text-text-muted">
                {[
                  "POST /simulate",
                  "POST /chat",
                  "GET  /topology",
                  "GET  /topology/{id}/explain",
                  "GET  /fraud/summary",
                  "GET  /credit/summary",
                  "GET  /credit/{addr}",
                  "GET  /credit/{addr}/zk-proof",
                  "GET  /report/pdf",
                  "GET  /health",
                ].map((route) => (
                  <div key={route} className="p-1.5 bg-white/5 rounded border border-white/5">
                    {route}
                  </div>
                ))}
              </div>
            </GlassPanel>
          </div>
        </section>

        {/* Footer / Stats */}
        <div className="border-t border-white/10 pt-16 mt-16 text-center">
          <div className="inline-flex items-center gap-2 text-text-muted mb-4">
            <Code className="w-4 h-4" />
            <span className="text-sm font-mono">
              Engine Build: {topology?.node_count ?? "4,500+"} Protocols / {topology?.edge_count ?? "15,000+"} Edges
            </span>
          </div>
          <p className="text-text-secondary max-w-2xl mx-auto">
            Rust-eze DeFi Risk &amp; Liquidity Simulation Lab <br />
            Stack: React (Vite) &bull; Python (FastAPI) &bull; Rust (PyO3 + Polars) &bull; PyTorch (GAT) &bull; Solidity (Foundry/Anvil) &bull; Circom/snarkjs (ZK) &bull; MLflow &bull; fpdf2 &bull; litellm/Groq &bull; Polars &bull; KaTeX
          </p>
        </div>
      </div>
    </div>
  );
}
