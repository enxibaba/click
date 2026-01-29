# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## 项目概述

浏览器自动化服务应用，包含 GUI 客户端和 Flask 后端服务，使用 DrissionPage 进行浏览器控制。

## 常用命令

```bash
# 启动应用
python main.py

# 安装依赖
pip install -r requirements.txt

# 构建可执行文件
bash build_mac.sh   # macOS
bash build_win.sh   # Windows
```

## 架构

### 核心组件

- **main.py** - ttkbootstrap GUI 应用，管理服务启动、浏览器实例创建、自动上下线调度
- **server.py** - Flask REST API 服务器（端口 9911），处理浏览器操作请求
- **utils/logger.py** - 日志模块，输出到控制台和 `logs/app.log`

### 数据流

```
GUI (main.py) → HTTP 请求 → Flask API (server.py) → DrissionPage → Chrome 浏览器
```

### 关键全局状态

- `driver_map` (server.py) - 存储所有浏览器实例，键格式：`{account}_{type}`
- `OPTION_TYPES` (main.py) - 从 config.json 加载的渠道配置

### API 端点

| 端点 | 功能 |
|------|------|
| `/create_driver` | 创建浏览器实例 |
| `/close_driver` | 关闭指定实例 |
| `/simulate_slider` | 处理滑块验证码 |
| `/execute_script` | 在指定标签页执行 JS |
| `/get_drivers` | 获取活跃实例列表 |

### 配置文件

- **config.json** - 渠道配置（type、url、账号列表、扩展路径）
- **ext_path.json** / **cookie_path.json** - 用户目录设置（从 pickle 迁移）

## 代码规范

- 所有注释使用中文
- 导入顺序：标准库 → 第三方库 → 本地模块
- 命名：变量/函数 `snake_case`，类 `PascalCase`，常量 `UPPER_SNAKE_CASE`
- 使用 `from utils.logger import logger` 记录日志
- API 返回格式：`{"success": bool, "message": str, ...}`
