// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import "openzeppelin-contracts/contracts/token/ERC20/ERC20.sol";

/// @title GovernanceToken
/// @notice Simple ERC-20 governance token with minting capability.
///         Used for voting weight in GovernanceDAO.
contract GovernanceToken is ERC20 {
    address public owner;

    modifier onlyOwner() {
        require(msg.sender == owner, "not owner");
        _;
    }

    constructor(uint256 initialSupply) ERC20("Governance Token", "GOV") {
        owner = msg.sender;
        _mint(msg.sender, initialSupply);
    }

    function mint(address to, uint256 amount) external onlyOwner {
        _mint(to, amount);
    }
}
