// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import "./IdentityRegistry.sol";
import "./CreditScoring.sol";

/// @title IFlashLoanReceiver
/// @notice callback interface for flash loan recipients
interface IFlashLoanReceiver {
    function onFlashLoan(address initiator, uint256 amount) external;
}

/// @title VulnerableLendingPool
/// @notice simulated lending market with intentional oracle manipulation vulnerability.
///         supports adjustable collateral ratios, interest rate curves, borrowing caps,
///         and partial/full liquidation strategies for institutional DeFi simulation.
contract VulnerableLendingPool {
    IdentityRegistry public immutable registry;

    address public owner;
    uint256 public oraclePrice;
    uint256 public collateralFactor;       // e.g. 150 = 150%
    uint256 public totalPoolLiquidity;
    uint256 public borrowingCap;           // max total borrows across all users (0 = unlimited)

    // ── Interest rate model ──────────────────────────────────────────
    uint256 public baseInterestRate;       // scaled 1e18 (e.g. 2e16 = 2%)
    uint256 public slopeRate;              // rate increase per utilization point
    uint256 public optimalUtilization;     // target utilization (scaled 1e18)
    uint256 public totalBorrowed;          // aggregate outstanding debt

    // ── Liquidation config ───────────────────────────────────────────
    uint256 public liquidationBonus;       // bonus collateral % to liquidator (e.g. 5 = 5%)
    bool    public partialLiquidation;     // if true, liquidators seize proportionally

    // ── Credit scoring integration ───────────────────────────────────
    CreditScoring public creditScoring;    // optional — address(0) disables
    bool public useSimpleInterest;         // false = compound (default), true = legacy linear

    // ── Time-based interest accrual ──────────────────────────────────
    uint256 public constant SECONDS_PER_YEAR = 31_536_000;  // 365 days

    // ── Circuit breaker ──────────────────────────────────────────────
    bool    public circuitBreakerTriggered;
    uint256 public circuitBreakerStep;
    uint256 public circuitBreakerThresholdBps; // basis points, e.g. 3000 = 30%
    uint256 private _lastSnapshotValue;        // pool value at last checkpoint
    uint256 private _blockStartLiquidity;      // liquidity at start of current block
    uint256 private _lastRecordedBlock;        // block number of last snapshot

    struct Position {
        uint256 collateral;
        uint256 debt;
        uint256 lastInterestTimestamp;     // timestamp when interest was last accrued
    }

    mapping(address => Position) public positions;
    mapping(address => uint256) public deposits;

    event Deposited(address indexed user, uint256 amount);
    event Borrowed(address indexed user, uint256 amount);
    event Repaid(address indexed user, uint256 amount);
    event Liquidated(address indexed user, address indexed liquidator, uint256 seized);
    event PartialLiquidated(address indexed user, address indexed liquidator, uint256 seized, uint256 debtRepaid);
    event OraclePriceUpdated(uint256 oldPrice, uint256 newPrice);
    event FlashLoan(address indexed receiver, uint256 amount);
    event InterestAccrued(address indexed user, uint256 interest);
    event ParametersUpdated(uint256 colFactor, uint256 baseRate, uint256 slope, uint256 cap);
    event CircuitBreakerTriggered(uint256 step, uint256 previousValue, uint256 currentValue);
    event CircuitBreakerReset();
    event CreditScoringSet(address creditScoring);

    modifier onlyOwner() {
        require(msg.sender == owner, "not owner");
        _;
    }

    modifier onlyAuthorized() {
        require(registry.isAuthorized(msg.sender), "not kyc authorized");
        _;
    }

    constructor(address _registry, uint256 _initialPrice) {
        registry = IdentityRegistry(_registry);
        owner = msg.sender;
        oraclePrice = _initialPrice;
        collateralFactor = 150;
        baseInterestRate = 2e16;        // 2% base rate
        slopeRate = 5e16;               // 5% slope per utilization
        optimalUtilization = 8e17;      // 80% optimal utilization
        borrowingCap = 0;               // unlimited by default
        liquidationBonus = 5;           // 5% bonus
        partialLiquidation = true;      // partial liquidation enabled
        circuitBreakerThresholdBps = 3000; // 30% default
        _lastSnapshotValue = 0;         // initialized on first deposit
    }

    /// @notice Update lending parameters (owner only)
    function updateParameters(
        uint256 _colFactor,
        uint256 _baseRate,
        uint256 _slopeRate,
        uint256 _cap
    ) external onlyOwner {
        collateralFactor = _colFactor;
        baseInterestRate = _baseRate;
        slopeRate = _slopeRate;
        borrowingCap = _cap;
        emit ParametersUpdated(_colFactor, _baseRate, _slopeRate, _cap);
    }

    /// @notice Set the credit scoring contract (address(0) to disable)
    function setCreditScoring(address _creditScoring) external onlyOwner {
        creditScoring = CreditScoring(_creditScoring);
        emit CreditScoringSet(_creditScoring);
    }

    /// @notice Toggle simple (linear) vs compound interest
    function setSimpleInterest(bool _simple) external onlyOwner {
        useSimpleInterest = _simple;
    }

    /// @notice Set circuit breaker threshold in basis points (e.g., 3000 = 30%)
    function setCircuitBreakerThreshold(uint256 _bps) external onlyOwner {
        require(_bps > 0 && _bps <= 10000, "invalid threshold");
        circuitBreakerThresholdBps = _bps;
    }

    /// @notice Reset the circuit breaker (owner only)
    function resetCircuitBreaker() external onlyOwner {
        circuitBreakerTriggered = false;
        circuitBreakerStep = 0;
        _lastSnapshotValue = totalPoolLiquidity;
        _blockStartLiquidity = totalPoolLiquidity;
        _lastRecordedBlock = block.number;
        emit CircuitBreakerReset();
    }

    /// @notice Toggle partial vs full liquidation
    function setPartialLiquidation(bool _enabled) external onlyOwner {
        partialLiquidation = _enabled;
    }

    /// @notice Set liquidation bonus percentage
    function setLiquidationBonus(uint256 _bonus) external onlyOwner {
        require(_bonus <= 50, "bonus too high");
        liquidationBonus = _bonus;
    }

    /// @notice Current utilization rate (scaled 1e18)
    function utilizationRate() public view returns (uint256) {
        uint256 totalCapital = totalPoolLiquidity + totalBorrowed;
        if (totalCapital == 0) return 0;
        return (totalBorrowed * 1e18) / totalCapital;
    }

    /// @notice Current interest rate based on utilization curve (scaled 1e18)
    function currentInterestRate() public view returns (uint256) {
        uint256 util = utilizationRate();
        if (util <= optimalUtilization) {
            return baseInterestRate + (slopeRate * util) / 1e18;
        } else {
            // Jump rate above optimal
            uint256 excess = util - optimalUtilization;
            return baseInterestRate + slopeRate + (slopeRate * 3 * excess) / 1e18;
        }
    }

    /// @notice Accrue interest on a user's position.
    ///         Default mode: per-second compounding via rpow (MakerDAO-style).
    ///         Legacy mode:  simple linear interest (set useSimpleInterest = true).
    ///         Uses block.timestamp for correct APY regardless of block speed.
    function _accrueInterest(address user) internal {
        Position storage pos = positions[user];
        if (pos.debt == 0 || pos.lastInterestTimestamp == 0) {
            pos.lastInterestTimestamp = block.timestamp;
            return;
        }
        uint256 elapsed = block.timestamp - pos.lastInterestTimestamp;
        if (elapsed == 0) return;

        uint256 rate = currentInterestRate();

        // Apply credit-score interest multiplier if credit scoring is set
        if (address(creditScoring) != address(0)) {
            uint256 mult = creditScoring.interestMultiplier(user);
            rate = (rate * mult) / 1e18;
        }

        uint256 newDebt;
        if (useSimpleInterest) {
            // Legacy: linear interest = debt * rate * elapsed / SECONDS_PER_YEAR
            uint256 interest = (pos.debt * rate * elapsed) / (SECONDS_PER_YEAR * 1e18);
            newDebt = pos.debt + interest;
        } else {
            // Compound: newDebt = debt * (1 + ratePerSecond)^elapsed
            // ratePerSecond = rate / SECONDS_PER_YEAR (scaled 1e18)
            uint256 ratePerSecond = rate / SECONDS_PER_YEAR;
            // base = 1e18 + ratePerSecond (represents 1 + r per second)
            uint256 base = 1e18 + ratePerSecond;
            uint256 compoundFactor = _rpow(base, elapsed, 1e18);
            newDebt = (pos.debt * compoundFactor) / 1e18;
        }

        uint256 interest = newDebt > pos.debt ? newDebt - pos.debt : 0;
        if (interest > 0) {
            pos.debt = newDebt;
            totalBorrowed += interest;
            emit InterestAccrued(user, interest);
        }
        pos.lastInterestTimestamp = block.timestamp;
    }

    /// @notice rpow: exponentiation by squaring, x^n (x and result scaled by `base`).
    ///         Adapted from MakerDAO's DSMath for safe fixed-point exponentiation.
    function _rpow(uint256 x, uint256 n, uint256 b) internal pure returns (uint256 z) {
        assembly {
            switch x
            case 0 {
                switch n
                case 0 { z := b }
                default { z := 0 }
            }
            default {
                switch mod(n, 2)
                case 0 { z := b }
                default { z := x }
                let half := div(b, 2)
                for { n := div(n, 2) } n { n := div(n, 2) } {
                    let xx := mul(x, x)
                    if iszero(eq(div(xx, x), x)) { revert(0, 0) }
                    let xxRound := add(xx, half)
                    if lt(xxRound, xx) { revert(0, 0) }
                    x := div(xxRound, b)
                    if mod(n, 2) {
                        let zx := mul(z, x)
                        if and(iszero(iszero(x)), iszero(eq(div(zx, x), z))) { revert(0, 0) }
                        let zxRound := add(zx, half)
                        if lt(zxRound, zx) { revert(0, 0) }
                        z := div(zxRound, b)
                    }
                }
            }
        }
    }

    /// @notice deposit eth as pool liquidity — requires kyc authorization
    function deposit() external payable onlyAuthorized {
        require(msg.value > 0, "zero deposit");
        deposits[msg.sender] += msg.value;
        totalPoolLiquidity += msg.value;
        // Initialize circuit breaker snapshot on first deposit
        if (_lastSnapshotValue == 0) {
            _lastSnapshotValue = totalPoolLiquidity;
        }
        emit Deposited(msg.sender, msg.value);
    }

    /// @notice borrow against deposited collateral
    function borrow(uint256 amount) external onlyAuthorized {
        require(!circuitBreakerTriggered, "circuit breaker active");
        _accrueInterest(msg.sender);
        Position storage pos = positions[msg.sender];

        // Apply credit-score borrow multiplier if set
        uint256 effectiveColFactor = collateralFactor;
        if (address(creditScoring) != address(0)) {
            uint256 borrowMult = creditScoring.borrowMultiplier(msg.sender);
            // Higher borrow multiplier → larger maxBorrow (lower effective col factor)
            // effectiveColFactor = collateralFactor * 1e18 / borrowMult
            effectiveColFactor = (collateralFactor * 1e18) / borrowMult;

            uint256 colMult = creditScoring.collateralMultiplier(msg.sender);
            // Higher collateral multiplier → stricter requirement
            effectiveColFactor = (effectiveColFactor * colMult) / 1e18;
        }

        uint256 maxBorrow = (pos.collateral * oraclePrice * 100) / (effectiveColFactor * 1e18);
        require(pos.debt + amount <= maxBorrow, "undercollateralized");
        require(amount <= totalPoolLiquidity, "insufficient liquidity");
        if (borrowingCap > 0) {
            require(totalBorrowed + amount <= borrowingCap, "borrowing cap exceeded");
        }

        pos.debt += amount;
        pos.lastInterestTimestamp = block.timestamp;
        totalPoolLiquidity -= amount;
        totalBorrowed += amount;

        // Circuit breaker check (after totalPoolLiquidity update)
        _checkCircuitBreaker();

        (bool ok, ) = msg.sender.call{value: amount}("");
        require(ok, "transfer failed");

        emit Borrowed(msg.sender, amount);
    }

    /// @notice post eth collateral for a borrowing position
    function postCollateral() external payable onlyAuthorized {
        require(msg.value > 0, "zero collateral");
        _accrueInterest(msg.sender);
        positions[msg.sender].collateral += msg.value;
    }

    /// @notice repay outstanding debt
    function repay() external payable onlyAuthorized {
        _accrueInterest(msg.sender);
        Position storage pos = positions[msg.sender];
        require(msg.value > 0 && msg.value <= pos.debt, "invalid repay");
        pos.debt -= msg.value;
        totalPoolLiquidity += msg.value;
        totalBorrowed -= msg.value;
        emit Repaid(msg.sender, msg.value);
    }

    /// @notice liquidate an undercollateralized position.
    ///         supports partial (proportional) and full liquidation strategies.
    ///         vulnerability: uses mutable oraclePrice which can be manipulated.
    function liquidate(address target) external {
        require(registry.isLiquidator(msg.sender) || registry.isAuthorized(msg.sender), "not authorized");
        _accrueInterest(target);

        Position storage pos = positions[target];
        require(pos.debt > 0, "no debt");

        uint256 collateralValue = (pos.collateral * oraclePrice) / 1e18;
        require(collateralValue < (pos.debt * collateralFactor) / 100, "position healthy");

        if (partialLiquidation && pos.collateral > 0) {
            // Partial liquidation: seize 50% of collateral + bonus, clear proportional debt
            uint256 halfCollateral = pos.collateral / 2;
            uint256 bonus = (halfCollateral * liquidationBonus) / 100;
            uint256 seized = halfCollateral + bonus;
            if (seized > pos.collateral) seized = pos.collateral;

            uint256 debtRepaid = pos.debt / 2;

            pos.collateral -= seized;
            pos.debt -= debtRepaid;
            totalBorrowed -= debtRepaid;

            (bool ok, ) = msg.sender.call{value: seized}("");
            require(ok, "seize transfer failed");
            emit PartialLiquidated(target, msg.sender, seized, debtRepaid);
        } else {
            // Full liquidation: seize all collateral
            uint256 seized = pos.collateral;
            totalBorrowed -= pos.debt;
            pos.collateral = 0;
            pos.debt = 0;

            (bool ok, ) = msg.sender.call{value: seized}("");
            require(ok, "seize transfer failed");
            emit Liquidated(target, msg.sender, seized);
        }
    }

    /// @notice intentionally vulnerable oracle update — no access control
    ///         anyone can call this to manipulate the price feed
    function updateOraclePrice(uint256 newPrice) external {
        uint256 old = oraclePrice;
        oraclePrice = newPrice;
        emit OraclePriceUpdated(old, newPrice);
    }

    /// @notice flash loan — borrow pool funds with same-tx repayment
    ///         no fee, no access control — exploitable by design.
    ///         circuit breaker tracks intra-block liquidity changes.
    function flashLoan(uint256 amount) external {
        require(amount <= address(this).balance, "insufficient balance");

        uint256 balBefore = address(this).balance;

        // temporarily reduce pool liquidity to trigger circuit breaker check
        totalPoolLiquidity -= amount;
        _checkCircuitBreaker();
        totalPoolLiquidity += amount; // restore before actual transfer

        (bool ok, ) = msg.sender.call{value: amount}("");
        require(ok, "flash transfer failed");

        IFlashLoanReceiver(msg.sender).onFlashLoan(msg.sender, amount);

        require(address(this).balance >= balBefore, "flash loan not repaid");
        emit FlashLoan(msg.sender, amount);
    }

    /// @notice check health factor of a position (scaled by 1e18).
    ///         normalized against collateralFactor so HF < 1e18 always
    ///         means the position is liquidatable (Aave convention).
    function healthFactor(address user) external view returns (uint256) {
        Position memory pos = positions[user];
        if (pos.debt == 0) return type(uint256).max;
        
        uint256 latestDebt = pos.debt;
        if (pos.lastInterestTimestamp > 0) {
            uint256 elapsed = block.timestamp - pos.lastInterestTimestamp;
            uint256 rate = currentInterestRate();
            if (address(creditScoring) != address(0)) {
                uint256 mult = creditScoring.interestMultiplier(user);
                rate = (rate * mult) / 1e18;
            }
            if (useSimpleInterest) {
                uint256 interest = (pos.debt * rate * elapsed) / (SECONDS_PER_YEAR * 1e18);
                latestDebt += interest;
            } else {
                uint256 ratePerSecond = rate / SECONDS_PER_YEAR;
                uint256 base = 1e18 + ratePerSecond;
                uint256 compoundFactor = _rpow(base, elapsed, 1e18);
                latestDebt = (pos.debt * compoundFactor) / 1e18;
            }
        }

        uint256 collateralValue = (pos.collateral * oraclePrice) / 1e18;
        // Normalized: HF = (collateralValue * 100) / (debt * collateralFactor)
        // so HF < 1e18 ↔ position is undercollateralized (liquidatable)
        return (collateralValue * 100 * 1e18) / (latestDebt * collateralFactor);
    }

    // ── Circuit Breaker ──────────────────────────────────────────────

    /// @notice Internal: check if pool liquidity dropped beyond threshold.
    ///         Uses per-block start-of-block snapshot to catch intra-block
    ///         volatility (e.g. flash loans that borrow and repay atomically).
    function _checkCircuitBreaker() internal {
        if (circuitBreakerTriggered) return;
        if (_lastSnapshotValue == 0) {
            _lastSnapshotValue = totalPoolLiquidity;
            _blockStartLiquidity = totalPoolLiquidity;
            _lastRecordedBlock = block.number;
            return;
        }

        // Reset the per-block snapshot at the start of each new block
        if (block.number != _lastRecordedBlock) {
            _blockStartLiquidity = _lastSnapshotValue;
            _lastRecordedBlock = block.number;
        }

        uint256 currentValue = totalPoolLiquidity;
        // Compare against the block-start snapshot (not the ratcheting value)
        // This catches flash loans that drain and repay within a single block
        uint256 referenceValue = _blockStartLiquidity;
        if (currentValue < referenceValue) {
            uint256 drop = referenceValue - currentValue;
            uint256 dropBps = (drop * 10000) / referenceValue;
            if (dropBps >= circuitBreakerThresholdBps) {
                circuitBreakerTriggered = true;
                circuitBreakerStep = block.number;
                emit CircuitBreakerTriggered(block.number, referenceValue, currentValue);
            }
        }
        _lastSnapshotValue = currentValue;
    }

    receive() external payable {
        totalPoolLiquidity += msg.value;
    }
}
