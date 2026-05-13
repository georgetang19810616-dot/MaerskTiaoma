# MSK 提单管理系统 - Reflex 全栈应用

## 功能模块

### 1. 用户登录管理
- 登录/注销
- 管理员可添加/删除/修改/赋权用户
- 角色权限：admin / user

### 2. 提单号管理
- 添加提单号、箱型、箱量
- Excel 导入/导出
- 查看处理状态

### 3. 亿通账号配置
- 配置亿通登录账号/密码
- 多账号管理，支持切换
- 自动重连功能

### 4. 亿通自动登录
- 登录后保持登录状态
- 发现退出自动重新登录
- 切换账号时才重新登录

### 5. Apply 队列
- 筛选需要 Apply 的提单号
- 可勾选/全选提单
- 确认运行（线程池并发执行）
- 成功的自动移除，保留未运行的

---

## 本地运行

### 环境要求
- Python 3.10+
- Node.js 18+ (前端编译需要)

### 安装依赖

```bash
# 1. 克隆项目
git clone <your-repo-url>
cd msk_app

# 2. 创建虚拟环境（推荐）
python -m venv venv
source venv/bin/activate  # Linux/Mac
# 或 venv\Scripts\activate  # Windows

# 3. 安装 Python 依赖
pip install reflex sqlmodel openpyxl bcrypt requests pycryptodome opencv-python numpy ddddocr

# 4. 初始化 Reflex 前端
reflex init

# 5. 运行
reflex run
```

打开浏览器访问 `http://localhost:3000`

### 默认登录
- 用户名：`admin`
- 密码：`admin123`

---

## 部署到服务器

### 方案一：Reflex Cloud（推荐）

```bash
# 安装 Reflex CLI
pip install reflex-hosting-cli

# 登录
reflex login

# 部署
reflex deploy
```

### 方案二：自己服务器

```bash
# 生产模式运行
reflex run --env prod

# 或使用 gunicorn + uvicorn
pip install gunicorn uvicorn
uvicorn msk_app.msk_app:app --host 0.0.0.0 --port 8000
```

### 方案三：Docker

```dockerfile
FROM python:3.12-slim

WORKDIR /app
COPY . .

RUN pip install -r requirements.txt
RUN reflex init

EXPOSE 3000 8000

CMD ["reflex", "run"]
```

---

## 项目结构

```
msk_app/
├── rx_config.py              # Reflex 配置
├── msk_app.db                  # SQLite 数据库
├── msk_app/
│   ├── __init__.py
│   ├── msk_app.py              # 主应用入口 + 路由
│   ├── models.py               # 数据库模型 (User, Booking, EtpConfig, ApplyLog)
│   ├── state.py                # 全局状态管理
│   ├── solver.py               # EPtrade 核心登录/API 逻辑
│   ├── components/
│   │   ├── __init__.py
│   │   └── layout.py            # 共享布局 (sidebar, page_layout)
│   └── pages/
│       ├── __init__.py
│       ├── login.py              # 登录页
│       ├── dashboard.py          # 仪表盘
│       ├── bookings.py           # 提单管理
│       ├── users.py              # 用户管理
│       ├── etp_config_page.py    # 亿通配置
│       └── apply_queue.py        # Apply 队列
└── .web/                      # Reflex 前端目录 (自动生成)
```

---

## 配置说明

### 数据库
默认使用 SQLite，数据库文件为 `msk_app.db`。可修改 `rx_config.py` 中的 `db_url` 使用其他数据库。

### 亿通平台
在"亿通配置"页面设置亿通账号和密码。系统会自动登录并维护 session 状态。

### 并发配置
Apply 执行使用 `APPLY_WORKER_COUNT` 线程池，默认 3 个并发线程。可在 `state.py` 中调整。

---

## 开发技术栈

- **前端 + 后端**: Reflex (Python)
- **数据库**: SQLite (SQLModel)
- **HTTP 客户端**: requests
- **验证码识别**: ddddocr + OpenCV
- **加密**: PyCryptodome (AES)
