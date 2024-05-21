#!/bin/bash

pyinstaller --console --name=plugins_service_app --hidden-import=flask --hidden-import=selenium --hidden-import=gevent --hidden-import=psutil  --hidden-import=Flask-Cors --onefile --windowed main.py