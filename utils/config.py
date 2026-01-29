"""
统一的配置管理类
"""
import json
import os
from typing import Any, Dict, Optional
from utils.logger import logger


class Config:
    """统一的配置管理类"""

    _instance = None
    _config: Dict[str, Any] = {}

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def load(self, config_path: str = "config.json") -> bool:
        """加载配置文件

        Args:
            config_path: 配置文件路径

        Returns:
            bool: 是否加载成功
        """
        try:
            if os.path.exists(config_path):
                with open(config_path, 'r', encoding='utf-8') as f:
                    self._config = json.load(f)
                logger.info(f"配置文件加载成功: {config_path}")
                return True
            else:
                logger.warning(f"配置文件不存在: {config_path}")
                return False
        except Exception as e:
            logger.error(f"加载配置文件失败: {e}")
            return False

    def get(self, key: str, default: Any = None) -> Any:
        """获取配置值

        Args:
            key: 配置键
            default: 默认值

        Returns:
            Any: 配置值
        """
        return self._config.get(key, default)

    def set(self, key: str, value: Any) -> None:
        """设置配置值

        Args:
            key: 配置键
            value: 配置值
        """
        self._config[key] = value

    def save(self, config_path: str = "config.json") -> bool:
        """保存配置文件

        Args:
            config_path: 配置文件路径

        Returns:
            bool: 是否保存成功
        """
        try:
            with open(config_path, 'w', encoding='utf-8') as f:
                json.dump(self._config, f, ensure_ascii=False, indent=4)
            logger.info(f"配置文件保存成功: {config_path}")
            return True
        except Exception as e:
            logger.error(f"保存配置文件失败: {e}")
            return False

    def get_section(self, section: str) -> Any:
        """获取配置节

        Args:
            section: 配置节名称

        Returns:
            Any: 配置节内容
        """
        return self._config.get(section)


# 全局配置实例
config = Config()
