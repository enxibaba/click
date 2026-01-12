from random import randint
from flask import Flask, jsonify, request
from DrissionPage import ChromiumPage, ChromiumOptions
from DrissionPage._units.scroller import PageScroller as Scroller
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
_port_counter = 9999  # 起始端口号，用于为每个实例分配不同端口
_port_lock = threading.Lock()  # 端口分配锁

def get_available_port():
    """获取一个可用的端口号"""
    global _port_counter
    with _port_lock:
        port = _port_counter
        _port_counter += 1
        # 如果端口超过 65535，重置到起始端口
        if _port_counter > 65535:
            _port_counter = 9999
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

def is_browser_alive(page):
    """检查浏览器是否存活"""
    try:
        # DrissionPage 4.x 检查页面是否存活的方式
        # 尝试访问页面属性，如果失败说明已关闭
        _ = page.url
        return True
    except Exception:
        return False

def click_element(page, find_type, find_value):
    """执行点击操作"""
    try:
        # 根据查找类型构造选择器
        if find_type == "id":
            selector = f"#{find_value}"
        elif find_type == "class":
            selector = f".{find_value}"
        elif find_type == "css":
            selector = find_value
        elif find_type == "xpath":
            selector = f"xpath:{find_value}"
        elif find_type == "name":
            selector = f"@name={find_value}"
        elif find_type == "tag_name":
            selector = f"tag:{find_value}"
        elif find_type == "link_text":
            selector = f"text:{find_value}"
        elif find_type == "partial_link_text":
            selector = f"text:{find_value}"
        else:
            selector = find_value
            
        element = page.ele(selector)
        if element:
            element.click()
            return True
        return False
    except Exception as e:
        print(f"点击失败: {str(e)}")
        return False

def close_driver(name):
    """关闭指定的浏览器实例"""
    try:
        page = driver_map[name]['driver']
        page.quit()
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

          # 为每个实例分配唯一的端口
        port = get_available_port()
        # 创建 ChromiumOptions 配置
        options = ChromiumOptions()

        options.set_local_port(port).set_user_data_path(f"{cookie_path}/{driver_name}")

        # # 添加扩展
        # if extension_paths:
        #     for path in extension_paths:
        #         options.add_extension(path)
        
        # 设置 User-Agent
        # options.set_user_agent('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/109.0.0.0 Safari/537.36')
        
        # 添加启动参数
        # options.set_argument('--disable-blink-features=AutomationControlled')
        # options.set_argument("--disable-gpu")
        # options.set_argument('--no-sandbox')
        # options.set_argument('--ignore-certificate-errors')
        # options.set_argument('--disable-web-security')
        # options.set_argument('--disable-popup-blocking')
        # options.set_argument("--disable-software-rasterize")
        # options.set_argument('--lang=zh-CN')
        
        # 禁用自动化特征
        # options.set_pref('excludeSwitches', ['enable-automation'])
        # options.set_pref('useAutomationExtension', False)
        
        # 禁用通知
        # options.set_pref("profile.default_content_setting_values.notifications", 2)
        
        # 设置窗口大小
        base_width = random.randint(1200, 1400)
        common_ratios = [16 / 9, 16 / 10, 4 / 3]
        selected_ratio = random.choice(common_ratios)
        height = int(base_width / selected_ratio)
        options.set_argument(f'--window-size={base_width},{height}')

        options.set_argument('--start-maximized')
        options.set_argument('--ignore-certificate-errors')  # 关键参数
        options.set_argument('--disable-web-security')  # 关键参数


        # 创建 ChromiumPage 实例
        page = ChromiumPage(options)
        # 定义滚动函数
        new_func_name = "YunXi"
        Scroller.YunXi = new_func_name
        page.add_init_js(f"Element.prototype.{new_func_name} = Element.prototype.scrollIntoViewIfNeeded;")

        try:
            # 访问目标 URL
            page.get(url)
            
            # 等待页面加载完成，添加重试机制
            max_retries = 3
            retry_count = 0
            page_loaded = False
            
            while retry_count < max_retries and not page_loaded:
                try:
                    # 等待页面加载
                    time.sleep(2)  # 给页面一些加载时间
                    
                    # 尝试访问页面 URL 来验证浏览器是否正常
                    current_url = page.url
                    
                    # 等待页面的 document.readyState 为 complete
                    for _ in range(10):  # 最多等待 10 秒
                        try:
                            ready_state = page.run_js("return document.readyState")
                            if ready_state == "complete":
                                page_loaded = True
                                break
                        except:
                            pass
                        time.sleep(1)
                    
                    if page_loaded:
                        break
                        
                except Exception as e:
                    print(f"页面加载检查失败 (尝试 {retry_count + 1}/{max_retries}): {str(e)}")
                    retry_count += 1
                    if retry_count < max_retries:
                        time.sleep(2)  # 重试前等待
            
            if not page_loaded:
                page.quit()
                return {"success": False, "code": 200, "message": "页面加载超时，请检查网络连接或目标URL是否可访问"}

            # 设置 localStorage，添加重试机制
            try:
                info = {
                    "account": account, 
                    "type": option_type,
                    "login_id": login_id,
                    "auto_start": 1,
                }
                
                # 尝试设置 localStorage，最多重试 3 次
                for attempt in range(3):
                    try:
                        page.run_js(f"window.localStorage.setItem('mz_plugins_account_info', JSON.stringify({info}));")
                        break
                    except Exception as js_error:
                        if attempt < 2:
                            print(f"设置 localStorage 失败 (尝试 {attempt + 1}/3): {str(js_error)}")
                            time.sleep(1)
                        else:
                            print(f"设置 localStorage 最终失败: {str(js_error)}")
                            # 不因为 localStorage 设置失败而中断，继续创建浏览器实例
            except Exception as e:
                print(f"localStorage 设置出错但继续: {str(e)}")

            # 最终验证浏览器实例是否正常
            try:
                _ = page.url
                driver_map[driver_name] = {
                    'driver': page,
                    'data': post_data,
                    'last_time': datetime.now(),
                    'base_width': base_width,
                    'height': height,
                    'port': port,
                }
                return {"success": True, "code": 200, "message": "创建成功"}
            except:
                page.quit()
                return {"success": False, "code": 200, "message": "浏览器实例验证失败"}
                
        except Exception as e:
            page.quit()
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

def handle_slider_drissionpage(page, base_width):
    """
    使用 DrissionPage 处理滑块验证码
    
    参数:
    page -- DrissionPage ChromiumPage 实例
    base_width -- 窗口基础宽度，用于计算贝塞尔曲线点数
    """
    
    try:
        # 等待并切换到外层 iframe (J_loginIframe)
        try:
            # 第一步：切换到 J_loginIframe
            outer_iframe = page.get_frame('#J_loginIframe', timeout=10)
          
            if outer_iframe:
                print("已切换到外层 iframe (J_loginIframe)")
                
                # 第二步：在 J_loginIframe 内部切换到 baxia-dialog-content
                inner_iframe = outer_iframe.get_frame('#baxia-dialog-content', timeout=10)
                
                if inner_iframe:
                    print("已切换到内层 iframe (baxia-dialog-content)")
                    target_frame = inner_iframe
                else:
                    print("未找到内层 iframe，使用外层 iframe")
                    target_frame = outer_iframe
            else:
                print("未找到外层 iframe")
                target_frame = page
                
        except Exception as iframe_error:
            print(f"切换 iframe 失败: {iframe_error}")
            target_frame = page
        
        # 等待滑块容器出现
        print("page:", page)
        container = target_frame.ele('#nocaptcha', timeout=10)
        
        if not container:
            print("未找到滑块容器")
            return False
        print("找到滑块容器")
        
        # 等待并获取可拖动的滑块按钮元素
        slider_element = target_frame.ele('#nc_1_n1z', timeout=10)
        
        if not slider_element:
            print("未找到滑块按钮")
            return False
        print("找到滑块按钮")
        
        # 起始点的随机偏移
        x1, y1 = random.randint(0, 40), random.randint(0, 30)
        
        # 获取轨道宽度
        track_element = target_frame.ele('#nc_1_n1t')
        
        if not track_element:
            print("未找到轨道元素")
            return False
            
        # 获取轨道宽度（兼容不同版本的 DrissionPage）
        try:
            trough_width = int(track_element.rect.size[0])
        except:
            # 如果 rect 不可用，使用 JavaScript 获取
            trough_width = int(target_frame.run_js(f"return document.querySelector('#nc_1_n1t').offsetWidth"))
        
        # 获取滑块按钮尺寸（兼容不同版本的 DrissionPage）
        try:
            slider_rect = slider_element.rect
            slider_width = int(slider_rect.size[0])
            slider_height = int(slider_rect.size[1])
        except:
            # 如果 rect 不可用，使用 JavaScript 获取
            slider_width = int(target_frame.run_js(f"return document.querySelector('#nc_1_n1z').offsetWidth"))
            slider_height = int(target_frame.run_js(f"return document.querySelector('#nc_1_n1z').offsetHeight"))
        
        # 计算目标点
        slider_x = int(trough_width - slider_width)
        x2 = random.randint(slider_x, slider_x + 10) + x1
        y2 = random.randint(-10, 10) + y1
        
        print(f"开始生成贝塞尔曲线轨迹-------------------------")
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
        
        print(f"开始拖动滑块，轨迹点数: {len(differences)}")
        
        # 使用 DrissionPage Actions 原生方式
        ac = page.actions
        
        # 1. 先随机移动到滑块附近区域（模拟用户鼠标移动）
        near_x = random.randint(1, slider_width + 50)
        near_y = random.randint(0, slider_height + 50)
        move_duration = random.uniform(0.2, 0.5)
        ac.move(near_x, near_y, duration=move_duration)
        sleep_time = random.uniform(0.1, 0.3)
        time.sleep(sleep_time)
      
        
        # 2. 在滑块按钮范围内随机选择起始点
        offset_x = random.randint(int(slider_width * 0.2), int(slider_width * 0.8))
        offset_y = random.randint(int(slider_height * 0.2), int(slider_height * 0.8))
        
        # 3. 缓慢移动到滑块上的随机位置（模拟用户瞄准）
        move_duration2 = random.uniform(0.1, 0.3)
        ac.move_to(slider_element, offset_x=offset_x, offset_y=offset_y, duration=move_duration2)
        sleep_time2 = random.uniform(0.1, 0.5)
        time.sleep(sleep_time2)
        
        # 4. 移动到起始点并按住滑块
        ac.move_to(slider_element, offset_x=x1, offset_y=y1).hold()
        
        # 5. 按照贝塞尔曲线轨迹移动
        drag_start = time.time()
        for idx, (dx, dy) in enumerate(differences):
            ac.move(dx, dy, duration=0)
            time.sleep(random.uniform(0, 0.01))
            
            # 每隔一段打印进度
            if idx % 50 == 0:
                print(f"拖动进度: {idx}/{len(differences)}")
        
        # 6. 释放鼠标
        ac.release()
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
    page = driver_data['driver']
    
    if not is_browser_alive(page):
        del driver_map[driver_name]
        return jsonify({"success": False, "message": "浏览器已关闭"})
    
    try:
        # 处理滑块
        success = handle_slider_drissionpage(page, driver_data['base_width'])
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
