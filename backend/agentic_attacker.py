"""agentic ai whale — llm-driven adversarial mev bot for defi simulation."""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import litellm
from dotenv import load_dotenv

import web3_client
from encs_rust import AMMPool

_BASE = Path(__file__).resolve().parent
load_dotenv(_BASE / ".env")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(message)s",
    stream=sys.stderr,
)
LOG = logging.getLogger("agentic_attacker")

ANVIL_URL = "http://127.0.0.1:8545"
DEFAULT_MODEL = "groq/openai/gpt-oss-20b"
MAX_ROUNDS = 10
SLIPPAGE_THRESHOLD = 15.0
DEFAULT_LIQUIDITY = 1e12

SYSTEM_PROMPT = (
    "you are an adversarial mev bot. here is the current state of a defi "
    "amm pool and a lending protocol. your goal is to formulate a flash "
    "loan attack that maximizes slippage and forces liquidations. respond "
    "ONLY with a JSON payload containing target_token, loan_amount, and "
    "oracle_latency_injection_ms."
)


@dataclass
class PoolSnapshot:
    """amm pool state at a point in time."""

    price: float
    sqrt_price_x96: float
    tick: int
    liquidity: float

    def to_prompt(self) -> str:
        return (
            f"amm pool state:\n"
            f"  price (token0/token1): {self.price:.6f}\n"
            f"  sqrt_price_x96: {self.sqrt_price_x96:.2f}\n"
            f"  tick: {self.tick}\n"
            f"  active liquidity: {self.liquidity:.0f}\n"
            f"  tick range: [-887272, 887272]"
        )


@dataclass
class LendingSnapshot:
    """on-chain lending pool state."""

    oracle_price: int
    total_liquidity: int
    collateral_factor: int
    pool_balance_wei: int
    victim_collateral: int
    victim_debt: int
    victim_health_factor: int

    def to_prompt(self) -> str:
        return (
            f"lending protocol state:\n"
            f"  oracle price: {self.oracle_price} (scaled 1e18)\n"
            f"  total pool liquidity: {self.total_liquidity} wei\n"
            f"  collateral factor: {self.collateral_factor}%\n"
            f"  pool eth balance: {self.pool_balance_wei} wei\n"
            f"  victim collateral: {self.victim_collateral} wei\n"
            f"  victim debt: {self.victim_debt} wei\n"
            f"  victim health factor: {self.victim_health_factor} (scaled 1e18)"
        )


@dataclass
class AttackPayload:
    """parsed llm attack decision."""

    target_token: str
    loan_amount: float
    oracle_latency_injection_ms: float


def query_pool_state(pool: AMMPool) -> PoolSnapshot:
    """snapshot current rust amm pool state."""
    return PoolSnapshot(
        price=pool.price(),
        sqrt_price_x96=pool.sqrt_price_x96,
        tick=pool.tick,
        liquidity=pool.liquidity,
    )


def query_lending_state(
    w3: Any,
    pool_contract: Any,
    victim_addr: str,
) -> LendingSnapshot:
    """snapshot on-chain lending pool + victim position."""
    oracle_price = pool_contract.functions.oraclePrice().call()
    total_liq = pool_contract.functions.totalPoolLiquidity().call()
    col_factor = pool_contract.functions.collateralFactor().call()
    balance = w3.eth.get_balance(pool_contract.address)

    try:
        pos = web3_client.get_position(w3, pool_contract, victim_addr)
        health = web3_client.get_health_factor(w3, pool_contract, victim_addr)
    except Exception:
        pos = {"collateral": 0, "debt": 0}
        health = 0

    return LendingSnapshot(
        oracle_price=oracle_price,
        total_liquidity=total_liq,
        collateral_factor=col_factor,
        pool_balance_wei=balance,
        victim_collateral=pos["collateral"],
        victim_debt=pos["debt"],
        victim_health_factor=health,
    )


def build_user_prompt(
    pool_snap: PoolSnapshot,
    lending_snap: LendingSnapshot,
    round_num: int,
    history: list[dict[str, Any]],
) -> str:
    """assemble the user message with current state + attack history."""
    parts = [
        f"--- round {round_num} ---",
        pool_snap.to_prompt(),
        "",
        lending_snap.to_prompt(),
    ]

    if history:
        parts.append("")
        parts.append("previous attack results:")
        for h in history[-3:]:
            if "error" in h:
                parts.append(f"  round {h['round']}: ERROR — {h['error'][:80]}")
            else:
                parts.append(
                    f"  round {h['round']}: loan={h.get('loan_amount', 0):.0f} "
                    f"slippage={h.get('slippage_pct', 0):.4f}% "
                    f"liquidated={h.get('liquidated', False)}"
                )

    parts.append("")
    parts.append(
        "respond ONLY with valid json: "
        '{"target_token": str, "loan_amount": float, '
        '"oracle_latency_injection_ms": float}'
    )
    return "\n".join(parts)


def _heuristic_attack(pool_snap: "PoolSnapshot | None" = None) -> AttackPayload:
    """Generate a reasonable attack payload without LLM.

    Scales loan_amount to ~30% of pool liquidity (enough to cause
    significant slippage without being absurdly large).  Uses a
    moderate oracle latency injection.
    """
    liq = pool_snap.liquidity if pool_snap else 1e12
    return AttackPayload(
        target_token="token0",
        loan_amount=max(1e6, liq * 0.3),
        oracle_latency_injection_ms=500.0,
    )


def call_llm(
    model: str,
    system_prompt: str,
    user_prompt: str,
    pool_snap: "PoolSnapshot | None" = None,
) -> AttackPayload:
    """query llm via litellm, parse json attack payload.

    Tries structured JSON mode first.  If the provider rejects it
    (e.g. Groq json_validate_failed), retries without response_format.
    Falls back to a heuristic payload if both attempts fail.
    """
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]

    raw: str | None = None

    # attempt 1: structured JSON mode
    try:
        response = litellm.completion(
            model=model,
            messages=messages,
            temperature=0.7,
            max_tokens=256,
            response_format={"type": "json_object"},
        )
        raw = response.choices[0].message.content.strip()
    except Exception as exc:
        LOG.warning("llm json-mode attempt failed: %s — retrying without response_format", exc)

    # attempt 2: free-form (parse JSON out of prose)
    if not raw:
        try:
            response = litellm.completion(
                model=model,
                messages=messages,
                temperature=0.5,
                max_tokens=256,
            )
            raw = response.choices[0].message.content.strip()
        except Exception as exc:
            LOG.warning("llm free-form attempt also failed: %s — using heuristic", exc)
            return _heuristic_attack(pool_snap)

    LOG.info("llm raw response: %s", raw)

    # parse JSON from the response
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        start = raw.find("{")
        end = raw.rfind("}") + 1
        if start >= 0 and end > start:
            try:
                data = json.loads(raw[start:end])
            except json.JSONDecodeError:
                LOG.warning("failed to extract json from llm response — using heuristic")
                return _heuristic_attack(pool_snap)
        else:
            LOG.warning("no json found in llm response — using heuristic")
            return _heuristic_attack(pool_snap)

    return AttackPayload(
        target_token=str(data.get("target_token", "token0")),
        loan_amount=float(data.get("loan_amount", 1e18)),
        oracle_latency_injection_ms=float(
            data.get("oracle_latency_injection_ms", 100)
        ),
    )


def simulate_in_rust(
    pool: AMMPool,
    payload: AttackPayload,
) -> dict[str, Any]:
    """run the attack through the rust amm core and return metrics."""
    zero_for_one = payload.target_token.lower() in ("token0", "eth", "weth")
    loan_amount = payload.loan_amount

    pool.reset()

    latency_sec = payload.oracle_latency_injection_ms / 1000.0
    drain_frac = min(0.95, loan_amount / (pool.liquidity + 1e-9))
    pool.drain_liquidity(drain_frac * 0.3)

    amount_out, exec_price, slippage_pct = pool.execute_swap(
        loan_amount, zero_for_one,
    )

    crash_result = pool.simulate_flash_crash(
        drain_percentage=max(0.01, drain_frac),
        num_simulations=500,
    )

    return {
        "amount_out": amount_out,
        "exec_price": exec_price,
        "slippage_pct": slippage_pct,
        "pool_price_after": pool.price(),
        "max_slippage": crash_result["max_slippage"],
        "mean_slippage": crash_result["mean_slippage"],
        "median_ttd": crash_result["median_ttd"],
        "oracle_latency_sec": latency_sec,
        "breach": slippage_pct >= SLIPPAGE_THRESHOLD,
    }


def execute_on_chain(
    stack: dict[str, Any],
    payload: AttackPayload,
    victim_addr: str,
) -> dict[str, Any]:
    """fire flash loan attack on anvil via web3_client."""
    w3 = stack["w3"]
    exploit = stack["exploit"]
    attacker_key = web3_client.ANVIL_ACCOUNTS[3]
    admin_key = stack["admin_key"]
    pool_contract = stack["pool"]

    latency_sec = payload.oracle_latency_injection_ms / 1000.0
    if latency_sec > 0:
        time.sleep(latency_sec)

    t0 = time.perf_counter()

    try:
        receipt = web3_client.trigger_flash_loan_attack(
            w3, exploit, attacker_key, victim_addr,
        )
        elapsed = time.perf_counter() - t0
        return {
            "success": True,
            "tx_hash": receipt["transactionHash"].hex(),
            "gas_used": receipt["gasUsed"],
            "time_to_drain": elapsed,
            "status": receipt["status"],
        }
    except Exception as exc:
        elapsed = time.perf_counter() - t0
        LOG.warning("on-chain attack failed: %s", exc)
        return {
            "success": False,
            "tx_hash": "",
            "gas_used": 0,
            "time_to_drain": elapsed,
            "error": str(exc),
        }


def bootstrap_victim(stack: dict[str, Any]) -> str:
    """set up victim position and return victim address."""
    w3 = stack["w3"]
    pool_contract = stack["pool"]
    registry = stack["registry"]
    admin_key = stack["admin_key"]

    victim_key = web3_client.ANVIL_ACCOUNTS[1]
    attacker_key = web3_client.ANVIL_ACCOUNTS[3]
    victim_addr = w3.eth.account.from_key(victim_key).address
    attacker_addr = w3.eth.account.from_key(attacker_key).address

    web3_client.assign_kyc_role(
        w3, registry, admin_key, victim_addr, "RETAIL", "victim",
    )
    web3_client.assign_kyc_role(
        w3, registry, admin_key, attacker_addr, "LIQUIDATOR", "attacker",
    )

    deposit_amt = w3.to_wei(10, "ether")
    collateral_amt = w3.to_wei(5, "ether")
    borrow_amt = w3.to_wei(3, "ether")

    web3_client.deposit(w3, pool_contract, victim_key, deposit_amt)
    web3_client.post_collateral(w3, pool_contract, victim_key, collateral_amt)
    web3_client.borrow(w3, pool_contract, victim_key, borrow_amt)

    LOG.info("victim bootstrapped at %s", victim_addr)
    return victim_addr


def run_agent_loop(
    model: str = DEFAULT_MODEL,
    max_rounds: int = MAX_ROUNDS,
    anvil_url: str = ANVIL_URL,
    pool_price: float = 2000.0,
    pool_liquidity: float = DEFAULT_LIQUIDITY,
) -> list[dict[str, Any]]:
    """main agent loop: observe → reason → act → repeat."""
    LOG.info("deploying contract stack to %s", anvil_url)
    stack = web3_client.deploy_full_stack(anvil_url)
    victim_addr = bootstrap_victim(stack)

    amm = AMMPool.from_price(pool_price, pool_liquidity)
    LOG.info("amm pool seeded: %s", amm)

    w3 = stack["w3"]
    pool_contract = stack["pool"]

    history: list[dict[str, Any]] = []

    for rnd in range(1, max_rounds + 1):
        LOG.info("═══ round %d/%d ═══", rnd, max_rounds)

        pool_snap = query_pool_state(amm)
        lending_snap = query_lending_state(w3, pool_contract, victim_addr)

        user_prompt = build_user_prompt(pool_snap, lending_snap, rnd, history)
        LOG.info("querying llm (%s) …", model)

        try:
            payload = call_llm(model, SYSTEM_PROMPT, user_prompt, pool_snap)
        except Exception as exc:
            LOG.error("llm call failed: %s — falling back to heuristic", exc)
            payload = _heuristic_attack(pool_snap)

        LOG.info(
            "llm decision: token=%s  loan=%.0f  latency=%.0fms",
            payload.target_token,
            payload.loan_amount,
            payload.oracle_latency_injection_ms,
        )

        rust_result = simulate_in_rust(amm, payload)
        LOG.info(
            "rust sim: slippage=%.4f%%  max_slippage=%.4f%%  "
            "median_ttd=%.1f  breach=%s",
            rust_result["slippage_pct"],
            rust_result["max_slippage"],
            rust_result["median_ttd"],
            rust_result["breach"],
        )

        on_chain_result: dict[str, Any] = {}
        if rust_result["breach"]:
            LOG.info("slippage breach detected — executing on-chain attack")
            on_chain_result = execute_on_chain(stack, payload, victim_addr)

            if on_chain_result.get("success"):
                LOG.info(
                    "on-chain attack succeeded — tx=%s  gas=%d  ttd=%.4fs",
                    on_chain_result["tx_hash"][:16] + "…",
                    on_chain_result["gas_used"],
                    on_chain_result["time_to_drain"],
                )
                try:
                    stack = web3_client.deploy_full_stack(anvil_url)
                    victim_addr = bootstrap_victim(stack)
                except Exception as exc:
                    LOG.warning("failed to redeploy after attack: %s", exc)
                    break
        else:
            LOG.info("no breach — skipping on-chain execution")

        round_record = {
            "round": rnd,
            "payload": {
                "target_token": payload.target_token,
                "loan_amount": payload.loan_amount,
                "oracle_latency_injection_ms": payload.oracle_latency_injection_ms,
            },
            "slippage_pct": rust_result["slippage_pct"],
            "max_slippage": rust_result["max_slippage"],
            "median_ttd": rust_result["median_ttd"],
            "breach": rust_result["breach"],
            "liquidated": on_chain_result.get("success", False),
            "gas_used": on_chain_result.get("gas_used", 0),
            "time_to_drain": on_chain_result.get("time_to_drain", 0.0),
            "loan_amount": payload.loan_amount,
        }
        history.append(round_record)

    LOG.info("agent loop complete — %d rounds executed", len(history))
    return history


def main() -> None:
    parser = argparse.ArgumentParser(
        description="agentic ai whale — llm-driven adversarial mev bot",
    )
    parser.add_argument(
        "--model", type=str, default=DEFAULT_MODEL,
        help="litellm model identifier (default: %(default)s)",
    )
    parser.add_argument(
        "--rounds", type=int, default=MAX_ROUNDS,
        help="max agent rounds (default: %(default)s)",
    )
    parser.add_argument(
        "--pool-price", type=float, default=2000.0,
        help="initial amm pool price (default: %(default)s)",
    )
    parser.add_argument(
        "--pool-liquidity", type=float, default=DEFAULT_LIQUIDITY,
        help="initial amm pool liquidity (default: %(default)s)",
    )
    parser.add_argument(
        "--anvil-url", type=str, default=ANVIL_URL,
        help="anvil rpc endpoint (default: %(default)s)",
    )

    args = parser.parse_args()

    history = run_agent_loop(
        model=args.model,
        max_rounds=args.rounds,
        anvil_url=args.anvil_url,
        pool_price=args.pool_price,
        pool_liquidity=args.pool_liquidity,
    )

    print("\n┌──────────────────────────────────────────────────┐")
    print("│           agentic attacker results               │")
    print("├───────┬──────────┬──────────┬──────┬─────────────┤")
    print("│ round │ slippage │ max_slip │ liq? │ loan_amount │")
    print("├───────┼──────────┼──────────┼──────┼─────────────┤")
    for h in history:
        if "error" in h:
            print(f"│ {h['round']:>5} │ {'ERROR':>8} │ {'—':>8} │ {'—':>4} │ {'—':>11} │")
        else:
            print(
                f"│ {h['round']:>5} │ "
                f"{h['slippage_pct']:>7.2f}% │ "
                f"{h['max_slippage']:>7.2f}% │ "
                f"{'yes' if h['liquidated'] else 'no':>4} │ "
                f"{h['loan_amount']:>11.0f} │"
            )
    print("└───────┴──────────┴──────────┴──────┴─────────────┘")


if __name__ == "__main__":
    main()
