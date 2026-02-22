import { motion } from "framer-motion";
import { cn } from "../lib/utils";

/* ── Decorative art generators (one per color) ──────────────────── */

function GreenArt() {
  return (
    <div className="h-16 flex items-end gap-[3px]">
      {[40, 65, 55, 80, 45, 70, 35, 60, 50, 75, 42, 68, 58, 72, 48, 62].map((h, i) => (
        <motion.div
          key={i}
          initial={{ scaleY: 0 }}
          whileInView={{ scaleY: 1 }}
          viewport={{ once: true }}
          transition={{ delay: i * 0.03, duration: 0.4, ease: "easeOut" }}
          className="flex-1 rounded-t-sm origin-bottom"
          style={{
            height: `${h}%`,
            background: `linear-gradient(to top, rgba(0,230,118,${0.08 + i * 0.02}), rgba(0,230,118,${0.25 + i * 0.015}))`,
          }}
        />
      ))}
    </div>
  );
}

function RedArt() {
  return (
    <div className="h-16 relative overflow-hidden flex items-center justify-center">
      {[0, 1, 2].map((ring) => (
        <motion.div
          key={ring}
          initial={{ scale: 0, opacity: 0 }}
          whileInView={{ scale: 1, opacity: 1 }}
          viewport={{ once: true }}
          transition={{ delay: ring * 0.12, duration: 0.5 }}
          className="absolute rounded-full border"
          style={{
            width: `${36 + ring * 24}px`,
            height: `${36 + ring * 24}px`,
            borderColor: `rgba(255,42,109,${0.35 - ring * 0.1})`,
            boxShadow: ring === 0 ? "0 0 12px rgba(255,42,109,0.2)" : "none",
          }}
        />
      ))}
      <motion.div
        initial={{ scale: 0 }}
        whileInView={{ scale: 1 }}
        viewport={{ once: true }}
        transition={{ delay: 0.3, type: "spring", stiffness: 200 }}
        className="w-3 h-3 rounded-full bg-crisis-red/60 shadow-[0_0_10px_rgba(255,42,109,0.4)] z-10"
      />
    </div>
  );
}

function BlueArt() {
  return (
    <div className="h-16 flex items-center gap-2">
      {[
        { w: "30%", opacity: 0.15 },
        { w: "50%", opacity: 0.25 },
        { w: "70%", opacity: 0.20 },
        { w: "40%", opacity: 0.12 },
      ].map((bar, i) => (
        <motion.div
          key={i}
          className="flex-1 flex flex-col justify-end gap-[3px]"
          initial={{ opacity: 0, y: 8 }}
          whileInView={{ opacity: 1, y: 0 }}
          viewport={{ once: true }}
          transition={{ delay: i * 0.08, duration: 0.4 }}
        >
          <div
            className="rounded-sm"
            style={{
              height: bar.w,
              minHeight: 6,
              background: `linear-gradient(135deg, rgba(0,176,255,${bar.opacity + 0.15}), rgba(0,176,255,${bar.opacity}))`,
            }}
          />
          <div
            className="h-1 rounded-full bg-data-blue/20"
            style={{ width: bar.w }}
          />
        </motion.div>
      ))}
    </div>
  );
}

function PurpleArt() {
  return (
    <div className="h-16 relative overflow-hidden">
      <svg viewBox="0 0 120 48" className="w-full h-full" preserveAspectRatio="none">
        <defs>
          <linearGradient id="feat-purp-grad" x1="0" y1="0" x2="1" y2="0">
            <stop offset="0%" stopColor="rgba(178,75,243,0.05)" />
            <stop offset="50%" stopColor="rgba(178,75,243,0.25)" />
            <stop offset="100%" stopColor="rgba(178,75,243,0.05)" />
          </linearGradient>
        </defs>
        <motion.path
          d="M0 40 Q 20 10, 40 30 T 80 20 T 120 35"
          fill="none"
          stroke="rgba(178,75,243,0.4)"
          strokeWidth="1.5"
          initial={{ pathLength: 0 }}
          whileInView={{ pathLength: 1 }}
          viewport={{ once: true }}
          transition={{ duration: 1.2, ease: "easeInOut" }}
        />
        <motion.path
          d="M0 44 Q 30 20, 60 36 T 120 28"
          fill="url(#feat-purp-grad)"
          stroke="none"
          opacity={0.5}
          initial={{ opacity: 0 }}
          whileInView={{ opacity: 0.5 }}
          viewport={{ once: true }}
          transition={{ delay: 0.4, duration: 0.8 }}
        />
      </svg>
    </div>
  );
}

const ART_MAP = {
  green: GreenArt,
  red: RedArt,
  blue: BlueArt,
  purple: PurpleArt,
};

/* ── Color → glow-border mapping ────────────────────────────────── */
const BORDER_CLASS = {
  green: "glow-border-green",
  red: "glow-border-red",
  blue: "glow-border-blue",
  purple: "glow-border-purple",
};

const ACCENT_CLASS = {
  green: "text-stability-green",
  red: "text-crisis-red",
  blue: "text-data-blue",
  purple: "text-neon-purple",
};

/**
 * FeatureCard — bento-style card matching PillarCard layout.
 */
export default function FeatureCard({ icon: Icon, title, subtitle, description, color = "green", delay = 0 }) {
  const borderClass = BORDER_CLASS[color] || BORDER_CLASS.green;
  const accent = ACCENT_CLASS[color] || ACCENT_CLASS.green;
  const Art = ART_MAP[color] || GreenArt;

  return (
    <motion.div
      initial={{ opacity: 0, y: 30 }}
      whileInView={{ opacity: 1, y: 0 }}
      viewport={{ once: true, margin: "-60px" }}
      transition={{ duration: 0.6, delay }}
      whileHover={{ y: -4, boxShadow: "0 8px 32px rgba(255,255,255,0.04), 0 2px 12px rgba(255,255,255,0.02)", transition: { duration: 0.2 } }}
      className={cn(
        "glass rounded-xl p-5 transition-all duration-300 cursor-default flex flex-col justify-between min-h-[280px]",
        borderClass
      )}
    >
      <div>
        <div className="flex items-center justify-between mb-4">
          <div className="flex items-center gap-3">
            <Icon className={cn("h-5 w-5 opacity-70", accent)} />
            <div>
              <h3 className="font-[family-name:var(--font-display)] text-sm font-semibold tracking-wide uppercase">
                {title}
              </h3>
              {subtitle && (
                <span className="font-[family-name:var(--font-mono)] text-[10px] text-text-muted uppercase tracking-widest">
                  {subtitle}
                </span>
              )}
            </div>
          </div>
        </div>
        <p className="text-xs text-text-secondary leading-relaxed mb-4">{description}</p>
      </div>
      <div className="mt-auto pt-3 border-t border-white/5">
        <Art />
      </div>
    </motion.div>
  );
}
