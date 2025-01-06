import ttkbootstrap as tk
from ttkbootstrap.constants import *
from tkinter import ttk, messagebox, filedialog
import pickle
import requests
from threading import Thread
from queue import Queue
from server import ServerThread
import threading  # 添加到文件开头
import json

# 添加配置
CHECK_STATUS_URL = "http://example.com/api/check_status"  # 替换为实际的接口地址
CHECK_INTERVAL = 300  # 检查间隔，5分钟

# 浏览器选项配置
OPTION_TYPES = [
    {
        "type": 1,
        "buisness_channel": "48",
        "name": "阿里院内审方",
        "url": "https://alihealth.taobao.com/web-hospital/login",
        "account": [],
        "options": [],
        "auto": True,
        "extension_path": ["Ali_Reviewer_Assistant.crx"]
    },
    {
        "type": 2,
        "name": "京东天猫PDD审方",
        "url": "https://passport.shop.jd.com/login/index.action/jdm?ReturnUrl=https%3A%2F%2Frx.shop.jd.com",
        "account": ["李华芝", "徐颖", "何敏", "郭毅", "周笔花", "李依", "吴高峰", "张坤城", "张宝丰", "王世成",
                    "许力", "柴艾芳"],
        "auto": False,
        "extension_path": ["JD_Reviewer_Assistant.crx", "TM_Reviewer_Assistant.crx", "PDD_Reviewer_Assistant.crx"]
    },
    {
        "type": 3,
        "name": "美团审方",
        "url": "https://health.meituan.com/hospital#/prescriptionReviewList",
        "account": ["李华芝", "徐颖", "何敏", "郭毅", "周笔花", "李依", "吴高峰", "张坤城", "张宝丰", "王世成",
                    "许力", "柴艾芳"],
        "auto": False,
        "extension_path": ["MEITUAN_Reviewer_Assistant.crx"]
    },
    {
        "type": 5,
        "name": "PDD开方",
        "url": "https://mms.pinduoduo.com/login",
        "account": ["dian1", "dian2", "dian3", "dian4"],
        "auto": False,
        "extension_path": ["PDD_Auto_Bot.crx"]
    },
    {
        "type": 6,
        "name": "阿里中医开方",
        "url": "https://app.alihealth.cn/prescriptionplatform_v2",
        "account": ["dian1", "dian2", "dian3", "dian4"],
        "auto": False,
        "extension_path": ["Ali_Chinese_Assistant.crx"]
    }
]



class Application(tk.Frame):
    def __init__(self, master=None):
        super().__init__(master)
        self.master = master
        self.server = None
        self.host_name = None
        self.ext_path_entry = None
        self.cookie_path_entry = None
        self.option = None
        
        # 初始化UI组件
        self.start_driver_button = None
        self.port_label = None
        self.setting_button = None
        self.selected_option = tk.StringVar()
        self.selected_account = tk.StringVar()
        
        # 添加自动上下线相关属性
        self.auto_switch = tk.BooleanVar(value=False)
        self.switch_timer = None
        
        self.pack()
        self.read_ali_option()
        self.readFileInfo()
        self.create_widgets()
        self.select_option(None)


    def create_widgets(self):
        """创建UI组件"""
        # 启动服务按钮
        self.start_button = tk.Button(self, text="启动服务", bootstyle=SUCCESS)
        self.start_button["command"] = self.start_service
        self.start_button.grid(row=1, column=0, pady=16, sticky='W')

        # 端口显示标签
        self.port_label = tk.Label(self, text="服务端口: ", bootstyle=DANGER)
        self.port_label.grid(row=1, column=1)

        # 设置按钮
        self.setting_button = tk.Button(self, text="设置运行目录")
        self.setting_button["command"] = self.setting_action
        self.setting_button.grid(row=2, column=0, columnspan=3, pady=16, sticky='W')

        # 浏览器启动按钮
        self.start_driver_button = tk.Button(self, text="打开浏览器", bootstyle="outline")
        self.start_driver_button["command"] = self.start_driver
        self.start_driver_button.grid(row=3, column=0, pady=16, sticky='W')

        # 选项下拉菜单
        option_names = [opt["name"] for opt in OPTION_TYPES]
        self.option_menu = ttk.Combobox(self, textvariable=self.selected_option, 
                                      values=option_names, width=12, state='readonly')
        self.option_menu.grid(row=3, column=1, pady=16, padx=10, sticky='W')
        self.option_menu.bind('<<ComboboxSelected>>', self.select_option)
        self.option = OPTION_TYPES[0]

        # 账号下拉菜单
        self.account_option_menu = ttk.Combobox(self, textvariable=self.selected_account,
                                              values=OPTION_TYPES[0]["account"], width=6, state='readonly')
        self.account_option_menu.grid(row=3, column=2, pady=16, sticky='W')

        # 停止按钮
        self.stop_button = tk.Button(self, text="停止程序", command=self.stop_program, bootstyle=DANGER)
        self.stop_button.grid(row=4, column=0, pady=16, sticky='W')
        
        # 添加自动上下线开关
        self.auto_switch_check = tk.Checkbutton(
            self, 
            text="自动上下线",
            variable=self.auto_switch,
            command=self.toggle_auto_switch
        )
        self.auto_switch_check.grid(row=4, column=1, pady=16, sticky='W')

    def read_ali_option(self):
        """读取阿里选项账号"""
        try:
            with open('config.json', 'r', encoding='utf-8') as file:
                data = json.load(file)
                # 从 alihealth 数组中提取 name 字段
                options = data.get("alihealth", [])
                names = [account["name"] for account in options]
                OPTION_TYPES[0]["account"] = names if names else ["默认账号"]
                OPTION_TYPES[0]["options"] = options
        except (FileNotFoundError, json.JSONDecodeError) as e:
                print(f"读取配置文件失败: {str(e)}")
                OPTION_TYPES[0]["account"] = ["默认账号"]

    def readFileInfo(self):
        """读取保存的配置信息"""
        # 读取插件路径
        try:
            with open('ext_path.pkl', 'rb') as f:
                self.ext_path_entry = pickle.load(f)
        except FileNotFoundError:
            pass
        
        # 读取cookie路径
        try:
            with open('cookie_path.pkl', 'rb') as f:
                self.cookie_path_entry = pickle.load(f)
        except FileNotFoundError:
            pass
        
        # 读取主机名
        try:
            with open('host_name.pkl', 'rb') as f:
                self.host_name = pickle.load(f)
        except FileNotFoundError:
            pass

    def setting_action(self):
        """打开设置窗口"""
        settings_window = tk.Toplevel()
        settings_window.title("设置")
        settings_window.geometry("500x400")

        # 插件目录设置
        label1 = tk.Label(settings_window, text="插件目录: ")
        label1.grid(row=1, column=0, padx=16, pady=16)

        self.ext_browser_button = tk.Button(settings_window, text="选择插件存放目录", 
                                          command=self.browse_ext_file)
        self.ext_browser_button.grid(row=1, column=1, columnspan=3, sticky='W')

        # Cookie目录设置
        label2 = tk.Label(settings_window, text="Cookie目录: ")
        label2.grid(row=2, column=0, padx=16)

        self.cookie_path_button = tk.Button(settings_window, text="选择Cookie缓存目录", 
                                          command=self.cookie_path_file)
        self.cookie_path_button.grid(row=2, column=1, columnspan=3, pady=16, sticky='W')

        # 主机名设置
        label3 = tk.Label(settings_window, text="主机名: ")
        label3.grid(row=3, column=0, padx=16)

        self.host_name_input = tk.Entry(settings_window)
        self.host_name_input.grid(row=3, column=1, columnspan=3, pady=16, sticky='W')
        if self.host_name:
            self.host_name_input.insert(0, self.host_name)

        # 保存按钮
        self.save_button = tk.Button(settings_window, text="保存主机名称", 
                                   command=self.save_host_name)
        self.save_button.grid(row=4, column=1, pady=16, sticky='W')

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
            with open('ext_path.pkl', 'wb') as f:
                pickle.dump(folder_path, f)

    def cookie_path_file(self):
        """选择Cookie目录"""
        folder_path = filedialog.askdirectory()
        if folder_path:
            self.cookie_path_entry = folder_path
            self.cookie_path_button["text"] = folder_path
            with open('cookie_path.pkl', 'wb') as f:
                pickle.dump(folder_path, f)

    def save_host_name(self):
        """保存主机名"""
        host_name = self.host_name_input.get().strip()
        if host_name:
            self.host_name = host_name
            with open('host_name.pkl', 'wb') as f:
                pickle.dump(host_name, f)
            messagebox.showinfo("提示", "主机名保存成功")
        else:
            messagebox.showinfo("提示", "主机名不能为空")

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
        self.account_option_menu['values'] = accounts
        self.selected_account.set(accounts[0] if accounts else "")

    def _validate_settings(self):
        """验证设置是否完整"""
        if not self.ext_path_entry:
            messagebox.showinfo("提示", "请先选择插件存放目录")
            return False
        if not self.cookie_path_entry:
            messagebox.showinfo("提示", "请先选择Cookie缓存目录")
            return False
        if not self.host_name:
            messagebox.showinfo("提示", "请先设置主机名")
            return False
        return True

    def request_server(self, path, data):
        """与后端服务通信"""
        try:
            # 始终使用 127.0.0.1，因为服务器运行在本地
            response = requests.post(
                f'http://127.0.0.1:9911/{path}',
                json=data,
                headers={'Content-Type': 'application/json'}
            )
            return response.json()
        except Exception as e:
            return {"success": False, "message": str(e)}

    def start_driver(self):
        """启动浏览器"""
        if not self.server or not self.server.is_alive():
            messagebox.showinfo("提示", "请先启动服务")
            return

        if not self._validate_settings():
            return

        self.start_driver_button.configure(state='disabled', text='浏览器启动中...')

        if not self.option:
            messagebox.showinfo("提示", "请先选择启动的服务类型")
            return
        
        if not self.selected_account.get():
            messagebox.showinfo("提示", "请先选择登录账号")
            return
        
        # 准备数据，添加主机名
        post_data = {
            'account': self.selected_account.get(),
            'type': self.option["type"],
            'url': self.option["url"],
            'cookie_path': self.cookie_path_entry,
            'extension_path': [
                f"{self.ext_path_entry}/{path}"
                for path in self.option["extension_path"]
            ] if self.option["extension_path"] else None,
            'host_name': self.host_name  # 添加主机名到请求数据中
        }

        # 在新线程中启动浏览器
        Thread(target=self._create_driver_thread, args=(post_data,), daemon=True).start()

    def _create_driver_thread(self, post_data):
        """在后台线程中创建浏览器"""
        try:
            result = self.request_server('create_driver', post_data)
            if not result["success"]:
                messagebox.showinfo("提示", f"浏览器启动失败: {result['message']}")
        except Exception as e:
            messagebox.showinfo("提示", f"浏览器启动失败: {str(e)}")
        finally:
            self.start_driver_button.configure(state='normal', text='打开浏览器')

    def start_service(self):
        """启动后端服务"""
        if not self.host_name:
            messagebox.showinfo("提示", "请先在设置中配置主机名")
            return
            
        # 始终在本地启动服务
        self.server = ServerThread(host='127.0.0.1')
        self.server.start()
        self.port_label["text"] = "服务端口: 9911"

    def stop_program(self):
        """停止程序"""
        if messagebox.askokcancel("确认", "确认关闭程序?"):
            self.stop_auto_switch()  # 停止自动上下线
            if self.server:
                self.server.shutdown()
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
        # 设置定时器，每5分钟执行一次
        self.switch_timer = threading.Timer(CHECK_INTERVAL, self.check_and_switch)
        self.switch_timer.daemon = True
        self.switch_timer.start()

    def stop_auto_switch(self):
        """停止自动上下线"""
        if self.switch_timer:
            self.switch_timer.cancel()
            self.switch_timer = None

    def check_and_switch(self):
        """检查并执行上下线操作"""
        try:
            if not self.auto_switch.get():
                return

            # 构建请求数据，只包含 auto=True 的渠道
            accounts_data = []
            for option in OPTION_TYPES:
                if option.get('auto', True):  # 只有 auto=True 的渠道才会被处理
                    accounts_data.append({
                        'type': option['type'],
                        'accounts': option['account']
                    })
            if not accounts_data:  # 如果没有需要自动处理的渠道，直接返回
                return

            check_data = {
                'host_name': self.host_name,
                'accounts': accounts_data
            }

            try:
                response = requests.post(
                    CHECK_STATUS_URL,
                    json=check_data,
                    timeout=10
                )
                result = response.json()

                if response.status_code == 200:
                    # 获取所有需要在线的账号（只处理 auto=True 的渠道）
                    online_accounts = set()
                    for channel in result.get('accounts', []):
                        channel_type = channel.get('type')
                        # 检查该渠道是否需要自动处理
                        if any(opt['type'] == channel_type and opt.get('auto', False) for opt in OPTION_TYPES):
                            accounts = channel.get('accounts', [])
                            for account in accounts:
                                online_accounts.add(f"{account}_{channel_type}")

                    # 检查当前在线账号
                    current_drivers = self.request_server('get_drivers', {})
                    if not current_drivers.get('success'):
                        return

                    current_accounts = set(current_drivers.get('drivers', []))

                    # 需要下线的账号
                    to_offline = list(current_accounts - online_accounts)
                    # 需要上线的账号
                    to_online = list(online_accounts - current_accounts)

                    # 串行处理下线操作
                    for driver_name in to_offline:
                        try:
                            account, type_str = driver_name.rsplit('_', 1)
                            channel_type = int(type_str)
                            print(f"正在处理下线: {account} (类型 {channel_type})")
                            success = self.process_offline(account, channel_type)
                            if not success:
                                print(f"账号 {account} 下线失败，继续处理下一个")
                        except Exception as e:
                            print(f"处理下线失败 {account}: {str(e)}")

                    # 串行处理上线操作
                    for driver_name in to_online:
                        try:
                            account, type_str = driver_name.rsplit('_', 1)
                            channel_type = int(type_str)
                            option = next((opt for opt in OPTION_TYPES if opt['type'] == channel_type), None)
                            if option:
                                print(f"正在处理上线: {account} (类型 {channel_type})")
                                success = self.process_online(option, account)
                                if not success:
                                    print(f"账号 {account} 上线失败，继续处理下一个")
                        except Exception as e:
                            print(f"处理上线失败 {account}: {str(e)}")

                else:
                    print(f"检查状态失败: {result.get('message', '未知错误')}")

            except requests.RequestException as e:
                print(f"请求外部接口失败: {str(e)}")

        except Exception as e:
            print(f"自动上下线出错: {str(e)}")

    def process_offline(self, account, channel_type):
        """处理账号下线"""
        try:
            # 执行下线脚本
            script_data = {
                'account': account,
                'type': channel_type,
                'script': 'window.postMessage({type: "MZ_PLUGIN_LOGOUT"}, "*")'
            }
            result = self.request_server('execute_script', script_data)
            if not result.get('success'):
                return False

            # 关闭浏览器
            close_data = {
                'name': f"{account}_{channel_type}"
            }
            result = self.request_server('close_driver', close_data)
            if result.get('success'):
                print(f"账号 {account} (类型 {channel_type}) 已下线")
                return True
            return False
        except Exception as e:
            print(f"处理账号 {account} 下线失败: {str(e)}")
            return False

    def process_online(self, option, account):
        """处理账号上线"""
        try:
            # 创建新的浏览器实例
            post_data = {
                'account': account,
                'type': option['type'],
                'url': option['url'],
                'cookie_path': self.cookie_path_entry,
                'extension_path': [
                    f"{self.ext_path_entry}/{path}"
                    for path in option['extension_path']
                ] if option['extension_path'] else None,
                'host_name': self.host_name
            }
            
            result = self.request_server('create_driver', post_data)
            if result.get('success'):
                print(f"账号 {account} (类型 {option['type']}) 已上线")
                return True
            else:
                print(f"账号 {account} 上线失败: {result.get('message')}")
                return False

        except Exception as e:
            print(f"处理账号 {account} 上线失败: {str(e)}")
            return False

# 创建主窗口
root = tk.Window()
root.title('插件服务管理软件')
root.iconbitmap('icon.ico')
root.protocol("WM_DELETE_WINDOW", lambda: app.stop_program())
root.minsize(400, 300)

app = Application(master=root)
app.mainloop()
