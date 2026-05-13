# Reflex 全栈应用开发计划

## 技术栈
- **Frontend + Backend**: Reflex (Python)
- **Database**: SQLite (via SQLModel)
- **部署**: Reflex Cloud / 静态导出

## 功能模块

### 1. 用户管理
- 登录/注册
- 用户CRUD（管理员）
- 角色权限（admin/user）

### 2. 提单管理
- 提单号、箱型、箱量的CRUD界面
- Excel导入/导出

### 3. 亿通账号配置
- 账号/密码配置界面
- 加密存储密码

### 4. 亿通自动登录
- 保持登录状态
- 自动重连（发现退出后自动重新登录）
- 切换账号功能（切换时才重新登录）

### 5. Apply 队列
- 提交提单后筛选需要APPLY的单号
- 可勾选/全选
- 确认运行（线程池并发）
- 成功的自动去除，保留未运行的

## 数据库模型
- User: id, username, password_hash, role, created_at
- Booking: id, booking_no, ctn_type, ctn_qty, status, bill_id, need_apply, apply_status, error_msg, created_at
- EtpConfig: id, username, password, is_active, last_login_at
- ApplyLog: id, booking_id, result, message, created_at

## 开发阶段
1. 安装Reflex + 创建项目
2. 数据库模型
3. 核心Solver逻辑（从原代码迁移）
4. 各页面实现
5. 部署
