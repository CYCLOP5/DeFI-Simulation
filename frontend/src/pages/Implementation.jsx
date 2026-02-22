import React, { useMemo, useState } from "react";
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
  ShieldAlert
} from "lucide-react";
import ForceGraph3D from "react-force-graph-3d";
import GlassPanel from "../components/GlassPanel";
import katex from "katex";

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
            title="Layer 1: The Rust Liquidity Kernel"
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

impl AMMPool {
    pub fn execute_swap(&mut self, amount_in: f64, x_to_y: bool) -> f64 {
        // High-performance CPMM logic
        let k = self.reserve_x * self.reserve_y;
        if x_to_y {
            let next_x = self.reserve_x + amount_in;
            let next_y = k / next_x;
            let amount_out = self.reserve_y - next_y;
            self.reserve_x = next_x;
            self.reserve_y = next_y;
            amount_out
        } else { ... }
    }
}`} />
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
        </section>

        {/* Layer 2: Contagion GNN */}
        <section>
          <SectionHeader
            icon={GitBranch}
            title="Layer 2: GNN Contagion Modeling"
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
            title="Layer 3: Agentic Adversarial AI"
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

        {/* Footer */}
        <div className="border-t border-white/10 pt-16 mt-16 text-center">
          <div className="inline-flex items-center gap-2 text-text-muted mb-4 group cursor-default">
            <Code className="w-4 h-4 group-hover:text-stability-green transition-colors" />
            <span className="text-[10px] font-mono uppercase tracking-[0.2em]">
              Build 2026.02.22 // Protocols: {statsData.node_count} // TVL: {statsData.total_tvl_monitored}
            </span>
          </div>
          <p className="text-xs text-text-secondary max-w-2xl mx-auto leading-relaxed">
            REDLINE Systemic Risk Environment <br />
            Engineered for the 2026 SPIT Hackathon by Team LowerTaperFade
          </p>
        </div>
      </div>
    </div>
  );
}
