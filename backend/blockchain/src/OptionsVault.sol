// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import "./IdentityRegistry.sol";

/// @title OptionsVault
/// @notice European-style options contract for institutional DeFi simulation.
///
///         Supports:
///           - Call and put options with strike price and expiry
///           - Black-Scholes–inspired premium pricing (simplified on-chain)
///           - Writer deposits collateral, buyer pays premium
///           - Settlement at expiry (European-style: exercise only at maturity)
///           - Greeks (delta, gamma) as view functions via piecewise approximation
///           - Vault pools writer collateral to back multiple option contracts
contract OptionsVault {
    IdentityRegistry public immutable registry;
    address public owner;

    uint256 public oraclePrice;         // current underlying price (scaled 1e18)
    uint256 public riskFreeRate;        // annualized risk-free rate (scaled 1e18, e.g. 5e16 = 5%)
    uint256 public impliedVolatility;   // annualized IV (scaled 1e18, e.g. 8e17 = 80%)

    uint256 public constant BLOCKS_PER_YEAR = 2_628_000; // ~12s blocks
    uint256 public constant PRECISION = 1e18;

    uint256 public nextOptionId;

    enum OptionType { Call, Put }
    enum OptionState { Active, Exercised, Expired, Cancelled }

    struct Option {
        OptionType  optionType;
        OptionState state;
        address     writer;         // seller who deposited collateral
        address     buyer;          // purchaser of the option
        uint256     strikePrice;    // scaled 1e18
        uint256     premium;        // price paid by buyer (wei)
        uint256     size;           // notional / number of units (scaled 1e18)
        uint256     collateral;     // writer's locked collateral (wei)
        uint256     expiryBlock;    // block number at which option expires
        uint256     createBlock;    // block when written
    }

    mapping(uint256 => Option) public options;

    // ── Aggregate metrics ────────────────────────────────────────────
    uint256 public totalOpenInterest;
    uint256 public totalPremiumsCollected;
    uint256 public totalSettled;

    // ── Events ───────────────────────────────────────────────────────
    event OptionWritten(uint256 indexed optionId, address indexed writer, OptionType optionType, uint256 strikePrice, uint256 size, uint256 premium, uint256 expiryBlock);
    event OptionPurchased(uint256 indexed optionId, address indexed buyer, uint256 premium);
    event OptionExercised(uint256 indexed optionId, address indexed buyer, uint256 payout);
    event OptionExpired(uint256 indexed optionId);
    event OraclePriceUpdated(uint256 oldPrice, uint256 newPrice);
    event IVUpdated(uint256 oldIV, uint256 newIV);
    event OptionCancelled(uint256 indexed optionId);
    event CollateralReturned(uint256 indexed optionId, address indexed writer, uint256 amount);

    modifier onlyOwner() {
        require(msg.sender == owner, "not owner");
        _;
    }

    modifier onlyAuthorized() {
        require(registry.isAuthorized(msg.sender), "not kyc authorized");
        _;
    }

    constructor(address _registry, uint256 _initialPrice, uint256 _iv) {
        registry = IdentityRegistry(_registry);
        owner = msg.sender;
        oraclePrice = _initialPrice;
        impliedVolatility = _iv > 0 ? _iv : 8e17;  // default 80% IV
        riskFreeRate = 5e16;                         // default 5%
    }

    // ── Admin ────────────────────────────────────────────────────────

    function updateOraclePrice(uint256 newPrice) external {
        require(newPrice > 0, "zero price");
        uint256 old = oraclePrice;
        oraclePrice = newPrice;
        emit OraclePriceUpdated(old, newPrice);
    }

    function updateImpliedVolatility(uint256 newIV) external onlyOwner {
        uint256 old = impliedVolatility;
        impliedVolatility = newIV;
        emit IVUpdated(old, newIV);
    }

    function setRiskFreeRate(uint256 _rate) external onlyOwner {
        riskFreeRate = _rate;
    }

    // ── Option Writing ───────────────────────────────────────────────

    /// @notice Write (sell) a new option contract by depositing collateral.
    ///         Premium is calculated via simplified Black-Scholes.
    /// @param optionType Call or Put
    /// @param strikePrice Strike price scaled 1e18
    /// @param size Number of units (scaled 1e18)
    /// @param expiryBlock Block number at expiry
    function writeOption(
        OptionType optionType,
        uint256 strikePrice,
        uint256 size,
        uint256 expiryBlock
    ) external payable onlyAuthorized returns (uint256 optionId) {
        require(strikePrice > 0, "zero strike");
        require(size > 0, "zero size");
        require(expiryBlock > block.number, "expiry in past");
        require(msg.value > 0, "zero collateral");

        // For calls: collateral should cover potential upside (at least `size` worth)
        // For puts:  collateral should cover strike * size / 1e18
        if (optionType == OptionType.Call) {
            require(msg.value >= size, "insufficient call collateral");
        } else {
            uint256 requiredCollateral = (strikePrice * size) / PRECISION;
            require(msg.value >= requiredCollateral, "insufficient put collateral");
        }

        uint256 premium = calculatePremium(optionType, strikePrice, size, expiryBlock);

        optionId = nextOptionId++;
        options[optionId] = Option({
            optionType: optionType,
            state: OptionState.Active,
            writer: msg.sender,
            buyer: address(0),
            strikePrice: strikePrice,
            premium: premium,
            size: size,
            collateral: msg.value,
            expiryBlock: expiryBlock,
            createBlock: block.number
        });

        totalOpenInterest += size;

        emit OptionWritten(optionId, msg.sender, optionType, strikePrice, size, premium, expiryBlock);
    }

    /// @notice Buy an existing option by paying the premium
    function buyOption(uint256 optionId) external payable onlyAuthorized {
        Option storage opt = options[optionId];
        require(opt.state == OptionState.Active, "not active");
        require(opt.buyer == address(0), "already purchased");
        require(block.number < opt.expiryBlock, "expired");
        require(msg.value >= opt.premium, "insufficient premium");

        opt.buyer = msg.sender;
        totalPremiumsCollected += msg.value;

        // Forward premium to writer
        (bool ok, ) = opt.writer.call{value: msg.value}("");
        require(ok, "premium transfer failed");

        emit OptionPurchased(optionId, msg.sender, msg.value);
    }

    /// @notice Exercise an option at or after expiry (European-style)
    function exerciseOption(uint256 optionId) external {
        Option storage opt = options[optionId];
        require(opt.state == OptionState.Active, "not active");
        require(opt.buyer == msg.sender, "not buyer");
        require(block.number >= opt.expiryBlock, "not yet expired");

        uint256 payout = _calculatePayout(opt);
        opt.state = OptionState.Exercised;
        totalOpenInterest = totalOpenInterest >= opt.size ? totalOpenInterest - opt.size : 0;
        totalSettled += payout;

        if (payout > 0) {
            // Payout to buyer from collateral
            uint256 actualPayout = payout > opt.collateral ? opt.collateral : payout;
            uint256 returned = opt.collateral - actualPayout;

            if (actualPayout > 0) {
                (bool ok1, ) = opt.buyer.call{value: actualPayout}("");
                require(ok1, "exercise payout failed");
            }
            // Return remaining collateral to writer
            if (returned > 0) {
                (bool ok2, ) = opt.writer.call{value: returned}("");
                require(ok2, "collateral return failed");
            }

            emit OptionExercised(optionId, msg.sender, actualPayout);
        } else {
            // OTM: return all collateral to writer
            if (opt.collateral > 0) {
                (bool ok, ) = opt.writer.call{value: opt.collateral}("");
                require(ok, "collateral return failed");
            }
            emit OptionExpired(optionId);
        }
    }

    /// @notice Expire an unclaimed option after expiry block — anyone can call
    function expireOption(uint256 optionId) external {
        Option storage opt = options[optionId];
        require(opt.state == OptionState.Active, "not active");
        require(block.number >= opt.expiryBlock, "not yet expired");

        opt.state = OptionState.Expired;
        totalOpenInterest = totalOpenInterest >= opt.size ? totalOpenInterest - opt.size : 0;

        // Return collateral to writer
        if (opt.collateral > 0) {
            (bool ok, ) = opt.writer.call{value: opt.collateral}("");
            require(ok, "collateral return failed");
            emit CollateralReturned(optionId, opt.writer, opt.collateral);
        }

        emit OptionExpired(optionId);
    }

    /// @notice Cancel an option that hasn't been purchased yet
    function cancelOption(uint256 optionId) external {
        Option storage opt = options[optionId];
        require(opt.writer == msg.sender, "not writer");
        require(opt.state == OptionState.Active, "not active");
        require(opt.buyer == address(0), "already purchased");

        opt.state = OptionState.Cancelled;
        totalOpenInterest = totalOpenInterest >= opt.size ? totalOpenInterest - opt.size : 0;

        if (opt.collateral > 0) {
            (bool ok, ) = msg.sender.call{value: opt.collateral}("");
            require(ok, "refund failed");
            emit CollateralReturned(optionId, msg.sender, opt.collateral);
        }

        emit OptionCancelled(optionId);
    }

    // ── Pricing (Simplified Black-Scholes) ───────────────────────────

    /// @notice Calculate the option premium using a simplified Black-Scholes model.
    ///         Uses intrinsic value + time value approximation suitable for on-chain.
    ///
    ///         Approximation:
    ///           premium ≈ intrinsicValue + timeValue
    ///           timeValue ≈ 0.4 * S * σ * √T  (for ATM options, scales with moneyness)
    ///
    /// @return premium in wei
    function calculatePremium(
        OptionType optionType,
        uint256 strikePrice,
        uint256 size,
        uint256 expiryBlock
    ) public view returns (uint256) {
        require(expiryBlock > block.number, "expired");

        uint256 S = oraclePrice;
        uint256 K = strikePrice;
        uint256 blocksToExpiry = expiryBlock - block.number;

        // Time to expiry as fraction of year (scaled 1e18)
        uint256 T = (blocksToExpiry * PRECISION) / BLOCKS_PER_YEAR;
        if (T == 0) T = 1; // minimum

        // Intrinsic value (scaled 1e18)
        uint256 intrinsic;
        if (optionType == OptionType.Call) {
            intrinsic = S > K ? S - K : 0;
        } else {
            intrinsic = K > S ? K - S : 0;
        }

        // Time value ≈ 0.4 * S * σ * √T
        // √T via Babylonian method (integer sqrt of T * 1e18 for precision)
        uint256 sqrtT = _sqrt(T * PRECISION); // result scaled 1e18
        uint256 timeValue = (4e17 * S / PRECISION) * (impliedVolatility * sqrtT / PRECISION) / PRECISION;

        // Moneyness adjustment: reduce time value for deep ITM/OTM
        uint256 moneyness;
        if (S > 0 && K > 0) {
            moneyness = S > K ? (K * PRECISION) / S : (S * PRECISION) / K;
        } else {
            moneyness = PRECISION;
        }
        timeValue = (timeValue * moneyness) / PRECISION;

        // Total premium per unit, then scale by size
        uint256 premiumPerUnit = intrinsic + timeValue;
        return (premiumPerUnit * size) / PRECISION;
    }

    // ── Greeks (Approximations) ──────────────────────────────────────

    /// @notice Approximate delta for an option (scaled 1e18, range: -1e18 to 1e18)
    ///         Delta ≈ moneyness-based sigmoid approximation
    function delta(uint256 optionId) external view returns (int256) {
        Option memory opt = options[optionId];
        if (opt.state != OptionState.Active || block.number >= opt.expiryBlock) return 0;

        uint256 S = oraclePrice;
        uint256 K = opt.strikePrice;

        // d1 proxy: (ln(S/K) + 0.5*σ²*T) / (σ*√T)
        // Simplified: use moneyness ratio as proxy
        int256 logMoneyness;
        if (S >= K) {
            logMoneyness = int256(((S - K) * PRECISION) / K);
        } else {
            logMoneyness = -int256(((K - S) * PRECISION) / K);
        }

        // Sigmoid approximation: delta ≈ 0.5 + 0.5 * tanh(logMoneyness * scaling)
        // For calls, delta is in [0, 1]; for puts, delta is in [-1, 0]
        int256 scaledInput = logMoneyness * 3; // steepness factor
        int256 approxDelta = _tanhApprox(scaledInput);

        // delta = 0.5 + 0.5 * tanh for calls
        int256 callDelta = int256(PRECISION) / 2 + (approxDelta / 2);

        if (opt.optionType == OptionType.Call) {
            return callDelta;
        } else {
            // Put delta = call delta - 1
            return callDelta - int256(PRECISION);
        }
    }

    /// @notice Approximate gamma (rate of change of delta). Scaled 1e18.
    ///         Gamma ≈ peaked near ATM, drops off ITM/OTM
    function gamma(uint256 optionId) external view returns (uint256) {
        Option memory opt = options[optionId];
        if (opt.state != OptionState.Active || block.number >= opt.expiryBlock) return 0;

        uint256 S = oraclePrice;
        uint256 K = opt.strikePrice;
        uint256 blocksToExpiry = opt.expiryBlock > block.number ? opt.expiryBlock - block.number : 1;
        uint256 T = (blocksToExpiry * PRECISION) / BLOCKS_PER_YEAR;
        if (T == 0) T = 1;

        // Gamma peaks at ATM and is proportional to 1/(S * σ * √T)
        uint256 sqrtT = _sqrt(T * PRECISION);
        uint256 denom = (S * impliedVolatility / PRECISION) * sqrtT / PRECISION;
        if (denom == 0) denom = 1;

        // Gaussian-like peak at moneyness = 1
        uint256 moneyness = S > K ? (S * PRECISION) / K : (K * PRECISION) / S;
        // distance from ATM
        uint256 dist = moneyness > PRECISION ? moneyness - PRECISION : PRECISION - moneyness;
        // Gaussian approximation: exp(-0.5 * dist² / σ²T) ≈ max(0, 1 - dist²/(2*σ²*T))
        uint256 vol2T = (impliedVolatility * impliedVolatility / PRECISION) * T / PRECISION;
        if (vol2T == 0) vol2T = 1;
        uint256 expApprox;
        uint256 distSq = (dist * dist) / PRECISION;
        if (distSq < 2 * vol2T) {
            expApprox = PRECISION - (distSq * PRECISION) / (2 * vol2T);
        } else {
            expApprox = 0;
        }

        return (expApprox * PRECISION) / denom;
    }

    /// @notice Intrinsic value of an option at current price
    function intrinsicValue(uint256 optionId) external view returns (uint256) {
        Option memory opt = options[optionId];
        return _calculatePayout(opt);
    }

    /// @notice Time to expiry in blocks
    function timeToExpiry(uint256 optionId) external view returns (uint256) {
        Option memory opt = options[optionId];
        return opt.expiryBlock > block.number ? opt.expiryBlock - block.number : 0;
    }

    // ── Internals ────────────────────────────────────────────────────

    function _calculatePayout(Option memory opt) internal view returns (uint256) {
        uint256 S = oraclePrice;
        uint256 K = opt.strikePrice;
        uint256 payoutPerUnit;

        if (opt.optionType == OptionType.Call) {
            payoutPerUnit = S > K ? S - K : 0;
        } else {
            payoutPerUnit = K > S ? K - S : 0;
        }

        return (payoutPerUnit * opt.size) / PRECISION;
    }

    /// @notice Integer square root via Babylonian method
    function _sqrt(uint256 x) internal pure returns (uint256) {
        if (x == 0) return 0;
        uint256 z = (x + 1) / 2;
        uint256 y = x;
        while (z < y) {
            y = z;
            z = (x / z + z) / 2;
        }
        return y;
    }

    /// @notice Piecewise tanh approximation (input and output scaled 1e18)
    function _tanhApprox(int256 x) internal pure returns (int256) {
        // Clamp to [-3e18, 3e18] for the approximation domain
        int256 MAX = 3e18;
        if (x > MAX) return int256(PRECISION);
        if (x < -MAX) return -int256(PRECISION);

        // tanh(x) ≈ x / (1 + |x|/3)  — Padé-like approximation
        int256 absX = x >= 0 ? x : -x;
        int256 denom = int256(PRECISION) + (absX * int256(PRECISION)) / (3 * int256(PRECISION));
        if (denom == 0) return 0;
        return (x * int256(PRECISION)) / denom;
    }

    receive() external payable {}
}
