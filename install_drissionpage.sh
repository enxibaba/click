#!/bin/bash

# DrissionPage 安装脚本
# 用于快速安装和验证 DrissionPage 环境

echo "=================================="
echo "DrissionPage 安装脚本"
echo "=================================="
echo ""

# 检查 Python 版本
echo "1. 检查 Python 版本..."
python_version=$(python3 --version 2>&1 | awk '{print $2}')
echo "   Python 版本: $python_version"

# 检查是否在虚拟环境中
if [[ "$VIRTUAL_ENV" != "" ]]; then
    echo "   ✓ 已在虚拟环境中: $VIRTUAL_ENV"
else
    echo "   ⚠ 未在虚拟环境中"
    echo "   建议先激活虚拟环境:"
    echo "   source .venv/bin/activate"
    echo ""
    read -p "是否继续安装? (y/n) " -n 1 -r
    echo ""
    if [[ ! $REPLY =~ ^[Yy]$ ]]; then
        echo "安装已取消"
        exit 1
    fi
fi

echo ""
echo "2. 卸载旧的 Selenium..."
pip uninstall selenium -y 2>/dev/null
echo "   ✓ 完成"

echo ""
echo "3. 安装 DrissionPage 和依赖..."
pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
if [ $? -eq 0 ]; then
    echo "   ✓ 安装成功"
else
    echo "   ✗ 安装失败"
    exit 1
fi

echo ""
echo "4. 验证安装..."
python3 -c "from DrissionPage import ChromiumPage; print('✓ DrissionPage 导入成功')" 2>/dev/null
if [ $? -eq 0 ]; then
    echo "   ✓ DrissionPage 可用"
else
    echo "   ✗ DrissionPage 不可用"
    exit 1
fi

echo ""
echo "=================================="
echo "安装完成！"
echo "=================================="
echo ""
echo "下一步:"
echo "1. 运行测试: python test_drissionpage.py"
echo "2. 启动项目: python main.py"
echo "3. 查看文档: cat README_DRISSIONPAGE.md"
echo ""

