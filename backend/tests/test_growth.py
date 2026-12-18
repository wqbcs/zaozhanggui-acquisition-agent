from types import SimpleNamespace

from app.growth.service import build_scripts, hot_topics, publish_package


def test_hot_topics_are_labeled_examples():
    items, scope = hot_topics("HOTPOT")
    assert scope == "HOTPOT"
    assert items and all(item["source"] == "DEMO" and item["live"] is False for item in items)


def test_scripts_follow_product_and_price():
    payload = SimpleNamespace(topic_id="ht-hotpot-1", product_name="招牌双人火锅", price_fen=9900,
                              selling_points="现切鲜牛肉", audience="", duration_seconds=20)
    scripts = build_scripts(payload)
    assert len(scripts) == 3
    assert "99 元" in scripts[0]["title"]
    assert all(len(script["shots"]) == 4 for script in scripts)
    assert all(script["required_materials"] for script in scripts)
    assert all("{" not in shot["voiceover"] for script in scripts for shot in script["shots"])


def test_publish_package_never_claims_auto_publish():
    payload = SimpleNamespace(platforms=["DOUYIN", "XIAOHONGSHU"], title="今日双人餐 99 元",
                              description="现切鲜牛肉，现熬锅底，到店可点。", topics=["火锅", "本地美食"], price_fen=9900)
    package = publish_package(payload)
    assert package["publish_ready"] is False
    assert set(package["platforms"]) == {"DOUYIN", "XIAOHONGSHU"}
    for row in package["platforms"].values():
        assert row["publish_ready"] is False
        assert row["checks"] and row["checks"][0]["level"] in {"OK", "WARN"}
        assert "授权" in row["requires"]


def test_publish_package_flags_absolute_claims_and_long_titles():
    payload = SimpleNamespace(platforms=["SHIPINHAO"], title="全城最好吃的火锅第一名",
                              description="绝对让你满意，100% 回头。", topics=[], price_fen=None)
    package = publish_package(payload)
    row = package["platforms"]["SHIPINHAO"]
    messages = " ".join(check["message"] for check in row["checks"])
    assert "广告法" in messages
    assert row["checks"][0]["level"] != "OK" or any(check["level"] == "ERROR" for check in row["checks"])