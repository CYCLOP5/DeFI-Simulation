// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import "openzeppelin-contracts/contracts/token/ERC20/IERC20.sol";

/// @title GovernanceDAO
/// @notice Minimal on-chain governance with proposal creation, voting,
///         and execution.  Deliberately includes common governance
///         attack surfaces for simulation:
///
///   1. **Flash-loan voting** — no snapshot; token balance at vote-time
///      determines weight, allowing a flash-loan holder to dominate.
///   2. **Short voting period** — `VOTING_PERIOD` is very small,
///      enabling surprise proposals that pass before the community reacts.
///   3. **No quorum** — a single large balance can pass any proposal.
///   4. **No timelock** — proposals execute immediately after passing.
///
///   The simulation's `agentic_attacker.py` exploits these weaknesses
///   to demonstrate governance risk quantification.
contract GovernanceDAO {
    IERC20 public governanceToken;
    address public admin;

    uint256 public constant VOTING_PERIOD = 10;       // seconds — dangerously short
    uint256 public constant PROPOSAL_THRESHOLD = 1e18; // 1 token to propose

    enum ProposalState { Pending, Active, Passed, Failed, Executed }

    struct Proposal {
        uint256 id;
        address proposer;
        string  description;
        address target;         // contract to call on execution
        bytes   callData;       // encoded call
        uint256 forVotes;
        uint256 againstVotes;
        uint256 startTime;
        uint256 endTime;
        ProposalState state;
        bool    executed;
    }

    uint256 public proposalCount;
    mapping(uint256 => Proposal) public proposals;
    mapping(uint256 => mapping(address => bool)) public hasVoted;

    event ProposalCreated(uint256 indexed id, address indexed proposer, string description);
    event Voted(uint256 indexed proposalId, address indexed voter, bool support, uint256 weight);
    event ProposalExecuted(uint256 indexed id);
    event ProposalStateChanged(uint256 indexed id, ProposalState newState);

    /// @notice Vulnerability: malicious param change events for the simulation dashboard
    event ParameterChanged(string paramName, uint256 oldValue, uint256 newValue);

    modifier onlyAdmin() {
        require(msg.sender == admin, "not admin");
        _;
    }

    constructor(address _governanceToken) {
        governanceToken = IERC20(_governanceToken);
        admin = msg.sender;
    }

    /// @notice Create a proposal.  Requires holding >= PROPOSAL_THRESHOLD tokens.
    function propose(
        string calldata description,
        address target,
        bytes calldata callData
    ) external returns (uint256) {
        require(
            governanceToken.balanceOf(msg.sender) >= PROPOSAL_THRESHOLD,
            "insufficient tokens to propose"
        );

        proposalCount++;
        uint256 id = proposalCount;

        proposals[id] = Proposal({
            id: id,
            proposer: msg.sender,
            description: description,
            target: target,
            callData: callData,
            forVotes: 0,
            againstVotes: 0,
            startTime: block.timestamp,
            endTime: block.timestamp + VOTING_PERIOD,
            state: ProposalState.Active,
            executed: false
        });

        emit ProposalCreated(id, msg.sender, description);
        return id;
    }

    /// @notice Cast a vote.  Weight = caller's current token balance.
    ///         VULNERABILITY: no snapshot — flash-loan tokens count.
    function vote(uint256 proposalId, bool support) external {
        Proposal storage p = proposals[proposalId];
        require(p.state == ProposalState.Active, "not active");
        require(block.timestamp <= p.endTime, "voting ended");
        require(!hasVoted[proposalId][msg.sender], "already voted");

        uint256 weight = governanceToken.balanceOf(msg.sender);
        require(weight > 0, "no voting power");

        hasVoted[proposalId][msg.sender] = true;

        if (support) {
            p.forVotes += weight;
        } else {
            p.againstVotes += weight;
        }

        emit Voted(proposalId, msg.sender, support, weight);
    }

    /// @notice Finalize a proposal after the voting period ends.
    function finalize(uint256 proposalId) external {
        Proposal storage p = proposals[proposalId];
        require(p.state == ProposalState.Active, "not active");
        require(block.timestamp > p.endTime, "voting not ended");

        if (p.forVotes > p.againstVotes) {
            p.state = ProposalState.Passed;
        } else {
            p.state = ProposalState.Failed;
        }

        emit ProposalStateChanged(proposalId, p.state);
    }

    /// @notice Execute a passed proposal.
    ///         VULNERABILITY: no timelock — immediate execution.
    function execute(uint256 proposalId) external {
        Proposal storage p = proposals[proposalId];
        require(p.state == ProposalState.Passed, "not passed");
        require(!p.executed, "already executed");

        p.executed = true;
        p.state = ProposalState.Executed;

        // Execute the proposal's target call
        if (p.target != address(0)) {
            (bool success, ) = p.target.call(p.callData);
            require(success, "proposal execution failed");
        }

        emit ProposalExecuted(proposalId);
    }

    /// @notice Convenience view: get full proposal struct.
    function getProposal(uint256 proposalId) external view returns (Proposal memory) {
        return proposals[proposalId];
    }

    /// @notice Admin-only: set a new admin (can be done via malicious proposal).
    function setAdmin(address newAdmin) external onlyAdmin {
        admin = newAdmin;
    }

    /// @notice Exposed parameter change function — the simulation's
    ///         malicious proposal targets this to demonstrate impact.
    function setCollateralFactor(uint256 /* newFactor */) external onlyAdmin {
        // Placeholder: in a real system this would update a lending pool.
        // The event log is what the simulation dashboard reads.
        emit ParameterChanged("collateral_factor", 150, 50);
    }
}
