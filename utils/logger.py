import logging
import sys

# PyInstaller 打包后 sys.frozen 为 True
IS_FROZEN = getattr(sys, 'frozen', False)

logger = logging.getLogger('app')

if IS_FROZEN:
    # 打包后禁用所有日志输出
    logger.setLevel(logging.CRITICAL + 1)
else:
    # 开发环境只输出到控制台
    logger.setLevel(logging.INFO)
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(logging.INFO)
    console_formatter = logging.Formatter('%(asctime)s | %(levelname)-8s | %(name)s:%(funcName)s:%(lineno)d - %(message)s')
    console_handler.setFormatter(console_formatter)
    logger.addHandler(console_handler)