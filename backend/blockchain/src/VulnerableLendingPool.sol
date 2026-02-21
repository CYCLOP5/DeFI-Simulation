// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import "./IdentityRegistry.sol";

/// @title IFlashLoanReceiver
/// @notice callback interface for flash loan recipients
interface IFlashLoanReceiver {
    function onFlashLoan(address initiator, uint256 amount) external;
}

/// @title VulnerableLendingPool
/// @notice simulated lending market with intentional oracle manipulation vulnerability
///         only kyc-authorized users can deposit; liquidation uses a mutable price oracle
contract VulnerableLendingPool {
    IdentityRegistry public immutable registry;

    address public owner;
    uint256 public oraclePrice;
    uint256 public collateralFactor;
    uint256 public totalPoolLiquidity;

    uint256 public constant INTEREST_RATE_APY = 10; // 10% APY

    struct Position {
        uint256 collateral;
        uint256 debt;
        uint256 lastUpdateTimestamp;
    }

    mapping(address => Position) public positions;
    mapping(address => uint256) public deposits;

    event Deposited(address indexed user, uint256 amount);
    event Borrowed(address indexed user, uint256 amount);
    event Repaid(address indexed user, uint256 amount);
    event Liquidated(address indexed user, address indexed liquidator, uint256 seized);
    event OraclePriceUpdated(uint256 oldPrice, uint256 newPrice);
    event FlashLoan(address indexed receiver, uint256 amount);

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
    }

    function _accrueInterest(address user) internal {
        Position storage pos = positions[user];
        if (pos.debt > 0 && pos.lastUpdateTimestamp > 0) {
            uint256 timeElapsed = block.timestamp - pos.lastUpdateTimestamp;
            // Simple interest approximation
            uint256 interest = (pos.debt * INTEREST_RATE_APY * timeElapsed) / (100 * 31536000);
            pos.debt += interest;
        }
        pos.lastUpdateTimestamp = block.timestamp;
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

        pos.debt += amount;
        totalPoolLiquidity -= amount;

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
        emit Repaid(msg.sender, msg.value);
    }

    /// @notice liquidate an undercollateralized position
    ///         vulnerability: uses mutable oraclePrice which can be manipulated
    function liquidate(address target) external {
        require(registry.isLiquidator(msg.sender) || registry.isAuthorized(msg.sender), "not authorized");
        _accrueInterest(target);

        Position storage pos = positions[target];
        require(pos.debt > 0, "no debt");

        uint256 collateralValue = (pos.collateral * oraclePrice) / 1e18;
        require(collateralValue < (pos.debt * collateralFactor) / 100, "position healthy");

        // Partial Liquidation: Close up to 50% of the debt
        uint256 closeFactorPct = 50; 
        uint256 seized = (pos.collateral * closeFactorPct) / 100;
        uint256 debtCleared = (pos.debt * closeFactorPct) / 100;

        pos.collateral -= seized;
        pos.debt -= debtCleared;

        (bool ok, ) = msg.sender.call{value: seized}("");
        require(ok, "seize transfer failed");
        emit Liquidated(target, msg.sender, seized);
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
        if (pos.lastUpdateTimestamp > 0) {
            uint256 timeElapsed = block.timestamp - pos.lastUpdateTimestamp;
            uint256 interest = (pos.debt * INTEREST_RATE_APY * timeElapsed) / (100 * 31536000);
            latestDebt += interest;
        }

        uint256 collateralValue = (pos.collateral * oraclePrice) / 1e18;
        return (collateralValue * 1e18) / latestDebt;
    }

    receive() external payable {
        totalPoolLiquidity += msg.value;
    }
}
