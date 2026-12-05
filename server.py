from random import randint
from flask import Flask, jsonify, request
from DrissionPage import ChromiumPage, ChromiumOptions
import json
import os
import threading
from datetime import datetime
from gevent.pywsgi import WSGIServer
from flask_cors import CORS
from urllib.parse import urlparse
import numpy as np
import time
import random
from typing import Dict, Any, Optional, List, Tuple
import psutil
import gc
from utils.logger import logger
from utils.fingerprint import stable_window_size, compute_slider_step_durations
from utils.cookie_store import (
    COOKIE_EXPORT_FILENAME,
    SESSION_COOKIE_MAX_AGE_SECONDS,
    save_session_cookies,
    load_session_cookies,
    prepare_session_cookies_for_restore,
)

PORT_START = 9999
PORT_MAX = 65535
BROWSER_WIDTH_RANGE = (1200, 1400)
COMMON_ASPECT_RATIOS = [16 / 9, 16 / 10]
PAGE_LOAD_RETRY = 3
PAGE_LOAD_INTERVAL = 2
PAGE_LOAD_TIMEOUT = 30
DOC_LOADED_TIMEOUT = 15
API_BASE_URL = "http://127.0.0.1:9911"
# 强制终止浏览器进程前，等待其自行退出的秒数（给 Windows Chrome 落盘留足时间）
BROWSER_EXIT_WAIT_TIMEOUT = 10

app = Flask(__name__)
CORS(app)

driver_map = {}
_port_counter = PORT_START
_port_lock = threading.Lock()

def cleanup_orphaned_chrome_processes():
    """清理孤立的 Chrome/Chromium 进程（仅限本服务分配的端口范围，且优先优雅退出）"""
    try:
        killed_count = 0
        active_ports = {data.get('port') for data in driver_map.values() if data.get('port')}
        orphaned_ports = set()

        for proc in psutil.process_iter(['pid', 'cmdline', 'name']):
            try:
                proc_name = (proc.info.get('name') or '').lower()
                cmdline = proc.info.get('cmdline') or []

                if not cmdline:
                    continue

                if 'chrome' in proc_name or 'chromium' in proc_name:
                    port_in_cmdline = None
                    for arg in cmdline:
                        if '--remote-debugging-port=' in str(arg):
                            try:
                                port_in_cmdline = int(str(arg).split('=')[1])
                            except Exception:
                                pass
                            break

                    if (
                        port_in_cmdline
                        and PORT_START <= port_in_cmdline <= PORT_MAX
                        and port_in_cmdline not in active_ports
                    ):
                        orphaned_ports.add(port_in_cmdline)
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                pass

        for port in sorted(orphaned_ports):
            before = len(_find_browser_processes_by_port(port))
            _terminate_browser_by_port(port)
            after = len(_find_browser_processes_by_port(port))
            cleaned = max(0, before - after)
            killed_count += cleaned
            logger.info(f"清理孤立进程端口: port={port}, 清理进程数={cleaned}")

        if killed_count > 0:
            logger.info(f"共清理了 {killed_count} 个孤立 Chrome 进程")

        gc.collect()

        return killed_count
    except Exception as e:
        logger.error(f"清理孤立进程失败: {e}")
        return 0

def get_available_port() -> int:
    """获取一个可用的端口号"""
    global _port_counter
    with _port_lock:
        port = _port_counter
        _port_counter += 1
        # 如果端口超过最大值，重置到起始端口
        if _port_counter > PORT_MAX:
            _port_counter = PORT_START
        return port

# 定义查找元素的方式映射
FIND_TYPES = {
    "id": "#",
    "class": ".",
    "css": "",
    "xpath": "xpath:",
    "name": "@name=",
    "tag_name": "tag:",
    "link_text": "text:",
    "partial_link_text": "text:"
}

def is_browser_alive(page: Any) -> bool:
    """检查浏览器是否存活

    Args:
        page: DrissionPage 页面对象

    Returns:
        bool: 浏览器是否存活
    """
    try:
        # DrissionPage 4.x 检查页面是否存活的方式
        # 尝试访问页面属性，如果失败说明已关闭
        _ = page.url
        return True
    except Exception:
        return False

def _cookie_export_path(cookie_path: Optional[str], driver_name: str) -> Optional[str]:
    """获取 session cookie 导出文件路径

    Args:
        cookie_path: cookie 根目录
        driver_name: 浏览器实例名称

    Returns:
        Optional[str]: 导出文件路径，cookie_path 为空时返回 None
    """
    if not cookie_path:
        return None
    return os.path.join(cookie_path, driver_name, COOKIE_EXPORT_FILENAME)

def _export_cookies(page: Any, cookie_path: Optional[str], driver_name: str) -> bool:
    """仅导出浏览器的 session cookie 到 JSON 文件

    持久 cookie 由 Chrome 自行写入 user-data-dir 落盘；若把持久 cookie 也导出
    并在下次启动时回注，浏览器异常退出未刷新快照时会导致旧持久 cookie 覆盖
    user-data-dir 中更新后的风控凭证，从而触发短信验证。因此只抢救 session cookie。

    Args:
        page: DrissionPage 页面对象
        cookie_path: cookie 根目录
        driver_name: 浏览器实例名称

    Returns:
        bool: 是否导出成功
    """
    export_path = _cookie_export_path(cookie_path, driver_name)
    if not export_path:
        return False
    try:
        cookies = page.cookies(all_domains=True, all_info=True)
        count = save_session_cookies(export_path, cookies)
        logger.info(f"已导出 {count} 条 session cookie（{driver_name}）")
        return True
    except Exception as e:
        logger.warning(f"导出 session cookie 失败（{driver_name}）: {e}")
        return False

def _restore_cookies(page: Any, cookie_path: Optional[str], driver_name: str) -> bool:
    """启动后回注未过期的 session cookie（不覆盖已有持久 cookie）

    Args:
        page: DrissionPage 页面对象
        cookie_path: cookie 根目录
        driver_name: 浏览器实例名称

    Returns:
        bool: 是否执行了有效回注或无需回注
    """
    export_path = _cookie_export_path(cookie_path, driver_name)
    if not export_path:
        return False
    try:
        saved_cookies = load_session_cookies(
            export_path,
            max_age_seconds=SESSION_COOKIE_MAX_AGE_SECONDS,
        )
        if saved_cookies is None:
            logger.info(f"未找到有效的 session cookie 快照或已过期，跳过回注（{driver_name}）")
            return False
        if not saved_cookies:
            return True

        # 读取浏览器从 user-data-dir 已加载的 cookie，避免回注时覆盖任何已有条目
        try:
            existing_cookies = page.cookies(all_domains=True, all_info=True)
        except Exception as read_err:
            logger.debug(f"读取当前浏览器 cookie 失败，按空列表处理（{driver_name}）: {read_err}")
            existing_cookies = []

        cookies_to_restore = prepare_session_cookies_for_restore(saved_cookies, existing_cookies)
        if not cookies_to_restore:
            logger.info(f"无新增 session cookie 需要回注（{driver_name}）")
            return True

        try:
            page.set.cookies(cookies_to_restore)
        except Exception:
            # 整批失败时逐条设置并跳过异常项，避免单条格式问题影响整体
            for cookie in cookies_to_restore:
                try:
                    page.set.cookies(cookie)
                except Exception:
                    continue
        logger.info(f"已回注 {len(cookies_to_restore)} 条 session cookie（{driver_name}）")
        return True
    except Exception as e:
        logger.warning(f"回注 session cookie 失败（{driver_name}）: {e}")
        return False

def _find_browser_processes_by_port(port: int) -> list:
    """精确匹配 remote debugging 端口的 Chrome 进程

    Args:
        port: 远程调试端口号

    Returns:
        list: 匹配的 psutil.Process 列表
    """
    procs = []
    expected_arg = f"--remote-debugging-port={port}"
    for proc in psutil.process_iter(['pid', 'cmdline', 'name']):
        try:
            cmdline = proc.info.get('cmdline') or []
            proc_name = proc.info.get('name', '').lower()
            if 'chrome' not in proc_name and 'chromium' not in proc_name:
                continue
            if any(str(arg) == expected_arg for arg in cmdline):
                procs.append(proc)
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            pass
    return procs

def _wait_browser_exit(port: int, timeout: float) -> bool:
    """等待指定端口的浏览器进程全部退出

    Args:
        port: 远程调试端口号
        timeout: 等待超时时间（秒）

    Returns:
        bool: 是否已全部退出
    """
    deadline = time.time() + timeout
    while time.time() < deadline:
        if not _find_browser_processes_by_port(port):
            return True
        time.sleep(0.5)
    return not _find_browser_processes_by_port(port)

def _terminate_browser_by_port(port: int) -> None:
    """终止指定端口的浏览器进程（优雅退出优先）

    Chrome 的 cookie 是异步批量落盘的，直接 SIGKILL 可能丢失
    最后几秒的 cookie 更新，因此按 等待退出 → SIGTERM → SIGKILL 递进。
    """
    try:
        # page.quit() 已请求关闭，先等待进程自行退出（落盘未写入的数据）
        if _wait_browser_exit(port, BROWSER_EXIT_WAIT_TIMEOUT):
            return

        # 超时未退出，尝试 SIGTERM 优雅终止
        procs = _find_browser_processes_by_port(port)
        for proc in procs:
            try:
                proc.terminate()
                logger.info(f"向浏览器进程发送终止信号: PID={proc.pid}, port={port}")
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass

        if _wait_browser_exit(port, BROWSER_EXIT_WAIT_TIMEOUT):
            return

        # 仍未退出，最后强制清理
        for proc in _find_browser_processes_by_port(port):
            try:
                proc.kill()
                logger.info(f"强制清理浏览器进程: PID={proc.pid}, port={port}")
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass
    except Exception as e:
        logger.warning(f"终止浏览器进程失败（port={port}）: {e}")

def click_element(page, find_type: str, find_value: str) -> bool:
    """
    点击页面元素

    Args:
        page: DrissionPage 页面对象
        find_type: 查找类型 (id, class, xpath, css, text, tag)
        find_value: 查找值

    Returns:
        bool: 点击是否成功
    """
    try:
        if find_type not in FIND_TYPES:
            logger.error(f"不支持的查找类型: {find_type}")
            return False

        # 根据查找类型构造选择器
        if find_type == "id":
            selector = f"#{find_value}"
        elif find_type == "class":
            selector = f".{find_value}"
        elif find_type == "xpath":
            selector = f"xpath:{find_value}"
        elif find_type == "css":
            selector = find_value
        elif find_type == "text":
            selector = f"text:{find_value}"
        elif find_type == "tag":
            selector = f"tag:{find_value}"
        else:
            selector = find_value

        element = page.ele(selector)
        if element:
            element.click()
            return True
        else:
            logger.warning(f"未找到元素: {selector}")
            return False
    except Exception as e:
        logger.error(f"点击失败: {str(e)}")
        return False

def close_driver(name: str) -> bool:
    """关闭指定的浏览器实例

    Args:
        name: 浏览器实例名称

    Returns:
        bool: 是否关闭成功
    """
    try:
        if name not in driver_map:
            return True

        driver_data = driver_map[name]
        page = driver_data['driver']
        port = driver_data.get('port', None)
        cookie_path = driver_data.get('data', {}).get('cookie_path')

        # 关闭前导出 cookie（含 session cookie），供下次启动回注，保持登录态延续
        if is_browser_alive(page):
            _export_cookies(page, cookie_path, name)

        try:
            # 优先使用带超时的温和退出，避免 DrissionPage 提前硬杀进程导致 cookie 未落盘
            try:
                page.quit(timeout=BROWSER_EXIT_WAIT_TIMEOUT, force=False)
            except TypeError:
                page.quit()
        except Exception as quit_error:
            logger.warning(f"page.quit() 失败，尝试强制清理: {quit_error}")
            try:
                if hasattr(page, 'tabs'):
                    for tab in page.tabs:
                        try:
                            tab.close()
                        except:
                            pass
                del page
            except:
                pass

        if port:
            # 优雅等待浏览器进程退出，避免 SIGKILL 丢失尚未落盘的 cookie 写入
            _terminate_browser_by_port(port)

        del driver_map[name]

        gc.collect()

        logger.info(f"浏览器实例 {name} 已关闭")
        return True
    except Exception as e:
        logger.error(f"关闭浏览器失败: {str(e)}")
        if name in driver_map:
            del driver_map[name]
        return False

def close_all_drivers() -> bool:
    """关闭所有浏览器实例

    Returns:
        bool: 是否关闭成功
    """
    try:
        closed_count = 0
        for key in list(driver_map.keys()):
            try:
                if close_driver(key):
                    closed_count += 1
            except Exception as e:
                logger.error(f"关闭实例 {key} 失败: {e}")
                if key in driver_map:
                    del driver_map[key]

        gc.collect()

        logger.info(f"已关闭 {closed_count} 个浏览器实例，执行内存清理")
        return True
    except Exception as e:
        logger.error(f"关闭所有浏览器失败: {str(e)}")
        return False


def create_driver(post_data: Dict[str, Any]) -> Dict[str, Any]:
    """创建新的浏览器实例

    Args:
        post_data: 浏览器创建参数

    Returns:
        Dict[str, Any]: 创建结果
    """
    account = post_data.get('account')
    url = post_data.get('url')
    option_type = post_data.get('type')
    login_id = post_data.get('login_id')
    driver_name = f"{account}_{option_type}"
    cookie_path = post_data.get('cookie_path')
    extension_paths = post_data.get('extension_path')

    if not account:
        return {"success": False, "code": 200, "message": "账号不能为空"}

    if driver_name in driver_map:
        close_driver(driver_name)

    try:

          # 为每个实例分配唯一的端口
        port = get_available_port()
        # 创建 ChromiumOptions 配置
        options = ChromiumOptions()
        # 设置 edge 兼容模式
        # options.set_browser_path("/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge")

        options.set_local_port(port)
        if cookie_path:
            options.set_user_data_path(os.path.join(cookie_path, driver_name))

        # # 添加扩展
        if extension_paths:
            for path in extension_paths:
                logger.info(f"为 {driver_name} 添加扩展: {path}")
                options.add_extension(path)

        # 设置窗口大小（同一账号每次重启尺寸一致，保持指纹稳定；不启用 --start-maximized 避免受远程桌面分辨率影响）
        base_width, height = stable_window_size(driver_name, BROWSER_WIDTH_RANGE, COMMON_ASPECT_RATIOS)
        options.set_argument(f'--window-size={base_width},{height}')

        # options.set_argument('--ignore-certificate-errors')  # 关键参数
        # options.set_argument('--disable-web-security')  # 关键参数


        # 创建 ChromiumPage 实例
        page = ChromiumPage(options)

        # 回注上次导出的 session cookie，使登录态跨重启延续（绝不覆盖已有持久 cookie）
        _restore_cookies(page, cookie_path, driver_name)

        try:
            # 访问目标 URL，带重试机制
            page.get(url, retry=PAGE_LOAD_RETRY, interval=PAGE_LOAD_INTERVAL, timeout=PAGE_LOAD_TIMEOUT)

            # 等待页面完全加载
            try:
                page.wait.doc_loaded(timeout=DOC_LOADED_TIMEOUT)
            except Exception as wait_error:
                logger.info(f"等待页面加载超时，继续尝试: {str(wait_error)}")
                # 即使等待超时，也继续尝试后续操作

            # 设置 localStorage
            info = {
                "account": account,
                "type": option_type,
                "login_id": login_id,
                "auto_start": 1,
            }

            # 尝试设置 localStorage，最多重试 3 次
            info_json_literal = json.dumps(json.dumps(info, ensure_ascii=False))
            for attempt in range(3):
                try:
                    page.run_js(f"window.localStorage.setItem('mz_plugins_account_info', {info_json_literal});")
                    break
                except Exception:
                    if attempt < 2:
                        time.sleep(1)
                    else:
                        logger.debug("设置 localStorage 最终失败，继续创建实例")

            # 保存浏览器实例
            driver_map[driver_name] = {
                'driver': page,
                'data': post_data,
                'last_time': datetime.now(),
                'base_width': base_width,
                'height': height,
                'port': port,
            }
            return {"success": True, "code": 200, "message": "创建成功"}

        except Exception as e:
            logger.error(f"浏览器启动失败: {str(e)}")
            try:
                page.quit()
            except Exception as quit_error:
                logger.warning(f"关闭浏览器时出错: {quit_error}")
            return {"success": False, "code": 200, "message": f"浏览器启动失败: {str(e)}"}

    except Exception as e:
        return {"success": False, "code": 200, "message": str(e)}

def cubic_bezier_curve(x1, y1, x2, y2, x_cp1=1, y_cp1=2, x_cp2=2, y_cp2=-1, num_points=20):
    """
    生成三次贝塞尔曲线上的点
    :param x1: 起始点x坐标
    :param y1: 起始点y坐标
    :param x2: 终点x坐标
    :param y2: 终点y坐标
    :param x_cp1: 第一个控制点x坐标
    :param y_cp1: 第一个控制点y坐标
    :param x_cp2: 第二个控制点x坐标
    :param y_cp2: 第二个控制点y坐标
    :param num_points: 曲线上的点数
    :return: 曲线上的点列表
    :example:
    points = cubic_bezier_curve(0, 0, 1, 1, 1, 2, 2, -1, 20)
    logger.debug(f"贝塞尔曲线点: {points}")
    """
    # 生成一个从0到1的数列，用于计算贝塞尔曲线上的点
    t = np.linspace(0, 1, num_points)
    points = []

    # 遍历参数t的每个值，计算曲线上对应点的坐标
    for t_val in t:
        # 三次贝塞尔曲线的公式
        x = np.power((1 - t_val), 3) * x1 + 3 * np.power((1 - t_val), 2) * t_val * x_cp1 + \
            3 * (1 - t_val) * np.power(t_val, 2) * x_cp2 + np.power(t_val, 3) * x2
        y = np.power((1 - t_val), 3) * y1 + 3 * np.power((1 - t_val), 2) * t_val * y_cp1 + \
            3 * (1 - t_val) * np.power(t_val, 2) * y_cp2 + np.power(t_val, 3) * y2

        # 将计算得到的点添加到列表中
        points.append((x, y))

    # 返回曲线上所有计算得到的点
    return points

def generate_bezier_track(points):
    """
    获取曲线上的点之间的差值

    :param points: 曲线上的点列表
    :return: 差值列表
    :example:
    points = [(0, 0), (1, 1), (2, 2), (3, 3)]
    differences = generate_bezier_track(points)
    logger.debug(f"轨迹差值: {differences}")
    # 输出: [(1, 1), (1, 1), (1, 1)]
    # 因为(0, 0)到(1, 1)的差值是(1, 1)，(1, 1)到(2, 2)的差值是(1, 1)，(2, 2)到(3, 3)的差值是(1, 1)
    """
    differences = []
    # 计算每一项与下一项的差值
    for i in range(len(points) - 1):
        # 当前点
        x1, y1 = points[i]
        # 下一个点
        x2, y2 = points[i + 1]
        # 计算差值
        dx = x2 - x1
        dy = y2 - y1
        # 添加到新列表
        differences.append((dx, dy))
    return differences

def handle_slider_drissionpage(page, base_width):
    """
    使用 DrissionPage 处理滑块验证码

    参数:
    page -- DrissionPage ChromiumPage 实例
    base_width -- 窗口基础宽度，用于计算贝塞尔曲线点数
    """

    try:
        logger.info(f"handle_slider_drissionpage 开始执行，base_width={base_width}")
        logger.info(f"当前 page 指向的 URL: {page.url}")

        # 等待并切换到外层 iframe (J_loginIframe)
        try:
            # 第一步：切换到 J_loginIframe
            outer_iframe = page.get_frame('#J_loginIframe', timeout=10)

            if outer_iframe:
                logger.info("已切换到外层 iframe (J_loginIframe)")

                # 第二步：在 J_loginIframe 内部切换到 baxia-dialog-content
                inner_iframe = outer_iframe.get_frame('#baxia-dialog-content', timeout=10)

                if inner_iframe:
                    logger.info("已切换到内层 iframe (baxia-dialog-content)")
                    target_frame = inner_iframe
                else:
                    logger.warning("未找到内层 iframe，使用外层 iframe")
                    target_frame = outer_iframe
            else:
                logger.warning("未找到外层 iframe，使用 page 作为 target_frame")
                target_frame = page

        except Exception as iframe_error:
            logger.error(f"切换 iframe 失败: {iframe_error}")
            target_frame = page

        # 等待滑块容器出现
        logger.info(f"page 对象: {page}")
        container = target_frame.ele('#nocaptcha', timeout=10)

        # 点击下 nocaptcha 容器，确保滑块加载
        if container:
            container.click()
            logger.info("点击了滑块容器 #nocaptcha 以确保加载")
            time.sleep(0.5)  # 等待滑块加载

        if not container:
            logger.error("未找到滑块容器 #nocaptcha")
            return False
        logger.info("找到滑块容器 #nocaptcha")

        # 等待并获取可拖动的滑块按钮元素
        slider_element = target_frame.ele('#nc_1_n1z', timeout=10)

        if not slider_element:
            logger.error("未找到滑块按钮 #nc_1_n1z")
            return False
        logger.info("找到滑块按钮 #nc_1_n1z")

        # 起始点的随机偏移
        x1, y1 = random.randint(0, 40), random.randint(0, 30)
        logger.info(f"滑块起始点随机偏移 x1={x1}, y1={y1}")

        # 获取轨道宽度
        track_element = target_frame.ele('#nc_1_n1t')

        if not track_element:
            logger.error("未找到轨道元素 #nc_1_n1t")
            return False

        # 获取轨道宽度（兼容不同版本的 DrissionPage）
        try:
            trough_width = int(track_element.rect.size[0])
        except Exception:
            # 如果 rect 不可用，使用 JavaScript 获取
            trough_width = int(target_frame.run_js("return document.querySelector('#nc_1_n1t').offsetWidth"))
        logger.info(f"轨道宽度 trough_width={trough_width}")

        # 获取滑块按钮尺寸（兼容不同版本的 DrissionPage）
        try:
            slider_rect = slider_element.rect
            slider_width = int(slider_rect.size[0])
            slider_height = int(slider_rect.size[1])
        except Exception:
            # 如果 rect 不可用，使用 JavaScript 获取
            slider_width = int(target_frame.run_js("return document.querySelector('#nc_1_n1z').offsetWidth"))
            slider_height = int(target_frame.run_js("return document.querySelector('#nc_1_n1z').offsetHeight"))
        logger.info(f"滑块尺寸 slider_width={slider_width}, slider_height={slider_height}")

        # 计算目标点
        slider_x = int(trough_width - slider_width)
        x2 = random.randint(slider_x, slider_x + 10) + x1
        y2 = random.randint(-10, 10) + y1
        logger.info(f"目标点坐标 x2={x2}, y2={y2}, slider_x={slider_x}")

        # 生成贝塞尔曲线轨迹
        # 减少点数使拖动更快，同时保持自然
        num_points = int(base_width * random.uniform(0.08, 0.12))
        points = cubic_bezier_curve(
            x1, y1, x2, y2,
            x_cp1=random.randint(30, 70),
            y_cp1=random.randint(-10, 10),
            x_cp2=random.randint(160, 220),
            y_cp2=random.randint(-10, 10),
            num_points=num_points
        )

        differences = generate_bezier_track(points)

        # 【关键】获取滑块元素在屏幕上的绝对坐标
        # 这样可以避免 iframe 内元素引用在页面重定向后失效的问题
        try:
            slider_location = slider_element.rect.location
            slider_screen_x = int(slider_location[0])
            slider_screen_y = int(slider_location[1])
            logger.info(f"滑块在屏幕上的绝对坐标: x={slider_screen_x}, y={slider_screen_y}")
        except Exception as loc_err:
            logger.error(f"获取滑块屏幕坐标失败: {loc_err}")
            # 尝试使用 JavaScript 获取
            try:
                rect_info = target_frame.run_js("""
                    var el = document.querySelector('#nc_1_n1z');
                    var rect = el.getBoundingClientRect();
                    return {x: rect.left + window.screenX, y: rect.top + window.screenY, width: rect.width, height: rect.height};
                """)
                slider_screen_x = int(rect_info['x'])
                slider_screen_y = int(rect_info['y'])
                logger.info(f"通过 JS 获取滑块屏幕坐标: x={slider_screen_x}, y={slider_screen_y}")
            except Exception as js_err:
                logger.error(f"通过 JS 获取滑块坐标也失败: {js_err}")
                return False

        # 使用 DrissionPage Actions 原生方式
        ac = page.actions
        logger.info(f"Actions owner page: {ac.owner}, 当前 page: {page}")

        # 1. 先随机移动到滑块附近区域（模拟用户鼠标移动）
        near_x = slider_screen_x + random.randint(-50, slider_width + 50)
        near_y = slider_screen_y + random.randint(-30, slider_height + 30)
        move_duration = random.uniform(0.3, 0.6)
        logger.info(f"先移动到滑块附近绝对坐标: near_x={near_x}, near_y={near_y}, duration={move_duration}")
        ac.move_to((near_x, near_y), duration=move_duration)
        sleep_time = random.uniform(0.1, 0.2)
        time.sleep(sleep_time)

        # 2. 在滑块按钮范围内随机选择起始点（使用绝对坐标）
        offset_x = random.randint(int(slider_width * 0.2), int(slider_width * 0.8))
        offset_y = random.randint(int(slider_height * 0.2), int(slider_height * 0.8))
        target_x = slider_screen_x + offset_x
        target_y = slider_screen_y + offset_y
        logger.info(f"滑块内部随机起始点绝对坐标 target_x={target_x}, target_y={target_y}")

        # 3. 缓慢移动到滑块上的随机位置（模拟用户瞄准）- 使用绝对坐标
        move_duration2 = random.uniform(0.08, 0.15)
        logger.info(f"缓慢移动到滑块上的随机位置，duration={move_duration2}")
        ac.move_to((target_x, target_y), duration=move_duration2)
        sleep_time2 = random.uniform(0.05, 0.15)
        time.sleep(sleep_time2)

        # 4. 移动到起始点并按住滑块（使用绝对坐标）
        hold_x = slider_screen_x + x1
        hold_y = slider_screen_y + y1
        logger.info(f"移动到起始点并按住滑块，绝对坐标 hold_x={hold_x}, hold_y={hold_y}")
        ac.move_to((hold_x, hold_y)).hold()

        # 5. 按照贝塞尔曲线轨迹移动（前快后慢并带轻微随机抖动，避免匀速机器特征）
        # 计算总目标时间约 3-4 秒，分配到每个点
        total_drag_time = random.uniform(3.0, 4.0)
        step_durations = compute_slider_step_durations(len(differences), total_drag_time)
        drag_start = time.time()
        for idx, (dx, dy) in enumerate(differences):
            ac.move(dx, dy, duration=step_durations[idx])

            # 每隔一段打印进度
            if idx % 30 == 0:
                logger.info(f"拖动进度: {idx}/{len(differences)}")

        drag_duration = time.time() - drag_start
        logger.info(f"拖动完成，总耗时 {drag_duration:.3f}s")

        # 6. 释放鼠标
        ac.release()
        time.sleep(0.5)
        logger.info("滑块拖动完成，准备返回 True")
        return True

    except Exception as e:
        logger.exception(f"处理滑块时出错: {e}")
        return False

# API路由
@app.route('/create_driver', methods=['POST'])
def handle_create_driver():
    return jsonify(create_driver(request.get_json()))

@app.route('/close_driver', methods=['POST'])
def handle_close_driver():
    data = request.get_json()
    if not data:
        return jsonify({"success": False, "code": 200, "message": "请求体不能为空"})

    name = data.get('name')
    if not name or not isinstance(name, str):
        return jsonify({"success": False, "code": 200, "message": "name 参数无效"})

    if name not in driver_map:
        return jsonify({"success": False, "code": 200, "message": f"{name}不存在"})

    success = close_driver(name)
    return jsonify({
        "success": success,
        "code": 200,
        "message": "关闭成功" if success else "关闭失败"
    })

@app.route('/export_cookies', methods=['POST'])
def handle_export_cookies():
    """导出指定浏览器实例的 cookies（含 session cookie）

    供定期调用做崩溃保护：浏览器意外崩溃时，最多丢失
    两次导出之间的 cookie 变更，而非自上次关闭以来的全部。
    """
    data = request.get_json()
    if not data:
        return jsonify({"success": False, "code": 200, "message": "请求体不能为空"})

    name = data.get('name')
    if not name or not isinstance(name, str):
        return jsonify({"success": False, "code": 200, "message": "name 参数无效"})

    if name not in driver_map:
        return jsonify({"success": False, "code": 200, "message": f"{name}不存在"})

    driver_data = driver_map[name]
    page = driver_data['driver']

    if not is_browser_alive(page):
        del driver_map[name]
        return jsonify({"success": False, "code": 200, "message": "浏览器已关闭"})

    cookie_path = driver_data.get('data', {}).get('cookie_path')
    success = _export_cookies(page, cookie_path, name)
    return jsonify({
        "success": success,
        "code": 200,
        "message": "导出成功" if success else "导出失败"
    })

@app.route('/simulate_click', methods=['POST'])
def handle_click():
    data = request.get_json()
    driver_name = data.get('name')

    if driver_name not in driver_map:
        return jsonify({"success": False, "message": "浏览器未启动"})

    driver_data = driver_map[driver_name]
    if not is_browser_alive(driver_data['driver']):
        del driver_map[driver_name]
        return jsonify({"success": False, "message": "浏览器已关闭"})

    driver_data['last_time'] = datetime.now()
    success = click_element(
        driver_data['driver'],
        data.get('type'),
        data.get('selector')
    )

    return jsonify({
        "success": success,
        "message": "点击成功" if success else "点击失败"
    })

@app.route('/check_online', methods=['POST'])
def handle_check_online():
    data = request.get_json()
    if not data:
        return jsonify({"success": False, "message": "请求体不能为空"})

    if not isinstance(data, list):
        return jsonify({"success": False, "message": "请求数据必须是列表格式"})

    result = []

    for item in data:
        if not isinstance(item, dict):
            continue
        new_accounts = [{**account, 'status': randint(0, 1)} for account in item.get('accounts', [])]
        result.append({
            'type': item.get('type'),
            'accounts': new_accounts
        })

    return jsonify({"success": True, "message": "服务正常", "data": result})

@app.route('/execute_script', methods=['POST'])
def handle_execute_script():
    """执行JavaScript脚本，可以指定path来选择特定标签页"""
    data = request.get_json()
    if not data:
        return jsonify({"success": False, "message": "请求体不能为空"})

    account = data.get('account')
    driver_type = data.get('type')
    script = data.get('script')
    target_path = data.get('path')

    if not account or not isinstance(account, str):
        return jsonify({"success": False, "message": "account 参数无效"})
    if not driver_type or not isinstance(driver_type, (str, int)):
        return jsonify({"success": False, "message": "type 参数无效"})
    if not script or not isinstance(script, str):
        return jsonify({"success": False, "message": "script 参数无效"})

    # 脚本安全检查：禁止危险操作
    dangerous_patterns = ['eval(', 'Function(', 'document.cookie', 'localStorage.clear']
    for pattern in dangerous_patterns:
        if pattern in script:
            return jsonify({"success": False, "message": f"脚本包含不允许的操作: {pattern}"})

    driver_name = f"{account}_{driver_type}"

    if driver_name not in driver_map:
        return jsonify({"success": False, "message": "浏览器未启动"})

    driver_data = driver_map[driver_name]
    page = driver_data['driver']

    if not is_browser_alive(page):
        del driver_map[driver_name]
        return jsonify({"success": False, "message": "浏览器已关闭"})

    try:
        # 如果没有指定path，在当前标签页执行
        if not target_path:
            result = page.run_js(script)
            return jsonify({
                "success": True,
                "message": "脚本执行成功",
                "result": result
            })

        # 如果指定了path，查找目标标签页
        tabs = page.get_tabs()
        target_tab = None

        for tab in tabs:
            current_path = urlparse(tab.url).path
            if current_path == target_path:
                target_tab = tab
                break

        if not target_tab:
            return jsonify({
                "success": False,
                "message": f"未找到路径为 '{target_path}' 的标签页"
            })

        # 切换到目标标签页并执行脚本
        target_tab.set.activate()
        result = target_tab.run_js(script)

        return jsonify({
            "success": True,
            "message": "脚本执行成功",
            "result": result
        })

    except Exception as e:
        return jsonify({
            "success": False,
            "message": f"脚本执行失败: {str(e)}"
        })

@app.route('/check_driver', methods=['POST'])
def handle_check_driver():
    """检查浏览器实例是否存在"""
    data = request.get_json()
    driver_name = f"{data.get('account')}_{data.get('type')}"

    if driver_name not in driver_map:
        return jsonify({"exists": False})

    if not is_browser_alive(driver_map[driver_name]['driver']):
        del driver_map[driver_name]
        return jsonify({"exists": False})

    return jsonify({"exists": True})

@app.route('/get_drivers', methods=['POST'])
def handle_get_drivers():
    """获取所有活跃的浏览器实例"""
    try:
        # 检查并清理已关闭的实例
        active_drivers = []
        for name, data in list(driver_map.items()):
            if is_browser_alive(data['driver']):
                active_drivers.append(name)
            else:
                del driver_map[name]

        return jsonify({
            "success": True,
            "drivers": active_drivers
        })
    except Exception as e:
        return jsonify({
            "success": False,
            "message": str(e)
        })

# 重启所有运行的 driver
@app.route('/restart_all_drivers', methods=['POST'])
def handle_restart_all_drivers():
    """重启所有运行的 driver"""
    try:
        logger.info("开始重启所有 driver...")

        # 在关闭前保存数据，因为 close_all_drivers 会清空 driver_map
        old_data_map = {name: data['data'] for name, data in list(driver_map.items())}

        close_all_drivers()

        cleanup_orphaned_chrome_processes()

        gc.collect()

        restart_count = 0
        for name, data in old_data_map.items():
            try:
                result = create_driver(data)
                if result.get('success'):
                    restart_count += 1
            except Exception as e:
                logger.error(f"重启 driver {name} 失败: {e}")

        logger.info(f"重启完成: {restart_count} 个实例")
        return jsonify({"success": True, "message": f"重启成功，共 {restart_count} 个实例"})
    except Exception as e:
        logger.error(f"重启所有 driver 失败: {e}")
        return jsonify({"success": False, "message": str(e)})

# 模拟用户滑动滑块
@app.route('/simulate_slider', methods=['POST'])
def handle_simulate_slider():
    """模拟用户滑动滑块"""
    data = request.get_json()
    logger.info(f"/simulate_slider 接收到请求数据: {data}")
    driver_name = data.get('name')

    if not driver_name:
        logger.error("simulate_slider 请求中缺少 name 字段")
        return jsonify({"success": False, "message": "参数错误，缺少 name"})

    if driver_name not in driver_map:
        logger.warning(f"simulate_slider：driver 不存在，name={driver_name}")
        return jsonify({"success": False, "message": "浏览器未启动"})

    driver_data = driver_map[driver_name]
    page = driver_data.get('driver')
    base_width = driver_data.get('base_width')
    logger.info(f"simulate_slider：找到 driver，base_width={base_width}")

    if not is_browser_alive(page):
        logger.warning(f"simulate_slider：浏览器已关闭，name={driver_name}，准备从 driver_map 中删除")
        del driver_map[driver_name]
        return jsonify({"success": False, "message": "浏览器已关闭"})

    try:
        # 【诊断】检查 page 对象的状态
        logger.info(f"simulate_slider：page 对象类型: {type(page)}")
        logger.info(f"simulate_slider：page 当前 URL: {page.url}")
        logger.info(f"simulate_slider：page tab_id: {getattr(page, 'tab_id', 'N/A')}")

        # 获取所有 tabs 信息
        try:
            tabs = page.get_tabs()
            logger.info(f"simulate_slider：当前浏览器共有 {len(tabs)} 个 tab")
            for i, tab in enumerate(tabs):
                logger.info(f"  Tab[{i}]: url={tab.url}, tab_id={getattr(tab, 'tab_id', 'N/A')}")
        except Exception as tabs_err:
            logger.warning(f"simulate_slider：获取 tabs 列表失败: {tabs_err}")

        # 【重要】确保当前 page 对应的 tab 是活跃的
        try:
            page.set.activate()
            logger.info("simulate_slider：已激活 page 对应的 tab")
        except Exception as activate_err:
            logger.warning(f"simulate_slider：激活 tab 失败: {activate_err}")

        # 处理滑块
        logger.info("simulate_slider：开始调用 handle_slider_drissionpage")
        success = handle_slider_drissionpage(page, base_width)
        logger.info(f"simulate_slider：handle_slider_drissionpage 返回结果 success={success}")
        if not success:
            return jsonify({"success": False, "message": "滑块滑动失败"})

        return jsonify({"success": True, "message": "滑块滑动成功"})

    except Exception as e:
        logger.exception(f"simulate_slider：处理过程中发生异常: {e}")
        return jsonify({"success": False, "message": str(e)})


class ServerThread(threading.Thread):
    def __init__(self, host='127.0.0.1', port=9911, configInfo={}):
        threading.Thread.__init__(self)
        self.host = host
        self.port = port
        self.server = None
        self.configInfo = configInfo

    def run(self):
        self.server = WSGIServer((self.host, self.port), app)
        self.server.serve_forever()

    def shutdown(self):
        if self.server:
            self.server.stop()
            close_all_drivers()

if __name__ == '__main__':
    server = ServerThread()
    server.start()
