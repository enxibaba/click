import threading
from flask import Flask, jsonify, request, json
from selenium import webdriver
from selenium.webdriver.common.by import By
import tkinter as tk
import tkinter.font as font
import pickle
import requests
import json
from threading import Thread
from tkinter import messagebox, filedialog
from gevent.pywsgi import WSGIServer
from flask_cors import CORS

app = Flask(__name__)
CORS(app)
driver_map = {}
port = None
server_thread = None

# 浏览器选项
OPTION_TYPES = [
    {
        "type": 1,
        "name": "阿里院内审方",
        "url": "https://alihealth.taobao.com/web-hospital/login",
        "account": ["李华芝", "徐颖", "李治", "何敏", "周彩燕", "黄海霞", "章勇", "周笔花", "柴艾芳", "龙萼泉", "戴娇琴",
                    "张毅", "杨凡", "肖诗敏", "陈轶",
                    "山丽", "吴珊珊", "赵清连", "邹东燕"],
        "extension_path": ["Ali_Reviewer_Assistant.crx"]
    },
    {
        "type": 2,
        "name": "京东天猫PDD审方",
        "url": "https://passport.shop.jd.com/login/index.action/jdm?ReturnUrl=https%3A%2F%2Frx.shop.jd.com",
        "account": ["李华芝", "徐颖", "何敏", "郭毅", "周笔花", "李依", "吴高峰", "张坤城", "张宝丰", "王世成",
                    "许力", "柴艾芳"],
        "extension_path": ["JD_Reviewer_Assistant.crx", "TM_Reviewer_Assistant.crx", "PDD_Reviewer_Assistant.crx"]
    },
    {
        "type": 3,
        "name": "美团审方",
        "url": "'https://health.meituan.com/hospital#/prescriptionReviewList",
        "account": ["李华芝", "徐颖", "何敏", "郭毅", "周笔花", "李依", "吴高峰", "张坤城", "张宝丰", "王世成",
                    "许力", "柴艾芳"],
        "extension_path": ["MEITUAN_Reviewer_Assistant.crx"]
    },
    {
        "type": 5,
        "name": "PDD开方",
        "url": "https://mms.pinduoduo.com/login",
        "account": ["dian1", "dian2", "dian3", "dian4"],
        "extension_path": ["PDD_Auto_Bot.crx"]
    },
    {
        "type": 6,
        "name": "阿里中医开方",
        "url": "https://app.alihealth.cn/prescriptionplatform_v2",
        "account": ["dian1", "dian2", "dian3", "dian4"],
        "extension_path": ["Ali_Chinese_Assistant.crx"]
    }
]

# 定义查找元素的方式
FIND_TYPES = {
    "id": By.ID,
    "class": By.CLASS_NAME,
    "css": By.CSS_SELECTOR,
    "xpath": By.XPATH,
    "name": By.NAME,
    "tag_name": By.TAG_NAME,
    "link_text": By.LINK_TEXT,
    "partial_link_text": By.PARTIAL_LINK_TEXT
}


def on_closing():
    desktop_app.stop_program()


def request_data(path, ports, data):
    headers = {'Content-Type': 'application/json'}
    url = f'http://127.0.0.1:{ports}/{path}'
    json_data = json.dumps(data)
    response = requests.post(url, data=json_data, headers=headers)
    return response.json()


def stop_all_threads():
    print("Stopping all threads...")
    for thread in threading.enumerate():
        if thread is not threading.main_thread():
            print(f"Stopping thread {thread.name}...")
            if isinstance(thread, threading.Timer):
                thread.cancel()
            thread.join()
            print(f"Thread {thread.name} has been stopped.")


def is_browser_alive(driver):
    try:
        # 尝试执行一个无害的操作，如获取当前页面标题
        return len(driver.window_handles) > 0
    except Exception as e:
        # 如果抛出异常，通常意味着浏览器已关闭或者连接断开
        return False


# 定义点击元素的函数
def click_element(driver, find_type, find_value):
    # 通过字典查找元素的方式
    element = driver.find_element(FIND_TYPES[find_type], find_value)

    # 在找到的元素上执行操作
    try:
        element.click()
        print("点击成功！")
        is_clicked = True
    except Exception as e:
        print("点击失败:", str(e))
        is_clicked = False

    return is_clicked


def close_driver(name):
    global driver_map
    try:
        driver = driver_map[name]
        driver.quit()
        del driver_map[name]
        is_closed = True
    except Exception as e:
        is_closed = False
        print(f"Error occurred while quitting the driver: {str(e)}")
    return is_closed


def close_all_driver():
    global driver_map
    try:
        for key in driver_map:
            driver = driver_map[key]
            driver.quit()
        driver_map = {}
        is_closed = True
    except Exception as e:
        is_closed = False
        print(f"Error occurred while quitting the driver: {str(e)}")
    return is_closed


# def is_process_running(process_name):
#     tmp_name = process_name
#     platform = sys.platform
#     if platform.startswith('win'):
#         # process_name.exe
#         tmp_name = f'{tmp_name}.exe'
#     elif platform.startswith('darwin'):
#         tmp_name = f"{tmp_name}.app"
#
#     for proc in psutil.process_iter():
#         try:
#             if proc.name().lower() == tmp_name.lower():
#                 return True
#         except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
#             pass
#     return False


@app.route('/close_driver', methods=['POST'])
def handle_close_request():
    json_data = request.get_json()
    name = json_data.get('name')

    if name not in driver_map:
        return jsonify({"success": False, 'code': 200, 'message': f'{name} 没在driver_map中'})

    is_close = close_driver(name)

    if is_close:
        return jsonify({"success": True, 'code': 200, 'message': '关闭成功！'})
    else:
        return jsonify({"success": False, "code": 200, 'message': '关闭失败'})


@app.route('/simulate_click', methods=['POST'])
def simulate_click():
    # 获取参数值
    json_data = request.get_json()
    driver_name = json_data.get('name')
    find_type = json_data.get('type')
    find_value = json_data.get('selector')

    global driver_map

    # 校验参数值是否有值
    for param in [driver_name, find_type, find_value]:
        if not param:
            return jsonify({"success": False, "code": 200, "message": f"{param}不能为空"})

    # 校验 driver_map 中是否有 param_value 对应的 driver
    if driver_name not in driver_map:
        return jsonify({"success": False, "code": 200, "message": "没有对应的driver"})
    # 获取对应的 driver 实例
    driver = driver_map[driver_name]

    try:
        is_clicked = click_element(driver, find_type, find_value)
        if is_clicked:
            return jsonify({"success": True, 'code': 200, 'message': '点击成功！'})
        else:
            return jsonify({"success": False, "code": 200, 'message': '点击失败'})
    except Exception as e:
        # 返回包含错误码的 JSON 对象
        return jsonify({"success": False, "code": 200, 'message': str(e)})


def create_driver(post_data):
    # 获取参数值 post_data {'account': account, 'type': option_type, 'url': url, 'cookie_path': cookie_path, 'extension_path': self.ext_path_entry}
    account = post_data.get('account')
    url = post_data.get('url')
    option_type = post_data.get('type')
    driver_name = f"{account}_{option_type}"
    cookie_path_entry = post_data.get('cookie_path')
    extension_paths = post_data.get('extension_path')

    global driver_map

    # 校验参数值是否有值
    if not account:
        return {"success": False, "code": 200, "message": f"插件登录账号{account}不能为空"}

    # 校验 driver_map 中是否有 param_value 对应的 driver
    if driver_name in driver_map:
        close_driver(driver_name)

    # 实例化 driver
    try:
        # 有些网站会在发送验证码时使用JavaScript来触发事件，所以需要禁用自动化控制
        options = webdriver.ChromeOptions()

        # 如果有扩展程序，则添加扩展程序
        if extension_paths and len(extension_paths) > 0:
            for extension in extension_paths:
                options.add_extension(extension)
        options.add_argument('user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, '
                             'like Gecko) Chrome/109.0.0.0 Safari/537.36')
        options.add_argument('--disable-blink-features=AutomationControlled')
        options.add_argument(f"--user-data-dir={cookie_path_entry}/{driver_name}")
        options.add_argument("--disable-gpu")  # 禁用 GPU 加速
        # 以最高权限运行
        options.add_argument('--no-sandbox')
        options.add_argument('--disable-popup-blocking')  # 禁用弹出拦截
        # 设置开发者模式启动，该模式下webdriver属性为正常值
        options.add_experimental_option('excludeSwitches', ['enable-automation'])
        options.add_experimental_option('useAutomationExtension', False)  #
        driver = webdriver.Chrome(options=options)
        driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
        # 打开页面
        driver.get(url)

        info = {"account": account, "type": option_type}
        script_string = f"window.localStorage.setItem('mz_plugins_account_info', JSON.stringify({info}));"
        # 添加 cookie
        driver.execute_script(script_string)
    except Exception as e:
        return {"success": False, "code": 200, "message": str(e)}

    # 判断页面是否打开
    if len(driver.window_handles) > 0:
        # 将 driver 保存到 driver_map 中
        driver_map[driver_name] = driver

        return {"success": True, 'code': 200, 'message': f'创建成功！'}
    else:
        return {"success": False, "code": 200, "message": "打开页面失败"}


class ServerThread(Thread):
    def __init__(self, flask_app):
        Thread.__init__(self)
        self.http_server = None
        self.ctx = flask_app.app_context()
        self.ctx.push()

    def run(self):
        global port
        # 获取随机的可用端口号
        port = 9911
        self.http_server = WSGIServer(('127.0.0.1', port), app)
        self.http_server.serve_forever()

    def shutdown(self):
        print("Shutting down the server...")
        self.http_server.stop()
        print("Server has been shut down.")


class Application(tk.Frame):
    def __init__(self, master=None):
        super().__init__(master)
        self.start_driver_button = None
        self.port_label = None
        self.stop_button = None
        self.start_button = None
        self.stop_button = None
        self.port = None
        self.ext_browser_button = None
        self.ext_path_entry = None

        self.cookie_path_button = None
        self.cookie_path_entry = None

        self.option_menu = None
        self.option = None
        self.selected_option = None

        self.account_option_menu = None
        self.selected_account = None

        self.master = master
        self.pack()
        self.create_widgets()

    # 选项类型选择回调函数
    def select_option(self, option_name):
        option = next((opt for opt in OPTION_TYPES if opt["name"] == option_name), None)
        if option is not None:
            self.option = option
            self.account_option_menu["menu"].delete(0, "end")

            for account in self.option["account"]:
                self.account_option_menu["menu"].add_command(label=account, command=lambda
                    account_name=account: self.select_account_option(account_name))
            self.select_account_option(self.option["account"][0])

    def select_account_option(self, account_name):
        self.selected_account.set(account_name)

    def read_file(self):

        # 尝试从文件中加载路径
        try:
            with open('ext_path.pkl', 'rb') as f:
                ext_path = pickle.load(f)
                self.ext_path_entry = ext_path
                if ext_path:
                    self.ext_browser_button["text"] = ext_path
        except FileNotFoundError:
            pass

        try:
            with open('cookie_path.pkl', 'rb') as f:
                cookie_path = pickle.load(f)
                self.cookie_path_entry = cookie_path
                if cookie_path:
                    self.cookie_path_button["text"] = cookie_path
        except FileNotFoundError:
            pass

    def start_service(self):
        global port
        global server_thread
        server_thread = ServerThread(app)
        server_thread.start()
        if server_thread.is_alive():
            print(f'Server started at port {port}')
        else:
            port = None
        self.port_label["text"] = f'服务端口: {port}'

    def create_widgets(self):

        self.start_button = tk.Button(self, text="启动服务")
        self.start_button["command"] = self.start_service
        self.start_button.grid(row=1, column=0, pady=16, sticky='W')

        self.port_label = tk.Label(self, text="服务端口: ")
        self.port_label.grid(row=1, column=1)

        plugin_tips_label = tk.Label(self, fg="red", wraplength=600)
        plugin_tips_label["text"] = "【插件安装】会根据所选渠道自动在插件存放目录获取，运行前请确保正确存放插件"
        plugin_tips_label.grid(row=2, column=0, columnspan=3, pady=16, sticky='W')

        self.ext_browser_button = tk.Button(self, text="选择插件存放目录")
        self.ext_browser_button["command"] = self.browse_ext_file
        self.ext_browser_button.grid(row=3, column=0, columnspan=3, pady=16, sticky='W')

        tips_label = tk.Label(self, fg="red")
        tips_label["text"] = "真实点击，在下方输入插件登录账号"
        tips_label.grid(row=4, column=0, columnspan=3, pady=16, sticky='W')

        self.cookie_path_button = tk.Button(self, text="选择Cookie缓存目录")
        self.cookie_path_button["command"] = self.cookie_path_file
        self.cookie_path_button.grid(row=5, column=0, columnspan=3, pady=16, sticky='W')

        self.start_driver_button = tk.Button(self, text="打开浏览器")
        self.start_driver_button["command"] = self.start_driver
        self.start_driver_button.grid(row=6, column=0, pady=16, sticky='W')

        # 取出所有选项名称
        option_names = [opt["name"] for opt in OPTION_TYPES]
        self.selected_option = tk.StringVar(self)
        self.selected_option.set(option_names[0])
        self.option = OPTION_TYPES[0]
        self.option_menu = tk.OptionMenu(self, self.selected_option, *option_names, command=self.select_option)
        self.option_menu.grid(row=6, column=1, pady=16, sticky='W')

        account_option = OPTION_TYPES[0]["account"][0]
        self.selected_account = tk.StringVar(self)
        self.selected_account.set(account_option)
        self.account_option_menu = tk.OptionMenu(self, self.selected_account, *OPTION_TYPES[0]["account"],
                                                 command=self.select_account_option)
        self.account_option_menu.grid(row=6, column=2, pady=16, sticky='W')

        self.stop_button = tk.Button(self, text="停止程序", fg="red", command=self.stop_program)
        self.stop_button.grid(row=7, column=0, pady=16, sticky='W')

        # 读取文件
        self.read_file()

    def browse_ext_file(self):
        folder_path = filedialog.askdirectory()
        self.ext_path_entry = folder_path
        if folder_path:
            self.ext_browser_button["text"] = folder_path
        else:
            self.ext_browser_button["text"] = "选择插件存放目录"
        # 保存路径到文件
        with open('ext_path.pkl', 'wb') as f:
            pickle.dump(folder_path, f)

    def cookie_path_file(self):
        folder_path = filedialog.askdirectory()
        self.cookie_path_entry = folder_path
        if folder_path:
            self.cookie_path_button["text"] = folder_path
        else:
            self.cookie_path_button["text"] = "选择Cookie缓存目录"
        # 保存路径到文件
        with open('cookie_path.pkl', 'wb') as f:
            pickle.dump(folder_path, f)

    def stop_program(self):
        global server_thread
        if messagebox.askokcancel("确认", "关闭服务程序后和浏览器通信中断，确认关闭？"):
            if server_thread:
                server_thread.shutdown()
            close_all_driver()
            stop_all_threads()
            self.master.destroy()

    def start_driver(self):
        global port
        if not port:
            messagebox.showinfo("提示", "请先启动服务")
            return

        account = self.selected_account.get()
        if account is None:
            messagebox.showinfo("提示", "请先选择插件登录账号")
            return

        cookie_path = self.cookie_path_entry

        if cookie_path is None:
            messagebox.showinfo("提示", "请先选择Cookie缓存目录")
            return

        option_type = self.option["type"]
        url = self.option["url"]

        full_extension_paths = None

        extension_path = self.option["extension_path"]

        # 判断 extension_path 数组是否有值
        if extension_path and len(extension_path) > 0 and self.ext_path_entry:
            full_extension_paths = [f"{self.ext_path_entry}/{path}" for path in extension_path]

        post_data = {'account': account, 'type': option_type, 'url': url, 'cookie_path': cookie_path,
                     'extension_path': full_extension_paths}
        response = create_driver(post_data)

        try:
            if not response.get('success'):
                messagebox.showinfo("提示",
                                    f"渠道：{self.selected_option} 账号：{account} 浏览器打开失败, 失败原因: {response.get('message')}")
        except Exception as e:
            messagebox.showinfo("提示",
                                f"渠道：{self.selected_option} 账号：{account} 浏览器打开失败, 浏览器打开失败, 失败原因: {e}")


root = tk.Tk()
# 获取默认字体对象
default_font = font.nametofont("TkDefaultFont")
# 设置字体大小为20
default_font.configure(size=20)
# 更新默认字体
root.option_add("*Font", default_font)
root.title('插件服务管理软件')
root.protocol("WM_DELETE_WINDOW", on_closing)
root.minsize(800, 600)

desktop_app = Application(master=root)
desktop_app.mainloop()
