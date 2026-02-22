import { useState, useMemo } from "react";
import { motion, AnimatePresence } from "framer-motion";
import GlassPanel from "../components/GlassPanel";
import { Search, ChevronDown, ChevronUp, BookOpen } from "lucide-react";
import { cn } from "../lib/utils";

/* ─── DeFi Glossary ──────────────────────────── */
const TERMS = [
  {
    term: "Flash Loan",
    category: "Lending",
    definition:
      "An uncollateralised loan that must be borrowed and repaid within a single blockchain transaction. If the borrower cannot repay, the entire transaction reverts atomically.",
    context:
      "The simulator injects a flash loan of configurable size into the AMM pool to stress-test liquidity drain and cascading liquidations.",
  },
  {
    term: "Automated Market Maker (AMM)",
    category: "DEX",
    definition:
      "A smart-contract mechanism that prices assets algorithmically using a bonding curve (e.g. x · y = k) instead of a traditional order book.",
    context:
      "The Rust AMM engine uses the constant-product invariant to compute exact slippage for every simulated swap.",
  },
  {
    term: "Constant-Product Invariant",
    category: "DEX",
    definition:
      "The rule x · y = k that governs Uniswap-style pools. After every trade the product of the two reserve balances must remain constant, producing a convex price curve.",
    context:
      "All slippage calculations in the simulation derive from this invariant.",
  },
  {
    term: "Slippage",
    category: "DEX",
    definition:
      "The difference between the expected price and the executed price of a trade. Larger trades on smaller pools produce higher slippage.",
    context:
      "Reported as max_slippage and mean_slippage in simulation results. The slippage curve chart visualises price impact across trade sizes.",
  },
  {
    term: "Impermanent Loss (IL)",
    category: "DEX",
    definition:
      "The opportunity cost incurred by liquidity providers when the price ratio of pooled tokens diverges from the ratio at deposit time. It becomes 'permanent' only on withdrawal.",
    context:
      "The Methodology page derives the IL formula from the constant-product invariant.",
  },
  {
    term: "Liquidity Pool",
    category: "DEX",
    definition:
      "A smart contract holding reserves of two or more tokens that traders swap against. Liquidity providers deposit tokens and earn trading fees.",
    context:
      "pool_liquidity sets the initial reserve size of the simulated pool.",
  },
  {
    term: "Oracle",
    category: "Infrastructure",
    definition:
      "A service that delivers off-chain or cross-contract price data to smart contracts. Stale or manipulated oracle feeds are a major exploit vector.",
    context:
      "synthetic_oracle_lag_ms controls how far behind the oracle falls, widening the arbitrage window for attackers.",
  },
  {
    term: "Oracle Manipulation",
    category: "Attack",
    definition:
      "An exploit that artificially moves the price reported by an oracle — often by executing a large swap on a low-liquidity pool — to borrow against inflated collateral or trigger premature liquidations.",
    context:
      "The agentic AI attacker can chain oracle manipulation with flash loans for compound exploits.",
  },
  {
    term: "Liquidation",
    category: "Lending",
    definition:
      "The forced closure of an under-collateralised position when the collateral value falls below the protocol's maintenance threshold. A liquidator repays part of the debt and claims discounted collateral.",
    context:
      "total_liquidated in the simulation output shows cumulative USD value liquidated across all positions.",
  },
  {
    term: "Collateral Factor",
    category: "Lending",
    definition:
      "The maximum fraction of a deposited asset's value that can be borrowed against it. A 75 % collateral factor means $100 of collateral supports at most $75 of debt.",
    context:
      "Lower collateral factors reduce liquidation risk but limit capital efficiency.",
  },
  {
    term: "Total Value Locked (TVL)",
    category: "Metrics",
    definition:
      "The aggregate dollar value of all assets deposited in a DeFi protocol's smart contracts. Serves as the primary measure of protocol size and adoption.",
    context:
      "Node sizes in the topology graph scale with TVL proxies (risk_score).",
  },
  {
    term: "MEV (Maximal Extractable Value)",
    category: "Attack",
    definition:
      "The maximum profit a block producer (or searcher) can extract by reordering, inserting, or censoring transactions within a block. Includes front-running, back-running, and sandwich attacks.",
    context:
      "The agentic attacker strategies often resemble MEV extraction — e.g. sandwiching a victim swap with two trades to capture slippage profit.",
  },
  {
    term: "Sandwich Attack",
    category: "Attack",
    definition:
      "An MEV strategy where an attacker places a buy order before a victim's swap (front-run) and a sell order after (back-run), profiting from the price impact the victim's trade creates.",
    context:
      "The LLM attacker may propose sandwich strategies when iterating on exploit plans.",
  },
  {
    term: "Reentrancy",
    category: "Attack",
    definition:
      "A vulnerability where a malicious contract recursively calls back into the victim contract before the first invocation completes, draining funds by repeating withdrawals.",
    context:
      "Classic DeFi exploit vector (e.g. The DAO hack). The VulnerableLendingPool contract in the test suite demonstrates this pattern.",
  },
  {
    term: "Smart Contract",
    category: "Infrastructure",
    definition:
      "Self-executing code stored on a blockchain that automatically enforces the terms of an agreement when predefined conditions are met. Immutable once deployed.",
    context:
      "All DeFi protocols — AMMs, lending pools, oracles — are implemented as interacting smart contracts.",
  },
  {
    term: "DEX (Decentralised Exchange)",
    category: "DEX",
    definition:
      "A peer-to-contract exchange where trades execute against liquidity pools rather than a centralised order book. Users retain custody of their funds throughout.",
    context:
      "Uniswap, SushiSwap, and Curve are DEX protocols present in the topology graph.",
  },
  {
    term: "GNN (Graph Neural Network)",
    category: "ML",
    definition:
      "A neural network that operates on graph-structured data, learning node embeddings by aggregating information from a node's neighbourhood. Used for risk propagation in interconnected systems.",
    context:
      "The platform trains GCN and GAT models on the DeFi protocol topology to produce gnn_risk_score for each protocol.",
  },
  {
    term: "GAT (Graph Attention Network)",
    category: "ML",
    definition:
      "A GNN variant that uses learnable attention coefficients to weight neighbour contributions, allowing the model to focus on the most informative edges.",
    context:
      "contagion_gat.pt is the trained GAT checkpoint used for risk scoring.",
  },
  {
    term: "Contagion",
    category: "Risk",
    definition:
      "The propagation of financial distress from one protocol to another through shared liquidity, collateral dependencies, or oracle reliance.",
    context:
      "Edge weights and contagion_potential in the topology capture inter-protocol contagion channels.",
  },
  {
    term: "Systemic Risk",
    category: "Risk",
    definition:
      "The risk that the failure of a single entity or protocol triggers a cascade of failures across the broader financial system.",
    context:
      "The simulation measures systemic risk by tracking total_breaches (positions breached across all protocols) and time_to_drain.",
  },
  {
    term: "Agentic AI",
    category: "ML",
    definition:
      "An LLM-based autonomous agent that perceives an environment, reasons about strategy, takes actions, and iteratively refines its approach without human intervention.",
    context:
      "When enable_llm_attacker is true, the simulator runs an agentic loop: Observe pool state → Plan exploit → Execute → Evaluate → Iterate.",
  },
  {
    term: "Protocol Topology",
    category: "Infrastructure",
    definition:
      "The directed graph of DeFi protocols (nodes) and their financial interdependencies (edges) — e.g. shared liquidity, collateral usage, governance token exposure.",
    context:
      "Visualised on the Implementation and Network pages. Fetched from the /topology endpoint.",
  },
  {
    term: "Gas",
    category: "Infrastructure",
    definition:
      "The unit of computational work on Ethereum. Each operation costs gas, priced in gwei. Total gas cost constrains attack profitability.",
    context:
      "total_gas in simulation results estimates the gas required for the full exploit sequence.",
  },
  {
    term: "Time to Drain",
    category: "Metrics",
    definition:
      "The number of simulated blocks (or seconds) required for the attacker to fully drain the pool's exploitable value under the given parameters.",
    context:
      "Reported as time_to_drain in simulation output. Lower values indicate higher protocol fragility.",
  },
  {
    term: "Lending Pool",
    category: "Lending",
    definition:
      "A smart contract that accepts deposits and issues loans against collateral, with interest rates determined algorithmically based on utilisation ratio.",
    context:
      "The backend VulnerableLendingPool.sol is the Solidity target for flash-loan exploit simulations.",
  },
  {
    term: "Yield Farming",
    category: "DeFi",
    definition:
      "The practice of moving capital between DeFi protocols to maximise returns from trading fees, governance token rewards, and interest rates.",
    context:
      "Yield-farming strategies create complex inter-protocol dependencies visible in the topology graph.",
  },
  {
    term: "Governance Token",
    category: "DeFi",
    definition:
      "A token that grants holders voting rights over protocol parameters such as interest rate models, collateral factors, and treasury allocation.",
    context:
      "Governance tokens link protocols — a whale vote on one protocol can alter risk parameters affecting others.",
  },
  {
    term: "TVL Ratio",
    category: "Metrics",
    definition:
      "The ratio of a protocol's total value locked to its market capitalisation. A high ratio suggests the protocol secures significant capital relative to its token value.",
    context:
      "Used as a feature in the GNN's 14-dimensional node feature vector.",
  },
  {
    term: "JIT (Just-In-Time Liquidity)",
    category: "DEX",
    definition:
      "A strategy where a liquidity provider adds concentrated liquidity to a narrow tick range immediately before a large swap, earns trading fees, and withdraws right after — capturing fees with minimal impermanent loss exposure.",
    context:
      "The JITLiquidityProvider agent injects JIT liquidity around large swaps during Layer 1 replay. jit_events and jit_fees_total appear in simulation results.",
  },
  {
    term: "MEV-Share",
    category: "Infrastructure",
    definition:
      "A protocol (pioneered by Flashbots) that redistributes a portion of Maximal Extractable Value back to the originating user by allowing searchers to bid for inclusion of backrun-only bundles instead of full sandwich attacks.",
    context:
      "The MEVActor agent optionally participates in MEV-Share rebate bidding. mev_share_rebates in simulation results tracks total ETH rebated to users.",
  },
  {
    term: "Circuit Breaker",
    category: "Lending",
    definition:
      "An on-chain safety mechanism that freezes lending pool operations when utilization exceeds a critical threshold (e.g. 95%), preventing further borrows and flash loans during periods of extreme stress.",
    context:
      "VulnerableLendingPool.sol tracks _blockStartLiquidity per block. circuit_breaker_triggered and circuit_breaker_step appear in simulation output.",
  },
  {
    term: "Soulbound Token (SBT)",
    category: "Infrastructure",
    definition:
      "A non-transferable NFT (ERC-721) that represents an identity-bound credential — once minted to an address it cannot be sold or moved, only revoked by the issuer.",
    context:
      "ZKSoulboundToken.sol mints SBTs only upon valid Groth16 ZK proof of credit tier, creating privacy-preserving on-chain credentials.",
  },
  {
    term: "Governance Attack",
    category: "Attack",
    definition:
      "An exploit where an attacker temporarily acquires majority voting power (often via flash loan) to pass a malicious governance proposal in a single transaction — e.g. zeroing collateral factors to force mass liquidations.",
    context:
      "The simulation models two vectors: flash-loan vote hijacking (51% borrow) and short-window surprise (10s voting period). governance_attack_results appears in output.",
  },
  {
    term: "Sequencer Downtime",
    category: "Infrastructure",
    definition:
      "A period when an L2 rollup's sequencer goes offline, halting transaction ordering. Queued transactions and stale oracle prices accumulate, causing cascade liquidations when the sequencer resumes.",
    context:
      "The simulation projects queued transactions, cascade liquidations, and amplified bad debt during modeled sequencer outages. sequencer_downtime_events appears in output.",
  },
  {
    term: "Black-Scholes Model",
    category: "DeFi",
    definition:
      "A mathematical model for pricing European-style options: C = S·Φ(d₁) − K·e^(−rT)·Φ(d₂), where S is spot price, K is strike, r is risk-free rate, T is time to expiry, and Φ is the standard normal CDF.",
    context:
      "OptionsVault.sol implements on-chain Black-Scholes pricing with Abramowitz & Stegun CDF approximation for European call and put options.",
  },
  {
    term: "Funding Rate",
    category: "DeFi",
    definition:
      "A periodic payment between long and short holders of a perpetual futures contract, designed to anchor the perpetual price to the spot (index) price. Positive rates mean longs pay shorts; negative rates mean shorts pay longs.",
    context:
      "PerpetualFutures.sol computes hourly funding: r = clamp((markPrice − indexPrice) / indexPrice, −0.1%, +0.1%).",
  },
  {
    term: "Perpetual Futures",
    category: "DeFi",
    definition:
      "A derivative contract with no expiry date that tracks an underlying asset's price. Traders use leverage (e.g. up to 20×) and positions are kept in check via periodic funding rate payments.",
    context:
      "PerpetualFutures.sol simulates on-chain perpetual futures with leverage up to 20×, liquidation at 5% maintenance margin, and hourly funding rate settlement.",
  },
  {
    term: "Bad Debt",
    category: "Lending",
    definition:
      "Uncollateralised residual debt left after a liquidation fails to fully recover the borrowed amount — typically because collateral value dropped too fast or the liquidation bonus was insufficient.",
    context:
      "The simulation tracks bad_debt_total and bad_debt_events. Bad debt represents socialized losses absorbed by the lending pool's depositors.",
  },
  {
    term: "Health Factor",
    category: "Lending",
    definition:
      "A ratio measuring how close a borrowing position is to liquidation. HF = (collateral × 100) / (debt × collateralFactor). HF < 1.0 means the position is underwater and eligible for liquidation.",
    context:
      "Normalized health factor is computed per breach in Layer 2 crash tests and drives liquidation decisions.",
  },
  {
    term: "Contagion Cascade",
    category: "Risk",
    definition:
      "A chain reaction where financial distress at one protocol amplifies slippage and triggers liquidations at interconnected protocols through shared collateral, oracle dependencies, or lending relationships.",
    context:
      "When network_map.json is present, the wind tunnel amplifies slippage by the maximum inter-protocol contagion weight. contagion_cascades counts these events.",
  },
  {
    term: "Focal Loss",
    category: "ML",
    definition:
      "A loss function FL(pₜ) = −αₜ·(1−pₜ)^γ·log(pₜ) designed for extreme class imbalance. The (1−pₜ)^γ modulating factor down-weights easy examples, focusing training on hard-to-classify samples.",
    context:
      "The ContagionGAT model uses focal loss with α=0.75 and γ=2.0 to handle the severe imbalance between crash and non-crash protocol labels.",
  },
];

const CATEGORIES = [...new Set(TERMS.map((t) => t.category))].sort();

export default function Terminology() {
  const [search, setSearch] = useState("");
  const [catFilter, setCatFilter] = useState("All");
  const [expanded, setExpanded] = useState(null);

  const filtered = useMemo(() => {
    let list = TERMS;
    if (catFilter !== "All") list = list.filter((t) => t.category === catFilter);
    if (search) {
      const q = search.toLowerCase();
      list = list.filter(
        (t) =>
          t.term.toLowerCase().includes(q) ||
          t.definition.toLowerCase().includes(q)
      );
    }
    return list;
  }, [search, catFilter]);

  return (
    <div className="min-h-screen w-full bg-void-void text-text-primary px-6 py-24 font-[family-name:var(--font-sans)] selection:bg-stability-green/30 selection:text-stability-green">
      {/* Background Gradients */}
      <div className="fixed inset-0 z-0 pointer-events-none">
        <div className="absolute top-[-10%] left-[-10%] w-[40%] h-[40%] bg-neon-purple/10 rounded-full blur-[100px] animate-pulse" />
        <div
          className="absolute bottom-[-10%] right-[-10%] w-[40%] h-[40%] bg-stability-green/10 rounded-full blur-[100px] animate-pulse"
          style={{ animationDelay: "2s" }}
        />
      </div>

      <div className="relative z-10 max-w-4xl mx-auto space-y-8">
        {/* Header */}
        <motion.div
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          className="text-center space-y-4"
        >
          <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-white/5 border border-white/10 mb-4">
            <BookOpen className="w-3 h-3 text-neon-purple" />
            <span className="text-xs font-medium text-neon-purple tracking-wider font-[family-name:var(--font-mono)]">
              GLOSSARY
            </span>
          </div>
          <h1 className="text-4xl md:text-5xl font-bold bg-clip-text text-transparent bg-gradient-to-r from-white via-white to-white/60">
            DeFi Terminology
          </h1>
          <p className="text-text-secondary text-lg max-w-2xl mx-auto">
            {TERMS.length} terms covering AMMs, flash loans, GNN risk models,
            agentic attacks, and the protocol topology.
          </p>
        </motion.div>

        {/* Search & Filter */}
        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          transition={{ delay: 0.1 }}
          className="flex flex-col sm:flex-row gap-3"
        >
          <div className="relative flex-1">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-text-muted" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search terms…"
              className="w-full rounded-xl border border-white/10 bg-white/[0.03] pl-10 pr-4 py-2.5 text-sm text-text-primary placeholder:text-text-muted focus:border-neon-purple/40 focus:outline-none focus:ring-1 focus:ring-neon-purple/20 transition-colors"
            />
          </div>
          <div className="flex flex-wrap gap-2">
            {["All", ...CATEGORIES].map((c) => (
              <button
                key={c}
                onClick={() => setCatFilter(c)}
                className={cn(
                  "px-3 py-1.5 rounded-lg border text-xs font-[family-name:var(--font-mono)] transition-colors",
                  catFilter === c
                    ? "bg-neon-purple/20 border-neon-purple/30 text-neon-purple"
                    : "bg-white/[0.03] border-white/10 text-text-muted hover:text-white"
                )}
              >
                {c}
              </button>
            ))}
          </div>
        </motion.div>

        {/* Terms List */}
        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          transition={{ delay: 0.15 }}
          className="space-y-2"
        >
          {filtered.length === 0 && (
            <p className="text-center text-sm text-text-muted py-12">
              No terms match your search.
            </p>
          )}
          {filtered.map((t) => {
            const isOpen = expanded === t.term;
            return (
              <GlassPanel key={t.term} className="p-0 overflow-hidden">
                <button
                  onClick={() => setExpanded(isOpen ? null : t.term)}
                  className="w-full flex items-center justify-between px-5 py-3.5 text-left hover:bg-white/[0.02] transition-colors"
                >
                  <div className="flex items-center gap-3 min-w-0">
                    <span className="text-sm font-bold text-white truncate">
                      {t.term}
                    </span>
                    <span className="hidden sm:inline-block px-2 py-0.5 rounded-full bg-white/5 border border-white/10 text-[10px] font-[family-name:var(--font-mono)] text-text-muted shrink-0">
                      {t.category}
                    </span>
                  </div>
                  {isOpen ? (
                    <ChevronUp className="h-4 w-4 text-text-muted shrink-0" />
                  ) : (
                    <ChevronDown className="h-4 w-4 text-text-muted shrink-0" />
                  )}
                </button>
                <AnimatePresence>
                  {isOpen && (
                    <motion.div
                      initial={{ height: 0, opacity: 0 }}
                      animate={{ height: "auto", opacity: 1 }}
                      exit={{ height: 0, opacity: 0 }}
                      transition={{ duration: 0.2 }}
                      className="overflow-hidden"
                    >
                      <div className="px-5 pb-4 space-y-3 border-t border-border/50">
                        <p className="text-sm text-text-secondary leading-relaxed pt-3">
                          {t.definition}
                        </p>
                        {t.context && (
                          <div className="p-3 rounded-lg bg-neon-purple/5 border border-neon-purple/10">
                            <p className="text-xs text-neon-purple/80">
                              <strong className="text-neon-purple">
                                In this platform:
                              </strong>{" "}
                              {t.context}
                            </p>
                          </div>
                        )}
                      </div>
                    </motion.div>
                  )}
                </AnimatePresence>
              </GlassPanel>
            );
          })}
        </motion.div>
      </div>
    </div>
  );
}
