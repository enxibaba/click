"""
Session Cookie 持久化工具单元测试
"""
import json
import os
import tempfile
import time

from utils.cookie_store import (
    is_session_cookie,
    load_session_cookies,
    prepare_session_cookies_for_export,
    prepare_session_cookies_for_restore,
    save_session_cookies,
)


class TestIsSessionCookie:
    """is_session_cookie 函数测试"""

    def test_session_flag_true_and_false(self):
        """显式包含 session 字段时优先按其判断"""
        assert is_session_cookie({"name": "sid", "session": True, "expires": 9999999999}) is True
        assert is_session_cookie({"name": "token", "session": False, "expires": -1}) is False

    def test_expires_variants(self):
        """无 session 字段时按 expires 是否为空或非正数判断"""
        assert is_session_cookie({"name": "a"}) is True
        assert is_session_cookie({"name": "b", "expires": None}) is True
        assert is_session_cookie({"name": "c", "expires": -1}) is True
        assert is_session_cookie({"name": "d", "expires": 0}) is True
        assert is_session_cookie({"name": "e", "expires": 1893456000}) is False

    def test_non_dict_returns_false(self):
        """非字典类型应安全返回 False"""
        assert is_session_cookie("invalid") is False
        assert is_session_cookie(None) is False
        assert is_session_cookie(123) is False


class TestPrepareSessionCookies:
    """导出与回注筛选清洗逻辑测试"""

    def test_prepare_for_export_filters_persistent_and_copies(self):
        """导出筛选只保留 session cookie 且不修改原对象"""
        raw_session = {"name": "JSESSIONID", "value": "abc", "domain": ".example.com", "expires": -1}
        raw_persistent = {"name": "device_trust", "value": "xyz", "domain": ".example.com", "expires": 1893456000}
        exported = prepare_session_cookies_for_export([raw_session, raw_persistent, "bad"])

        assert len(exported) == 1
        assert exported[0]["name"] == "JSESSIONID"
        assert exported[0] is not raw_session

    def test_prepare_for_restore_skips_persistent_and_existing(self):
        """回注时过滤旧文件中的持久 cookie、跳过已存在 cookie 并移除只读字段"""
        saved = [
            {
                "name": "device_trust",
                "value": "old_trust",
                "domain": ".example.com",
                "path": "/",
                "expires": 1893456000,
                "session": False,
                "size": 20,
            },
            {
                "name": "sid_existing",
                "value": "old_sid",
                "domain": ".example.com",
                "path": "/",
                "expires": -1,
                "session": True,
                "size": 15,
            },
            {
                "name": "sid_missing",
                "value": "keep_sid",
                "domain": ".example.com",
                "path": "/app",
                "expires": -1,
                "session": True,
                "size": 18,
            },
        ]
        existing = [
            {"name": "sid_existing", "value": "fresh_sid", "domain": ".example.com", "path": "/"}
        ]

        restored = prepare_session_cookies_for_restore(saved, existing)
        assert len(restored) == 1
        item = restored[0]
        assert item["name"] == "sid_missing"
        assert item["value"] == "keep_sid"
        assert "expires" not in item
        assert "size" not in item
        assert "session" not in item
        # 确认未修改原始 saved 字典
        assert "expires" in saved[2]
        assert "size" in saved[2]


class TestSaveAndLoadSessionCookies:
    """磁盘保存与时效读取测试"""

    def test_save_and_load_roundtrip_and_expiry(self):
        """原子保存后可在有效期内读取，超时或损坏时返回 None"""
        with tempfile.TemporaryDirectory() as tmpdir:
            export_path = os.path.join(tmpdir, "acc_1", "session_cookies.json")
            cookies = [
                {"name": "sid", "value": "123", "domain": ".example.com", "expires": -1},
                {"name": "persist", "value": "456", "domain": ".example.com", "expires": 1893456000},
            ]
            count = save_session_cookies(export_path, cookies)
            assert count == 1
            assert os.path.exists(export_path)
            assert not os.path.exists(f"{export_path}.tmp")

            mtime = os.path.getmtime(export_path)
            loaded = load_session_cookies(export_path, max_age_seconds=3600, now=mtime + 100)
            assert loaded is not None
            assert len(loaded) == 1
            assert loaded[0]["name"] == "sid"

            # 超过最大有效期后返回 None
            expired = load_session_cookies(export_path, max_age_seconds=3600, now=mtime + 3601)
            assert expired is None

    def test_load_missing_or_invalid_json(self):
        """文件不存在或内容损坏时返回 None"""
        with tempfile.TemporaryDirectory() as tmpdir:
            missing_path = os.path.join(tmpdir, "missing.json")
            assert load_session_cookies(missing_path) is None

            bad_json_path = os.path.join(tmpdir, "bad.json")
            with open(bad_json_path, "w", encoding="utf-8") as f:
                f.write("{broken json")
            assert load_session_cookies(bad_json_path, now=time.time()) is None

            non_list_path = os.path.join(tmpdir, "dict.json")
            with open(non_list_path, "w", encoding="utf-8") as f:
                json.dump({"not": "a list"}, f)
            assert load_session_cookies(non_list_path, now=time.time()) is None
