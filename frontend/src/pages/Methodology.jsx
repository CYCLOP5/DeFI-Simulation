import { motion } from "framer-motion";
import {
  Zap,
  BrainCircuit,
  Bot,
  ArrowDownUp,
  ShieldAlert,
  ShieldCheck,
  AlertTriangle,
  Lock,
  Database,
  TrendingDown,
} from "lucide-react";
import GlassPanel from "../components/GlassPanel";
import katex from "katex";

/* ── KaTeX helper ──────────────────────────────────────────────── */
function Tex({ children, display = false }) {
  const html = katex.renderToString(children, {
    throwOnError: false,
    displayMode: display,
  });
  return <span dangerouslySetInnerHTML={{ __html: html }} />;
}

function TexBlock({ children }) {
  return (
    <div className="my-6 overflow-x-auto">
      <Tex display>{children}</Tex>
    </div>
  );
}

/* ── Fade wrapper ──────────────────────────────────────────────── */
function FadeIn({ children, delay = 0, className = "" }) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 24 }}
      whileInView={{ opacity: 1, y: 0 }}
      viewport={{ once: true, margin: "-80px" }}
      transition={{ duration: 0.65, delay, ease: [0.22, 1, 0.36, 1] }}
      className={className}
    >
      {children}
    </motion.div>
  );
}

/* ── Section heading ───────────────────────────────────────────── */
function SectionHead({ icon: Icon, label, title, color }) {
  const colorMap = {
    green: "text-stability-green bg-stability-green/10 border-stability-green/20",
    blue: "text-data-blue bg-data-blue/10 border-data-blue/20",
    purple: "text-neon-purple bg-neon-purple/10 border-neon-purple/20",
    red: "text-crisis-red bg-crisis-red/10 border-crisis-red/20",
  };
  return (
    <div className="flex items-center gap-3 mb-6">
      <div
        className={`flex h-10 w-10 items-center justify-center rounded-xl border ${colorMap[color]}`}
      >
        <Icon className="h-5 w-5" />
      </div>
      <div>
        <p className="text-[10px] font-[family-name:var(--font-mono)] uppercase tracking-[0.2em] text-text-muted">
          {label}
        </p>
        <h2 className="font-[family-name:var(--font-display)] text-2xl font-bold">{title}</h2>
      </div>
    </div>
  );
}

/* ═══════════════════════════════════════════════════════════════════
   METHODOLOGY PAGE
   ═══════════════════════════════════════════════════════════════════ */

export default function Methodology() {
  return (
    <div className="pt-24 pb-20 px-6">
      <div className="mx-auto max-w-3xl">
        {/* Page header */}
        <FadeIn>
          <p className="text-xs font-[family-name:var(--font-mono)] uppercase tracking-[0.25em] text-stability-green mb-4">
            Technical Documentation
          </p>
          <h1 className="font-[family-name:var(--font-display)] text-4xl sm:text-5xl font-bold mb-4 leading-tight">
            Methodology
          </h1>
          <p className="text-text-secondary text-lg leading-relaxed mb-16">
            A deep-dive into the computational layers powering the Rust-eze
            DeFi simulation engine: flash loan mechanics, graph intelligence,
            agentic AI attack modelling, AMM slippage physics, credit scoring,
            fraud detection, zero-knowledge proofs, and temporal data pipelines.
          </p>
        </FadeIn>

        {/* ── A. FLASH LOAN ENGINE ─────────────────────────────────── */}
        <FadeIn>
          <GlassPanel className="mb-12">
            <SectionHead
              icon={Zap}
              label="Layer 1 — Flash Loan Engine"
              title="Atomic Liquidity Drain"
              color="green"
            />

            <p className="text-text-secondary leading-relaxed mb-4">
              A flash loan is an{" "}
              <span className="text-white">uncollateralized atomic transaction</span>{" "}
              that borrows, manipulates, and repays within a single block. The
              simulation models the impact of flash loans of volume{" "}
              <Tex>{"V_{\\text{FL}}"}</Tex> on a target liquidity pool:
            </p>

            <TexBlock>{"\\Delta x = \\frac{V_{\\text{FL}}}{P_{\\text{pool}}}"}</TexBlock>

            <p className="text-text-secondary leading-relaxed mb-4">
              The pool&rsquo;s constant-product invariant{" "}
              <Tex>{"k = x \\cdot y"}</Tex> determines the resulting price impact.
              After the flash loan injection, the effective price becomes:
            </p>

            <TexBlock>
              {"P' = \\frac{y \\cdot x}{(x + \\Delta x)^2}"}
            </TexBlock>

            <p className="text-text-secondary leading-relaxed mb-4">
              The flash loan triggers cascading liquidations when the price deviation
              exceeds protocol thresholds. Protocols are classified as:
            </p>

            <div className="grid grid-cols-3 gap-3 mt-4">
              {[
                { status: "Healthy", color: "text-stability-green", desc: "No liquidation risk" },
                { status: "At Risk", color: "text-amber-warn", desc: "Near liquidation threshold" },
                { status: "Liquidated", color: "text-crisis-red", desc: "Collateral seized" },
              ].map(({ status, color, desc }) => (
                <div key={status} className="glass rounded-lg p-3 text-center">
                  <span className={`text-sm font-bold font-[family-name:var(--font-mono)] ${color}`}>
                    {status}
                  </span>
                  <p className="text-[11px] text-text-muted mt-1">{desc}</p>
                </div>
              ))}
            </div>

            <p className="text-text-secondary leading-relaxed mt-6 text-sm">
              The Rust engine calculates real-time slippage via the{" "}
              <b className="text-white">AMM constant-product formula</b>, propagating
              price impact across interconnected pools. Multi-hop flash loans are
              modelled as sequential pool drains with compounding slippage.
            </p>

            <div className="mt-6 glass rounded-lg p-4 border border-stability-green/10">
              <h4 className="text-sm font-bold text-stability-green font-[family-name:var(--font-mono)] uppercase tracking-wider mb-3">
                Slippage Curve
              </h4>
              <p className="text-text-secondary text-sm leading-relaxed mb-3">
                For a constant-product AMM with reserves{" "}
                <Tex>{"(x, y)"}</Tex>, a trade of size <Tex>{"\\Delta x"}</Tex>{" "}
                produces slippage:
              </p>
              <TexBlock>
                {"S(\\Delta x) = 1 - \\frac{x}{x + \\Delta x} = \\frac{\\Delta x}{x + \\Delta x}"}
              </TexBlock>
              <p className="text-text-secondary text-sm leading-relaxed">
                This non-linear relationship means slippage grows{" "}
                <b className="text-crisis-red">quadratically</b> with trade size
                relative to pool liquidity, creating cliff-edge dynamics for large
                flash loans.
              </p>
            </div>

            <div className="mt-6 glass rounded-lg p-4 border border-neon-purple/10">
              <h4 className="text-sm font-bold text-neon-purple font-[family-name:var(--font-mono)] uppercase tracking-wider mb-3">
                Oracle Lag Exploitation
              </h4>
              <p className="text-text-secondary text-sm leading-relaxed mb-3">
                When oracle price feeds lag the true AMM spot price by{" "}
                <Tex>{"\\delta_t"}</Tex> milliseconds, an attacker can exploit
                the discrepancy:
              </p>
              <TexBlock>
                {"P_{\\text{oracle}}(t) = P_{\\text{spot}}(t - \\delta_t)"}
              </TexBlock>
              <p className="text-text-secondary text-sm leading-relaxed">
                This stale price window enables <b className="text-crisis-red">arbitrage extraction</b> —
                the attacker borrows at the stale oracle price, manipulates the AMM
                spot price via the flash loan, then profits from the discrepancy before
                the oracle updates.
              </p>
            </div>

            <div className="mt-6 glass rounded-lg p-4 border border-amber-500/10">
              <h4 className="text-sm font-bold text-amber-400 font-[family-name:var(--font-mono)] uppercase tracking-wider mb-3 flex items-center gap-2">
                <ShieldAlert className="h-4 w-4" /> Liquidation Cascade
              </h4>
              <p className="text-text-secondary text-sm leading-relaxed mb-3">
                When the flash loan depresses collateral prices below a lending
                protocol&rsquo;s liquidation threshold, a cascade unfolds:
              </p>
              <TexBlock>
                {"\\text{LTV}_i = \\frac{\\text{Debt}_i}{\\text{Collateral}_i \\cdot P'} > \\text{LTV}_{\\max} \\;\\Longrightarrow\\; \\text{LIQUIDATE}"}
              </TexBlock>
              <p className="text-text-secondary text-sm leading-relaxed">
                Each liquidation adds selling pressure to the pool, further
                depressing prices and triggering additional liquidations — a
                self-reinforcing <b className="text-crisis-red">liquidation spiral</b>.
                The simulation tracks total gas costs, time-to-drain, and total
                value liquidated across the cascade.
              </p>
            </div>
          </GlassPanel>
        </FadeIn>

        {/* ── B. GNN ───────────────────────────────────────────────── */}
        <FadeIn delay={0.1}>
          <GlassPanel className="mb-12">
            <SectionHead
              icon={BrainCircuit}
              label="Layer 2 — AI"
              title="Graph Neural Network (DeFi Topology)"
              color="blue"
            />

            <p className="text-text-secondary leading-relaxed mb-4">
              A <b className="text-white">ContagionGAT</b> (Graph Attention Network)
              model learns to predict protocol contagion risk from the DeFi protocol
              interconnection topology. It uses 3 GATConv layers with 4 attention heads
              each, learning attention coefficients over neighbour protocols.
              Each node has a{" "}
              <b className="text-white">14-dimensional feature vector</b>:
            </p>

            <div className="glass rounded-lg p-4 mb-4 font-[family-name:var(--font-mono)] text-sm">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-1.5 text-text-secondary">
                <div><span className="text-data-blue">0.</span> log(tvl)</div>
                <div><span className="text-data-blue">1.</span> risk_score</div>
                <div><span className="text-data-blue">2.</span> log(out_degree + 1)</div>
                <div><span className="text-data-blue">3.</span> log(in_degree + 1)</div>
                <div><span className="text-data-blue">4.</span> composability_ratio</div>
                <div><span className="text-data-blue">5.</span> log(liquidity_depth + 1)</div>
                <div><span className="text-data-blue">6.</span> log(flash_loan_volume + 1)</div>
                <div><span className="text-data-blue">7.</span> category_encoded</div>
                <div><span className="text-data-blue">8.</span> log(prev_size + 1)</div>
                <div><span className="text-data-blue">9.</span> volatility</div>
                <div><span className="text-data-blue">10.</span> neighbor_crash_frac</div>
                <div><span className="text-data-blue">11.</span> pct_change_lag2</div>
                <div><span className="text-data-blue">12.</span> pct_change_lag3</div>
                <div><span className="text-data-blue">13.</span> sector_crash_rate</div>
              </div>
            </div>

            <p className="text-text-secondary leading-relaxed mb-4">
              The message-passing uses multi-head attention to weight neighbour contributions:
            </p>

            <TexBlock>
              {"\\alpha_{ij} = \\text{softmax}\\!\\Big(\\text{LeakyReLU}\\big(\\mathbf{a}^T [\\mathbf{W}\\mathbf{h}_i \\| \\mathbf{W}\\mathbf{h}_j]\\big)\\Big)"}
            </TexBlock>

            <p className="text-text-secondary leading-relaxed text-sm">
              Trained on <b className="text-white">283 weekly DExposure snapshots (2020–2025)</b> with
              temporal train/val/test split (70/15/15). Protocols with TVL drops &gt; 30% on
              TVL &gt; $1M are labelled as crash events (<Tex>{"\\text{CRASH\\_THRESHOLD} = 0.3"}</Tex>).
              Outputs both <b className="text-white">binary classification</b> (crash/no-crash) and
              <b className="text-white">bounded regression</b> (TVL drop in [0,1] via sigmoid + Huber loss).
            </p>

            <div className="mt-6 glass rounded-lg p-4 border border-data-blue/10">
              <h4 className="text-sm font-bold text-data-blue font-[family-name:var(--font-mono)] uppercase tracking-wider mb-3">
                Training Details
              </h4>
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-sm text-text-secondary">
                <div className="glass rounded p-2 text-center">
                  <span className="text-data-blue font-[family-name:var(--font-mono)]">Loss</span>
                  <p className="text-[11px] mt-1">Focal Loss (<Tex>{"\\alpha=0.75, \\gamma=2.0"}</Tex>) + Huber regression</p>
                </div>
                <div className="glass rounded p-2 text-center">
                  <span className="text-data-blue font-[family-name:var(--font-mono)]">Optimiser</span>
                  <p className="text-[11px] mt-1">AdamW (weight_decay=1e−4) + early stopping (patience=40)</p>
                </div>
                <div className="glass rounded p-2 text-center">
                  <span className="text-data-blue font-[family-name:var(--font-mono)]">Regularisation</span>
                  <p className="text-[11px] mt-1">Dropout <Tex>{"p = 0.3"}</Tex> with residual GAT layers</p>
                </div>
              </div>
            </div>
          </GlassPanel>
        </FadeIn>

        {/* ── C. AGENTIC AI ATTACKER ───────────────────────────────── */}
        <FadeIn delay={0.15}>
          <GlassPanel className="mb-12">
            <SectionHead
              icon={Bot}
              label="Layer 3 — Agentic AI"
              title="LLM-Driven Attack Simulation"
              color="purple"
            />

            <p className="text-text-secondary leading-relaxed mb-4">
              The agentic attacker uses an LLM (large language model) to
              autonomously discover and execute multi-step DeFi exploits. Unlike
              static attack playbooks, the AI agent{" "}
              <b className="text-white">dynamically reasons</b> about pool state,
              oracle conditions, and cross-protocol composability to construct
              novel attack vectors:
            </p>

            <TexBlock>{"\\text{Exploit}_{\\text{LLM}} = \\arg\\max_{\\mathbf{a} \\in \\mathcal{A}} \\; \\text{Profit}(\\mathbf{a}) - \\text{Gas}(\\mathbf{a})"}</TexBlock>

            <div className="glass rounded-lg p-4 mb-4 text-sm">
              <p className="text-text-secondary mb-2">The agent operates in a multi-round loop:</p>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div className="glass rounded p-3">
                  <span className="text-neon-purple font-[family-name:var(--font-mono)] text-xs">Round N</span>
                  <p className="text-text-secondary text-sm mt-2">
                    Observe pool state → Identify vulnerability → Construct exploit
                    transaction → Simulate outcome
                  </p>
                </div>
                <div className="glass rounded p-3">
                  <span className="text-stability-green font-[family-name:var(--font-mono)] text-xs">Feedback</span>
                  <p className="text-text-secondary text-sm mt-2">
                    Evaluate profit/loss → Refine strategy → Escalate or pivot to
                    alternate attack vector
                  </p>
                </div>
              </div>
              <p className="text-text-muted text-xs mt-2">
                Each round produces a structured action with calculated profit,
                gas cost, and a natural-language reasoning trace for auditability.
              </p>
            </div>

            <div className="glass rounded-lg p-4 mb-6 border border-neon-purple/10">
              <h4 className="text-sm font-bold text-neon-purple font-[family-name:var(--font-mono)] uppercase tracking-wider mb-3">
                Attack Vector Discovery
              </h4>
              <p className="text-text-secondary text-sm leading-relaxed mb-3">
                The LLM agent has access to real-time pool metrics and can
                reason about:
              </p>
              <div className="grid grid-cols-2 gap-3 text-xs text-text-secondary">
                <div className="glass rounded p-2">
                  <span className="text-crisis-red font-[family-name:var(--font-mono)]">Price Manipulation</span>
                  <p className="mt-1">Sandwich attacks, oracle front-running</p>
                </div>
                <div className="glass rounded p-2">
                  <span className="text-crisis-red font-[family-name:var(--font-mono)]">Liquidity Drain</span>
                  <p className="mt-1">Flash loan cascades, pool imbalance exploits</p>
                </div>
                <div className="glass rounded p-2">
                  <span className="text-crisis-red font-[family-name:var(--font-mono)]">Governance Attacks</span>
                  <p className="mt-1">Flash-borrow voting power, proposal manipulation</p>
                </div>
                <div className="glass rounded p-2">
                  <span className="text-crisis-red font-[family-name:var(--font-mono)]">Cross-Protocol</span>
                  <p className="mt-1">Composability exploits across integrated protocols</p>
                </div>
              </div>
            </div>

            <div className="grid grid-cols-2 gap-3 mt-6">
              <div className="glass rounded-lg p-4">
                <p className="text-xs font-[family-name:var(--font-mono)] text-crisis-red uppercase tracking-wider mb-1">
                  Adversarial Mode
                </p>
                <p className="text-text-secondary text-sm">
                  LLM maximizes extracted value, testing protocol resilience
                  under worst-case AI-driven attacks.
                </p>
              </div>
              <div className="glass rounded-lg p-4">
                <p className="text-xs font-[family-name:var(--font-mono)] text-stability-green uppercase tracking-wider mb-1">
                  Defensive Mode
                </p>
                <p className="text-text-secondary text-sm">
                  Results reveal which protocols are vulnerable, informing
                  parameter tuning and circuit breaker placement.
                </p>
              </div>
            </div>

            <div className="mt-6 glass rounded-lg p-4 border border-crisis-red/10">
              <h4 className="text-sm font-bold text-crisis-red font-[family-name:var(--font-mono)] uppercase tracking-wider mb-3">
                MEV Extraction Pipeline
              </h4>
              <p className="text-text-secondary text-sm leading-relaxed">
                The agent simulates <b className="text-white">Maximal Extractable Value (MEV)</b>{" "}
                strategies including sandwich attacks, just-in-time liquidity, and
                backrunning. Each strategy is evaluated against the current mempool
                state and gas price conditions:
              </p>
              <TexBlock>
                {"\\text{MEV} = \\sum_{i=1}^{n} (\\Delta P_i \\cdot V_i) - \\sum_{i=1}^{n} G_i"}
              </TexBlock>
              <p className="text-text-secondary text-sm leading-relaxed">
                Where <Tex>{"\\Delta P_i"}</Tex> is the price delta exploited in
                transaction <Tex>{"i"}</Tex>, <Tex>{"V_i"}</Tex> is the volume,
                and <Tex>{"G_i"}</Tex> is the gas cost. The simulation tracks
                total MEV extracted across all rounds.
              </p>
            </div>
          </GlassPanel>
        </FadeIn>

        {/* ── D. AMM SLIPPAGE ──────────────────────────────────────── */}
        <FadeIn delay={0.2}>
          <GlassPanel className="mb-12">
            <SectionHead
              icon={ArrowDownUp}
              label="Layer 4 — AMM Physics"
              title="Constant-Product Slippage Model"
              color="red"
            />

            <p className="text-text-secondary leading-relaxed mb-4">
              Models the price impact of trades on automated market makers using
              the <b className="text-white">constant-product invariant</b>. For a
              pool with reserves <Tex>{"(x, y)"}</Tex> and initial price{" "}
              <Tex>{"P_0 = y/x"}</Tex>:
            </p>

            <div className="glass rounded-lg p-4 mb-4 text-sm">
              <div className="grid grid-cols-2 gap-2">
                <div className="text-text-secondary">
                  <span className="text-stability-green font-[family-name:var(--font-mono)]">Invariant:</span>{" "}
                  <Tex>{"k = x \\cdot y = \\text{const}"}</Tex>
                </div>
                <div className="text-text-secondary">
                  <span className="text-data-blue font-[family-name:var(--font-mono)]">Price:</span>{" "}
                  <Tex>{"P = y / x"}</Tex>
                </div>
              </div>
            </div>

            <p className="text-text-secondary leading-relaxed mb-4">
              For a swap of <Tex>{"\\Delta x"}</Tex> tokens in, the output and
              price impact are:
            </p>

            <TexBlock>
              {"\\Delta y = \\frac{y \\cdot \\Delta x}{x + \\Delta x}, \\quad \\text{Slippage} = \\frac{\\Delta x}{x + \\Delta x}"}
            </TexBlock>

            <p className="text-text-secondary leading-relaxed text-sm">
              The Rust-compiled AMM engine (<b className="text-white">encs_rust.AMMPool</b>)
              computes slippage curves across the full trade-size spectrum in
              sub-millisecond time, enabling real-time visualization of impermanent
              loss and price impact.
            </p>

            <div className="mt-6 glass rounded-lg p-4 border border-crisis-red/10">
              <h4 className="text-sm font-bold text-crisis-red font-[family-name:var(--font-mono)] uppercase tracking-wider mb-3">
                Impermanent Loss
              </h4>
              <p className="text-text-secondary text-sm leading-relaxed mb-3">
                Liquidity providers suffer <b className="text-white">impermanent loss (IL)</b>{" "}
                when the price ratio diverges from their entry point:
              </p>
              <TexBlock>
                {"\\text{IL}(r) = \\frac{2\\sqrt{r}}{1 + r} - 1"}
              </TexBlock>
              <p className="text-text-secondary text-sm leading-relaxed">
                Where <Tex>{"r = P_{\\text{current}} / P_{\\text{entry}}"}</Tex>. At
                a 2× price move, IL ≈ 5.7%. At 5×, IL ≈ 25.5%. The simulation
                visualizes IL curves alongside slippage to help LPs understand
                the full cost of providing liquidity under attack conditions.
              </p>
            </div>

            <div className="mt-4 glass rounded-lg p-3 text-xs text-text-muted border border-crisis-red/10">
              <b className="text-crisis-red">Concentrated Liquidity:</b> For
              Uniswap V3-style pools, IL is amplified within the active tick
              range. The simulation models this as a multiplier on the base IL
              formula proportional to range width.
            </div>
          </GlassPanel>
        </FadeIn>

        {/* ── E. CREDIT SCORING ──────────────────────────────────── */}
        <FadeIn delay={0.25}>
          <GlassPanel className="mb-12">
            <SectionHead
              icon={ShieldCheck}
              label="Layer 5 — Off-Chain + On-Chain"
              title="Dynamic Credit Scoring"
              color="green"
            />

            <p className="text-text-secondary leading-relaxed mb-4">
              A weighted 4-component model evaluates protocol and address
              creditworthiness in real-time, scoring from 50 to 1000 and assigning
              tiers from AAA (pristine) to C (critical):
            </p>

            <TexBlock>
              {"S = 0.35 \\cdot R_{\\text{repay}} + 0.25 \\cdot C_{\\text{collateral}} + 0.20 \\cdot E_{\\text{exposure}} + 0.20 \\cdot I_{\\text{interaction}}"}
            </TexBlock>

            <div className="glass rounded-lg p-4 mb-4 font-[family-name:var(--font-mono)] text-sm">
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-text-secondary text-center">
                {[
                  { tier: "AAA", range: "≥ 850", color: "text-stability-green" },
                  { tier: "AA", range: "700–849", color: "text-stability-green" },
                  { tier: "A", range: "550–699", color: "text-data-blue" },
                  { tier: "BBB", range: "400–549", color: "text-data-blue" },
                  { tier: "BB", range: "250–399", color: "text-amber-400" },
                  { tier: "B", range: "100–249", color: "text-crisis-red" },
                  { tier: "C", range: "< 100", color: "text-crisis-red" },
                ].map(({ tier, range, color }) => (
                  <div key={tier} className="glass rounded p-2">
                    <span className={`font-bold ${color}`}>{tier}</span>
                    <p className="text-[10px] mt-0.5">{range}</p>
                  </div>
                ))}
              </div>
            </div>

            <p className="text-text-secondary text-sm leading-relaxed">
              Each tier maps to dynamic borrow/interest/collateral multipliers.
              Scores are also published on-chain via the{" "}
              <b className="text-white">CreditScoring.sol</b> contract, enabling
              composable credit checks by other protocols. ZK proofs can attest
              to a tier without revealing the underlying score.
            </p>
          </GlassPanel>
        </FadeIn>

        {/* ── F. FRAUD DETECTION ──────────────────────────────────── */}
        <FadeIn delay={0.3}>
          <GlassPanel className="mb-12">
            <SectionHead
              icon={AlertTriangle}
              label="Layer 6 — Anomaly Intelligence"
              title="Fraud Detection Engine"
              color="red"
            />

            <p className="text-text-secondary leading-relaxed mb-4">
              A 5-pattern fraud detection engine combining statistical methods
              and unsupervised ML to flag suspicious on-chain activity in real-time:
            </p>

            <div className="glass rounded-lg p-4 mb-4 text-sm">
              <div className="grid grid-cols-1 gap-3 text-text-secondary">
                <div className="glass rounded p-3">
                  <span className="text-crisis-red font-[family-name:var(--font-mono)] text-xs">Wash Trading</span>
                  <p className="text-sm mt-1">Shannon entropy analysis — low-entropy address clusters indicate self-dealing circular flows.</p>
                </div>
                <div className="glass rounded p-3">
                  <span className="text-crisis-red font-[family-name:var(--font-mono)] text-xs">Oracle Manipulation</span>
                  <p className="text-sm mt-1">Z-score spike detection + EWMA smoothing flags sudden oracle price deviations beyond <Tex>{"3\\sigma"}</Tex>.</p>
                </div>
                <div className="glass rounded p-3">
                  <span className="text-crisis-red font-[family-name:var(--font-mono)] text-xs">Flash Loan Attacks</span>
                  <p className="text-sm mt-1">Temporal clustering of borrow→swap→repay within single blocks with abnormal profit margins.</p>
                </div>
                <div className="glass rounded p-3">
                  <span className="text-crisis-red font-[family-name:var(--font-mono)] text-xs">Liquidity Poisoning</span>
                  <p className="text-sm mt-1">Detection of strategic liquidity provision/removal timed around large trades (JIT manipulation).</p>
                </div>
                <div className="glass rounded p-3">
                  <span className="text-crisis-red font-[family-name:var(--font-mono)] text-xs">Coordinated Pump-Dump</span>
                  <p className="text-sm mt-1">Multi-address volume surges correlated with social media activity spikes, detected via IsolationForest ML.</p>
                </div>
              </div>
            </div>

            <p className="text-text-secondary text-sm leading-relaxed">
              Alerts are classified by severity (critical, high, medium, low) and
              feed into the credit scoring engine as negative signals, automatically
              adjusting tier ratings for flagged addresses.
            </p>
          </GlassPanel>
        </FadeIn>

        {/* ── G. ZERO-KNOWLEDGE PROOFS ────────────────────────────── */}
        <FadeIn delay={0.35}>
          <GlassPanel className="mb-12">
            <SectionHead
              icon={Lock}
              label="Layer 7 — Privacy"
              title="Zero-Knowledge Proof System"
              color="purple"
            />

            <p className="text-text-secondary leading-relaxed mb-4">
              Groth16 ZK proofs enable two privacy-preserving primitives in the
              system:
            </p>

            <div className="glass rounded-lg p-4 mb-4 text-sm">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-text-secondary">
                <div className="glass rounded p-3">
                  <span className="text-neon-purple font-[family-name:var(--font-mono)] text-xs">Private Order Commitments</span>
                  <p className="text-sm mt-2">
                    Orders are committed as <Tex>{"H = \\text{Poseidon}(\\text{orderSize}, \\text{salt})"}</Tex>,
                    then revealed and verified on-chain — enabling front-running-resistant order execution via the PrivateOrderRouter.sol contract.
                    The circuit also range-checks <Tex>{"\\text{orderSize} \\le \\text{maxAllowed}"}</Tex>.
                  </p>
                </div>
                <div className="glass rounded p-3">
                  <span className="text-neon-purple font-[family-name:var(--font-mono)] text-xs">Credit Tier Privacy</span>
                  <p className="text-sm mt-2">
                    Provers demonstrate their credit tier meets a minimum threshold without
                    revealing the exact score, attested on-chain via ZKSoulboundToken.sol
                    — non-transferable credential tokens.
                  </p>
                </div>
              </div>
            </div>

            <p className="text-text-secondary text-sm leading-relaxed">
              The proof pipeline uses <b className="text-white">Circom 2.1.0</b> circuits
              compiled to R1CS, <b className="text-white">snarkjs</b> for
              trusted setup and proof generation, and the{" "}
              <b className="text-white">Groth16Verifier.sol</b> contract for
              on-chain verification in constant gas (~200K gas per proof).
            </p>
          </GlassPanel>
        </FadeIn>

        {/* ── G2. DERIVATIVES — BLACK-SCHOLES & FUNDING RATES ─────── */}
        <FadeIn delay={0.37}>
          <GlassPanel className="mb-12">
            <SectionHead
              icon={TrendingDown}
              label="Layer 8 — Derivatives"
              title="Perpetual Futures & Options Pricing"
              color="red"
            />

            <p className="text-text-secondary leading-relaxed mb-4">
              The on-chain derivatives suite extends the simulation's attack surface
              with two contract types: <b className="text-white">PerpetualFutures</b> (funding
              rate mechanics) and <b className="text-white">OptionsVault</b> (European-style
              Black-Scholes pricing).
            </p>

            <div className="glass rounded-lg p-4 mb-4">
              <h4 className="text-sm font-bold text-crisis-red font-[family-name:var(--font-mono)] uppercase tracking-wider mb-3">
                Black-Scholes Option Pricing
              </h4>
              <p className="text-text-secondary text-sm leading-relaxed mb-3">
                The call price <Tex>{"C"}</Tex> for a European option with spot price{" "}
                <Tex>{"S"}</Tex>, strike <Tex>{"K"}</Tex>, risk-free rate <Tex>{"r"}</Tex>,
                volatility <Tex>{"\\sigma"}</Tex>, and time to expiry <Tex>{"T"}</Tex>:
              </p>
              <TexBlock>
                {"C = S \\cdot \\Phi(d_1) - K \\cdot e^{-rT} \\cdot \\Phi(d_2)"}
              </TexBlock>
              <p className="text-text-secondary text-sm leading-relaxed mb-2">where:</p>
              <TexBlock>
                {"d_1 = \\frac{\\ln(S/K) + (r + \\sigma^2/2)T}{\\sigma\\sqrt{T}}, \\quad d_2 = d_1 - \\sigma\\sqrt{T}"}
              </TexBlock>
              <p className="text-text-secondary text-sm leading-relaxed">
                The <b className="text-white">OptionsVault.sol</b> contract uses an Abramowitz
                &amp; Stegun polynomial approximation for <Tex>{"\\Phi(x)"}</Tex> (standard
                normal CDF) to compute on-chain option prices in fixed-point arithmetic.
                Delta (<Tex>{"\\Delta = \\Phi(d_1)"}</Tex>) is exposed for hedging.
              </p>
            </div>

            <div className="glass rounded-lg p-4 mb-4">
              <h4 className="text-sm font-bold text-crisis-red font-[family-name:var(--font-mono)] uppercase tracking-wider mb-3">
                Perpetual Futures Funding Rate
              </h4>
              <p className="text-text-secondary text-sm leading-relaxed mb-3">
                Perpetual futures use hourly funding payments to anchor the perpetual
                price <Tex>{"P_{mark}"}</Tex> to the spot index <Tex>{"P_{index}"}</Tex>:
              </p>
              <TexBlock>
                {"r_{\\text{funding}} = \\text{clamp}\\left(\\frac{P_{mark} - P_{index}}{P_{index}},\\; -0.1\\%,\\; +0.1\\%\\right)"}
              </TexBlock>
              <p className="text-text-secondary text-sm leading-relaxed">
                Positions below the 5% maintenance margin are liquidated with a 1% penalty.
                <b className="text-white"> PerpetualFutures.sol</b> supports leverage up to 20×
                with position-level P&amp;L tracking driven by the mark price oracle.
              </p>
            </div>
          </GlassPanel>
        </FadeIn>

        {/* ── H. V3 CONCENTRATED-LIQUIDITY IL ─────────────────────── */}
        <FadeIn delay={0.4}>
          <GlassPanel className="mb-12">
            <SectionHead
              icon={ArrowDownUp}
              label="Layer 4b — Advanced AMM"
              title="V3 Concentrated-Liquidity IL"
              color="red"
            />

            <p className="text-text-secondary leading-relaxed mb-4">
              For Uniswap V3 positions with concentrated liquidity in a tick range{" "}
              <Tex>{"[t_l, t_u]"}</Tex>, impermanent loss is amplified relative
              to the V2 constant-product formula. The position value at price{" "}
              <Tex>{"P"}</Tex> vs hold value is:
            </p>

            <TexBlock>
              {"V_{\\text{LP}}(P) = \\begin{cases} L(\\sqrt{P} - \\sqrt{P_l}) + L \\cdot P_l / \\sqrt{P_l} & \\text{if } P_l \\le P \\le P_u \\\\ L(\\sqrt{P_u} - \\sqrt{P_l}) & \\text{if } P > P_u \\\\ L \\cdot P / \\sqrt{P_l} & \\text{if } P < P_l \\end{cases}"}
            </TexBlock>

            <p className="text-text-secondary text-sm leading-relaxed">
              The simulation uses <b className="text-white">real Uniswap V3 mint data</b> from
              the ETL pipeline to determine actual tick ranges, computing IL with
              tick-range-aware valuation rather than the simplified V2 formula.
              The Rust <b className="text-white">impermanent_loss_v3()</b> function
              handles multi-tick crossing for precise position valuation.
            </p>
          </GlassPanel>
        </FadeIn>

        {/* ── I. TEMPORAL DATA PIPELINE ───────────────────────────── */}
        <FadeIn delay={0.45}>
          <GlassPanel className="mb-12">
            <SectionHead
              icon={Database}
              label="Data Foundation"
              title="Temporal Data Pipeline"
              color="blue"
            />

            <p className="text-text-secondary leading-relaxed mb-4">
              The GNN and simulation engines are trained and fed by a comprehensive
              temporal data pipeline ingesting from multiple on-chain sources:
            </p>

            <div className="glass rounded-lg p-4 mb-4 text-sm">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-text-secondary">
                <div className="glass rounded p-2">
                  <span className="text-data-blue font-[family-name:var(--font-mono)]">DExposure</span>
                  <p className="text-[11px] mt-1">283 weekly snapshots (2020–2025), 4,500+ protocols, TVL + risk metrics</p>
                </div>
                <div className="glass rounded p-2">
                  <span className="text-data-blue font-[family-name:var(--font-mono)]">Uniswap V3</span>
                  <p className="text-[11px] mt-1">7.5M+ swap events, 275K mints, 328K burns via The Graph subgraph</p>
                </div>
                <div className="glass rounded p-2">
                  <span className="text-data-blue font-[family-name:var(--font-mono)]">Aave V3</span>
                  <p className="text-[11px] mt-1">Supplies, borrows, repays, liquidations, flash loans — incremental ETL</p>
                </div>
                <div className="glass rounded p-2">
                  <span className="text-data-blue font-[family-name:var(--font-mono)]">DeFiLlama</span>
                  <p className="text-[11px] mt-1">Stablecoin market data, protocol metadata, category classification</p>
                </div>
              </div>
            </div>

            <p className="text-text-secondary text-sm leading-relaxed mb-4">
              Crash labels use a threshold of <Tex>{"\\Delta\\text{TVL} > 30\\%"}</Tex> on
              protocols with TVL &gt; $1M. The temporal split ensures no future
              leakage: 70% train / 15% validation / 15% test ordered chronologically.
              Only protocols appearing in <Tex>{"\\ge 20"}</Tex> weekly snapshots
              are included (<b className="text-white">MIN_NODE_APPEARANCES = 20</b>).
            </p>

            <p className="text-text-secondary text-sm leading-relaxed">
              All data is stored as Parquet with incremental checkpointing.
              The ETL pipeline uses Polars lazy evaluation with streaming
              collection and configurable row caps for memory-bounded processing.
            </p>
          </GlassPanel>
        </FadeIn>

        {/* References */}
        <FadeIn delay={0.25}>
          <div className="text-xs text-text-muted space-y-1 font-[family-name:var(--font-mono)]">
            <p className="text-text-secondary font-semibold mb-2">References</p>
            <p>
              Adams, H. et al. (2021). &ldquo;Uniswap v3 Core.&rdquo; Uniswap Labs Whitepaper.
            </p>
            <p>
              Daian, P. et al. (2020). &ldquo;Flash Boys 2.0: Frontrunning in Decentralized
              Exchanges.&rdquo; <i>IEEE S&amp;P</i>.
            </p>
            <p>
              Qin, K. et al. (2021). &ldquo;Attacking the DeFi Ecosystem with Flash Loans
              for Fun and Profit.&rdquo; <i>FC 2021</i>.
            </p>
            <p>
              Zhou, L. et al. (2021). &ldquo;High-Frequency Trading on Decentralized
              On-Chain Exchanges.&rdquo; <i>IEEE S&amp;P</i>.
            </p>
          </div>
        </FadeIn>
      </div>
    </div>
  );
}
