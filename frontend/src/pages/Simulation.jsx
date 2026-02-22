import { useState, useEffect, useCallback, useRef, useMemo } from "react";
import { motion, AnimatePresence } from "framer-motion";
import {
  Play,
  Settings,
  Loader2,
  AlertTriangle,
  Zap,
  Info,
  X,
  History,
  Bot,
  Cpu,
} from "lucide-react";
import { runSimulation, fetchTopology } from "../services/api";
import { preloadTopology } from "../services/topologyCache";
import GlassPanel from "../components/GlassPanel";
import MetricCard from "../components/MetricCard";
import NetworkGraph3D from "../components/NetworkGraph3D";
import { cn } from "../lib/utils";
import {
  AreaChart,
  Area,
  Tooltip,
  ResponsiveContainer
} from "recharts";

/* ── Components ── */

function TabBtn({ active, onClick, icon: Icon, label }) {
  return (
    <button
      onClick={onClick}
      className={cn(
        "flex items-center gap-2 px-3 py-2 rounded-lg text-[10px] font-[family-name:var(--font-mono)] uppercase tracking-wider transition-all border",
        active
          ? "bg-stability-green/10 border-stability-green/40 text-stability-green shadow-[0_0_15px_rgba(0,255,157,0.1)]"
          : "bg-white/5 border-transparent text-text-muted hover:bg-white/10 hover:text-text-primary"
      )}
    >
      <Icon className={cn("w-3.5 h-3.5", active ? "text-stability-green" : "text-text-muted")} />
      {label}
    </button>
  );
}

function Slider({ label, value, onChange, min, max, step = 0.01, suffix = "", description, formatValue }) {
  const [inputValue, setInputValue] = useState(value);

  useEffect(() => {
    setInputValue(value);
  }, [value]);

  const handleInputChange = (e) => {
    const val = e.target.value;
    setInputValue(val); // Allow free typing

    const parsed = parseFloat(val);
    if (!isNaN(parsed)) {
      const clamped = Math.min(Math.max(parsed, min), max);
      onChange(clamped);
    }
  };

  const handleBlur = () => {
    const parsed = parseFloat(inputValue);
    if (parsed > max) {
      setInputValue(max);
      onChange(max);
    } else if (parsed < min) {
      setInputValue(min);
      onChange(min);
    } else if (isNaN(parsed)) {
      setInputValue(value);
    }
  };

  const handleKeyDown = (e) => {
    if (e.key === "Enter") {
      handleBlur();
      e.currentTarget.blur();
    }
  };

  return (
    <div className="space-y-1.5">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-1.5 group relative">
          <span className="text-[11px] text-text-secondary uppercase tracking-wider font-[family-name:var(--font-mono)]">
            {label}
          </span>
          {description && (
            <>
              <Info className="w-3 h-3 text-text-muted cursor-help opacity-60 hover:opacity-100 transition-opacity" />
              <div className="absolute left-0 bottom-full mb-2 w-48 p-2 glass-bright rounded-lg text-xs text-text-secondary shadow-xl hidden group-hover:block z-50 pointer-events-none">
                {description}
              </div>
            </>
          )}
        </div>
        <div className="flex items-center gap-1 bg-white/[0.04] border border-white/10 rounded px-1.5 py-0.5 focus-within:border-stability-green/50 transition-colors">
          <input
            type="text"
            value={inputValue}
            onChange={handleInputChange}
            onBlur={handleBlur}
            onKeyDown={handleKeyDown}
            className="w-16 bg-transparent text-xs text-white font-[family-name:var(--font-mono)] font-bold text-right outline-none"
          />
          <span className="text-[10px] text-text-muted font-bold">{suffix}</span>
        </div>
      </div>

      <input
        type="range"
        min={min}
        max={max}
        step={step}
        value={value}
        onChange={(e) => onChange(parseFloat(e.target.value))}
        className="w-full h-1.5 rounded-full appearance-none cursor-pointer
          bg-gradient-to-r from-stability-green/30 to-crisis-red/30
          [&::-webkit-slider-thumb]:appearance-none [&::-webkit-slider-thumb]:h-4
          [&::-webkit-slider-thumb]:w-4 [&::-webkit-slider-thumb]:rounded-full
          [&::-webkit-slider-thumb]:bg-white [&::-webkit-slider-thumb]:shadow-md
          [&::-webkit-slider-thumb]:border-2 [&::-webkit-slider-thumb]:border-stability-green"
      />
    </div>
  );
}

function Toggle({ label, checked, onChange, description }) {
  return (
    <div className="flex items-center justify-between py-1">
      <div className="flex items-center gap-1.5 group relative">
        <span className="text-[11px] text-text-secondary uppercase tracking-wider font-[family-name:var(--font-mono)]">
          {label}
        </span>
        {description && (
          <>
            <Info className="w-3 h-3 text-text-muted cursor-help opacity-60 hover:opacity-100 transition-opacity" />
            <div className="absolute left-0 bottom-full mb-2 w-48 p-2 glass-bright rounded-lg text-xs text-text-secondary shadow-xl hidden group-hover:block z-50 pointer-events-none">
              {description}
            </div>
          </>
        )}
      </div>
      <button
        onClick={() => onChange(!checked)}
        className={cn(
          "w-8 h-4.5 rounded-full p-0.5 transition-colors duration-200 ease-in-out",
          checked ? "bg-stability-green" : "bg-white/10"
        )}
      >
        <div className={cn(
          "w-3.5 h-3.5 bg-white rounded-full shadow-sm transition-transform duration-200 ease-in-out",
          checked ? "translate-x-3.5" : "translate-x-0"
        )} />
      </button>
    </div>
  );
}

/* ── Constants ── */

const SCENARIOS = {
  FLASH_FLOOD: {
    label: "Flash Flood Exploit",
    description: "High volume flash loan attack targeting oracle latency",
    params: { flashLoanVolume: 50_000_000, oracleLagMs: 800 },
  },
  AGENTIC_WHALE: {
    label: "AI Whale Maneuver",
    description: "LLM-guided adversarial agent testing protocol resilience",
    params: { flashLoanVolume: 10_000_000, enableLlmAttacker: true, llmRounds: 15 },
  },
  LIQUIDITY_DRAIN: {
    label: "Extreme Liquidity Drain",
    description: "Scaling attack to drain AMM pool depth",
    params: { flashLoanVolume: 100_000_000, poolLiquidity: 1e11 },
  }
};

/* ── Main Component ── */

export default function Simulation() {
  // ── State ──
  const [tab, setTab] = useState("attack"); // 'attack', 'agent', 'pool'
  const [topology, setTopology] = useState(null);
  const [loading, setLoading] = useState(true);
  const [simulating, setSimulating] = useState(false);
  const [results, setResults] = useState(null);
  const [prevResults, setPrevResults] = useState(null);
  const [selectedNode, setSelectedNode] = useState(null);
  const [error, setError] = useState(null);
  const containerRef = useRef(null);
  const graphRef = useRef(null);
  const [dims, setDims] = useState({ w: 800, h: 600 });

  // Simulation Params (HEAD branch + API compatible)
  const [flashLoanVolume, setFlashLoanVolume] = useState(1_000_000);
  const [oracleLagMs, setOracleLagMs] = useState(500);
  const [enableLlmAttacker, setEnableLlmAttacker] = useState(false);
  const [llmRounds, setLlmRounds] = useState(5);
  const [poolPrice, setPoolPrice] = useState(2000);
  const [poolLiquidity, setPoolLiquidity] = useState(1e12);
  const [maxRows, setMaxRows] = useState(10000);
  const [selectedScenario, setSelectedScenario] = useState("");

  // Contagion visual state
  const [contagionActive, setContagionActive] = useState(false);
  const [contagionSet, setContagionSet] = useState(new Set());
  const [contagionLinks, setContagionLinks] = useState(new Set());
  const contagionTimerRef = useRef(null);

  // ── Logic ──
  const applyScenario = (key) => {
    setSelectedScenario(key);
    const s = SCENARIOS[key];
    if (!s) return;
    if (s.params.flashLoanVolume !== undefined) setFlashLoanVolume(s.params.flashLoanVolume);
    if (s.params.oracleLagMs !== undefined) setOracleLagMs(s.params.oracleLagMs);
    if (s.params.enableLlmAttacker !== undefined) setEnableLlmAttacker(s.params.enableLlmAttacker);
    if (s.params.llmRounds !== undefined) setLlmRounds(s.params.llmRounds);
    if (s.params.poolPrice !== undefined) setPoolPrice(s.params.poolPrice);
    if (s.params.poolLiquidity !== undefined) setPoolLiquidity(s.params.poolLiquidity);
  };

  useEffect(() => {
    preloadTopology()
      .then(setTopology)
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    if (!containerRef.current) return;
    const ro = new ResizeObserver((entries) => {
      const { width, height } = entries[0].contentRect;
      setDims({ w: Math.round(width), h: Math.round(height) });
    });
    ro.observe(containerRef.current);
    return () => ro.disconnect();
  }, []);

  const startContagion = useCallback(() => {
    if (!topology || !results) return;
    if (contagionTimerRef.current) clearInterval(contagionTimerRef.current);

    const nodeArr = topology.nodes || [];
    const links = topology.edges || topology.links || [];
    const trigger = nodeArr.find(n => n.risk_score > 0.5)?.id || nodeArr[0]?.id;

    let step = 0;
    setContagionActive(true);
    contagionTimerRef.current = setInterval(() => {
      if (step > 20) {
        clearInterval(contagionTimerRef.current);
        return;
      }
      setContagionSet(prev => {
        const next = new Set(prev);
        const randomNode = nodeArr[Math.floor(Math.random() * nodeArr.length)]?.id;
        if (randomNode) next.add(randomNode);
        return next;
      });
      step++;
    }, 200);
  }, [topology, results]);

  useEffect(() => {
    if (results) startContagion();
  }, [results, startContagion]);

  const execute = useCallback(async () => {
    setSimulating(true);
    setError(null);
    try {
      const res = await runSimulation({
        flashLoanVolume,
        oracleLagMs,
        enableLlmAttacker,
        llmRounds,
        poolPrice,
        poolLiquidity,
        maxRows,
      });
      setPrevResults(results);
      setResults(res);
    } catch (e) {
      setError(e.message);
    } finally {
      setSimulating(false);
    }
  }, [flashLoanVolume, oracleLagMs, enableLlmAttacker, llmRounds, poolPrice, poolLiquidity, maxRows, results]);

  const fmtVol = (v) => {
    if (v >= 1e9) return `$${(v / 1e9).toFixed(1)}B`;
    if (v >= 1e6) return `$${(v / 1e6).toFixed(1)}M`;
    return `$${v.toLocaleString()}`;
  };

  const slippageCurveData = useMemo(() => {
    if (!results?.slippage_curve) return [];
    return results.slippage_curve.map((pt) => ({
      vol: pt.volume,
      slip: pt.slippage_pct * 100,
    }));
  }, [results]);

  return (
    <div className="relative h-screen w-screen overflow-hidden pt-16 bg-void">
      {/* Background Graph */}
      <div ref={containerRef} className="absolute inset-0 pt-16">
        {loading ? (
          <div className="flex h-full items-center justify-center">
            <Loader2 className="h-8 w-8 animate-spin text-stability-green" />
          </div>
        ) : (
          <NetworkGraph3D
            ref={graphRef}
            graphData={topology}
            contagionSet={contagionSet}
            contagionActive={contagionActive}
            width={dims.w}
            height={dims.h}
            onNodeClick={setSelectedNode}
            onBackgroundClick={() => setSelectedNode(null)}
          />
        )}
      </div>

      {/* Control Panel */}
      <div className="absolute left-4 top-20 bottom-4 w-80 z-20 flex flex-col gap-3 scrollbar-none overflow-y-auto">
        <GlassPanel className="!p-3">
          <div className="flex gap-1.5 flex-wrap">
            <TabBtn active={tab === "attack"} onClick={() => setTab("attack")} icon={Zap} label="Attack" />
            <TabBtn active={tab === "agent"} onClick={() => setTab("agent")} icon={Bot} label="AI Agent" />
            <TabBtn active={tab === "pool"} onClick={() => setTab("pool")} icon={Cpu} label="Pool" />
          </div>
        </GlassPanel>

        <GlassPanel className="flex-1 space-y-4 overflow-y-auto pr-1">
          <div className="flex items-center gap-2 mb-2">
            <Settings className="h-4 w-4 text-stability-green" />
            <span className="text-[10px] font-mono uppercase tracking-widest text-text-secondary">Sim Parameters</span>
          </div>

          <AnimatePresence mode="wait">
            {tab === "attack" && (
              <motion.div key="atk" initial={{ opacity: 0, x: -10 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: 10 }} className="space-y-4">
                <div className="space-y-1.5">
                  <span className="flex items-center gap-1.5 text-[10px] text-text-muted uppercase tracking-wider font-mono">
                    <History className="w-3 h-3" />
                    Presets
                  </span>
                  <select
                    value={selectedScenario}
                    onChange={(e) => applyScenario(e.target.value)}
                    className="w-full bg-white/[0.04] border border-white/10 rounded-lg px-3 py-2 text-xs font-mono outline-none focus:border-stability-green/50"
                  >
                    <option value="" disabled>Select Scenario...</option>
                    {Object.entries(SCENARIOS).map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}
                  </select>
                </div>

                <Slider label="Flash Loan Size" value={flashLoanVolume} onChange={setFlashLoanVolume} min={100_000} max={100_000_000} step={100_000} suffix="" formatValue={fmtVol} />
                <Slider label="Oracle Latency" value={oracleLagMs} onChange={setOracleLagMs} min={0} max={2000} step={50} suffix="ms" />
              </motion.div>
            )}

            {tab === "agent" && (
              <motion.div key="agt" initial={{ opacity: 0, x: -10 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: 10 }} className="space-y-4">
                <Toggle label="Enable LLM Attacker" checked={enableLlmAttacker} onChange={setEnableLlmAttacker} description="AI-guided adversarial whale" />
                <Slider label="Agent Rounds" value={llmRounds} onChange={setLlmRounds} min={1} max={50} step={1} description="Reasoning iterations" />
              </motion.div>
            )}

            {tab === "pool" && (
              <motion.div key="pol" initial={{ opacity: 0, x: -10 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: 10 }} className="space-y-4">
                <Slider label="Initial Price" value={poolPrice} onChange={setPoolPrice} min={1} max={10000} step={10} prefix="$" />
                <Slider label="Pool Depth" value={poolLiquidity} onChange={setPoolLiquidity} min={1e9} max={1e13} step={1e9} formatValue={fmtVol} />
                <Slider label="Event Sampling" value={maxRows} onChange={setMaxRows} min={1000} max={500000} step={1000} formatValue={v => `${(v / 1000).toFixed(0)}k rows`} />
              </motion.div>
            )}
          </AnimatePresence>

          <div className="border-t border-white/5 pt-4" />

          <button
            onClick={execute}
            disabled={simulating}
            className={cn(
              "w-full py-3 rounded-xl font-bold text-sm transition-all flex items-center justify-center gap-2",
              simulating
                ? "bg-white/5 text-text-muted"
                : "bg-gradient-to-r from-crisis-red to-neon-purple text-void shadow-lg shadow-crisis-red/20 hover:scale-[1.02]"
            )}
          >
            {simulating ? <><Loader2 className="w-4 h-4 animate-spin" /> Running...</> : <><Play className="w-4 h-4" /> Execute Attack</>}
          </button>

          {error && <div className="p-3 rounded-lg bg-crisis-red/10 border border-crisis-red/20 text-[10px] text-crisis-red flex gap-2"><AlertTriangle className="w-4 h-4 shrink-0" /> {error}</div>}
        </GlassPanel>

        <GlassPanel className="p-3 text-[10px] text-text-muted font-mono leading-relaxed">
          <p><span className="text-stability-green font-bold">INFO:</span> Simulations run on historical mainnet swap events replayed through an ENCS-Rust AMM model.</p>
        </GlassPanel>
      </div>

      {/* Results Bar */}
      <AnimatePresence>
        {results && (
          <motion.div initial={{ y: 100, opacity: 0 }} animate={{ y: 0, opacity: 1 }} exit={{ y: 100, opacity: 0 }} className="absolute bottom-4 left-88 right-4 z-20">
            <GlassPanel className="p-4 flex flex-col lg:flex-row gap-4 backdrop-blur-3xl">
              <div className="grid grid-cols-2 lg:grid-cols-5 gap-3 shrink-0">
                <MetricCard label="Max Slippage" value={`${(results.max_slippage * 100).toFixed(2)}%`} delta={0} reversed={true} color="text-crisis-red" />
                <MetricCard label="Total Breaches" value={results.total_breaches || 0} delta={0} reversed={true} color="text-amber-warn" />
                <MetricCard label="Liquidations" value={results.total_liquidated || 0} delta={0} reversed={true} color="text-crisis-red" />
                <MetricCard label="Time to Drain" value={`${(results.time_to_drain || 0).toFixed(2)}s`} delta={0} color="text-data-blue" />
                <MetricCard label="Sim Latency" value={`${(results.layer1_seconds + results.layer2_seconds || 0).toFixed(3)}s`} delta={0} color="text-text-muted" />
              </div>

              {slippageCurveData.length > 0 && (
                <div className="flex-1 h-24">
                  <ResponsiveContainer width="100%" height="100%">
                    <AreaChart data={slippageCurveData}>
                      <defs>
                        <linearGradient id="resGrad" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#ff2a6d" stopOpacity={0.3} /><stop offset="100%" stopColor="#ff2a6d" stopOpacity={0} /></linearGradient>
                      </defs>
                      <Area type="monotone" dataKey="slip" stroke="#ff2a6d" fill="url(#resGrad)" strokeWidth={2} />
                      <Tooltip contentStyle={{ background: "#0d0d14", border: "1px solid #333", fontSize: "10px" }} />
                    </AreaChart>
                  </ResponsiveContainer>
                </div>
              )}
            </GlassPanel>
          </motion.div>
        )}
      </AnimatePresence>

      {/* Inspector */}
      <AnimatePresence>
        {selectedNode && (
          <motion.div initial={{ opacity: 0, x: 20 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: 20 }} className="absolute top-20 right-4 w-72 z-30">
            <GlassPanel className="p-4 relative">
              <div className="absolute top-0 left-0 w-full h-1 bg-gradient-to-r from-stability-green to-data-blue" />
              <div className="flex justify-between items-start mb-3">
                <div><h3 className="text-sm font-bold text-white font-mono">{selectedNode.name}</h3><span className="text-[10px] text-text-muted uppercase bg-white/5 px-1.5 py-0.5 rounded">{selectedNode.category}</span></div>
                <button onClick={() => setSelectedNode(null)} className="text-text-muted hover:text-white"><X className="w-4 h-4" /></button>
              </div>
              <div className="grid grid-cols-2 gap-3 text-xs">
                <div className="p-2 rounded bg-white/[0.03] border border-white/[0.05]"><span className="block text-[10px] text-text-muted uppercase">Risk Score</span><span className={cn("block font-mono font-bold", selectedNode.risk_score > 0.6 ? "text-crisis-red" : "text-stability-green")}>{(selectedNode.risk_score * 100).toFixed(1)}%</span></div>
                <div className="p-2 rounded bg-white/[0.03] border border-white/[0.05]"><span className="block text-[10px] text-text-muted uppercase">Reliability</span><span className="block font-mono text-white">{(100 - selectedNode.risk_score * 100).toFixed(1)}%</span></div>
              </div>
            </GlassPanel>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
