// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {CampaignRewardVault} from "../src/CampaignRewardVault.sol";

interface Vm {
    function startBroadcast() external;
    function stopBroadcast() external;
}

/// @notice Deploy script: `forge script script/Deploy.s.sol:Deploy --rpc-url $RPC --private-key $PK --sender $DEPLOYER --broadcast`
/// @dev The deployer key is only ever supplied on the command line / local env and must never be
///      placed in server environment variables or committed to the repository.
contract Deploy {
    Vm private constant vm = Vm(address(uint160(uint256(keccak256("hevm cheat code")))));

    function run() external returns (CampaignRewardVault deployed) {
        vm.startBroadcast();
        deployed = new CampaignRewardVault();
        vm.stopBroadcast();
    }
}
