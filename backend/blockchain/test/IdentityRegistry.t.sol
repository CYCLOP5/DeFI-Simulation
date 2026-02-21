// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import "forge-std/Test.sol";
import "../src/IdentityRegistry.sol";

contract IdentityRegistryTest is Test {
    IdentityRegistry registry;

    address admin;
    address user1;
    address user2;

    bytes32 RETAIL = keccak256("RETAIL");
    bytes32 WHALE = keccak256("WHALE");
    bytes32 LIQUIDATOR = keccak256("LIQUIDATOR");

    function setUp() public {
        admin = address(this);
        user1 = address(0x1);
        user2 = address(0x2);

        registry = new IdentityRegistry();
    }

    // ── role assignment ─────────────────────────────────────────────

    function test_assign_role() public {
        registry.assignRole(user1, RETAIL, "retail-user");
        assertTrue(registry.isAuthorized(user1));
    }

    function test_assign_multiple_roles() public {
        registry.assignRole(user1, RETAIL, "retail");
        registry.assignRole(user1, LIQUIDATOR, "liq");
        assertTrue(registry.isAuthorized(user1));
        assertTrue(registry.isLiquidator(user1));
    }

    function test_not_authorized_by_default() public view {
        assertFalse(registry.isAuthorized(user2));
    }

    // ── role removal ────────────────────────────────────────────────

    function test_remove_role() public {
        registry.assignRole(user1, RETAIL, "will-remove");
        assertTrue(registry.isAuthorized(user1));

        registry.removeRole(user1, RETAIL);
        assertFalse(registry.isAuthorized(user1));
    }

    // ── non-owner access ────────────────────────────────────────────

    function test_non_owner_cannot_assign() public {
        vm.prank(user1);
        vm.expectRevert("not owner");
        registry.assignRole(user2, RETAIL, "fail");
    }

    function test_non_owner_cannot_remove() public {
        registry.assignRole(user1, RETAIL, "ok");
        vm.prank(user1);
        vm.expectRevert("not owner");
        registry.removeRole(user1, RETAIL);
    }

    // ── liquidator-specific ─────────────────────────────────────────

    function test_liquidator_role_detected() public {
        registry.assignRole(user1, LIQUIDATOR, "liq");
        assertTrue(registry.isLiquidator(user1));
    }

    function test_non_liquidator_not_detected() public view {
        assertFalse(registry.isLiquidator(user1));
    }
}
