// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {CampaignRewardVault} from "../src/CampaignRewardVault.sol";

interface Vm {
    struct Log {
        bytes32[] topics;
        bytes data;
        address emitter;
    }

    function warp(uint256 newTimestamp) external;
    function deal(address who, uint256 newBalance) external;
    function prank(address msgSender) external;
    function startPrank(address msgSender) external;
    function stopPrank() external;
    function recordLogs() external;
    function getRecordedLogs() external returns (Log[] memory);
    function expectRevert() external;
    function expectRevert(bytes4 revertData) external;
    function expectRevert(bytes calldata revertData) external;
}

/// @dev Malicious merchant that tries to re-enter `settle` from its receive hook.
contract ReentrantMerchant {
    CampaignRewardVault public immutable vault;
    bytes32 public campaignId;
    bytes32 public secondHash;
    bool public reentryAttempted;
    bool public reentryReverted;
    uint256 public receivedCount;

    constructor(CampaignRewardVault vault_) {
        vault = vault_;
    }

    function create(uint128 reward, uint32 max, uint64 expiresAt) external payable {
        vault.createCampaign{value: msg.value}(keccak256("reentrant-campaign"), reward, max, expiresAt);
        campaignId = keccak256("reentrant-campaign");
    }

    function attackSettle(bytes32 firstHash, bytes32 secondHash_) external {
        secondHash = secondHash_;
        vault.settle(campaignId, firstHash, address(this));
    }

    receive() external payable {
        receivedCount += 1;
        if (!reentryAttempted) {
            reentryAttempted = true;
            try vault.settle(campaignId, secondHash, address(this)) {
                reentryReverted = false;
            } catch {
                reentryReverted = true;
            }
        }
    }
}

/// @dev Promoter contract that rejects native transfers.
contract RejectingPromoter {
    receive() external payable {
        revert("no thanks");
    }
}

contract CampaignRewardVaultTest {
    Vm private constant vm = Vm(address(uint160(uint256(keccak256("hevm cheat code")))));

    CampaignRewardVault private vault;
    address private merchant = address(0xA11CE);
    address private promoter = address(0xB0B);
    address private stranger = address(0xCAFE);

    bytes32 private constant CAMPAIGN_ID = keccak256("campaign-1");
    bytes32 private constant CONVERSION_A = keccak256("conversion-a");
    bytes32 private constant CONVERSION_B = keccak256("conversion-b");

    uint128 private constant REWARD = 0.01 ether;
    uint32 private constant MAX_CONVERSIONS = 3;
    uint256 private constant BUDGET = uint256(REWARD) * uint256(MAX_CONVERSIONS);
    uint64 private expiresAt;

    event Log(string key, uint256 value);
    event LogBytes32(string key, bytes32 value);
    event LogBool(string key, bool value);

    function setUp() public {
        vault = new CampaignRewardVault();
        vm.warp(1_800_000_000);
        expiresAt = uint64(block.timestamp + 7 days);
        vm.deal(merchant, 100 ether);
        vm.deal(stranger, 100 ether);
    }

    // ---------------------------------------------------------------------
    // Helpers
    // ---------------------------------------------------------------------

    function _createAs(address who) internal returns (bytes32 id) {
        id = CAMPAIGN_ID;
        vm.prank(who);
        vault.createCampaign{value: BUDGET}(id, REWARD, MAX_CONVERSIONS, expiresAt);
    }

    function _createWith(bytes32 id, uint128 reward, uint32 max, uint64 expires) internal {
        uint256 value = uint256(reward) * uint256(max);
        vm.prank(merchant);
        vault.createCampaign{value: value}(id, reward, max, expires);
    }

    function _assertInvariant(bytes32 id, uint128 reward, uint32 max) internal view {
        CampaignRewardVault.Campaign memory c = vault.getCampaign(id);
        uint256 expected = uint256(reward) * uint256(max - c.paidConversions);
        require(c.balance == expected, "balance formula broken");
        require(address(vault).balance == c.balance, "contract balance mismatch");
    }

    // ---------------------------------------------------------------------
    // 1. createCampaign
    // ---------------------------------------------------------------------

    function test_create_storesCampaignAndEmitsEvent() public {
        vm.recordLogs();
        _createAs(merchant);
        Vm.Log[] memory logs = vm.getRecordedLogs();

        CampaignRewardVault.Campaign memory c = vault.getCampaign(CAMPAIGN_ID);
        require(c.merchant == merchant, "merchant");
        require(c.rewardPerConversion == REWARD, "reward");
        require(c.maxConversions == MAX_CONVERSIONS, "max");
        require(c.paidConversions == 0, "paid");
        require(c.expiresAt == expiresAt, "expiresAt");
        require(c.balance == BUDGET, "balance");
        require(c.exists, "exists");
        require(!c.closed, "closed");
        require(address(vault).balance == BUDGET, "vault balance");

        require(logs.length == 1, "one log");
        require(logs[0].emitter == address(vault), "emitter");
        require(
            logs[0].topics[0] == keccak256("CampaignCreated(bytes32,address,uint256,uint256,uint32,uint64)"),
            "event sig"
        );
        require(logs[0].topics[1] == CAMPAIGN_ID, "indexed campaignId");
        require(logs[0].topics[2] == bytes32(uint256(uint160(merchant))), "indexed merchant");
        (uint256 evReward, uint256 evBudget, uint32 evMax, uint64 evExpires) =
            abi.decode(logs[0].data, (uint256, uint256, uint32, uint64));
        require(evReward == uint256(REWARD), "ev reward");
        require(evBudget == BUDGET, "ev budget");
        require(evMax == MAX_CONVERSIONS, "ev max");
        require(evExpires == expiresAt, "ev expires");
    }

    function test_create_revertsOnInvalidCampaignId() public {
        vm.expectRevert(CampaignRewardVault.InvalidCampaignId.selector);
        vm.prank(merchant);
        vault.createCampaign{value: BUDGET}(bytes32(0), REWARD, MAX_CONVERSIONS, expiresAt);
    }

    function test_create_revertsOnZeroReward() public {
        vm.expectRevert(CampaignRewardVault.InvalidParameters.selector);
        vm.prank(merchant);
        vault.createCampaign{value: 0}(CAMPAIGN_ID, 0, MAX_CONVERSIONS, expiresAt);
    }

    function test_create_revertsOnZeroMax() public {
        vm.expectRevert(CampaignRewardVault.InvalidParameters.selector);
        vm.prank(merchant);
        vault.createCampaign{value: 0}(CAMPAIGN_ID, REWARD, 0, expiresAt);
    }

    function test_create_revertsOnPastOrNowExpiry() public {
        vm.expectRevert(CampaignRewardVault.InvalidParameters.selector);
        vm.prank(merchant);
        vault.createCampaign{value: BUDGET}(CAMPAIGN_ID, REWARD, MAX_CONVERSIONS, uint64(block.timestamp));

        vm.expectRevert(CampaignRewardVault.InvalidParameters.selector);
        vm.prank(merchant);
        vault.createCampaign{value: BUDGET}(CAMPAIGN_ID, REWARD, MAX_CONVERSIONS, uint64(block.timestamp - 1));
    }

    function test_create_revertsOnWrongFunding() public {
        vm.expectRevert(CampaignRewardVault.InvalidFunding.selector);
        vm.prank(merchant);
        vault.createCampaign{value: BUDGET - 1}(CAMPAIGN_ID, REWARD, MAX_CONVERSIONS, expiresAt);

        vm.expectRevert(CampaignRewardVault.InvalidFunding.selector);
        vm.prank(merchant);
        vault.createCampaign{value: BUDGET + 1}(CAMPAIGN_ID, REWARD, MAX_CONVERSIONS, expiresAt);
    }

    function test_create_revertsOnDuplicateCampaignId() public {
        _createAs(merchant);
        vm.expectRevert(CampaignRewardVault.CampaignAlreadyExists.selector);
        vm.prank(stranger);
        vault.createCampaign{value: BUDGET}(CAMPAIGN_ID, REWARD, MAX_CONVERSIONS, expiresAt);
    }

    // ---------------------------------------------------------------------
    // 2. settle - success paths and state
    // ---------------------------------------------------------------------

    function test_settle_paysPromoterUpdatesStateAndEmitsEvent() public {
        _createAs(merchant);
        uint256 before = promoter.balance;

        vm.recordLogs();
        vm.prank(merchant);
        vault.settle(CAMPAIGN_ID, CONVERSION_A, promoter);
        Vm.Log[] memory logs = vm.getRecordedLogs();

        require(promoter.balance == before + REWARD, "promoter paid");
        CampaignRewardVault.Campaign memory c = vault.getCampaign(CAMPAIGN_ID);
        require(c.paidConversions == 1, "paidConversions");
        require(c.balance == BUDGET - REWARD, "balance dec");
        require(vault.conversionUsed(CONVERSION_A), "hash used");
        _assertInvariant(CAMPAIGN_ID, REWARD, MAX_CONVERSIONS);

        require(logs.length == 1, "one log");
        require(logs[0].topics[0] == keccak256("RewardPaid(bytes32,bytes32,address,address,uint256)"), "sig");
        require(logs[0].topics[1] == CAMPAIGN_ID, "campaignId topic");
        require(logs[0].topics[2] == CONVERSION_A, "conversionHash topic");
        require(logs[0].topics[3] == bytes32(uint256(uint160(promoter))), "promoter topic");
        (address evMerchant, uint256 evAmount) = abi.decode(logs[0].data, (address, uint256));
        require(evMerchant == merchant, "ev merchant");
        require(evAmount == uint256(REWARD), "ev amount");
    }

    function test_settle_exactBoundary_oneSecondBeforeExpiry() public {
        _createAs(merchant);
        vm.warp(uint256(expiresAt) - 1);
        vm.prank(merchant);
        vault.settle(CAMPAIGN_ID, CONVERSION_A, promoter);
        require(vault.getCampaign(CAMPAIGN_ID).paidConversions == 1, "allowed before expiry");
    }

    // ---------------------------------------------------------------------
    // 3. settle - authorization and state-machine reverts
    // ---------------------------------------------------------------------

    function test_settle_revertsForNonMerchant() public {
        _createAs(merchant);
        vm.expectRevert(CampaignRewardVault.Unauthorized.selector);
        vm.prank(stranger);
        vault.settle(CAMPAIGN_ID, CONVERSION_A, promoter);

        // Even the promoter cannot settle their own reward.
        vm.expectRevert(CampaignRewardVault.Unauthorized.selector);
        vm.prank(promoter);
        vault.settle(CAMPAIGN_ID, CONVERSION_A, promoter);
    }

    function test_settle_revertsForUnknownCampaign() public {
        vm.expectRevert(CampaignRewardVault.CampaignNotFound.selector);
        vm.prank(merchant);
        vault.settle(keccak256("missing"), CONVERSION_A, promoter);
    }

    function test_settle_revertsOnReusedConversionHashWithinCampaign() public {
        _createAs(merchant);
        vm.startPrank(merchant);
        vault.settle(CAMPAIGN_ID, CONVERSION_A, promoter);
        vm.expectRevert(CampaignRewardVault.ConversionAlreadyUsed.selector);
        vault.settle(CAMPAIGN_ID, CONVERSION_A, promoter);
        vm.stopPrank();
        require(vault.getCampaign(CAMPAIGN_ID).paidConversions == 1, "only one payout");
    }

    function test_settle_revertsOnReusedConversionHashAcrossCampaigns() public {
        _createAs(merchant);
        bytes32 secondId = keccak256("campaign-2");
        _createWith(secondId, REWARD, MAX_CONVERSIONS, expiresAt);

        vm.startPrank(merchant);
        vault.settle(CAMPAIGN_ID, CONVERSION_A, promoter);
        vm.expectRevert(CampaignRewardVault.ConversionAlreadyUsed.selector);
        vault.settle(secondId, CONVERSION_A, promoter);
        vm.stopPrank();
        require(vault.getCampaign(secondId).paidConversions == 0, "second campaign untouched");
    }

    function test_settle_revertsAfterExpiry() public {
        _createAs(merchant);
        vm.warp(uint256(expiresAt));
        vm.expectRevert(CampaignRewardVault.CampaignIsExpired.selector);
        vm.prank(merchant);
        vault.settle(CAMPAIGN_ID, CONVERSION_A, promoter);
    }

    function test_settle_revertsAfterClose() public {
        _createAs(merchant);
        vm.startPrank(merchant);
        vault.closeCampaign(CAMPAIGN_ID);
        vm.expectRevert(CampaignRewardVault.CampaignIsClosed.selector);
        vault.settle(CAMPAIGN_ID, CONVERSION_A, promoter);
        vm.stopPrank();
    }

    function test_settle_revertsWhenMaxConversionsReached() public {
        _createWith(CAMPAIGN_ID, REWARD, 2, expiresAt);
        vm.startPrank(merchant);
        vault.settle(CAMPAIGN_ID, keccak256("c1"), promoter);
        vault.settle(CAMPAIGN_ID, keccak256("c2"), promoter);
        vm.expectRevert(CampaignRewardVault.MaxConversionsReached.selector);
        vault.settle(CAMPAIGN_ID, keccak256("c3"), promoter);
        vm.stopPrank();
        CampaignRewardVault.Campaign memory c = vault.getCampaign(CAMPAIGN_ID);
        require(c.paidConversions == 2 && c.balance == 0, "exhausted");
    }

    function test_settle_revertsOnZeroConversionHashOrZeroPromoter() public {
        _createAs(merchant);
        vm.startPrank(merchant);
        vm.expectRevert(CampaignRewardVault.InvalidParameters.selector);
        vault.settle(CAMPAIGN_ID, bytes32(0), promoter);
        vm.expectRevert(CampaignRewardVault.InvalidParameters.selector);
        vault.settle(CAMPAIGN_ID, CONVERSION_A, address(0));
        vm.stopPrank();
        require(vault.getCampaign(CAMPAIGN_ID).paidConversions == 0, "no state change");
    }

    function test_settle_revertsAndKeepsStateWhenPromoterRejectsPayment() public {
        _createAs(merchant);
        RejectingPromoter rejecting = new RejectingPromoter();

        vm.expectRevert(CampaignRewardVault.TransferFailed.selector);
        vm.prank(merchant);
        vault.settle(CAMPAIGN_ID, CONVERSION_A, address(rejecting));

        CampaignRewardVault.Campaign memory c = vault.getCampaign(CAMPAIGN_ID);
        require(c.paidConversions == 0, "paid unchanged");
        require(c.balance == BUDGET, "balance unchanged");
        require(!vault.conversionUsed(CONVERSION_A), "hash not burned");
        _assertInvariant(CAMPAIGN_ID, REWARD, MAX_CONVERSIONS);
    }

    // ---------------------------------------------------------------------
    // 4. closeCampaign
    // ---------------------------------------------------------------------

    function test_close_onlyMerchantAndEmitsEvent() public {
        _createAs(merchant);
        vm.expectRevert(CampaignRewardVault.Unauthorized.selector);
        vm.prank(stranger);
        vault.closeCampaign(CAMPAIGN_ID);

        vm.recordLogs();
        vm.prank(merchant);
        vault.closeCampaign(CAMPAIGN_ID);
        Vm.Log[] memory logs = vm.getRecordedLogs();

        require(vault.getCampaign(CAMPAIGN_ID).closed, "closed");
        require(logs.length == 1, "one log");
        require(logs[0].topics[0] == keccak256("CampaignClosed(bytes32,address,uint256)"), "sig");
        require(logs[0].topics[1] == CAMPAIGN_ID, "campaignId");
        require(logs[0].topics[2] == bytes32(uint256(uint160(merchant))), "merchant");
        (uint256 remaining) = abi.decode(logs[0].data, (uint256));
        require(remaining == BUDGET, "remaining balance");
    }

    function test_close_revertsForUnknownCampaignAndDoubleClose() public {
        vm.expectRevert(CampaignRewardVault.CampaignNotFound.selector);
        vm.prank(merchant);
        vault.closeCampaign(keccak256("missing"));

        _createAs(merchant);
        vm.startPrank(merchant);
        vault.closeCampaign(CAMPAIGN_ID);
        vm.expectRevert(CampaignRewardVault.CampaignIsClosed.selector);
        vault.closeCampaign(CAMPAIGN_ID);
        vm.stopPrank();
    }

    // ---------------------------------------------------------------------
    // 5. withdrawRemainder
    // ---------------------------------------------------------------------

    function test_withdraw_revertsBeforeExpiryWhenNotClosed() public {
        _createAs(merchant);
        vm.expectRevert(CampaignRewardVault.CampaignNotExpired.selector);
        vm.prank(merchant);
        vault.withdrawRemainder(CAMPAIGN_ID);
    }

    function test_withdraw_revertsForNonMerchantEvenAfterExpiry() public {
        _createAs(merchant);
        vm.warp(uint256(expiresAt));
        vm.expectRevert(CampaignRewardVault.Unauthorized.selector);
        vm.prank(stranger);
        vault.withdrawRemainder(CAMPAIGN_ID);
    }

    function test_withdraw_afterExpiryPaysRemainingBalanceAndEmitsEvent() public {
        _createAs(merchant);
        vm.prank(merchant);
        vault.settle(CAMPAIGN_ID, CONVERSION_A, promoter);
        uint256 expectedRemainder = BUDGET - REWARD;

        vm.warp(uint256(expiresAt) + 1);
        uint256 before = merchant.balance;
        vm.recordLogs();
        vm.prank(merchant);
        vault.withdrawRemainder(CAMPAIGN_ID);
        Vm.Log[] memory logs = vm.getRecordedLogs();

        require(merchant.balance == before + expectedRemainder, "remainder paid");
        CampaignRewardVault.Campaign memory c = vault.getCampaign(CAMPAIGN_ID);
        require(c.balance == 0, "balance zero");
        require(c.closed == false, "closed flag untouched");
        require(address(vault).balance == 0, "vault emptied");

        require(logs.length == 1, "one log");
        require(logs[0].topics[0] == keccak256("RemainderWithdrawn(bytes32,address,uint256)"), "sig");
        require(logs[0].topics[1] == CAMPAIGN_ID, "campaignId");
        require(logs[0].topics[2] == bytes32(uint256(uint160(merchant))), "merchant");
        (uint256 amount) = abi.decode(logs[0].data, (uint256));
        require(amount == expectedRemainder, "amount");
    }

    function test_withdraw_afterCloseBeforeExpiryAllowed() public {
        _createAs(merchant);
        vm.startPrank(merchant);
        vault.closeCampaign(CAMPAIGN_ID);
        vault.withdrawRemainder(CAMPAIGN_ID);
        vm.stopPrank();
        require(vault.getCampaign(CAMPAIGN_ID).balance == 0, "withdrawn");
    }

    function test_withdraw_revertsWhenNothingLeft() public {
        _createWith(CAMPAIGN_ID, REWARD, 1, expiresAt);
        vm.startPrank(merchant);
        vault.settle(CAMPAIGN_ID, CONVERSION_A, promoter);
        vault.closeCampaign(CAMPAIGN_ID);
        vm.expectRevert(CampaignRewardVault.InsufficientBalance.selector);
        vault.withdrawRemainder(CAMPAIGN_ID);
        vm.stopPrank();
    }

    function test_withdraw_revertsForUnknownCampaign() public {
        vm.expectRevert(CampaignRewardVault.CampaignNotFound.selector);
        vm.prank(merchant);
        vault.withdrawRemainder(keccak256("missing"));
    }

    function test_vault_hasNoGenericDepositPath() public {
        (bool ok,) = address(vault).call{value: 1 ether}("");
        require(!ok, "direct transfer must revert");
    }

    // ---------------------------------------------------------------------
    // 6. Reentrancy
    // ---------------------------------------------------------------------

    function test_reentrancy_reentryIntoActiveSettleRevertsAndPaysOnce() public {
        ReentrantMerchant attacker = new ReentrantMerchant(vault);
        vm.deal(address(attacker), 10 ether);
        attacker.create{value: BUDGET}(REWARD, MAX_CONVERSIONS, expiresAt);

        attacker.attackSettle(CONVERSION_A, CONVERSION_B);

        require(attacker.reentryAttempted(), "reentry attempted");
        require(attacker.reentryReverted(), "reentry must revert");
        require(attacker.receivedCount() == 1, "paid once");
        require(address(attacker).balance == 10 ether + REWARD, "attacker balance after one payout");
        CampaignRewardVault.Campaign memory c = vault.getCampaign(attacker.campaignId());
        require(c.paidConversions == 1, "paidConversions once");
        require(c.balance == BUDGET - REWARD, "balance once");
        require(!vault.conversionUsed(CONVERSION_B), "second hash untouched");
        _assertInvariant(attacker.campaignId(), REWARD, MAX_CONVERSIONS);
    }

    // ---------------------------------------------------------------------
    // 7. Fuzz invariant
    // ---------------------------------------------------------------------

    function testFuzz_invariant_afterRandomSettlements(
        uint96 rewardSeed,
        uint8 maxSeed,
        uint32 expiryOffset,
        uint8 settleCount,
        bytes32 hashSeed
    ) public {
        uint128 reward = uint128(uint256(rewardSeed) % 1 ether) + 1;
        uint32 max = uint32(uint256(maxSeed) % 20) + 1;
        uint64 expiry = uint64(block.timestamp + 1 hours + (uint256(expiryOffset) % 30 days));
        uint256 budget = uint256(reward) * uint256(max);
        uint256 settleable = uint256(settleCount) % (uint256(max) + 3);

        bytes32 id = keccak256(abi.encode(reward, max, expiry));
        if (vault.getCampaign(id).exists) return;
        vm.deal(merchant, budget);
        vm.prank(merchant);
        vault.createCampaign{value: budget}(id, reward, max, uint64(expiry));

        vm.startPrank(merchant);
        for (uint256 i = 0; i < settleable && i < max; i++) {
            vault.settle(id, keccak256(abi.encode(hashSeed, i)), promoter);
        }
        vm.stopPrank();

        uint256 expectedPaid = settleable > uint256(max) ? uint256(max) : settleable;
        CampaignRewardVault.Campaign memory c = vault.getCampaign(id);
        require(c.paidConversions == uint256(expectedPaid), "paid count");
        _assertInvariant(id, reward, max);
    }
}
