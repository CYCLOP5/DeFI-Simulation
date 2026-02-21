// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import "@openzeppelin/contracts/access/AccessControl.sol";

/// @title IdentityRegistry
/// @notice rbac contract mapping wallets to institutional kyc roles
contract IdentityRegistry is AccessControl {
    bytes32 public constant ADMIN_ROLE = DEFAULT_ADMIN_ROLE;
    bytes32 public constant RETAIL_ROLE = keccak256("RETAIL");
    bytes32 public constant WHALE_ROLE = keccak256("WHALE");
    bytes32 public constant LIQUIDATOR_ROLE = keccak256("LIQUIDATOR");
    bytes32 public constant AUDITOR_ROLE = keccak256("AUDITOR");
    mapping(address => string) public kycLabel;

    event RoleAssigned(address indexed account, bytes32 indexed role, string label);
    event RoleRevoked_(address indexed account, bytes32 indexed role);

    constructor() {
        _grantRole(ADMIN_ROLE, msg.sender);
    }

    /// @notice assign a kyc role to a wallet with a human-readable label
    function assignRole(address account, bytes32 role, string calldata label) external onlyRole(ADMIN_ROLE) {
        _grantRole(role, account);
        kycLabel[account] = label;
        emit RoleAssigned(account, role, label);
    }

    /// @notice remove a kyc role from a wallet
    function removeRole(address account, bytes32 role) external onlyRole(ADMIN_ROLE) {
        _revokeRole(role, account);
        delete kycLabel[account];
        emit RoleRevoked_(account, role);
    }

    /// @notice check if an address has any authorized trading role
    function isAuthorized(address account) external view returns (bool) {
        return hasRole(RETAIL_ROLE, account)
            || hasRole(WHALE_ROLE, account)
            || hasRole(LIQUIDATOR_ROLE, account)
            || hasRole(AUDITOR_ROLE, account);
    }

    /// @notice check if an address holds the liquidator role
    function isLiquidator(address account) external view returns (bool) {
        return hasRole(LIQUIDATOR_ROLE, account);
    }

    /// @notice return the role hash for a given role name string
    function roleHash(string calldata roleName) external pure returns (bytes32) {
        return keccak256(abi.encodePacked(roleName));
    }
}
