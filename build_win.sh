#!/bin/bash
# 在 Windows 上执行：bash build_win.sh
source venv/Scripts/activate # 激活虚拟环境（bash 语法，兼容 Git Bash）
pyinstaller plugin_service.spec

