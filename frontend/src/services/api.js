/**
 * API service layer - connects the React frontend to the
 * Rust-eze DeFi Risk & Liquidity Simulation Lab FastAPI backend.
 */

const BASE = "/api";

async function request(url, options = {}) {
  const res = await fetch(`${BASE}${url}`, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(err.detail || "API error");
  }
  return res.json();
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
  return request("/simulate", {
    method: "POST",
    body: JSON.stringify({
      flash_loan_volume:       params.flashLoanVolume       ?? 1_000_000,
      synthetic_oracle_lag_ms: params.oracleLagMs           ?? 500,
      num_workers:             params.numWorkers            ?? 4,
      enable_llm_attacker:     params.enableLlmAttacker     ?? false,
      llm_rounds:              params.llmRounds             ?? 5,
      pool_price:              params.poolPrice             ?? 2000,
      pool_liquidity:          params.poolLiquidity         ?? 1e12,
    }),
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
