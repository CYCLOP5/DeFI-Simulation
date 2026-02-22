import { useState, useEffect, useRef } from "react";
import { motion, useScroll, useTransform, AnimatePresence } from "framer-motion";
import { Link } from "react-router-dom";
import FeatureCard from "../components/FeatureCard";
import SplashScreen from "../components/SplashScreen";
import {
  Network,
  BrainCircuit,
  Gamepad2,
  CloudLightning,
  ArrowRight,
  Shield,
  Zap,
  TrendingDown,
  AlertTriangle,
  Terminal,
  GitBranch,
  ShieldCheck,
  Lock,
  FileText,
  MessageSquare,
  Blocks,
} from "lucide-react";
import HeroGlobe from "../components/HeroGlobe";
import Footer from "../components/Footer";
import LaserFlowBoxExample from "../components/LaserFlowBoxExample";

/* ── Fade-up animation wrapper ──────────────────────────────────── */
function FadeUp({ children, delay = 0, className = "" }) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 30 }}
      whileInView={{ opacity: 1, y: 0 }}
      viewport={{ once: true, margin: "-80px" }}
      transition={{ duration: 0.7, delay, ease: [0.22, 1, 0.36, 1] }}
      className={className}
    >
      {children}
    </motion.div>
  );
}

/* ── Telemetry Ticker Data ──────────────────────────────────────── */
const TICKER_DATA = [
  { label: "TIME-TO-DRAIN", value: "14s", color: "text-crisis-red" },
  { label: "SLIPPAGE", value: "0.84%", color: "text-crisis-red" },
  { label: "LIQ DEPTH", value: "$2.4M", color: "text-stability-green" },
  { label: "GAS SPIKE", value: "847 gwei", color: "text-amber-warn" },
  { label: "CONTAGION", value: "0.91", color: "text-crisis-red" },
  { label: "MONTE CARLO", value: "10,000 sims", color: "text-stability-green" },
  { label: "PNA DIM", value: "13-d", color: "text-data-blue" },
  { label: "RUST ENGINE", value: "<2s", color: "text-stability-green" },
];

/* ── Live Risk Feed Data ────────────────────────────────────────── */
const RISK_FEED = [
  { protocol: "Lido", risk: 0.94, trend: [40, 55, 48, 72, 80, 94], severity: "CRITICAL" },
  { protocol: "Optimism Bridge", risk: 0.87, trend: [30, 42, 55, 60, 75, 87], severity: "HIGH" },
  { protocol: "MakerDAO", risk: 0.82, trend: [25, 35, 50, 60, 70, 82], severity: "HIGH" },
  { protocol: "Aave V3", risk: 0.79, trend: [20, 30, 45, 55, 65, 79], severity: "ELEVATED" },
  { protocol: "Compound", risk: 0.71, trend: [15, 25, 35, 50, 60, 71], severity: "ELEVATED" },
];

/* ── Mini Sparkline SVG ─────────────────────────────────────────── */
function Sparkline({ data, color = "#FF2A6D", width = 64, height = 20 }) {
  const max = Math.max(...data);
  const min = Math.min(...data);
  const range = max - min || 1;
  const points = data
    .map((v, i) => `${(i / (data.length - 1)) * width},${height - ((v - min) / range) * height}`)
    .join(" ");
  return (
    <svg width={width} height={height} viewBox={`0 0 ${width} ${height}`} className="opacity-80">
      <polyline
        points={points}
        fill="none"
        stroke={color}
        strokeWidth="1.5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

/* ── Rust Code Snippet SVG Art ──────────────────────────────────── */
function RustCodeArt() {
  return (
    <div className="font-[family-name:var(--font-mono)] text-[10px] leading-[1.6] text-stability-green/60 select-none">
      <div><span className="text-neon-purple/60">fn</span> <span className="text-stability-green/80">simulate_swap</span>{"("}</div>
      <div>  pool: <span className="text-data-blue/60">&Pool</span>,</div>
      <div>  amount: <span className="text-data-blue/60">f64</span>,</div>
      <div>{") -> "}<span className="text-data-blue/60">SwapResult</span> {"{"}</div>
      <div>  <span className="text-neon-purple/60">let</span> slippage = pool</div>
      <div>    .compute_impact(amount);</div>
      <div>  <span className="text-neon-purple/60">let</span> drain_time =</div>
      <div>    monte_carlo::<span className="text-crisis-red/60">run</span>(</div>
      <div>      <span className="text-amber-warn/60">10_000</span>, pool</div>
      <div>    );</div>
      <div>{"}"}</div>
    </div>
  );
}

/* ── GNN Architecture Art ───────────────────────────────────────── */
function GNNArt() {
  return (
    <svg width="120" height="80" viewBox="0 0 120 80" className="opacity-60">
      {/* Nodes */}
      <circle cx="30" cy="20" r="6" fill="none" stroke="#00E676" strokeWidth="1" />
      <circle cx="60" cy="15" r="6" fill="none" stroke="#00E676" strokeWidth="1" />
      <circle cx="90" cy="25" r="6" fill="none" stroke="#FF2A6D" strokeWidth="1" />
      <circle cx="20" cy="50" r="6" fill="none" stroke="#32e0c4" strokeWidth="1" />
      <circle cx="55" cy="55" r="6" fill="none" stroke="#FF2A6D" strokeWidth="1" />
      <circle cx="85" cy="60" r="6" fill="none" stroke="#00E676" strokeWidth="1" />
      <circle cx="45" cy="75" r="5" fill="none" stroke="#b24bf3" strokeWidth="1" />
      {/* Edges */}
      <line x1="30" y1="20" x2="60" y2="15" stroke="#00E676" strokeWidth="0.5" opacity="0.4" />
      <line x1="60" y1="15" x2="90" y2="25" stroke="#FF2A6D" strokeWidth="0.5" opacity="0.4" />
      <line x1="30" y1="20" x2="20" y2="50" stroke="#32e0c4" strokeWidth="0.5" opacity="0.4" />
      <line x1="60" y1="15" x2="55" y2="55" stroke="#FF2A6D" strokeWidth="0.5" opacity="0.4" />
      <line x1="20" y1="50" x2="55" y2="55" stroke="#b24bf3" strokeWidth="0.5" opacity="0.4" />
      <line x1="55" y1="55" x2="85" y2="60" stroke="#00E676" strokeWidth="0.5" opacity="0.4" />
      <line x1="20" y1="50" x2="45" y2="75" stroke="#b24bf3" strokeWidth="0.5" opacity="0.4" />
      <line x1="90" y1="25" x2="85" y2="60" stroke="#00E676" strokeWidth="0.5" opacity="0.4" />
    </svg>
  );
}

/* ── Adversarial Pattern Art ────────────────────────────────────── */
function AdversarialArt() {
  return (
    <svg width="120" height="80" viewBox="0 0 120 80" className="opacity-60">
      {/* Attack vectors */}
      <path d="M10 40 L50 20 L90 40 L50 60 Z" fill="none" stroke="#FF2A6D" strokeWidth="0.8" opacity="0.5" />
      <path d="M30 40 L50 30 L70 40 L50 50 Z" fill="none" stroke="#FF2A6D" strokeWidth="0.8" opacity="0.8" />
      {/* Impact dots */}
      <circle cx="50" cy="40" r="3" fill="#FF2A6D" opacity="0.6" />
      <circle cx="20" cy="35" r="1.5" fill="#b24bf3" opacity="0.5" />
      <circle cx="80" cy="45" r="1.5" fill="#b24bf3" opacity="0.5" />
      <circle cx="50" cy="15" r="1.5" fill="#ffaa00" opacity="0.5" />
      <circle cx="50" cy="65" r="1.5" fill="#ffaa00" opacity="0.5" />
      {/* Disruption lines */}
      <line x1="50" y1="40" x2="110" y2="10" stroke="#FF2A6D" strokeWidth="0.4" strokeDasharray="3 3" opacity="0.4" />
      <line x1="50" y1="40" x2="110" y2="70" stroke="#FF2A6D" strokeWidth="0.4" strokeDasharray="3 3" opacity="0.4" />
      <line x1="50" y1="40" x2="5" y2="10" stroke="#b24bf3" strokeWidth="0.4" strokeDasharray="3 3" opacity="0.3" />
    </svg>
  );
}

/* ── Compliance Bar Chart Art ───────────────────────────────────── */
function ComplianceArt() {
  const bars = [35, 55, 72, 48, 85, 60, 40];
  return (
    <svg width="120" height="60" viewBox="0 0 120 60" className="opacity-60">
      {bars.map((h, i) => (
        <rect
          key={i}
          x={i * 17 + 2}
          y={60 - h * 0.7}
          width="10"
          height={h * 0.7}
          rx="1"
          fill={h > 70 ? "#FF2A6D" : h > 50 ? "#ffaa00" : "#00E676"}
          opacity="0.6"
        />
      ))}
    </svg>
  );
}

/* ── Bento Pillar Card ──────────────────────────────────────────── */
function PillarCard({ icon: Icon, title, subtitle, description, borderClass, art, delay = 0 }) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 30 }}
      whileInView={{ opacity: 1, y: 0 }}
      viewport={{ once: true, margin: "-60px" }}
      transition={{ duration: 0.6, delay }}
      whileHover={{ y: -4, boxShadow: "0 8px 32px rgba(21, 228, 140, 0.10), 0 2px 12px rgba(21, 228, 140, 0.06)", transition: { duration: 0.2 } }}
      className={`glass rounded-xl p-5 ${borderClass} transition-all duration-300 cursor-default flex flex-col justify-between min-h-[280px]`}
    >
      <div>
        <div className="flex items-center justify-between mb-4">
          <div className="flex items-center gap-3">
            <Icon className="h-5 w-5 opacity-70" />
            <div>
              <h3 className="font-[family-name:var(--font-display)] text-sm font-semibold tracking-wide uppercase">
                {title}
              </h3>
              <span className="font-[family-name:var(--font-mono)] text-[10px] text-text-muted uppercase tracking-widest">
                {subtitle}
              </span>
            </div>
          </div>
        </div>
        <p className="text-xs text-text-secondary leading-relaxed mb-4">{description}</p>
      </div>
      <div className="mt-auto pt-3 border-t border-white/5">
        {art}
      </div>
    </motion.div>
  );
}

/* ═══════════════════════════════════════════════════════════════════
   LANDING PAGE
   ═══════════════════════════════════════════════════════════════════ */
export default function Landing() {
  const heroRef = useRef(null);
  const { scrollYProgress } = useScroll({
    target: heroRef,
    offset: ["start start", "end start"],
  });

  const scrollToStats = () => {
    const el = document.getElementById("stats-section");
    if (el) el.scrollIntoView({ behavior: "smooth" });
  };

  const globeY = useTransform(scrollYProgress, [0, 1], [0, 150]);
  const globeOpacity = useTransform(scrollYProgress, [0, 0.7], [1, 0]);
  const textY = useTransform(scrollYProgress, [0, 1], [0, -60]);

  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const timer = setTimeout(() => setLoading(false), 5000);
    return () => clearTimeout(timer);
  }, []);

  // Animate counter for risk score
  const [tickerOffset, setTickerOffset] = useState(0);
  useEffect(() => {
    const interval = setInterval(() => {
      setTickerOffset((prev) => prev + 1);
    }, 3000);
    return () => clearInterval(interval);
  }, []);

  return (
    <>
      {/* Grain overlay */}
      <div className="grain-overlay" />

      <AnimatePresence>
        {loading && <SplashScreen key="splash" />}
      </AnimatePresence>

      {/* ═══ HERO — COMMAND CENTER ══════════════════════════════════ */}
      <section
        ref={heroRef}
        className="relative flex min-h-screen items-center overflow-hidden"
      >
        {/* 3D Globe background — pushed to the right */}
        <motion.div
          style={{ y: globeY, opacity: globeOpacity }}
          className="absolute right-[-0%] top-1/2 -translate-y-1/2 pointer-events-none"
        >
          {/* <HeroGlobe className="h-[700px] w-[800px] opacity-50" /> */}
          <LaserFlowBoxExample />
        </motion.div>

        {/* Radial overlay */}
        <div className="absolute inset-0 hero-radial-overlay" />

        {/* Scanline effect */}
        <div className="absolute inset-0 scanline pointer-events-none" />

        {/* Left-aligned text content */}
        <motion.div
          style={{ y: textY }}
          className="relative z-10 mx-auto w-full max-w-7xl px-6 lg:px-12"
        >
          <div className="max-w-2xl">
            {/* System Status Tag */}
            <motion.div
              initial={{ opacity: 0, x: -20 }}
              animate={{ opacity: 1, x: 0 }}
              transition={{ duration: 0.6, delay: 0.2 }}
              className="inline-flex items-center gap-2 rounded-full border border-crisis-red/20 bg-crisis-red/5 px-4 py-1.5 mb-6"
            >
              <span className="relative flex h-2 w-2">
                <span className="animate-ping absolute h-full w-full rounded-full bg-crisis-red opacity-75" />
                <span className="relative rounded-full h-2 w-2 bg-crisis-red" />
              </span>
              <span className="text-[10px] font-[family-name:var(--font-mono)] text-crisis-red tracking-[0.2em] uppercase">
                DeFi Risk Intelligence
              </span>
            </motion.div>

            {/* Main Heading */}
            <motion.h1
              initial={{ opacity: 0, y: 40 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.8, delay: 0.3, ease: [0.22, 1, 0.36, 1] }}
              className="font-[family-name:var(--font-display)] text-5xl sm:text-7xl lg:text-8xl font-bold leading-[0.92] tracking-tight"
            >
              <span className="block text-text-primary">REDLINE:</span>
              <span className="block mt-2">
                <span style={{ color: '#15e48c' }}>
                  Controlled Crash
                </span>
              </span>
              <span className="block mt-1">
                <span style={{ color: '#15e48c' }}>
                  Simulations
                </span>
              </span>
            </motion.h1>

            {/* Sub */}
            <motion.p
              initial={{ opacity: 0, y: 20 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.7, delay: 0.6 }}
              className="mt-8 max-w-xl text-base text-text-secondary leading-relaxed"
            >
              Map the invisible fault-lines in DeFi protocols.
              Simulate flash loan attacks across{" "}
              <span className="text-stability-green font-medium">smart contracts</span>,
              predict liquidation cascades with{" "}
              <span className="text-data-blue font-medium">Graph Neural Networks</span>,
              and stress-test with{" "}
              <span className="text-crisis-red font-medium">Agentic AI</span> adversaries.
            </motion.p>

            {/* CTAs */}
            <motion.div
              initial={{ opacity: 0, y: 20 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.6, delay: 0.8 }}
              className="mt-10 flex flex-col sm:flex-row items-start gap-4"
            >
              <Link
                to="/simulation"
                className="group flex items-center gap-3 rounded-lg bg-crisis-red px-7 py-3.5 text-xs font-bold text-white uppercase tracking-[0.15em] shadow-lg shadow-crisis-red/20 hover:shadow-crisis-red/40 transition-all hover:scale-[1.03]"
              >
                <Terminal className="h-4 w-4" />
                Enter Mission Control
                <ArrowRight className="h-4 w-4 transition-transform group-hover:translate-x-1" />
              </Link>
              <Link
                to="/simulation"
                className="group flex items-center gap-3 rounded-lg border border-stability-green/30 bg-stability-green/5 px-7 py-3.5 text-xs font-bold text-stability-green uppercase tracking-[0.15em] hover:bg-stability-green/10 hover:border-stability-green/50 transition-all hover:scale-[1.03]"
              >
                <Zap className="h-4 w-4" />
                Initiate Stress Lap
              </Link>
            </motion.div>
          </div>
        </motion.div>

        {/* Telemetry Ticker — pinned to bottom of hero */}
        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          transition={{ delay: 1.2 }}
          className="absolute bottom-0 left-0 right-0 border-t border-b border-white/[0.06] bg-void-light/60 backdrop-blur-md overflow-hidden"
        >
          <div className="animate-ticker-fast flex whitespace-nowrap py-2.5">
            {[...TICKER_DATA, ...TICKER_DATA].map((item, i) => (
              <div key={i} className="flex items-center gap-2 mx-6">
                <span className="text-[10px] font-[family-name:var(--font-mono)] text-text-muted tracking-[0.15em] uppercase">
                  {item.label}
                </span>
                <span className={`text-xs font-[family-name:var(--font-mono)] font-semibold ${item.color}`}>
                  {item.value}
                </span>
                <span className="text-white/10">│</span>
              </div>
            ))}
          </div>
        </motion.div>
      </section>

      {/* ═══ STATS BAR ═════════════════════════════════════════════ */}
      <section id="stats-section" className="relative border-b border-white/[0.06] bg-void-light/50">
        <div className="mx-auto grid max-w-7xl grid-cols-2 md:grid-cols-4 divide-x divide-white/[0.06]">
          {[
            { value: "4,500+", label: "DeFi Protocols", icon: Shield, color: "text-stability-green" },
            { value: "$1T+", label: "TVL Modeled", icon: TrendingDown, color: "text-crisis-red" },
            { value: "13-dim", label: "GNN Feature Space", icon: BrainCircuit, color: "text-data-blue" },
            { value: "<1s", label: "Rust Simulation", icon: Zap, color: "text-stability-green" },
          ].map(({ value, label, icon: Icon, color }, i) => (
            <FadeUp key={label} delay={i * 0.1}>
              <div className="flex flex-col items-center gap-2 p-8 md:p-10 text-center">
                <Icon className="h-4 w-4 text-text-muted mb-1" />
                <span className={`text-3xl font-bold font-[family-name:var(--font-mono)] tracking-tight ${color}`}>
                  {value}
                </span>
                <span className="text-[10px] text-text-muted uppercase tracking-[0.15em] font-[family-name:var(--font-mono)]">
                  {label}
                </span>
              </div>
            </FadeUp>
          ))}
        </div>
      </section>

      {/* ═══ FOUR PILLARS — BENTO GRID ═════════════════════════════ */}
      <section className="relative py-24 px-6 lg:px-12 flex justify-center items-center overflow-hidden min-h-screen">

        {/* 1. Background Layer: The Globe */}
        <div className="absolute inset-0 flex items-center justify-center pointer-events-none z-0">
          <motion.div
            initial={{ opacity: 0, scale: 0.8 }}
            whileInView={{ opacity: 0.4, scale: 1 }} /* Reduced opacity slightly for better card readability */
            transition={{ duration: 1.5 }}
          >
            <HeroGlobe className="h-[800px] w-[900px]" />
          </motion.div>

          {/* Optional: Add a subtle radial gradient overlay to fade the globe edges into the background */}
          <div className="absolute inset-0 pillars-radial-overlay opacity-60" />
        </div>

        {/* 2. Foreground Layer: Feature Cards */}
        <div className="relative z-10 mx-auto max-w-7xl">
          <FadeUp>
            <p className="text-[10px] font-[family-name:var(--font-mono)] uppercase tracking-[0.3em] text-stability-green mb-3">
              Engine Modules
            </p>
          </FadeUp>

          <FadeUp delay={0.1}>
            <h2 className="font-[family-name:var(--font-display)] text-4xl sm:text-5xl font-bold mb-14 leading-tight">
              Four Pillars of
              <br />
              <span className="text-transparent bg-clip-text bg-gradient-to-r from-stability-green to-data-blue">
                DeFi Intelligence
              </span>
            </h2>
          </FadeUp>

          <div className="grid gap-4 sm:grid-cols-2">
            <PillarCard
              icon={Network}
              title="Flash Loan Engine"
              subtitle="Rust"
              description="Dual-layer simulation of uncollateralized flash loans exploiting oracle latency to drain AMM pool liquidity via slippage manipulation."
              borderClass="glow-border-green"
              art={<RustCodeArt />}
              delay={0}
            />
            {/* ... other PillarCards ... */}
            <PillarCard
              icon={GitBranch}
              title="Graph Neural Network"
              subtitle="ST-GNN"
              description="Edge-aware PNA with 13-dimensional features across the DeFi protocol topology. Predicts liquidation risk scores from on-chain signals."
              borderClass="glow-border-blue"
              art={<GNNArt />}
              delay={0.1}
            />
            <PillarCard
              icon={Gamepad2}
              title="Agentic AI Attacker"
              subtitle="AI"
              description="LLM-guided adversarial whale that optimizes multi-round attack strategy — trade sizing, timing, and MEV extraction across DeFi protocols."
              borderClass="glow-border-purple"
              art={<AdversarialArt />}
              delay={0.2}
            />
            <PillarCard
              icon={CloudLightning}
              title="AMM Slippage Simulator"
              subtitle="Rust"
              description="Rust-powered AMM pool engine computing impermanent loss, slippage curves, and liquidation cascades under adversarial conditions."
              borderClass="glow-border-red"
              art={<ComplianceArt />}
              delay={0.3}
            />
            <FeatureCard
              icon={ShieldCheck}
              title="Credit Scoring Engine"
              subtitle="Solidity"
              description="Dynamic 4-component credit scoring (repayment, collateral, exposure, interaction) with 7 tiers from AAA to C — both off-chain and on-chain via Solidity."
              color="green"
              delay={0.4}
            />
            <FeatureCard
              icon={AlertTriangle}
              title="Fraud Detection AI"
              subtitle="ML"
              description="5-pattern detection engine: wash trading (Shannon entropy), oracle manipulation (z-score), flash loan attacks, liquidity poisoning, and pump-dump schemes."
              color="red"
              delay={0.5}
            />
            <FeatureCard
              icon={Lock}
              title="Zero-Knowledge Proofs"
              subtitle="ZK-SNARK"
              description="Groth16 ZK proofs for private order commitments and credit tier privacy — Poseidon hash, Circom circuits, and on-chain verification."
              color="purple"
              delay={0.6}
            />
            <FeatureCard
              icon={Blocks}
              title="Smart Contract Suite"
              subtitle="EVM"
              description="11 Solidity contracts: lending pools, perpetual futures, options vaults (Black-Scholes), governance DAO, identity registry with 8 RBAC roles."
              color="blue"
              delay={0.7}
            />
            <FeatureCard
              icon={FileText}
              title="AI Audit Reports"
              subtitle="LLM"
              description="Institutional-grade PDF audit reports with themed layout, 11 sections, and LLM-powered AI Insight commentary alongside companion Markdown."
              color="green"
              delay={0.8}
            />
            <FeatureCard
              icon={MessageSquare}
              title="AI Chat Assistant"
              subtitle="RAG"
              description="LLM-powered DeFi risk analysis assistant that contextualises simulation results, explains contagion pathways, and answers protocol-specific queries."
              color="blue"
              delay={0.9}
            />
            <FeatureCard
              icon={Shield}
              title="Governance Attack Sim"
              subtitle="DAO"
              description="Simulates hostile governance proposals, flash-loan vote buying, and L2 sequencer downtime — surfaces cascade liquidations and queued TX impact."
              color="red"
              delay={1.0}
            />
            <FeatureCard
              icon={TrendingDown}
              title="Derivatives Pricing"
              subtitle="Quant"
              description="Black-Scholes options pricing and perpetual futures with hourly funding rates, 20× leverage, and maintenance margin liquidation engine."
              color="purple"
              delay={1.1}
            />
          </div>
        </div>
      </section>

      {/* ═══ LIVE RISK FEED ═════════════════════════════════════════ */}
      <section className="py-20 px-6 lg:px-12 border-t border-white/[0.06]">
        <div className="mx-auto max-w-7xl">
          <FadeUp>
            <div className="flex items-center gap-3 mb-8">
              <span className="relative flex h-2.5 w-2.5">
                <span className="animate-ping absolute h-full w-full rounded-full bg-crisis-red opacity-75" />
                <span className="relative rounded-full h-2.5 w-2.5 bg-crisis-red" />
              </span>
              <span className="text-[10px] font-[family-name:var(--font-mono)] text-crisis-red tracking-[0.3em] uppercase font-semibold">
                Live Risk Feed
              </span>
              <span className="text-[10px] font-[family-name:var(--font-mono)] text-text-muted ml-auto">
                GNN CONTAGION INDEX
              </span>
            </div>
          </FadeUp>

          <div className="grid gap-3">
            {RISK_FEED.map((item, i) => (
              <FadeUp key={item.protocol} delay={i * 0.08}>
                <div className="glass rounded-lg px-5 py-4 flex items-center justify-between gap-4 border border-white/[0.04] hover:border-white/[0.08] transition-colors">
                  {/* Left: rank + protocol name */}
                  <div className="flex items-center gap-4 min-w-0">
                    <span className="font-[family-name:var(--font-mono)] text-[10px] text-text-muted w-5 text-right">
                      {String(i + 1).padStart(2, "0")}
                    </span>
                    <AlertTriangle className={`h-4 w-4 shrink-0 ${item.severity === "CRITICAL" ? "text-crisis-red" :
                      item.severity === "HIGH" ? "text-amber-warn" : "text-amber-warn/60"
                      }`} />
                    <span className="font-[family-name:var(--font-display)] text-sm font-semibold text-white truncate">
                      {item.protocol}
                    </span>
                    <span className={`text-[9px] font-[family-name:var(--font-mono)] tracking-[0.15em] uppercase px-2 py-0.5 rounded-full ${item.severity === "CRITICAL"
                      ? "bg-crisis-red/10 text-crisis-red border border-crisis-red/20"
                      : item.severity === "HIGH"
                        ? "bg-amber-warn/10 text-amber-warn border border-amber-warn/20"
                        : "bg-amber-warn/5 text-amber-warn/70 border border-amber-warn/10"
                      }`}>
                      {item.severity}
                    </span>
                  </div>

                  {/* Right: sparkline + score */}
                  <div className="flex items-center gap-4 shrink-0">
                    <Sparkline
                      data={item.trend}
                      color={item.risk >= 0.9 ? "#FF2A6D" : item.risk >= 0.8 ? "#ffaa00" : "#00E676"}
                    />
                    <span className={`font-[family-name:var(--font-mono)] text-lg font-bold tabular-nums ${item.risk >= 0.9 ? "text-crisis-red text-glow-red" :
                      item.risk >= 0.8 ? "text-amber-warn" : "text-stability-green"
                      }`}>
                      {item.risk.toFixed(2)}
                    </span>
                  </div>
                </div>
              </FadeUp>
            ))}
          </div>
        </div>
      </section>

      {/* ═══ CTA ═══════════════════════════════════════════════════ */}
      <section className="py-24 px-6 relative">
        {/* Glow backdrop */}
        <div className="absolute inset-0 flex items-center justify-center pointer-events-none">
          <div className="w-[600px] h-[600px] bg-crisis-red/5 rounded-full blur-[120px]" />
        </div>

        <FadeUp>
          <div className="relative mx-auto max-w-3xl text-center">
            <p className="text-[10px] font-[family-name:var(--font-mono)] uppercase tracking-[0.3em] text-crisis-red mb-4">
              Stress Test Protocol
            </p>
            <h2 className="font-[family-name:var(--font-display)] text-3xl sm:text-5xl font-bold mb-6 leading-tight">
              Ready to crash-test
              <br />
              <span className="text-transparent bg-clip-text bg-gradient-to-r from-crisis-red to-neon-purple">
                the DeFi?
              </span>
            </h2>
            <p className="text-text-secondary mb-10 max-w-xl mx-auto text-sm leading-relaxed">
              Enter the simulation dashboard, trigger cascading failures across
              4,500+ interconnected protocols, and watch the network unravel
              in real-time 3D.
            </p>
            <Link
              to="/simulation"
              className="group inline-flex items-center gap-3 rounded-lg bg-gradient-to-r from-crisis-red to-neon-purple px-8 py-4 text-xs font-bold text-white uppercase tracking-[0.15em] shadow-lg shadow-crisis-red/20 hover:shadow-crisis-red/40 transition-all hover:scale-[1.03]"
            >
              <Terminal className="h-4 w-4" />
              Enter Mission Control
              <ArrowRight className="h-4 w-4 transition-transform group-hover:translate-x-1" />
            </Link>
          </div>
        </FadeUp>
      </section>

      {/* Footer */}
      <footer className="border-t border-white/[0.06] py-10 px-6">
        <Footer />
      </footer>
    </>
  );
}
