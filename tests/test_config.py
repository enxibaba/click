"""
配置管理类测试
"""
import pytest
import os
import json
import tempfile
from utils.config import Config


class TestConfig:
    """配置管理类测试"""

    def test_singleton(self):
        """测试单例模式"""
        config1 = Config()
        config2 = Config()
        assert config1 is config2

    def test_load_valid_config(self):
        """测试加载有效配置"""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
            json.dump({"key": "value"}, f)
            temp_path = f.name

        try:
            config = Config()
            config._config = {}  # 重置
            result = config.load(temp_path)
            assert result is True
            assert config.get("key") == "value"
        finally:
            os.unlink(temp_path)

    def test_get_default(self):
        """测试获取默认值"""
        config = Config()
        config._config = {}
        result = config.get("nonexistent", "default")
        assert result == "default"

    def test_set_and_get(self):
        """测试设置和获取值"""
        config = Config()
        config._config = {}
        config.set("test_key", "test_value")
        assert config.get("test_key") == "test_value"

    def test_get_section(self):
        """测试获取配置节"""
        config = Config()
        config._config = {"section": {"nested_key": "nested_value"}}
        section = config.get_section("section")
        assert section == {"nested_key": "nested_value"}

    def test_file_not_found(self):
        """测试文件不存在"""
        config = Config()
        config._config = {}
        result = config.load("nonexistent_file.json")
        assert result is False
