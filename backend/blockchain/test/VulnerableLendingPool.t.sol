// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import "forge-std/Test.sol";
import "../src/VulnerableLendingPool.sol";
import "../src/IdentityRegistry.sol";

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
        uint256 healthBefore = pool.healthFactor(victim);
        assertGt(healthBefore, 1e18);

        // crash oracle price to near zero
        pool.updateOraclePrice(1);

        // health should now be below 1e18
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

    // ── health factor boundary ──────────────────────────────────────

    function test_health_factor_no_debt_max() public {
        vm.prank(victim);
        pool.postCollateral{value: 1 ether}();
        uint256 hf = pool.healthFactor(victim);
        assertEq(hf, type(uint256).max);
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
