// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import "./IdentityRegistry.sol";

/// @title CreditScoring
/// @notice Dynamic on-chain credit and reputation scoring for DeFi participants.
///         Tracks repayment history, collateral behavior, exposure concentration,
///         and interaction quality to produce real-time credit scores that adjust
///         borrowing limits, interest rate multipliers, and collateral requirements.
contract CreditScoring {
    IdentityRegistry public immutable registry;
    address public owner;

    /// @dev Score scaled by 1e18. Range: 0 (worst) to 1000e18 (perfect).
    uint256 public constant MAX_SCORE = 1000e18;
    uint256 public constant BASE_SCORE = 500e18;
    uint256 public constant MIN_SCORE = 50e18;

    // ── Score component weights (sum to 100) ─────────────────────────
    uint256 public repaymentWeight   = 35;
    uint256 public collateralWeight  = 25;
    uint256 public exposureWeight    = 20;
    uint256 public interactionWeight = 20;

    struct CreditProfile {
        uint256 score;                 // current composite score (scaled 1e18)
        uint256 totalBorrows;          // lifetime borrow count
        uint256 totalRepayments;       // lifetime on-time repayment count
        uint256 lateRepayments;        // lifetime late/partial repayments
        uint256 liquidationCount;      // times this user was liquidated
        uint256 totalCollateralPosted; // cumulative collateral posted (wei)
        uint256 totalCollateralWithdrawn;
        uint256 peakExposure;          // max outstanding debt ever seen
        uint256 currentExposure;       // current outstanding debt
        uint256 lastUpdateBlock;       // block number of last score update
        uint256 interactionCount;      // total protocol interactions
        uint256 goodInteractions;      // interactions with positive outcome
    }

    mapping(address => CreditProfile) public profiles;

    // ── Derived limits ───────────────────────────────────────────────
    /// @dev borrowMultiplier = score / BASE_SCORE (clamped 0.5x–2.0x)
    /// @dev interestMultiplier = 2.0 - score / MAX_SCORE (clamped 0.5x–2.0x)
    /// @dev collateralRequirement adjusted inversely to score

    event ScoreUpdated(address indexed user, uint256 oldScore, uint256 newScore);
    event RepaymentRecorded(address indexed user, bool onTime, uint256 amount);
    event LiquidationRecorded(address indexed user);
    event CollateralEvent(address indexed user, bool isDeposit, uint256 amount);
    event ExposureUpdated(address indexed user, uint256 exposure);
    event WeightsUpdated(uint256 repay, uint256 collateral, uint256 exposure, uint256 interaction);

    modifier onlyOwner() {
        require(msg.sender == owner, "not owner");
        _;
    }

    constructor(address _registry) {
        registry = IdentityRegistry(_registry);
        owner = msg.sender;
    }

    // ── Admin ────────────────────────────────────────────────────────

    /// @notice Adjust scoring weights (must sum to 100)
    function setWeights(
        uint256 _repay,
        uint256 _collateral,
        uint256 _exposure,
        uint256 _interaction
    ) external onlyOwner {
        require(_repay + _collateral + _exposure + _interaction == 100, "weights must sum to 100");
        repaymentWeight = _repay;
        collateralWeight = _collateral;
        exposureWeight = _exposure;
        interactionWeight = _interaction;
        emit WeightsUpdated(_repay, _collateral, _exposure, _interaction);
    }

    // ── Score Recording Functions ────────────────────────────────────

    /// @notice Record a repayment event (called by lending pool or simulation)
    function recordRepayment(address user, uint256 amount, bool onTime) external {
        CreditProfile storage p = profiles[user];
        _ensureInitialized(p);

        p.totalRepayments += 1;
        if (!onTime) {
            p.lateRepayments += 1;
        }
        p.goodInteractions += onTime ? 1 : 0;
        p.interactionCount += 1;

        if (p.currentExposure >= amount) {
            p.currentExposure -= amount;
        } else {
            p.currentExposure = 0;
        }

        _recomputeScore(user);
        emit RepaymentRecorded(user, onTime, amount);
    }

    /// @notice Record a borrow event
    function recordBorrow(address user, uint256 amount) external {
        CreditProfile storage p = profiles[user];
        _ensureInitialized(p);

        p.totalBorrows += 1;
        p.currentExposure += amount;
        if (p.currentExposure > p.peakExposure) {
            p.peakExposure = p.currentExposure;
        }
        p.interactionCount += 1;

        _recomputeScore(user);
        emit ExposureUpdated(user, p.currentExposure);
    }

    /// @notice Record a liquidation (negative credit event)
    function recordLiquidation(address user) external {
        CreditProfile storage p = profiles[user];
        _ensureInitialized(p);

        p.liquidationCount += 1;
        p.currentExposure = 0;
        p.interactionCount += 1;

        _recomputeScore(user);
        emit LiquidationRecorded(user);
    }

    /// @notice Record collateral deposit or withdrawal
    function recordCollateralChange(address user, uint256 amount, bool isDeposit) external {
        CreditProfile storage p = profiles[user];
        _ensureInitialized(p);

        if (isDeposit) {
            p.totalCollateralPosted += amount;
        } else {
            p.totalCollateralWithdrawn += amount;
        }
        p.interactionCount += 1;
        p.goodInteractions += isDeposit ? 1 : 0;

        _recomputeScore(user);
        emit CollateralEvent(user, isDeposit, amount);
    }

    // ── Score Computation ────────────────────────────────────────────

    function _ensureInitialized(CreditProfile storage p) internal {
        if (p.lastUpdateBlock == 0) {
            p.score = BASE_SCORE;
            p.lastUpdateBlock = block.number;
        }
    }

    function _recomputeScore(address user) internal {
        CreditProfile storage p = profiles[user];

        // 1. Repayment sub-score (0–1000e18)
        uint256 repayScore;
        if (p.totalRepayments + p.lateRepayments > 0) {
            uint256 goodRate = (p.totalRepayments * 1e18) /
                (p.totalRepayments + p.lateRepayments);
            repayScore = (MAX_SCORE * goodRate) / 1e18;
            // Penalty for liquidations
            if (p.liquidationCount > 0) {
                uint256 penalty = (p.liquidationCount * MAX_SCORE) / 10;
                repayScore = repayScore > penalty ? repayScore - penalty : MIN_SCORE;
            }
        } else {
            repayScore = BASE_SCORE; // neutral if no history
        }

        // 2. Collateral sub-score
        uint256 collatScore;
        if (p.totalCollateralPosted > 0) {
            uint256 retainRatio = ((p.totalCollateralPosted - p.totalCollateralWithdrawn) * 1e18) /
                p.totalCollateralPosted;
            collatScore = (MAX_SCORE * retainRatio) / 1e18;
        } else {
            collatScore = BASE_SCORE;
        }

        // 3. Exposure sub-score (lower current exposure relative to peak = better)
        uint256 exposureScore;
        if (p.peakExposure > 0) {
            uint256 utilizationInv = ((p.peakExposure - p.currentExposure) * 1e18) /
                p.peakExposure;
            exposureScore = (MAX_SCORE * utilizationInv) / 1e18;
        } else {
            exposureScore = MAX_SCORE; // no exposure = perfect
        }

        // 4. Interaction quality sub-score
        uint256 interactScore;
        if (p.interactionCount > 0) {
            uint256 qualityRate = (p.goodInteractions * 1e18) / p.interactionCount;
            interactScore = (MAX_SCORE * qualityRate) / 1e18;
        } else {
            interactScore = BASE_SCORE;
        }

        // Weighted composite
        uint256 oldScore = p.score;
        uint256 composite = (repayScore * repaymentWeight +
                             collatScore * collateralWeight +
                             exposureScore * exposureWeight +
                             interactScore * interactionWeight) / 100;

        // Clamp
        if (composite < MIN_SCORE) composite = MIN_SCORE;
        if (composite > MAX_SCORE) composite = MAX_SCORE;

        p.score = composite;
        p.lastUpdateBlock = block.number;

        emit ScoreUpdated(user, oldScore, composite);
    }

    // ── View Functions ───────────────────────────────────────────────

    /// @notice Get the current credit score (scaled 1e18)
    function getScore(address user) external view returns (uint256) {
        CreditProfile memory p = profiles[user];
        return p.lastUpdateBlock == 0 ? BASE_SCORE : p.score;
    }

    /// @notice Borrow limit multiplier (scaled 1e18). 1e18 = 1.0x.
    ///         Range: 0.5e18 to 2.0e18 based on credit score.
    function borrowMultiplier(address user) external view returns (uint256) {
        uint256 score = profiles[user].lastUpdateBlock == 0 ? BASE_SCORE : profiles[user].score;
        // Linear: mult = 0.5 + 1.5 * (score / MAX_SCORE)
        uint256 mult = 5e17 + (15e17 * score) / MAX_SCORE;
        if (mult < 5e17) return 5e17;
        if (mult > 2e18) return 2e18;
        return mult;
    }

    /// @notice Interest rate multiplier (scaled 1e18). Higher score = lower rate.
    ///         Range: 0.5e18 (good credit) to 2.0e18 (bad credit).
    function interestMultiplier(address user) external view returns (uint256) {
        uint256 score = profiles[user].lastUpdateBlock == 0 ? BASE_SCORE : profiles[user].score;
        // Inverse: mult = 2.0 - 1.5 * (score / MAX_SCORE)
        uint256 mult = 2e18 - (15e17 * score) / MAX_SCORE;
        if (mult < 5e17) return 5e17;
        if (mult > 2e18) return 2e18;
        return mult;
    }

    /// @notice Collateral requirement multiplier (scaled 1e18).
    ///         Higher score = lower collateral needed.
    ///         Range: 1.0e18 (good) to 2.0e18 (bad).
    function collateralMultiplier(address user) external view returns (uint256) {
        uint256 score = profiles[user].lastUpdateBlock == 0 ? BASE_SCORE : profiles[user].score;
        // Inverse: mult = 2.0 - (score / MAX_SCORE)
        uint256 mult = 2e18 - (1e18 * score) / MAX_SCORE;
        if (mult < 1e18) return 1e18;
        if (mult > 2e18) return 2e18;
        return mult;
    }

    /// @notice Full profile view
    function getProfile(address user) external view returns (
        uint256 score,
        uint256 totalBorrows,
        uint256 totalRepayments,
        uint256 lateRepayments,
        uint256 liquidationCount,
        uint256 currentExposure,
        uint256 interactionCount
    ) {
        CreditProfile memory p = profiles[user];
        return (
            p.lastUpdateBlock == 0 ? BASE_SCORE : p.score,
            p.totalBorrows,
            p.totalRepayments,
            p.lateRepayments,
            p.liquidationCount,
            p.currentExposure,
            p.interactionCount
        );
    }
}
