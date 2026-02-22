// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import "openzeppelin-contracts/contracts/token/ERC721/ERC721.sol";

/// @title IGroth16Verifier
/// @notice Interface for the generated Groth16 verifier contract.
interface IGroth16Verifier {
    function verifyProof(
        uint[2] calldata _pA,
        uint[2][2] calldata _pB,
        uint[2] calldata _pC,
        uint[2] calldata _pubSignals
    ) external view returns (bool);
}

/// @title ZKSoulboundToken
/// @notice Non-transferable ERC-721 (Soulbound Token) minted only upon
///         successful zero-knowledge proof verification.  Stores the ZK
///         commitment on-chain — no plaintext credit tier or KYC data
///         is ever recorded, realizing privacy-aware institutional DeFi.
///
///         Uses the project's existing Groth16Verifier + order_commit circuit:
///         the credit score maps to `orderSize`, and the tier's upper bound
///         maps to `maxAllowed`.  The proof demonstrates that the holder's
///         credit score lies within a valid tier band without revealing the
///         exact score.
contract ZKSoulboundToken is ERC721 {
    IGroth16Verifier public immutable verifier;
    address public owner;

    uint256 private _nextTokenId;

    /// @notice On-chain record for each minted SBT.
    struct SBTRecord {
        uint256 commitment;      // Poseidon(score, salt) — the only on-chain data
        uint256 tierThreshold;   // upper bound proved against (e.g. 850 for "AA")
        uint256 mintedAt;        // block.timestamp
        bool    verified;        // always true at mint time (proof was valid)
    }

    /// @notice token ID → SBT metadata
    mapping(uint256 => SBTRecord) public sbtRecords;

    /// @notice wallet → token ID (one SBT per address; re-mint replaces)
    mapping(address => uint256) public holderToken;

    /// @notice commitment → bool (prevents replaying the same proof)
    mapping(uint256 => bool) public usedCommitments;

    event SBTMinted(address indexed to, uint256 indexed tokenId, uint256 commitment, uint256 tierThreshold);
    event SBTRevoked(address indexed from, uint256 indexed tokenId);

    modifier onlyOwner() {
        require(msg.sender == owner, "not owner");
        _;
    }

    constructor(address _verifier) ERC721("ZK-KYC Soulbound", "ZKSBT") {
        verifier = IGroth16Verifier(_verifier);
        owner = msg.sender;
        _nextTokenId = 1;
    }

    /// @notice Mint a Soulbound Token after verifying a ZK proof.
    /// @param to        The recipient wallet (must not already hold an active SBT
    ///                  — old one is burned on re-mint).
    /// @param pA        Groth16 proof element A.
    /// @param pB        Groth16 proof element B.
    /// @param pC        Groth16 proof element C.
    /// @param pubSignals [commitment, tierThreshold] — the two public inputs.
    function mint(
        address to,
        uint[2] calldata pA,
        uint[2][2] calldata pB,
        uint[2] calldata pC,
        uint[2] calldata pubSignals
    ) external onlyOwner {
        // verify the ZK proof on-chain
        require(verifier.verifyProof(pA, pB, pC, pubSignals), "invalid zk proof");

        uint256 commitment = pubSignals[0];
        uint256 tierThreshold = pubSignals[1];

        // prevent proof replay
        require(!usedCommitments[commitment], "commitment already used");
        usedCommitments[commitment] = true;

        // burn any existing SBT for this address (re-mint / upgrade)
        uint256 existingId = holderToken[to];
        if (existingId != 0 && _ownerOf(existingId) == to) {
            _burn(existingId);
            delete sbtRecords[existingId];
            emit SBTRevoked(to, existingId);
        }

        // mint new SBT
        uint256 tokenId = _nextTokenId++;
        _safeMint(to, tokenId);

        sbtRecords[tokenId] = SBTRecord({
            commitment: commitment,
            tierThreshold: tierThreshold,
            mintedAt: block.timestamp,
            verified: true
        });
        holderToken[to] = tokenId;

        emit SBTMinted(to, tokenId, commitment, tierThreshold);
    }

    /// @notice Revoke an SBT (e.g. KYC expiry).
    function revoke(address from) external onlyOwner {
        uint256 tokenId = holderToken[from];
        require(tokenId != 0, "no sbt");
        _burn(tokenId);
        delete sbtRecords[tokenId];
        delete holderToken[from];
        emit SBTRevoked(from, tokenId);
    }

    /// @notice Check whether an address holds a valid (verified) SBT.
    function hasValidSBT(address account) external view returns (bool) {
        uint256 tokenId = holderToken[account];
        if (tokenId == 0) return false;
        return sbtRecords[tokenId].verified;
    }

    /// @notice Query the SBT record for an address.
    function getSBTRecord(address account) external view returns (SBTRecord memory) {
        uint256 tokenId = holderToken[account];
        require(tokenId != 0, "no sbt");
        return sbtRecords[tokenId];
    }

    // ── Soulbound: block all transfers ──────────────────────────────

    /// @dev Override to prevent transfers — tokens are soulbound.
    function _update(address to, uint256 tokenId, address auth) internal override returns (address) {
        address from = _ownerOf(tokenId);
        // Allow minting (from == address(0)) and burning (to == address(0))
        if (from != address(0) && to != address(0)) {
            revert("soulbound: transfer blocked");
        }
        return super._update(to, tokenId, auth);
    }

    /// @notice Total minted SBTs (including burned).
    function totalMinted() external view returns (uint256) {
        return _nextTokenId - 1;
    }
}
