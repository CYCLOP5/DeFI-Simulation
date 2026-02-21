// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import "@openzeppelin/contracts/access/AccessControl.sol";

/// @title IdentityRegistry
/// @notice rbac contract mapping wallets to institutional kyc roles
///         supports institutional defi onboarding with differentiated access
contract IdentityRegistry is AccessControl {
    bytes32 public constant ADMIN_ROLE = DEFAULT_ADMIN_ROLE;
    bytes32 public constant RETAIL_ROLE = keccak256("RETAIL");
    bytes32 public constant WHALE_ROLE = keccak256("WHALE");
    bytes32 public constant LIQUIDATOR_ROLE = keccak256("LIQUIDATOR");
    bytes32 public constant AUDITOR_ROLE = keccak256("AUDITOR");
    bytes32 public constant INSTITUTIONAL_LENDER_ROLE = keccak256("INSTITUTIONAL_LENDER");
    bytes32 public constant BORROWER_ROLE = keccak256("BORROWER");
    bytes32 public constant MEV_BOT_ROLE = keccak256("MEV_BOT");
    bytes32 public constant ARBITRAGEUR_ROLE = keccak256("ARBITRAGEUR");

    mapping(address => string) public kycLabel;
    mapping(address => uint256) public onboardedAt;       // block number when onboarded
    mapping(address => string) public institutionName;     // optional institution tag

    uint256 public totalOnboarded;

    event RoleAssigned(address indexed account, bytes32 indexed role, string label);
    event RoleRevoked_(address indexed account, bytes32 indexed role);
    event ParticipantOnboarded(address indexed account, string institution, bytes32 role);

    constructor() {
        _grantRole(ADMIN_ROLE, msg.sender);
    }

    /// @notice assign a kyc role to a wallet with a human-readable label
    function assignRole(address account, bytes32 role, string calldata label) external onlyRole(ADMIN_ROLE) {
        _grantRole(role, account);
        kycLabel[account] = label;
        if (onboardedAt[account] == 0) {
            onboardedAt[account] = block.number;
            totalOnboarded++;
        }
        emit RoleAssigned(account, role, label);
    }

    /// @notice onboard institutional participant with institution tag
    function onboardInstitutional(
        address account,
        bytes32 role,
        string calldata label,
        string calldata _institution
    ) external onlyRole(ADMIN_ROLE) {
        _grantRole(role, account);
        kycLabel[account] = label;
        institutionName[account] = _institution;
        if (onboardedAt[account] == 0) {
            onboardedAt[account] = block.number;
            totalOnboarded++;
        }
        emit ParticipantOnboarded(account, _institution, role);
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
            || hasRole(AUDITOR_ROLE, account)
            || hasRole(INSTITUTIONAL_LENDER_ROLE, account)
            || hasRole(BORROWER_ROLE, account)
            || hasRole(ARBITRAGEUR_ROLE, account);
    }

    /// @notice check if an address holds the liquidator role
    function isLiquidator(address account) external view returns (bool) {
        return hasRole(LIQUIDATOR_ROLE, account);
    }

    /// @notice check if an address is an auditor (read-only compliance)
    function isAuditor(address account) external view returns (bool) {
        return hasRole(AUDITOR_ROLE, account);
    }

    /// @notice check if an address is an institutional lender
    function isInstitutionalLender(address account) external view returns (bool) {
        return hasRole(INSTITUTIONAL_LENDER_ROLE, account);
    }

    /// @notice return the role hash for a given role name string
    function roleHash(string calldata roleName) external pure returns (bytes32) {
        return keccak256(abi.encodePacked(roleName));
    }
}
