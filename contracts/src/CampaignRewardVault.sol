// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

/// @title CampaignRewardVault
/// @notice Single-contract reward vault for the Zaozhanggui acquisition agent on ME Network testnet.
/// @dev A merchant funds a campaign with native testnet currency, then settles verified
///      promotion conversions one by one. The contract holds no admin privileges: every
///      state-changing function is authorised by the campaign's merchant address only.
///
/// Invariants:
///  - `balance == rewardPerConversion * (maxConversions - paidConversions)` after every call.
///  - A `conversionHash` can be paid at most once globally.
///  - Nobody except the campaign merchant can move campaign funds.
///  - A campaign can be settled only while active (not closed, before expiresAt, under maxConversions).
contract CampaignRewardVault {
    struct Campaign {
        address merchant;
        uint128 rewardPerConversion;
        uint32 maxConversions;
        uint32 paidConversions;
        uint64 expiresAt;
        uint256 balance;
        bool exists;
        bool closed;
    }

    mapping(bytes32 => Campaign) private _campaigns;
    mapping(bytes32 => bool) public conversionUsed;

    event CampaignCreated(
        bytes32 indexed campaignId,
        address indexed merchant,
        uint256 rewardPerConversion,
        uint256 budget,
        uint32 maxConversions,
        uint64 expiresAt
    );
    event RewardPaid(
        bytes32 indexed campaignId,
        bytes32 indexed conversionHash,
        address indexed promoter,
        address merchant,
        uint256 amount
    );
    event CampaignClosed(bytes32 indexed campaignId, address indexed merchant, uint256 remainingBalance);
    event RemainderWithdrawn(bytes32 indexed campaignId, address indexed merchant, uint256 amount);

    error InvalidCampaignId();
    error CampaignAlreadyExists();
    error InvalidParameters();
    error InvalidFunding();
    error CampaignNotFound();
    error Unauthorized();
    error CampaignIsClosed();
    error CampaignIsExpired();
    error CampaignNotExpired();
    error MaxConversionsReached();
    error ConversionAlreadyUsed();
    error InsufficientBalance();
    error TransferFailed();
    error Reentrancy();

    uint256 private constant _NOT_ENTERED = 1;
    uint256 private constant _ENTERED = 2;
    uint256 private _status = _NOT_ENTERED;

    modifier nonReentrant() {
        if (_status == _ENTERED) revert Reentrancy();
        _status = _ENTERED;
        _;
        _status = _NOT_ENTERED;
    }

    /// @notice Create a campaign budget and escrow `msg.value` native currency.
    /// @dev `msg.value` must equal `rewardPerConversion * maxConversions`.
    ///      `expiresAt` is a unix timestamp; settlement is allowed while `block.timestamp < expiresAt`.
    function createCampaign(bytes32 campaignId, uint128 rewardPerConversion, uint32 maxConversions, uint64 expiresAt)
        external
        payable
    {
        if (campaignId == bytes32(0)) revert InvalidCampaignId();
        if (rewardPerConversion == 0 || maxConversions == 0) revert InvalidParameters();
        if (expiresAt <= block.timestamp) revert InvalidParameters();
        if (_campaigns[campaignId].exists) revert CampaignAlreadyExists();

        uint256 budget = uint256(rewardPerConversion) * uint256(maxConversions);
        if (msg.value != budget) revert InvalidFunding();

        _campaigns[campaignId] = Campaign({
            merchant: msg.sender,
            rewardPerConversion: rewardPerConversion,
            maxConversions: maxConversions,
            paidConversions: 0,
            expiresAt: expiresAt,
            balance: budget,
            exists: true,
            closed: false
        });

        emit CampaignCreated(campaignId, msg.sender, rewardPerConversion, budget, maxConversions, expiresAt);
    }

    /// @notice Pay one verified conversion reward to the promoter.
    /// @dev Only the campaign merchant may call. Each `conversionHash` is single-use globally.
    function settle(bytes32 campaignId, bytes32 conversionHash, address promoter) external nonReentrant {
        Campaign storage campaign = _campaigns[campaignId];
        if (!campaign.exists) revert CampaignNotFound();
        if (campaign.merchant != msg.sender) revert Unauthorized();
        if (campaign.closed) revert CampaignIsClosed();
        if (block.timestamp >= campaign.expiresAt) revert CampaignIsExpired();
        if (campaign.paidConversions >= campaign.maxConversions) revert MaxConversionsReached();
        if (conversionHash == bytes32(0) || promoter == address(0)) revert InvalidParameters();
        if (conversionUsed[conversionHash]) revert ConversionAlreadyUsed();

        uint256 amount = uint256(campaign.rewardPerConversion);
        if (campaign.balance < amount) revert InsufficientBalance();

        // Effects before interaction (CEI).
        conversionUsed[conversionHash] = true;
        campaign.paidConversions += 1;
        campaign.balance -= amount;

        emit RewardPaid(campaignId, conversionHash, promoter, campaign.merchant, amount);

        (bool ok,) = payable(promoter).call{value: amount}("");
        if (!ok) revert TransferFailed();
    }

    /// @notice Permanently stop new settlements for a campaign. Remaining funds stay claimable by the merchant.
    function closeCampaign(bytes32 campaignId) external {
        Campaign storage campaign = _campaigns[campaignId];
        if (!campaign.exists) revert CampaignNotFound();
        if (campaign.merchant != msg.sender) revert Unauthorized();
        if (campaign.closed) revert CampaignIsClosed();

        campaign.closed = true;
        emit CampaignClosed(campaignId, msg.sender, campaign.balance);
    }

    /// @notice Withdraw the unused balance after the campaign is closed or expired. Merchant only.
    function withdrawRemainder(bytes32 campaignId) external nonReentrant {
        Campaign storage campaign = _campaigns[campaignId];
        if (!campaign.exists) revert CampaignNotFound();
        if (campaign.merchant != msg.sender) revert Unauthorized();
        if (!campaign.closed && block.timestamp < campaign.expiresAt) revert CampaignNotExpired();

        uint256 amount = campaign.balance;
        if (amount == 0) revert InsufficientBalance();

        campaign.balance = 0;
        emit RemainderWithdrawn(campaignId, msg.sender, amount);

        (bool ok,) = payable(msg.sender).call{value: amount}("");
        if (!ok) revert TransferFailed();
    }

    /// @notice Read the full campaign state.
    function getCampaign(bytes32 campaignId) external view returns (Campaign memory) {
        return _campaigns[campaignId];
    }
}
