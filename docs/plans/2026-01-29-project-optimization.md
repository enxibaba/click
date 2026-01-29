# 项目优化实施计划

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** 系统性优化浏览器自动化项目的代码质量、安全性和可维护性

**Architecture:** 采用渐进式重构策���，按优先级分阶段实施。首先解决高风险的安全问题，然后改进代码结构，最后添加测试和文档。

**Tech Stack:** Python 3.x, Flask, DrissionPage, ttkbootstrap, pytest

---

## 阶段一：安全问题修复（高优先级）

### Task 1: 移除配置文件中的敏感信息

**Files:**
- Modify: `config.json`
- Create: `config.example.json`
- Modify: `.gitignore`

**Step 1: 创建配置示例文件**

创建 `config.example.json`，包含结构但不包含真实数据：

```json
{
    "options": [
        {
            "type": "channel_name",
            "url": "https://example.com/login",
            "accounts": [
                {
                    "account": "example_account",
                    "loginId": "example_login_id",
                    "personName": "example_name"
                }
            ],
            "extension_paths": []
        }
    ]
}
```

**Step 2: 更新 .gitignore**

添加以下内容到 `.gitignore`：

```
config.json
*.pickle
ext_path.json
cookie_path.json
```

**Step 3: 验证 .gitignore 生效**

Run: `git status`
Expected: config.json 不再被跟踪（如果之前已提交，需要 `git rm --cached config.json`）

**Step 4: Commit**

```bash
git add config.example.json .gitignore
git commit -m "$(cat <<'EOF'
security: 移除敏感信息，添加配置示例文件

- 创建 config.example.json 作为配置模板
- 更新 .gitignore 排除敏感配置文件
EOF
)"
```

---

### Task 2: 修复空的 except 块

**Files:**
- Modify: `server.py:200-208`

**Step 1: 阅读当前代码**

查看 `server.py` 第 200-208 行的异常处理逻辑。

**Step 2: 修改异常处理**

将：
```python
except Exception as e:
    try:
        page.quit()
    except:
        pass
    return {"success": False, "code": 200, "message": f"浏览器启动失败: {str(e)}"}
```

改为：
```python
except Exception as e:
    logger.error(f"浏览器启动失败: {str(e)}")
    try:
        page.quit()
    except Exception as quit_error:
        logger.warning(f"关闭浏览器时出错: {quit_error}")
    return {"success": False, "code": 200, "message": f"浏览器启动失败: {str(e)}"}
```

**Step 3: 验证修改**

Run: `python -m py_compile server.py`
Expected: 无输出（语法正确）

**Step 4: Commit**

```bash
git add server.py
git commit -m "$(cat <<'EOF'
fix: 修复空的 except 块，添加异常日志记录

- 记录浏览器启动失败的详细错误
- 记录关闭浏览器时的警告信息
EOF
)"
```

---

### Task 3: 添加输入验证

**Files:**
- Modify: `server.py:468, 506, 522-523`

**Step 1: 修复 get_driver_by_name 端点**

在 `server.py` 第 468 行附近，添加输入验证：

```python
@app.route('/get_driver_by_name', methods=['POST'])
def get_driver_by_name():
    data = request.get_json()
    if not data:
        return {"success": False, "message": "请求体不能为空"}

    name = data.get('name')
    if not name or not isinstance(name, str):
        return {"success": False, "message": "name 参数无效"}

    # 原有逻辑...
```

**Step 2: 修复 execute_script 端点**

在 `server.py` 第 506 行附近，添加输入验证：

```python
@app.route('/execute_script', methods=['POST'])
def execute_script():
    data = request.get_json()
    if not data:
        return {"success": False, "message": "请求体不能为空"}

    account = data.get('account')
    driver_type = data.get('type')
    script = data.get('script')

    if not account or not isinstance(account, str):
        return {"success": False, "message": "account 参数无效"}
    if not driver_type or not isinstance(driver_type, str):
        return {"success": False, "message": "type 参数无效"}
    if not script or not isinstance(script, str):
        return {"success": False, "message": "script 参数无效"}

    # 脚本安全检查：禁止危险操作
    dangerous_patterns = ['eval(', 'Function(', 'document.cookie', 'localStorage.clear']
    for pattern in dangerous_patterns:
        if pattern in script:
            return {"success": False, "message": f"脚本包含不允许的操作: {pattern}"}

    # 原有逻辑...
```

**Step 3: 验证修改**

Run: `python -m py_compile server.py`
Expected: 无输出（语法正确）

**Step 4: Commit**

```bash
git add server.py
git commit -m "$(cat <<'EOF'
security: 添加 API 输入验证

- 验证请求体是否为空
- 验证必需参数的类型和存在性
- 添加脚本执行的安全检查
EOF
)"
```

---

### Task 4: 修复日志中的敏感信息泄露

**Files:**
- Modify: `server.py:180`
- Modify: `main.py:325`

**Step 1: 修复 server.py 中的敏感信息日志**

在 `server.py` 第 180 行附近，移除或脱敏日志：

```python
# 移除敏感信息的日志记录
# 原来: logger.info(f"设置 localStorage: {info}")
# 改为: logger.info("已设置 localStorage 账号信息")
```

**Step 2: 修复 main.py 中的敏感信息日志**

在 `main.py` 第 325 行附近，脱敏日志：

```python
# 原来: logger.info(f"启动浏览器请求数据: {post_data}")
# 改为:
safe_log_data = {
    "type": post_data.get("type"),
    "account": post_data.get("account"),
    "url": post_data.get("url"),
    # 不记录 cookie_path 和 extension_paths
}
logger.info(f"启动浏览器请求数据: {safe_log_data}")
```

**Step 3: 验证修改**

Run: `python -m py_compile server.py main.py`
Expected: 无输出（语法正确）

**Step 4: Commit**

```bash
git add server.py main.py
git commit -m "$(cat <<'EOF'
security: 移除日志中的敏感信息

- 脱敏 localStorage 设置日志
- 脱敏浏览器启动请求日志
EOF
)"
```

---

## 阶段二：代码质量改进（中优先级）

### Task 5: 统一日志记录

**Files:**
- Modify: `server.py:85-86, 96, 106`

**Step 1: 替换 print 为 logger**

将所有 `print()` 调用替换为 `logger`：

```python
# 第 85-86 行
# 原来: print(f"点击失败: {str(e)}")
# 改为: logger.error(f"点击失败: {str(e)}")

# 第 96 行
# 原来: print(f"...")
# 改为: logger.info(f"...")

# 第 106 行
# 原来: print(f"...")
# 改为: logger.info(f"...")
```

**Step 2: 验证修改**

Run: `grep -n "print(" server.py`
Expected: 无输出（所有 print 已替换）

**Step 3: Commit**

```bash
git add server.py
git commit -m "$(cat <<'EOF'
refactor: 统一使用 logger 替代 print

- 将所有 print() 调用替换为 logger
- 保持日志级别一致性
EOF
)"
```

---

### Task 6: 提取硬编码值到常量

**Files:**
- Modify: `server.py:20, 140-142, 160, 164`
- Modify: `main.py:17, 277`

**Step 1: 在 server.py 顶部添加常量定义**

```python
# 配置常量
PORT_START = 9999
PORT_MAX = 65535
BROWSER_WIDTH_RANGE = (1200, 1400)
COMMON_ASPECT_RATIOS = [16 / 9, 16 / 10, 4 / 3]
PAGE_LOAD_RETRY = 3
PAGE_LOAD_INTERVAL = 2
PAGE_LOAD_TIMEOUT = 30
DOC_LOADED_TIMEOUT = 15
API_BASE_URL = "http://127.0.0.1:9911"
```

**Step 2: 在 main.py 顶部添加常量定义**

```python
# 配置常量
CHECK_INTERVAL = 300  # 已存在，保持不变
API_BASE_URL = "http://127.0.0.1:9911"
```

**Step 3: 替换硬编码值**

使用定义的常量替换所有硬编码值。

**Step 4: 验证修改**

Run: `python -m py_compile server.py main.py`
Expected: 无输出（语法正确）

**Step 5: Commit**

```bash
git add server.py main.py
git commit -m "$(cat <<'EOF'
refactor: 提取硬编码值到常量

- 定义端口、超时、尺寸等配置常量
- 提高代码可维护性和可配置性
EOF
)"
```

---

### Task 7: 利用 FIND_TYPES 字典消除重复代码

**Files:**
- Modify: `server.py:56-86`

**Step 1: 重构 click_element 函数**

```python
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

        # 使用 FIND_TYPES 字典构造选择器
        selector_prefix = FIND_TYPES.get(find_type, "")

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
```

**Step 2: 验证修改**

Run: `python -m py_compile server.py`
Expected: 无输出（语法正确）

**Step 3: Commit**

```bash
git add server.py
git commit -m "$(cat <<'EOF'
refactor: 重构 click_element 函数

- 添加类型注解和文档字符串
- 使用 logger 替代 print
- 添加查找类型验证
EOF
)"
```

---

### Task 8: 拆分过长函数 - handle_slider_drissionpage

**Files:**
- Modify: `server.py:272-459`

**Step 1: 提取 iframe 切换逻辑**

```python
def _switch_to_slider_iframe(page) -> bool:
    """切换到滑块验证码的 iframe"""
    try:
        iframe = page.ele('#tcaptcha_iframe_dy')
        if not iframe:
            iframe = page.ele('#tcaptcha_iframe')
        if iframe:
            page.switch_to.frame(iframe)
            return True
        logger.error("未找到验证码 iframe")
        return False
    except Exception as e:
        logger.error(f"切换 iframe 失败: {e}")
        return False
```

**Step 2: 提取滑块元素获取逻辑**

```python
def _get_slider_elements(page) -> tuple:
    """获取滑块相关元素"""
    try:
        slider_bg = page.ele('#slideBg')
        slider_block = page.ele('#slideBlock')
        drag_btn = page.ele('#tcaptcha_drag_button')
        return slider_bg, slider_block, drag_btn
    except Exception as e:
        logger.error(f"获取滑块元素失败: {e}")
        return None, None, None
```

**Step 3: 提取滑动轨迹生成逻辑**

```python
def _generate_slide_track(distance: int) -> list:
    """生成人类化的滑动轨迹"""
    # 使用贝塞尔曲线生成轨迹
    points = get_points_jian(distance)
    return points
```

**Step 4: 重构主函数**

```python
def handle_slider_drissionpage(page) -> dict:
    """
    处理滑块验证码

    Args:
        page: DrissionPage 页面对象

    Returns:
        dict: 处理结果
    """
    # 切换到 iframe
    if not _switch_to_slider_iframe(page):
        return {"success": False, "message": "切换 iframe 失败"}

    # 获取滑块元素
    slider_bg, slider_block, drag_btn = _get_slider_elements(page)
    if not all([slider_bg, slider_block, drag_btn]):
        return {"success": False, "message": "获取滑块元素失败"}

    # 计算滑动距离
    # ... 原有计算逻辑

    # 生成滑动轨迹
    track = _generate_slide_track(distance)

    # 执行滑动
    # ... 原有滑动逻辑

    return {"success": True, "message": "滑块验证完成"}
```

**Step 5: 验证修改**

Run: `python -m py_compile server.py`
Expected: 无输出（语法正确）

**Step 6: Commit**

```bash
git add server.py
git commit -m "$(cat <<'EOF'
refactor: 拆分 handle_slider_drissionpage 函数

- 提取 iframe 切换逻辑到 _switch_to_slider_iframe
- 提取元素获取逻辑到 _get_slider_elements
- 提取轨迹生成逻辑到 _generate_slide_track
- 提高代码可读性和可测试性
EOF
)"
```

---

### Task 9: 修复命名不一致

**Files:**
- Modify: `server.py:245`
- Modify: `main.py:19-25`

**Step 1: 重命名 get_points_jian 函数**

```python
# 原来: def get_points_jian(distance):
# 改为: def generate_bezier_track(distance: int) -> list:
```

**Step 2: 修复常量命名**

```python
# main.py 第 19-25 行
# 原来:
# ChannelIdToType = {}
# TypeToPath = {}

# 改为:
# CHANNEL_ID_TO_TYPE = {}
# TYPE_TO_PATH = {}
```

**Step 3: 更新所有引用**

搜索并更新所有对这些名称的引用。

**Step 4: 验证修改**

Run: `python -m py_compile server.py main.py`
Expected: 无输出（语法正确）

**Step 5: Commit**

```bash
git add server.py main.py
git commit -m "$(cat <<'EOF'
refactor: 修复命名不一致

- 重命名 get_points_jian 为 generate_bezier_track
- 修复常量命名为 UPPER_SNAKE_CASE
EOF
)"
```

---

## 阶段三：架构改进（中优先级）

### Task 10: 创建统一的配置管理类

**Files:**
- Create: `utils/config.py`
- Modify: `main.py`
- Modify: `server.py`

**Step 1: 创建配置管理类**

```python
# utils/config.py
import json
import os
from typing import Any, Dict, Optional
from utils.logger import logger

class Config:
    """统一的配置管理类"""

    _instance = None
    _config: Dict[str, Any] = {}

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def load(self, config_path: str = "config.json") -> bool:
        """加载配置文件"""
        try:
            if os.path.exists(config_path):
                with open(config_path, 'r', encoding='utf-8') as f:
                    self._config = json.load(f)
                logger.info(f"配置文件加载成功: {config_path}")
                return True
            else:
                logger.warning(f"配置文件不存在: {config_path}")
                return False
        except Exception as e:
            logger.error(f"加载配置文件失败: {e}")
            return False

    def get(self, key: str, default: Any = None) -> Any:
        """获取配置值"""
        return self._config.get(key, default)

    def set(self, key: str, value: Any) -> None:
        """设置配置值"""
        self._config[key] = value

    def save(self, config_path: str = "config.json") -> bool:
        """保存配置文件"""
        try:
            with open(config_path, 'w', encoding='utf-8') as f:
                json.dump(self._config, f, ensure_ascii=False, indent=4)
            logger.info(f"配置文件保存成功: {config_path}")
            return True
        except Exception as e:
            logger.error(f"保存配置文件失败: {e}")
            return False

# 全局配置实例
config = Config()
```

**Step 2: 验证模块**

Run: `python -c "from utils.config import config; print('OK')"`
Expected: OK

**Step 3: Commit**

```bash
git add utils/config.py
git commit -m "$(cat <<'EOF'
feat: 添加统一的配置管理类

- 实现单例模式的 Config 类
- 支持加载、获取、设置、保存配置
- 添加类型注解和错误处理
EOF
)"
```

---

### Task 11: 创建浏览器实例管理类

**Files:**
- Create: `utils/driver_manager.py`
- Modify: `server.py`

**Step 1: 创建浏览器管理类**

```python
# utils/driver_manager.py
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
        """添加浏览器实例"""
        with self._driver_lock:
            self._drivers[key] = driver
            logger.info(f"添加浏览器实例: {key}")

    def get(self, key: str) -> Optional[Any]:
        """获取浏览器实例"""
        with self._driver_lock:
            return self._drivers.get(key)

    def remove(self, key: str) -> bool:
        """移除浏览器实例"""
        with self._driver_lock:
            if key in self._drivers:
                del self._drivers[key]
                logger.info(f"移除浏览器实例: {key}")
                return True
            return False

    def get_all(self) -> Dict[str, Any]:
        """获取所有浏览器实例"""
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

# 全局实例
driver_manager = DriverManager()
```

**Step 2: 验证模块**

Run: `python -c "from utils.driver_manager import driver_manager; print('OK')"`
Expected: OK

**Step 3: Commit**

```bash
git add utils/driver_manager.py
git commit -m "$(cat <<'EOF'
feat: 添加浏览器实例管理类

- 实现线程安全的单例模式
- 提供添加、获取、移除、关闭实例的方法
- 统一管理浏览器生命周期
EOF
)"
```

---

## 阶段四：测试和文档（低优先级）

### Task 12: 添加基础测试框架

**Files:**
- Create: `tests/__init__.py`
- Create: `tests/test_config.py`
- Create: `pytest.ini`

**Step 1: 创建测试目录和配置**

```python
# tests/__init__.py
# 测试包初始化文件
```

```ini
# pytest.ini
[pytest]
testpaths = tests
python_files = test_*.py
python_classes = Test*
python_functions = test_*
addopts = -v --tb=short
```

**Step 2: 创建配置模块测试**

```python
# tests/test_config.py
import pytest
import os
import json
import tempfile
from utils.config import Config

class TestConfig:
    """配置管理类测试"""

    def test_singleton(self):
        """测试单例模式"""
        config1 = Config()
        config2 = Config()
        assert config1 is config2

    def test_load_valid_config(self):
        """测试加载有效配置"""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
            json.dump({"key": "value"}, f)
            temp_path = f.name

        try:
            config = Config()
            config._config = {}  # 重置
            result = config.load(temp_path)
            assert result is True
            assert config.get("key") == "value"
        finally:
            os.unlink(temp_path)

    def test_get_default(self):
        """测试获取默认值"""
        config = Config()
        config._config = {}
        result = config.get("nonexistent", "default")
        assert result == "default"
```

**Step 3: 运行测试**

Run: `pytest tests/test_config.py -v`
Expected: 所有测试通过

**Step 4: Commit**

```bash
git add tests/ pytest.ini
git commit -m "$(cat <<'EOF'
test: 添加基础测试框架

- 创建 pytest 配置
- 添加配置管理类的单元测试
EOF
)"
```

---

### Task 13: 添加类型注解

**Files:**
- Modify: `server.py` (主要函数)
- Modify: `main.py` (主要函数)

**Step 1: 为 server.py 添加类型注解**

```python
from typing import Dict, Any, Optional, List, Tuple

def get_available_port() -> int:
    ...

def is_browser_alive(page: Any) -> bool:
    ...

def click_element(page: Any, find_type: str, find_value: str) -> bool:
    ...

def create_driver() -> Dict[str, Any]:
    ...
```

**Step 2: 为 main.py 添加类型注解**

```python
from typing import Dict, Any, Optional, List

def request_server(self, endpoint: str, data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    ...

def start_browser(self, account: str, option_type: str) -> bool:
    ...
```

**Step 3: 验证类型注解**

Run: `python -m py_compile server.py main.py`
Expected: 无输出（语法正确）

**Step 4: Commit**

```bash
git add server.py main.py
git commit -m "$(cat <<'EOF'
refactor: 添加类型注解

- 为主要函数添加参数和返回值类型注解
- 提高代码可读性和 IDE 支持
EOF
)"
```

---

## 问题总结

| 阶段 | 任务数 | 优先级 | 主要改进 |
|------|--------|--------|----------|
| 阶段一 | 4 | 高 | 安全问题修复 |
| 阶段二 | 5 | 中 | 代码质量改进 |
| 阶段三 | 2 | 中 | 架构改进 |
| 阶段四 | 2 | 低 | 测试和文档 |

**总计：13 个任务**

---

## 执行建议

1. **按阶段执行**：先完成阶段一的安全修复，再进行后续优化
2. **每个任务独立提交**：便于回滚和代码审查
3. **测试验证**：每个修改后运行语法检查和相关测试
4. **渐进式重构**：避免一次性大规模修改
