import threading
from datetime import datetime, time, timedelta

import ttkbootstrap as tk
from ttkbootstrap.constants import *
from tkinter import ttk
from flask import Flask, jsonify, request, json
from selenium import webdriver
from selenium.webdriver.common.by import By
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
        "account": [],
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
        driver = driver_map[name]['driver']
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
            driver = driver_map[key]['driver']
            driver.quit()
        driver_map = {}
        is_closed = True
    except Exception as e:
        is_closed = False
        print(f"Error occurred while quitting the driver: {str(e)}")
    return is_closed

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
    driver = driver_map[driver_name]['driver']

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
        driver_map[driver_name] = {
            'driver': driver,
            'data': post_data,
            'last_time': datetime.now()
        }

        return {"success": True, 'code': 200, 'message': f'创建成功！'}
    else:
        return {"success": False, "code": 200, "message": "打开页面失败"}


def check_and_refresh_drivers():
    global driver_map
    current_time = datetime.now()
    
    for driver_name, driver_info in list(driver_map.items()):
        time_diff = current_time - driver_info['last_time']
        if time_diff > timedelta(minutes=5):
            print(f"Refreshing driver for {driver_name}")
            # Create new driver with stored data
            create_driver(driver_info['data'])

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

         # Start the checker thread
        self.checker_thread = threading.Timer(60, self.run_checker)  # 600 seconds = 10 minutes
        self.checker_thread.daemon = True  # Make it a daemon thread
        self.checker_thread.start()

        self.http_server = WSGIServer(('127.0.0.1', port), app)
        self.http_server.serve_forever()

    def run_checker(self):
        while True:
            check_and_refresh_drivers()
            time.sleep(60)  # Wait 10 minutes before next check

    def shutdown(self):
        print("Shutting down the server...")
        self.http_server.stop()
        print("Server has been shut down.")


class Application(tk.Frame):
    def __init__(self, master=None):
        super().__init__(master)
        self.read_ali_option()
        self.start_driver_button = None
        self.port_label = None
        self.setting_button = None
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
        self.readFileInfo()
        self.create_widgets()

    # 选项类型选择回调函数
    def select_option(self, event):
        selected_option_index = self.option_menu.current()
        accounts = OPTION_TYPES[selected_option_index]["account"]
        self.option = OPTION_TYPES[selected_option_index]
        self.update_account_options(accounts)

    def update_account_options(self, new_accounts):
        self.account_option_menu['values'] = new_accounts
        self.selected_account.set(new_accounts[0])  # 设置默

    def select_account_option(self, event):
        print("Selected account option:", self.selected_account.get())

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

    def readFileInfo(self):
        try:
            with open('ext_path.pkl', 'rb') as f:
                ext_path = pickle.load(f)
                self.ext_path_entry = ext_path
        except FileNotFoundError:
            pass

        try:
            with open('cookie_path.pkl', 'rb') as f:
                cookie_path = pickle.load(f)
                self.cookie_path_entry = cookie_path
        except FileNotFoundError:
            pass

    def setting_action(self):
        settings_window = tk.Toplevel()
        settings_window.title("设置")
        settings_window.geometry("500x200")

        label1 = tk.Label(settings_window, text="插件目录: ")
        label1.grid(row=1, column=0, pady=16, sticky='W')

        self.ext_browser_button = tk.Button(settings_window, text="选择插件存放目录", command=self.browse_ext_file)
        self.ext_browser_button.grid(row=1, column=1, columnspan=3)

        label2 = tk.Label(settings_window, text="Cookie目录: ")
        label2.grid(row=2, column=0)

        self.cookie_path_button = tk.Button(settings_window, text="选择Cookie缓存目录", command=self.cookie_path_file)
        self.cookie_path_button.grid(row=2, column=1, columnspan=3, pady=16, sticky='W')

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

    def read_ali_option(self):
        names = []
        with open('names.txt', 'r', encoding='utf-8') as file:
            for line in file:
                # 去除每行的首尾空白字符（包括换行符）
                name = line.strip()
                # 将名字添加到列表中
                names.append(name)
        OPTION_TYPES[0]["account"] = names

    def create_widgets(self):

        self.start_button = tk.Button(self, text="启动服务", bootstyle=SUCCESS)
        self.start_button["command"] = self.start_service
        self.start_button.grid(row=1, column=0, pady=16, sticky='W')

        self.port_label = tk.Label(self, text="服务端口: ", bootstyle=DANGER)
        self.port_label.grid(row=1, column=1)

        self.setting_button = tk.Button(self, text="设置运行目录")
        self.setting_button["command"] = self.setting_action
        self.setting_button.grid(row=2, column=0, columnspan=3, pady=16, sticky='W')

        self.start_driver_button = tk.Button(self, text="打开浏览器", bootstyle="outline")
        self.start_driver_button["command"] = self.start_driver
        self.start_driver_button.grid(row=3, column=0, pady=16, sticky='W')

        # 取出所有选项名称

        option_names = [opt["name"] for opt in OPTION_TYPES]
        self.selected_option = tk.StringVar(self)
        self.selected_option.set(option_names[0])  # 设置默认值
        self.option_menu = ttk.Combobox(self, textvariable=self.selected_option, values=option_names, width=12, state='readonly')
        self.option_menu.grid(row=3, column=1, pady=16, padx=10, sticky='W')
        self.option_menu.bind('<<ComboboxSelected>>', self.select_option)
        self.option = OPTION_TYPES[0]


        self.selected_account = tk.StringVar(self)
        self.selected_account.set(OPTION_TYPES[0]["account"][0])
        self.account_option_menu = ttk.Combobox(self, textvariable=self.selected_account, values=OPTION_TYPES[0]["account"], width=6, state='readonly')
        self.account_option_menu.grid(row=3, column=2, pady=16, sticky='W')
        self.account_option_menu.bind('<<ComboboxSelected>>', self.select_account_option)


        self.stop_button = tk.Button(self, text="停止程序", command=self.stop_program, bootstyle=DANGER)
        self.stop_button.grid(row=4, column=0, pady=16, sticky='W')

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


root = tk.Window()
root.title('插件服务管理软件')
root.iconbitmap('icon.ico')
root.protocol("WM_DELETE_WINDOW", on_closing)
root.minsize(400, 300)

desktop_app = Application(master=root)
desktop_app.mainloop()
