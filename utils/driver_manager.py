"""
浏览器实例管理类
"""
import threading
from typing import Dict, Optional, Any
from utils.logger import logger


class DriverManager:
    """浏览器实例管理类"""

    _instance = None
    _lock = threading.Lock()

    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._drivers: Dict[str, Any] = {}
                    cls._instance._driver_lock = threading.Lock()
        return cls._instance

    def add(self, key: str, driver: Any) -> None:
        """添加浏览器实例

        Args:
            key: 实例标识键
            driver: 浏览器实例
        """
        with self._driver_lock:
            self._drivers[key] = driver
            logger.info(f"添加浏览器实例: {key}")

    def get(self, key: str) -> Optional[Any]:
        """获取浏览器实例

        Args:
            key: 实例标识键

        Returns:
            Optional[Any]: 浏览器实例，不存在返回 None
        """
        with self._driver_lock:
            return self._drivers.get(key)

    def remove(self, key: str) -> bool:
        """移除浏览器实例

        Args:
            key: 实例标识键

        Returns:
            bool: 是否成功移除
        """
        with self._driver_lock:
            if key in self._drivers:
                del self._drivers[key]
                logger.info(f"移除浏览器实例: {key}")
                return True
            return False

    def get_all(self) -> Dict[str, Any]:
        """获取所有浏览器实例

        Returns:
            Dict[str, Any]: 所有浏览器实例的字典
        """
        with self._driver_lock:
            return dict(self._drivers)

    def close_all(self) -> None:
        """关闭所有浏览器实例"""
        with self._driver_lock:
            for key, driver in list(self._drivers.items()):
                try:
                    driver.quit()
                    logger.info(f"关闭浏览器实例: {key}")
                except Exception as e:
                    logger.error(f"关闭浏览器实例失败 {key}: {e}")
            self._drivers.clear()

    def count(self) -> int:
        """获取实例数量

        Returns:
            int: 实例数量
        """
        with self._driver_lock:
            return len(self._drivers)


# 全局实例
driver_manager = DriverManager()
