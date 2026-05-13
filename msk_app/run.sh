#!/bin/bash
# MSK 提单管理系统 - 启动脚本

set -e

echo "==================================="
echo "MSK 提单管理系统 - 启动中..."
echo "==================================="

# 检查 Python
if ! command -v python3 &> /dev/null; then
    echo "错误: 需要 Python 3"
    exit 1
fi

# 检查虚拟环墋
if [ ! -d "venv" ]; then
    echo "创建虚拟环墋..."
    python3 -m venv venv
fi

# 激活虚拟环墋
echo "激活虚拟环墋..."
source venv/bin/activate

# 安装依赖
echo "安装 Python 依赖..."
pip install -r requirements.txt -q

# 初始化 Reflex 前端（如果需要）
if [ ! -d ".web/node_modules" ]; then
    echo "初始化 Reflex 前端..."
    reflex init
fi

echo ""
echo "启动应用..."
echo "访问地址: http://localhost:3000"
echo "默认登录: admin / admin123"
echo ""

reflex run
