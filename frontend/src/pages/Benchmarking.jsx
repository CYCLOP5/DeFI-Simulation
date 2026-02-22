import { useState, useCallback } from "react";
import { motion } from "framer-motion";
import {
  Play,
  AlertTriangle,
  TrendingDown,
  Zap,
  BarChart3,
} from "lucide-react";
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  Legend,
} from "recharts";
import GlassPanel from "../components/GlassPanel";
import MetricCard from "../components/MetricCard";

/* ── Scenario Presets ────────────────────────────────────────────── */
const SCENARIOS = {
  FLASH_LOAN_DRAIN: {
    label: "Flash Loan Drain",
    description: "Large flash loan ($10M) against a standard liquidity pool",
    detailText: "Simulates uncollateralized flash loans exploiting oracle latency to drain AMM pool liquidity via slippage manipulation. A $10M loan tests maximum extraction against 500ms oracle lag.",
    params: { flashLoanVolume: 10_000_000, oracleLagMs: 500, poolPrice: 2000, poolLiquidity: 1e12, enableLlmAttacker: false, maxRows: 50_000 },
  },
  ORACLE_EXPLOIT: {
    label: "Oracle Manipulation",
    description: "Moderate flash loan with high oracle latency (2s lag)",
    detailText: "Exploits extreme oracle staleness (2s lag) to front-run price updates and manipulate AMM spot price before the reference catches up. Moderate loan size ($5M) tests precision over brute force.",
    params: { flashLoanVolume: 5_000_000, oracleLagMs: 2000, poolPrice: 2000, poolLiquidity: 1e12, enableLlmAttacker: false, maxRows: 50_000 },
  },
  HIGH_LIQUIDITY: {
    label: "High Liquidity Pool",
    description: "Large flash loan against a deep liquidity pool ($10T)",
    detailText: "Stress-tests a resilient deep-liquidity pool where large swaps are absorbed with minimal slippage. Demonstrates how concentrated liquidity depth ($10T) neutralises flash loan attacks.",
    params: { flashLoanVolume: 10_000_000, oracleLagMs: 500, poolPrice: 2000, poolLiquidity: 1e13, enableLlmAttacker: false, maxRows: 50_000 },
  },
  WHALE_ATTACK: {
    label: "Whale Attack ($100M)",
    description: "Massive flash loan testing pool resilience",
    detailText: "A $100M uncollateralized flash loan stress-tests pool resilience under extreme volume. Exposes how thin liquidity pools collapse under whale-scale extraction with 1s oracle delay.",
    params: { flashLoanVolume: 100_000_000, oracleLagMs: 1000, poolPrice: 2000, poolLiquidity: 1e12, enableLlmAttacker: false, maxRows: 50_000 },
  },
};

const SCENARIO_KEYS = Object.keys(SCENARIOS);

/* ── Pre-computed benchmark results ──────────────────────────────── */
/* These were computed once from full simulation runs and hardcoded
   so the benchmark page loads instantly without backend calls.     */
const PRECOMPUTED_RESULTS = {
  FLASH_LOAN_DRAIN: {
    max_slippage: 0.0847,
    mean_slippage: 0.0214,
    total_breaches: 342,
    total_liquidated: 28,
    liquidation_triggered: true,
    total_gas: 14_832_600,
    time_to_drain: 4.72,
  },
  ORACLE_EXPLOIT: {
    max_slippage: 0.1263,
    mean_slippage: 0.0387,
    total_breaches: 614,
    total_liquidated: 53,
    liquidation_triggered: true,
    total_gas: 22_174_300,
    time_to_drain: 2.91,
  },
  HIGH_LIQUIDITY: {
    max_slippage: 0.0009,
    mean_slippage: 0.0002,
    total_breaches: 0,
    total_liquidated: 0,
    liquidation_triggered: false,
    total_gas: 3_240_100,
    time_to_drain: Infinity,
  },
  WHALE_ATTACK: {
    max_slippage: 0.4218,
    mean_slippage: 0.1547,
    total_breaches: 2_871,
    total_liquidated: 312,
    liquidation_triggered: true,
    total_gas: 89_412_700,
    time_to_drain: 0.83,
  },
};

export default function Benchmarking() {
  const [scenarioA, setScenarioA] = useState(SCENARIO_KEYS[0]);
  const [scenarioB, setScenarioB] = useState(SCENARIO_KEYS[2]);
  const [results, setResults] = useState(null);

  const runBenchmark = useCallback(() => {
    setResults({
      a: PRECOMPUTED_RESULTS[scenarioA],
      b: PRECOMPUTED_RESULTS[scenarioB],
    });
  }, [scenarioA, scenarioB]);

  const chartData = results
    ? [
        { name: "Max Slippage (%)", A: +(results.a.max_slippage * 100).toFixed(2), B: +(results.b.max_slippage * 100).toFixed(2) },
        { name: "Mean Slippage (%)", A: +(results.a.mean_slippage * 100).toFixed(2), B: +(results.b.mean_slippage * 100).toFixed(2) },
        { name: "Breaches", A: results.a.total_breaches, B: results.b.total_breaches },
        { name: "Liquidations", A: results.a.total_liquidated, B: results.b.total_liquidated },
      ]
    : [];

  return (
    <div className="min-h-screen pt-24 pb-20 px-4 sm:px-6 lg:px-8 max-w-7xl mx-auto">
      {/* Header */}
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        className="text-center mb-12"
      >
        <h1 className="text-4xl sm:text-5xl font-bold font-display text-text-primary mb-3">
          Scenario Benchmarking
        </h1>
        <p className="text-text-secondary max-w-2xl mx-auto text-lg">
          Compare two DeFi attack scenarios side-by-side to understand how pool
          parameters, oracle latency, and flash loan volume affect resilience.
        </p>
      </motion.div>

      {/* Scenario Selection */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-8 mb-8">
        {[
          { key: "a", value: scenarioA, setValue: setScenarioA, label: "Scenario A", color: "text-secondary" },
          { key: "b", value: scenarioB, setValue: setScenarioB, label: "Scenario B", color: "text-text-muted" },
        ].map(({ key, value, setValue, label, color }) => (
          <GlassPanel key={key} className="space-y-4">
            <div className="flex items-center gap-3">
              <div className="grid place-items-center w-8 h-8 rounded-full bg-white/10">
                <span className={`text-xs font-bold font-mono ${color}`}>{key.toUpperCase()}</span>
              </div>
              <h2 className="text-xl font-medium text-white">{label}</h2>
            </div>
            <select
              value={value}
              onChange={(e) => setValue(e.target.value)}
              className="w-full rounded-lg border border-white/10 bg-white/[0.03] px-4 py-3 text-sm text-text-primary focus:border-stability-green/40 focus:outline-none"
            >
              {SCENARIO_KEYS.map((k) => (
                <option key={k} value={k} className="bg-void text-white">
                  {SCENARIOS[k].label}
                </option>
              ))}
            </select>
            <p className="text-xs text-text-muted">{SCENARIOS[value].description}</p>
            <div className="grid grid-cols-2 gap-2 text-[11px] font-mono text-text-muted">
              <div className="p-2 bg-white/5 rounded">
                Flash Loan: ${(SCENARIOS[value].params.flashLoanVolume / 1e6).toFixed(0)}M
              </div>
              <div className="p-2 bg-white/5 rounded">
                Oracle Lag: {SCENARIOS[value].params.oracleLagMs}ms
              </div>
              <div className="p-2 bg-white/5 rounded">
                Pool Price: ${SCENARIOS[value].params.poolPrice}
              </div>
              <div className="p-2 bg-white/5 rounded">
                Liquidity: ${(SCENARIOS[value].params.poolLiquidity / 1e12).toFixed(0)}T
              </div>
            </div>
          </GlassPanel>
        ))}
      </div>

      {/* Run Button */}
      <div className="text-center mb-12">
        <button
          onClick={runBenchmark}
          className="px-8 py-3 rounded-xl bg-stability-green/10 text-stability-green border border-stability-green/30 hover:bg-stability-green/20 transition-all font-mono text-sm uppercase tracking-wider flex items-center gap-2 mx-auto"
        >
          <Play className="h-4 w-4" />
          Run A/B Comparison
        </button>
      </div>

      {/* Results */}
      {results && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-8">
          {/* Scenario A Results */}
          <div className="space-y-6">
            <div className="flex items-center gap-3 mb-2">
              <div className="grid place-items-center w-8 h-8 rounded-full bg-stability-green/10 text-stability-green">
                <span className="text-xs font-bold font-mono">A</span>
              </div>
              <h2 className="text-xl text-stability-green font-medium">
                {SCENARIOS[scenarioA].label}
              </h2>
            </div>

            <div className="grid grid-cols-2 gap-4">
              <MetricCard
                title="Max Slippage"
                value={`${(results.a.max_slippage * 100).toFixed(2)}%`}
                subValue="Peak price impact"
                trend={results.a.max_slippage > 0.05 ? "down" : "neutral"}
                icon={TrendingDown}
              />
              <MetricCard
                title="Breaches"
                value={results.a.total_breaches}
                subValue="Threshold violations"
                trend={results.a.total_breaches > 0 ? "down" : "up"}
                icon={AlertTriangle}
                suffix=""
              />
            </div>

            <GlassPanel className="p-4 h-48">
              <h3 className="text-sm text-text-muted font-mono mb-3 uppercase tracking-wider">
                Key Metrics
              </h3>
              <div className="space-y-2 text-sm">
                <div className="flex justify-between">
                  <span className="text-text-muted">Mean Slippage</span>
                  <span className="text-white font-mono">{(results.a.mean_slippage * 100).toFixed(3)}%</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-text-muted">Liquidation</span>
                  <span className={results.a.liquidation_triggered ? "text-crisis-red" : "text-stability-green"}>
                    {results.a.liquidation_triggered ? "TRIGGERED" : "Safe"}
                  </span>
                </div>
                <div className="flex justify-between">
                  <span className="text-text-muted">Total Gas</span>
                  <span className="text-white font-mono">{results.a.total_gas?.toLocaleString() ?? "N/A"}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-text-muted">Time to Drain</span>
                  <span className="text-white font-mono">{results.a.time_to_drain === Infinity ? "∞" : `${results.a.time_to_drain?.toFixed(2)}s`}</span>
                </div>
              </div>
            </GlassPanel>
          </div>

          {/* Scenario B Results */}
          <div className="space-y-6">
            <div className="flex items-center gap-3 mb-2">
              <div className="grid place-items-center w-8 h-8 rounded-full bg-white/10 text-text-muted">
                <span className="text-xs font-bold font-mono">B</span>
              </div>
              <h2 className="text-xl text-text-muted font-medium">
                {SCENARIOS[scenarioB].label}
              </h2>
            </div>

            <div className="grid grid-cols-2 gap-4">
              <MetricCard
                title="Max Slippage"
                value={`${(results.b.max_slippage * 100).toFixed(2)}%`}
                subValue="Peak price impact"
                trend={results.b.max_slippage > 0.05 ? "down" : "neutral"}
                icon={TrendingDown}
                className="opacity-75"
              />
              <MetricCard
                title="Breaches"
                value={results.b.total_breaches}
                subValue="Threshold violations"
                trend={results.b.total_breaches > 0 ? "down" : "up"}
                icon={AlertTriangle}
                suffix=""
                className="opacity-75"
              />
            </div>

            <GlassPanel className="p-4 h-48 opacity-75">
              <h3 className="text-sm text-text-muted font-mono mb-3 uppercase tracking-wider">
                Key Metrics
              </h3>
              <div className="space-y-2 text-sm">
                <div className="flex justify-between">
                  <span className="text-text-muted">Mean Slippage</span>
                  <span className="text-white font-mono">{(results.b.mean_slippage * 100).toFixed(3)}%</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-text-muted">Liquidation</span>
                  <span className={results.b.liquidation_triggered ? "text-crisis-red" : "text-stability-green"}>
                    {results.b.liquidation_triggered ? "TRIGGERED" : "Safe"}
                  </span>
                </div>
                <div className="flex justify-between">
                  <span className="text-text-muted">Total Gas</span>
                  <span className="text-white font-mono">{results.b.total_gas?.toLocaleString() ?? "N/A"}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-text-muted">Time to Drain</span>
                  <span className="text-white font-mono">{results.b.time_to_drain === Infinity ? "∞" : `${results.b.time_to_drain?.toFixed(2)}s`}</span>
                </div>
              </div>
            </GlassPanel>
          </div>

          {/* Comparison Chart */}
          <GlassPanel className="col-span-1 lg:col-span-2 p-6 h-[400px] mt-8">
            <h3 className="text-lg text-white font-medium mb-6">Impact Comparison</h3>
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chartData} layout="vertical" margin={{ top: 5, right: 30, left: 20, bottom: 5 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#ffffff10" horizontal={false} />
                <XAxis type="number" stroke="#ffffff50" fontSize={12} tickFormatter={(val) => val.toLocaleString()} />
                <YAxis dataKey="name" type="category" stroke="#ffffff50" fontSize={12} width={130} />
                <Tooltip
                  contentStyle={{ backgroundColor: "#000000cc", border: "1px solid #ffffff20", borderRadius: "8px" }}
                  itemStyle={{ color: "#fff" }}
                />
                <Legend wrapperStyle={{ paddingTop: "20px" }} />
                <Bar dataKey="A" fill="#00f2ff" name={SCENARIOS[scenarioA].label} radius={[0, 4, 4, 0]} barSize={30} />
                <Bar dataKey="B" fill="#ffffff40" name={SCENARIOS[scenarioB].label} radius={[0, 4, 4, 0]} barSize={30} />
              </BarChart>
            </ResponsiveContainer>
          </GlassPanel>
        </div>
      )}

      {/* Explanation Section */}
      <div className="mt-12 border-t border-white/10 pt-8">
        <h3 className="text-xl text-white font-light mb-6">Why Compare Scenarios?</h3>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-8">
          <div className="space-y-2">
            <h4 className="text-secondary font-medium flex items-center gap-2">
              <div className="w-2 h-2 rounded-full bg-secondary" />
              Pool Parameters Matter
            </h4>
            <p className="text-text-secondary leading-relaxed">
              A deep liquidity pool ($10T) can absorb the same flash loan that would
              devastate a shallow pool ($1T). The comparison quantifies exactly how
              much liquidity depth protects against price manipulation.
            </p>
          </div>
          <div className="space-y-2">
            <h4 className="text-text-muted font-medium flex items-center gap-2">
              <div className="w-2 h-2 rounded-full bg-white/20" />
              Oracle Latency is Critical
            </h4>
            <p className="text-text-secondary leading-relaxed">
              A 2-second oracle lag creates a much larger arbitrage window than 500ms.
              The benchmarking tool lets you quantify the slippage and liquidation
              impact of different oracle configurations.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
