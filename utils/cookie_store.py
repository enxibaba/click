"""
Session Cookie 持久化辅助工具

Chrome 会自行将持久 Cookie 写入 user-data-dir，但 Session Cookie（无过期时间
或会话级 Cookie）在浏览器退出时会丢失。本模块仅导出和回注 Session Cookie，
并在回注时严格跳过浏览器已有的同名同域 Cookie，避免旧快照覆盖更新后的持久
Cookie 导致登录态或风控凭证回滚。
"""
import json
import os
import time
from typing import Any, Dict, List, Optional, Sequence, Tuple

# session cookie 导出文件名（存于各实例的 user-data-dir 内）
COOKIE_EXPORT_FILENAME = "session_cookies.json"

# session cookie 快照最大有效期（秒），超过该时长的陈旧快照不再回注
SESSION_COOKIE_MAX_AGE_SECONDS = 24 * 3600

# CDP 返回的 Cookie 对象中仅用于读取、回注前需剔除的只读字段
_CDP_READONLY_COOKIE_FIELDS = ("size", "session")


def is_session_cookie(cookie: Any) -> bool:
    """判断一条 Cookie 记录是否为会话级（Session）Cookie

    Args:
        cookie: Cookie 字典对象

    Returns:
        bool: 是否为 Session Cookie
    """
    if not isinstance(cookie, dict):
        return False

    if "session" in cookie:
        return bool(cookie["session"])

    expires = cookie.get("expires")
    if expires is None:
        return True
    if isinstance(expires, (int, float)) and expires <= 0:
        return True
    return False


def _cookie_identity(cookie: Dict[str, Any]) -> Tuple[Any, Any, Any]:
    """提取用于去重比对的 Cookie 唯一键（name, domain, path）"""
    return (cookie.get("name"), cookie.get("domain"), cookie.get("path", "/"))


def prepare_session_cookies_for_export(cookies: Sequence[Any]) -> List[Dict[str, Any]]:
    """从浏览器全部 Cookie 中筛选出 Session Cookie 供导出

    Args:
        cookies: 浏览器返回的全部 Cookie 列表

    Returns:
        List[Dict[str, Any]]: 仅包含 Session Cookie 的浅拷贝列表
    """
    result: List[Dict[str, Any]] = []
    for cookie in cookies:
        if is_session_cookie(cookie):
            result.append(dict(cookie))
    return result


def prepare_session_cookies_for_restore(
    saved_cookies: Sequence[Any],
    existing_cookies: Sequence[Any] = (),
) -> List[Dict[str, Any]]:
    """准备需要回注到浏览器的 Session Cookie 列表

    1. 仅保留 Session Cookie（兼容旧版本残留的全量 Cookie 快照）。
    2. 跳过浏览器当前已加载的同名同域同路径 Cookie，避免旧快照覆盖新凭证。
    3. 移除 expires 及 CDP 只读字段，确保以 Session Cookie 形式重建。

    Args:
        saved_cookies: 从快照文件读取的 Cookie 列表
        existing_cookies: 当前浏览器启动后已存在的 Cookie 列表

    Returns:
        List[Dict[str, Any]]: 清洗后的待回注 Session Cookie 列表
    """
    existing_keys = {
        _cookie_identity(c)
        for c in existing_cookies
        if isinstance(c, dict)
    }

    result: List[Dict[str, Any]] = []
    for cookie in saved_cookies:
        if not is_session_cookie(cookie):
            continue
        if _cookie_identity(cookie) in existing_keys:
            continue

        cleaned = dict(cookie)
        cleaned.pop("expires", None)
        for readonly_field in _CDP_READONLY_COOKIE_FIELDS:
            cleaned.pop(readonly_field, None)
        result.append(cleaned)

    return result


def save_session_cookies(export_path: str, cookies: Sequence[Any]) -> int:
    """将 Session Cookie 原子写入到指定 JSON 文件

    Args:
        export_path: 导出文件完整路径
        cookies: 浏览器返回的全部 Cookie 列表

    Returns:
        int: 实际保存的 Session Cookie 条数
    """
    session_cookies = prepare_session_cookies_for_export(cookies)
    parent_dir = os.path.dirname(export_path)
    if parent_dir:
        os.makedirs(parent_dir, exist_ok=True)

    # 先写临时文件再原子替换，避免进程异常中断导致文件损坏
    tmp_path = f"{export_path}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(session_cookies, f, ensure_ascii=False)
    os.replace(tmp_path, export_path)
    return len(session_cookies)


def load_session_cookies(
    export_path: str,
    max_age_seconds: float = SESSION_COOKIE_MAX_AGE_SECONDS,
    now: Optional[float] = None,
) -> Optional[List[Dict[str, Any]]]:
    """从 JSON 文件读取 Session Cookie 快照并校验时效性

    Args:
        export_path: 导出文件完整路径
        max_age_seconds: 快照最大有效秒数，小于等于 0 时不校验过期
        now: 当前时间戳（用于测试注入，默认使用 time.time()）

    Returns:
        Optional[List[Dict[str, Any]]]: 有效时返回 Cookie 列表，不存在、过期或格式异常返回 None
    """
    if not os.path.exists(export_path):
        return None

    try:
        mtime = os.path.getmtime(export_path)
    except OSError:
        return None

    current_time = time.time() if now is None else now
    if max_age_seconds > 0 and (current_time - mtime) > max_age_seconds:
        return None

    try:
        with open(export_path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, json.JSONDecodeError):
        return None

    if not isinstance(data, list):
        return None

    return data
