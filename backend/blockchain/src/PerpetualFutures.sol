// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import "./IdentityRegistry.sol";

/// @title PerpetualFutures
/// @notice Simplified perpetual futures exchange with funding rates, leverage,
///         margin requirements, and liquidation mechanics for institutional DeFi simulation.
///
///         Models:
///           - Long/short positions with configurable leverage (up to MAX_LEVERAGE)
///           - Funding rate = (markPrice - indexPrice) / indexPrice per interval
///           - Mark price derived from TWAP; index price from oracle
///           - Liquidation when margin ratio < maintenance margin
///           - Insurance fund absorbs deficit on underwater liquidations
contract PerpetualFutures {
    IdentityRegistry public immutable registry;
    address public owner;

    // ── Price feeds ──────────────────────────────────────────────────
    uint256 public indexPrice;          // oracle / external price (scaled 1e18)
    uint256 public markPrice;           // TWAP / internal price (scaled 1e18)

    // ── Funding ──────────────────────────────────────────────────────
    int256  public cumulativeFundingRate;   // scaled 1e18, positive = longs pay shorts
    uint256 public lastFundingBlock;
    uint256 public fundingInterval;         // blocks between funding settlements (e.g. 7200 ≈ 8h)

    // ── Risk parameters ──────────────────────────────────────────────
    uint256 public constant MAX_LEVERAGE    = 50;        // 50x max
    uint256 public maintenanceMarginBps     = 500;       // 5% in basis points (500/10000)
    uint256 public initialMarginBps         = 1000;      // 10% in basis points
    uint256 public liquidationFeeBps        = 250;       // 2.5% penalty
    uint256 public insuranceFund;

    // ── Aggregate state ──────────────────────────────────────────────
    uint256 public openInterestLong;
    uint256 public openInterestShort;

    enum Side { Long, Short }

    struct Position {
        Side    side;
        uint256 size;             // notional size in wei
        uint256 margin;           // deposited margin in wei
        uint256 entryPrice;       // price at open (scaled 1e18)
        int256  entryFunding;     // cumulativeFundingRate at entry
        uint256 openBlock;        // block when opened
        bool    isOpen;
    }

    mapping(address => Position) public positions;

    // ── Events ───────────────────────────────────────────────────────
    event PositionOpened(address indexed trader, Side side, uint256 size, uint256 margin, uint256 entryPrice, uint256 leverage);
    event PositionClosed(address indexed trader, int256 pnl, uint256 exitPrice);
    event PositionLiquidated(address indexed trader, address indexed liquidator, uint256 size, uint256 margin, uint256 penalty);
    event FundingPaid(int256 fundingRate, uint256 openInterestLong, uint256 openInterestShort);
    event MarginAdded(address indexed trader, uint256 amount);
    event IndexPriceUpdated(uint256 oldPrice, uint256 newPrice);
    event MarkPriceUpdated(uint256 oldPrice, uint256 newPrice);
    event ParametersUpdated(uint256 maintenanceBps, uint256 initialBps, uint256 liquidationFeeBps, uint256 fundingInterval);
    event InsuranceFundContribution(uint256 amount);

    modifier onlyOwner() {
        require(msg.sender == owner, "not owner");
        _;
    }

    modifier onlyAuthorized() {
        require(registry.isAuthorized(msg.sender), "not kyc authorized");
        _;
    }

    constructor(address _registry, uint256 _initialPrice, uint256 _fundingInterval) {
        registry = IdentityRegistry(_registry);
        owner = msg.sender;
        indexPrice = _initialPrice;
        markPrice = _initialPrice;
        fundingInterval = _fundingInterval > 0 ? _fundingInterval : 7200;
        lastFundingBlock = block.number;
    }

    // ── Admin ────────────────────────────────────────────────────────

    function updateParameters(
        uint256 _maintenanceBps,
        uint256 _initialBps,
        uint256 _liqFeeBps,
        uint256 _fundingInterval
    ) external onlyOwner {
        require(_maintenanceBps < _initialBps, "maint >= initial");
        require(_initialBps <= 10000, "initial > 100%");
        maintenanceMarginBps = _maintenanceBps;
        initialMarginBps = _initialBps;
        liquidationFeeBps = _liqFeeBps;
        fundingInterval = _fundingInterval;
        emit ParametersUpdated(_maintenanceBps, _initialBps, _liqFeeBps, _fundingInterval);
    }

    /// @notice Seed or top-up the insurance fund
    function fundInsurance() external payable {
        insuranceFund += msg.value;
        emit InsuranceFundContribution(msg.value);
    }

    // ── Price Updates ────────────────────────────────────────────────

    /// @notice Update the oracle index price (intentionally permissionless for simulation)
    function updateIndexPrice(uint256 newPrice) external {
        require(newPrice > 0, "zero price");
        uint256 old = indexPrice;
        indexPrice = newPrice;
        emit IndexPriceUpdated(old, newPrice);
    }

    /// @notice Update the TWAP mark price (intentionally permissionless for simulation)
    function updateMarkPrice(uint256 newPrice) external {
        require(newPrice > 0, "zero price");
        uint256 old = markPrice;
        markPrice = newPrice;
        emit MarkPriceUpdated(old, newPrice);
    }

    // ── Funding Rate ─────────────────────────────────────────────────

    /// @notice Settle funding rate. Can be called by anyone when interval elapsed.
    ///         fundingRate = (markPrice - indexPrice) / indexPrice
    ///         Positive rate → longs pay shorts; negative → shorts pay longs.
    function settleFunding() public {
        if (block.number < lastFundingBlock + fundingInterval) return;

        uint256 periods = (block.number - lastFundingBlock) / fundingInterval;
        if (periods == 0) return;

        // fundingRate per period, scaled 1e18
        int256 rate;
        if (indexPrice > 0) {
            rate = (int256(markPrice) - int256(indexPrice)) * 1e18 / int256(indexPrice);
        }

        cumulativeFundingRate += rate * int256(periods);
        lastFundingBlock += periods * fundingInterval;

        emit FundingPaid(rate * int256(periods), openInterestLong, openInterestShort);
    }

    // ── Position Management ──────────────────────────────────────────

    /// @notice Open a perpetual futures position
    /// @param side Long or Short
    /// @param size Notional size in wei (e.g., 10 ETH notional)
    function openPosition(Side side, uint256 size) external payable onlyAuthorized {
        require(size > 0, "zero size");
        require(!positions[msg.sender].isOpen, "position already open");

        // Settle any pending funding before state change
        settleFunding();

        // Leverage = size / margin
        uint256 margin = msg.value;
        require(margin > 0, "zero margin");
        uint256 leverage = size / margin;
        require(leverage >= 1 && leverage <= MAX_LEVERAGE, "invalid leverage");

        // Initial margin requirement: margin >= size * initialMarginBps / 10000
        uint256 requiredMargin = (size * initialMarginBps) / 10000;
        require(margin >= requiredMargin, "insufficient initial margin");

        positions[msg.sender] = Position({
            side: side,
            size: size,
            margin: margin,
            entryPrice: markPrice,
            entryFunding: cumulativeFundingRate,
            openBlock: block.number,
            isOpen: true
        });

        if (side == Side.Long) {
            openInterestLong += size;
        } else {
            openInterestShort += size;
        }

        emit PositionOpened(msg.sender, side, size, margin, markPrice, leverage);
    }

    /// @notice Add margin to an existing position to avoid liquidation
    function addMargin() external payable {
        Position storage pos = positions[msg.sender];
        require(pos.isOpen, "no open position");
        require(msg.value > 0, "zero margin");
        pos.margin += msg.value;
        emit MarginAdded(msg.sender, msg.value);
    }

    /// @notice Close one's own position and realize PnL
    function closePosition() external {
        Position storage pos = positions[msg.sender];
        require(pos.isOpen, "no open position");

        settleFunding();

        (int256 pnl, int256 fundingPnl) = _computePnL(pos);
        int256 totalPnl = pnl + fundingPnl;

        // Capture margin before deletion (storage pointer becomes invalid after delete)
        uint256 posMargin = pos.margin;
        _removePosition(msg.sender);

        // Settle: margin + pnl
        int256 payout = int256(posMargin) + totalPnl;
        if (payout > 0) {
            (bool ok, ) = msg.sender.call{value: uint256(payout)}("");
            require(ok, "payout failed");
        }
        // If payout <= 0, trader loses entire margin (absorbed by insurance)
        if (payout < 0 && uint256(-payout) > posMargin) {
            // Deficit: insurance fund covers
            uint256 deficit = uint256(-payout) - posMargin;
            if (deficit <= insuranceFund) {
                insuranceFund -= deficit;
            }
        }

        emit PositionClosed(msg.sender, totalPnl, markPrice);
    }

    /// @notice Liquidate an underwater position. Caller receives liquidation fee.
    function liquidatePosition(address trader) external {
        require(
            registry.isLiquidator(msg.sender) || registry.isAuthorized(msg.sender),
            "not authorized"
        );

        Position storage pos = positions[trader];
        require(pos.isOpen, "no open position");

        settleFunding();

        // Check margin ratio
        (int256 pnl, int256 fundingPnl) = _computePnL(pos);
        int256 totalPnl = pnl + fundingPnl;
        int256 remainingMargin = int256(pos.margin) + totalPnl;

        // Margin ratio = remainingMargin / size
        // Liquidatable when marginRatio < maintenanceMarginBps / 10000
        uint256 requiredMaint = (pos.size * maintenanceMarginBps) / 10000;
        require(remainingMargin < int256(requiredMaint), "position healthy");

        // Liquidation penalty
        uint256 penalty = (pos.margin * liquidationFeeBps) / 10000;
        if (penalty > pos.margin) penalty = pos.margin;

        // Pay liquidator the penalty
        uint256 liquidatorReward = penalty;

        // Remaining margin goes to insurance fund
        uint256 remaining = remainingMargin > 0 ? uint256(remainingMargin) : 0;
        if (remaining > penalty) {
            insuranceFund += remaining - penalty;
        } else if (remaining < penalty) {
            // Underwater: insurance fund covers deficit
            uint256 deficit = penalty - remaining;
            if (deficit <= insuranceFund) {
                insuranceFund -= deficit;
                liquidatorReward = penalty;
            } else {
                liquidatorReward = remaining + insuranceFund;
                insuranceFund = 0;
            }
        }

        uint256 posSize = pos.size;
        uint256 posMargin = pos.margin;
        _removePosition(trader);

        if (liquidatorReward > 0) {
            (bool ok, ) = msg.sender.call{value: liquidatorReward}("");
            require(ok, "liquidator payout failed");
        }

        emit PositionLiquidated(trader, msg.sender, posSize, posMargin, penalty);
    }

    // ── View Functions ───────────────────────────────────────────────

    /// @notice Compute unrealized PnL for a position
    function getUnrealizedPnL(address trader) external view returns (int256 pnl, int256 fundingPnl) {
        Position memory pos = positions[trader];
        if (!pos.isOpen) return (0, 0);
        return _computePnL(pos);
    }

    /// @notice Check if a position is liquidatable at current prices
    function isLiquidatable(address trader) external view returns (bool) {
        Position memory pos = positions[trader];
        if (!pos.isOpen) return false;
        (int256 pnl, int256 fundingPnl) = _computePnL(pos);
        int256 remainingMargin = int256(pos.margin) + pnl + fundingPnl;
        uint256 requiredMaint = (pos.size * maintenanceMarginBps) / 10000;
        return remainingMargin < int256(requiredMaint);
    }

    /// @notice Current effective leverage for a position
    function effectiveLeverage(address trader) external view returns (uint256) {
        Position memory pos = positions[trader];
        if (!pos.isOpen) return 0;
        (int256 pnl, int256 fundingPnl) = _computePnL(pos);
        int256 equity = int256(pos.margin) + pnl + fundingPnl;
        if (equity <= 0) return type(uint256).max; // infinite leverage (underwater)
        return (pos.size * 1e18) / uint256(equity);
    }

    /// @notice Margin ratio in basis points
    function marginRatio(address trader) external view returns (int256) {
        Position memory pos = positions[trader];
        if (!pos.isOpen || pos.size == 0) return 10000; // 100%
        (int256 pnl, int256 fundingPnl) = _computePnL(pos);
        int256 equity = int256(pos.margin) + pnl + fundingPnl;
        return (equity * 10000) / int256(pos.size);
    }

    /// @notice Current funding rate per interval (scaled 1e18)
    function currentFundingRate() external view returns (int256) {
        if (indexPrice == 0) return 0;
        return (int256(markPrice) - int256(indexPrice)) * 1e18 / int256(indexPrice);
    }

    // ── Internals ────────────────────────────────────────────────────

    function _computePnL(Position memory pos) internal view returns (int256 pnl, int256 fundingPnl) {
        // Price PnL
        if (pos.side == Side.Long) {
            pnl = int256(pos.size) * (int256(markPrice) - int256(pos.entryPrice)) / int256(pos.entryPrice);
        } else {
            pnl = int256(pos.size) * (int256(pos.entryPrice) - int256(markPrice)) / int256(pos.entryPrice);
        }

        // Funding PnL: accumulated since entry
        int256 fundingDelta = cumulativeFundingRate - pos.entryFunding;
        if (pos.side == Side.Long) {
            // Longs pay when funding is positive
            fundingPnl = -(int256(pos.size) * fundingDelta) / 1e18;
        } else {
            // Shorts receive when funding is positive
            fundingPnl = (int256(pos.size) * fundingDelta) / 1e18;
        }
    }

    function _removePosition(address trader) internal {
        Position storage pos = positions[trader];
        if (pos.side == Side.Long) {
            openInterestLong = openInterestLong >= pos.size ? openInterestLong - pos.size : 0;
        } else {
            openInterestShort = openInterestShort >= pos.size ? openInterestShort - pos.size : 0;
        }
        delete positions[trader];
    }

    receive() external payable {
        insuranceFund += msg.value;
    }
}
