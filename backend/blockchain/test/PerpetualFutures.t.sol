// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import "forge-std/Test.sol";
import "../src/PerpetualFutures.sol";
import "../src/IdentityRegistry.sol";

contract PerpetualFuturesTest is Test {
    IdentityRegistry registry;
    PerpetualFutures perps;

    address admin;
    address traderA;
    address traderB;
    address liquidatorAddr;

    uint256 constant INITIAL_PRICE = 2000e18;
    uint256 constant FUNDING_INTERVAL = 100; // blocks

    function setUp() public {
        admin = address(this);
        traderA = address(0x1);
        traderB = address(0x2);
        liquidatorAddr = address(0x3);

        vm.deal(admin, 1000 ether);
        vm.deal(traderA, 1000 ether);
        vm.deal(traderB, 1000 ether);
        vm.deal(liquidatorAddr, 100 ether);

        registry = new IdentityRegistry();
        perps = new PerpetualFutures(address(registry), INITIAL_PRICE, FUNDING_INTERVAL);

        bytes32 retailRole = keccak256("RETAIL");
        bytes32 liqRole = keccak256("LIQUIDATOR");
        registry.assignRole(traderA, retailRole, "traderA");
        registry.assignRole(traderB, retailRole, "traderB");
        registry.assignRole(liquidatorAddr, liqRole, "liquidator");
        registry.assignRole(admin, retailRole, "admin");

        // Seed insurance fund
        perps.fundInsurance{value: 50 ether}();
    }

    // ── Open Position ────────────────────────────────────────────────

    function test_open_long_position() public {
        vm.startPrank(traderA);
        // 10 ETH margin, 50 ETH notional = 5x leverage
        perps.openPosition{value: 10 ether}(PerpetualFutures.Side.Long, 50 ether);
        vm.stopPrank();

        (
            PerpetualFutures.Side side,
            uint256 size,
            uint256 margin,
            uint256 entryPrice,
            ,
            ,
            bool isOpen
        ) = perps.positions(traderA);

        assertEq(uint8(side), uint8(PerpetualFutures.Side.Long));
        assertEq(size, 50 ether);
        assertEq(margin, 10 ether);
        assertEq(entryPrice, INITIAL_PRICE);
        assertTrue(isOpen);
        assertEq(perps.openInterestLong(), 50 ether);
    }

    function test_open_short_position() public {
        vm.startPrank(traderB);
        perps.openPosition{value: 10 ether}(PerpetualFutures.Side.Short, 50 ether);
        vm.stopPrank();

        (PerpetualFutures.Side side,,,,,, bool isOpen) = perps.positions(traderB);
        assertEq(uint8(side), uint8(PerpetualFutures.Side.Short));
        assertTrue(isOpen);
        assertEq(perps.openInterestShort(), 50 ether);
    }

    function test_open_position_insufficient_margin_reverts() public {
        vm.startPrank(traderA);
        // 1 ETH margin for 50 ETH notional = 50x, but initial margin = 10% = 5 ETH needed
        vm.expectRevert("insufficient initial margin");
        perps.openPosition{value: 1 ether}(PerpetualFutures.Side.Long, 50 ether);
        vm.stopPrank();
    }

    function test_open_position_excess_leverage_reverts() public {
        vm.startPrank(traderA);
        // 1 wei margin for 100 ETH -> way over MAX_LEVERAGE
        vm.expectRevert("invalid leverage");
        perps.openPosition{value: 1}(PerpetualFutures.Side.Long, 100 ether);
        vm.stopPrank();
    }

    function test_open_duplicate_position_reverts() public {
        vm.startPrank(traderA);
        perps.openPosition{value: 10 ether}(PerpetualFutures.Side.Long, 50 ether);
        vm.expectRevert("position already open");
        perps.openPosition{value: 10 ether}(PerpetualFutures.Side.Long, 50 ether);
        vm.stopPrank();
    }

    // ── Close Position ───────────────────────────────────────────────

    function test_close_long_profit() public {
        vm.prank(traderA);
        perps.openPosition{value: 10 ether}(PerpetualFutures.Side.Long, 50 ether);

        // Price up 10%
        perps.updateMarkPrice(2200e18);

        uint256 balBefore = traderA.balance;
        vm.prank(traderA);
        perps.closePosition();
        uint256 balAfter = traderA.balance;

        // PnL = 50 ETH * (2200 - 2000) / 2000 = 5 ETH profit
        // Payout = 10 + 5 = 15 ETH
        assertApproxEqAbs(balAfter - balBefore, 15 ether, 0.01 ether);
    }

    function test_close_short_profit() public {
        vm.prank(traderB);
        perps.openPosition{value: 10 ether}(PerpetualFutures.Side.Short, 50 ether);

        // Price down 10%
        perps.updateMarkPrice(1800e18);

        uint256 balBefore = traderB.balance;
        vm.prank(traderB);
        perps.closePosition();
        uint256 balAfter = traderB.balance;

        // PnL = 50 ETH * (2000 - 1800) / 2000 = 5 ETH profit
        assertApproxEqAbs(balAfter - balBefore, 15 ether, 0.01 ether);
    }

    function test_close_long_loss() public {
        vm.prank(traderA);
        perps.openPosition{value: 10 ether}(PerpetualFutures.Side.Long, 50 ether);

        // Price down 10%
        perps.updateMarkPrice(1800e18);

        uint256 balBefore = traderA.balance;
        vm.prank(traderA);
        perps.closePosition();
        uint256 balAfter = traderA.balance;

        // PnL = 50 * (1800 - 2000) / 2000 = -5 ETH
        // Payout = 10 - 5 = 5 ETH
        assertApproxEqAbs(balAfter - balBefore, 5 ether, 0.01 ether);
    }

    // ── Funding Rate ─────────────────────────────────────────────────

    function test_funding_rate_settles() public {
        // Mark > Index → longs pay shorts
        perps.updateMarkPrice(2100e18);

        // Advance past funding interval
        vm.roll(block.number + FUNDING_INTERVAL + 1);

        perps.settleFunding();

        int256 cumFunding = perps.cumulativeFundingRate();
        // rate = (2100 - 2000) / 2000 = 0.05 = 5e16
        assertGt(cumFunding, 0);
    }

    function test_funding_impacts_long_pnl() public {
        vm.prank(traderA);
        perps.openPosition{value: 20 ether}(PerpetualFutures.Side.Long, 100 ether);

        // Mark premium: longs pay
        perps.updateMarkPrice(2100e18);
        vm.roll(block.number + FUNDING_INTERVAL + 1);
        perps.settleFunding();

        // Check unrealized PnL includes funding
        (int256 pnl, int256 fundingPnl) = perps.getUnrealizedPnL(traderA);
        // Price PnL: +5 ETH, but fundingPnl should be negative (longs pay)
        assertGt(pnl, 0);
        assertLt(fundingPnl, 0);
    }

    // ── Liquidation ──────────────────────────────────────────────────

    function test_liquidate_underwater_long() public {
        vm.prank(traderA);
        // 10 ETH margin, 50 ETH notional, 5x leverage
        perps.openPosition{value: 10 ether}(PerpetualFutures.Side.Long, 50 ether);

        // Price drops 18% → margin ratio well below maintenance (5%)
        perps.updateMarkPrice(1640e18);

        assertTrue(perps.isLiquidatable(traderA));

        uint256 liqBal = liquidatorAddr.balance;
        vm.prank(liquidatorAddr);
        perps.liquidatePosition(traderA);

        assertGt(liquidatorAddr.balance, liqBal, "liquidator should receive reward");
        (,,,,,, bool isOpen) = perps.positions(traderA);
        assertFalse(isOpen, "position should be closed");
    }

    function test_liquidate_healthy_position_reverts() public {
        vm.prank(traderA);
        perps.openPosition{value: 10 ether}(PerpetualFutures.Side.Long, 50 ether);

        assertFalse(perps.isLiquidatable(traderA));

        vm.prank(liquidatorAddr);
        vm.expectRevert("position healthy");
        perps.liquidatePosition(traderA);
    }

    // ── Add Margin ───────────────────────────────────────────────────

    function test_add_margin() public {
        vm.startPrank(traderA);
        perps.openPosition{value: 10 ether}(PerpetualFutures.Side.Long, 50 ether);
        perps.addMargin{value: 5 ether}();
        vm.stopPrank();

        (, , uint256 margin,,,,) = perps.positions(traderA);
        assertEq(margin, 15 ether);
    }

    // ── View Functions ───────────────────────────────────────────────

    function test_effective_leverage() public {
        vm.prank(traderA);
        perps.openPosition{value: 10 ether}(PerpetualFutures.Side.Long, 50 ether);

        uint256 lev = perps.effectiveLeverage(traderA);
        // 50/10 = 5x → 5e18
        assertApproxEqAbs(lev, 5e18, 0.1e18);
    }

    function test_margin_ratio() public {
        vm.prank(traderA);
        perps.openPosition{value: 10 ether}(PerpetualFutures.Side.Long, 50 ether);

        int256 mr = perps.marginRatio(traderA);
        // 10/50 = 20% = 2000 bps
        assertEq(mr, 2000);
    }

    function test_current_funding_rate() public {
        perps.updateMarkPrice(2100e18);
        int256 rate = perps.currentFundingRate();
        // (2100 - 2000) / 2000 = 0.05 = 5e16
        assertEq(rate, 5e16);
    }

    // ── Price Updates ────────────────────────────────────────────────

    function test_update_index_price() public {
        perps.updateIndexPrice(1500e18);
        assertEq(perps.indexPrice(), 1500e18);
    }

    function test_update_mark_price() public {
        perps.updateMarkPrice(2500e18);
        assertEq(perps.markPrice(), 2500e18);
    }

    function test_update_price_zero_reverts() public {
        vm.expectRevert("zero price");
        perps.updateIndexPrice(0);
    }

    receive() external payable {}
}
