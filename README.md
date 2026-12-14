# 非遗保护与传承数字化平台

基于**数据仓库与多维数据分析**的非物质文化遗产保护与传承数字化平台。系统以 SQL Server 为业务库与数据仓库双载体，前端通过 Vue 3 + ECharts 呈现项目浏览、收藏寄语、传承人管理、数据大屏与 OLAP 多维分析等能力；后端以 Flask 提供 RESTful API，并通过 JWT 完成三类角色（普通用户 / 传承人 / 管理员）的鉴权。

## 主要功能

- **项目浏览**：非遗项目列表、分类/地区/级别/关键词多条件筛选与分页，项目详情、相似项目推荐、随机推荐。
- **用户功能**：注册登录、收藏/取消收藏、守护寄语、我的收藏、个人资料与密码修改。
- **传承人端**：注册登录、个人资料维护、项目草稿提交与修改、数据概览。
- **管理后台**：项目管理（上下架/图片上传）、用户与传承人管理、传承人认证、管理员账号管理、分类与地区字典维护、草稿审核、操作日志、手工 ETL、数据库备份与恢复。
- **数据仓库与多维分析**：星型模型（项目/用户/传承人/时间/地区维度 + 浏览、收藏事实表），存储过程实现热门排行、浏览热度、浏览→收藏转化、CUBE 多维汇总，分析结果支持导出 Excel；另有可视化数据大屏。

## 技术栈

| 层次 | 技术 |
| --- | --- |
| 后端 | Python 3.10+、Flask 3、pyodbc（ODBC Driver 18 for SQL Server）、JWT（HMAC-SHA256 自实现） |
| 数据库 | SQL Server 2019+，业务库 `HeritageDB` + 数据仓库星型模型、视图、存储过程、触发器 |
| 前端 | 原生 HTML 模板（Jinja2）+ Vue 3（全局构建版）+ Bootstrap 5 + ECharts 5 |
| 其他 | openpyxl（Excel 导出）、Pillow（上传图片校验）、gzip 预压缩静态资源 |

## 目录结构

```
.
├── app/
│   ├── app.py                     # Flask 应用入口：路由、鉴权、数仓调用、备份恢复等全部后端逻辑
│   ├── requirements.txt           # 后端依赖（与根目录 requirements.txt 一致）
│   ├── templates/                 # Jinja2 页面：首页、详情、分析、数据大屏、后台、登录等
│   └── static/                    # 静态资源：Vue/ECharts/Bootstrap、主题样式、图片与地图数据
├── figures/                       # 课程报告插图及其生成脚本（PNG/SVG + Python）
├── 基于数据仓库与多维数据分析的非遗项目数据库应用系统——设计与实现s/
│   ├── HeritageDB_全量脚本.sql    # 数据库全量初始化脚本（建库、建表、视图、存储过程、示例数据）
│   ├── 定稿设计说明书.md          # 概念/逻辑/物理设计说明
│   └── *.drawio                   # ER 图、数据流图、系统流程图源文件
├── 课程报告_第1~10章*.md          # 课程设计说明书各章节
├── 部署手册_全新Windows环境.md    # 从零搭建环境的详细步骤
├── requirements.txt               # Python 直接依赖
├── .env.example                   # 环境变量示例
└── README.md
```

## 数据库初始化

1. 安装并启动 SQL Server（本地实例，启用 Windows 身份验证；若使用 SQL Server 身份验证需自行修改连接串）。
2. 安装 **ODBC Driver 18 for SQL Server**。
3. 用 SSMS 或 `sqlcmd` 执行全量脚本，脚本会自动创建 `HeritageDB`、全部表/视图/存储过程/触发器并写入示例数据：

```
sqlcmd -S localhost -E -i "基于数据仓库与多维数据分析的非遗项目数据库应用系统——设计与实现s\HeritageDB_全量脚本.sql"
```

根目录下的 `alter_add_message_*.sql`、`create_admin_log.sql`、`update_summary.sql`、`seed_guardian_messages.sql` 等为开发过程中的增量补丁脚本，全量脚本已包含其最终结构，正常初始化**无需**执行。

## 启动步骤

```bash
# 1. 创建虚拟环境并安装依赖
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt

# 2. 配置环境变量（可选，均有默认值）
set HERITAGE_JWT_SECRET=your-long-random-secret
set HERITAGE_BACKUP_DIR=D:\Backup

# 3. 启动服务
python app/app.py
```

浏览器访问 <http://localhost:5000>。数据库连接串默认使用 `localhost` + Windows 身份验证（见 `app/app.py` 中的 `conn_str`），如实例名或认证方式不同，请按实际情况调整。

## 演示账号

| 角色 | 账号 | 密码 | 说明 |
| --- | --- | --- | --- |
| 管理员 | `admin` | `123456` | 超级管理员，可访问全部后台功能 |
| 管理员 | `manager` | `abcdef` | 普通管理员 |
| 普通用户 | `user_01` ~ `user_15` | `123456` | 其中 2 个为禁用状态，用于演示登录拦截 |
| 传承人 | `倪秀梅` / `吴明新` / `郭宝林` | `z123456` / `w123456` / `g123456` | 已认证传承人 |

> **以上账号与密码仅用于教学演示**，全部写在示例数据脚本中并以 SHA-256 摘要存储，不具备任何真实系统的安全性，请勿在公开环境部署使用。

## 数据说明

- 注册用户、收藏、守护寄语、浏览记录等均为**教学模拟数据**，由脚本或演示操作生成，不含真实个人信息。
- 非遗项目、传承人、地区等信息整理自公开的非物质文化遗产名录资料，用于课程设计演示；项目图片与头像仅作教学展示之用。
- 数据库备份/恢复功能会将 `.bak` 文件写入 `HERITAGE_BACKUP_DIR`（默认 `D:\Backup`），该目录需对 SQL Server 服务账号可读写。

## 生产环境注意事项

- `HERITAGE_JWT_SECRET` 必须通过环境变量设置为足够长的随机字符串。代码中未配置时的默认值仅供本地开发调试，**严禁用于生产环境**。
- 示例数据中的演示账号密码需全部更换，并建议为登录接口配置 HTTPS 与访问限流。
