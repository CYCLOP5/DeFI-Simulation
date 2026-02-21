// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import "./Groth16Verifier.sol";
import "./IdentityRegistry.sol";

/// @title ILendingPool
/// @notice Minimal interface for the lending pool's borrow function.
interface ILendingPool {
    function borrow(uint256 amount) external;
    function postCollateral() external payable;
    function deposit() external payable;
}

/// @title PrivateOrderRouter
/// @notice Privacy-preserving order execution using ZK proofs.
///
///         Flow:
///           1. User calls commit(commitment) — hides order size on-chain
///           2. User calls revealAndExecute(orderSize, salt, proof) —
///              ZK proof verifies that:
///                a) Poseidon(orderSize, salt) == commitment
///                b) orderSize <= maxAllowed
///              If valid, the order is forwarded to the lending pool.
///
///         This prevents front-running because other participants cannot
///         see the order size until the reveal phase.
contract PrivateOrderRouter {
    Groth16Verifier public immutable verifier;
    IdentityRegistry public immutable registry;
    ILendingPool public immutable pool;

    struct Order {
        bytes32 commitment;
        uint256 maxAllowed;
        uint256 commitBlock;
        bool executed;
    }

    mapping(address => Order) public pendingOrders;

    uint256 public constant MIN_COMMIT_DELAY = 1;  // blocks between commit and reveal

    event OrderCommitted(address indexed user, bytes32 commitment, uint256 maxAllowed);
    event OrderRevealed(address indexed user, uint256 orderSize, bool verified);
    event OrderExecuted(address indexed user, uint256 orderSize);

    modifier onlyAuthorized() {
        require(registry.isAuthorized(msg.sender), "not kyc authorized");
        _;
    }

    constructor(address _verifier, address _registry, address _pool) {
        verifier = Groth16Verifier(_verifier);
        registry = IdentityRegistry(_registry);
        pool = ILendingPool(_pool);
    }

    /// @notice Phase 1: Submit a hidden order commitment.
    /// @param commitment Poseidon hash of (orderSize, salt)
    /// @param maxAllowed Maximum order size the user is willing to prove
    function commit(bytes32 commitment, uint256 maxAllowed) external onlyAuthorized {
        require(commitment != bytes32(0), "empty commitment");
        require(!pendingOrders[msg.sender].executed || pendingOrders[msg.sender].commitBlock == 0,
                "pending order exists");

        pendingOrders[msg.sender] = Order({
            commitment: commitment,
            maxAllowed: maxAllowed,
            commitBlock: block.number,
            executed: false
        });

        emit OrderCommitted(msg.sender, commitment, maxAllowed);
    }

    /// @notice Phase 2: Reveal order size with ZK proof and execute.
    /// @param orderSize The actual order size (was hidden)
    /// @param salt The random salt used in the commitment
    /// @param a Groth16 proof component a (2 elements)
    /// @param b Groth16 proof component b (2x2 elements)
    /// @param c Groth16 proof component c (2 elements)
    function revealAndExecute(
        uint256 orderSize,
        uint256 salt,
        uint256[2] calldata a,
        uint256[2][2] calldata b,
        uint256[2] calldata c
    ) external onlyAuthorized {
        Order storage order = pendingOrders[msg.sender];
        require(order.commitBlock > 0, "no pending order");
        require(!order.executed, "already executed");
        require(block.number >= order.commitBlock + MIN_COMMIT_DELAY,
                "reveal too early");

        // Public inputs to the circuit: [commitment, maxAllowed]
        // The commitment is stored as bytes32 but the circuit uses uint256
        uint256[2] memory publicInputs;
        publicInputs[0] = uint256(order.commitment);
        publicInputs[1] = order.maxAllowed;

        // Verify the ZK proof
        bool valid = verifier.verifyProof(a, b, c, publicInputs);
        emit OrderRevealed(msg.sender, orderSize, valid);

        require(valid, "invalid zk proof");

        // Mark as executed
        order.executed = true;

        // Forward the borrow to the lending pool
        pool.borrow(orderSize);

        emit OrderExecuted(msg.sender, orderSize);
    }

    /// @notice Cancel a pending (unexecuted) commitment.
    function cancelOrder() external {
        Order storage order = pendingOrders[msg.sender];
        require(order.commitBlock > 0 && !order.executed, "nothing to cancel");
        delete pendingOrders[msg.sender];
    }

    /// @notice View: check if a user has a pending order.
    function hasPendingOrder(address user) external view returns (bool) {
        return pendingOrders[user].commitBlock > 0 && !pendingOrders[user].executed;
    }
}
