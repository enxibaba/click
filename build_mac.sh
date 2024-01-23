#!/bin/bash

pyinstaller --console --name=plugins_service_app --hidden-import=flask --hidden-import=selenium --hidden-import=gevent --onefile --windowed main.py