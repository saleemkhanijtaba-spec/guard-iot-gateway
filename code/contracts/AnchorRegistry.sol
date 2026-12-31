// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

/// @title AnchorRegistry
/// @notice Stores Merkle roots of sensor-reading batches committed by edge gateways.
///         Leaves: sha256(0x00 || reading); inner nodes: sha256(0x01 || left || right);
///         the tree is padded to a power of two with EMPTY = sha256(0x02).
contract AnchorRegistry {
    struct Batch {
        bytes32 root;
        uint64 tFirst;
        uint64 tLast;
        uint32 count;
    }

    mapping(address => mapping(uint256 => Batch)) public batches;
    mapping(address => uint256) public nextId;
    // naive design used as a comparison point: every reading hash stored on chain
    mapping(address => mapping(uint256 => bytes32)) public leafStore;
    mapping(address => uint256) public nextLeaf;

    event Anchored(address indexed gateway, uint256 indexed id, bytes32 root, uint32 count);

    function anchor(bytes32 root, uint64 tFirst, uint64 tLast, uint32 count) external returns (uint256 id) {
        require(count > 0 && tLast >= tFirst, "bad batch");
        id = nextId[msg.sender]++;
        batches[msg.sender][id] = Batch(root, tFirst, tLast, count);
        emit Anchored(msg.sender, id, root, count);
    }

    function anchorLeaves(bytes32[] calldata leaves) external {
        uint256 base = nextLeaf[msg.sender];
        for (uint256 i = 0; i < leaves.length; i++) {
            leafStore[msg.sender][base + i] = leaves[i];
        }
        nextLeaf[msg.sender] = base + leaves.length;
    }

    function verify(address gateway, uint256 id, bytes32 leaf, bytes32[] calldata proof, uint256 index)
        public view returns (bool)
    {
        Batch storage b = batches[gateway][id];
        if (index >= b.count) return false;
        bytes32 h = leaf;
        uint256 idx = index;
        for (uint256 i = 0; i < proof.length; i++) {
            if (idx & 1 == 0) {
                h = sha256(abi.encodePacked(bytes1(0x01), h, proof[i]));
            } else {
                h = sha256(abi.encodePacked(bytes1(0x01), proof[i], h));
            }
            idx >>= 1;
        }
        return h == b.root;
    }

    /// state-changing wrapper so that verification cost can be measured as a transaction
    function verifyTx(address gateway, uint256 id, bytes32 leaf, bytes32[] calldata proof, uint256 index)
        external returns (bool ok)
    {
        ok = verify(gateway, id, leaf, proof, index);
        require(ok, "invalid proof");
    }
}
