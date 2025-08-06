#!/bin/bash
 .\venv\Scripts\activate # 激活虚拟环境

pyinstaller -w -F -n plugin_service --icon=icon.ico main.py

