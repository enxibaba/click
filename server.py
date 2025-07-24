from random import randint
from flask import Flask, jsonify, request
from selenium import webdriver
from selenium.webdriver.common.by import By
import threading
from datetime import datetime
from gevent.pywsgi import WSGIServer
from flask_cors import CORS
from urllib.parse import urlparse

app = Flask(__name__)
CORS(app)

# 全局变量
driver_map = {}  # 存储浏览器驱动实例

# 定义Selenium查找元素的方式映射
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

def is_browser_alive(driver):
    """检查浏览器是否存活"""
    try:
        return len(driver.window_handles) > 0
    except Exception:
        return False

def click_element(driver, find_type, find_value):
    """执行点击操作"""
    try:
        element = driver.find_element(FIND_TYPES[find_type], find_value)
        element.click()
        return True
    except Exception as e:
        print(f"点击失败: {str(e)}")
        return False

def close_driver(name):
    """关闭指定的浏览器实例"""
    try:
        driver = driver_map[name]['driver']
        driver.quit()
        del driver_map[name]
        return True
    except Exception as e:
        print(f"关闭浏览器失败: {str(e)}")
        return False

def close_all_drivers():
    """关闭所有浏览器实例"""
    try:
        for key in list(driver_map.keys()):
            close_driver(key)
        return True
    except Exception as e:
        print(f"关闭所有浏览器失败: {str(e)}")
        return False

def create_driver(post_data):
    """创建新的浏览器实例"""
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
        options = webdriver.ChromeOptions()
        if extension_paths:
            for path in extension_paths:
                options.add_extension(path)

        options.add_argument('user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/109.0.0.0 Safari/537.36')
        options.add_argument('--disable-blink-features=AutomationControlled')
        options.add_argument(f"--user-data-dir={cookie_path}/{driver_name}")
        options.add_argument("--disable-gpu")
        options.add_argument('--no-sandbox')
        options.add_argument('--disable-popup-blocking')
        options.add_argument("--disable-software-rasterize")
        options.add_experimental_option('excludeSwitches', ['enable-automation'])
        options.add_experimental_option('useAutomationExtension', False)
        # 设置语言: 设置浏览器的语言为常见的语言
        options.add_argument('--lang=zh-CN')
        # 禁用通知: 禁用浏览器的通知功能
        prefs = {"profile.default_content_setting_values.notifications": 2}
        options.add_experimental_option("prefs", prefs)
        # webdriver 添加 反爬虫 策略

        driver = webdriver.Chrome(options=options)
        try:
            driver.get(url)

            info = {
                "account": account, 
                "type": option_type,
                "login_id": login_id,
                "auto_start": 1,
            }
            driver.execute_script(f"window.localStorage.setItem('mz_plugins_account_info', JSON.stringify({info}));")

            if len(driver.window_handles) > 0:
                driver_map[driver_name] = {
                    'driver': driver,
                    'data': post_data,
                    'last_time': datetime.now()
                }
                return {"success": True, "code": 200, "message": "创建成功"}
            else:
                driver.quit()  # 关闭driver
                return {"success": False, "code": 200, "message": "页面打开失败"}

        except Exception as e:
            driver.quit()  # 关闭driver
            raise  # 重新抛出异常

    except Exception as e:
        return {"success": False, "code": 200, "message": str(e)}

# API路由
@app.route('/create_driver', methods=['POST'])
def handle_create_driver():
    return jsonify(create_driver(request.get_json()))

@app.route('/close_driver', methods=['POST'])
def handle_close_driver():
    name = request.get_json().get('name')
    if name not in driver_map:
        return jsonify({"success": False, "code": 200, "message": f"{name}不存在"})
    
    success = close_driver(name)
    return jsonify({
        "success": success,
        "code": 200,
        "message": "关闭成功" if success else "关闭失败"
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
     result = []
    
     for item in data:
        new_accounts = [{**account, 'status': randint(0, 1)} for account in item['accounts']]
        result.append({
            'type': item['type'],
            'accounts': new_accounts
        })

     return jsonify({"success": True, "message": "服务正常", "data": result})

@app.route('/execute_script', methods=['POST'])
def handle_execute_script():
    """执行JavaScript脚本，可以指定path来选择特定标签页"""
    data = request.get_json()
    driver_name = f"{data.get('account')}_{data.get('type')}"
    script = data.get('script')
    target_path = data.get('path')
    
    if not script:
        return jsonify({"success": False, "message": "脚本不能为空"})
        
    if driver_name not in driver_map:
        return jsonify({"success": False, "message": "浏览器未启动"})
        
    driver_data = driver_map[driver_name]
    driver = driver_data['driver']
    
    if not is_browser_alive(driver):
        del driver_map[driver_name]
        return jsonify({"success": False, "message": "浏览器已关闭"})
    
    try:
        # 确保切换到一个有效的标签页
        if len(driver.window_handles) > 0:
            driver.switch_to.window(driver.window_handles[0])
        
        # 如果没有指定path，在当前标签页执行
        if not target_path:
            result = driver.execute_script(script)
            return jsonify({
                "success": True,
                "message": "脚本执行成功",
                "result": result
            })

        # 如果指定了path，查找目标标签页
        target_handle = None
        for handle in driver.window_handles:
            driver.switch_to.window(handle)
            current_path = urlparse(driver.current_url).path
            if current_path == target_path:
                target_handle = handle
                break
        
        if not target_handle:
            return jsonify({
                "success": False,
                "message": f"未找到路径为 '{target_path}' 的标签页"
            })

        # 切换到目标标签页并执行脚本
        driver.switch_to.window(target_handle)
        result = driver.execute_script(script)
        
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
    for name, data in list(driver_map.items()):
        create_driver(data['data'])
    return jsonify({"success": True, "message": "重启成功"})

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