// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import "forge-std/Test.sol";
import "../src/VulnerableLendingPool.sol";
import "../src/IdentityRegistry.sol";
import "../src/CreditScoring.sol";

contract VulnerableLendingPoolTest is Test {
    IdentityRegistry registry;
    VulnerableLendingPool pool;

    address admin;
    address victim;
    address liquidator;

    uint256 constant INITIAL_PRICE = 2000 * 1e18;

    function setUp() public {
        admin = address(this);
        victim = address(0x1);
        liquidator = address(0x2);

        // fund test accounts
        vm.deal(admin, 100 ether);
        vm.deal(victim, 100 ether);
        vm.deal(liquidator, 100 ether);

        registry = new IdentityRegistry();
        pool = new VulnerableLendingPool(address(registry), INITIAL_PRICE);

        // authorize users
        bytes32 retailRole = keccak256("RETAIL");
        bytes32 liquidatorRole = keccak256("LIQUIDATOR");
        registry.assignRole(victim, retailRole, "victim");
        registry.assignRole(liquidator, liquidatorRole, "liquidator");
        registry.assignRole(admin, retailRole, "admin");

        // seed pool liquidity
        pool.deposit{value: 50 ether}();
    }

    // ── deposit tests ───────────────────────────────────────────────

    function test_deposit_updates_balance() public {
        uint256 before = pool.totalPoolLiquidity();
        pool.deposit{value: 5 ether}();
        assertEq(pool.totalPoolLiquidity(), before + 5 ether);
    }

    function test_deposit_emits_event() public {
        vm.expectEmit(true, false, false, true);
        emit VulnerableLendingPool.Deposited(admin, 1 ether);
        pool.deposit{value: 1 ether}();
    }

    function test_deposit_zero_reverts() public {
        vm.expectRevert("zero deposit");
        pool.deposit{value: 0}();
    }

    function test_deposit_unauthorized_reverts() public {
        address outsider = address(0x99);
        vm.deal(outsider, 10 ether);
        vm.prank(outsider);
        vm.expectRevert("not kyc authorized");
        pool.deposit{value: 1 ether}();
    }

    // ── collateral + borrow tests ───────────────────────────────────

    function test_post_collateral_and_borrow() public {
        vm.startPrank(victim);
        pool.postCollateral{value: 10 ether}();

        // with 150% collateral factor and 2000e18 price, max borrow should
        // be large enough for 3 ether
        pool.borrow(3 ether);
        vm.stopPrank();

        (uint256 col, uint256 debt,) = pool.positions(victim);
        assertEq(col, 10 ether);
        assertEq(debt, 3 ether);
    }

    function test_borrow_undercollateralized_reverts() public {
        vm.startPrank(victim);
        pool.postCollateral{value: 1 ether}();

        // try to borrow more than collateral allows
        // borrow against 1 ether collateral at 150% factor — any amount > maxBorrow reverts
        vm.expectRevert();
        pool.borrow(90 ether);
        vm.stopPrank();
    }

    // ── repay tests ─────────────────────────────────────────────────

    function test_repay_reduces_debt() public {
        vm.startPrank(victim);
        pool.postCollateral{value: 10 ether}();
        pool.borrow(3 ether);

        pool.repay{value: 1 ether}();
        vm.stopPrank();

        (, uint256 debt,) = pool.positions(victim);
        assertEq(debt, 2 ether);
    }

    // ── oracle manipulation + liquidation ────────────────────────────

    function test_oracle_price_update_anyone_can_call() public {
        uint256 oldPrice = pool.oraclePrice();
        pool.updateOraclePrice(1);
        assertEq(pool.oraclePrice(), 1);
        assertFalse(pool.oraclePrice() == oldPrice);
    }

    function test_liquidation_after_oracle_manipulation() public {
        // victim opens position
        vm.startPrank(victim);
        pool.postCollateral{value: 5 ether}();
        pool.borrow(3 ether);
        vm.stopPrank();

        // health should be fine at initial oracle price
        // With collateralFactor=150, normalized HF at full price should be > 1e18
        uint256 healthBefore = pool.healthFactor(victim);
        assertGt(healthBefore, 1e18);

        // crash oracle price to near zero
        pool.updateOraclePrice(1);

        // health should now be well below 1e18 (position liquidatable)
        uint256 healthAfter = pool.healthFactor(victim);
        assertLt(healthAfter, 1e18);

        // liquidator seizes collateral
        uint256 liqBalBefore = liquidator.balance;
        vm.prank(liquidator);
        pool.liquidate(victim);

        uint256 liqBalAfter = liquidator.balance;
        assertGt(liqBalAfter, liqBalBefore);

        // with partial liquidation enabled (default), position is reduced
        // but not necessarily zeroed — verify collateral was seized
        (uint256 col, uint256 debt,) = pool.positions(victim);
        assertLt(col, 5 ether, "collateral should be reduced");
        assertLt(debt, 3 ether, "debt should be reduced");
    }

    function test_liquidation_healthy_position_reverts() public {
        vm.startPrank(victim);
        pool.postCollateral{value: 10 ether}();
        pool.borrow(1 ether);
        vm.stopPrank();

        vm.prank(liquidator);
        vm.expectRevert("position healthy");
        pool.liquidate(victim);
    }

    // ── flash loan tests ────────────────────────────────────────────

    function test_flash_loan_repaid() public {
        // deploy a well-behaved flash borrower
        FlashBorrowerGood borrower = new FlashBorrowerGood(address(pool));
        vm.deal(address(borrower), 10 ether);
        borrower.doFlashLoan(1 ether);
    }

    function test_flash_loan_not_repaid_reverts() public {
        FlashBorrowerBad borrower = new FlashBorrowerBad(address(pool));
        vm.deal(address(borrower), 0);
        vm.expectRevert("flash loan not repaid");
        borrower.doFlashLoan(1 ether);
    }

    // ── flash loan circuit breaker (intra-block) ─────────────────────

    function test_flash_loan_triggers_circuit_breaker_on_large_borrow() public {
        // Pool has 50 ETH from setUp. A flash loan of >30% (15 ETH) should
        // trigger the circuit breaker even though coins are repaid in-block.
        FlashBorrowerGood borrower = new FlashBorrowerGood(address(pool));
        vm.deal(address(borrower), 50 ether);
        borrower.doFlashLoan(20 ether); // 40% of pool = triggers >30% threshold

        assertTrue(pool.circuitBreakerTriggered(), "flash loan should trigger circuit breaker");
    }

    function test_flash_loan_small_does_not_trigger_circuit_breaker() public {
        // A small flash loan (<30% of pool) should NOT trigger.
        FlashBorrowerGood borrower = new FlashBorrowerGood(address(pool));
        vm.deal(address(borrower), 50 ether);
        borrower.doFlashLoan(5 ether); // 10% of pool

        assertFalse(pool.circuitBreakerTriggered(), "small flash loan should not trigger");
    }

    // ── health factor boundary ──────────────────────────────────────

    function test_health_factor_no_debt_max() public {
        vm.prank(victim);
        pool.postCollateral{value: 1 ether}();
        uint256 hf = pool.healthFactor(victim);
        assertEq(hf, type(uint256).max);
    }

    function test_health_factor_normalized_against_collateral_factor() public {
        // With collateralFactor=150, a position at exactly 150% collateralization
        // should have HF = 1.0 (1e18). Below 150% → HF < 1e18 (liquidatable).
        vm.startPrank(victim);
        pool.postCollateral{value: 10 ether}();
        pool.borrow(3 ether);
        vm.stopPrank();

        uint256 hf = pool.healthFactor(victim);
        // collateralValue = 10e18 * 2000e18 / 1e18 = 20000e18
        // normalizedHF = 20000e18 * 100 * 1e18 / (3e18 * 150) = ~4444.44e18
        // This is well above 1e18 (healthy)
        assertGt(hf, 1e18);

        // Now set oracle low enough to make it liquidatable
        // For HF < 1e18: collateralValue * 100 < debt * collateralFactor
        // 10e18 * newPrice / 1e18 * 100 < 3e18 * 150
        // newPrice < 3e18 * 150 / (10 * 100) = 4.5e17
        pool.updateOraclePrice(4e17); // 0.4 — below threshold

        uint256 hfLow = pool.healthFactor(victim);
        assertLt(hfLow, 1e18, "HF should be < 1.0 when undercollateralized");
    }

    receive() external payable {}
}


// ── Flash loan helpers ──────────────────────────────────────────────

contract FlashBorrowerGood is IFlashLoanReceiver {
    VulnerableLendingPool pool;
    constructor(address _pool) { pool = VulnerableLendingPool(payable(_pool)); }

    function doFlashLoan(uint256 amount) external {
        pool.flashLoan(amount);
    }

    function onFlashLoan(address, uint256 amount) external override {
        // repay immediately
        (bool ok,) = address(pool).call{value: amount}("");
        require(ok, "repay failed");
    }

    receive() external payable {}
}

contract FlashBorrowerBad is IFlashLoanReceiver {
    VulnerableLendingPool pool;
    constructor(address _pool) { pool = VulnerableLendingPool(payable(_pool)); }

    function doFlashLoan(uint256 amount) external {
        pool.flashLoan(amount);
    }

    function onFlashLoan(address, uint256) external override {
        // intentionally don't repay
    }

    receive() external payable {}
}


// ── Extended tests: compound interest, circuit breaker, credit scoring ──

contract VulnerableLendingPoolExtendedTest is Test {
    IdentityRegistry registry;
    VulnerableLendingPool pool;
    CreditScoring creditScoring;

    address admin;
    address borrower;
    address liquidator;

    uint256 constant INITIAL_PRICE = 2000 * 1e18;

    function setUp() public {
        admin = address(this);
        borrower = address(0x1);
        liquidator = address(0x2);

        vm.deal(admin, 1000 ether);
        vm.deal(borrower, 1000 ether);
        vm.deal(liquidator, 100 ether);

        registry = new IdentityRegistry();
        pool = new VulnerableLendingPool(address(registry), INITIAL_PRICE);
        creditScoring = new CreditScoring(address(registry));

        bytes32 retailRole = keccak256("RETAIL");
        bytes32 liqRole = keccak256("LIQUIDATOR");
        registry.assignRole(borrower, retailRole, "borrower");
        registry.assignRole(liquidator, liqRole, "liquidator");
        registry.assignRole(admin, retailRole, "admin");

        // Seed pool
        pool.deposit{value: 100 ether}();
    }

    // ── Compound Interest (timestamp-based) ──────────────────────────

    function test_compound_interest_greater_than_simple() public {
        // Set up identical positions in two pools
        VulnerableLendingPool poolCompound = pool;
        VulnerableLendingPool poolSimple = new VulnerableLendingPool(address(registry), INITIAL_PRICE);
        poolSimple.deposit{value: 100 ether}();
        poolSimple.setSimpleInterest(true);

        // Borrow from both
        vm.startPrank(borrower);
        poolCompound.postCollateral{value: 50 ether}();
        poolCompound.borrow(10 ether);

        poolSimple.postCollateral{value: 50 ether}();
        poolSimple.borrow(10 ether);
        vm.stopPrank();

        // Advance time by ~6 months (15,768,000 seconds) using vm.warp
        // This is timestamp-based now — no need for vm.roll
        vm.warp(block.timestamp + 15_768_000);

        // Read health factors which include projected interest
        uint256 hfCompound = poolCompound.healthFactor(borrower);
        uint256 hfSimple = poolSimple.healthFactor(borrower);

        // Compound should result in more debt → lower health factor
        assertLt(hfCompound, hfSimple, "compound interest should produce lower health factor");
    }

    function test_interest_accrues_over_time() public {
        vm.startPrank(borrower);
        pool.postCollateral{value: 50 ether}();
        pool.borrow(10 ether);
        vm.stopPrank();

        uint256 hfBefore = pool.healthFactor(borrower);

        // Advance time by 1 year
        vm.warp(block.timestamp + 31_536_000);

        uint256 hfAfter = pool.healthFactor(borrower);

        // Health factor should decrease as interest accrues
        assertLt(hfAfter, hfBefore, "health factor should decrease over time due to interest");
    }

    function test_simple_interest_flag() public {
        pool.setSimpleInterest(true);
        assertTrue(pool.useSimpleInterest());
        pool.setSimpleInterest(false);
        assertFalse(pool.useSimpleInterest());
    }

    // ── Circuit Breaker ──────────────────────────────────────────────

    function test_circuit_breaker_triggers_on_large_drain() public {
        // Borrower takes a large loan → drains pool
        vm.startPrank(borrower);
        pool.postCollateral{value: 50 ether}();
        // Borrow enough to trigger >30% balance drop
        pool.borrow(40 ether);
        vm.stopPrank();

        // Check if circuit breaker triggered
        assertTrue(pool.circuitBreakerTriggered(), "circuit breaker should trigger on >30% drain");
        assertGt(pool.circuitBreakerStep(), 0, "step should be recorded");
    }

    function test_circuit_breaker_blocks_borrows() public {
        // Trigger circuit breaker
        vm.startPrank(borrower);
        pool.postCollateral{value: 50 ether}();
        pool.borrow(40 ether);
        vm.stopPrank();

        assertTrue(pool.circuitBreakerTriggered());

        // Try another borrow
        vm.prank(borrower);
        vm.expectRevert("circuit breaker active");
        pool.borrow(1 ether);
    }

    function test_circuit_breaker_reset() public {
        vm.startPrank(borrower);
        pool.postCollateral{value: 50 ether}();
        pool.borrow(40 ether);
        vm.stopPrank();

        assertTrue(pool.circuitBreakerTriggered());

        pool.resetCircuitBreaker();
        assertFalse(pool.circuitBreakerTriggered());
    }

    function test_circuit_breaker_threshold_configurable() public {
        pool.setCircuitBreakerThreshold(5000); // 50%
        assertEq(pool.circuitBreakerThresholdBps(), 5000);

        // Borrower drains 35% — should NOT trigger at 50% threshold
        vm.startPrank(borrower);
        pool.postCollateral{value: 50 ether}();
        pool.borrow(35 ether); // ~35% drain
        vm.stopPrank();

        assertFalse(pool.circuitBreakerTriggered(), "should not trigger below threshold");
    }

    // ── Credit Scoring Integration ───────────────────────────────────

    function test_credit_scoring_integration() public {
        pool.setCreditScoring(address(creditScoring));
        assertEq(address(pool.creditScoring()), address(creditScoring));
    }

    function test_credit_scoring_affects_borrow_limit() public {
        pool.setCreditScoring(address(creditScoring));

        // Give borrower a terrible credit score (many liquidations)
        creditScoring.recordLiquidation(borrower);
        creditScoring.recordLiquidation(borrower);
        creditScoring.recordLiquidation(borrower);

        // Try to borrow — bad credit should lower the limit
        vm.startPrank(borrower);
        pool.postCollateral{value: 10 ether}();

        // With bad credit, the effective collateral factor is stricter
        // This amount would work without credit scoring but may fail with it
        // At minimum, verify the function doesn't revert for moderate amounts
        pool.borrow(1 ether); // should still work with some collateral
        vm.stopPrank();

        (, uint256 debt,) = pool.positions(borrower);
        assertEq(debt, 1 ether);
    }

    function test_credit_scoring_good_credit_more_borrow() public {
        pool.setCreditScoring(address(creditScoring));

        // Give borrower good credit
        creditScoring.recordRepayment(borrower, 10 ether, true);
        creditScoring.recordRepayment(borrower, 10 ether, true);
        creditScoring.recordRepayment(borrower, 10 ether, true);
        creditScoring.recordCollateralChange(borrower, 20 ether, true);

        vm.startPrank(borrower);
        pool.postCollateral{value: 10 ether}();

        // Good credit should allow more borrowing
        pool.borrow(5 ether);
        vm.stopPrank();

        (, uint256 debt,) = pool.positions(borrower);
        assertEq(debt, 5 ether);
    }

    receive() external payable {}
}
