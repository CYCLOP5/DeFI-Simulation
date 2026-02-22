/**
 * API service layer - connects the React frontend to the
 * Rust-eze DeFi Risk & Liquidity Simulation Lab FastAPI backend.
 */

const BASE = "/api";

/** Default timeout for API requests (16 minutes — full-dataset simulations are heavy). */
const DEFAULT_TIMEOUT_MS = 16 * 60 * 1000;

async function request(url, options = {}, timeoutMs = DEFAULT_TIMEOUT_MS) {
  const controller = new AbortController();
  const timer = timeoutMs > 0
    ? setTimeout(() => controller.abort(), timeoutMs)
    : null;

  try {
    const res = await fetch(`${BASE}${url}`, {
      headers: { "Content-Type": "application/json" },
      signal: controller.signal,
      ...options,
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: res.statusText }));
      throw new Error(err.detail || "API error");
    }
    return res.json();
  } catch (e) {
    if (e.name === "AbortError") {
      throw new Error(
        "Request timed out — the simulation took too long. Try reducing parameters."
      );
    }
    throw e;
  } finally {
    if (timer) clearTimeout(timer);
  }
}

const _cache = {
  topology: null,
};

/* -- Health --------------------------------------------------------- */

export function fetchHealth() {
  return request("/health");
}

/* -- Topology (for 3D graph - DeFi smart-contract network) ---------- */

export async function fetchTopology(forceRefresh = false) {
  if (_cache.topology && !forceRefresh) return _cache.topology;
  const data = await request("/topology");
  _cache.topology = data;
  return data;
}

/* -- DeFi Simulation (Flash Loan / AMM / Agentic Attack) ------------ */

export function runSimulation(params = {}) {
  const body = {
    flash_loan_volume:       params.flashLoanVolume       ?? 1_000_000,
    synthetic_oracle_lag_ms: params.oracleLagMs           ?? 500,
    num_workers:             params.numWorkers            ?? 4,
    enable_llm_attacker:     params.enableLlmAttacker     ?? false,
    enable_llm_agents:       params.enableLlmAgents       ?? false,
    llm_rounds:              params.llmRounds             ?? 5,
    pool_price:              params.poolPrice             ?? 2000,
    pool_liquidity:          params.poolLiquidity         ?? 1e12,
    attack_type:             params.attackType            ?? null,
  };
  // Only include max_rows when explicitly set (null = use entire dataset)
  if (params.maxRows != null) {
    body.max_rows = params.maxRows;
  }
  return request("/simulate", {
    method: "POST",
    body: JSON.stringify(body),
  });
}

/* -- Stubs for pages not yet migrated to DeFi backend --------------- */

export async function fetchBanks() {
  // Stub: no /banks endpoint in the DeFi backend
  return [];
}

export async function explainBank() {
  return { explanation: "Not available in DeFi mode." };
}

export async function explainRun() {
  return { explanation: "Not available in DeFi mode." };
}

/* -- Chatbot (kept for Chatbot component) --------------------------- */

export function chatWithAssistant(params = {}) {
  return request("/chat", {
    method: "POST",
    body: JSON.stringify({
      messages: params.messages ?? [],
    }),
  });
}
