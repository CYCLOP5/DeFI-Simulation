import { useEffect, useState, useMemo } from "react";
import { motion } from "framer-motion";
import {
  Search,
  ChevronLeft,
  ChevronRight,
  ChevronDown,
  ChevronUp,
  Loader2,
  Network,
  AlertTriangle,
} from "lucide-react";
import GlassPanel from "../components/GlassPanel";
import { fetchTopology } from "../services/api";
import { cn } from "../lib/utils";

const PAGE_SIZE = 25;

const COLUMNS = [
  { key: "name", label: "Protocol", sortable: true },
  { key: "category", label: "Category", sortable: true },
  { key: "tier", label: "Tier", sortable: true },
  { key: "risk_score", label: "Risk Score", sortable: true, numeric: true },
  { key: "gnn_risk_score", label: "GNN Risk", sortable: true, numeric: true },
];

function riskBadgeColor(score) {
  if (score >= 0.8) return "bg-crisis-red/20 text-crisis-red";
  if (score >= 0.6) return "bg-crisis-red/10 text-[#ff2a6d]";
  if (score >= 0.4) return "bg-amber-500/10 text-amber-400";
  if (score >= 0.2) return "bg-yellow-500/10 text-yellow-400";
  return "bg-stability-green/10 text-stability-green";
}

export default function ProtocolExplorer() {
  const [protocols, setProtocols] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [search, setSearch] = useState("");
  const [sortKey, setSortKey] = useState("gnn_risk_score");
  const [sortDir, setSortDir] = useState("desc");
  const [page, setPage] = useState(0);

  useEffect(() => {
    setLoading(true);
    fetchTopology()
      .then((data) => {
        setProtocols(data.nodes || []);
        setLoading(false);
      })
      .catch((e) => {
        setError(e.message);
        setLoading(false);
      });
  }, []);

  const filtered = useMemo(() => {
    let list = protocols;
    if (search) {
      const q = search.toLowerCase();
      list = list.filter(
        (p) =>
          (p.name || "").toLowerCase().includes(q) ||
          (p.category || "").toLowerCase().includes(q) ||
          (p.tier || "").toLowerCase().includes(q)
      );
    }
    list = [...list].sort((a, b) => {
      const col = COLUMNS.find((c) => c.key === sortKey);
      let va = a[sortKey] ?? "";
      let vb = b[sortKey] ?? "";
      if (col?.numeric) {
        va = Number(va) || 0;
        vb = Number(vb) || 0;
      } else {
        va = String(va).toLowerCase();
        vb = String(vb).toLowerCase();
      }
      if (va < vb) return sortDir === "asc" ? -1 : 1;
      if (va > vb) return sortDir === "asc" ? 1 : -1;
      return 0;
    });
    return list;
  }, [protocols, search, sortKey, sortDir]);

  const totalPages = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
  const pageData = filtered.slice(page * PAGE_SIZE, (page + 1) * PAGE_SIZE);

  const handleSort = (key) => {
    if (sortKey === key) {
      setSortDir((d) => (d === "asc" ? "desc" : "asc"));
    } else {
      setSortKey(key);
      setSortDir("desc");
    }
    setPage(0);
  };

  return (
    <div className="min-h-screen pt-24 pb-20 px-4 sm:px-6 lg:px-8 max-w-7xl mx-auto">
      {/* Header */}
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        className="flex flex-col md:flex-row md:items-end justify-between gap-4 mb-8"
      >
        <div>
          <h1 className="text-4xl sm:text-5xl font-bold font-display text-text-primary mb-2">
            Protocol Explorer
          </h1>
          <p className="text-text-secondary max-w-xl">
            Browse all {protocols.length.toLocaleString()} DeFi protocols in the
            topology graph. Sort by GNN risk score to identify systemic risk
            concentrations.
          </p>
        </div>
        <div className="relative w-full md:w-80">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-text-muted" />
          <input
            type="text"
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setPage(0);
            }}
            placeholder="Search protocols…"
            className="w-full rounded-xl border border-white/10 bg-white/[0.03] pl-10 pr-4 py-2.5 text-sm text-text-primary placeholder:text-text-muted focus:border-stability-green/40 focus:outline-none focus:ring-1 focus:ring-stability-green/20 transition-colors"
          />
        </div>
      </motion.div>

      {/* Table */}
      <motion.div
        initial={{ opacity: 0 }}
        animate={{ opacity: 1 }}
        transition={{ delay: 0.1 }}
      >
        <GlassPanel className="p-0 overflow-hidden">
          {loading ? (
            <div className="flex items-center justify-center gap-2 py-20 text-text-muted text-sm">
              <Loader2 className="h-4 w-4 animate-spin" />
              Loading topology…
            </div>
          ) : error ? (
            <div className="flex items-center justify-center gap-2 py-20 text-crisis-red text-sm">
              <AlertTriangle className="h-4 w-4" />
              {error}
            </div>
          ) : (
            <>
              {/* Table Header */}
              <div className="grid grid-cols-5 px-4 py-3 border-b border-border text-[11px] font-[family-name:var(--font-mono)] uppercase tracking-wider text-text-muted">
                {COLUMNS.map((col) => (
                  <button
                    key={col.key}
                    onClick={() => col.sortable && handleSort(col.key)}
                    className={cn(
                      "flex items-center gap-1 text-left transition-colors",
                      col.sortable && "hover:text-white cursor-pointer",
                      sortKey === col.key && "text-stability-green"
                    )}
                  >
                    {col.label}
                    {sortKey === col.key &&
                      (sortDir === "asc" ? (
                        <ChevronUp className="h-3 w-3" />
                      ) : (
                        <ChevronDown className="h-3 w-3" />
                      ))}
                  </button>
                ))}
              </div>

              {/* Rows */}
              {pageData.length === 0 ? (
                <div className="py-16 text-center text-sm text-text-muted">
                  No protocols match your search.
                </div>
              ) : (
                pageData.map((p, i) => (
                  <div
                    key={p.id ?? i}
                    className="grid grid-cols-5 px-4 py-2.5 border-b border-border/50 hover:bg-white/[0.02] transition-colors text-sm"
                  >
                    <div className="text-text-primary font-medium truncate pr-2">
                      {p.name || p.id}
                    </div>
                    <div className="text-text-secondary truncate text-xs">
                      {p.category || "—"}
                    </div>
                    <div className="text-text-muted text-xs font-mono">
                      {p.tier || "—"}
                    </div>
                    <div>
                      <span
                        className={cn(
                          "inline-block px-2 py-0.5 rounded-full text-[10px] font-bold font-mono",
                          riskBadgeColor(p.risk_score ?? 0)
                        )}
                      >
                        {((p.risk_score ?? 0) * 100).toFixed(0)}%
                      </span>
                    </div>
                    <div>
                      <span
                        className={cn(
                          "inline-block px-2 py-0.5 rounded-full text-[10px] font-bold font-mono",
                          riskBadgeColor(p.gnn_risk_score ?? 0)
                        )}
                      >
                        {((p.gnn_risk_score ?? 0) * 100).toFixed(0)}%
                      </span>
                    </div>
                  </div>
                ))
              )}

              {/* Pagination */}
              <div className="flex items-center justify-between px-4 py-3">
                <button
                  onClick={() => setPage((p) => Math.max(0, p - 1))}
                  disabled={page === 0}
                  className="flex items-center gap-1 text-xs text-text-muted hover:text-white disabled:opacity-30 transition-colors"
                >
                  <ChevronLeft className="h-4 w-4" />
                  Previous
                </button>
                <div className="flex gap-1">
                  {Array.from({ length: Math.min(totalPages, 7) }, (_, i) => {
                    const p =
                      totalPages <= 7
                        ? i
                        : page < 4
                        ? i
                        : page > totalPages - 4
                        ? totalPages - 7 + i
                        : page - 3 + i;
                    return (
                      <button
                        key={p}
                        onClick={() => setPage(p)}
                        className={cn(
                          "h-7 w-7 rounded-md text-xs font-[family-name:var(--font-mono)] transition-colors",
                          p === page
                            ? "bg-stability-green/20 text-stability-green border border-stability-green/30"
                            : "text-text-muted hover:text-white hover:bg-surface"
                        )}
                      >
                        {p + 1}
                      </button>
                    );
                  })}
                </div>
                <button
                  onClick={() => setPage((p) => Math.min(totalPages - 1, p + 1))}
                  disabled={page >= totalPages - 1}
                  className="flex items-center gap-1 text-xs text-text-muted hover:text-white disabled:opacity-30 transition-colors"
                >
                  Next
                  <ChevronRight className="h-4 w-4" />
                </button>
              </div>
            </>
          )}
        </GlassPanel>
      </motion.div>
    </div>
  );
}
