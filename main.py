import gc
import json
import os
import pickle
import random
import threading
import time
from queue import Queue
from threading import Thread
from tkinter import filedialog, messagebox, ttk
from typing import Any, Dict, Optional

import psutil
import requests
import ttkbootstrap as tk
from ttkbootstrap.constants import *

from server import ServerThread
from utils.logger import logger

CHECK_STATUS_URL = "https://asst.jhjk.com.cn/api/plugin/shift/getChannelAutoCommute"
API_BASE_URL = "http://127.0.0.1:9911"

MIN_CHECK_INTERVAL = 600
MAX_CHECK_INTERVAL = 900

# 定期重启间隔（小时），0 表示禁用无条件定期重启（默认禁用，避免中断登录态）；
# 如确需定期释放内存，可在 config.json 中显式设置 restart_interval_hours 为正数
RESTART_INTERVAL_HOURS = 0

CHANNEL_ID_TO_TYPE = {"48": 1, "76": 1, "50": 3, "51": 5, "53": 5}

TYPE_TO_PATH = {1: "/prescriptionplatform/verify", 5: "/chat-merchant/index.html"}

PLUGIN_MESSAGE_CHECK = "MZ_PLUGIN_CHECK"
PLUGIN_MESSAGE_LOGOUT = "MZ_PLUGIN_LOGOUT"

OPTION_TYPES = []

WEBHOOK_URL = ""
HOST_NAME = ""
CPU_THRESHOLD = 80
MEM_THRESHOLD = 85


class Application(tk.Frame):
    def __init__(self, master=None):
        super().__init__(master)
        self.cookie_path_button = None
        self.ext_browser_button = None
        self.stop_button = None
        self.account_option_menu = None
        self.auto_switch_check = None
        self.resource_check_check = None
        self.option_menu = None
        self.start_button = None
        self.master = master
        self.server = None
        self.ext_path_entry = None
        self.cookie_path_entry = None
        self.option = None

        self.start_driver_button = None
        self.port_label = None
        self.setting_button = None
        self.selected_option = tk.StringVar()
        self.selected_account = tk.StringVar()

        self.auto_switch = tk.BooleanVar(value=False)
        self.resource_check = tk.BooleanVar(value=False)
        self.switch_timer = None
        self.last_cleanup_time = 0

        self.pack()
        self.read_config_info()
        self.create_widgets()
        self.select_option(None)

    def create_widgets(self):
        """创建UI组件"""
        # 启动服务按钮
        self.start_button = tk.Button(self, text="启动服务", bootstyle=SUCCESS)
        self.start_button["command"] = self.start_service
        self.start_button.grid(row=1, column=0, pady=16, sticky="W")

        # 端口显示标签
        self.port_label = tk.Label(self, text="服务端口: ", bootstyle=DANGER)
        self.port_label.grid(row=1, column=1)

        # 设置按钮
        self.setting_button = tk.Button(self, text="设置运行目录")
        self.setting_button["command"] = self.setting_action
        self.setting_button.grid(row=2, column=0, columnspan=3, pady=16, sticky="W")

        # 浏览器启动按钮
        self.start_driver_button = tk.Button(
            self, text="打开浏览器", bootstyle="outline"
        )
        self.start_driver_button["command"] = self.start_driver
        self.start_driver_button.grid(row=3, column=0, pady=16, sticky="W")

        # 选项下拉菜单
        option_names = [opt["name"] for opt in OPTION_TYPES]
        self.option_menu = ttk.Combobox(
            self,
            textvariable=self.selected_option,
            values=option_names,
            width=12,
            state="readonly",
        )
        self.option_menu.grid(row=3, column=1, pady=16, padx=10, sticky="W")
        self.option_menu.bind("<<ComboboxSelected>>", self.select_option)
        self.option = OPTION_TYPES[0]

        # 账号下拉菜单
        self.account_option_menu = ttk.Combobox(
            self,
            textvariable=self.selected_account,
            values=OPTION_TYPES[0]["account"],
            width=6,
            state="readonly",
        )
        self.account_option_menu.grid(row=3, column=2, pady=16, sticky="W")

        # 停止按钮
        self.stop_button = tk.Button(
            self, text="停止程序", command=self.stop_program, bootstyle=DANGER
        )
        self.stop_button.grid(row=4, column=0, pady=16, sticky="W")

        # 添加自动上下线开关
        self.auto_switch_check = tk.Checkbutton(
            self,
            text="自动上下线",
            variable=self.auto_switch,
            command=self.toggle_auto_switch,
        )
        self.auto_switch_check.grid(row=4, column=1, pady=16, sticky="W")

        # 添加资源检查重启开关
        self.resource_check_check = tk.Checkbutton(
            self,
            text="资源检查重启",
            variable=self.resource_check,
        )
        self.resource_check_check.grid(row=4, column=2, pady=16, sticky="W")

        # self.test_btn = tk.Button(self, text="测试")
        # self.test_btn["command"] = self.test_action
        # self.test_btn.grid(row=4, column=2, pady=16, sticky='W')

    def migrate_pickle_to_json(self):
        """将 pickle 配置文件迁移到 JSON 格式（向后兼容旧版本）"""
        # 迁移插件路径
        if not os.path.exists("ext_path.json") and os.path.exists("ext_path.pkl"):
            try:
                with open("ext_path.pkl", "rb") as f:
                    ext_path = pickle.load(f)
                with open("ext_path.json", "w", encoding="utf-8") as f:
                    json.dump({"path": ext_path}, f, ensure_ascii=False, indent=2)
                logger.info("已将 ext_path.pkl 迁移到 ext_path.json")
            except Exception as e:
                logger.error(f"迁移插件路径配置失败: {str(e)}")

        # 迁移 Cookie 路径
        if not os.path.exists("cookie_path.json") and os.path.exists("cookie_path.pkl"):
            try:
                with open("cookie_path.pkl", "rb") as f:
                    cookie_path = pickle.load(f)
                with open("cookie_path.json", "w", encoding="utf-8") as f:
                    json.dump({"path": cookie_path}, f, ensure_ascii=False, indent=2)
                logger.info("已将 cookie_path.pkl 迁移到 cookie_path.json")
            except Exception as e:
                logger.error(f"迁移 Cookie 路径配置失败: {str(e)}")

    def read_config_info(self):
        """读取保存的配置信息"""
        self.migrate_pickle_to_json()

        try:
            with open("ext_path.json", "r", encoding="utf-8") as f:
                data = json.load(f)
                self.ext_path_entry = data.get("path")
        except FileNotFoundError:
            # 向后兼容：读取旧版 pickle
            try:
                with open("ext_path.pkl", "rb") as f:
                    self.ext_path_entry = pickle.load(f)
            except FileNotFoundError:
                pass
        except json.JSONDecodeError as e:
            logger.error(f"读取插件路径 JSON 失败: {str(e)}")

        try:
            with open("cookie_path.json", "r", encoding="utf-8") as f:
                data = json.load(f)
                self.cookie_path_entry = data.get("path")
        except FileNotFoundError:
            # 向后兼容：读取旧版 pickle
            try:
                with open("cookie_path.pkl", "rb") as f:
                    self.cookie_path_entry = pickle.load(f)
            except FileNotFoundError:
                pass
        except json.JSONDecodeError as e:
            logger.error(f"读取 Cookie 路径 JSON 失败: {str(e)}")

        """读取阿里选项账号"""
        global OPTION_TYPES, WEBHOOK_URL, HOST_NAME, CPU_THRESHOLD, MEM_THRESHOLD, RESTART_INTERVAL_HOURS
        try:
            with open("config.json", "r", encoding="utf-8") as file:
                data = json.load(file)
                # 从 alihealth 数组中提取 name 字段
                options = data.get("options", [])
                OPTION_TYPES = options
                # 读取 webhook 告警配置
                WEBHOOK_URL = data.get("webhook_url", "")
                HOST_NAME = data.get("host_name", "")
                # 读取资源阈值配置
                CPU_THRESHOLD = data.get("cpu_threshold", 80)
                MEM_THRESHOLD = data.get("mem_threshold", 85)
                # 读取定期重启间隔（小时），0 表示禁用（默认不主动全量重启）
                RESTART_INTERVAL_HOURS = data.get("restart_interval_hours", 0)
        except (FileNotFoundError, json.JSONDecodeError) as e:
            logger.error(f"读取配置文件失败: {str(e)}")
            OPTION_TYPES = []

    def test_action(self):
        """测试功能"""
        self.process_offline("dian1", 5)

    def setting_action(self):
        """打开设置窗口"""
        settings_window = tk.Toplevel()
        settings_window.title("设置")
        settings_window.geometry("500x400")

        # 插件目录设置
        label1 = tk.Label(settings_window, text="插件目录: ")
        label1.grid(row=1, column=0, padx=16, pady=16)

        self.ext_browser_button = tk.Button(
            settings_window, text="选择插件存放目录", command=self.browse_ext_file
        )
        self.ext_browser_button.grid(row=1, column=1, columnspan=3, sticky="W")

        # Cookie目录设置
        label2 = tk.Label(settings_window, text="Cookie目录: ")
        label2.grid(row=2, column=0, padx=16)

        self.cookie_path_button = tk.Button(
            settings_window, text="选择Cookie缓存目录", command=self.cookie_path_file
        )
        self.cookie_path_button.grid(row=2, column=1, columnspan=3, pady=16, sticky="W")

        # 显示已保存的路径
        if self.ext_path_entry:
            self.ext_browser_button["text"] = self.ext_path_entry
        if self.cookie_path_entry:
            self.cookie_path_button["text"] = self.cookie_path_entry

    def browse_ext_file(self):
        """选择插件目录"""
        folder_path = filedialog.askdirectory()
        if folder_path:
            self.ext_path_entry = folder_path
            self.ext_browser_button["text"] = folder_path
            try:
                with open("ext_path.json", "w", encoding="utf-8") as f:
                    json.dump({"path": folder_path}, f, ensure_ascii=False, indent=2)
                logger.info(f"插件路径已保存: {folder_path}")
            except Exception as e:
                logger.error(f"保存插件路径失败: {str(e)}")

    def cookie_path_file(self):
        """选择Cookie目录"""
        folder_path = filedialog.askdirectory()
        if folder_path:
            self.cookie_path_entry = folder_path
            self.cookie_path_button["text"] = folder_path
            try:
                with open("cookie_path.json", "w", encoding="utf-8") as f:
                    json.dump({"path": folder_path}, f, ensure_ascii=False, indent=2)
                logger.info(f"Cookie 路径已保存: {folder_path}")
            except Exception as e:
                logger.error(f"保存 Cookie 路径失败: {str(e)}")

    def select_option(self, event):
        """选项改变时的回调"""
        selected_index = 0
        if event is None:
            selected_index = 0
            self.option_menu.set(OPTION_TYPES[selected_index]["name"])
        else:
            selected_index = self.option_menu.current()
        self.option = OPTION_TYPES[selected_index]
        self.update_account_options(OPTION_TYPES[selected_index]["account"])

    def update_account_options(self, accounts):
        """更新账号下拉菜单选项"""
        self.account_option_menu["values"] = accounts
        self.selected_account.set(accounts[0] if accounts else "")

    def _validate_settings(self):
        """验证设置是否完整"""
        if not self.ext_path_entry:
            messagebox.showinfo("提示", "请先选择插件存放目录")
            return False
        if not self.cookie_path_entry:
            messagebox.showinfo("提示", "请先选择Cookie缓存目录")
            return False
        return True

    def request_server(
        self, path: str, data: Dict[str, Any]
    ) -> Optional[Dict[str, Any]]:
        """与后端服务通信

        Args:
            path: API 路径
            data: 请求数据

        Returns:
            Optional[Dict[str, Any]]: 响应数据，失败返回 None
        """
        try:
            # 始终使用本地服务器地址
            response = requests.post(
                f"{API_BASE_URL}/{path}",
                json=data,
                headers={"Content-Type": "application/json"},
            )
            return response.json()
        except Exception as e:
            return {"success": False, "message": str(e)}

    def start_driver(self) -> None:
        """启动浏览器"""
        if not self.server or not self.server.is_alive():
            messagebox.showinfo("提示", "请先启动服务")
            return

        if not self._validate_settings():
            return

        if not self.option:
            messagebox.showinfo("提示", "请先选择启动的服务类型")
            return

        if not self.selected_account.get():
            messagebox.showinfo("提示", "请先选择登录账号")
            return

        self.start_driver_button.configure(state="disabled", text="浏览器启动中...")

        # 准备数据，添加主机名
        account_name = self.selected_account.get()
        # [{'loginId': 'rldl', 'personName': '李治'}]
        login_id = ""
        for account in self.option.get("options", []):
            if account.get("personName", None) == account_name:
                login_id = account["loginId"]
                break

        post_data = {
            "account": account_name,
            "type": self.option["type"],
            "url": self.option["url"],
            "login_id": login_id,
            "cookie_path": self.cookie_path_entry,
            "extension_path": [
                f"{self.ext_path_entry}/{path}"
                for path in self.option["extension_path"]
            ]
            if self.option["extension_path"]
            else None,
        }

        # 脱敏日志输出，不记录敏感信息
        safe_log_data = {
            "type": post_data.get("type"),
            "account": post_data.get("account"),
            "url": post_data.get("url"),
        }
        logger.info(f"启动浏览器请求数据: {safe_log_data}")

        # 在新线程中启动浏览器
        Thread(
            target=self._create_driver_thread, args=(post_data,), daemon=True
        ).start()

    def _create_driver_thread(self, post_data):
        """在后台线程中创建浏览器"""
        try:
            result = self.request_server("create_driver", post_data)
            if not result["success"]:
                messagebox.showinfo("提示", f"浏览器启动失败: {result['message']}")
        except Exception as e:
            messagebox.showinfo("提示", f"浏览器启动失败: {str(e)}")
        finally:
            self.start_driver_button.configure(state="normal", text="打开浏览器")

    def start_service(self):
        """启动后端服务"""

        logger.info("启动后端服务")
        # 始终在本地启动服务
        self.server = ServerThread(host="127.0.0.1", configInfo=OPTION_TYPES)
        self.server.start()
        self.port_label["text"] = "服务端口: 9911"

    def stop_program(self):
        """停止程序"""
        if messagebox.askokcancel("确认", "确认关闭程序?"):
            self.stop_auto_switch()
            if self.server:
                try:
                    self.server.shutdown()
                except Exception as e:
                    logger.error(f"关闭服务器失败: {e}")
            try:
                gc.collect()
                logger.info("程序关闭，内存清理完成")
            except Exception as e:
                logger.error(f"内存清理失败: {e}")
            self.master.destroy()

    def toggle_auto_switch(self):
        """切换自动上下线状态"""
        if self.auto_switch.get():
            self.start_auto_switch()
        else:
            self.stop_auto_switch()

    def start_auto_switch(self):
        """启动自动上下线"""
        if not self.server or not self.server.is_alive():
            messagebox.showinfo("提示", "请先启动服务")
            self.auto_switch.set(False)
            return

        if not self._validate_settings():
            self.auto_switch.set(False)
            return

        # 立即执行一次检查
        self.check_and_switch()

    def stop_auto_switch(self):
        """停止自动上下线"""
        if self.switch_timer:
            self.switch_timer.cancel()
            self.switch_timer = None

    def check_and_switch(self):
        """检查并执行上下线操作"""
        logger.info("检查并执行上下线操作")
        try:
            if not self.auto_switch.get():
                return

            # 资源检查：CPU 和内存超过阈值时告警并重启 driver
            if self.resource_check.get():
                cpu_percent = psutil.cpu_percent(interval=1)
                memory_percent = psutil.virtual_memory().percent
                logger.info(f"资源使用 - CPU: {cpu_percent}%, 内存: {memory_percent}%")
                if cpu_percent > CPU_THRESHOLD or memory_percent > MEM_THRESHOLD:
                    alert_msg = f"资源告警 - 主机: {HOST_NAME}, CPU: {cpu_percent}%, 内存: {memory_percent}% 请人工检查"
                    logger.warning(alert_msg)

                    # 发送 webhook 告警（企业微信格式）
                    if WEBHOOK_URL:
                        try:
                            requests.post(
                                WEBHOOK_URL,
                                json={
                                    "msgtype": "text",
                                    "text": {
                                        "content": alert_msg,
                                        "mentioned_list": ["@all"],
                                    },
                                },
                                timeout=5,
                            )
                        except Exception as e:
                            logger.error(f"发送 webhook 告警失败: {str(e)}")

                    # 重启所有 driver 释放 Chrome 占用
                    logger.info("正在重启所有 driver 以释放资源...")
                    self.request_server("restart_all_drivers", {})
                    return  # 本次检查结束，等待下次定时执行

            # 构建请求数据，只包含 auto=True 的渠道
            accounts_data = []
            for option in OPTION_TYPES:
                if option.get("auto", True):  # 只有 auto=True 的渠道才会被处理
                    accounts_data.append(
                        {
                            "businessChannelId": option["businessChannelId"],
                            "userShiftInfoList": option["options"],
                        }
                    )
            if not accounts_data:  # 如果没有需要自动处理的渠道，直接返回
                return

            try:
                response = requests.post(
                    CHECK_STATUS_URL, json=accounts_data, timeout=10
                )
                result = response.json()
                if response.status_code == 200:
                    # 获取所有需要在线的账号（只处理 auto=True 的渠道）
                    online_accounts = set()
                    for channel in result.get("data", []):
                        businessChannelId = channel.get("businessChannelId")
                        channel_type = CHANNEL_ID_TO_TYPE.get(
                            f"{businessChannelId}", None
                        )
                        # 检查该渠道是否需要自动处理
                        if channel_type and any(
                            opt["businessChannelId"] == f"{businessChannelId}"
                            and opt.get("auto", True)
                            for opt in OPTION_TYPES
                        ):
                            accounts = channel.get("userShiftInfoList", [])
                            for account in accounts:
                                # 使用 name 字段作为账号标识
                                account_name = account.get("personName")
                                account_status = account.get("status")
                                if account_name and account_status == 1:
                                    online_accounts.add(
                                        f"{account_name}_{channel_type}"
                                    )

                    # 检查当前在线账号
                    current_drivers = self.request_server("get_drivers", {})
                    if not current_drivers.get("success"):
                        return

                    current_accounts = set(current_drivers.get("drivers", []))

                    # 需要下线的账号
                    to_offline = list(current_accounts - online_accounts)
                    # 需要上线的账号
                    to_online = list(online_accounts - current_accounts)
                    # 已经在线的账号，发送检查消息
                    to_check = list(current_accounts & online_accounts)
                    self._send_check_messages(to_check)

                    # 串行处理上线操作
                    for driver_name in to_online:
                        parsed = self._parse_driver_name(driver_name)
                        if not parsed:
                            continue
                        account, channel_type = parsed
                        try:
                            option = next(
                                (
                                    opt
                                    for opt in OPTION_TYPES
                                    if opt["type"] == channel_type
                                ),
                                None,
                            )
                            if option:
                                logger.info(
                                    f"正在处理上线: {account} (类型 {channel_type})"
                                )
                                success = self.process_online(option, account)
                                if not success:
                                    logger.warning(
                                        f"账号 {account} 上线失败，继续处理下一个"
                                    )
                        except Exception as e:
                            logger.error(f"处理上线失败 {account}: {str(e)}")

                    # 串行处理下线操作
                    for driver_name in to_offline:
                        parsed = self._parse_driver_name(driver_name)
                        if not parsed:
                            continue
                        account, channel_type = parsed
                        try:
                            logger.info(
                                f"正在处理下线: {account} (类型 {channel_type})"
                            )
                            success = self.process_offline(account, channel_type)
                            if not success:
                                logger.warning(
                                    f"账号 {account} 下线失败，继续处理下一个"
                                )
                        except Exception as e:
                            logger.error(f"处理下线失败 {account}: {str(e)}")

                else:
                    logger.error(f"检查状态失败: {result.get('message', '未知错误')}")

            except requests.RequestException as e:
                logger.error(f"请求外部接口失败: {str(e)}")

        except Exception as e:
            logger.error(f"自动上下线出错: {str(e)}")

        finally:
            if self.auto_switch.get():
                if self.switch_timer:
                    self.switch_timer.cancel()
                interval = random.randint(MIN_CHECK_INTERVAL, MAX_CHECK_INTERVAL)
                self.switch_timer = threading.Timer(interval, self.check_and_switch)
                self.switch_timer.daemon = True
                self.switch_timer.start()

                current_time = time.time()
                if self.last_cleanup_time == 0:
                    # 首次执行仅记录时间，避免程序启动后立即触发一次全量重启
                    self.last_cleanup_time = current_time
                elif (
                    RESTART_INTERVAL_HOURS > 0
                    and current_time - self.last_cleanup_time
                    >= RESTART_INTERVAL_HOURS * 3600
                ):
                    self.last_cleanup_time = current_time
                    logger.info("执行定期内存清理...")
                    try:
                        gc.collect()
                        self.request_server("restart_all_drivers", {})
                        logger.info("定期内存清理完成")
                    except Exception as cleanup_error:
                        logger.error(f"定期内存清理失败: {cleanup_error}")

    def _parse_driver_name(self, driver_name):
        """解析 driver 名称，返回账号和渠道类型"""
        try:
            account, type_str = driver_name.rsplit("_", 1)
            return account, int(type_str)
        except ValueError:
            logger.error(f"解析 driver 名称失败: {driver_name}")
            return None

    def _send_driver_message(self, account, channel_type, message_type):
        """向指定浏览器发送插件消息"""
        path = TYPE_TO_PATH[channel_type]
        script = f'window.postMessage({{type: "{message_type}"}}, "*")'
        script_data = {
            "account": account,
            "type": channel_type,
            "path": path,
            "script": script,
        }
        return self.request_server("execute_script", script_data)

    def _send_check_messages(self, driver_names):
        """向已在线的账号发送检查消息"""
        for driver_name in driver_names:
            parsed = self._parse_driver_name(driver_name)
            if not parsed:
                continue
            account, channel_type = parsed
            try:
                # 检查前先导出 cookie（含 session cookie），浏览器意外崩溃时
                # 最多丢失一个检查周期内的 cookie 变更，而非自上次关闭以来的全部
                export_result = self.request_server(
                    "export_cookies", {"name": driver_name}
                )
                if not export_result.get("success"):
                    logger.warning(
                        f"导出 cookie 失败 {driver_name}: {export_result.get('message')}"
                    )

                result = self._send_driver_message(
                    account, channel_type, PLUGIN_MESSAGE_CHECK
                )
                if result.get("success"):
                    logger.info(f"账号 {account} (类型 {channel_type}) 已发送检查消息")
                else:
                    logger.warning(f"账号 {account} 发送检查消息失败")
            except Exception as e:
                logger.error(f"发送检查消息失败 {driver_name}: {str(e)}")

    def process_offline(self, account, channel_type):
        """处理账号下线"""
        try:
            result = self._send_driver_message(
                account, channel_type, PLUGIN_MESSAGE_LOGOUT
            )
            if result.get("success"):
                logger.info(f"账号 {account} (类型 {channel_type}) 已下线")
                return True
            return False
        except Exception as e:
            logger.error(f"处理账号 {account} 下线失败: {str(e)}")
            return False

    def process_online(self, option, account):
        """处理账号上线"""
        try:
            # 从 options 中查找匹配的账号
            account_item = next(
                (item for item in option["options"] if item["personName"] == account),
                None,
            )
            if not account_item:
                logger.warning(f"未找到账号 {account} 的登录信息")
                return False

            # 创建新的浏览器实例
            post_data = {
                "account": account,
                "type": option["type"],
                "login_id": account_item.get("loginId", ""),
                "url": option["url"],
                "cookie_path": self.cookie_path_entry,
                "extension_path": [
                    f"{self.ext_path_entry}/{path}" for path in option["extension_path"]
                ]
                if option["extension_path"]
                else None,
            }

            result = self.request_server("create_driver", post_data)
            if result.get("success"):
                logger.info(f"账号 {account} (类型 {option['type']}) 已上线")
                return True
            else:
                logger.error(f"账号 {account} 上线失败: {result.get('message')}")
                return False

        except Exception as e:
            logger.error(f"处理账号 {account} 上线失败: {str(e)}")
            return False


# 创建主窗口
root = tk.Window()
root.title("插件服务管理软件")
root.iconbitmap("icon.ico")
root.protocol("WM_DELETE_WINDOW", lambda: app.stop_program())
root.minsize(400, 300)
app = Application(master=root)
app.mainloop()
