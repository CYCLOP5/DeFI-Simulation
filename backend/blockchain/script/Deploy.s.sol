// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import "forge-std/Script.sol";
import "../src/IdentityRegistry.sol";
import "../src/VulnerableLendingPool.sol";
import "../src/FlashLoanExploit.sol";

/// @title Deploy
/// @notice deployment script for local anvil node
///         run: forge script script/Deploy.s.sol --rpc-url http://127.0.0.1:8545 --broadcast --private-key 0xac0974bec39a17e36ba4a6b4d238ff944bacb478cbed5efcae784d7bf4f2ff80
contract Deploy is Script {
    function run() external {
        uint256 deployerKey = vm.envOr(
            "DEPLOYER_PRIVATE_KEY",
            uint256(0xac0974bec39a17e36ba4a6b4d238ff944bacb478cbed5efcae784d7bf4f2ff80)
        );

        vm.startBroadcast(deployerKey);

        IdentityRegistry registry = new IdentityRegistry();
        console.log("IdentityRegistry deployed at:", address(registry));

        uint256 initialPrice = 2000 * 1e18;
        VulnerableLendingPool pool = new VulnerableLendingPool(
            address(registry),
            initialPrice
        );
        console.log("VulnerableLendingPool deployed at:", address(pool));

        FlashLoanExploit exploit = new FlashLoanExploit(address(pool));
        console.log("FlashLoanExploit deployed at:", address(exploit));

        vm.stopBroadcast();
    }
}
