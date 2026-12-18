"""热点二创与发布准备。

热点数据当前没有接入抖音开放平台或第三方数据服务，只提供明确标注来源的示例条目，
用于走通“选热点 → 生成二创脚本 → 拍素材 → 自动剪辑 → 准备发布”的流程。
"""
from __future__ import annotations

from datetime import date

CATEGORIES = (
    ("HOTPOT", "火锅"), ("BBQ", "烧烤"), ("FASTFOOD", "快餐简餐"),
    ("DRINK", "茶饮咖啡"), ("BAKERY", "烘焙甜品"), ("DINING", "正餐宴请"),
)

TOPICS = {
    "HOTPOT": (
        ("ht-hotpot-1", "两个人吃火锅到底要点几个菜", "火锅点单攻略", 8_600_000, "用点单清单制造收藏欲，适合带套餐价格"),
        ("ht-hotpot-2", "火锅店隐藏吃法：先涮这个再喝汤", "火锅隐藏吃法", 5_200_000, "流程演示型，适合后厨或桌边实拍"),
        ("ht-hotpot-3", "老板现场拆解锅底成本", "火锅锅底成本", 3_100_000, "信任型内容，适合老板出镜"),
        ("ht-hotpot-4", "下雨天最适合的一锅", "雨天火锅", 1_900_000, "情绪型内容，适合门头与热气镜头"),
    ),
    "BBQ": (
        ("ht-bbq-1", "凌晨还在排队的烧烤摊", "深夜烧烤", 7_300_000, "氛围型内容，适合夜景与烟火气"),
        ("ht-bbq-2", "一把孜然下去的声音", "烧烤声音", 4_400_000, "ASMR 食欲型，适合特写与收音"),
        ("ht-bbq-3", "三个人一百块怎么点烧烤", "烧烤点单", 3_800_000, "价格锚点型，适合套餐"),
        ("ht-bbq-4", "烤串师傅的一天", "烧烤师傅", 2_200_000, "人物型内容，适合老板或师傅出镜"),
    ),
    "FASTFOOD": (
        ("ht-fast-1", "打工人的十分钟午饭", "打工人午饭", 9_100_000, "场景型内容，适合出餐速度"),
        ("ht-fast-2", "二十块吃到撑是什么体验", "二十块吃撑", 6_400_000, "价格冲击型，适合套餐组合"),
        ("ht-fast-3", "后厨出餐全流程实拍", "后厨实拍", 2_700_000, "透明厨房型，适合卫生与效率"),
        ("ht-fast-4", "一个人吃饭也要好好吃", "一人食", 3_300_000, "情绪共鸣型，适合单人套餐"),
    ),
    "DRINK": (
        ("ht-drink-1", "这杯的颜色也太夏天了", "夏日饮品", 8_900_000, "视觉型内容，适合产品特写"),
        ("ht-drink-2", "店员教你正确点单", "点单攻略", 4_800_000, "攻略型内容，适合菜单与配料"),
        ("ht-drink-3", "一杯茶的成本到底多少", "奶茶成本", 3_600_000, "信任型内容，适合老板出镜"),
        ("ht-drink-4", "下午三点的续命一杯", "下午茶", 2_400_000, "场景型内容，适合办公区外送"),
    ),
    "BAKERY": (
        ("ht-bakery-1", "刚出炉的这一刻", "出炉瞬间", 7_700_000, "感官型内容，适合出炉特写"),
        ("ht-bakery-2", "面包店为什么晚上打折", "面包打折", 3_900_000, "知识型内容，适合门店规则"),
        ("ht-bakery-3", "生日蛋糕定制全过程", "蛋糕定制", 4_100_000, "过程型内容，适合制作台"),
        ("ht-bakery-4", "早餐吃这个顶到中午", "早餐面包", 2_600_000, "实用型内容，适合早餐组合"),
    ),
    "DINING": (
        ("ht-dining-1", "请客吃饭怎么点菜不尴尬", "请客点菜", 6_800_000, "攻略型内容，适合包间与菜单"),
        ("ht-dining-2", "一桌菜的成本明细", "宴席成本", 3_400_000, "信任型内容，适合老板出镜"),
        ("ht-dining-3", "家庭聚餐最受欢迎的一道菜", "家庭聚餐", 5_600_000, "场景型内容，适合大桌实拍"),
        ("ht-dining-4", "后厨备菜的四小时", "后厨备菜", 2_100_000, "纪实型内容，适合延时摄影"),
    ),
}

PLATFORM_SPECS = {
    "DOUYIN": {"label": "抖音", "title_max": 55, "description_max": 1000, "topic_max": 5, "aspect": "9:16", "resolution": "1080×1920"},
    "XIAOHONGSHU": {"label": "小红书", "title_max": 20, "description_max": 1000, "topic_max": 10, "aspect": "3:4", "resolution": "1080×1440"},
    "KUAISHOU": {"label": "快手", "title_max": 30, "description_max": 500, "topic_max": 3, "aspect": "9:16", "resolution": "1080×1920"},
    "SHIPINHAO": {"label": "视频号", "title_max": 16, "description_max": 1000, "topic_max": 3, "aspect": "6:7", "resolution": "1080×1260"},
}

BANNED_CLAIMS = ("最好吃", "第一名", "顶级", "国家级", "治愈", "治疗", "百分百", "100%", "绝对", "全网最低")


def category_items(category: str):
    rows = TOPICS.get(category, TOPICS["HOTPOT"])
    return [{"id": item[0], "title": item[1], "hashtag": item[2], "heat": item[3], "angle": item[4],
             "category": category, "source": "DEMO", "live": False,
             "note": "示例热点：未接入抖音开放平台或第三方热点数据，仅用于走通二创流程。"}
            for item in rows]


def hot_topics(category: str | None):
    if category and category in TOPICS:
        return category_items(category), category
    rows = []
    for key, _label in CATEGORIES:
        rows.extend(category_items(key)[:2])
    return rows, "ALL"


def _money(price_fen: int | None) -> str:
    return f"{(price_fen or 0) / 100:.0f} 元" if price_fen else "到店价"


def build_scripts(payload) -> list[dict]:
    topic = next((item for items in TOPICS.values() for item in items if item[0] == payload.topic_id), None)
    title = topic[1] if topic else "今天吃什么"
    hashtag = topic[2] if topic else "本地美食"
    product = payload.product_name.strip() or "招牌套餐"
    price = _money(payload.price_fen)
    selling = payload.selling_points.strip() or "现点现做、分量足、到店就能吃"
    audience = payload.audience.strip() or "周边上班族和家庭客"
    duration = max(10, min(60, payload.duration_seconds))
    share = duration / 4

    def shots(lines):
        return [{"time": f"{round(index * share)}-{round((index + 1) * share)}s", "shot": shot, "voiceover": voice, "on_screen": screen}
                for index, (shot, voice, screen) in enumerate(lines)]

    return [
        {
            "id": "script-trust", "style": "老板出镜·信任款", "title": f"{product}到底值不值 {price}",
            "hook": f"在本地开店这些年，第一次把{product}的成本摊开讲。",
            "shots": shots([
                ("门头或店内全景，老板入镜", f"我们家每天卖出几十份{product}，今天不藏着，直接算给你看。", f"{product} · {price}"),
                ("案板或备料台，手部特写", f"主料每天现备，{selling}。", "每天现备"),
                ("成品出锅装盘", f"这一份的量，两个人吃刚好。", f"{product} {price}"),
                ("顾客用餐或老板递餐", "到店报暗号就能点，数量每天有限。", "到店可点 · 每日限量"),
            ]),
            "cta": "到店出示这条视频，按店内规则领取小食或饮品（以门店实际为准）。",
            "required_materials": ["门头或店内全景", "备料或操作台", "成品特写", "顾客用餐或老板递餐"],
            "duration_seconds": duration, "topic": hashtag,
            "notice": "价格与赠品必须与门店实际一致，不要使用“最”“第一”等绝对化说法。",
        },
        {
            "id": "script-appetite", "style": "出锅特写·食欲款", "title": f"{product}出锅的这几秒",
            "hook": "别眨眼，这几秒就是它上桌的样子。",
            "shots": shots([
                ("灶台火焰或油温特写", f"锅热了，{selling}。", "开火"),
                ("下料瞬间，声音清晰", f"{product}下锅，香味一下就出来了。", "现做"),
                ("出锅装盘，慢动作", "趁热吃，口感完全不一样。", f"{price} · 到店可点"),
                ("桌面成品与环境", f"{audience}都爱点这一份。", "今天来店里试试"),
            ]),
            "cta": "想吃的先在评论区打“想吃”，到店按门店活动核销。",
            "required_materials": ["灶台火焰或油温", "下料瞬间（收原声）", "出锅装盘慢动作", "桌面成品"],
            "duration_seconds": duration, "topic": hashtag,
            "notice": "拍摄时注意用火安全；原声比配乐更能带出食欲。",
        },
        {
            "id": "script-visit", "style": "顾客视角·种草款", "title": f"带朋友来吃{product}",
            "hook": "朋友问我这附近吃什么，我直接把他带过来了。",
            "shots": shots([
                ("从街边走向门店", "就在这条街，认准这个门头。", "本地小店"),
                ("推门进店与点单", f"两个人点一份{product}，{price}。", f"{product} {price}"),
                ("上菜与第一口反应", "第一口就知道为什么回头客多。", selling),
                ("结账或离店", "下次还来，记得避开饭点。", "收藏 · 到店可点"),
            ]),
            "cta": "收藏这条视频，下次不知道吃什么就直接来。",
            "required_materials": ["街边走向门店", "推门进店与点单", "上菜与试吃反应", "结账或离店"],
            "duration_seconds": duration, "topic": hashtag,
            "notice": "顾客出镜需征得同意；不要虚构排队和人流。",
        },
    ]


def publish_package(payload) -> dict:
    topics = [item.strip().lstrip("#") for item in payload.topics if item.strip()]
    rows = {}
    for code in payload.platforms:
        spec = PLATFORM_SPECS.get(code)
        if not spec:
            continue
        checks = []
        title = payload.title.strip()
        description = payload.description.strip()
        if len(title) > spec["title_max"]:
            checks.append({"level": "ERROR", "message": f"标题 {len(title)} 字，超过{spec['label']}上限 {spec['title_max']} 字"})
        if len(description) > spec["description_max"]:
            checks.append({"level": "ERROR", "message": f"正文 {len(description)} 字，超过上限 {spec['description_max']} 字"})
        if len(topics) > spec["topic_max"]:
            checks.append({"level": "WARN", "message": f"话题 {len(topics)} 个，建议不超过 {spec['topic_max']} 个"})
        hits = [word for word in BANNED_CLAIMS if word in title or word in description]
        if hits:
            checks.append({"level": "ERROR", "message": f"包含广告法高风险表述：{'、'.join(hits)}"})
        if payload.price_fen and "元" not in description and "元" not in title:
            checks.append({"level": "WARN", "message": "正文没有出现价格，价格信息建议写清楚避免争议", })
        if not checks:
            checks.append({"level": "OK", "message": "格式检查通过，仍需平台审核"})
        rows[code] = {
            "label": spec["label"], "aspect": spec["aspect"], "resolution": spec["resolution"],
            "title_max": spec["title_max"], "description_max": spec["description_max"], "topic_max": spec["topic_max"],
            "title": title[: spec["title_max"]], "description": description, "topics": topics[: spec["topic_max"]],
            "checks": checks,
            "publish_ready": False,
            "requires": "需要平台内容发布接口与账号授权，当前未开通；只能复制文案后手动发布。",
        }
    return {"platforms": rows, "generated_on": date.today().isoformat(),
            "publish_ready": False,
            "notice": "自动发布未开放：灶掌柜没有取得任何平台的发布接口授权，这里只生成发布包与格式检查。"}