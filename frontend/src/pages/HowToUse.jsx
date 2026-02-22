import { motion } from "framer-motion";
import GlassPanel from "../components/GlassPanel";
import {
  Zap,
  Timer,
  Bot,
  Waves,
  Search,
  ArrowRight,
  Activity,
} from "lucide-react";

const STEPS = [
  {
    icon: Zap,
    color: "crisis-red",
    title: "Flash Loan Volume",
    tag: "LIQUIDITY SHOCK",
    body: `Control the size of the instantaneous, uncollateralised flash loan injected into the AMM pool. Larger volumes drain more liquidity in a single atomic transaction, amplifying slippage across the constant-product curve.`,
    params: [
      {
        name: "flash_loan_volume",
        desc: "Dollar amount borrowed and repaid in one block (e.g. $10 M).",
      },
      {
        name: "pool_price",
        desc: "Starting price of the token pair in the AMM pool.",
      },
      {
        name: "pool_liquidity",
        desc: "Total liquidity seeded in the pool (reserve size).",
      },
    ],
    watch:
      "Watch the slippage curve steepen as volume grows. A $50 M flash loan on a $100 M pool can move price by >30 %, cascading into liquidations on lending protocols that reference the pool price as an oracle.",
  },
  {
    icon: Timer,
    color: "neon-purple",
    title: "Oracle Latency",
    tag: "INFORMATION DELAY",
    body: `Simulate stale price feeds. When an oracle lags behind real-time DEX prices, arbitrageurs exploit the gap — borrowing against an inflated collateral value or triggering premature liquidations before the oracle catches up.`,
    params: [
      {
        name: "synthetic_oracle_lag_ms",
        desc: "Delay in milliseconds between true price and oracle observation.",
      },
    ],
    watch:
      "Higher lag widens the arbitrage window. At ≥ 500 ms the simulation will show a spike in total liquidated value, because under-collateralised positions persist long enough to be exploited.",
  },
  {
    icon: Bot,
    color: "data-blue",
    title: "Agentic AI Attacker",
    tag: "LLM EXPLOITATION",
    body: `Enable a GPT-class agent that autonomously iterates attack strategies against the lending pool. Each round the agent analyses the current pool state, proposes a multi-step exploit (e.g. sandwich + oracle manipulation), and the engine evaluates the outcome.`,
    params: [
      {
        name: "enable_llm_attacker",
        desc: "Toggle the agentic attacker on or off.",
      },
      {
        name: "llm_rounds",
        desc: "Number of iterative strategy refinements the LLM performs.",
      },
    ],
    watch:
      "Compare runs with and without the attacker. The LLM typically finds compound strategies that drain 2–5× more value than a naïve flash loan by chaining oracle manipulation with liquidation front-running.",
  },
  {
    icon: Waves,
    color: "stability-green",
    title: "Slippage & AMM Mechanics",
    tag: "CONSTANT PRODUCT",
    body: `The engine uses a Rust-compiled constant-product AMM (x · y = k) to compute exact slippage for every simulated swap. The slippage curve in the results shows price impact across the full trade size, helping you identify the inflection point where the pool "breaks".`,
    params: [
      {
        name: "num_workers",
        desc: "Parallel simulation threads for Monte-Carlo runs.",
      },
    ],
    watch:
      "Look at the slippage curve chart. The knee of the curve reveals the pool's effective capacity — beyond that point, each additional dollar of trade volume produces disproportionately more slippage.",
  },
];

const PRESET_SCENARIOS = [
  {
    name: "Flash Loan Default",
    desc: "$10 M flash loan, 200 ms lag, no LLM — baseline stress test.",
  },
  {
    name: "Agentic Whale Attack",
    desc: "$50 M flash loan, 800 ms lag, LLM enabled (10 rounds) — worst-case adversarial.",
  },
  {
    name: "Low-Liquidity Pool",
    desc: "$5 M pool, $2 M flash loan — tests thin-market fragility.",
  },
];

export default function HowToUse() {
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

      <div className="relative z-10 max-w-4xl mx-auto space-y-12">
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
              USER GUIDE
            </span>
          </div>
          <h1 className="text-4xl md:text-5xl font-bold bg-clip-text text-transparent bg-gradient-to-r from-white via-white to-white/60">
            How to Use the Simulator
          </h1>
          <p className="text-text-secondary text-lg max-w-2xl mx-auto">
            Tune four axes of DeFi risk — flash loan volume, oracle latency,
            agentic AI exploitation, and AMM slippage — then read the results.
          </p>
        </motion.div>

        {/* Steps */}
        {STEPS.map((step, i) => (
        <motion.section
            key={step.title}
            initial={{ opacity: 0, x: i % 2 === 0 ? -20 : 20 }}
          whileInView={{ opacity: 1, x: 0 }}
          viewport={{ once: true }}
          transition={{ delay: 0.1 }}
        >
            <GlassPanel className={`p-8 border-l-4 border-l-${step.color}`}>
            <div className="flex items-center gap-4 mb-6">
                <div
                  className={`p-3 rounded-xl bg-${step.color}/10 border border-${step.color}/20 shadow-[0_0_15px_-3px]`}
                >
                  <step.icon className={`w-6 h-6 text-${step.color}`} />
              </div>
              <div>
                  <h2 className="text-2xl font-bold text-white">{step.title}</h2>
                  <p
                    className={`text-sm text-${step.color} font-[family-name:var(--font-mono)] uppercase tracking-wider`}
                  >
                    {step.tag}
                </p>
              </div>
            </div>

            <p className="text-text-secondary leading-relaxed mb-6">
                {step.body}
            </p>

            <div className="grid md:grid-cols-2 gap-4">
              <div className="p-4 rounded-lg bg-white/5 border border-white/10">
                <h4 className="text-sm font-bold text-white mb-2 flex items-center gap-2">
                    <Activity className="w-3 h-3 text-text-muted" /> Parameters
                </h4>
                <ul className="space-y-2 text-xs text-text-secondary">
                    {step.params.map((p) => (
                      <li key={p.name}>
                        <strong className="text-white font-mono">
                          {p.name}:
                        </strong>{" "}
                        {p.desc}
                      </li>
                    ))}
                </ul>
              </div>
              <div className="p-4 rounded-lg bg-white/5 border border-white/10">
                <h4 className="text-sm font-bold text-white mb-2 flex items-center gap-2">
                    <Search className="w-3 h-3 text-text-muted" /> What to Look
                    For
                </h4>
                  <p className="text-xs text-text-secondary">{step.watch}</p>
              </div>
            </div>
          </GlassPanel>
        </motion.section>
        ))}

        {/* Preset Scenarios */}
        <motion.section
          initial={{ opacity: 0, y: 20 }}
          whileInView={{ opacity: 1, y: 0 }}
          viewport={{ once: true }}
          transition={{ delay: 0.2 }}
        >
          <GlassPanel className="p-8 border-l-4 border-l-data-blue">
            <h2 className="text-2xl font-bold text-white mb-4">
              Quick-Start Presets
            </h2>
            <p className="text-text-secondary text-sm mb-6">
              Use the scenario dropdown on the Simulation page to load one of
              these pre-configured parameter sets, then click{" "}
              <strong className="text-white">Run Simulation</strong>.
            </p>
            <div className="space-y-3">
              {PRESET_SCENARIOS.map((s) => (
                <div
                  key={s.name}
                  className="flex items-start gap-3 p-3 rounded-lg bg-white/5 border border-white/10"
                >
                  <ArrowRight className="w-4 h-4 mt-0.5 text-stability-green shrink-0" />
                  <div>
                    <span className="text-sm font-bold text-white">{s.name}</span>
                    <p className="text-xs text-text-secondary mt-0.5">{s.desc}</p>
              </div>
              </div>
              ))}
            </div>
          </GlassPanel>
        </motion.section>
      </div>
    </div>
  );
}
//     return (
//         <div className="min-h-screen w-full bg-void text-text-primary px-6 py-24 font-[family-name:var(--font-sans)] selection:bg-stability-green/30 selection:text-stability-green">

//             {/* Background Gradients */}
//             <div className="fixed inset-0 z-0 pointer-events-none">
//                 <div className="absolute top-[-10%] left-[-10%] w-[40%] h-[40%] bg-data-blue/10 rounded-full blur-[100px] animate-pulse" />
//                 <div className="absolute bottom-[-10%] right-[-10%] w-[40%] h-[40%] bg-crisis-red/10 rounded-full blur-[100px] animate-pulse" style={{ animationDelay: "2s" }} />
//             </div>

//             <div className="relative z-10 max-w-4xl mx-auto space-y-12">

//                 {/* Header */}
//                 <motion.div
//                     initial={{ opacity: 0, y: 20 }}
//                     animate={{ opacity: 1, y: 0 }}
//                     className="text-center space-y-4"
//                 >
//                     <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-white/5 border border-white/10 mb-4">
//                         <span className="relative flex h-2 w-2">
//                             <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-stability-green opacity-75"></span>
//                             <span className="relative inline-flex rounded-full h-2 w-2 bg-stability-green"></span>
//                         </span>
//                         <span className="text-xs font-medium text-stability-green tracking-wider font-[family-name:var(--font-mono)]">OPERATIONAL MANUAL</span>
//                     </div>
//                     <h1 className="text-4xl md:text-5xl font-bold bg-clip-text text-transparent bg-gradient-to-r from-white via-white to-white/60">
//                         Redline Simulation Guide
//                     </h1>
//                     <p className="text-text-secondary text-lg max-w-2xl mx-auto">
//                         A technical guide to stress-testing protocol robustness using the four pillars of systemic intelligence.
//                     </p>
//                 </motion.div>

//                 {/* 1. Liquidity Engine (Rust) */}
//                 <motion.section
//                     initial={{ opacity: 0, x: -20 }}
//                     whileInView={{ opacity: 1, x: 0 }}
//                     viewport={{ once: true }}
//                     transition={{ delay: 0.1 }}
//                 >
//                     <GlassPanel className="p-8 border-l-4 border-l-stability-green">
//                         <div className="flex items-center gap-4 mb-6">
//                             <div className="p-3 rounded-xl bg-stability-green/10 border border-stability-green/20 shadow-[0_0_15px_-3px_rgba(52,211,153,0.3)]">
//                                 <Cpu className="w-6 h-6 text-stability-green" />
//                             </div>
//                             <div>
//                                 <h2 className="text-2xl font-bold text-white">Liquidity Engine (Rust)</h2>
//                                 <p className="text-sm text-stability-green font-[family-name:var(--font-mono)] uppercase tracking-wider">High-Performance AMM Simulation</p>
//                             </div>
//                         </div>

//                         <p className="text-text-secondary leading-relaxed mb-6">
//                             Models deterministic <strong>Automated Market Maker (AMM)</strong> behavior under extreme sell pressure[cite: 95, 117]. The Rust-powered core executes 10,000 Monte Carlo simulations in under 2 seconds to quantify protocol fragility[cite: 216].
//                         </p>

//                         <div className="grid md:grid-cols-2 gap-4">
//                             <div className="p-4 rounded-lg bg-white/5 border border-white/10">
//                                 <h4 className="text-sm font-bold text-white mb-2 flex items-center gap-2">
//                                     <Activity className="w-3 h-3 text-text-muted" /> Key Parameters
//                                 </h4>
//                                 <ul className="space-y-2 text-xs text-text-secondary">
//                                     <li><strong className="text-white">Slippage Threshold:</strong> Max acceptable price deviation before trade rejection[cite: 102, 117].</li>
//                                     <li><strong className="text-white">Swap Volume:</strong> Magnitude of simulated sequential sell orders[cite: 117].</li>
//                                     <li><strong className="text-white">Concentrated Liquidity:</strong> Virtual reserve depth across specific price ticks[cite: 107, 117].</li>
//                                 </ul>
//                             </div>
//                             <div className="p-4 rounded-lg bg-white/5 border border-white/10">
//                                 <h4 className="text-sm font-bold text-white mb-2 flex items-center gap-2">
//                                     <Search className="w-3 h-3 text-text-muted" /> What to Look For
//                                 </h4>
//                                 <p className="text-xs text-text-secondary">
//                                     Monitor the <strong>Time-to-Drain</strong> metric. Watch how concentrated capital efficiency transforms into systemic fragility when price breaches boundary ticks[cite: 116, 119].
//                                 </p>
//                             </div>
//                         </div>
//                     </GlassPanel>
//                 </motion.section>

//                 {/* 2. Contagion Model (ST-GNN) */}
//                 <motion.section
//                     initial={{ opacity: 0, x: 20 }}
//                     whileInView={{ opacity: 1, x: 0 }}
//                     viewport={{ once: true }}
//                     transition={{ delay: 0.2 }}
//                 >
//                     <GlassPanel className="p-8 border-l-4 border-l-data-blue">
//                         <div className="flex items-center gap-4 mb-6">
//                             <div className="p-3 rounded-xl bg-data-blue/10 border border-data-blue/20 shadow-[0_0_15px_-3px_rgba(59,130,246,0.3)]">
//                                 <GitBranch className="w-6 h-6 text-data-blue" />
//                             </div>
//                             <div>
//                                 <h2 className="text-2xl font-bold text-white">Contagion Model (ST-GNN)</h2>
//                                 <p className="text-sm text-data-blue font-[family-name:var(--font-mono)] uppercase tracking-wider">Graph-Based Risk Inference</p>
//                             </div>
//                         </div>

//                         <p className="text-text-secondary leading-relaxed mb-6">
//                             A Spatio-temporal <strong>Graph Neural Network</strong> that assigns risk scores to protocols based on shared collateral and inter-protocol credit dependencies. Maps the "hidden fault-lines" across 4,500+ protocol interconnections[cite: 136, 166].
//                         </p>

//                         <div className="grid md:grid-cols-2 gap-4">
//                             <div className="p-4 rounded-lg bg-white/5 border border-white/10">
//                                 <h4 className="text-sm font-bold text-white mb-2 flex items-center gap-2">
//                                     <Activity className="w-3 h-3 text-text-muted" /> Key Parameters
//                                 </h4>
//                                 <ul className="space-y-2 text-xs text-text-secondary">
//                                     <li><strong className="text-white">Node Centrality:</strong> Protocol importance within the systemic exposure map[cite: 184].</li>
//                                     <li><strong className="text-white">Shock Propagation:</strong> Speed at which TVL drains cascade to neighbors[cite: 122].</li>
//                                     <li><strong className="text-white">Credit Score:</strong> Dynamic participant rating based on repayment behavior[cite: 141].</li>
//                                 </ul>
//                             </div>
//                             <div className="p-4 rounded-lg bg-white/5 border border-white/10">
//                                 <h4 className="text-sm font-bold text-white mb-2 flex items-center gap-2">
//                                     <Search className="w-3 h-3 text-text-muted" /> What to Look For
//                                 </h4>
//                                 <p className="text-xs text-text-secondary">
//                                     Identify <strong>Cascade Amplifiers</strong>. High-risk nodes like Lido or Aave can trigger systemic insolvency if their shared collateral devalues[cite: 216].
//                                 </p>
//                             </div>
//                         </div>
//                     </GlassPanel>
//                 </motion.section>

//                 {/* 3. Adversarial Agents (AI) */}
//                 <motion.section
//                     initial={{ opacity: 0, x: -20 }}
//                     whileInView={{ opacity: 1, x: 0 }}
//                     viewport={{ once: true }}
//                     transition={{ delay: 0.3 }}
//                 >
//                     <GlassPanel className="p-8 border-l-4 border-l-crisis-red">
//                         <div className="flex items-center gap-4 mb-6">
//                             <div className="p-3 rounded-xl bg-crisis-red/10 border border-crisis-red/20 shadow-[0_0_15px_-3px_rgba(255,42,109,0.3)]">
//                                 <Gamepad2 className="w-6 h-6 text-crisis-red" />
//                             </div>
//                             <div>
//                                 <h2 className="text-2xl font-bold text-white">Adversarial Agents (AI)</h2>
//                                 <p className="text-sm text-crisis-red font-[family-name:var(--font-mono)] uppercase tracking-wider">Multi-Agent Stress Testing</p>
//                             </div>
//                         </div>

//                         <p className="text-text-secondary leading-relaxed mb-6">
//                             Pits autonomous <strong>Agentic AI</strong> entities—Whales, Arbitrageurs, and Predatory Liquidators—against the protocol to discover economic vulnerabilities[cite: 160, 166, 170].
//                         </p>

//                         <div className="grid md:grid-cols-2 gap-4">
//                             <div className="p-4 rounded-lg bg-white/5 border border-white/10">
//                                 <h4 className="text-sm font-bold text-white mb-2 flex items-center gap-2">
//                                     <Activity className="w-3 h-3 text-text-muted" /> Key Vectors
//                                 </h4>
//                                 <ul className="space-y-2 text-xs text-text-secondary">
//                                     <li><strong className="text-white">Flash Loan Exploits:</strong> Atomic uncollateralized borrowing to skew pools[cite: 172, 174].</li>
//                                     <li><strong className="text-white">Oracle Manipulation:</strong> Poisoning data feeds to trigger unwarranted liquidations[cite: 61, 65].</li>
//                                     <li><strong className="text-white">Wash Trading:</strong> Coordinated AI behaviors to spoof liquidity depth[cite: 170].</li>
//                                 </ul>
//                             </div>
//                             <div className="p-4 rounded-lg bg-white/5 border border-white/10">
//                                 <h4 className="text-sm font-bold text-white mb-2 flex items-center gap-2">
//                                     <Search className="w-3 h-3 text-text-muted" /> What to Look For
//                                 </h4>
//                                 <p className="text-xs text-text-secondary">
//                                     Watch for <strong>Liquidation Cascades</strong>. Observe how AI liquidators dump seized collateral, further depressing prices in a self-reinforcing downward spiral[cite: 130, 133].
//                                 </p>
//                             </div>
//                         </div>
//                     </GlassPanel>
//                 </motion.section>

//                 {/* 4. Compliance & Shocks */}
//                 <motion.section
//                     initial={{ opacity: 0, y: 20 }}
//                     whileInView={{ opacity: 1, y: 0 }}
//                     viewport={{ once: true }}
//                     transition={{ delay: 0.4 }}
//                 >
//                     <GlassPanel className="p-8 border-l-4 border-l-neon-purple">
//                         <div className="flex items-center gap-4 mb-6">
//                             <div className="p-3 rounded-xl bg-neon-purple/10 border border-neon-purple/20 shadow-[0_0_15px_-3px_rgba(139,92,246,0.3)]">
//                                 <ShieldAlert className="w-6 h-6 text-neon-purple" />
//                             </div>
//                             <div>
//                                 <h2 className="text-2xl font-bold text-white">Compliance & Shocks</h2>
//                                 <p className="text-sm text-neon-purple font-[family-name:var(--font-mono)] uppercase tracking-wider">Institutional Guardrails</p>
//                             </div>
//                         </div>

//                         <p className="text-text-secondary leading-relaxed mb-6">
//                             Simulates the frictional costs and systemic impacts of <strong>Identity-Bound Execution</strong> using the ERC-3643 standard. Evaluates protocol behavior under sudden regulatory freezes or stablecoin de-pegging[cite: 13, 87].
//                         </p>

//                         <div className="grid md:grid-cols-2 gap-4">
//                             <div className="p-4 rounded-lg bg-white/5 border border-white/10">
//                                 <h4 className="text-sm font-bold text-white mb-2 flex items-center gap-2">
//                                     <Shield className="w-3 h-3 text-text-muted" /> Key Mechanisms
//                                 </h4>
//                                 <ul className="space-y-2 text-xs text-text-secondary">
//                                     <li><strong className="text-white">ERC-3643 Verification:</strong> Mandatory identity checks for every transfer[cite: 82, 84].</li>
//                                     <li><strong className="text-white">Oracle Latency:</strong> Injection of programmatic delays into price feeds[cite: 59, 63].</li>
//                                     <li><strong className="text-white">Asset Clawbacks:</strong> Simulated emergency freezes for regulatory recovery[cite: 87].</li>
//                                 </ul>
//                             </div>
//                             <div className="p-4 rounded-lg bg-white/5 border border-white/10">
//                                 <h4 className="text-sm font-bold text-white mb-2 flex items-center gap-2">
//                                     <TrendingDown className="w-3 h-3 text-text-muted" /> Black Swan Triggers
//                                 </h4>
//                                 <p className="text-xs text-text-secondary">
//                                     Test the <strong>Oracle Circuit Breakers</strong>. If a simulated price feed fails for 8 minutes, can the protocol halt operations before catastrophic liquidation? [cite: 63, 66]
//                                 </p>
//                             </div>
//                         </div>
//                     </GlassPanel>
//                 </motion.section>

//             </div>
//         </div>
//     );
// }
