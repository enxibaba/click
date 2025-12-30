from random import randint
from flask import Flask, jsonify, request
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.action_chains import ActionChains
import threading
from datetime import datetime
from gevent.pywsgi import WSGIServer
from flask_cors import CORS
from urllib.parse import urlparse
import numpy as np
import time
import random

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
        options.add_argument('--ignore-certificate-errors')
        options.add_argument('--disable-web-security')
        options.add_argument('--disable-popup-blocking')
        options.add_argument("--disable-software-rasterize")
        options.add_experimental_option('excludeSwitches', ['enable-automation'])
        options.add_experimental_option('useAutomationExtension', False)
        # 设置语言: 设置浏览器的语言为常见的语言
        options.add_argument('--lang=zh-CN')
        # 禁用通知: 禁用浏览器的通知功能
        prefs = {"profile.default_content_setting_values.notifications": 2}
        options.add_experimental_option("prefs", prefs)
         # 设置窗口大小
        base_width = random.randint(1000, 1200)
        common_ratios = [16 / 9, 16 / 10, 4 / 3, 21 / 9]
        selected_ratio = random.choice(common_ratios)
        height = int(base_width / selected_ratio)
        options.add_argument(f'--window-size={base_width},{height}')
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
                    'last_time': datetime.now(),
                    'base_width': base_width,
                    'height': height
                }
                return {"success": True, "code": 200, "message": "创建成功"}
            else:
                driver.quit()
                return {"success": False, "code": 200, "message": "页面打开失败"}
        except Exception as e:
            driver.quit()
            return {"success": False, "code": 200, "message": str(e)}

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
    print(points)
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

def get_points_jian(points):
    """
    获取曲线上的点之间的差值

    :param points: 曲线上的点列表
    :return: 差值列表
    :example:
    points = [(0, 0), (1, 1), (2, 2), (3, 3)]
    differences = get_points_jian(points)
    print(differences)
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

def handle_slider_selenium3(driver, base_width):
    """
    使用 Selenium 3.14 处理滑块验证码
    
    参数:
    driver -- Selenium WebDriver 实例
    base_width -- 窗口基础宽度，用于计算贝塞尔曲线点数
    """
    try:
        # 先切换回主文档
        driver.switch_to.default_content()
        
        # 等待并切换到外层 iframe (J_loginIframe)
        wait = WebDriverWait(driver, 10)
        try:
            # 第一步：切换到 J_loginIframe
            outer_iframe = wait.until(
                EC.presence_of_element_located((By.ID, 'J_loginIframe'))
            )
            driver.switch_to.frame(outer_iframe)
            print("已切换到外层 iframe (J_loginIframe)")
            
            # 第二步：在 J_loginIframe 内部切换到 baxia-dialog-content
            inner_iframe = wait.until(
                EC.presence_of_element_located((By.ID, 'baxia-dialog-content'))
            )
            driver.switch_to.frame(inner_iframe)
            print("已切换到内层 iframe (baxia-dialog-content)")
            
        except Exception as iframe_error:
            print(f"切换 iframe 失败: {iframe_error}")
            # 打印当前页面的所有 iframe 供调试
            driver.switch_to.default_content()
            iframes = driver.find_elements(By.TAG_NAME, 'iframe')
            print(f"主页面上有 {len(iframes)} 个 iframe")
            for idx, frame in enumerate(iframes):
                frame_id = frame.get_attribute('id')
                frame_name = frame.get_attribute('name')
                print(f"  iframe {idx}: id={frame_id}, name={frame_name}")
        
        # 等待滑块容器出现
        print("driver:", driver)
        container = wait.until(
            EC.presence_of_element_located((By.CSS_SELECTOR, '#nocaptcha'))
        )
        print("找到滑块容器")
        
        # 等待并获取可拖动的滑块按钮元素
        slider_element = wait.until(
            EC.presence_of_element_located((By.CSS_SELECTOR, '#nc_1_n1z'))
        )
        print("找到滑块按钮")
        
        # 起始点的随机偏移
        x1, y1 = random.randint(0, 40), random.randint(0, 30)
        
        # 获取轨道宽度
        track_element = driver.find_element(By.CSS_SELECTOR, '#nc_1_n1t')
        trough_width = int(track_element.size['width'])
        print("trough_width:", trough_width)
        
        # 获取滑块按钮尺寸
        slider_width = int(slider_element.size['width'])
        slider_height = int(slider_element.size['height'])
        print("slider_width:", slider_width)
        print("slider_height:", slider_height)
        
        # 1. 先随机移动到滑块附近区域（模拟用户鼠标移动）
        near_x = random.randint(1, slider_width + 50)
        near_y = random.randint(0, slider_height + 50)
        
        # 移动到页面左上角作为起始点
        ActionChains(driver).move_to_element_with_offset(
            driver.find_element(By.TAG_NAME, 'body'), 0, 0
        ).perform()
        time.sleep(0.1)
        
        # 移动到滑块附近
        ActionChains(driver).move_by_offset(near_x, near_y).perform()
        time.sleep(random.uniform(0.1, 0.3))
        
        # 2. 在滑块按钮范围内随机选择起始点
        offset_x = random.randint(int(slider_width * 0.2), int(slider_width * 0.8))
        offset_y = random.randint(int(slider_height * 0.2), int(slider_height * 0.8))
        
        # 3. 缓慢移动到滑块上的随机位置（模拟用户瞄准）
        ActionChains(driver).move_to_element_with_offset(
            slider_element, offset_x, offset_y
        ).perform()
        time.sleep(random.uniform(0.1, 0.5))
        
        # 计算目标点
        slider_x = int(trough_width - slider_width)
        x2 = random.randint(slider_x, slider_x + 10) + x1
        y2 = random.randint(-10, 10) + y1
        
        # 生成贝塞尔曲线轨迹
        points = cubic_bezier_curve(
            x1, y1, x2, y2,
            x_cp1=random.randint(30, 70),
            y_cp1=random.randint(-10, 10),
            x_cp2=random.randint(160, 220),
            y_cp2=random.randint(-10, 10),
            num_points=int(base_width * 0.25)
        )
        differences = get_points_jian(points)
        
        # 移动到滑块起始位置
        ActionChains(driver).move_to_element_with_offset(
            slider_element, x1, y1
        ).perform()
        time.sleep(0.05)
        
        # 按住鼠标左键
        ActionChains(driver).click_and_hold(slider_element).perform()
        
        # 按照贝塞尔曲线轨迹移动
        for dx, dy in differences:
            ActionChains(driver).move_by_offset(dx, dy).perform()
            time.sleep(random.uniform(0, 0.01))
        
        # 释放鼠标
        ActionChains(driver).release().perform()
        time.sleep(2)
        
        print("滑块拖动完成")
        return True
        
    except Exception as e:
        print(f"处理滑块时出错: {e}")
        import traceback
        traceback.print_exc()
        return False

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

# 模拟用户滑动滑块
@app.route('/simulate_slider', methods=['POST'])
def handle_simulate_slider():
    """模拟用户滑动滑块"""
    data = request.get_json()
    driver_name = data.get('name')
    
    if driver_name not in driver_map:
        return jsonify({"success": False, "message": "浏览器未启动"})
        
    driver_data = driver_map[driver_name]
    driver = driver_data['driver']
    
    if not is_browser_alive(driver):
        del driver_map[driver_name]
        return jsonify({"success": False, "message": "浏览器已关闭"})
    
    try:
        # 确保切换到当前活动的标签页
        if len(driver.window_handles) > 0:
            driver.switch_to.window(driver.window_handles[-1])
            # 处理滑块
            success = handle_slider_selenium3(driver, driver_data['base_width'])
            if not success:
                return jsonify({"success": False, "message": "滑块滑动失败"})
            

        
        return jsonify({"success": True, "message": "滑块滑动成功"})
        
    except Exception as e:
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
    server.start() 