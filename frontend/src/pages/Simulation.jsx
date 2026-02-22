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
  FileText,
  RotateCcw,
  Square,
  ChevronDown,
  Check,
} from "lucide-react";
import { runSimulation, fetchTopology } from "../services/api";
import { preloadTopology } from "../services/topologyCache";
import GlassPanel from "../components/GlassPanel";
import MetricCard from "../components/MetricCard";
import NetworkGraph3D from "../components/NetworkGraph3D";
import DetailedAnalysis from "../components/DetailedAnalysis";
import { cn } from "../lib/utils";

/* ── Constants ── */

const SCENARIOS = {
  FLASH_LOAN_DRAIN: {
    label: "Flash Loan Drain Attack",
    description: "Massive flash loan exploiting oracle lag to drain pool liquidity",
    detailText: "Simulates uncollateralized flash loans exploiting oracle latency to drain AMM pool liquidity via slippage manipulation. A $50M loan tests maximum extraction against 2s oracle lag.",
    params: { flashLoanVolume: 50_000_000, oracleLagMs: 2000, enableLlmAttacker: false, attackType: "flash_loan_drain", poolLiquidity: 1e10 },
  },
  ORACLE_MANIPULATION: {
    label: "Oracle Manipulation",
    description: "Moderate loan size but extreme oracle latency enables price manipulation",
    detailText: "Exploits extreme oracle staleness (4.5s lag) to front-run price updates and manipulate AMM spot price before the reference catches up. Moderate loan size ($5M) tests precision over brute force.",
    params: { flashLoanVolume: 5_000_000, oracleLagMs: 4500, enableLlmAttacker: false, attackType: "oracle_manipulation", poolLiquidity: 1e10 },
  },
  HIGH_LIQUIDITY_POOL: {
    label: "High Liquidity Pool (Resilient)",
    description: "Deep liquidity absorbs attack with minimal slippage",
    detailText: "Stress-tests a resilient deep-liquidity pool where large swaps are absorbed with minimal slippage. Demonstrates how concentrated liquidity depth neutralises flash loan attacks.",
    params: { flashLoanVolume: 10_000_000, oracleLagMs: 200, enableLlmAttacker: false, attackType: "high_liquidity", poolLiquidity: 1e13 },
  },
  AGENTIC_WHALE_ATTACK: {
    label: "Agentic AI Whale Attack",
    description: "LLM-guided adversarial agent optimizes multi-round attack strategy",
    detailText: "LLM-guided adversarial agent optimises trade size, timing, and multi-round strategy across 10 attack rounds. Tests autonomous AI-driven exploit discovery against pool defences.",
    params: { flashLoanVolume: 25_000_000, oracleLagMs: 1500, enableLlmAttacker: true, llmRounds: 10, attackType: "agentic_whale", poolLiquidity: 5e10 },
  },
  MICRO_EXPLOIT: {
    label: "Micro Exploit (Sandwich)",
    description: "Small, fast sandwich attack exploiting tight oracle windows",
    detailText: "Small, fast sandwich attack exploiting tight 100ms oracle windows. Simulates MEV-style front-running and back-running to extract value from individual swaps.",
    params: { flashLoanVolume: 500_000, oracleLagMs: 100, enableLlmAttacker: false, attackType: "sandwich", poolLiquidity: 5e9 },
  },
  LIQUIDITY_DRAIN: {
    label: "Extreme Liquidity Drain",
    description: "Scaling attack to drain AMM pool depth",
    params: { flashLoanVolume: 100_000_000, poolLiquidity: 1e11 },
  }
};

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

function ScenarioDropdown({ value, onChange, scenarios }) {
  const [open, setOpen] = useState(false);
  const dropdownRef = useRef(null);

  useEffect(() => {
    const handler = (e) => {
      if (dropdownRef.current && !dropdownRef.current.contains(e.target)) setOpen(false);
    };
    document.addEventListener("mousedown", handler);
    return () => document.removeEventListener("mousedown", handler);
  }, []);

  const selectedLabel = value && scenarios[value] ? scenarios[value].label : null;

  return (
    <div className="space-y-1.5" ref={dropdownRef}>
      <span className="flex items-center gap-1.5 text-[10px] text-text-muted uppercase tracking-wider font-[family-name:var(--font-mono)]">
        <History className="w-3 h-3" />
        Presets
      </span>
      <div className="relative">
        <button
          type="button"
          onClick={() => setOpen((o) => !o)}
          className={cn(
            "w-full flex items-center justify-between gap-2 px-3 py-2.5 rounded-lg text-xs font-[family-name:var(--font-mono)] transition-all border outline-none",
            "bg-white/[0.04] backdrop-blur-sm",
            open
              ? "border-stability-green/50 shadow-[0_0_12px_rgba(0,255,157,0.08)]"
              : "border-white/10 hover:border-white/20"
          )}
        >
          <span className={selectedLabel ? "text-white" : "text-text-muted"}>
            {selectedLabel || "Select Scenario..."}
          </span>
          <ChevronDown
            className={cn(
              "w-3.5 h-3.5 text-text-muted transition-transform duration-200",
              open && "rotate-180 text-stability-green"
            )}
          />
        </button>

        <AnimatePresence>
          {open && (
            <motion.div
              initial={{ opacity: 0, y: -4, scale: 0.98 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              exit={{ opacity: 0, y: -4, scale: 0.98 }}
              transition={{ duration: 0.15 }}
              className="absolute z-50 mt-1.5 w-full rounded-lg border border-white/10 bg-[#0a0a14]/95 backdrop-blur-xl shadow-2xl shadow-black/50 overflow-hidden"
            >
              <div className="py-1 max-h-60 overflow-y-auto scrollbar-thin">
                {Object.entries(scenarios).map(([key, scenario]) => (
                  <button
                    key={key}
                    onClick={() => { onChange(key); setOpen(false); }}
                    className={cn(
                      "w-full flex items-center gap-2 px-3 py-2 text-xs font-[family-name:var(--font-mono)] text-left transition-colors",
                      value === key
                        ? "bg-stability-green/10 text-stability-green"
                        : "text-text-secondary hover:bg-white/[0.06] hover:text-white"
                    )}
                  >
                    {value === key && <Check className="w-3 h-3 text-stability-green shrink-0" />}
                    <span className={value === key ? "" : "pl-5"}>{scenario.label}</span>
                  </button>
                ))}
              </div>
            </motion.div>
          )}
        </AnimatePresence>
      </div>
    </div>
  );
}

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

  // -- Contagion cascade animation state --
  const [contagionActive, setContagionActive] = useState(false);
  const [contagionSet, setContagionSet] = useState(null);
  const [contagionLinks, setContagionLinks] = useState(null);
  const contagionTimerRef = useRef(null);

  // -- Stop contagion --
  const stopContagion = useCallback(() => {
    if (contagionTimerRef.current) {
      clearInterval(contagionTimerRef.current);
      contagionTimerRef.current = null;
    }
    setContagionActive(false);
    setContagionSet(null);
    setContagionLinks(null);
    if (graphRef.current) graphRef.current.zoomToFit(1000);
  }, []);

  /* ── Simulation-driven failure status map ─────────────────────────
     Maps each topology node to "Liquidated" / "At Risk" / "Safe"
     using the simulation severity metrics + GNN risk scores.
     Drives the graph colouring & contagion cascade animation.
     ─────────────────────────────────────────────────────────────── */
  const statusMap = useMemo(() => {
    if (!topology?.nodes || !results) return {};

    const nodes = topology.nodes;
    const map = {};

    // Severity factor from simulation results (0 → 1)
    const breachRate = Math.min(
      (results.total_breaches ?? 0) / Math.max(results.total_events ?? 1, 1),
      1,
    );
    const hasLiquidations = (results.total_liquidated ?? 0) > 0;
    const hasCascades = (results.contagion_cascades ?? 0) > 0;
    const slippageSeverity = Math.min((results.max_slippage ?? 0) / 30, 1);

    const severity = Math.min(
      breachRate * 0.3 +
      slippageSeverity * 0.3 +
      (hasLiquidations ? 0.2 : 0) +
      (hasCascades ? 0.2 : 0),
      1,
    );

    // Thresholds shift downward with severity (more nodes fail in a severe attack)
    const liquidationThreshold = Math.max(0.8 - severity * 0.4, 0.3);
    const atRiskThreshold = Math.max(0.4 - severity * 0.2, 0.15);

    for (const node of nodes) {
      const risk = node.gnn_risk_score ?? node.risk_score ?? 0;
      if (risk >= liquidationThreshold) {
        map[node.id] = "Liquidated";
      } else if (risk >= atRiskThreshold) {
        map[node.id] = "At Risk";
      } else {
        map[node.id] = "Safe";
      }
    }
    return map;
  }, [topology, results]);

  // -- DeFi simulation parameters --
  const [flashLoanVolume, setFlashLoanVolume] = useState(1_000_000);
  const [oracleLagMs, setOracleLagMs] = useState(500);
  const [enableLlmAttacker, setEnableLlmAttacker] = useState(false);
  const [llmRounds, setLlmRounds] = useState(5);
  const [poolPrice, setPoolPrice] = useState(2000);
  const [poolLiquidity, setPoolLiquidity] = useState(1e12);
  const [maxRows, setMaxRows] = useState(2_000); // 2K default — safe for RAM
  const [selectedScenario, setSelectedScenario] = useState("");
  const [attackType, setAttackType] = useState(null);
  const [detailOpen, setDetailOpen] = useState(false);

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
    if (s.params.attackType !== undefined) setAttackType(s.params.attackType);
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
        attackType,
        maxRows: maxRows || null, // 0 → null → use entire dataset
      });
      setPrevResults(results);
      setResults(res);
    } catch (e) {
      setError(e.message);
    } finally {
      setSimulating(false);
    }
  }, [flashLoanVolume, oracleLagMs, enableLlmAttacker, llmRounds, poolPrice, poolLiquidity, attackType, maxRows, results]);

  /* Chart data (slippage curve, IL) now computed only inside DetailedAnalysis */

  // -- Format helpers --
  const fmtVol = (v) => {
    if (v >= 1e9) return `$${(v / 1e9).toFixed(1)}B`;
    if (v >= 1e6) return `$${(v / 1e6).toFixed(1)}M`;
    return `$${v.toLocaleString()}`;
  };

  /* ═══════════════════════════════════════════════════════════════════
     BFS contagion cascade animation — dramatic node-to-node failure
     trace driven by simulation-derived statusMap.
     Ported from Simulation.jsx.bak — uses Liquidated/At Risk status
     instead of raw GNN thresholds for a more accurate failure
     propagation visualization.
     ═══════════════════════════════════════════════════════════════════ */
  const startContagion = useCallback(() => {
    if (!topology || !results) return;
    if (contagionTimerRef.current) clearInterval(contagionTimerRef.current);

    // Build adjacency from topology links (with edge info)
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

    // Collect all liquidated / at-risk node ids from the simulation statusMap
    const nodeArr = topology.nodes || [];
    const affected = new Set();
    for (const n of nodeArr) {
      const st = statusMap[n.id];
      if (st === "Liquidated" || st === "At Risk") affected.add(n.id);
    }
    // Fallback: if statusMap is empty pick top 10 by risk as seeds
    if (affected.size === 0) {
      const sorted = [...nodeArr].sort((a, b) =>
        (b.gnn_risk_score ?? b.risk_score ?? 0) - (a.gnn_risk_score ?? a.risk_score ?? 0)
      );
      for (let i = 0; i < Math.min(10, sorted.length); i++) affected.add(sorted[i].id);
    }

    // Find the trigger — highest risk "Liquidated" node that has edges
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

    // BFS from trigger through ALL nodes — traces contagion paths
    // even through safe intermediaries, but only expands further through
    // affected nodes (like the bak).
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

    // Add any affected nodes unreachable from trigger
    const unreached = [...affected].filter((id) => !visited.has(id));
    for (const id of unreached) {
      bfsOrder.push({ nodeId: id, parentId: null, linkKey: null });
    }

    // Build animation steps:
    // Each affected node gets its own dramatic step.
    // Safe intermediaries are batched in groups of 5.
    const steps = [];
    let safeBuffer = { nodes: [], links: [] };

    for (const entry of bfsOrder) {
      if (affected.has(entry.nodeId)) {
        // Flush any safe buffer first (as background context)
        if (safeBuffer.nodes.length > 0) {
          steps.push({ ...safeBuffer });
          safeBuffer = { nodes: [], links: [] };
        }
        // Each affected node gets its own step for dramatic reveal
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

    // Cap total steps to 50 (merge late steps)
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

    // Batch multiple BFS steps per tick for performance
    const STEPS_PER_TICK = 3;
    const TICK_INTERVAL = 1800;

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
  }, [topology, results, statusMap]);

  // Auto-start contagion when simulation results arrive
  useEffect(() => {
    if (results) startContagion();
    return () => {
      if (contagionTimerRef.current) clearInterval(contagionTimerRef.current);
    };
  }, [results, startContagion]);

  return (
    <div className="relative h-screen w-screen overflow-hidden pt-16 bg-void">
      {/* Background Graph */}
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
              statusMap={statusMap}
              contagionSet={contagionSet}
              contagionActive={contagionActive}
              width={dims.w}
              height={dims.h}
              onNodeClick={setSelectedNode}
              onBackgroundClick={() => setSelectedNode(null)}
            />
            {/* Contagion legend overlay */}
            {contagionActive && (
              <div className="absolute top-36 right-4 z-10 glass rounded-lg p-3 space-y-1.5 text-[10px] font-[family-name:var(--font-mono)]">
                <div className="text-text-muted uppercase tracking-wider font-bold mb-1">Contagion Cascade</div>
                <div className="flex items-center gap-2">
                  <span className="w-2.5 h-2.5 rounded-full bg-[#ff2a6d] inline-block" />
                  <span className="text-crisis-red">Liquidated</span>
                </div>
                <div className="flex items-center gap-2">
                  <span className="w-2.5 h-2.5 rounded-full bg-[#ff8c00] inline-block" />
                  <span className="text-amber-warn">At Risk</span>
                </div>
                <div className="flex items-center gap-2">
                  <span className="w-2.5 h-2.5 rounded-full bg-[#00e676] inline-block" />
                  <span className="text-text-muted">Safe</span>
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
                <ScenarioDropdown
                  value={selectedScenario}
                  onChange={applyScenario}
                  scenarios={SCENARIOS}
                />

                <div className="border-t border-border" />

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
              </motion.div>
            )}

            {tab === "agent" && (
              <motion.div key="agt" initial={{ opacity: 0, x: -10 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: 10 }} className="space-y-4">
                <Toggle
                  label="Agentic AI Attack"
                  checked={enableLlmAttacker}
                  onChange={setEnableLlmAttacker}
                  description="Enable LLM-guided adversarial whale alongside the simulation"
                />
                {enableLlmAttacker && (
                  <Slider
                    label="LLM Rounds"
                    value={llmRounds}
                    onChange={(v) => setLlmRounds(Math.round(v))}
                    min={1}
                    max={50}
                    step={1}
                    description="Number of agentic reasoning rounds for the AI attacker"
                  />
                )}
              </motion.div>
            )}

            {tab === "pool" && (
              <motion.div key="pol" initial={{ opacity: 0, x: -10 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: 10 }} className="space-y-4">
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
                <div className="space-y-3 pt-3">
                  <span className="text-[10px] text-text-muted uppercase tracking-wider font-mono">Dataset Sampling</span>
                  <div className="grid grid-cols-4 gap-1.5">
                    {[
                      { label: "1K", value: 1_000, desc: "~5s" },
                      { label: "2K", value: 2_000, desc: "~10s" },
                      { label: "5K", value: 5_000, desc: "~20s" },
                      { label: "10K", value: 10_000, desc: "~45s" },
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
                </div>
              </motion.div>
            )}
          </AnimatePresence>

          <div className="border-t border-white/5 pt-4" />

          <div className="glass rounded-lg p-3 text-[11px] text-text-muted">
            <span className="text-crisis-red font-bold">
              {selectedScenario && SCENARIOS[selectedScenario]
                ? SCENARIOS[selectedScenario].label + ":"
                : "Flash Loan Attack:"}
            </span>{" "}
            {selectedScenario && SCENARIOS[selectedScenario]?.detailText
              ? SCENARIOS[selectedScenario].detailText
              : "Simulates uncollateralized flash loans exploiting oracle latency to drain AMM pool liquidity via slippage manipulation."}
          </div>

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
          <motion.div
            initial={{ y: 100, opacity: 0 }}
            animate={{ y: 0, opacity: 1 }}
            exit={{ y: 100, opacity: 0 }}
            transition={{ type: "spring", damping: 25 }}
            className="absolute bottom-4 left-88 right-4 z-20"
          >
            <GlassPanel className="!p-0 overflow-hidden max-h-[340px] overflow-y-auto scrollbar-thin">
              {results.liquidation_triggered && (
                <div className="border-b border-crisis-red/30 px-4 py-2 flex items-center gap-2 bg-crisis-red/10">
                  <AlertTriangle className="h-3.5 w-3.5 text-crisis-red" />
                  <span className="text-[11px] font-mono text-crisis-red font-bold uppercase tracking-wider">
                    Liquidation Cascade Triggered
                  </span>
                  <span className="text-[10px] text-crisis-red/70 font-mono">
                    &mdash; {results.total_liquidated} protocols liquidated
                  </span>
                </div>
              )}

              <div className="px-4 py-3 flex items-center gap-3 flex-wrap">
                {/* 4 Core KPI cards */}
                <div className="grid grid-cols-5 gap-2 flex-1 min-w-[500px]">
                  <div className={(results.time_to_drain ?? 0) < 5 ? 'ring-1 ring-amber-warn/60 animate-pulse rounded-xl' : ''}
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
                    color={results.max_slippage > 5 ? "text-crisis-red" : "text-stability-green"}
                  />
                  <MetricCard
                    label="Liquidations"
                    value={(results.total_liquidated ?? 0).toLocaleString()}
                    delta={prevResults ? (results.total_liquidated - (prevResults.total_liquidated ?? 0)) : 0}
                    reversed={true}
                    color={results.total_liquidated > 0 ? "text-crisis-red" : "text-stability-green"}
                  />
                  <MetricCard
                    label="Breaches"
                    value={(results.total_breaches ?? 0).toLocaleString()}
                    delta={prevResults ? (results.total_breaches - (prevResults.total_breaches ?? 0)) : 0}
                    reversed={true}
                    color="text-amber-warn"
                  />
                  <MetricCard
                    label="\uD83D\uDCB8 Value Lost"
                    value={(() => {
                      const v = results.total_value_lost ?? 0;
                      if (v >= 1_000_000) return `$${(v / 1_000_000).toFixed(2)}M`;
                      if (v >= 1_000) return `$${(v / 1_000).toFixed(1)}K`;
                      return `$${v.toFixed(2)}`;
                    })()}
                    delta={prevResults ? (results.total_value_lost - (prevResults.total_value_lost ?? 0)) : 0}
                    reversed={true}
                    prefix=""
                    suffix=""
                    color={(results.total_value_lost ?? 0) > 0 ? "text-crisis-red" : "text-stability-green"}
                  />
                </div>

                <div className="flex items-center gap-2 shrink-0 ml-auto">
                  <button
                    onClick={contagionActive ? stopContagion : startContagion}
                    className={cn(
                      "flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-[10px] font-bold font-mono uppercase tracking-wider border transition-colors whitespace-nowrap",
                      contagionActive
                        ? "border-crisis-red/40 bg-crisis-red/15 text-crisis-red hover:bg-crisis-red/25"
                        : "border-crisis-red/25 bg-crisis-red/10 text-crisis-red hover:bg-crisis-red/20"
                    )}
                  >
                    {contagionActive ? <Square className="h-3 w-3 fill-crisis-red" /> : <RotateCcw className="h-3 w-3" />}
                    {contagionActive ? "Stop" : "Replay"}
                  </button>
                  <button
                    onClick={() => setDetailOpen(true)}
                    className="flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-[10px] font-bold font-mono uppercase tracking-wider border border-neon-purple/30 bg-neon-purple/10 text-neon-purple hover:bg-neon-purple/20 transition-colors whitespace-nowrap"
                  >
                    <Settings className="h-3 w-3" />
                    Detailed Analysis
                  </button>
                </div>
              </div>

              {(results.llm_attacker_results?.length > 0 || results.llm_agent_rounds?.length > 0) && (
                <div className="px-4 pb-3 border-t border-border/50">
                  <p className="flex items-center gap-1.5 text-[10px] font-mono text-crisis-red uppercase tracking-wider pt-2 pb-1.5">
                    <Zap className="w-3 h-3" />
                    Predicted Transactions — Cascading Failure Amplifiers
                  </p>
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                    {results.llm_attacker_results?.length > 0 && (
                      <div>
                        <p className="text-[9px] font-mono text-neon-purple uppercase tracking-wider mb-1 flex items-center gap-1">
                          <Bot className="w-2.5 h-2.5" />
                          Agentic Attacker — {results.llm_attacker_results.length} exploits
                        </p>
                        <div className="max-h-[110px] overflow-auto rounded-lg border border-crisis-red/20 bg-crisis-red/[0.03] p-2 space-y-1 scrollbar-thin">
                          {results.llm_attacker_results.map((round, i) => (
                            <div key={i} className="flex items-start gap-2 text-[10px] font-[family-name:var(--font-mono)]">
                              <span className="text-crisis-red shrink-0 font-bold">#{round.round ?? i + 1}</span>
                              <span className="text-text-secondary flex-1 min-w-0">
                                {round.error
                                  ? <span className="text-amber-warn">{round.error}</span>
                                  : <>
                                    <span className={`font-bold ${round.liquidated ? "text-crisis-red" : "text-white"}`}>
                                      {round.liquidated ? "EXPLOITED" : round.breach ? "BREACH" : "BLOCKED"}
                                    </span>
                                    {round.slippage_pct != null && <span className="text-crisis-red ml-1">{`↑${Number(round.slippage_pct).toFixed(1)}%`}</span>}
                                    {round.loan_amount != null && <span className="text-amber-warn ml-1">{`$${Number(round.loan_amount) >= 1e9 ? (Number(round.loan_amount) / 1e9).toFixed(1) + "B" : (Number(round.loan_amount) / 1e6).toFixed(0) + "M"}`}</span>}
                                    {round.gas_used != null && round.gas_used > 0 && <span className="text-text-muted ml-1">{`${Number(round.gas_used).toLocaleString()} gas`}</span>}
                                  </>
                                }
                              </span>
                            </div>
                          ))}
                        </div>
                      </div>
                    )}
                    {results.llm_agent_rounds?.length > 0 && (
                      <div>
                        <p className="text-[9px] font-mono text-amber-warn uppercase tracking-wider mb-1 flex items-center gap-1">
                          <Bot className="w-2.5 h-2.5" />
                          Institutional Agent — {results.llm_agent_rounds.length} predicted orders
                        </p>
                        <div className="max-h-[110px] overflow-auto rounded-lg border border-amber-warn/20 bg-amber-warn/[0.03] p-2 space-y-1 scrollbar-thin">
                          {results.llm_agent_rounds.map((round, i) => (
                            <div key={i} className="flex items-start gap-2 text-[10px] font-mono">
                              <span className="text-amber-warn shrink-0 font-bold">R{i + 1}</span>
                              <span className="text-text-secondary flex-1 min-w-0 font-bold text-white">
                                {round.action || "Order"}
                              </span>
                            </div>
                          ))}
                        </div>
                      </div>
                    )}
                  </div>
                </div>
              )}
            </GlassPanel>
          </motion.div>
        )}
      </AnimatePresence>

      {/* Node Inspector */}
      <AnimatePresence>
        {selectedNode && (
          <motion.div initial={{ opacity: 0, x: 20 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: 20 }} className="absolute top-20 right-4 w-72 z-30">
            <GlassPanel className="p-4 relative">
              <div className="absolute top-0 left-0 w-full h-1 bg-gradient-to-r from-stability-green to-data-blue" />
              <div className="flex justify-between items-start mb-3">
                <div>
                  <h3 className="text-sm font-bold text-white font-mono">{selectedNode.name}</h3>
                  <span className="text-[10px] text-text-muted uppercase bg-white/5 px-1.5 py-0.5 rounded">{selectedNode.category}</span>
                </div>
                <button onClick={() => setSelectedNode(null)} className="text-text-muted hover:text-white"><X className="w-4 h-4" /></button>
              </div>
              <div className="grid grid-cols-2 gap-3 text-xs">
                <div className="p-2 rounded bg-white/[0.03] border border-white/[0.05]">
                  <span className="block text-[10px] text-text-muted uppercase">Risk Score</span>
                  <span className={cn("block font-mono font-bold", (selectedNode.risk_score ?? 0) > 0.6 ? "text-crisis-red" : "text-stability-green")}>
                    {((selectedNode.risk_score ?? 0) * 100).toFixed(1)}%
                  </span>
                </div>
                <div className="p-2 rounded bg-white/[0.03] border border-white/[0.05]">
                  <span className="block text-[10px] text-text-muted uppercase">GNN Liquidation</span>
                  <span className={cn("block font-mono font-bold", (selectedNode.gnn_risk_score ?? 0) > 0.6 ? "text-crisis-red" : "text-stability-green")}>
                    {((selectedNode.gnn_risk_score ?? 0) * 100).toFixed(1)}%
                  </span>
                </div>
              </div>
            </GlassPanel>
          </motion.div>
        )}
      </AnimatePresence>

      <DetailedAnalysis
        open={detailOpen}
        onClose={() => setDetailOpen(false)}
        results={results}
        tab="defi"
      />
    </div>
  );
}
