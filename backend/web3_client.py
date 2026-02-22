"""web3 client for interacting with the private defi execution layer on anvil."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from web3 import Web3
from web3.contract import Contract
from web3.types import TxReceipt

ANVIL_URL = "http://127.0.0.1:8545"

ANVIL_ACCOUNTS = [
    "0xac0974bec39a17e36ba4a6b4d238ff944bacb478cbed5efcae784d7bf4f2ff80",
    "0x59c6995e998f97a5a0044966f0945389dc9e86dae88c7a8412f4603b6b78690d",
    "0x5de4111afa1a4b94908f83103eb1f1706367c2e68ca870fc3fb9a804cdab365a",
    "0x7c852118294e51e653712a81e05800f419141751be58f605c371e15141b007a6",
    "0x47e179ec197488593b187f80a00eb0da91f1b9d0b13f8733639f19c30a34926a",
]

FOUNDRY_OUT = Path(__file__).resolve().parent / "blockchain" / "out"


def _load_abi(contract_name: str) -> list[dict]:
    """load compiled abi from foundry out/ directory."""
    artifact = FOUNDRY_OUT / f"{contract_name}.sol" / f"{contract_name}.json"
    if not artifact.exists():
        raise FileNotFoundError(f"artifact not found: {artifact}")
    data = json.loads(artifact.read_text())
    return data["abi"]


def connect(url: str = ANVIL_URL) -> Web3:
    """connect to anvil node, returns Web3 instance."""
    w3 = Web3(Web3.HTTPProvider(url))
    if not w3.is_connected():
        raise ConnectionError(f"cannot connect to {url}")
    return w3


def load_contract(w3: Web3, contract_name: str, address: str) -> Contract:
    """load a deployed contract by name and address."""
    abi = _load_abi(contract_name)
    return w3.eth.contract(address=Web3.to_checksum_address(address), abi=abi)


def deploy_contract(
    w3: Web3,
    contract_name: str,
    private_key: str,
    *constructor_args: Any,
    value: int = 0,
) -> tuple[Contract, TxReceipt]:
    """deploy a contract from foundry artifacts, returns (contract, receipt)."""
    artifact_path = FOUNDRY_OUT / f"{contract_name}.sol" / f"{contract_name}.json"
    data = json.loads(artifact_path.read_text())
    abi = data["abi"]
    bytecode = data["bytecode"]["object"]

    account = w3.eth.account.from_key(private_key)
    factory = w3.eth.contract(abi=abi, bytecode=bytecode)

    tx = factory.constructor(*constructor_args).build_transaction({
        "from": account.address,
        "nonce": w3.eth.get_transaction_count(account.address),
        "gas": 5_000_000,
        "gasPrice": w3.eth.gas_price,
        "value": value,
    })

    signed = w3.eth.account.sign_transaction(tx, private_key)
    tx_hash = w3.eth.send_raw_transaction(signed.raw_transaction)
    receipt = w3.eth.wait_for_transaction_receipt(tx_hash)

    contract = w3.eth.contract(address=receipt.contractAddress, abi=abi)
    return contract, receipt


def _send_tx(
    w3: Web3,
    contract: Contract,
    fn_name: str,
    private_key: str,
    *args: Any,
    value: int = 0,
) -> TxReceipt:
    """build, sign, and send a contract transaction."""
    account = w3.eth.account.from_key(private_key)
    fn = getattr(contract.functions, fn_name)(*args)

    tx = fn.build_transaction({
        "from": account.address,
        "nonce": w3.eth.get_transaction_count(account.address),
        "gas": 3_000_000,
        "gasPrice": w3.eth.gas_price,
        "value": value,
    })

    signed = w3.eth.account.sign_transaction(tx, private_key)
    tx_hash = w3.eth.send_raw_transaction(signed.raw_transaction)
    return w3.eth.wait_for_transaction_receipt(tx_hash)


def assign_kyc_role(
    w3: Web3,
    registry: Contract,
    admin_key: str,
    user_address: str,
    role_name: str,
    label: str,
) -> TxReceipt:
    """assign a kyc role (RETAIL, WHALE, LIQUIDATOR) to an address."""
    role_hash = w3.keccak(text=role_name)
    return _send_tx(
        w3, registry, "assignRole", admin_key,
        Web3.to_checksum_address(user_address), role_hash, label,
    )


def remove_kyc_role(
    w3: Web3,
    registry: Contract,
    admin_key: str,
    user_address: str,
    role_name: str,
) -> TxReceipt:
    """remove a kyc role from an address."""
    role_hash = w3.keccak(text=role_name)
    return _send_tx(
        w3, registry, "removeRole", admin_key,
        Web3.to_checksum_address(user_address), role_hash,
    )


def deposit(
    w3: Web3,
    pool: Contract,
    depositor_key: str,
    amount_wei: int,
) -> TxReceipt:
    """deposit eth into the lending pool."""
    return _send_tx(w3, pool, "deposit", depositor_key, value=amount_wei)


def post_collateral(
    w3: Web3,
    pool: Contract,
    user_key: str,
    amount_wei: int,
) -> TxReceipt:
    """post eth collateral for borrowing."""
    return _send_tx(w3, pool, "postCollateral", user_key, value=amount_wei)


def borrow(
    w3: Web3,
    pool: Contract,
    borrower_key: str,
    amount_wei: int,
) -> TxReceipt:
    """borrow from the pool against posted collateral."""
    return _send_tx(w3, pool, "borrow", borrower_key, amount_wei)


def repay(
    w3: Web3,
    pool: Contract,
    borrower_key: str,
    amount_wei: int,
) -> TxReceipt:
    """repay outstanding debt."""
    return _send_tx(w3, pool, "repay", borrower_key, value=amount_wei)


def update_oracle_price(
    w3: Web3,
    pool: Contract,
    caller_key: str,
    new_price: int,
) -> TxReceipt:
    """update the oracle price (intentionally unprotected)."""
    return _send_tx(w3, pool, "updateOraclePrice", caller_key, new_price)


def liquidate(
    w3: Web3,
    pool: Contract,
    liquidator_key: str,
    target_address: str,
) -> TxReceipt:
    """liquidate an undercollateralized position."""
    return _send_tx(
        w3, pool, "liquidate", liquidator_key,
        Web3.to_checksum_address(target_address),
    )


def parse_liquidation_events(pool: Contract, receipt: TxReceipt) -> dict[str, Any]:
    """Parse Liquidated / PartialLiquidated events from a liquidation tx receipt.

    Returns a dict with:
      - full: bool — True if full liquidation, False if partial
      - collateral_seized: int — collateral seized (wei)
      - debt_repaid: int — debt repaid (wei), 0 for full liquidation

    Uses errors=DISCARD to silently skip logs from other contracts/events
    (e.g. InterestAccrued, OraclePriceUpdated) that would otherwise cause
    MismatchedABI warnings.
    """
    from web3.logs import DISCARD

    result: dict[str, Any] = {"full": True, "collateral_seized": 0, "debt_repaid": 0}

    try:
        partial_logs = pool.events.PartialLiquidated().process_receipt(receipt, errors=DISCARD)
        if partial_logs:
            log = partial_logs[0]  # take first event
            result["full"] = False
            result["collateral_seized"] = log["args"].get("seized", 0)
            result["debt_repaid"] = log["args"].get("debtRepaid", 0)
            return result
    except Exception:
        pass

    try:
        full_logs = pool.events.Liquidated().process_receipt(receipt, errors=DISCARD)
        if full_logs:
            log = full_logs[0]
            result["full"] = True
            result["collateral_seized"] = log["args"].get("seized", 0)
            result["debt_repaid"] = 0
            return result
    except Exception:
        pass

    return result


def trigger_flash_loan_attack(
    w3: Web3,
    exploit: Contract,
    attacker_key: str,
    target_address: str,
) -> TxReceipt:
    """execute the full flash loan exploit against a target borrower."""
    return _send_tx(
        w3, exploit, "attack", attacker_key,
        Web3.to_checksum_address(target_address),
    )


def get_health_factor(w3: Web3, pool: Contract, user_address: str) -> int:
    """query health factor of a position (scaled 1e18)."""
    return pool.functions.healthFactor(
        Web3.to_checksum_address(user_address)
    ).call()


def get_position(w3: Web3, pool: Contract, user_address: str) -> dict:
    """query a user's collateral and debt."""
    result = pool.functions.positions(
        Web3.to_checksum_address(user_address)
    ).call()
    # struct Position { collateral, debt, lastInterestTimestamp }
    return {"collateral": result[0], "debt": result[1]}


def get_utilization_rate(w3: Web3, pool: Contract) -> int:
    """query the current utilization rate (scaled 1e18)."""
    return pool.functions.utilizationRate().call()


def get_interest_rate(w3: Web3, pool: Contract) -> int:
    """query the current interest rate from the utilization curve (scaled 1e18)."""
    return pool.functions.currentInterestRate().call()


def advance_blocks(w3: Web3, count: int) -> None:
    """advance the Anvil chain by *count* blocks for interest accrual."""
    w3.provider.make_request("anvil_mine", [hex(count)])


def advance_time(w3: Web3, seconds: int) -> None:
    """advance the Anvil chain timestamp by *seconds* and mine a block.

    Used with the timestamp-based interest accrual in VulnerableLendingPool
    to produce accurate APY calculations regardless of block speed.
    """
    w3.provider.make_request("evm_increaseTime", [seconds])
    w3.provider.make_request("evm_mine", [])


def record_credit_event(
    w3: Web3,
    credit_contract: Contract,
    caller_key: str,
    event_type: str,
    user_address: str,
    amount: int = 0,
    is_deposit: bool = True,
) -> TxReceipt | None:
    """record a credit event on-chain via CreditScoring.sol."""
    addr = Web3.to_checksum_address(user_address)
    if event_type == "borrow":
        return _send_tx(w3, credit_contract, "recordBorrow", caller_key, addr, amount)
    elif event_type == "repayment":
        return _send_tx(w3, credit_contract, "recordRepayment", caller_key, addr, amount, True)
    elif event_type == "liquidation":
        return _send_tx(w3, credit_contract, "recordLiquidation", caller_key, addr)
    elif event_type == "collateral":
        return _send_tx(w3, credit_contract, "recordCollateralChange", caller_key, addr, amount, is_deposit)
    return None


def get_credit_score(w3: Web3, credit_contract: Contract, user_address: str) -> int:
    """query the on-chain credit score (scaled 1e18)."""
    return credit_contract.functions.getScore(
        Web3.to_checksum_address(user_address)
    ).call()


def get_credit_multipliers(w3: Web3, credit_contract: Contract, user_address: str) -> dict:
    """query all credit-derived multipliers (scaled 1e18)."""
    addr = Web3.to_checksum_address(user_address)
    return {
        "borrow_multiplier": credit_contract.functions.borrowMultiplier(addr).call(),
        "interest_multiplier": credit_contract.functions.interestMultiplier(addr).call(),
        "collateral_multiplier": credit_contract.functions.collateralMultiplier(addr).call(),
    }


def deploy_full_stack(url: str = ANVIL_URL, initial_oracle_price: int = 10**18) -> dict:
    """deploy all three contracts and return addresses + contract objects.

    *initial_oracle_price* is the on-chain oracle price (scaled by 1e18).
    default is 1e18 (unit price) so that the collateral/debt ratio maps
    directly to the health factor, making slippage-driven liquidations
    realistic.
    """
    w3 = connect(url)
    admin_key = ANVIL_ACCOUNTS[0]

    registry, r_receipt = deploy_contract(w3, "IdentityRegistry", admin_key)
    credit_scoring, cs_receipt = deploy_contract(
        w3, "CreditScoring", admin_key,
        registry.address,
    )
    pool, p_receipt = deploy_contract(
        w3, "VulnerableLendingPool", admin_key,
        registry.address, initial_oracle_price,
    )
    exploit, e_receipt = deploy_contract(
        w3, "FlashLoanExploit", admin_key,
        pool.address,
    )

    # ── ZK privacy layer (optional — verifier + router) ──────────────
    verifier = None
    router = None
    try:
        verifier, v_receipt = deploy_contract(w3, "Groth16Verifier", admin_key)
        router, ro_receipt = deploy_contract(
            w3, "PrivateOrderRouter", admin_key,
            verifier.address, registry.address, pool.address,
        )
    except Exception:
        pass  # ZK artifacts may not be compiled yet

    # ── ZK-SBT (requires verifier) ──────────────────────────────────
    zk_sbt = None
    if verifier:
        try:
            zk_sbt, _ = deploy_contract(w3, "ZKSoulboundToken", admin_key, verifier.address)
        except Exception:
            pass

    # ── Governance DAO ───────────────────────────────────────────────
    gov_token = None
    gov_dao = None
    try:
        initial_supply = w3.to_wei(1_000_000, "ether")  # 1M GOV tokens
        gov_token, _ = deploy_contract(w3, "GovernanceToken", admin_key, initial_supply)
        gov_dao, _ = deploy_contract(w3, "GovernanceDAO", admin_key, gov_token.address)
    except Exception:
        pass

    result = {
        "w3": w3,
        "registry": registry,
        "credit_scoring": credit_scoring,
        "pool": pool,
        "exploit": exploit,
        "admin_key": admin_key,
        "addresses": {
            "registry": registry.address,
            "credit_scoring": credit_scoring.address,
            "pool": pool.address,
            "exploit": exploit.address,
        },
    }

    if verifier and router:
        result["verifier"] = verifier
        result["router"] = router
        result["addresses"]["verifier"] = verifier.address
        result["addresses"]["router"] = router.address

    if zk_sbt:
        result["zk_sbt"] = zk_sbt
        result["addresses"]["zk_sbt"] = zk_sbt.address

    if gov_token and gov_dao:
        result["gov_token"] = gov_token
        result["gov_dao"] = gov_dao
        result["addresses"]["gov_token"] = gov_token.address
        result["addresses"]["gov_dao"] = gov_dao.address

    return result


def mint_sbt(
    w3: Web3,
    sbt_contract: Contract,
    admin_key: str,
    to_address: str,
    proof_a: list,
    proof_b: list,
    proof_c: list,
    pub_signals: list,
) -> TxReceipt:
    """Mint a ZK-Soulbound Token after proof verification."""
    return _send_tx(
        w3, sbt_contract, "mint", admin_key,
        Web3.to_checksum_address(to_address),
        proof_a, proof_b, proof_c, pub_signals,
    )


def transfer_gov_tokens(
    w3: Web3,
    gov_token: Contract,
    from_key: str,
    to_address: str,
    amount: int,
) -> TxReceipt:
    """Transfer governance tokens for voting power distribution."""
    return _send_tx(
        w3, gov_token, "transfer", from_key,
        Web3.to_checksum_address(to_address), amount,
    )


def create_proposal(
    w3: Web3,
    dao: Contract,
    proposer_key: str,
    description: str,
    target: str,
    call_data: bytes,
) -> tuple[TxReceipt, int]:
    """Create a governance proposal. Returns (receipt, proposal_id)."""
    receipt = _send_tx(
        w3, dao, "propose", proposer_key,
        description,
        Web3.to_checksum_address(target),
        call_data,
    )
    # extract proposal ID from ProposalCreated event
    try:
        logs = dao.events.ProposalCreated().process_receipt(receipt)
        pid = logs[0]["args"]["id"] if logs else 0
    except Exception:
        pid = 0
    return receipt, pid


def vote_proposal(
    w3: Web3,
    dao: Contract,
    voter_key: str,
    proposal_id: int,
    support: bool,
) -> TxReceipt:
    """Cast a vote on a governance proposal."""
    return _send_tx(w3, dao, "vote", voter_key, proposal_id, support)


def finalize_proposal(
    w3: Web3,
    dao: Contract,
    caller_key: str,
    proposal_id: int,
) -> TxReceipt:
    """Finalize voting on a proposal after the period ends."""
    return _send_tx(w3, dao, "finalize", caller_key, proposal_id)


def execute_proposal(
    w3: Web3,
    dao: Contract,
    caller_key: str,
    proposal_id: int,
) -> TxReceipt:
    """Execute a passed governance proposal."""
    return _send_tx(w3, dao, "execute", caller_key, proposal_id)


def deploy_full_stack_on_port(port: int) -> dict:
    """deploy to an Anvil instance on a specific port."""
    return deploy_full_stack(url=f"http://127.0.0.1:{port}")


def spawn_anvil(port: int, timeout: float = 5.0) -> "subprocess.Popen":
    """start an ephemeral Anvil instance on the given port.

    blocks until the RPC endpoint is responsive (up to *timeout* seconds).
    returns the Popen handle — caller is responsible for terminating it.
    """
    import subprocess
    import time

    proc = subprocess.Popen(
        ["anvil", "--port", str(port), "--silent"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    # wait until anvil is responsive
    deadline = time.monotonic() + timeout
    url = f"http://127.0.0.1:{port}"
    while time.monotonic() < deadline:
        try:
            w3 = Web3(Web3.HTTPProvider(url))
            if w3.is_connected():
                return proc
        except Exception:
            pass
        time.sleep(0.1)

    proc.terminate()
    raise TimeoutError(f"anvil on port {port} did not start within {timeout}s")


def kill_anvil(proc: "subprocess.Popen") -> None:
    """terminate an Anvil subprocess and wait for cleanup."""
    if proc is None:
        return
    try:
        proc.terminate()
        proc.wait(timeout=5)
    except Exception:
        proc.kill()


if __name__ == "__main__":
    print("deploying full stack to anvil...")
    stack = deploy_full_stack()
    for name, addr in stack["addresses"].items():
        print(f"  {name:25s} {addr}")
    print("done")
