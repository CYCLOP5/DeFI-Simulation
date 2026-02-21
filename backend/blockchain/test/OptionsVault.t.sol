// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import "forge-std/Test.sol";
import "../src/OptionsVault.sol";
import "../src/IdentityRegistry.sol";

contract OptionsVaultTest is Test {
    IdentityRegistry registry;
    OptionsVault vault;

    address admin;
    address writer;
    address buyer;

    uint256 constant INITIAL_PRICE = 2000e18;
    uint256 constant IV = 8e17; // 80%

    function setUp() public {
        admin = address(this);
        writer = address(0x1);
        buyer = address(0x2);

        vm.deal(admin, 100_000 ether);
        vm.deal(writer, 100_000 ether);
        vm.deal(buyer, 100_000 ether);

        registry = new IdentityRegistry();
        vault = new OptionsVault(address(registry), INITIAL_PRICE, IV);

        bytes32 retailRole = keccak256("RETAIL");
        registry.assignRole(writer, retailRole, "writer");
        registry.assignRole(buyer, retailRole, "buyer");
        registry.assignRole(admin, retailRole, "admin");
    }

    // ── Write Option ─────────────────────────────────────────────────

    function test_write_call_option() public {
        uint256 expiryBlock = block.number + 100_000;
        vm.prank(writer);
        uint256 optId = vault.writeOption{value: 1 ether}(
            OptionsVault.OptionType.Call,
            2000e18,  // ATM strike
            1 ether,  // size = 1 unit
            expiryBlock
        );

        (
            OptionsVault.OptionType optType,
            OptionsVault.OptionState state,
            address w,
            address b,
            uint256 strike,
            uint256 premium,
            uint256 size,
            uint256 collateral,
            uint256 expiry,
        ) = vault.options(optId);

        assertEq(uint8(optType), uint8(OptionsVault.OptionType.Call));
        assertEq(uint8(state), uint8(OptionsVault.OptionState.Active));
        assertEq(w, writer);
        assertEq(b, address(0));
        assertEq(strike, 2000e18);
        assertGt(premium, 0, "premium should be non-zero");
        assertEq(size, 1 ether);
        assertEq(collateral, 1 ether);
        assertEq(expiry, expiryBlock);
    }

    function test_write_put_option() public {
        uint256 expiryBlock = block.number + 100_000;
        // Put collateral: strike * size / 1e18 = 2000e18 * 10e18 / 1e18 = 20000e18 ≈ 20000 ETH
        // Use smaller size
        vm.prank(writer);
        uint256 optId = vault.writeOption{value: 20 ether}(
            OptionsVault.OptionType.Put,
            2e18,     // low strike for testing
            10 ether,
            block.number + 100_000
        );

        (OptionsVault.OptionType optType,,,,,,,,,) = vault.options(optId);
        assertEq(uint8(optType), uint8(OptionsVault.OptionType.Put));
    }

    function test_write_insufficient_collateral_reverts() public {
        vm.prank(writer);
        vm.expectRevert("insufficient call collateral");
        vault.writeOption{value: 0.5 ether}(
            OptionsVault.OptionType.Call,
            2000e18,
            1 ether,  // need 1 ETH collateral, only sending 0.5
            block.number + 100_000
        );
    }

    // ── Buy Option ───────────────────────────────────────────────────

    function test_buy_option() public {
        uint256 expiryBlock = block.number + 100_000;
        vm.prank(writer);
        uint256 optId = vault.writeOption{value: 1 ether}(
            OptionsVault.OptionType.Call, 2000e18, 1 ether, expiryBlock
        );

        (,,,,, uint256 premium,,,,) = vault.options(optId);

        uint256 writerBalBefore = writer.balance;
        vm.prank(buyer);
        vault.buyOption{value: premium}(optId);

        (,, , address b,,,,,,) = vault.options(optId);
        assertEq(b, buyer);
        assertGt(writer.balance, writerBalBefore, "writer should receive premium");
    }

    function test_buy_already_purchased_reverts() public {
        vm.prank(writer);
        uint256 optId = vault.writeOption{value: 1 ether}(
            OptionsVault.OptionType.Call, 2000e18, 1 ether, block.number + 100_000
        );
        (,,,,, uint256 premium,,,,) = vault.options(optId);

        vm.prank(buyer);
        vault.buyOption{value: premium}(optId);

        vm.prank(buyer);
        vm.expectRevert("already purchased");
        vault.buyOption{value: premium}(optId);
    }

    // ── Exercise Option ──────────────────────────────────────────────

    function test_exercise_itm_call() public {
        uint256 expiryBlock = block.number + 1000;
        vm.prank(writer);
        uint256 optId = vault.writeOption{value: 1 ether}(
            OptionsVault.OptionType.Call, 2000e18, 1 ether, expiryBlock
        );
        (,,,,, uint256 premium,,,,) = vault.options(optId);

        vm.prank(buyer);
        vault.buyOption{value: premium}(optId);

        // Price moves up to 2500 → call is ITM
        vault.updateOraclePrice(2500e18);

        // Roll to expiry
        vm.roll(expiryBlock);

        uint256 buyerBal = buyer.balance;
        vm.prank(buyer);
        vault.exerciseOption(optId);

        assertGt(buyer.balance, buyerBal, "buyer should profit on ITM call");

        (,OptionsVault.OptionState state,,,,,,,,) = vault.options(optId);
        assertEq(uint8(state), uint8(OptionsVault.OptionState.Exercised));
    }

    function test_exercise_otm_call_no_payout() public {
        uint256 expiryBlock = block.number + 1000;
        vm.prank(writer);
        uint256 optId = vault.writeOption{value: 1 ether}(
            OptionsVault.OptionType.Call, 2000e18, 1 ether, expiryBlock
        );
        (,,,,, uint256 premium,,,,) = vault.options(optId);

        vm.prank(buyer);
        vault.buyOption{value: premium}(optId);

        // Price stays at 1800 → call is OTM
        vault.updateOraclePrice(1800e18);
        vm.roll(expiryBlock);

        uint256 writerBal = writer.balance;
        vm.prank(buyer);
        vault.exerciseOption(optId);

        // Writer gets collateral back (OTM, no payout to buyer)
        assertGt(writer.balance, writerBal, "writer should receive collateral back");
    }

    function test_exercise_before_expiry_reverts() public {
        uint256 expiryBlock = block.number + 100_000;
        vm.prank(writer);
        uint256 optId = vault.writeOption{value: 1 ether}(
            OptionsVault.OptionType.Call, 2000e18, 1 ether, expiryBlock
        );
        (,,,,, uint256 premium,,,,) = vault.options(optId);

        vm.prank(buyer);
        vault.buyOption{value: premium}(optId);

        vm.prank(buyer);
        vm.expectRevert("not yet expired");
        vault.exerciseOption(optId);
    }

    // ── Expire / Cancel ──────────────────────────────────────────────

    function test_expire_returns_collateral() public {
        uint256 expiryBlock = block.number + 100;
        vm.prank(writer);
        uint256 optId = vault.writeOption{value: 1 ether}(
            OptionsVault.OptionType.Call, 2000e18, 1 ether, expiryBlock
        );

        vm.roll(expiryBlock);

        uint256 writerBal = writer.balance;
        vault.expireOption(optId);
        assertGt(writer.balance, writerBal, "writer should get collateral back");
    }

    function test_cancel_unpurchased_option() public {
        vm.prank(writer);
        uint256 optId = vault.writeOption{value: 1 ether}(
            OptionsVault.OptionType.Call, 2000e18, 1 ether, block.number + 100_000
        );

        uint256 writerBal = writer.balance;
        vm.prank(writer);
        vault.cancelOption(optId);

        assertEq(writer.balance, writerBal + 1 ether);
    }

    function test_cancel_purchased_option_reverts() public {
        vm.prank(writer);
        uint256 optId = vault.writeOption{value: 1 ether}(
            OptionsVault.OptionType.Call, 2000e18, 1 ether, block.number + 100_000
        );
        (,,,,, uint256 premium,,,,) = vault.options(optId);

        vm.prank(buyer);
        vault.buyOption{value: premium}(optId);

        vm.prank(writer);
        vm.expectRevert("already purchased");
        vault.cancelOption(optId);
    }

    // ── Greeks ────────────────────────────────────────────────────────

    function test_delta_atm_call_near_half() public {
        vm.prank(writer);
        uint256 optId = vault.writeOption{value: 1 ether}(
            OptionsVault.OptionType.Call, 2000e18, 1 ether, block.number + 100_000
        );

        int256 d = vault.delta(optId);
        // ATM call delta should be near 0.5e18
        assertGt(d, 3e17, "ATM call delta should be > 0.3");
        assertLt(d, 7e17, "ATM call delta should be < 0.7");
    }

    function test_delta_deep_itm_call_near_one() public {
        vm.prank(writer);
        uint256 optId = vault.writeOption{value: 1 ether}(
            OptionsVault.OptionType.Call, 500e18, 1 ether, block.number + 100_000
        );

        int256 d = vault.delta(optId);
        // Deep ITM call delta should approach 1.0
        assertGt(d, 8e17, "deep ITM call delta should be > 0.8");
    }

    function test_gamma_peaks_atm() public {
        // Write ATM and 50% OTM option
        vm.startPrank(writer);
        uint256 atmId = vault.writeOption{value: 1 ether}(
            OptionsVault.OptionType.Call, 2000e18, 1 ether, block.number + 100_000
        );
        uint256 otmId = vault.writeOption{value: 1 ether}(
            OptionsVault.OptionType.Call, 3000e18, 1 ether, block.number + 100_000
        );
        vm.stopPrank();

        uint256 gammaATM = vault.gamma(atmId);
        uint256 gammaOTM = vault.gamma(otmId);

        assertGt(gammaATM, gammaOTM, "gamma should peak near ATM");
    }

    // ── Premium ──────────────────────────────────────────────────────

    function test_premium_increases_with_time() public {
        uint256 shortExpiry = block.number + 10_000;
        uint256 longExpiry = block.number + 1_000_000;

        uint256 shortPremium = vault.calculatePremium(
            OptionsVault.OptionType.Call, 2000e18, 1 ether, shortExpiry
        );
        uint256 longPremium = vault.calculatePremium(
            OptionsVault.OptionType.Call, 2000e18, 1 ether, longExpiry
        );

        assertGt(longPremium, shortPremium, "longer expiry should have higher premium");
    }

    function test_premium_increases_with_itm() public {
        uint256 expiry = block.number + 100_000;

        uint256 otmPremium = vault.calculatePremium(
            OptionsVault.OptionType.Call, 3000e18, 1 ether, expiry
        );
        uint256 itmPremium = vault.calculatePremium(
            OptionsVault.OptionType.Call, 1000e18, 1 ether, expiry
        );

        assertGt(itmPremium, otmPremium, "ITM should have higher premium than OTM");
    }

    // ── Intrinsic Value ──────────────────────────────────────────────

    function test_intrinsic_value_itm_call() public {
        vm.prank(writer);
        uint256 optId = vault.writeOption{value: 1 ether}(
            OptionsVault.OptionType.Call, 1500e18, 1 ether, block.number + 100_000
        );

        uint256 iv = vault.intrinsicValue(optId);
        assertGt(iv, 0, "ITM call should have positive intrinsic value");
    }

    function test_intrinsic_value_otm_call_zero() public {
        vm.prank(writer);
        uint256 optId = vault.writeOption{value: 1 ether}(
            OptionsVault.OptionType.Call, 3000e18, 1 ether, block.number + 100_000
        );

        uint256 iv = vault.intrinsicValue(optId);
        assertEq(iv, 0, "OTM call should have zero intrinsic value");
    }

    receive() external payable {}
}
