import { useState, useEffect, useCallback, useRef, useMemo } from "react";
import { motion, AnimatePresence } from "framer-motion";
import {
  Play,
  Settings,
  Loader2,
  AlertTriangle,
  TrendingDown,
  Zap,
  Info,
  X,
  History,
  ChevronRight,
  Bot,
  FileText,
  ShieldCheck,
} from "lucide-react";
import GlassPanel from "../components/GlassPanel";
import MetricCard from "../components/MetricCard";
import NetworkGraph3D from "../components/NetworkGraph3D";
import DetailedAnalysis from "../components/DetailedAnalysis";
import { runSimulation } from "../services/api";
import { preloadTopology } from "../services/topologyCache";
import { cn } from "../lib/utils";
import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  Area,
  AreaChart,
  Bar,
  ComposedChart,
  CartesianGrid,
  Legend,
} from "recharts";

/* -- Slider Input -------------------------------------------------- */
function Slider({ label, value, onChange, min, max, step = 0.01, suffix = "", description, formatValue }) {
  const display = formatValue
    ? formatValue(value)
    : typeof value === "number"
      ? (step < 0.1 ? value.toFixed(2) : value.toLocaleString())
      : value;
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
        <span className="text-xs text-white font-[family-name:var(--font-mono)] font-bold">
          {display}{suffix}
        </span>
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

/* -- Toggle Switch -------------------------------------------------- */
function Toggle({ label, checked, onChange, description }) {
  return (
    <div className="flex items-start justify-between gap-3">
      <div>
        <span className="text-[11px] text-text-secondary uppercase tracking-wider font-[family-name:var(--font-mono)]">
          {label}
        </span>
        {description && (
          <p className="text-[10px] text-text-muted mt-0.5">{description}</p>
        )}
      </div>
      <button
        onClick={() => onChange(!checked)}
        className={cn(
          "relative flex h-5 w-9 shrink-0 rounded-full transition-colors",
          checked ? "bg-stability-green" : "bg-white/10"
        )}
      >
        <span
          className={cn(
            "absolute top-0.5 h-4 w-4 rounded-full bg-white shadow transition-transform",
            checked ? "translate-x-4" : "translate-x-0.5"
          )}
        />
      </button>
    </div>
  );
}

/* -- Scenario Presets for DeFi Simulation --------------------------- */
const SCENARIOS = {
  FLASH_LOAN_DRAIN: {
    label: "Flash Loan Drain Attack",
    description: "Massive flash loan exploiting oracle lag to drain pool liquidity",
    detailText: "Simulates uncollateralized flash loans exploiting oracle latency to drain AMM pool liquidity via slippage manipulation. A $50M loan tests maximum extraction against 2s oracle lag.",
    params: { flashLoanVolume: 50_000_000, oracleLagMs: 2000, enableLlmAttacker: false },
  },
  ORACLE_MANIPULATION: {
    label: "Oracle Manipulation",
    description: "Moderate loan size but extreme oracle latency enables price manipulation",
    detailText: "Exploits extreme oracle staleness (4.5s lag) to front-run price updates and manipulate AMM spot price before the reference catches up. Moderate loan size ($5M) tests precision over brute force.",
    params: { flashLoanVolume: 5_000_000, oracleLagMs: 4500, enableLlmAttacker: false },
  },
  HIGH_LIQUIDITY_POOL: {
    label: "High Liquidity Pool (Resilient)",
    description: "Deep liquidity absorbs attack with minimal slippage",
    detailText: "Stress-tests a resilient deep-liquidity pool where large swaps are absorbed with minimal slippage. Demonstrates how concentrated liquidity depth neutralises flash loan attacks.",
    params: { flashLoanVolume: 10_000_000, oracleLagMs: 200, enableLlmAttacker: false },
  },
  AGENTIC_WHALE_ATTACK: {
    label: "Agentic AI Whale Attack",
    description: "LLM-guided adversarial agent optimizes multi-round attack strategy",
    detailText: "LLM-guided adversarial agent optimises trade size, timing, and multi-round strategy across 10 attack rounds. Tests autonomous AI-driven exploit discovery against pool defences.",
    params: { flashLoanVolume: 25_000_000, oracleLagMs: 1500, enableLlmAttacker: true, llmRounds: 10 },
  },
  MICRO_EXPLOIT: {
    label: "Micro Exploit (Sandwich)",
    description: "Small, fast sandwich attack exploiting tight oracle windows",
    detailText: "Small, fast sandwich attack exploiting tight 100ms oracle windows. Simulates MEV-style front-running and back-running to extract value from individual swaps.",
    params: { flashLoanVolume: 500_000, oracleLagMs: 100, enableLlmAttacker: false },
  },
};

/* == SIMULATION DASHBOARD ========================================== */

export default function Simulation() {
  // -- State --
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

  // -- Contagion cascade animation state --
  const [contagionActive, setContagionActive] = useState(false);
  const [contagionSet, setContagionSet] = useState(null);
  const [contagionLinks, setContagionLinks] = useState(null);
  const contagionTimerRef = useRef(null);

  // -- DeFi simulation parameters --
  const [flashLoanVolume, setFlashLoanVolume] = useState(1_000_000);
  const [oracleLagMs, setOracleLagMs] = useState(500);
  const [enableLlmAttacker, setEnableLlmAttacker] = useState(false);
  const [llmRounds, setLlmRounds] = useState(5);
  const [poolPrice, setPoolPrice] = useState(2000);
  const [poolLiquidity, setPoolLiquidity] = useState(1e12);
  const [maxRows, setMaxRows] = useState(2_000); // 2K default — safe for RAM
  const [selectedScenario, setSelectedScenario] = useState("");
  const [detailOpen, setDetailOpen] = useState(false);

  /* -- Apply Scenario Preset -- */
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

  // -- Load topology --
  useEffect(() => {
    preloadTopology()
      .then(setTopology)
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
  }, []);

  // -- Resize observer --
  useEffect(() => {
    if (!containerRef.current) return;
    let rafId = null;
    const ro = new ResizeObserver((entries) => {
      if (rafId) cancelAnimationFrame(rafId);
      rafId = requestAnimationFrame(() => {
        const { width, height } = entries[0].contentRect;
        setDims((prev) =>
          prev.w === Math.round(width) && prev.h === Math.round(height)
            ? prev
            : { w: Math.round(width), h: Math.round(height) }
        );
      });
    });
    ro.observe(containerRef.current);
    return () => { ro.disconnect(); if (rafId) cancelAnimationFrame(rafId); };
  }, []);

  // -- Execute simulation --
  const execute = useCallback(async () => {
    setSimulating(true);
    setError(null);
    // Clear any running contagion animation
    if (contagionTimerRef.current) {
      clearInterval(contagionTimerRef.current);
      contagionTimerRef.current = null;
    }
    setContagionActive(false);
    setContagionSet(null);
    setContagionLinks(null);
    try {
      const res = await runSimulation({
        flashLoanVolume,
        oracleLagMs,
        enableLlmAttacker,
        llmRounds,
        poolPrice,
        poolLiquidity,
        maxRows: maxRows || null, // 0 → null → use entire dataset
      });
      setPrevResults(results);
      setResults(res);
    } catch (e) {
      setError(e.message);
    } finally {
      setSimulating(false);
    }
  }, [flashLoanVolume, oracleLagMs, enableLlmAttacker, llmRounds, poolPrice, poolLiquidity, maxRows, results]);

  // -- Derived chart data: Slippage Curve --
  const slippageCurveData = useMemo(() => {
    if (!results?.slippage_curve) return [];
    return results.slippage_curve.map((pt) => ({
      volume: pt.volume,
      volumeLabel: `$${(pt.volume / 1e6).toFixed(1)}M`,
      slippage: pt.slippage_pct * 100,
    }));
  }, [results]);

  // -- Derived: Impermanent Loss from slippage curve + API IL value --
  const impermanentLossData = useMemo(() => {
    if (!results?.slippage_curve) return [];
    const apiIl = results?.impermanent_loss_pct ?? 0;
    const ilSign = results?.impermanent_loss_sign ?? "loss";
    return results.slippage_curve.map((pt, idx, arr) => {
      // scale IL proportionally across the curve — final point = actual API IL
      const progress = (idx + 1) / arr.length;
      // V3 concentrated IL grows quadratically with price deviation
      const scaledIl = apiIl * Math.pow(progress, 1.5);
      return {
        volume: pt.volume,
        volumeLabel: `$${(pt.volume / 1e6).toFixed(1)}M`,
        il_pct: ilSign === "loss" ? -scaledIl : scaledIl,
      };
    });
  }, [results]);

  // -- Format helpers --
  const fmtVol = (v) => {
    if (v >= 1e9) return `$${(v / 1e9).toFixed(1)}B`;
    if (v >= 1e6) return `$${(v / 1e6).toFixed(1)}M`;
    if (v >= 1e3) return `$${(v / 1e3).toFixed(0)}K`;
    return `$${v}`;
  };

  /* ═══════════════════════════════════════════════════════════════════
     BFS contagion cascade animation — dramatic node-to-node trace
     ═══════════════════════════════════════════════════════════════════ */
  const startContagion = useCallback(() => {
    if (!topology || !results) return;
    if (contagionTimerRef.current) clearInterval(contagionTimerRef.current);

    // Build adjacency from topology links
    const adj = new Map();
    const links = topology.links || topology.edges || [];
    for (const l of links) {
      const src = l.source?.id ?? l.source;
      const tgt = l.target?.id ?? l.target;
      if (!adj.has(src)) adj.set(src, []);
      if (!adj.has(tgt)) adj.set(tgt, []);
      adj.get(src).push({ neighbor: tgt, key: `${src}-${tgt}` });
      adj.get(tgt).push({ neighbor: src, key: `${tgt}-${src}` });
    }

    // Pick high-risk nodes as "affected" — nodes the attack would propagate through
    const nodeArr = topology.nodes || [];
    const affected = new Set();
    for (const n of nodeArr) {
      const risk = n.gnn_risk_score ?? n.risk_score ?? 0;
      if (risk >= 0.4) affected.add(n.id);
    }
    // If no high-risk nodes, pick top 10 by risk as seeds
    if (affected.size === 0) {
      const sorted = [...nodeArr].sort((a, b) =>
        (b.gnn_risk_score ?? b.risk_score ?? 0) - (a.gnn_risk_score ?? a.risk_score ?? 0)
      );
      for (let i = 0; i < Math.min(10, sorted.length); i++) affected.add(sorted[i].id);
    }

    // Find the trigger — highest risk node that has edges
    let trigger = null;
    let maxRisk = -1;
    for (const nid of affected) {
      const node = nodeArr.find((n) => n.id === nid);
      const risk = node ? (node.gnn_risk_score ?? node.risk_score ?? 0) : 0;
      if (risk > maxRisk && adj.has(nid) && adj.get(nid).length > 0) {
        maxRisk = risk;
        trigger = nid;
      }
    }
    if (trigger == null) trigger = nodeArr[0]?.id;
    if (trigger == null) return;

    // BFS from trigger
    const bfsOrder = [];
    const visited = new Set();
    let frontier = [{ nodeId: trigger, parentId: null, linkKey: null }];
    visited.add(trigger);
    bfsOrder.push({ nodeId: trigger, parentId: null, linkKey: null });

    while (frontier.length > 0) {
      const next = [];
      for (const { nodeId } of frontier) {
        for (const { neighbor, key } of (adj.get(nodeId) || [])) {
          if (!visited.has(neighbor)) {
            visited.add(neighbor);
            const entry = { nodeId: neighbor, parentId: nodeId, linkKey: key };
            bfsOrder.push(entry);
            // Only expand further through affected nodes to trace contagion paths
            if (affected.has(neighbor)) next.push(entry);
          }
        }
      }
      frontier = next;
    }

    // Build animation steps — each affected node gets its own dramatic step
    const steps = [];
    let safeBuffer = { nodes: [], links: [] };

    for (const entry of bfsOrder) {
      if (affected.has(entry.nodeId)) {
        if (safeBuffer.nodes.length > 0) {
          steps.push({ ...safeBuffer });
          safeBuffer = { nodes: [], links: [] };
        }
        steps.push({ nodes: [entry.nodeId], links: entry.linkKey ? [entry.linkKey] : [] });
      } else {
        safeBuffer.nodes.push(entry.nodeId);
        if (entry.linkKey) safeBuffer.links.push(entry.linkKey);
        if (safeBuffer.nodes.length >= 5) {
          steps.push({ ...safeBuffer });
          safeBuffer = { nodes: [], links: [] };
        }
      }
    }
    if (safeBuffer.nodes.length > 0) steps.push(safeBuffer);

    // Cap total steps to 50
    const MAX_STEPS = 50;
    if (steps.length > MAX_STEPS) {
      const merged = { nodes: [], links: [] };
      for (let i = MAX_STEPS - 1; i < steps.length; i++) {
        merged.nodes.push(...steps[i].nodes);
        merged.links.push(...steps[i].links);
      }
      steps.length = MAX_STEPS - 1;
      steps.push(merged);
    }

    // Animate step by step
    let stepIdx = 0;
    const revealedNodes = new Set();
    const revealedLinks = new Set();
    setContagionActive(true);
    setContagionSet(new Set());
    setContagionLinks(new Set());

    // Stop physics so nodes stay still while we zoom
    if (graphRef.current) graphRef.current.stopPhysics();
    // Zoom into trigger
    if (graphRef.current) graphRef.current.focusNode(trigger, 180);

    // Batch multiple BFS steps per tick to reduce the total number of
    // React state updates (and thus 3D re-renders) which was causing
    // the browser tab to crash on large topologies.
    const STEPS_PER_TICK = 3;
    const TICK_INTERVAL = 1800; // ms — slightly longer to compensate for batching

    contagionTimerRef.current = setInterval(() => {
      if (stepIdx >= steps.length) {
        clearInterval(contagionTimerRef.current);
        contagionTimerRef.current = null;
        if (graphRef.current) graphRef.current.zoomToFit(2000);
        return;
      }

      // Consume up to STEPS_PER_TICK steps before triggering a single re-render
      const batchEnd = Math.min(stepIdx + STEPS_PER_TICK, steps.length);
      let lastAffected = null;
      for (let i = stepIdx; i < batchEnd; i++) {
        const step = steps[i];
        for (const nid of step.nodes) revealedNodes.add(nid);
        for (const lk of step.links) revealedLinks.add(lk);
        const a = step.nodes.filter((n) => affected.has(n));
        if (a.length > 0) lastAffected = a[0];
      }

      // Single state update for the whole batch
      setContagionSet(new Set(revealedNodes));
      setContagionLinks(new Set(revealedLinks));

      // Camera follows cascade for early steps
      if (graphRef.current && lastAffected && stepIdx < 15) {
        graphRef.current.focusNode(lastAffected, 180 + stepIdx * 25);
      } else if (graphRef.current && stepIdx >= 15 && stepIdx < 15 + STEPS_PER_TICK) {
        graphRef.current.zoomToFit(1500);
      }

      stepIdx = batchEnd;
    }, TICK_INTERVAL);
  }, [topology, results]);

  // Auto-start contagion when simulation results arrive
  useEffect(() => {
    if (results) startContagion();
    return () => {
      if (contagionTimerRef.current) clearInterval(contagionTimerRef.current);
    };
  }, [results]); // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <div className="relative h-screen w-screen overflow-hidden pt-16">
      {/* -- 3D GRAPH CANVAS -------------------------------- */}
      <div ref={containerRef} className="absolute inset-0 pt-16">
        {loading ? (
          <div className="flex h-full items-center justify-center">
            <Loader2 className="h-8 w-8 animate-spin text-stability-green" />
          </div>
        ) : topology ? (
          <>
          <NetworkGraph3D
            ref={graphRef}
            graphData={topology}
            contagionSet={contagionSet}
            contagionActive={contagionActive}
            contagionLinks={contagionLinks}
            width={dims.w}
            height={dims.h}
            onNodeClick={(node) => {
              setSelectedNode(node);
              if (graphRef.current && node) {
                graphRef.current.focusNode(node.id, 100);
              }
            }}
            onBackgroundClick={() => setSelectedNode(null)}
          />
          {/* Contagion legend overlay */}
          {contagionActive && (
            <div className="absolute top-20 right-4 z-10 glass rounded-lg p-3 space-y-1.5 text-[10px] font-[family-name:var(--font-mono)]">
              <div className="text-text-muted uppercase tracking-wider font-bold mb-1">Contagion Cascade</div>
              <div className="flex items-center gap-2">
                <span className="w-2.5 h-2.5 rounded-full bg-[#ff2a6d] inline-block" />
                <span className="text-crisis-red">Affected (risk &ge; 0.4)</span>
              </div>
              <div className="flex items-center gap-2">
                <span className="w-2.5 h-2.5 rounded-full bg-[#3c3c50] inline-block" />
                <span className="text-text-muted">Unaffected</span>
              </div>
              <div className="flex items-center gap-2">
                <span className="w-4 h-0.5 bg-[#ff2a6d] inline-block rounded" />
                <span className="text-crisis-red/70">Contagion link</span>
              </div>
            </div>
          )}
          </>
        ) : (
          <div className="flex h-full items-center justify-center text-text-muted text-sm">
            Failed to load network topology
          </div>
        )}
      </div>

      {/* -- HUD OVERLAY ------------------------------------- */}

      {/* Left Control Panel */}
      <div data-lenis-prevent className="absolute left-4 top-20 bottom-4 w-80 z-20 flex flex-col gap-3 overflow-auto scrollbar-thin pr-1">
        <GlassPanel className="space-y-4 flex-1 overflow-auto">
          <div className="flex items-center gap-2 mb-2">
            <Zap className="h-4 w-4 text-crisis-red" />
            <span className="text-xs font-[family-name:var(--font-mono)] uppercase tracking-wider text-text-secondary">
              DeFi Attack Parameters
            </span>
          </div>

          {/* Scenario Selector */}
          <div className="space-y-1.5">
            <span className="flex items-center gap-1.5 text-[11px] text-text-secondary uppercase tracking-wider font-[family-name:var(--font-mono)]">
              <History className="w-3 h-3" />
              Attack Scenarios
            </span>
            <div className="relative">
              <select
                value={selectedScenario}
                onChange={(e) => applyScenario(e.target.value)}
                className="w-full pl-3 pr-8 py-2 rounded-lg bg-white/[0.04] border border-border text-xs text-text-primary
                  font-[family-name:var(--font-mono)] appearance-none focus:outline-none focus:border-stability-green/40 transition-colors cursor-pointer"
              >
                <option value="" disabled>Select a preset...</option>
                {Object.entries(SCENARIOS).map(([key, s]) => (
                  <option key={key} value={key} className="bg-void-panel text-text-primary">
                    {s.label}
                  </option>
                ))}
              </select>
              <div className="absolute right-3 top-1/2 -translate-y-1/2 pointer-events-none">
                <ChevronRight className="w-3.5 h-3.5 text-text-muted rotate-90" />
              </div>
            </div>
          </div>

          <div className="border-t border-border" />

          {/* Flash Loan Size */}
          <Slider
            label="Flash Loan Size"
            value={flashLoanVolume}
            onChange={setFlashLoanVolume}
            min={100_000}
            max={100_000_000}
            step={100_000}
            formatValue={fmtVol}
            description="Notional flash loan / attack volume injected into the AMM pool"
          />

          {/* Oracle Latency */}
          <Slider
            label="Oracle Latency"
            value={oracleLagMs}
            onChange={(v) => setOracleLagMs(Math.round(v))}
            min={0}
            max={5000}
            step={50}
            suffix="ms"
            description="Simulated oracle price-feed update delay in milliseconds"
          />

          <div className="border-t border-border pt-3">
            {/* Agentic AI Attack Toggle */}
            <Toggle
              label="Agentic AI Attack"
              checked={enableLlmAttacker}
              onChange={setEnableLlmAttacker}
              description="Enable LLM-guided adversarial whale alongside the simulation"
            />
          </div>

          {enableLlmAttacker && (
            <div className="mt-2">
              <Slider
                label="LLM Rounds"
                value={llmRounds}
                onChange={(v) => setLlmRounds(Math.round(v))}
                min={1}
                max={50}
                step={1}
                description="Number of agentic reasoning rounds for the AI attacker"
              />
            </div>
          )}

          <div className="border-t border-border pt-3 space-y-3">
            <span className="text-[10px] text-text-muted uppercase tracking-wider font-[family-name:var(--font-mono)]">
              AMM Pool Config
            </span>
            <Slider
              label="Pool Price"
              value={poolPrice}
              onChange={setPoolPrice}
              min={100}
              max={10000}
              step={50}
              suffix=""
              formatValue={(v) => `$${v.toLocaleString()}`}
              description="Initial AMM pool token price (e.g. ETH/USDC)"
            />
            <Slider
              label="Pool Liquidity"
              value={poolLiquidity}
              onChange={setPoolLiquidity}
              min={1e9}
              max={1e13}
              step={1e9}
              formatValue={fmtVol}
              description="Total liquidity depth of the AMM pool"
            />
          </div>

          <div className="border-t border-border pt-3 space-y-3">
            <span className="text-[10px] text-text-muted uppercase tracking-wider font-[family-name:var(--font-mono)]">
              Dataset
            </span>
            <div className="grid grid-cols-4 gap-1.5">
              {[
                { label: "1K", value: 1_000, desc: "~5s" },
                { label: "2K", value: 2_000, desc: "~10s" },
                { label: "5K", value: 5_000, desc: "~20s" },
                { label: "10K", value: 10_000, desc: "~45s" },
                { label: "50K", value: 50_000, desc: "~5min" },
                { label: "100K", value: 100_000, desc: "~12min" },
                { label: "500K", value: 500_000, desc: "~30min" },
                { label: "1M", value: 1_000_000, desc: "~1hr" },
                { label: "2M", value: 2_000_000, desc: "~2hr" },
                { label: "5M", value: 5_000_000, desc: "~5hr" },
                { label: "All", value: 0, desc: "Full" },
              ].map((preset) => (
                <button
                  key={preset.label}
                  onClick={() => setMaxRows(preset.value)}
                  className={cn(
                    "rounded-lg py-2 px-1 text-center transition-all text-xs font-medium",
                    maxRows === preset.value
                      ? "bg-neon-purple/20 text-neon-purple ring-1 ring-neon-purple/40"
                      : "bg-white/5 text-text-muted hover:bg-white/10 hover:text-text-primary"
                  )}
                >
                  <div>{preset.label}</div>
                  <div className="text-[9px] opacity-60">{preset.desc}</div>
                </button>
              ))}
            </div>
            <p className="text-[10px] text-text-muted">
              How many historical swap events to replay (larger = slower but more comprehensive)
            </p>
          </div>

          <div className="glass rounded-lg p-3 text-[11px] text-text-muted">
            <span className="text-crisis-red font-bold">
              {selectedScenario && SCENARIOS[selectedScenario]
                ? SCENARIOS[selectedScenario].label + ":"
                : "Flash Loan Attack:"}
            </span>{" "}
            {selectedScenario && SCENARIOS[selectedScenario]?.detailText
              ? SCENARIOS[selectedScenario].detailText
              : "Simulates uncollateralized flash loans exploiting oracle latency to drain AMM pool liquidity via slippage manipulation."}
            {enableLlmAttacker && (
              <span className="block mt-1">
                <span className="text-stability-green font-bold">AI Agent:</span>{" "}
                LLM adversary optimises trade size & timing across {llmRounds} rounds.
              </span>
            )}
          </div>

          {/* EXECUTE */}
          <button
            onClick={execute}
            disabled={simulating}
            className={cn(
              "w-full flex items-center justify-center gap-2.5 rounded-xl py-3.5 text-sm font-bold transition-all",
              simulating
                ? "bg-white/5 text-text-muted cursor-not-allowed"
                : "bg-gradient-to-r from-crisis-red to-neon-purple text-void-void shadow-lg shadow-crisis-red/20 hover:shadow-crisis-red/40 hover:scale-[1.02] active:scale-[0.98]"
            )}
          >
            {simulating ? (
              <>
                <Loader2 className="h-4 w-4 animate-spin" />
                Running Simulation...
              </>
            ) : (
              <>
                <Play className="h-4 w-4" />
                EXECUTE ATTACK
              </>
            )}
          </button>

          {error && (
            <div className="flex items-start gap-2 rounded-lg bg-crisis-red/10 border border-crisis-red/20 p-3 text-xs text-crisis-red">
              <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5" />
              {error}
            </div>
          )}
        </GlassPanel>
      </div>

      {/* -- Bottom Metrics Bar ----------------------------- */}
      <AnimatePresence>
        {results && (
          <motion.div
            initial={{ y: 100, opacity: 0 }}
            animate={{ y: 0, opacity: 1 }}
            exit={{ y: 100, opacity: 0 }}
            transition={{ type: "spring", damping: 25 }}
            className="absolute bottom-4 left-88 right-4 z-20"
          >
            <GlassPanel className="!p-0 overflow-hidden">
              {/* Liquidation Alert Banner */}
              {results.liquidation_triggered && (
                <div className="border-b border-crisis-red/30 px-4 py-2 flex items-center gap-2 bg-crisis-red/10">
                  <AlertTriangle className="h-4 w-4 text-crisis-red" />
                  <span className="text-xs font-[family-name:var(--font-mono)] text-crisis-red font-bold uppercase tracking-wider">
                    Liquidation Cascade Triggered
                  </span>
                  <span className="text-[10px] text-crisis-red/70 font-[family-name:var(--font-mono)]">
                    &mdash; {results.total_liquidated} protocols liquidated
                  </span>
                </div>
              )}

              <div className="p-4 flex flex-col lg:flex-row gap-4">
                {/* Core KPI: Time-to-Drain — prominently positioned */}
                <div className="grid grid-cols-2 lg:grid-cols-6 gap-3 shrink-0">
                  <div className={`col-span-2 lg:col-span-1 ${(results.time_to_drain ?? 0) < 5 ? 'ring-2 ring-amber-warn/60 animate-pulse rounded-xl' : ''}`}
                       title="Time for attacker to drain pool to slippage threshold">
                    <MetricCard
                      label="⏱ Time to Drain"
                      value={`${(results.time_to_drain ?? 0).toFixed(1)}s`}
                      delta={prevResults ? (results.time_to_drain - (prevResults.time_to_drain ?? 0)) : 0}
                      reversed={true}
                      prefix=""
                      suffix=""
                      color={(results.time_to_drain ?? 0) < 5 ? "text-crisis-red" : "text-data-blue"}
                    />
                  </div>
                  <MetricCard
                    label="Max Slippage"
                    value={`${(results.max_slippage ?? 0).toFixed(2)}%`}
                    delta={prevResults ? (results.max_slippage - prevResults.max_slippage) : 0}
                    reversed={true}
                    prefix=""
                    suffix=""
                    color={results.max_slippage > 5 ? "text-crisis-red" : "text-stability-green"}
                  />
                  <MetricCard
                    label="Liquidations"
                    value={(results.total_liquidated ?? 0).toLocaleString()}
                    delta={prevResults ? (results.total_liquidated - (prevResults.total_liquidated ?? 0)) : 0}
                    reversed={true}
                    prefix=""
                    suffix=""
                    color={results.total_liquidated > 0 ? "text-crisis-red" : "text-stability-green"}
                  />
                  <MetricCard
                    label="Breaches"
                    value={(results.total_breaches ?? 0).toLocaleString()}
                    delta={prevResults ? (results.total_breaches - (prevResults.total_breaches ?? 0)) : 0}
                    reversed={true}
                    prefix=""
                    suffix=""
                    color="text-amber-warn"
                  />
                  <MetricCard
                    label="Anomalies"
                    value={(results.anomalies_count ?? 0).toLocaleString()}
                    delta={prevResults ? ((results.anomalies_count ?? 0) - (prevResults.anomalies_count ?? 0)) : 0}
                    reversed={true}
                    prefix=""
                    suffix=""
                    color={(results.anomalies_count ?? 0) > 0 ? "text-crisis-red" : "text-stability-green"}
                  />
                  <MetricCard
                    label="Bad Debt"
                    value={`${(results.bad_debt_total ?? 0).toFixed(4)} ETH`}
                    delta={prevResults ? ((results.bad_debt_total ?? 0) - (prevResults.bad_debt_total ?? 0)) : 0}
                    reversed={true}
                    prefix=""
                    suffix=""
                    color={(results.bad_debt_total ?? 0) > 0 ? "text-crisis-red" : "text-stability-green"}
                  />
                </div>

                {/* Download Audit Report button */}
                <div className="flex items-center">
                  <a
                    href={`${import.meta.env.VITE_API_URL ?? "http://localhost:8000"}/report/pdf`}
                    download="audit_report.pdf"
                    className="flex items-center gap-1.5 px-3 py-2 rounded-lg bg-data-blue/20 hover:bg-data-blue/40 border border-data-blue/30 text-data-blue text-xs font-[family-name:var(--font-mono)] uppercase tracking-wider transition-colors whitespace-nowrap"
                    title="Download institutional audit report (PDF)"
                  >
                    <FileText className="h-3.5 w-3.5" />
                    Audit PDF
                  </a>
                </div>

                {/* Charts: Slippage Curve + Impermanent Loss */}
                {slippageCurveData.length > 1 && (
                  <div className="flex-1 flex gap-4 min-h-[120px]">
                    {/* Slippage Curve */}
                    <div className="flex-1">
                      <p className="text-[10px] font-[family-name:var(--font-mono)] text-text-muted uppercase tracking-wider mb-1">
                        Slippage Curve
                      </p>
                      <ResponsiveContainer width="100%" height={110}>
                        <AreaChart data={slippageCurveData}>
                          <defs>
                            <linearGradient id="slipGrad" x1="0" y1="0" x2="0" y2="1">
                              <stop offset="0%" stopColor="#ff2a6d" stopOpacity={0.35} />
                              <stop offset="100%" stopColor="#ff2a6d" stopOpacity={0} />
                            </linearGradient>
                          </defs>
                          <XAxis
                            dataKey="volumeLabel"
                            tick={{ fill: "#555566", fontSize: 9 }}
                            axisLine={false}
                            tickLine={false}
                            interval="preserveStartEnd"
                          />
                          <YAxis
                            tick={{ fill: "#555566", fontSize: 9 }}
                            axisLine={false}
                            tickLine={false}
                            width={35}
                            tickFormatter={(v) => `${v.toFixed(1)}%`}
                          />
                          <Tooltip
                            contentStyle={{
                              background: "rgba(13,13,20,0.95)",
                              border: "1px solid rgba(255,255,255,0.1)",
                              borderRadius: 8,
                              fontSize: 11,
                              fontFamily: "JetBrains Mono",
                            }}
                            labelStyle={{ color: "#888" }}
                            formatter={(v) => [`${v.toFixed(3)}%`, "Slippage"]}
                          />
                          <Area
                            type="monotone"
                            dataKey="slippage"
                            stroke="#ff2a6d"
                            fill="url(#slipGrad)"
                            strokeWidth={2}
                            name="Slippage %"
                          />
                        </AreaChart>
                      </ResponsiveContainer>
                    </div>

                    {/* Impermanent Loss */}
                    <div className="flex-1">
                      <p className="text-[10px] font-[family-name:var(--font-mono)] text-text-muted uppercase tracking-wider mb-1">
                        Impermanent Loss
                      </p>
                      <ResponsiveContainer width="100%" height={110}>
                        <AreaChart data={impermanentLossData}>
                          <defs>
                            <linearGradient id="ilGrad" x1="0" y1="0" x2="0" y2="1">
                              <stop offset="0%" stopColor="#7c4dff" stopOpacity={0.35} />
                              <stop offset="100%" stopColor="#7c4dff" stopOpacity={0} />
                            </linearGradient>
                          </defs>
                          <XAxis
                            dataKey="volumeLabel"
                            tick={{ fill: "#555566", fontSize: 9 }}
                            axisLine={false}
                            tickLine={false}
                            interval="preserveStartEnd"
                          />
                          <YAxis
                            tick={{ fill: "#555566", fontSize: 9 }}
                            axisLine={false}
                            tickLine={false}
                            width={35}
                            tickFormatter={(v) => `${v < 0 ? "−" : ""}${Math.abs(v).toFixed(2)}%`}
                          />
                          <Tooltip
                            contentStyle={{
                              background: "rgba(13,13,20,0.95)",
                              border: "1px solid rgba(255,255,255,0.1)",
                              borderRadius: 8,
                              fontSize: 11,
                              fontFamily: "JetBrains Mono",
                            }}
                            labelStyle={{ color: "#888" }}
                            formatter={(v) => [`${v < 0 ? "−" : ""}${Math.abs(v).toFixed(4)}%`, "IL"]}
                          />
                          <Area
                            type="monotone"
                            dataKey="il_pct"
                            stroke="#7c4dff"
                            fill="url(#ilGrad)"
                            strokeWidth={2}
                            name="Impermanent Loss %"
                          />
                        </AreaChart>
                      </ResponsiveContainer>
                    </div>
                  </div>
                )}
              </div>

              {/* Extra metrics row */}
              <div className="px-4 pb-4 grid grid-cols-2 md:grid-cols-4 gap-3 text-xs font-[family-name:var(--font-mono)]">
                <div className="p-2 rounded bg-white/[0.03] border border-white/[0.05]">
                  <span className="block text-[10px] text-text-muted uppercase">Mean Slippage</span>
                  <span className="block text-white font-bold">{(results.mean_slippage ?? 0).toFixed(3)}%</span>
                </div>
                <div className="p-2 rounded bg-white/[0.03] border border-white/[0.05]">
                  <span className="block text-[10px] text-text-muted uppercase">Total Events</span>
                  <span className="block text-white font-bold">{results.total_events ?? 0}</span>
                </div>
                <div className="p-2 rounded bg-white/[0.03] border border-white/[0.05]">
                  <span className="block text-[10px] text-text-muted uppercase">Gas Used</span>
                  <span className="block text-white font-bold">{(results.total_gas ?? 0).toLocaleString()}</span>
                </div>
                <div className="p-2 rounded bg-white/[0.03] border border-white/[0.05]">
                  <span className="block text-[10px] text-text-muted uppercase">Sim Time</span>
                  <span className="block text-white font-bold">{((results.layer1_seconds ?? 0) + (results.layer2_seconds ?? 0)).toFixed(2)}s</span>
                </div>
              </div>

              {/* LLM Attacker Results */}
              {results.llm_attacker_results && results.llm_attacker_results.length > 0 && (
                <div className="px-4 pb-4">
                  <div className="border-t border-border pt-3">
                    <p className="flex items-center gap-1.5 text-[10px] font-[family-name:var(--font-mono)] text-neon-purple uppercase tracking-wider mb-2">
                      <Bot className="w-3 h-3" />
                      Agentic AI Attacker Log
                    </p>
                    <div className="max-h-32 overflow-auto rounded-lg border border-border bg-void-panel p-2 space-y-1">
                      {results.llm_attacker_results.map((round, i) => (
                        <div key={i} className="flex items-start gap-2 text-[11px] font-[family-name:var(--font-mono)]">
                          <span className="text-neon-purple shrink-0">R{i + 1}</span>
                          <span className="text-text-secondary">
                            {round.error
                              ? <span className="text-amber-warn">{round.error}</span>
                              : <>
                                  <span className="text-white font-bold">{round.strategy || round.action || round.type || "Attack"}</span>
                                  {round.profit != null && <span className="text-stability-green ml-1">{`+${Number(round.profit).toFixed(2)} profit`}</span>}
                                  {round.slippage_pct != null && <span className="text-amber-warn ml-1">{`${Number(round.slippage_pct).toFixed(2)}% slip`}</span>}
                                  {round.amount != null && <span className="text-text-muted ml-1">{`vol: ${Number(round.amount).toLocaleString()}`}</span>}
                                  {round.details && <span className="text-text-muted ml-1">— {String(round.details).slice(0, 60)}</span>}
                                  {!round.strategy && !round.action && !round.type && !round.profit && !round.amount &&
                                    <span className="text-text-muted ml-1">{JSON.stringify(round).slice(0, 100)}</span>}
                                </>
                            }
                          </span>
                        </div>
                      ))}
                    </div>
                  </div>
                </div>
              )}

              {/* Dynamic Credit & Anomaly Scoring (Features 5 & 6) */}
              {(results.anomalies?.length > 0 || Object.keys(results.credit_scores || {}).length > 0) && (
                <div className="px-4 pb-4">
                  <div className="border-t border-border pt-3 grid grid-cols-1 md:grid-cols-2 gap-4">
                    {/* Anomalies */}
                    {results.anomalies?.length > 0 && (
                      <div>
                        <p className="flex items-center gap-1.5 text-[10px] font-[family-name:var(--font-mono)] text-crisis-red uppercase tracking-wider mb-2">
                          <AlertTriangle className="w-3 h-3" />
                          Detected Anomalies
                        </p>
                        <div className="max-h-32 overflow-auto rounded-lg border border-border bg-void-panel p-2 space-y-1">
                          {results.anomalies.map((anom, i) => (
                            <div key={i} className="flex flex-col gap-0.5 text-[10px] font-[family-name:var(--font-mono)] border-b border-white/5 pb-1 mb-1 last:border-0 last:pb-0 last:mb-0">
                              <span className="text-crisis-red font-bold uppercase">{anom.type || "ANOMALY"}</span>
                              <span className="text-text-muted truncate">{anom.user}: {JSON.stringify(anom).slice(0, 80)}</span>
                            </div>
                          ))}
                        </div>
                      </div>
                    )}

                    {/* Credit Scores */}
                    {(results.credit_scores?.profiles?.length > 0 || Object.keys(results.credit_scores || {}).length > 0) && (() => {
                      const zkVerifiedSet = new Set(
                        (results.zk_credit_proofs || []).filter(p => p.verified).map(p => p.address)
                      );
                      return (
                      <div>
                        <p className="flex items-center gap-1.5 text-[10px] font-[family-name:var(--font-mono)] text-stability-green uppercase tracking-wider mb-2">
                          <TrendingDown className="w-3 h-3" />
                          Dynamic Credit Scores
                          {results.zk_sbt_enabled && (
                            <span className="ml-1.5 inline-flex items-center gap-1 px-1.5 py-0.5 rounded-full bg-stability-green/10 border border-stability-green/30 text-stability-green text-[8px] font-bold">
                              <ShieldCheck className="w-2.5 h-2.5" /> ZK-SBT
                            </span>
                          )}
                          {results.credit_scores?.avg_score != null && (
                            <span className="text-text-muted ml-auto">avg: {Math.round(results.credit_scores.avg_score)}</span>
                          )}
                        </p>
                        <div className="max-h-32 overflow-auto rounded-lg border border-border bg-void-panel p-2 space-y-1">
                          {(results.credit_scores?.profiles || Object.entries(results.credit_scores || {}).filter(([k]) => k !== "profiles" && k !== "tiers" && k !== "total_participants" && k !== "avg_score" && k !== "min_score" && k !== "max_score").map(([addr, s]) => ({ address: addr, score: typeof s === "object" ? s?.score ?? 0 : Number(s), tier: typeof s === "object" ? s?.tier ?? "?" : "?" }))).map((profile, i) => {
                            const numScore = typeof profile === "object" ? (profile?.score ?? profile?.value ?? 0) : Number(profile);
                            const address = profile?.address || `User ${i + 1}`;
                            const tier = profile?.tier || "";
                            const isZkVerified = zkVerifiedSet.has(address);
                            return (
                              <div key={i} className="flex justify-between items-center text-[10px] font-[family-name:var(--font-mono)] border-b border-white/5 pb-1 mb-1 last:border-0 last:pb-0 last:mb-0">
                                <span className="text-text-secondary truncate pr-2 max-w-[140px]" title={address}>{address}</span>
                                <span className="flex items-center gap-1">
                                  {isZkVerified && (
                                    <span className="inline-flex items-center gap-0.5 text-stability-green" title="ZK-Verified">
                                      <ShieldCheck className="w-3 h-3" />
                                    </span>
                                  )}
                                  {tier && <span className="text-text-muted px-1">{tier}</span>}
                                  <span className={cn(
                                    "font-bold",
                                    numScore < 300 ? "text-crisis-red" : numScore > 700 ? "text-stability-green" : "text-amber-warn"
                                  )}>{Math.round(numScore)}</span>
                                </span>
                              </div>
                            );
                          })}
                        </div>
                      </div>
                      );
                    })()}

                    {/* Interest Rate vs Utilization Chart */}
                    {results.interest_snapshots?.length > 0 && (
                      <div>
                        <p className="flex items-center gap-1.5 text-[10px] font-[family-name:var(--font-mono)] text-data-blue uppercase tracking-wider mb-2">
                          <TrendingDown className="w-3 h-3" />
                          Interest Rate vs Utilization
                        </p>
                        <ResponsiveContainer width="100%" height={160}>
                          <ComposedChart data={results.interest_snapshots.map((snap, i) => ({
                            step: snap.protocol || snap.asset || `Step ${i + 1}`,
                            utilization: (Number(snap.utilization ?? snap.utilization_rate ?? 0) * 100),
                            interestRate: (Number(snap.rate || snap.interest_rate || 0) * 100),
                          }))}>
                            <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.05)" />
                            <XAxis dataKey="step" tick={{ fill: "#555566", fontSize: 9 }} axisLine={false} tickLine={false} />
                            <YAxis yAxisId="left" tickFormatter={(v) => `${v.toFixed(0)}%`} tick={{ fill: "#555566", fontSize: 9 }} axisLine={false} tickLine={false} width={35} />
                            <YAxis yAxisId="right" orientation="right" tickFormatter={(v) => `${v.toFixed(1)}%`} tick={{ fill: "#555566", fontSize: 9 }} axisLine={false} tickLine={false} width={35} />
                            <Tooltip
                              contentStyle={{ background: "rgba(13,13,20,0.95)", border: "1px solid rgba(255,255,255,0.1)", borderRadius: 8, fontSize: 11, fontFamily: "JetBrains Mono" }}
                              labelStyle={{ color: "#888" }}
                            />
                            <Legend wrapperStyle={{ fontSize: 9 }} />
                            <Bar yAxisId="left" dataKey="utilization" fill="#05d5fa" name="Utilization %" radius={[3, 3, 0, 0]} opacity={0.6} />
                            <Line yAxisId="right" type="monotone" dataKey="interestRate" stroke="#ff2a6d" name="Interest Rate %" strokeWidth={2} dot={false} />
                          </ComposedChart>
                        </ResponsiveContainer>
                      </div>
                    )}

                    {/* New Simulation Features Summary */}
                    {(results.contagion_cascades > 0 || results.jit_events > 0 || results.mev_share_rebates > 0) && (
                      <div>
                        <p className="flex items-center gap-1.5 text-[10px] font-[family-name:var(--font-mono)] text-neon-purple uppercase tracking-wider mb-2">
                          <Bot className="w-3 h-3" />
                          Advanced Simulation Metrics
                        </p>
                        <div className="grid grid-cols-3 gap-2">
                          {results.contagion_cascades > 0 && (
                            <div className="rounded-lg border border-border bg-void-panel p-2 text-center">
                              <div className="text-crisis-red font-bold text-xs">{results.contagion_cascades}</div>
                              <div className="text-[9px] text-text-muted">Contagion Cascades</div>
                            </div>
                          )}
                          {results.jit_events > 0 && (
                            <div className="rounded-lg border border-border bg-void-panel p-2 text-center">
                              <div className="text-stability-green font-bold text-xs">{results.jit_events}</div>
                              <div className="text-[9px] text-text-muted">JIT Events</div>
                            </div>
                          )}
                          {results.mev_share_rebates > 0 && (
                            <div className="rounded-lg border border-border bg-void-panel p-2 text-center">
                              <div className="text-amber-warn font-bold text-xs">{results.mev_share_rebates.toFixed(4)}</div>
                              <div className="text-[9px] text-text-muted">MEV-Share Rebates</div>
                            </div>
                          )}
                        </div>
                      </div>
                    )}

                    {/* Governance Attack Results */}
                    {results.governance_attack_results?.length > 0 && (
                      <div>
                        <p className="flex items-center gap-1.5 text-[10px] font-[family-name:var(--font-mono)] text-crisis-red uppercase tracking-wider mb-2">
                          <Zap className="w-3 h-3" />
                          Governance Attack Vectors
                        </p>
                        <div className="max-h-40 overflow-auto rounded-lg border border-border bg-void-panel p-2 space-y-2">
                          {results.governance_attack_results.map((atk, i) => (
                            <div key={i} className="border-b border-white/5 pb-2 mb-1 last:border-0 last:pb-0 last:mb-0">
                              <div className="flex items-center gap-2 mb-1">
                                <span className={cn(
                                  "px-1.5 py-0.5 rounded text-[8px] font-bold uppercase",
                                  atk.severity === "critical" ? "bg-crisis-red/20 text-crisis-red" : "bg-amber-warn/20 text-amber-warn"
                                )}>{atk.severity}</span>
                                <span className="text-[10px] text-white font-bold font-[family-name:var(--font-mono)]">{atk.attack_type?.replace(/_/g, " ")}</span>
                              </div>
                              <p className="text-[9px] text-text-muted leading-relaxed">{atk.description}</p>
                              <div className="mt-1 flex flex-wrap gap-1.5 text-[8px] font-[family-name:var(--font-mono)]">
                                <span className="bg-white/5 px-1 py-0.5 rounded text-text-muted">Outcome: <span className="text-white">{atk.proposal_outcome}</span></span>
                                {atk.attack_cost_eth != null && <span className="bg-white/5 px-1 py-0.5 rounded text-text-muted">Cost: <span className="text-white">{atk.attack_cost_eth.toFixed(2)} ETH</span></span>}
                              </div>
                              {atk.mitigation_missing?.length > 0 && (
                                <div className="mt-1 text-[8px] text-text-muted">
                                  Missing: {atk.mitigation_missing.join(", ")}
                                </div>
                              )}
                            </div>
                          ))}
                        </div>
                      </div>
                    )}

                    {/* L2 Sequencer Downtime */}
                    {results.sequencer_downtime_events?.length > 0 && (
                      <div>
                        <p className="flex items-center gap-1.5 text-[10px] font-[family-name:var(--font-mono)] text-amber-warn uppercase tracking-wider mb-2">
                          <AlertTriangle className="w-3 h-3" />
                          L2 Sequencer Downtime
                        </p>
                        <div className="max-h-36 overflow-auto rounded-lg border border-border bg-void-panel p-2 space-y-2">
                          {results.sequencer_downtime_events.map((evt, i) => (
                            <div key={i} className="text-[10px] font-[family-name:var(--font-mono)] space-y-1">
                              <div className="flex items-center gap-2">
                                <span className={cn(
                                  "px-1.5 py-0.5 rounded text-[8px] font-bold uppercase",
                                  evt.severity === "critical" ? "bg-crisis-red/20 text-crisis-red" : "bg-amber-warn/20 text-amber-warn"
                                )}>{evt.severity}</span>
                                <span className="text-text-muted">Outage: <span className="text-white">{Math.round(evt.downtime_seconds / 60)}min</span></span>
                              </div>
                              <div className="grid grid-cols-2 gap-1.5 text-[9px]">
                                <div className="bg-white/5 px-1.5 py-1 rounded">
                                  <span className="text-text-muted">Queued TXs</span>
                                  <span className="block text-white font-bold">{evt.queued_transactions}</span>
                                </div>
                                <div className="bg-white/5 px-1.5 py-1 rounded">
                                  <span className="text-text-muted">Cascade Liquidations</span>
                                  <span className="block text-crisis-red font-bold">{evt.cascade_liquidations}</span>
                                </div>
                                <div className="bg-white/5 px-1.5 py-1 rounded col-span-2">
                                  <span className="text-text-muted">Est. Bad Debt (amplified)</span>
                                  <span className="block text-crisis-red font-bold">{evt.estimated_bad_debt?.toFixed(6)} ETH</span>
                                </div>
                              </div>
                            </div>
                          ))}
                        </div>
                      </div>
                    )}

                  </div>
                </div>
              )}

              {/* Detailed Analysis button */}
              <div className="border-t border-border px-4 py-2 flex justify-end">
                <button
                  onClick={() => setDetailOpen(true)}
                  className="px-3 py-1.5 rounded-lg text-[10px] font-bold font-[family-name:var(--font-mono)] uppercase tracking-wider border border-neon-purple/30 bg-neon-purple/10 text-neon-purple hover:bg-neon-purple/20 transition-colors"
                >
                  View Detailed Analysis
                </button>
              </div>
            </GlassPanel>
          </motion.div>
        )}
      </AnimatePresence>

      {/* Top-right info badge + Inspector */}
      <div className="absolute top-20 right-4 z-20 flex flex-col gap-2 items-end pointer-events-none">
        <div className="pointer-events-auto flex flex-col gap-2 items-end">
          <GlassPanel className="!p-3 flex items-center gap-3">
            <div className="flex items-center gap-1.5">
              <span className="relative flex h-2 w-2">
                <span className="animate-ping absolute h-full w-full rounded-full bg-stability-green opacity-75" />
                <span className="relative rounded-full h-2 w-2 bg-stability-green" />
              </span>
              <span className="text-[10px] font-[family-name:var(--font-mono)] text-text-muted uppercase tracking-wider">
                {topology
                  ? `${topology.nodes?.length ?? 0} protocols \u00b7 ${topology.edges?.length ?? 0} edges`
                  : "Loading..."}
              </span>
            </div>
          </GlassPanel>

          {/* Node Inspector */}
          <AnimatePresence>
            {selectedNode && (
              <motion.div
                initial={{ opacity: 0, x: 20 }}
                animate={{ opacity: 1, x: 0 }}
                exit={{ opacity: 0, x: 20 }}
                className="w-72"
              >
                <GlassPanel className="p-4 bg-void-panel border-white/10 backdrop-blur-2xl shadow-2xl relative overflow-hidden">
                  <div className="absolute top-0 left-0 w-full h-1 bg-gradient-to-r from-stability-green to-data-blue opacity-50" />
                  <div className="flex justify-between items-start mb-3">
                    <div>
                      <h3 className="text-sm font-bold text-white font-[family-name:var(--font-mono)]">
                        {selectedNode.name?.length > 25 ? selectedNode.name.slice(0, 25) + "..." : selectedNode.name}
                      </h3>
                      <span className="text-[10px] uppercase tracking-wider text-text-muted bg-white/5 px-1.5 py-0.5 rounded mt-1 inline-block">
                        {selectedNode.category || "Unknown"}
                      </span>
                    </div>
                    <button
                      onClick={() => setSelectedNode(null)}
                      className="text-text-muted hover:text-white transition-colors"
                    >
                      <X className="w-4 h-4" />
                    </button>
                  </div>

                  <div className="grid grid-cols-2 gap-3 text-xs mb-3">
                    <div className="p-2 rounded bg-white/[0.03] border border-white/[0.05]">
                      <span className="block text-[10px] text-text-muted uppercase">Tier</span>
                      <span className="block font-mono text-white font-bold">{selectedNode.tier || "N/A"}</span>
                    </div>
                    <div className="p-2 rounded bg-white/[0.03] border border-white/[0.05]">
                      <span className="block text-[10px] text-text-muted uppercase">Risk Score</span>
                      <span className={cn(
                        "block font-mono font-bold",
                        (selectedNode.risk_score ?? 0) > 0.6 ? "text-crisis-red"
                          : (selectedNode.risk_score ?? 0) > 0.3 ? "text-amber-warn"
                            : "text-stability-green"
                      )}>
                        {((selectedNode.risk_score ?? 0) * 100).toFixed(1)}%
                      </span>
                    </div>
                  </div>

                  <div className="border-t border-white/10 pt-3">
                    <div className="flex justify-between items-center">
                      <span className="text-[10px] text-text-muted uppercase tracking-wider">GNN Liquidation Risk</span>
                      <span className={cn(
                        "text-xs font-bold px-2 py-0.5 rounded border",
                        (selectedNode.gnn_risk_score ?? 0) >= 0.8
                          ? "bg-crisis-red/20 text-crisis-red border-crisis-red/30"
                          : (selectedNode.gnn_risk_score ?? 0) >= 0.4
                            ? "bg-amber-warn/20 text-amber-warn border-amber-warn/30"
                            : "bg-stability-green/20 text-stability-green border-stability-green/30"
                      )}>
                        {((selectedNode.gnn_risk_score ?? 0) * 100).toFixed(1)}%
                      </span>
                    </div>
                  </div>
                </GlassPanel>
              </motion.div>
            )}
          </AnimatePresence>
        </div>
      </div>

      {/* ── Detailed Analysis Modal ── */}
      <DetailedAnalysis
        open={detailOpen}
        onClose={() => {
          setDetailOpen(false);
          if (graphRef.current) graphRef.current.resumeRendering();
        }}
        results={results}
        tab="defi"
      />
    </div>
  );
}
