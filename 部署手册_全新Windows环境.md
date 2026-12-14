# 非遗保护平台 · 全新 Windows 电脑部署手册

> 适用场景：目标电脑是全新环境，SQL Server、ODBC 驱动、Python 一样都没装，按本手册从零装到能打开系统。
> 本文所有路径、版本、行号、数据量均已对照当前项目与本机数据库核实，命令可直接复制执行（路径按目标机实际情况替换盘符即可）。

---

## 0. 先把事实摆清楚

| 项目 | 当前值 | 出处 |
|---|---|---|
| SQL Server | 17.0.1000.7，Enterprise Developer Edition（2025 代际） | `SELECT @@VERSION` |
| 数据库 | `HeritageDB`，排序规则 `Chinese_PRC_CI_AS`，兼容级别 170 | `DATABASEPROPERTYEX` |
| 备份格式 | 未压缩，`SoftwareVersionMajor=17`，`DatabaseVersion=998` | `RESTORE HEADERONLY` |
| 最新备份 | 以 `D:\Backup` 下 `LastWriteTime` 最新的 `.bak` 为准（编写时为 `HeritageDB_20261130_211628.bak`，13.12 MiB） | 备份目录 |
| 还原后的数据文件 | 数据 75,497,472 B + 日志 142,606,336 B，逻辑名 `HeritageDB` / `HeritageDB_log` | `RESTORE FILELISTONLY` |
| 对象数量 | 19 表 / 16 存储过程 / 2 触发器 / 13 视图 | 当前库 |
| 业务数据量 | 备份时快照：10 个上架项目、207 条收藏、55 条非空寄语、141 行寄语关键词（浏览与寄语会继续增长，以当前页面/库为准） | 当前库 |
| 代码入口 | `app/app.py`，`app.run(port=5000)`，默认只绑 `127.0.0.1` | `app/app.py:3960-3970` |
| 运行文件体积 | `app/`（不含 `.venv`、`__pycache__`）3.94 MB / 49 个文件；若把 `__pycache__` 也算上是 51 个 / 4.17 MB，但**不要拷**；`app/static` 28 个文件 | 实测 |

本手册需要的运行文件：`app/` 整个目录（排除 `app/.venv/` 与所有 `__pycache__`）、项目根目录 5 个 `.sql`、`backfill_message_keywords.py`、`seed_data_distribution.py`，合计约 5 MB。`node_modules/`、`_bak_20260930/`、`app/.venv/`、`__pycache__/`、各类 `.md` 文档和演示截图都不参与运行。

---

## 1. 版本决策：为什么必须装 SQL Server 2025

### 1.1 结论

目标机装 **SQL Server 2025（Developer 或 Express 均可，优先 Developer）**。

### 1.2 原因

1. **备份只能向上兼容，不能向下兼容。** 用 `RESTORE HEADERONLY` 读时间最新的备份（以 `D:\Backup` 下 `LastWriteTime` 最新为准），`SoftwareVersionMajor=17`、`DatabaseVersion=998`。SQL Server 的数据库备份只能恢复到**同版本或更高版本**的实例；恢复到 2022（16.x）或 2019（15.x）会直接报错 3169（"the backup was created by a newer version"）。
2. 当前库的兼容级别是 **170**，这是 2025 代际的级别，低版本实例不认。
3. 排序规则是 `Chinese_PRC_CI_AS`，全量脚本建库时也显式写死了这一项（`HeritageDB_全量脚本.sql` 第 31 行：`CREATE DATABASE HeritageDB COLLATE Chinese_PRC_CI_AS;`），新实例必须能建出同样排序规则的库。
4. 开发者版功能完整、免费，和当前环境一致；Express 也能跑（表、视图、存储过程、触发器、备份恢复都有），限制是单库 10 GB，当前库远小于该限制。

### 1.3 如果目标机只能装低版本（2022/2019），备份文件就不能走主路径

必须改走下面三条替代路线之一，**直接还原 .bak 一定失败**：

| 路线 | 做法 | 代价 |
|---|---|---|
| A. 脚本重建 | 在低版本上执行 `HeritageDB_全量脚本.sql` + 6 个增量脚本 + 关键词回填（见第 4.2 节） | 只有脚本里的种子数据；生产库的 207 条收藏、141 行关键词、全部守护寄语、操作日志都不会自动回来 |
| B. 高级脚本导出 | 在 2025 实例上用 SSMS「任务 → 生成脚本」选“架构和数据”，把目标服务器脚本兼容性设为 SQL Server 2022，生成后再去低版本执行 | 需逐表核对数据类型与自增列，大表生成慢；视图/存储过程/触发器要单独生成 |
| C. 数据导出导入 | 用 SSMS 导入导出向导或 `bcp` 把每张表导成 CSV/文本，在低版本建好结构后导回 | 外键顺序、自增列、中文编码都要人工处理，最容易出错 |

三条路线都要额外补跑关键词回填（见第 4.2 节最后一步）。

---

## 2. 提前准备的离线包清单（在联网电脑上先下好）

> 目标机按“什么都装不了”处理，以下全部提前放到一个 U 盘/移动硬盘目录，例如 `D:\deploy_offline\`。

| # | 文件 | 版本 | 大致体积 | 获取处 |
|---|---|---|---|---|
| 1 | SQL Server 2025 Developer 安装介质（ISO 或 EXE） | 2025（17.x） | 安装介质约 1.0–1.5 GB；装完占 2–4 GB | 微软官网 SQL Server 下载页 / Evaluation Center |
| 2 | SQL Server Management Studio（SSMS）**完整离线包（可选）** | 官网当前版（需支持 SQL Server 2025） | 约 600–800 MB | 微软官网 SSMS 下载页。**只有需要图形界面看数据时才装**；在线引导器 `vs_SSMS.exe`（约 4 MB）在离线机上用不了 |
| 3 | ODBC Driver 18 for SQL Server（x64 MSI，**优先**） | 18.x（x64） | 约 6.7 MB | **SQL Server 2025 介质里已自带**：`...\2052_CHS_LP\x64\Setup\odbc\180\x64\MSODBCSQL.MSI`；17 在同级 `...\odbc\170\x64\MSODBCSQL.MSI`（约 4.5 MB） |
| 4 | Python Windows 安装包（64-bit） | 3.13.9（与当前 `.venv` 一致） | 约 28 MB | python.org Downloads → Windows installer (64-bit) |
| 5 | Python wheel 包（11 个） | 见下表 | 合计约 6 MB | 联网机执行 2.2 的 `pip download` 命令 |
| 6 | 最新数据库备份 | 以 `D:\Backup` 时间最新的为准 | 约 13 MB | `D:\Backup\`（编写时为 `HeritageDB_20261130_211628.bak`） |
| 7 | 项目运行文件 | 当前版本 | 约 5 MB | `app/`（排除 `.venv`、`__pycache__`，49 个文件 3.94 MB）+ 根目录 5 个 `.sql` + 2 个 `.py` |

> 备份文件名不要写死：拷机前先执行 `Get-ChildItem D:\Backup\*.bak | Sort-Object LastWriteTime -Descending | Select-Object -First 1`，取时间最新的一份；本手册出现的具体文件名仅作示例。

### 2.1 wheel 清单（从当前 `.venv` 实测得到）

| 包 | 版本 | 说明 |
|---|---|---|
| Flask | 3.1.3 | 核心 |
| pyodbc | 5.3.0 | 核心，二进制包（cp313-win_amd64） |
| openpyxl | 3.1.5 | 核心，Excel 导出 |
| Pillow | 12.3.0 | 核心，图片校验，体积最大 |
| Werkzeug | 3.1.8 | Flask 子依赖 |
| Jinja2 | 3.1.6 | Flask 子依赖 |
| itsdangerous | 2.2.0 | Flask 子依赖 |
| click | 8.5.0 | Flask 子依赖 |
| MarkupSafe | 3.0.3 | 二进制小包 |
| blinker | 1.9.0 | Flask 子依赖 |
| et_xmlfile | 2.0.0 | openpyxl 必需，已写入 `app/requirements.txt`（离线下载与安装随清单一起处理） |

### 2.2 下载 wheel 的命令（在联网电脑、已装 Python 3.13 的 64 位环境执行）

```powershell
cd D:\deploy_offline
python -m pip download -r D:\大型数据库系统项目\app\requirements.txt `
  -d wheels --only-binary=:all: --platform win_amd64 `
  --python-version 3.13 --implementation cp
```

**注意事项：**

- wheel 必须与**目标机的 Python 主次版本和位数**一致。上面的参数是 Python 3.13 + 64 位 Windows；如果目标机坚持用 3.11，把 `--python-version 3.13` 改成 `3.11` 重新下载。
- `pyodbc`、`Pillow`、`MarkupSafe` 是二进制 wheel，版本对不上会直接报 “no matching distribution”。
- 下载完应有 11 个 `.whl` 文件；`dir wheels` 数量不对就是没下全。`et_xmlfile` 已写入 `requirements.txt`，无需再单独指定。

---

## 3. 分步安装（每步带验证）

> 全程用管理员账号操作；以下命令都在“管理员身份”的 PowerShell 或 SSMS 查询窗口执行。

### 3.1 安装 SQL Server 2025

安装动作：

1. 挂载 ISO 或运行 EXE，进入安装中心 → 全新 SQL Server 独立安装。
2. 功能选择：勾选 **Database Engine Services**（其余按默认，不需要 Analysis Services / 机器学习）。
3. 实例配置：选 **默认实例**（`MSSQLSERVER`），这样连接串里的 `localhost` 不用改。
4. 服务器配置：
   - 排序规则选 **Chinese_PRC_CI_AS**（“自定义”里选 Chinese_PRC / CI / AS）。
   - 服务账号用默认虚拟账号即可。
5. 数据库引擎配置：
   - 身份验证选 **混合模式**，设置 `sa` 密码并记下来。
   - 把当前 Windows 账号加入 SQL Server 管理员。
6. 安装完成后按提示重启一次。

**验证（SSMS 新建查询，或任意能连库的工具）：**

```sql
SELECT @@VERSION;
-- 期望：Microsoft SQL Server 2025 ... 17.0.x

SELECT SERVERPROPERTY('Collation') AS 排序规则,
       SERVERPROPERTY('IsIntegratedSecurityOnly') AS 仅Windows认证;
-- 期望：Chinese_PRC_CI_AS | 0（0 表示混合模式已开）
```

看到 17.0.x 且排序规则为 `Chinese_PRC_CI_AS` 才算成功。

### 3.2 安装 ODBC Driver 18

安装动作：优先用 SQL Server 2025 介质自带的 ODBC 18 安装包（不用另外下载）。若带的是解压目录，路径如下；若只带 ISO，挂载后把盘符换成就绪的光驱盘符：

```powershell
# ODBC 18（优先）
D:\SQL2025\EntDev_CHS\2052_CHS_LP\x64\Setup\odbc\180\x64\MSODBCSQL.MSI
# 只有拿不到 18 时，才用 17
D:\SQL2025\EntDev_CHS\2052_CHS_LP\x64\Setup\odbc\170\x64\MSODBCSQL.MSI
```

双击对应 MSI 一路下一步。**优先装 18**，这样连接串不用改；只有装 17 时，才需要把 `app/app.py`、`backfill_message_keywords.py`、`seed_data_distribution.py` 三处连接串里的 `ODBC Driver 18 for SQL Server` 改成 `ODBC Driver 17 for SQL Server`。

**验证（PowerShell）：**

```powershell
Get-OdbcDriver | Where-Object { $_.Name -like '*SQL Server*' } | Select-Object Name, Platform
```

期望至少能看到一行 `ODBC Driver 18 for SQL Server` 且 Platform 为 `64-bit`（同时出现 32-bit 行属正常）。只有 32 位、没有 64 位不算成功——Python 是 64 位，必须装 x64。

### 3.3 安装 Python 与依赖

安装动作：

```powershell
# 1) 双击 python-3.13.9-amd64.exe，勾选 Add python.exe to PATH
python --version
# 期望：Python 3.13.9

python -c "import struct; print(struct.calcsize('P') * 8)"
# 期望：64
```

如果目标机自带 Python（常见 3.10–3.12），可以跳过安装，但必须先确认位数是 64，并且第 2.2 节的 wheel 是按该版本下载的，否则离线安装会失败。

```powershell
# 2) 建虚拟环境（目录与当前项目一致，放在 app 下）
cd D:\大型数据库系统项目
python -m venv app\.venv
app\.venv\Scripts\activate

# 3) 离线安装
python -m pip install --no-index --find-links=D:\deploy_offline\wheels -r app\requirements.txt

# 4) 验证
python -c "import flask, pyodbc, openpyxl, PIL; print(flask.__version__, pyodbc.version, openpyxl.__version__, PIL.__version__)"
```

期望输出：`3.1.3 5.3.0 3.1.5 12.3.0`。任何一个 `ModuleNotFoundError` 都说明 wheel 少了或版本不匹配，先解决再往下走。

### 3.4 拷贝项目与运行目录

```powershell
# 项目拷到目标机，例如 D:\大型数据库系统项目
# 必须包含：app\（不要带 .venv、__pycache__）、根目录 5 个 .sql、backfill_message_keywords.py、seed_data_distribution.py

Test-Path D:\大型数据库系统项目\app\app.py            # 期望 True
(Get-ChildItem D:\大型数据库系统项目\app -Recurse -File | Where-Object { $_.FullName -notmatch '__pycache__|\.venv' }).Count   # 期望 49
(Get-ChildItem D:\大型数据库系统项目\app\static -Recurse -File).Count   # 期望 28

New-Item -ItemType Directory -Force D:\Backup
New-Item -ItemType Directory -Force D:\SQLData

# 备份目录：默认 D:\Backup；目标机没有 D 盘或想换位置时，只需设置一个环境变量，不用改代码
# 目录要对 SQL Server 服务账号和当前 Windows 账号都可读写
# setx HERITAGE_BACKUP_DIR "E:\Backup"    # 永久生效（重开终端后生效）
$env:HERITAGE_BACKUP_DIR = "D:\Backup"     # 仅当前窗口生效；不设则用默认 D:\Backup
```

启动验证（此时数据库还没还原，页面会报数据服务不可用，属于正常）：

```powershell
cd D:\大型数据库系统项目
app\.venv\Scripts\activate
python app\app.py
```

期望看到：

```
  非遗保护平台 Flask 后端
  访问地址: http://localhost:5000
  数据库:   HeritageDB (SQL Server)
```

浏览器打开 `http://127.0.0.1:5000/` 能看到首页框架，说明 Web 层已通。

---

## 4. 数据库两条路径

### 4.1 主路径：用最新备份还原

**步骤：**

1. 确认备份目录（默认 `D:\Backup\`，改了 `HERITAGE_BACKUP_DIR` 就用新目录）里时间最新的 `.bak`（编写时为 `HeritageDB_20261130_211628.bak`）；如果是从别处拷入，也放到这个目录，并同步替换本节 SQL 里的路径。
2. 给 SQL Server 服务账号授权（备份/还原是在数据库引擎里执行的，不是 Flask 账号）：
   - 资源管理器 → `D:\Backup` 和 `D:\SQLData` → 属性 → 安全 → 编辑 → 添加 `NT Service\MSSQLSERVER` → 完全控制。
   - 如果安装时用了命名实例，账号名是 `NT Service\MSSQL$实例名`。
3. 查备份里的逻辑文件名（SSMS 查询窗口）：

```sql
RESTORE FILELISTONLY FROM DISK = 'D:\Backup\HeritageDB_20261130_211628.bak';
```

期望返回两行，LogicalName 分别是 `HeritageDB`（D）和 `HeritageDB_log`（L）。如果不一样，第 4 步的 MOVE 要按实际名字改。

4. 还原（MOVE 成新机器的路径，避免指向原机器 `D:\Program Files\Microsoft SQL Server\MSSQL17.MSSQLSERVER\MSSQL\DATA\`）：

```sql
RESTORE DATABASE HeritageDB
FROM DISK = 'D:\Backup\HeritageDB_20261130_211628.bak'
WITH REPLACE, RECOVERY,
     MOVE 'HeritageDB'     TO 'D:\SQLData\HeritageDB.mdf',
     MOVE 'HeritageDB_log' TO 'D:\SQLData\HeritageDB_log.ldf';
```

期望提示 “RESTORE DATABASE successfully processed ... pages”。

5. 验证对象和数据：

```sql
USE HeritageDB;
SELECT COUNT(*) FROM sys.tables;                                  -- 19
SELECT COUNT(*) FROM sys.procedures;                              -- 16
SELECT COUNT(*) FROM sys.triggers WHERE parent_class = 1;         -- 2
SELECT COUNT(*) FROM sys.views;                                   -- 13
SELECT COUNT(*) FROM 非遗项目 WHERE 项目状态 = '上架';            -- 10（种子数据，以页面/后台为准）
SELECT COUNT(*) FROM 收藏;                                        -- 207
SELECT COUNT(*) FROM 收藏 WHERE 守护寄语 IS NOT NULL AND LTRIM(RTRIM(守护寄语)) <> '';  -- 以页面为准，不写死
SELECT COUNT(*) FROM 寄语关键词;                                  -- 141
```

6. 启动应用，用浏览器验证：首页项目、详情页图片与寄语正常；管理员登录后台后，`/dashboard` 与 `/admin#analysis` 的数字**以页面显示为准**，核对方法：
   - 上架项目数 = 后台「项目管理」里状态为“上架”的条数；
   - 收藏数 = `SELECT COUNT(*) FROM 收藏;`（结构性基线 207）；
   - 浏览量 = `SELECT COUNT(*) FROM 浏览记录;`；
   - 转化率 = 收藏数 ÷ 浏览量 × 100%，随浏览增长自动变化，不写死。

> 权限现状（2026-11-30）：`/dashboard` 已对普通用户和传承人开放，不再要求管理员；`/analysis` 已重定向到 `/admin#analysis`（后台「多维分析」页签）。验证时不要按“仅管理员可看”判断。

> 备份时间 21:16 晚于 `寄语关键词` 建表时间（11-18 17:35）和 `操作日志` 建表时间（10-12），所以这两个对象都在备份内，不需要再补脚本。

### 4.2 备选路径：7 个脚本按顺序重建

> 顺序不能乱：第 2 步加的列是第 5 步种子数据的前提；第 3 步建的表是回填的前提。
> 全量脚本会 **DROP 掉已存在的 HeritageDB**，只能在确认要重建时执行。

| 顺序 | 脚本 | 作用 |
|---|---|---|
| 1 | `基于数据仓库与多维数据分析的非遗项目数据库应用系统——设计与实现s\HeritageDB_全量脚本.sql` | 删库重建；建 18 表、13 视图、16 存储过程、2 触发器，写入 31 条基础种子数据；库排序规则 `Chinese_PRC_CI_AS` |
| 2 | `alter_add_message_time.sql` | 收藏表增加可空列 `寄语时间`（第 5 步的种子依赖它） |
| 3 | `alter_add_message_keywords.sql` | 新建 `寄语关键词` 表，表数 18 → 19 |
| 4 | `create_admin_log.sql` | 确保 `操作日志` 表存在（`IF NOT EXISTS`，可重复执行；全量脚本已含该表时为空操作） |
| 5 | `seed_guardian_messages.sql` | 补 50 组守护寄语种子，可重复执行、不覆盖已有文案 |
| 6 | `update_summary.sql` | 更新 10 个项目简介 |
| 7 | `05_更新传承人和图片路径.sql` | 更新传承人信息和项目图片路径（`USE HeritageDB`） |

执行方式二选一：

- **SSMS（若已安装）**：依次打开每个文件，整体执行（F5），看消息窗口无红色错误。
- **sqlcmd**（若已安装；脚本含中文，必须带 `-f 65001`）：

```powershell
sqlcmd -S localhost -E -f 65001 -i "D:\大型数据库系统项目\基于数据仓库与多维数据分析的非遗项目数据库应用系统——设计与实现s\HeritageDB_全量脚本.sql"
sqlcmd -S localhost -E -f 65001 -i "D:\大型数据库系统项目\alter_add_message_time.sql"
sqlcmd -S localhost -E -f 65001 -i "D:\大型数据库系统项目\alter_add_message_keywords.sql"
sqlcmd -S localhost -E -f 65001 -i "D:\大型数据库系统项目\create_admin_log.sql"
sqlcmd -S localhost -E -f 65001 -i "D:\大型数据库系统项目\seed_guardian_messages.sql"
sqlcmd -S localhost -E -f 65001 -i "D:\大型数据库系统项目\update_summary.sql"
sqlcmd -S localhost -E -f 65001 -i "D:\大型数据库系统项目\基于数据仓库与多维数据分析的非遗项目数据库应用系统——设计与实现s\05_更新传承人和图片路径.sql"
```

**重建后必须补跑关键词回填**（否则 `寄语关键词` 是空表，详情页弹幕和关键词都出不来）：

1. 先改 `backfill_message_keywords.py` 第 29-34 行的连接串（见第 5 节）。
2. 执行：

```powershell
cd D:\大型数据库系统项目
app\.venv\Scripts\activate
python backfill_message_keywords.py
```

**验证：**

```sql
USE HeritageDB;
SELECT COUNT(*) FROM sys.tables;                                  -- 19
SELECT COUNT(*) FROM sys.procedures;                              -- 16
SELECT COUNT(*) FROM sys.triggers WHERE parent_class = 1;         -- 2
SELECT COUNT(*) FROM sys.views;                                   -- 13
SELECT COUNT(*) FROM 寄语关键词;                                  -- > 0
```

注意：重建路径的数据只到“脚本种子”级别，**不会等于**生产库的 207 条收藏、141 行关键词以及全部守护寄语；浏览记录、操作日志也不会回来。这是备选路径的固有代价。

---

## 5. 写死项清单（只列事实与改法）

| # | 写死项 | 位置 | 换机器会怎样 | 要改哪里 |
|---|---|---|---|---|
| 1 | 连接串：`DRIVER={ODBC Driver 18 for SQL Server};SERVER=localhost;DATABASE=HeritageDB;Trusted_Connection=yes;Encrypt=No;Connect Timeout=3（L179）;MARS_Connection=yes` | `app/app.py:173-181` | 只用本机默认实例 + Windows 认证时无需改；换实例名、换端口、用 SQL 账号、库名不同都会连不上 | 改 `SERVER=`（命名实例写 `localhost\实例名`，远程写 `IP,1433`）；SQL 认证把 `Trusted_Connection=yes` 换成 `UID=...;PWD=...`；改 `DATABASE=` |
| 2 | 同一套连接串 | `backfill_message_keywords.py:29-34` | 只影响回填脚本 | 同上 |
| 3 | 同一套连接串 | `seed_data_distribution.py:32-37` | 只影响造数脚本 | 同上 |
| 4 | 恢复用的 master 连接串由字符串替换得到：`conn_str.replace('DATABASE=HeritageDB;', 'DATABASE=master;')` | `app/app.py:3440` | 只改第 1 项的 `DATABASE=` 而漏了这里，恢复接口会连错库 | 两处库名必须同步 |
| 5 | 驱动名 `ODBC Driver 18 for SQL Server` | 上述三处连接串 | 目标机装的是 17 或只有 32 位 → 报驱动找不到 | 优先装 18 x64（SQL Server 2025 介质 `odbc\180\x64` 内已带）；只有拿不到 18 时才装 17，并把三处驱动名改成 `ODBC Driver 17 for SQL Server` |
| 6 | 端口 `5000` | `app/app.py:3970`（`app.run(debug=False, port=5000, threaded=True)`） | 被占用就起不来；未写 `host`，默认只绑 `127.0.0.1`，局域网其他机器访问不到 | 换 `port=`；要局域网访问加 `host='0.0.0.0'` |
| 7 | 备份目录（默认 `D:\Backup`，**已改为可配置**） | `app/app.py:189`（`BACKUP_DIR = os.environ.get('HERITAGE_BACKUP_DIR', r'D:\Backup')`）、`3376`（写备份路径）、`3390`（失败提示）、`3399`（备份列表目录）；`app/templates/admin.html:1372`（文案，随接口返回的 `backup_dir` 显示）、`2032`（默认值）、`3154`（超时提示）、`3184`（接收 `backup_dir`） | 目标机没有 D 盘、或 SQL 服务账号无写权限 → 备份失败/列表为空 | **不改代码**：设置环境变量 `HERITAGE_BACKUP_DIR` 指向实际目录（永久生效用 `setx HERITAGE_BACKUP_DIR "E:\Backup"`）；建好目录并给 SQL Server 服务账号、当前 Windows 账号读写权限 |
| 8 | `Connect Timeout=3` | `app/app.py:179` | 本机实例足够；若数据库在远端或磁盘很慢，3 秒会频繁超时 | 调大，如 `Connect Timeout=15` |
| 9 | JWT 密钥来自环境变量 `HERITAGE_JWT_SECRET` | `app/app.py:431-432` | 未设置时使用 dev-only 默认值，换机器不影响演示运行；所有机器共用同一密钥则 token 可跨机通用 | 生产环境必须设置该环境变量，并各机器独立配置 |
| 10 | 备份/恢复路径来自请求参数 | `app/app.py:3421-3440`（恢复只校验文件存在，校验在 3436） | 换机器后旧路径不存在 → 恢复报“备份文件不存在” | 从备份列表选择或手工填目标机实际路径 |
| 11 | 图片上传目录 | `app/app.py:626-628` 写入 `app/static/images/heritage` 与 `app/static/images/avatars` | 项目目录只读 → 上传失败 | 给项目目录写权限 |

---

## 6. 故障对照表

| 报错特征 | 原因 | 处理 |
|---|---|---|
| `[IM002] Data source name not found` / `Can't open lib 'ODBC Driver 18 for SQL Server'` | 没装 ODBC 18，或装成 32 位 | 装 SQL Server 介质里的 `odbc\180\x64\MSODBCSQL.MSI`，用 3.2 的命令确认 Platform=64-bit |
| `ModuleNotFoundError: No module named 'pyodbc'` | 没激活虚拟环境，或用了系统 Python | 先 `app\.venv\Scripts\activate`，再 `python -c "import pyodbc"` |
| `Login failed for user '...' (18456)` | Windows 账号没有该实例登录名/库权限；或用 sa 但混合模式没开 | 用安装时加入管理员的账号；SSMS 里给账号建登录并授 `db_owner`；确认 `IsIntegratedSecurityOnly=0` |
| `Login failed for user 'sa' (18452)` | 混合模式未启用，或账号被禁用 | 服务器属性 → 安全性 → 改成混合模式并重启；启用 sa |
| `Cannot open database "HeritageDB" requested by the login (4060)` | 库没还原/没重建，或账号无权限 | 先完成第 4 节；再确认账号已映射到该库 |
| `The database was backed up on a server running version 17... (3169)` | 目标实例低于 2025 | 装 2025；或改走第 4.2 节脚本重建 |
| `Cannot open backup device 'D:\Backup\...' (3201/3202)` | 文件不在该路径，或 SQL 服务账号读不到 | 确认文件存在；给 `NT Service\MSSQLSERVER` 授目录读权限；若改了 `HERITAGE_BACKUP_DIR`，确认提示里的路径就是新目录 |
| `Access is denied` / `5120/5123` 指向 .mdf/.ldf | SQL 服务账号对 `D:\SQLData` 无写权限 | 给服务账号完全控制，重试 RESTORE（失败后库可能停在 RESTORING，用 `RESTORE DATABASE HeritageDB WITH RECOVERY;` 收尾） |
| `Database 'HeritageDB' is in use (3702/3634)` | 应用还连着库 | 停掉 `python app\app.py` 再重建/还原 |
| 启动报 `[WinError 10048]` / 端口被占用 | 5000 被别的进程占用 | `netstat -ano | findstr :5000` 找 PID，结束进程；或改 `app.py:3970` 端口并同步访问地址 |
| `pip` 报 `No matching distribution found`（离线） | wheel 与 Python 版本/位数不匹配，或 `wheels` 目录缺包 | 按目标机 Python 版本重新下载全部 11 个 wheel（含 `et_xmlfile`） |
| `openpyxl` 导入时报 `et_xmlfile` 缺失 | 没走 `requirements.txt` 安装，或虚拟环境不对 | 激活 `app\.venv` 后重新执行 `pip install -r app\requirements.txt`（已包含 `et_xmlfile==2.0.0`） |
| sqlcmd 执行脚本后中文变成 `??` 或乱码 | 客户端编码不是 UTF-8 | 加 `-f 65001`；SSMS 用“文件 → 打开 → 文件”并确认以 UTF-8 打开 |
| 备份成功但后台“备份列表”为空 | 文件在备份目录（默认 `D:\Backup`），但 Flask 进程账号读不到 | 给当前 Windows 账号对该目录读权限；确认 Flask 进程与接口用的是同一个 `HERITAGE_BACKUP_DIR` |
| 页面能开但所有数据为空 / 提示数据服务不可用 | 库没还原或连接串指向错误实例 | 先跑第 4 节的验证 SQL；再看 `app.py` 启动日志 |

---

## 7. 时间预估

### 7.1 提前准备（在联网电脑上，一次性）

| 事项 | 耗时 |
|---|---|
| 下载 SQL Server 2025 介质（体积最大，取决于网速） | 30–90 分钟 |
| （可选）下载 SSMS 完整离线包（只需图形界面看数据时） | 10–30 分钟 |
| 从 SQL Server 介质取 ODBC MSI（无需单独下载）；下载 Python 安装包 | 5 分钟 |
| 下载 11 个 wheel 并核对数量 | 5–10 分钟 |
| 复制最新 .bak、项目运行文件到 U 盘 | 5 分钟 |
| 离线包完整性检查（第 8 节清单） | 10–15 分钟 |
| **合计** | **约 1–2.5 小时**（网速慢时 3 小时以上） |

### 7.2 现场执行（在目标电脑上）

| 步骤 | 耗时 |
|---|---|
| 系统检查、创建 D:\Backup、D:\SQLData | 5 分钟 |
| 安装 SQL Server 2025（含一次重启） | 20–40 分钟 |
| 安装 ODBC 18 | 5 分钟 |
| 安装 Python、建 venv、离线装依赖 | 10–15 分钟 |
| 拷贝项目、目录授权 | 5–10 分钟 |
| 主路径：备份还原 + 验证 | 5–10 分钟 |
| 备选路径：7 个脚本 + 关键词回填（仅在主路径失败时） | 15–30 分钟 |
| 启动与全站走查（首页、详情、登录、大屏、后台） | 15–20 分钟 |
| **合计（主路径成功）** | **约 65–110 分钟** |
| **合计（主路径失败、走重建）** | **约 80–140 分钟** |

---

## 8. 现场开机前十分钟检查表

- [ ] 目标机是 64 位 Windows，当前账号是管理员
- [ ] C 盘剩余 ≥ 10 GB，计划安装盘剩余 ≥ 10 GB
- [ ] 已确认本机没有旧版 SQL Server 实例（有则记录实例名，避免装成命名实例）
- [ ] `netstat -ano | findstr :5000` 无输出（端口空闲）
- [ ] 备份目录（默认 `D:\Backup`，或 `HERITAGE_BACKUP_DIR` 指定的目录）、`D:\SQLData` 已创建
- [ ] U 盘内 SQL Server 2025 介质存在且可解压/挂载（ISO 或解压目录均可）
- [ ] ODBC 18 MSI 存在：`...\2052_CHS_LP\x64\Setup\odbc\180\x64\MSODBCSQL.MSI`（拿不到 18 才用 `odbc\170\x64` 的 17，并同步改连接串）
- [ ] Python 安装包 `python-3.13.9-amd64.exe` 存在
- [ ] `wheels` 目录内 11 个 `.whl`（`et_xmlfile` 已在 `requirements.txt` 内，无需单独处理）
- [ ] 备份目录里时间最新的 `.bak` 已复制到 `D:\Backup`（编写时为 `HeritageDB_20261130_211628.bak`，13.12 MiB；不要写死文件名）
- [ ] 项目目录 `app\` 已复制，排除 `__pycache__` 后 49 个文件、3.94 MB；`app\static` 下 28 个文件
- [ ] 根目录 5 个 `.sql`、`backfill_message_keywords.py`、`seed_data_distribution.py` 已复制
- [ ] （可选）SSMS 完整离线包已带；只跑脚本/命令行时可不带，在线引导器不算完整包
- [ ] 浏览器可用（Chrome/Edge 均可，无需外网）
- [ ] 已记下 sa 密码（安装时自定）
- [ ] 已确认网络隔离时也能完成安装（全部离线包在手）

---

## 9. 回退方案（按顺序执行，前一步不行再下一步）

1. **还原报路径/权限错误**：修正备份目录（默认 `D:\Backup`，或 `HERITAGE_BACKUP_DIR` 指向的目录）、`D:\SQLData` 权限，处理 RESTORING 状态（`RESTORE DATABASE HeritageDB WITH RECOVERY;`），用同一个备份重试。
2. **报逻辑文件名不一致**：重跑 `RESTORE FILELISTONLY`，按实际 LogicalName 修改两条 `MOVE`，重试。
3. **报 3169 版本不兼容**：确认目标实例是否 2025；不是就装 2025。若暂时装不了 2025，跳到本节第 5 条（走 4.2 脚本重建）。
4. **时间最新的备份损坏/读不出**：换上一个备份 `HeritageDB_20261116_184220.bak`（13.1 MiB）。该备份早于 `alter_add_message_keywords.sql`（11-18），还原后必须补跑：
   - `alter_add_message_keywords.sql`
   - `python backfill_message_keywords.py`
   若再往前退到 `HeritageDB_20261106_152152.bak`，同样补上述两步（该备份建于 11-06 15:21，已包含 12:05 执行的时间列脚本）。
5. **主路径整体失败**：走第 4.2 节脚本重建（全量脚本 + 6 个增量 + 关键词回填），接受数据只到种子级别。
6. **脚本重建也失败**：先用全量脚本建出空库保证系统能启动演示（登录、大屏、后台框架可用，业务数据为空），记录失败点，再按第 6 节逐条排查。
7. **最后兜底**：只启动 Web 层（`python app\app.py`）确认前端可访问，向现场说明数据层待恢复，不把时间耗在无休止重装 SQL Server 上。

---

## 10. 最终 U 盘清单（照着拷）

> 建议在 U 盘根目录建 `deploy_offline\`。大小为本机实测/估算；标“需下载”的项当前机器上还没有，必须在联网机补齐后再拷。

### 10.1 必须带

| 类别 | 具体文件/目录 | 大小 | 来源路径 | 说明 |
|---|---|---|---|---|
| SQL Server 2025 介质 | `SQLServer2025-x64-CHS-EntDev.iso` | 1.36 GB | `D:\大型数据库系统项目\` | 带 ISO 即可，不必再带 `D:\SQL2025` 解压目录 |
| ODBC 18 MSI | `MSODBCSQL.MSI` | 6.7 MB | `D:\SQL2025\EntDev_CHS\2052_CHS_LP\x64\Setup\odbc\180\x64\` | 17 备用在同级 `odbc\170\x64\`（4.5 MB），优先 18 |
| Python 安装包 | `python-3.13.9-amd64.exe` | 约 28 MB | 需下载（python.org） | 当前机器没有，必须补 |
| Python wheels | `wheels\*.whl`（11 个） | 约 6 MB | 需下载（按 2.2 命令生成） | 当前机器没有，必须补 |
| 数据库备份 | `D:\Backup\` 下时间最新的 `.bak` | 约 13 MB | `D:\Backup\` | 以 `LastWriteTime` 最新为准，不写死文件名 |
| 项目运行文件 | `app\`（排除 `.venv`、`__pycache__`）+ 根目录 5 个 `.sql` + 2 个 `.py` | 约 5 MB（app 49 文件 3.94 MB） | `D:\大型数据库系统项目\` | 不要带 `__pycache__` 与 `.venv` |
| 部署手册 | `部署手册_全新Windows环境.md` | 26 KB | 项目根目录 | 现场照着做 |

> ODBC MSI 也在 ISO 内（相对路径 `2052_CHS_LP\x64\Setup\odbc\180\x64\MSODBCSQL.MSI`）：可以单独拷这个 MSI，也可以在目标机挂载 ISO 后从同一路径取。表里的 `D:\SQL2025\...` 是当前机器解压目录的位置。

### 10.2 可选（按需带）

| 类别 | 文件 | 大小 | 说明 |
|---|---|---|---|
| SSMS 完整离线包 | SSMS 安装包 | 600–800 MB | 只有需要图形界面看数据时才装；`vs_SSMS.exe`（4 MB 在线引导器）离线机上用不了 |
| 旧备份 | `HeritageDB_20261116_184220.bak`、`HeritageDB_20261106_152152.bak` | 各约 13 MB | 最新备份损坏时兜底 |
| sqlcmd | 随 SSMS / SQL Server 工具安装 | — | 不装 SSMS 时用它执行第 4.2 节脚本 |
| 浏览器离线安装包 | Chrome / Edge | 约 100 MB | 目标机没有现代浏览器时 |

### 10.3 明确不要带

| 内容 | 原因 |
|---|---|
| `app\.venv\`（约 35.5 MB） | 目标机重新创建，路径和解释器不同 |
| 所有 `__pycache__\`（2 个 `.pyc`） | 运行时缓存，可再生 |
| `node_modules\`、`_bak_*\` | 不参与运行 |
| 各类 `app备份*.7z`、`*备份*.7z`（合计 100 GB+） | 历史压缩包，不是运行文件 |
| 设计文档 `.md`、演示截图、`.xlsx` 草稿 | 除本手册外都不参与运行 |
| `D:\SQL2025` 解压目录（已带 ISO 时） | 与 ISO 重复，二选一 |

### 10.4 出发前勾选

- [ ] SQL Server 2025 ISO（1.36 GB）
- [ ] ODBC 18 MSI（6.7 MB，`odbc\180\x64`；17 备用）
- [ ] Python 3.13.9 安装包（约 28 MB，需下载）
- [ ] wheels 11 个（约 6 MB，需生成）
- [ ] 最新备份 `.bak`（约 13 MB，按时间取最新）
- [ ] `app\` 目录（49 文件 3.94 MB，无 `__pycache__`）
- [ ] 根目录 5 个 `.sql` + `backfill_message_keywords.py` + `seed_data_distribution.py`
- [ ] 部署手册 `.md`
- [ ] （可选）SSMS 完整离线包
- [ ] 目标机已确认：64 位 Windows、管理员账号、磁盘 ≥10 GB、端口 5000 空闲

---

## 附：一页速查命令

```powershell
# 环境自检
python --version
python -c "import struct; print(struct.calcsize('P')*8)"
Get-OdbcDriver | ? { $_.Name -like '*SQL Server*' } | % Name
netstat -ano | findstr :5000

# 启动
cd D:\大型数据库系统项目
app\.venv\Scripts\activate
python app\app.py

# 连库自检（不依赖 sqlcmd）
python -c "import pyodbc; c=pyodbc.connect(r'DRIVER={ODBC Driver 18 for SQL Server};SERVER=localhost;DATABASE=HeritageDB;Trusted_Connection=yes;Encrypt=No;'); cur=c.cursor(); print(cur.execute('SELECT COUNT(*) FROM sys.tables').fetchone()[0])"
```

期望最后一行输出 `19`。
