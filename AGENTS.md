# AGENTS.md - 代码库指南

## 项目概述

这是一个 Python 自动化项目，提供浏览器自动化服务：
- **GUI 应用**：基于 ttkbootstrap 的桌面应用程序（main.py）
- **后端服务**：基于 Flask 的 REST API 服务器（server.py）
- **核心功能**：使用 DrissionPage 进行浏览器自动化操作

## 构建和运行

### 启动应用
```bash
python main.py
```

### 构建可执行文件（macOS）
```bash
bash build_mac.sh
```

### 构建可执行文件（Windows）
```bash
bash build_win.sh
```

### 安装依赖
```bash
pip install -r requirements.txt
```

### 启动服务
服务由 GUI 应用程序自动启动，默认端口：`9911`
本地服务地址：`http://127.0.0.1:9911`

## 测试

**注意**：当前项目没有配置测试框架。如需添加测试，建议使用 pytest：
```bash
# 安装 pytest
pip install pytest pytest-cov

# 运行所有测试
pytest

# 运行单个测试文件
pytest tests/test_server.py

# 运行单个测试函数
pytest tests/test_server.py::test_function_name
```

## 代码风格指南

### 导入顺序
```python
# 1. 标准库
import os
import sys
from threading import Thread

# 2. 第三方库
from flask import Flask, jsonify
from DrissionPage import ChromiumPage

# 3. 本地模块
from server import ServerThread
from utils.logger import logger
```

### 命名约定
- **变量/函数**：`snake_case`（如 `driver_map`, `create_driver`）
- **类**：`PascalCase`（如 `ServerThread`, `Application`）
- **常量**：`UPPER_SNAKE_CASE`（如 `CHECK_STATUS_URL`, `OPTION_TYPES`）
- **私有成员**：前导下划线（如 `_validate_settings`）

### 代码格式化
- **缩进**：4 个空格
- **行宽**：建议不超过 120 字符
- **空行**：函数间空 2 行，方法间空 1 行

### 类型提示
当前项目未使用类型提示，但建议在新代码中添加：
```python
def create_driver(post_data: dict) -> dict:
    """创建新的浏览器实例"""
    account = post_data.get('account')
    ...
```

### 错误处理
```python
try:
    # 尝试执行的代码
    result = some_operation()
    return {"success": True, "message": "成功", "data": result}
except Exception as e:
    logger.error(f"操作失败: {str(e)}")
    return {"success": False, "message": str(e)}
```

### 日志记录
```python
from utils.logger import logger

logger.info("信息级别日志")
logger.warning("警告级别日志")
logger.error("错误级别日志")
logger.exception("异常级别日志")  # 包含堆栈跟踪
```

### 注释规范
- **文件头**：描述文件用途
- **类注释**：说明类的职责
- **函数注释**：使用中文描述函数功能、参数和返回值
- **复杂逻辑**：添加行内注释解释关键步骤

```python
def handle_slider_drissionpage(page, base_width):
    """
    使用 DrissionPage 处理滑块验证码

    参数:
    page -- DrissionPage ChromiumPage 实例
    base_width -- 窗口基础宽度，用于计算贝塞尔曲线点数

    返回:
    bool -- 操作是否成功
    """
```

### 常量定义
将配置和魔法数字提取为常量：
```python
CHECK_STATUS_URL = "https://asst.jhjk.com.cn/api/plugin/shift/getChannelAutoCommute"
CHECK_INTERVAL = 300  # 5分钟检查间隔

ChannelIdToType = {
    "48": 1,
    "76": 1,
    "50": 3,
}
```

### 线程安全
当涉及多线程时，使用锁保护共享资源：
```python
import threading

_port_counter = 9999
_port_lock = threading.Lock()

def get_available_port():
    """获取一个可用的端口号"""
    global _port_counter
    with _port_lock:
        port = _port_counter
        _port_counter += 1
        return port
```

### API 路由约定
```python
@app.route('/endpoint_name', methods=['POST'])
def handle_endpoint_name():
    """端点描述"""
    try:
        data = request.get_json()
        # 处理逻辑
        return jsonify({"success": True, "message": "成功"})
    except Exception as e:
        return jsonify({"success": False, "message": str(e)})
```

## 项目结构

```
auto-click/
├── main.py              # GUI 应用程序
├── server.py            # Flask 后端服务器
├── requirements.txt     # Python 依赖
├── config.json          # 配置文件（运行时生成）
├── build_mac.sh         # macOS 构建脚本
├── build_win.sh         # Windows 构建脚本
├── plugin_service.spec  # PyInstaller 规范
├── utils/
│   └── logger.py        # 日志工具
├── logs/                # 日志目录（运行时生成）
└── .venv/               # 虚拟环境（忽略）
```

## 核心依赖
- **flask** 3.0.1 - Web 框架
- **DrissionPage** >=4.0.0 - 浏览器自动化
- **Flask-Cors** 4.0.0 - 跨域支持
- **gevent** 23.9.1 - 异步 WSGI 服务器
- **ttkbootstrap** ~=1.12.2 - GUI 框架
- **numpy** - 数值计算

## 重要注意事项

1. **中文注释**：所有注释使用中文
2. **本地服务**：服务始终运行在 `127.0.0.1:9911`
3. **日志位置**：日志文件存储在 `logs/app.log`
4. **浏览器驱动**：使用 `driver_map` 字典存储浏览器实例
5. **资源清理**：关闭程序时务必调用 `server.shutdown()` 清理资源

## 添加新功能时的检查清单

- [ ] 使用正确的导入顺序
- [ ] 遵循命名约定
- [ ] 添加适当的错误处理
- [ ] 使用 logger 记录关键操作
- [ ] 添加中文注释
- [ ] 测试多线程安全性（如适用）
- [ ] 更新 requirements.txt（如添加新依赖）
