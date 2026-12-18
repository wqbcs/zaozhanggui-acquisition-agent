"""复盘维度目录：明确每个维度来自哪里、当前是否已接入。

未接入的维度不补 0，也不从其他维度推算；复盘页据此显示“未接入”或“暂无数据”。
"""

DIMENSIONS = (
    {"id": "sales", "label": "销售与核销", "source": "平台支付/核销事实与导入报表",
     "metrics": ("paid_gmv_fen", "paid_order_count", "verification_amount_fen", "verification_count")},
    {"id": "refund", "label": "退款与售后", "source": "平台售后事实与导入报表",
     "metrics": ("refund_amount_fen", "refund_order_count", "refund_rate_bps", "refund_amount_ratio_bps")},
    {"id": "ads", "label": "投放", "source": "投放报表或手工导入",
     "metrics": ("ad_spend_fen", "ad_attributed_gmv_fen", "roas_x100")},
    {"id": "reviews", "label": "评价与口碑", "source": "平台评价接口（尚未接入）",
     "metrics": ("review_count", "negative_review_count", "average_review_score_x100", "negative_review_rate_bps")},
    {"id": "audience", "label": "人群与客流", "source": "平台人群报表或手工导入",
     "metrics": ("new_customer_count", "returning_customer_count", "repeat_customer_rate_bps",
                 "exposure_count", "visit_count")},
    {"id": "creator", "label": "达人带货", "source": "平台达人分佣报表（尚未接入）",
     "metrics": ("creator_gmv_fen", "creator_commission_fen", "creator_gmv_share_bps",
                 "creator_commission_rate_bps")},
    {"id": "offline", "label": "线下扫码", "source": "门店码/扫码点单数据（尚未接入）",
     "metrics": ("offline_scan_count", "offline_scan_order_count", "offline_scan_order_rate_bps")},
    {"id": "cost", "label": "费用与利润", "source": "平台费用、履约成本与手工导入",
     "metrics": ("platform_fee_fen", "fulfillment_cost_fen", "other_cost_fen", "total_expense_fen",
                 "contribution_profit_fen", "contribution_margin_bps")},
)
# 现有三平台连接器不提供、需要单独申请接口或手工导入的维度。
NOT_CONNECTED = {"reviews", "creator", "offline"}


def dimension_rows(summary, mode):
    rows = []
    for dimension in DIMENSIONS:
        metrics = {key: summary[key] for key in dimension["metrics"] if key in summary}
        has_value = any(item["value"] is not None for item in metrics.values())
        if has_value:
            status, reason = "AVAILABLE", "有本期数据"
        elif dimension["id"] in NOT_CONNECTED:
            status, reason = "NOT_CONNECTED", "平台接口未接入，也没有导入这类数据"
        else:
            status, reason = "NO_DATA", "本期没有采集到这类数据"
        rows.append({"id": dimension["id"], "label": dimension["label"], "source": dimension["source"],
                     "status": status, "reason": reason, "mode": mode, "metrics": metrics})
    return rows