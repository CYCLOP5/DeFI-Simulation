// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import "./IdentityRegistry.sol";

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

    uint256 public constant INTEREST_RATE_APY = 10; // 10% APY

    struct Position {
        uint256 collateral;
        uint256 debt;
        uint256 lastInterestBlock;         // block when interest was last accrued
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

    /// @notice Accrue interest on a user's position
    function _accrueInterest(address user) internal {
        Position storage pos = positions[user];
        if (pos.debt == 0 || pos.lastInterestBlock == 0) {
            pos.lastInterestBlock = block.number;
            return;
        }
        uint256 blocksPassed = block.number - pos.lastInterestBlock;
        if (blocksPassed == 0) return;

        uint256 rate = currentInterestRate();
        // Simplified: interest = debt * rate * blocks / BLOCKS_PER_YEAR
        // Using ~2_628_000 blocks/year for 12s blocks
        uint256 interest = (pos.debt * rate * blocksPassed) / (2_628_000 * 1e18);
        if (interest > 0) {
            pos.debt += interest;
            totalBorrowed += interest;
            emit InterestAccrued(user, interest);
        }
        pos.lastInterestBlock = block.number;
    }

    /// @notice deposit eth as pool liquidity — requires kyc authorization
    function deposit() external payable onlyAuthorized {
        require(msg.value > 0, "zero deposit");
        deposits[msg.sender] += msg.value;
        totalPoolLiquidity += msg.value;
        emit Deposited(msg.sender, msg.value);
    }

    /// @notice borrow against deposited collateral
    function borrow(uint256 amount) external onlyAuthorized {
        _accrueInterest(msg.sender);
        Position storage pos = positions[msg.sender];
        uint256 maxBorrow = (pos.collateral * oraclePrice * 100) / (collateralFactor * 1e18);
        require(pos.debt + amount <= maxBorrow, "undercollateralized");
        require(amount <= totalPoolLiquidity, "insufficient liquidity");
        if (borrowingCap > 0) {
            require(totalBorrowed + amount <= borrowingCap, "borrowing cap exceeded");
        }

        pos.debt += amount;
        pos.lastInterestBlock = block.number;
        totalPoolLiquidity -= amount;
        totalBorrowed += amount;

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
    ///         no fee, no access control — exploitable by design
    function flashLoan(uint256 amount) external {
        require(amount <= address(this).balance, "insufficient balance");

        uint256 balBefore = address(this).balance;

        (bool ok, ) = msg.sender.call{value: amount}("");
        require(ok, "flash transfer failed");

        IFlashLoanReceiver(msg.sender).onFlashLoan(msg.sender, amount);

        require(address(this).balance >= balBefore, "flash loan not repaid");
        emit FlashLoan(msg.sender, amount);
    }

    /// @notice check health factor of a position (scaled by 1e18)
    function healthFactor(address user) external view returns (uint256) {
        Position memory pos = positions[user];
        if (pos.debt == 0) return type(uint256).max;
        
        uint256 latestDebt = pos.debt;
        if (pos.lastInterestBlock > 0) {
            uint256 blocksPassed = block.number - pos.lastInterestBlock;
            uint256 rate = currentInterestRate();
            uint256 interest = (pos.debt * rate * blocksPassed) / (2_628_000 * 1e18);
            latestDebt += interest;
        }

        uint256 collateralValue = (pos.collateral * oraclePrice) / 1e18;
        return (collateralValue * 1e18) / latestDebt;
    }

    receive() external payable {
        totalPoolLiquidity += msg.value;
    }
}
