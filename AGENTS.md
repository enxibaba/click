# AGENTS.md

## 项目概述

Python 浏览器自动化项目，提供桌面 GUI + Flask 后端服务，使用 DrissionPage 控制浏览器。

## 开发命令

```bash
# 启动应用（GUI 自动启动后端服务）
python main.py

# 运行测试
pytest

# 安装依赖
pip install -r requirements.txt
```

## 构建

```bash
# macOS
bash build_mac.sh

# Windows（注意：脚本需在 PowerShell 中运行）
bash build_win.sh
```

构建使用 PyInstaller，产物为 `plugin_service.exe` 或 `plugin_service.app`。

## 测试

测试位于 `tests/` 目录，使用 pytest。目前仅覆盖 `utils/config.py`。

```bash
pytest                  # 运行所有测试
pytest tests/test_config.py  # 单个文件
```

## 架构要点

- **入口**：`main.py` (GUI) 和 `server.py` (Flask)
- **服务端口**：GUI 自动启动 Flask 服务，固定端口 `127.0.0.1:9911`
- **浏览器管理**：`server.py` 使用全局 `driver_map` 字典存储实例（非 utils/driver_manager.py）
- **配置存储**：运行时配置存于 `config.json`，参考 `config.example.json` 结构
- **日志**：开发环境输出到控制台，打包后禁用日志，使用 `from utils.logger import logger`

## 重要约定

- **中文注释**：所有代码注释必须使用中文
- **配置迁移**：已从 pickle 迁移到 JSON（`ext_path.json`、`cookie_path.json`），代码中保留向后兼容
- **线程安全**：端口分配使用 `_port_lock` 保护（server.py:33）

## utils 模块说明

- `utils/logger.py` - 项目使用
- `utils/config.py`, `utils/driver_manager.py` - 存在但未集成到 main/server，仅为测试覆盖

## 配置示例

配置文件结构见 `config.example.json`，包含 `options` 数组定义浏览器启动参数。
