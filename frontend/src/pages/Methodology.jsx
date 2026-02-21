import { motion } from "framer-motion";
import {
  Zap,
  BrainCircuit,
  Bot,
  ArrowDownUp,
  ShieldAlert,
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
            A deep-dive into the four computational layers powering the Rust-eze
            DeFi simulation engine: flash loan mechanics, graph intelligence,
            agentic AI attack modelling, and AMM slippage physics.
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
              An <b className="text-white">edge-aware PNA</b> (Principal Neighbourhood Aggregation)
              model learns to predict protocol risk scores from the DeFi protocol
              interconnection topology. It uses multi-aggregators and degree scalers
              for hub-heavy networks. Each node has a{" "}
              <b className="text-white">13-dimensional feature vector</b>:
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
              </div>
            </div>

            <p className="text-text-secondary leading-relaxed mb-4">
              The message-passing uses multiple aggregators and degree scalers:
            </p>

            <TexBlock>
              {"\\mathbf{h}_i^{(l+1)} = \\sigma\\!\\Big( \\Vert_{a \\in \\mathcal{A}} \\text{AGG}_a(\\mathcal{N}(i)) \\Big)"}
            </TexBlock>

            <p className="text-text-secondary leading-relaxed text-sm">
              Trained on historical DeFi exploit data and protocol failure scenarios,
              then <b className="text-white">aggregated into a continuous risk score</b>.
              The objective is <b className="text-white">weighted MSE regression</b> to predict
              each protocol&rsquo;s contagion risk in [0,1].
            </p>

            <div className="mt-6 glass rounded-lg p-4 border border-data-blue/10">
              <h4 className="text-sm font-bold text-data-blue font-[family-name:var(--font-mono)] uppercase tracking-wider mb-3">
                Training Details
              </h4>
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-sm text-text-secondary">
                <div className="glass rounded p-2 text-center">
                  <span className="text-data-blue font-[family-name:var(--font-mono)]">Loss</span>
                  <p className="text-[11px] mt-1">Weighted MSE (5× high-risk, 2× mid-risk)</p>
                </div>
                <div className="glass rounded p-2 text-center">
                  <span className="text-data-blue font-[family-name:var(--font-mono)]">Scheduler</span>
                  <p className="text-[11px] mt-1">AdamW + CosineAnnealingWarmRestarts</p>
                </div>
                <div className="glass rounded p-2 text-center">
                  <span className="text-data-blue font-[family-name:var(--font-mono)]">Regularisation</span>
                  <p className="text-[11px] mt-1">Dropout <Tex>{"p = 0.2"}</Tex> with residual PNA blocks</p>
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
