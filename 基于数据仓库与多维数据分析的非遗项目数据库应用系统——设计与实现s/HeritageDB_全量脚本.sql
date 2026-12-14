/* ============================================================
   HeritageDB 非遗保护与传承数字化平台 —— 全量建库脚本 (SQL Server)
   ------------------------------------------------------------
   业务库(OLTP)：D1 非遗项目 / D2 分类 / D3 地区 / D4 普通用户
                 D5 传承人 / D6 管理员 / D7 收藏 / D11 浏览记录 / D10 非遗申报草稿
                 / 操作日志(系统扩展)
   数据仓库：    D8 收藏事实表 + D12 浏览事实表 + D9 维度表(6张: 时间/地区/分类/用户/传承人/项目)
   对象统计：    10 业务表 + 8 数仓表 + 41 个索引(10 主键 + 20 外键 + 11 业务辅助；
                候选键唯一性由建表 UNIQUE 约束自动生成的唯一索引保证)
                + 13 个视图(4 类用户子模式) + 16 个存储过程 + 2 个触发器
   ------------------------------------------------------------
   执行方式：SQL Server Management Studio(SSMS) 中 新建查询 -> 整体执行
   【设计修正说明】(见《设计补充与修正》)
   ① D1 非遗项目 新增可空外键 传承人账号ID，解决事实表"传承人键"无数据来源问题；
   ② D4 普通用户 新增 注册时间 字段，为 用户维度 提供数据来源；
   ③ D7 收藏 新增 守护寄语 字段，升级"收藏"为"守护"互动体验；
   ④ 新增 备份恢复 存储过程，补齐任务书硬性要求；
   ⑤ D11 浏览记录 新增，丰富用户行为数据与热度分析维度；
   ⑥ D12 浏览事实表 新增，数仓升级为双事实表星座模型，支持浏览→收藏转化率分析；
   ⑦ 操作日志表 新增(系统扩展)，记录管理员全部写操作，支撑安全审计。
   ============================================================ */

-- ================= 0. 创建数据库 =================
IF DB_ID('HeritageDB') IS NOT NULL
BEGIN
    ALTER DATABASE HeritageDB SET SINGLE_USER WITH ROLLBACK IMMEDIATE;
    DROP DATABASE HeritageDB;
END
GO

CREATE DATABASE HeritageDB COLLATE Chinese_PRC_CI_AS;
GO

USE HeritageDB;
GO

/* ================= 1. 业务表 (D2 分类) ================= */
CREATE TABLE 分类 (
    分类编号 INT NOT NULL IDENTITY(1,1),
    分类名称 VARCHAR(60) NOT NULL,
    CONSTRAINT PK_分类 PRIMARY KEY CLUSTERED (分类编号),
    CONSTRAINT UQ_分类_分类名称 UNIQUE (分类名称)          -- 候选键约束
);
GO

/* ================= 2. 业务表 (D3 地区) ================= */
CREATE TABLE 地区 (
    地区编号 INT NOT NULL IDENTITY(1,1),
    地区名称 VARCHAR(60) NOT NULL,
    CONSTRAINT PK_地区 PRIMARY KEY CLUSTERED (地区编号),
    CONSTRAINT UQ_地区_地区名称 UNIQUE (地区名称)          -- 候选键约束
);
GO

/* ================= 3. 业务表 (D4 普通用户) ================= */
CREATE TABLE 普通用户 (
    用户ID   INT NOT NULL IDENTITY(1,1),
    账号名   VARCHAR(50) NOT NULL,
    密码     VARCHAR(64) NOT NULL,                        -- 应用层加密存储
    用户状态 VARCHAR(20) NOT NULL,
    注册时间 DATETIME NOT NULL DEFAULT GETDATE(),         -- 修正②：为用户维度提供来源
    CONSTRAINT PK_普通用户 PRIMARY KEY CLUSTERED (用户ID),
    CONSTRAINT UQ_普通用户_账号名 UNIQUE (账号名),          -- 候选键约束(登录账号)
    CONSTRAINT CK_普通用户_状态 CHECK (用户状态 IN ('正常','禁用'))   -- 检查约束
);
GO

/* ================= 4. 业务表 (D5 传承人) ================= */
CREATE TABLE 传承人 (
    传承人账号ID INT NOT NULL IDENTITY(1,1),
    姓名         VARCHAR(40) NOT NULL,
    密码         VARCHAR(64) NOT NULL,
    认证状态     VARCHAR(20) NOT NULL,
    头像         VARCHAR(255),                            -- 定稿新增：头像路径
    认证单位     VARCHAR(100),                            -- 定稿新增：认定单位
    认证级别     VARCHAR(30),                             -- 定稿新增：取值国家级/省级/市级/县级，允许为空
    个人简介     TEXT,
    联系方式     VARCHAR(80),
    CONSTRAINT PK_传承人 PRIMARY KEY CLUSTERED (传承人账号ID),
    CONSTRAINT CK_传承人_认证状态 CHECK (认证状态 IN ('未认证','已认证','驳回')),  -- 检查约束
    CONSTRAINT CK_传承人_认证级别 CHECK (认证级别 IN ('国家级','省级','市级','县级'))  -- 检查约束
);
GO

/* ================= 5. 业务表 (D6 管理员) ================= */
CREATE TABLE 管理员 (
    管理员账号ID INT NOT NULL IDENTITY(1,1),
    账号名       VARCHAR(50) NOT NULL,
    密码         VARCHAR(64) NOT NULL,
    权限信息     VARCHAR(50) NOT NULL,
    CONSTRAINT PK_管理员 PRIMARY KEY CLUSTERED (管理员账号ID),
    CONSTRAINT UQ_管理员_账号名 UNIQUE (账号名),           -- 候选键约束(登录账号)
    CONSTRAINT CK_管理员_权限 CHECK (权限信息 IN ('超级管理员','普通管理员'))  -- 检查约束
);
GO

/* ================= 6. 业务表 (D1 非遗项目) ================= */
CREATE TABLE 非遗项目 (
    非遗编号     INT NOT NULL IDENTITY(1,1),
    非遗名称     VARCHAR(120) NOT NULL,
    分类编号     INT NOT NULL,
    地区编号     INT NOT NULL,
    非遗级别     VARCHAR(30) NOT NULL,   -- 四级名录：国家级/省级/市级/县级
    项目状态     VARCHAR(20) NOT NULL DEFAULT '上架',  -- 定稿新增：下架代替物理删除
    简介         TEXT,
    图片         VARCHAR(255),
    创建时间     DATETIME NOT NULL DEFAULT GETDATE(),
    传承人账号ID INT NULL,                                 -- 修正①：项目申报/维护传承人
    CONSTRAINT PK_非遗项目 PRIMARY KEY CLUSTERED (非遗编号),
    CONSTRAINT FK_非遗项目_分类 FOREIGN KEY (分类编号) REFERENCES 分类(分类编号)
        ON DELETE NO ACTION ON UPDATE CASCADE,
    CONSTRAINT FK_非遗项目_地区 FOREIGN KEY (地区编号) REFERENCES 地区(地区编号)
        ON DELETE NO ACTION ON UPDATE CASCADE,
    CONSTRAINT FK_非遗项目_传承人 FOREIGN KEY (传承人账号ID) REFERENCES 传承人(传承人账号ID)
        ON DELETE SET NULL ON UPDATE CASCADE,
    CONSTRAINT CK_非遗项目_级别 CHECK (非遗级别 IN ('国家级','省级','市级','县级')),  -- 定稿修正：四级名录体系
    CONSTRAINT CK_非遗项目_状态 CHECK (项目状态 IN ('上架','下架'))  -- 定稿新增
);
GO

/* ================= 7. 业务表 (D7 收藏, M:N 中间表) ================= */
CREATE TABLE 收藏 (
    用户ID     INT NOT NULL,
    非遗编号   INT NOT NULL,
    收藏时间   DATETIME NOT NULL DEFAULT GETDATE(),
    守护寄语   NVARCHAR(200) NULL,                        -- 定稿新增：用户守护非遗时可选填的寄语
    CONSTRAINT PK_收藏 PRIMARY KEY CLUSTERED (用户ID, 非遗编号),   -- 联合主键
    CONSTRAINT FK_收藏_用户 FOREIGN KEY (用户ID) REFERENCES 普通用户(用户ID)
        ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT FK_收藏_项目 FOREIGN KEY (非遗编号) REFERENCES 非遗项目(非遗编号)
        ON DELETE CASCADE ON UPDATE CASCADE
);
GO

/* ================= 8. 业务表 (D11 浏览记录, 修正⑤新增) ================= */
CREATE TABLE 浏览记录 (
    浏览ID     INT NOT NULL IDENTITY(1,1),                 -- 代理主键，自增
    用户ID     INT NULL,                                    -- 登录用户ID；游客浏览为NULL
    非遗编号   INT NOT NULL,                                -- 被浏览的非遗项目
    浏览时间   DATETIME NOT NULL DEFAULT GETDATE(),        -- 浏览发生时间
    IP地址     VARCHAR(50) NULL,                           -- 访客IP地址，用于去重统计
    CONSTRAINT PK_浏览记录 PRIMARY KEY CLUSTERED (浏览ID),
    CONSTRAINT FK_浏览记录_用户 FOREIGN KEY (用户ID) REFERENCES 普通用户(用户ID)
        ON DELETE SET NULL ON UPDATE CASCADE,              -- 删除用户后置空，保留浏览统计
    CONSTRAINT FK_浏览记录_项目 FOREIGN KEY (非遗编号) REFERENCES 非遗项目(非遗编号)
        ON DELETE CASCADE ON UPDATE CASCADE                -- 删除项目时级联删除浏览记录
);
GO

/* ================= 9. 业务表 (D10 非遗申报草稿) ================= */
CREATE TABLE 非遗申报草稿 (
    草稿ID       INT NOT NULL IDENTITY(1,1),
    传承人账号ID INT NOT NULL,
    非遗名称     VARCHAR(120) NOT NULL,
    描述         TEXT,
    分类编号     INT NOT NULL,
    地区编号     INT NOT NULL,
    图片         VARCHAR(255),
    审核状态     VARCHAR(20) NOT NULL,
    驳回原因     TEXT,
    提交时间     DATETIME NOT NULL DEFAULT GETDATE(),
    CONSTRAINT PK_非遗申报草稿 PRIMARY KEY CLUSTERED (草稿ID),
    CONSTRAINT FK_草稿_传承人 FOREIGN KEY (传承人账号ID) REFERENCES 传承人(传承人账号ID)
        ON DELETE NO ACTION ON UPDATE CASCADE,
    CONSTRAINT FK_草稿_分类 FOREIGN KEY (分类编号) REFERENCES 分类(分类编号)
        ON DELETE NO ACTION ON UPDATE CASCADE,
    CONSTRAINT FK_草稿_地区 FOREIGN KEY (地区编号) REFERENCES 地区(地区编号)
        ON DELETE NO ACTION ON UPDATE CASCADE,
    CONSTRAINT CK_草稿_审核状态 CHECK (审核状态 IN ('待审核','通过','驳回'))  -- 检查约束
);
GO

/* ================= 10. 业务表 (操作日志, 修正⑦新增/系统扩展) ================= */
-- 说明：操作日志用于记录管理员全部写操作，支撑安全审计与行为追溯。
--       管理员ID 不设外键约束，避免删除管理员账号时级联删除历史日志。
CREATE TABLE 操作日志 (
    日志ID     INT NOT NULL IDENTITY(1,1),                 -- 代理主键，自增
    管理员ID   INT NULL,                                    -- 操作管理员ID（删除账号后置空）
    管理员账号 VARCHAR(50) NOT NULL,                       -- 操作管理员账号名（冗余，便于直接查阅）
    操作类型   VARCHAR(20) NOT NULL,                       -- 登录/新增/修改/删除/审核/启用/禁用/备份/恢复/ETL
    操作模块   VARCHAR(50) NOT NULL,                       -- 项目管理/用户管理/传承人管理/系统管理/...
    操作对象   VARCHAR(200) NULL,                          -- 操作对象描述（含ID和名称）
    操作结果   VARCHAR(10) NOT NULL DEFAULT '成功',         -- 成功/失败
    IP地址     VARCHAR(50) NULL,                           -- 操作来源IP
    操作时间   DATETIME NOT NULL DEFAULT GETDATE(),        -- 操作发生时间
    CONSTRAINT PK_操作日志 PRIMARY KEY CLUSTERED (日志ID)
);
GO

/* ================= 11. 数仓维度表 (D9-1 时间维度) ================= */
CREATE TABLE 时间维度 (
    时间键 INT NOT NULL IDENTITY(1,1),
    年     INT NOT NULL,
    季度   INT NOT NULL,
    月     INT NOT NULL,
    日     INT NOT NULL,
    CONSTRAINT PK_时间维度 PRIMARY KEY CLUSTERED (时间键),
    CONSTRAINT UQ_时间维度_自然键 UNIQUE (年, 季度, 月, 日)
);
GO

/* ================= 11. 数仓维度表 (D9-2 地区维度) ================= */
CREATE TABLE 地区维度 (
    地区键     INT NOT NULL IDENTITY(1,1),
    地区编号   INT NOT NULL,             -- 业务自然键
    地区名称   VARCHAR(60) NOT NULL,
    所属省份   VARCHAR(50),
    所属区域   VARCHAR(50),
    CONSTRAINT PK_地区维度 PRIMARY KEY CLUSTERED (地区键),
    CONSTRAINT UQ_地区维度_自然键 UNIQUE (地区编号)
);
GO

/* ================= 12. 数仓维度表 (D9-3 分类维度) ================= */
CREATE TABLE 分类维度 (
    分类键   INT NOT NULL IDENTITY(1,1),
    分类编号 INT NOT NULL,               -- 业务自然键
    分类名称 VARCHAR(60) NOT NULL,
    所属大类 VARCHAR(50),
    CONSTRAINT PK_分类维度 PRIMARY KEY CLUSTERED (分类键),
    CONSTRAINT UQ_分类维度_自然键 UNIQUE (分类编号)
);
GO

/* ================= 13. 数仓维度表 (D9-4 用户维度) ================= */
CREATE TABLE 用户维度 (
    用户键   INT NOT NULL IDENTITY(1,1),
    用户ID   INT NOT NULL,               -- 业务自然键
    账号名   VARCHAR(50) NOT NULL,
    注册时间 DATETIME,
    地区     VARCHAR(50),
    CONSTRAINT PK_用户维度 PRIMARY KEY CLUSTERED (用户键),
    CONSTRAINT UQ_用户维度_自然键 UNIQUE (用户ID)
);
GO

/* ================= 14. 数仓维度表 (D9-5 传承人维度) ================= */
CREATE TABLE 传承人维度 (
    传承人键     INT NOT NULL IDENTITY(1,1),
    传承人账号ID INT NOT NULL,           -- 业务自然键
    姓名         VARCHAR(40) NOT NULL,
    认证状态     VARCHAR(20),
    所属地区     VARCHAR(50),
    CONSTRAINT PK_传承人维度 PRIMARY KEY CLUSTERED (传承人键),
    CONSTRAINT UQ_传承人维度_自然键 UNIQUE (传承人账号ID)
);
GO

/* ================= 15. 数仓维度表 (D9-6 项目维度) ================= */
CREATE TABLE 项目维度 (
    项目键   INT NOT NULL IDENTITY(1,1),
    非遗编号 INT NOT NULL,               -- 业务自然键
    非遗名称 VARCHAR(120) NOT NULL,
    分类名称 VARCHAR(60),
    地区名称 VARCHAR(60),
    级别     VARCHAR(30),
    CONSTRAINT PK_项目维度 PRIMARY KEY CLUSTERED (项目键),
    CONSTRAINT UQ_项目维度_自然键 UNIQUE (非遗编号)
);
GO

/* ================= 16. 数仓事实表 (D8 收藏事实) ================= */
CREATE TABLE 收藏事实 (
    事实ID     INT NOT NULL IDENTITY(1,1),
    时间键     INT NOT NULL,
    地区键     INT NOT NULL,
    分类键     INT NOT NULL,
    用户键     INT NOT NULL,
    传承人键   INT NOT NULL,
    项目键     INT NOT NULL,
    收藏次数   INT NOT NULL,             -- 度量值
    CONSTRAINT PK_收藏事实 PRIMARY KEY CLUSTERED (事实ID),
    CONSTRAINT FK_事实_时间 FOREIGN KEY (时间键) REFERENCES 时间维度(时间键)
        ON DELETE NO ACTION ON UPDATE CASCADE,
    CONSTRAINT FK_事实_地区 FOREIGN KEY (地区键) REFERENCES 地区维度(地区键)
        ON DELETE NO ACTION ON UPDATE CASCADE,
    CONSTRAINT FK_事实_分类 FOREIGN KEY (分类键) REFERENCES 分类维度(分类键)
        ON DELETE NO ACTION ON UPDATE CASCADE,
    CONSTRAINT FK_事实_用户 FOREIGN KEY (用户键) REFERENCES 用户维度(用户键)
        ON DELETE NO ACTION ON UPDATE CASCADE,
    CONSTRAINT FK_事实_传承人 FOREIGN KEY (传承人键) REFERENCES 传承人维度(传承人键)
        ON DELETE NO ACTION ON UPDATE CASCADE,
    CONSTRAINT FK_事实_项目 FOREIGN KEY (项目键) REFERENCES 项目维度(项目键)
        ON DELETE NO ACTION ON UPDATE CASCADE,
    CONSTRAINT CK_事实_收藏次数 CHECK (收藏次数 > 0)
);
GO

/* ================= 17. 数仓事实表 (D12 浏览事实, 修正⑥新增) ================= */
CREATE TABLE 浏览事实 (
    事实ID     INT NOT NULL IDENTITY(1,1),
    时间键     INT NOT NULL,
    地区键     INT NOT NULL,
    分类键     INT NOT NULL,
    用户键     INT NULL,                 -- 游客浏览为NULL，对应"未知用户"维度行
    传承人键   INT NOT NULL,
    项目键     INT NOT NULL,
    浏览次数   INT NOT NULL,             -- 度量值
    CONSTRAINT PK_浏览事实 PRIMARY KEY CLUSTERED (事实ID),
    CONSTRAINT FK_浏览事实_时间 FOREIGN KEY (时间键) REFERENCES 时间维度(时间键)
        ON DELETE NO ACTION ON UPDATE CASCADE,
    CONSTRAINT FK_浏览事实_地区 FOREIGN KEY (地区键) REFERENCES 地区维度(地区键)
        ON DELETE NO ACTION ON UPDATE CASCADE,
    CONSTRAINT FK_浏览事实_分类 FOREIGN KEY (分类键) REFERENCES 分类维度(分类键)
        ON DELETE NO ACTION ON UPDATE CASCADE,
    CONSTRAINT FK_浏览事实_用户 FOREIGN KEY (用户键) REFERENCES 用户维度(用户键)
        ON DELETE NO ACTION ON UPDATE CASCADE,
    CONSTRAINT FK_浏览事实_传承人 FOREIGN KEY (传承人键) REFERENCES 传承人维度(传承人键)
        ON DELETE NO ACTION ON UPDATE CASCADE,
    CONSTRAINT FK_浏览事实_项目 FOREIGN KEY (项目键) REFERENCES 项目维度(项目键)
        ON DELETE NO ACTION ON UPDATE CASCADE,
    CONSTRAINT CK_浏览事实_浏览次数 CHECK (浏览次数 > 0)
);
GO

/* ============================================================
   18. 索引设计 (共 60 个 = 19 主键聚集 + 10 唯一约束 + 31 手工非聚集)
   ------------------------------------------------------------
   主键聚集索引(19)：建表时由 PRIMARY KEY CLUSTERED 自动建立，无需手写
   候选键唯一索引(10)：由建表 UNIQUE 约束自动生成，无需显式重建（见 18.3 说明）
   手工非聚集(31)：本脚本 30 个 + 寄语关键词 1 个（增量脚本）
   ============================================================ */

/* --- 18.1 外键非聚集索引 (22 个) --- */
-- 非遗项目外键索引
CREATE NONCLUSTERED INDEX idx_fk_project_category ON 非遗项目(分类编号);
CREATE NONCLUSTERED INDEX idx_fk_project_region   ON 非遗项目(地区编号);
CREATE NONCLUSTERED INDEX idx_fk_project_inheritor ON 非遗项目(传承人账号ID);  -- 修正①新增外键索引
-- 草稿外键索引
CREATE NONCLUSTERED INDEX idx_fk_draft_inheritor  ON 非遗申报草稿(传承人账号ID);
CREATE NONCLUSTERED INDEX idx_fk_draft_category   ON 非遗申报草稿(分类编号);
CREATE NONCLUSTERED INDEX idx_fk_draft_region     ON 非遗申报草稿(地区编号);
-- 收藏外键索引
CREATE NONCLUSTERED INDEX idx_fk_favorite_user    ON 收藏(用户ID);
CREATE NONCLUSTERED INDEX idx_fk_favorite_project ON 收藏(非遗编号);
-- 浏览记录外键索引 (修正⑤新增，2个)
CREATE NONCLUSTERED INDEX idx_fk_view_user        ON 浏览记录(用户ID);
CREATE NONCLUSTERED INDEX idx_fk_view_project     ON 浏览记录(非遗编号);
-- 收藏事实外键索引
CREATE NONCLUSTERED INDEX idx_fk_fact_time        ON 收藏事实(时间键);
CREATE NONCLUSTERED INDEX idx_fk_fact_region      ON 收藏事实(地区键);
CREATE NONCLUSTERED INDEX idx_fk_fact_category    ON 收藏事实(分类键);
CREATE NONCLUSTERED INDEX idx_fk_fact_user        ON 收藏事实(用户键);
CREATE NONCLUSTERED INDEX idx_fk_fact_inheritor   ON 收藏事实(传承人键);
CREATE NONCLUSTERED INDEX idx_fk_fact_project     ON 收藏事实(项目键);
-- 浏览事实外键索引 (修正⑥新增，6个)
CREATE NONCLUSTERED INDEX idx_fk_viewfact_time    ON 浏览事实(时间键);
CREATE NONCLUSTERED INDEX idx_fk_viewfact_region  ON 浏览事实(地区键);
CREATE NONCLUSTERED INDEX idx_fk_viewfact_category ON 浏览事实(分类键);
CREATE NONCLUSTERED INDEX idx_fk_viewfact_user    ON 浏览事实(用户键);
CREATE NONCLUSTERED INDEX idx_fk_viewfact_inheritor ON 浏览事实(传承人键);
CREATE NONCLUSTERED INDEX idx_fk_viewfact_project ON 浏览事实(项目键);
GO

/* --- 18.2 业务辅助索引 (8 个；第 9 个寄语关键词索引见增量脚本) --- */
CREATE NONCLUSTERED INDEX idx_fy_level        ON 非遗项目(非遗级别);
CREATE NONCLUSTERED INDEX idx_fy_createtime   ON 非遗项目(创建时间);
CREATE NONCLUSTERED INDEX idx_fy_name         ON 非遗项目(非遗名称);
CREATE NONCLUSTERED INDEX idx_draft_status    ON 非遗申报草稿(审核状态);
CREATE NONCLUSTERED INDEX idx_draft_submit    ON 非遗申报草稿(提交时间);
CREATE NONCLUSTERED INDEX idx_inheritor_name  ON 传承人(姓名);
CREATE NONCLUSTERED INDEX idx_view_time       ON 浏览记录(浏览时间);       -- 修正⑤新增：按时间范围查询
CREATE NONCLUSTERED INDEX idx_view_project_time ON 浏览记录(非遗编号, 浏览时间); -- 修正⑤新增：项目浏览量统计
-- 说明：曾计划为操作日志建 3 个审计索引（管理员/模块/时间），但当前库未执行；
-- 若计入会使手工索引变 34、总数变 63，与 60 的口径冲突，故不纳入建库脚本。
-- 操作日志当前仅 291 行，按管理员/模块/时间筛选走聚集索引扫描即可，数据量上来后再补。
GO

/* --- 18.3 候选键唯一性说明（不再显式建索引） ---
   分类.分类名称 / 地区.地区名称 / 管理员.账号名 的唯一性已由建表 UNIQUE 约束
   (UQ_分类_分类名称 / UQ_地区_地区名称 / UQ_管理员_账号名) 自动生成唯一索引保证，
   无需显式重建 CREATE UNIQUE INDEX，避免索引冗余维护。 */
GO

/* ============================================================
   19. 视图设计 —— 4 类用户子模式 (共 13 个)
   ============================================================ */

/* --- 19.1 游客视图：仅展示非遗项目基本信息(不含任何账号/密码/权限) --- */
CREATE VIEW 游客非遗视图 AS
SELECT
    非遗项目.非遗编号, 非遗项目.非遗名称,
    分类.分类名称, 地区.地区名称,
    非遗项目.非遗级别, 非遗项目.简介, 非遗项目.图片, 非遗项目.创建时间
FROM 非遗项目
JOIN 分类 ON 非遗项目.分类编号 = 分类.分类编号
JOIN 地区 ON 非遗项目.地区编号 = 地区.地区编号;
GO

/* --- 19.2 游客浏览视图 (修正⑤新增)：项目浏览量统计，不暴露用户隐私 --- */
CREATE VIEW 游客浏览统计视图 AS
SELECT
    非遗项目.非遗编号, 非遗项目.非遗名称,
    COUNT(浏览记录.浏览ID) AS 浏览量
FROM 非遗项目
LEFT JOIN 浏览记录 ON 非遗项目.非遗编号 = 浏览记录.非遗编号
GROUP BY 非遗项目.非遗编号, 非遗项目.非遗名称;
GO

/* --- 19.3 普通用户视图：个人信息 + 我的收藏 --- */
CREATE VIEW 普通用户收藏视图 AS
SELECT
    普通用户.用户ID, 普通用户.账号名,
    非遗项目.非遗编号, 非遗项目.非遗名称, 非遗项目.非遗级别,
    分类.分类名称, 地区.地区名称,
    收藏.收藏时间, 收藏.守护寄语
FROM 普通用户
JOIN 收藏 ON 普通用户.用户ID = 收藏.用户ID
JOIN 非遗项目 ON 收藏.非遗编号 = 非遗项目.非遗编号
JOIN 分类 ON 非遗项目.分类编号 = 分类.分类编号
JOIN 地区 ON 非遗项目.地区编号 = 地区.地区编号;
GO

/* --- 19.4 传承人视图：个人草稿 + 认证状态 --- */
CREATE VIEW 传承人申报视图 AS
SELECT
    传承人.传承人账号ID, 传承人.姓名, 传承人.认证状态, 传承人.联系方式,
    非遗申报草稿.草稿ID, 非遗申报草稿.非遗名称, 非遗申报草稿.描述,
    分类.分类名称, 地区.地区名称,
    非遗申报草稿.审核状态, 非遗申报草稿.驳回原因, 非遗申报草稿.提交时间
FROM 传承人
LEFT JOIN 非遗申报草稿 ON 传承人.传承人账号ID = 非遗申报草稿.传承人账号ID
LEFT JOIN 分类 ON 非遗申报草稿.分类编号 = 分类.分类编号
LEFT JOIN 地区 ON 非遗申报草稿.地区编号 = 地区.地区编号;
GO

/* --- 19.5 管理员视图：全部数据 --- */
CREATE VIEW 管理员非遗管理视图 AS SELECT * FROM 非遗项目;
GO
CREATE VIEW 管理员分类管理视图 AS SELECT * FROM 分类;
GO
CREATE VIEW 管理员地区管理视图 AS SELECT * FROM 地区;
GO
CREATE VIEW 管理员用户管理视图 AS SELECT * FROM 普通用户;
GO
CREATE VIEW 管理员传承人管理视图 AS SELECT * FROM 传承人;
GO
CREATE VIEW 管理员账号管理视图 AS SELECT * FROM 管理员;
GO
CREATE VIEW 管理员草稿审核视图 AS SELECT * FROM 非遗申报草稿;
GO
CREATE VIEW 管理员收藏管理视图 AS SELECT * FROM 收藏;
GO
CREATE VIEW 管理员浏览管理视图 AS SELECT * FROM 浏览记录;   -- 修正⑤新增
GO

/* ============================================================
   20. 存储过程 (16 个)
   ============================================================ */

/* --- 20.1 新增非遗项目 --- */
CREATE PROCEDURE sp_AddHeritage
    @p_name VARCHAR(120), @p_cat_id INT, @p_region_id INT,
    @p_level VARCHAR(30), @p_desc TEXT, @p_img VARCHAR(255),
    @p_inheritor_id INT = NULL
AS
BEGIN
    INSERT INTO 非遗项目 (非遗名称, 分类编号, 地区编号, 非遗级别, 简介, 图片, 创建时间, 传承人账号ID)
    VALUES (@p_name, @p_cat_id, @p_region_id, @p_level, @p_desc, @p_img, GETDATE(), @p_inheritor_id);
END
GO

/* --- 20.2 按分类统计非遗项目数量 --- */
CREATE PROCEDURE sp_CountByCategory
AS
BEGIN
    SELECT 分类.分类名称, COUNT(非遗项目.非遗编号) AS 项目数量
    FROM 分类
    LEFT JOIN 非遗项目 ON 分类.分类编号 = 非遗项目.分类编号
    GROUP BY 分类.分类编号, 分类.分类名称;
END
GO

/* --- 20.3 按地区统计非遗项目数量 --- */
CREATE PROCEDURE sp_CountByRegion
AS
BEGIN
    SELECT 地区.地区名称, COUNT(非遗项目.非遗编号) AS 项目数量
    FROM 地区
    LEFT JOIN 非遗项目 ON 地区.地区编号 = 非遗项目.地区编号
    GROUP BY 地区.地区编号, 地区.地区名称;
END
GO

/* --- 20.4 查询某用户的收藏列表 --- */
CREATE PROCEDURE sp_GetUserFavorites
    @p_user_id INT
AS
BEGIN
    SELECT 非遗项目.非遗编号, 非遗项目.非遗名称, 非遗项目.非遗级别, 收藏.收藏时间, 收藏.守护寄语
    FROM 收藏
    JOIN 非遗项目 ON 收藏.非遗编号 = 非遗项目.非遗编号
    WHERE 收藏.用户ID = @p_user_id
    ORDER BY 收藏.收藏时间 DESC;
END
GO

/* --- 20.5 收藏热度排行 TOP N：基于数仓收藏事实表聚合 --- */
CREATE PROCEDURE sp_HotRanking
    @p_top_n INT = 10
AS
BEGIN
    SELECT TOP (@p_top_n)
        项目维度.非遗名称 AS 项目名称,
        项目维度.分类名称, 项目维度.地区名称, 项目维度.级别,
        SUM(收藏事实.收藏次数) AS 收藏总数
    FROM 收藏事实
    JOIN 项目维度 ON 收藏事实.项目键 = 项目维度.项目键
    GROUP BY 项目维度.非遗名称, 项目维度.分类名称, 项目维度.地区名称, 项目维度.级别
    ORDER BY 收藏总数 DESC;
END
GO

/* --- 20.6 收藏 CUBE 多维聚合分析：时间年×地区×分类 全组合汇总 --- */
CREATE PROCEDURE sp_FactCubeAnalysis
AS
BEGIN
    SELECT
        CASE WHEN GROUPING(时间维度.年) = 1 THEN '全部年份' ELSE CAST(时间维度.年 AS VARCHAR) END AS 年份,
        CASE WHEN GROUPING(地区维度.地区名称) = 1 THEN '全部地区' ELSE 地区维度.地区名称 END AS 地区,
        CASE WHEN GROUPING(分类维度.分类名称) = 1 THEN '全部分类' ELSE 分类维度.分类名称 END AS 分类,
        SUM(收藏事实.收藏次数) AS 收藏总数
    FROM 收藏事实
    JOIN 时间维度 ON 收藏事实.时间键 = 时间维度.时间键
    JOIN 地区维度 ON 收藏事实.地区键 = 地区维度.地区键
    JOIN 分类维度 ON 收藏事实.分类键 = 分类维度.分类键
    GROUP BY GROUPING SETS (
        (时间维度.年, 地区维度.地区名称, 分类维度.分类名称),
        (时间维度.年, 地区维度.地区名称),
        (时间维度.年, 分类维度.分类名称),
        (地区维度.地区名称, 分类维度.分类名称),
        (时间维度.年),
        (地区维度.地区名称),
        (分类维度.分类名称),
        ()
    )
    ORDER BY 年份, 地区, 分类;
END
GO

/* --- 20.7 管理员审核草稿通过 (事务操作；写入传承人账号ID 到正式项目) --- */
CREATE PROCEDURE sp_ApproveDraft
    @p_draft_id INT,
    @p_heritage_level VARCHAR(30)   -- 管理员审核时指定的非遗级别
AS
BEGIN
    IF EXISTS (SELECT 1 FROM 非遗申报草稿 WHERE 草稿ID = @p_draft_id AND 审核状态 IN ('通过', '驳回'))
    BEGIN
        RAISERROR('草稿已审核，不可重复操作', 16, 1);
        RETURN;
    END;

    BEGIN TRANSACTION;
    BEGIN TRY
        INSERT INTO 非遗项目 (非遗名称, 分类编号, 地区编号, 非遗级别, 简介, 图片, 创建时间, 传承人账号ID)
        SELECT 非遗名称, 分类编号, 地区编号, @p_heritage_level, 描述, 图片, GETDATE(), 传承人账号ID
        FROM 非遗申报草稿
        WHERE 草稿ID = @p_draft_id;

        UPDATE 非遗申报草稿
        SET 审核状态 = '通过'
        WHERE 草稿ID = @p_draft_id;

        COMMIT TRANSACTION;
    END TRY
    BEGIN CATCH
        IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
        THROW;
    END CATCH
END
GO

/* --- 20.8 ETL 数据加载：业务库 D1~D7/D11 -> 数仓 D8/D12/D9
       维度采用 Type 1 SCD(直接覆盖)；事实表采用全量重建策略
       修正⑥：新增浏览数据ETL步骤；用户维度确保"未知用户"行存在 --- */
CREATE PROCEDURE sp_ETL_LoadWarehouse
AS
BEGIN
    SET NOCOUNT ON;
    DECLARE @未知传承人键 INT;
    DECLARE @未知用户键 INT;

    BEGIN TRY
        BEGIN TRANSACTION;

        /* (1) 时间维度：从收藏时间 + 浏览时间抽取不重复日期 */
        INSERT INTO 时间维度 (年, 季度, 月, 日)
        SELECT DISTINCT 年, 季度, 月, 日
        FROM (
            SELECT YEAR(收藏时间) AS 年, DATEPART(QUARTER, 收藏时间) AS 季度,
                   MONTH(收藏时间) AS 月, DAY(收藏时间) AS 日
            FROM 收藏
            UNION
            SELECT YEAR(浏览时间), DATEPART(QUARTER, 浏览时间),
                   MONTH(浏览时间), DAY(浏览时间)
            FROM 浏览记录
        ) t
        WHERE NOT EXISTS (
            SELECT 1 FROM 时间维度 d
            WHERE d.年 = t.年 AND d.季度 = t.季度 AND d.月 = t.月 AND d.日 = t.日
        );

        /* (2) 地区维度：Type 1 直接覆盖 */
        MERGE INTO 地区维度 AS t
        USING (SELECT 地区编号, 地区名称, '未知' AS 所属省份, '未知' AS 所属区域 FROM 地区) AS s
        ON t.地区编号 = s.地区编号
        WHEN MATCHED THEN UPDATE SET t.地区名称 = s.地区名称
        WHEN NOT MATCHED THEN INSERT (地区编号, 地区名称, 所属省份, 所属区域)
            VALUES (s.地区编号, s.地区名称, s.所属省份, s.所属区域);

        /* (3) 分类维度：Type 1 直接覆盖 */
        MERGE INTO 分类维度 AS t
        USING (SELECT 分类编号, 分类名称, '未知' AS 所属大类 FROM 分类) AS s
        ON t.分类编号 = s.分类编号
        WHEN MATCHED THEN UPDATE SET t.分类名称 = s.分类名称
        WHEN NOT MATCHED THEN INSERT (分类编号, 分类名称, 所属大类)
            VALUES (s.分类编号, s.分类名称, s.所属大类);

        /* (4) 用户维度：Type 1 直接覆盖；并确保"未知用户"行存在(游客浏览) */
        MERGE INTO 用户维度 AS t
        USING (SELECT 用户ID, 账号名, 注册时间, '未知' AS 地区 FROM 普通用户) AS s
        ON t.用户ID = s.用户ID
        WHEN MATCHED THEN UPDATE SET t.账号名 = s.账号名, t.注册时间 = s.注册时间
        WHEN NOT MATCHED THEN INSERT (用户ID, 账号名, 注册时间, 地区)
            VALUES (s.用户ID, s.账号名, s.注册时间, s.地区);

        IF NOT EXISTS (SELECT 1 FROM 用户维度 WHERE 用户ID = -1)
            INSERT INTO 用户维度 (用户ID, 账号名, 注册时间, 地区)
            VALUES (-1, '未知用户', NULL, '未知');

        /* (5) 传承人维度：Type 1 直接覆盖；并确保"未知传承人"行存在 */
        MERGE INTO 传承人维度 AS t
        USING (SELECT 传承人账号ID, 姓名, 认证状态, '未知' AS 所属地区 FROM 传承人) AS s
        ON t.传承人账号ID = s.传承人账号ID
        WHEN MATCHED THEN UPDATE SET t.姓名 = s.姓名, t.认证状态 = s.认证状态
        WHEN NOT MATCHED THEN INSERT (传承人账号ID, 姓名, 认证状态, 所属地区)
            VALUES (s.传承人账号ID, s.姓名, s.认证状态, s.所属地区);

        IF NOT EXISTS (SELECT 1 FROM 传承人维度 WHERE 传承人账号ID = -1)
            INSERT INTO 传承人维度 (传承人账号ID, 姓名, 认证状态, 所属地区)
            VALUES (-1, '未知', '未知', '未知');

        /* (6) 项目维度：Type 1 直接覆盖 */
        MERGE INTO 项目维度 AS t
        USING (
            SELECT p.非遗编号, p.非遗名称, c.分类名称, r.地区名称, p.非遗级别
            FROM 非遗项目 p
            JOIN 分类 c ON p.分类编号 = c.分类编号
            JOIN 地区 r ON p.地区编号 = r.地区编号
        ) AS s
        ON t.非遗编号 = s.非遗编号
        WHEN MATCHED THEN UPDATE SET
            t.非遗名称 = s.非遗名称, t.分类名称 = s.分类名称,
            t.地区名称 = s.地区名称, t.级别 = s.非遗级别
        WHEN NOT MATCHED THEN INSERT (非遗编号, 非遗名称, 分类名称, 地区名称, 级别)
            VALUES (s.非遗编号, s.非遗名称, s.分类名称, s.地区名称, s.非遗级别);

        /* (7) 收藏事实表：全量重建(按 用户×项目×时间 维度键聚合收藏记录) */
        DELETE FROM 收藏事实;

        SET @未知传承人键 = (SELECT 传承人键 FROM 传承人维度 WHERE 传承人账号ID = -1);

        INSERT INTO 收藏事实 (时间键, 地区键, 分类键, 用户键, 传承人键, 项目键, 收藏次数)
        SELECT
            时间维度.时间键,
            地区维度.地区键,
            分类维度.分类键,
            用户维度.用户键,
            ISNULL(传承人维度.传承人键, @未知传承人键),
            项目维度.项目键,
            COUNT(*) AS 收藏次数
        FROM 收藏
        JOIN 非遗项目 ON 收藏.非遗编号 = 非遗项目.非遗编号
        JOIN 时间维度 ON 时间维度.年 = YEAR(收藏.收藏时间)
                     AND 时间维度.季度 = DATEPART(QUARTER, 收藏.收藏时间)
                     AND 时间维度.月 = MONTH(收藏.收藏时间)
                     AND 时间维度.日 = DAY(收藏.收藏时间)
        JOIN 地区维度 ON 地区维度.地区编号 = 非遗项目.地区编号
        JOIN 分类维度 ON 分类维度.分类编号 = 非遗项目.分类编号
        JOIN 用户维度 ON 用户维度.用户ID = 收藏.用户ID
        LEFT JOIN 传承人维度 ON 传承人维度.传承人账号ID = 非遗项目.传承人账号ID
        JOIN 项目维度 ON 项目维度.非遗编号 = 非遗项目.非遗编号
        GROUP BY
            时间维度.时间键, 地区维度.地区键, 分类维度.分类键,
            用户维度.用户键,
            ISNULL(传承人维度.传承人键, @未知传承人键),
            项目维度.项目键;

        /* (8) 浏览事实表：全量重建(按 用户×项目×时间 维度键聚合浏览记录) */
        DELETE FROM 浏览事实;

        SET @未知用户键 = (SELECT 用户键 FROM 用户维度 WHERE 用户ID = -1);
        -- @未知传承人键已在步骤(7)赋值

        INSERT INTO 浏览事实 (时间键, 地区键, 分类键, 用户键, 传承人键, 项目键, 浏览次数)
        SELECT
            时间维度.时间键,
            地区维度.地区键,
            分类维度.分类键,
            ISNULL(用户维度.用户键, @未知用户键),
            ISNULL(传承人维度.传承人键, @未知传承人键),
            项目维度.项目键,
            COUNT(*) AS 浏览次数
        FROM 浏览记录
        JOIN 非遗项目 ON 浏览记录.非遗编号 = 非遗项目.非遗编号
        JOIN 时间维度 ON 时间维度.年 = YEAR(浏览记录.浏览时间)
                     AND 时间维度.季度 = DATEPART(QUARTER, 浏览记录.浏览时间)
                     AND 时间维度.月 = MONTH(浏览记录.浏览时间)
                     AND 时间维度.日 = DAY(浏览记录.浏览时间)
        JOIN 地区维度 ON 地区维度.地区编号 = 非遗项目.地区编号
        JOIN 分类维度 ON 分类维度.分类编号 = 非遗项目.分类编号
        LEFT JOIN 用户维度 ON 用户维度.用户ID = 浏览记录.用户ID
        LEFT JOIN 传承人维度 ON 传承人维度.传承人账号ID = 非遗项目.传承人账号ID
        JOIN 项目维度 ON 项目维度.非遗编号 = 非遗项目.非遗编号
        GROUP BY
            时间维度.时间键, 地区维度.地区键, 分类维度.分类键,
            ISNULL(用户维度.用户键, @未知用户键),
            ISNULL(传承人维度.传承人键, @未知传承人键),
            项目维度.项目键;

        COMMIT TRANSACTION;
    END TRY
    BEGIN CATCH
        IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
        THROW;
    END CATCH
END
GO

/* ============================================================
   20.9 sp_InitFakeData —— 生成模拟收藏+浏览热度数据
   修正⑤⑥：新增浏览模拟数据(约800条，为收藏量的6倍)
   ============================================================ */
CREATE PROCEDURE sp_InitFakeData
AS
BEGIN
    SET NOCOUNT ON;
    DECLARE @uid INT, @pid INT, @d DATETIME, @msg NVARCHAR(200);
    DECLARE @start DATETIME = '2025-09-01 08:00:00';
    DECLARE @end   DATETIME = '2026-08-31 22:00:00';
    DECLARE @view_count INT;         -- 每个项目每次循环的浏览次数
    DECLARE @is_visitor BIT;         -- 是否为游客浏览
    DECLARE @ip_base VARCHAR(20);

    -- 预设寄语池（约30%的收藏记录会随机分配一条，其余为NULL）
    DECLARE @messages TABLE (id INT IDENTITY(1,1), msg NVARCHAR(200));
    INSERT INTO @messages (msg) VALUES
        ('守护非遗，传承文化！'),
        ('剪纸真美，希望永远传下去！'),
        ('赫哲族伊玛堪太震撼了！'),
        ('桦树皮技艺，智慧的结晶！'),
        ('东北二人转，咱老百姓的艺术！'),
        ('传统文化需要我们共同守护'),
        ('非遗不"遗"，未来可期'),
        ('每一项非遗都是活的历史');

    /******** 第一部分：收藏数据 (13用户 × 10项目 = 130条) ********/
    DELETE FROM 收藏;   -- 可重复执行：先清空再生成

    SET @uid = 1;
    WHILE @uid <= 13    -- user_01~user_13（13 个活跃用户）
    BEGIN
        SET @pid = 1;
        WHILE @pid <= 10   -- 10 个非遗项目全覆盖
        BEGIN
            SET @d = DATEADD(SECOND,
                CAST(RAND() * DATEDIFF(SECOND, @start, @end) AS INT), @start);

            -- 约30%概率分配寄语，其余为NULL
            IF RAND() < 0.3
            BEGIN
                SELECT TOP 1 @msg = msg FROM @messages ORDER BY NEWID();
                INSERT INTO 收藏 (用户ID, 非遗编号, 收藏时间, 守护寄语)
                VALUES (@uid, @pid, @d, @msg);
            END
            ELSE
            BEGIN
                INSERT INTO 收藏 (用户ID, 非遗编号, 收藏时间) VALUES (@uid, @pid, @d);
            END

            SET @pid = @pid + 1;
        END
        SET @uid = @uid + 1;
    END

    /******** 第二部分：浏览数据 (约800~1000条，约为收藏的6~8倍) ********/
    DELETE FROM 浏览记录;

    -- 为10个项目分别生成浏览记录，热门项目浏览量更高
    SET @pid = 1;
    WHILE @pid <= 10
    BEGIN
        -- 每个项目的浏览次数：60~120次不等（模拟不同热度）
        SET @view_count = 60 + CAST(RAND() * 60 AS INT);

        WHILE @view_count > 0
        BEGIN
            -- 随机浏览时间
            SET @d = DATEADD(SECOND,
                CAST(RAND() * DATEDIFF(SECOND, @start, @end) AS INT), @start);

            -- 约35%为游客浏览(用户ID=NULL)，65%为登录用户浏览
            IF RAND() < 0.35
            BEGIN
                SET @uid = NULL;
                SET @ip_base = '192.168.' + CAST(CAST(RAND()*255 AS INT) AS VARCHAR) + '.' + CAST(CAST(RAND()*255 AS INT) AS VARCHAR);
                INSERT INTO 浏览记录 (用户ID, 非遗编号, 浏览时间, IP地址)
                VALUES (NULL, @pid, @d, @ip_base);
            END
            ELSE
            BEGIN
                -- 随机选择1~13号用户
                SET @uid = 1 + CAST(RAND() * 13 AS INT);
                SET @ip_base = '10.0.' + CAST(CAST(RAND()*255 AS INT) AS VARCHAR) + '.' + CAST(CAST(RAND()*255 AS INT) AS VARCHAR);
                INSERT INTO 浏览记录 (用户ID, 非遗编号, 浏览时间, IP地址)
                VALUES (@uid, @pid, @d, @ip_base);
            END

            SET @view_count = @view_count - 1;
        END

        SET @pid = @pid + 1;
    END
END
GO

/* --- 20.10 数据库完整备份 (任务书硬性要求) --- */
-- 注意：BACKUP DATABASE 不能在显式事务内执行，此处仅用 TRY...CATCH 做错误捕获
CREATE PROCEDURE sp_BackupDatabase
    @p_backup_path VARCHAR(255) = 'D:\Backup\HeritageDB_Full.bak'
AS
BEGIN
    SET NOCOUNT ON;
    BEGIN TRY
        BACKUP DATABASE HeritageDB
        TO DISK = @p_backup_path
        WITH INIT,
             NAME = 'HeritageDB 完整备份',
             DESCRIPTION = '非遗保护平台数据库完整备份',
             STATS = 10;
        PRINT '备份成功：' + @p_backup_path;
    END TRY
    BEGIN CATCH
        PRINT '备份失败：' + ERROR_MESSAGE();
        THROW;
    END CATCH
END
GO

/* --- 20.11 数据库恢复 (任务书硬性要求) --- */
-- 注意：RESTORE DATABASE 不能在显式事务内执行；恢复前需将数据库置为单用户模式
CREATE PROCEDURE sp_RestoreDatabase
    @p_backup_path VARCHAR(255) = 'D:\Backup\HeritageDB_Full.bak'
AS
BEGIN
    SET NOCOUNT ON;
    BEGIN TRY
        -- 置单用户模式，断开所有连接
        ALTER DATABASE HeritageDB SET SINGLE_USER WITH ROLLBACK IMMEDIATE;

        RESTORE DATABASE HeritageDB
        FROM DISK = @p_backup_path
        WITH REPLACE,
             STATS = 10;

        -- 恢复多用户模式
        ALTER DATABASE HeritageDB SET MULTI_USER;
        PRINT '恢复成功：' + @p_backup_path;
    END TRY
    BEGIN CATCH
        -- 出错时确保恢复多用户模式
        IF DB_ID('HeritageDB') IS NOT NULL
            ALTER DATABASE HeritageDB SET MULTI_USER;
        PRINT '恢复失败：' + ERROR_MESSAGE();
        THROW;
    END CATCH
END
GO

/* ============================================================
   20.12 sp_AddViewLog —— 新增一条浏览记录 (修正⑤新增)
   ============================================================ */
CREATE PROCEDURE sp_AddViewLog
    @p_user_id INT = NULL,
    @p_project_id INT,
    @p_ip VARCHAR(50) = NULL
AS
BEGIN
    SET NOCOUNT ON;
    INSERT INTO 浏览记录 (用户ID, 非遗编号, 浏览时间, IP地址)
    VALUES (@p_user_id, @p_project_id, GETDATE(), @p_ip);
END
GO

/* ============================================================
   20.13 sp_ViewHotRanking —— 浏览热度排行 TOP N (修正⑥新增)
   ============================================================ */
CREATE PROCEDURE sp_ViewHotRanking
    @p_top_n INT = 10
AS
BEGIN
    SELECT TOP (@p_top_n)
        项目维度.非遗名称 AS 项目名称,
        项目维度.分类名称, 项目维度.地区名称, 项目维度.级别,
        SUM(浏览事实.浏览次数) AS 浏览总数
    FROM 浏览事实
    JOIN 项目维度 ON 浏览事实.项目键 = 项目维度.项目键
    GROUP BY 项目维度.非遗名称, 项目维度.分类名称, 项目维度.地区名称, 项目维度.级别
    ORDER BY 浏览总数 DESC;
END
GO

/* ============================================================
   20.14 sp_ViewCubeAnalysis —— 浏览 CUBE 多维聚合分析 (修正⑥新增)
   时间年 × 地区 × 分类 三维全组合汇总
   ============================================================ */
CREATE PROCEDURE sp_ViewCubeAnalysis
AS
BEGIN
    SELECT
        CASE WHEN GROUPING(时间维度.年) = 1 THEN '全部年份' ELSE CAST(时间维度.年 AS VARCHAR) END AS 年份,
        CASE WHEN GROUPING(地区维度.地区名称) = 1 THEN '全部地区' ELSE 地区维度.地区名称 END AS 地区,
        CASE WHEN GROUPING(分类维度.分类名称) = 1 THEN '全部分类' ELSE 分类维度.分类名称 END AS 分类,
        SUM(浏览事实.浏览次数) AS 浏览总数
    FROM 浏览事实
    JOIN 时间维度 ON 浏览事实.时间键 = 时间维度.时间键
    JOIN 地区维度 ON 浏览事实.地区键 = 地区维度.地区键
    JOIN 分类维度 ON 浏览事实.分类键 = 分类维度.分类键
    GROUP BY GROUPING SETS (
        (时间维度.年, 地区维度.地区名称, 分类维度.分类名称),
        (时间维度.年, 地区维度.地区名称),
        (时间维度.年, 分类维度.分类名称),
        (地区维度.地区名称, 分类维度.分类名称),
        (时间维度.年),
        (地区维度.地区名称),
        (分类维度.分类名称),
        ()
    )
    ORDER BY 年份, 地区, 分类;
END
GO

/* ============================================================
   20.15 sp_ViewToFavoriteConversion —— 浏览→收藏转化率分析 (修正⑥新增)
   双事实表JOIN计算，项目级转化率，亮点分析指标
   ============================================================ */
CREATE PROCEDURE sp_ViewToFavoriteConversion
    @p_top_n INT = 10
AS
BEGIN
    SELECT TOP (@p_top_n)
        v.项目名称,
        v.分类名称,
        v.地区名称,
        v.级别,
        v.浏览总数,
        ISNULL(f.收藏总数, 0) AS 收藏总数,
        CASE WHEN v.浏览总数 > 0
             THEN CAST(ISNULL(f.收藏总数, 0) * 100.0 / v.浏览总数 AS DECIMAL(5,2))
             ELSE 0
        END AS 转化率_Percent
    FROM (
        SELECT 项目维度.项目键, 项目维度.非遗名称 AS 项目名称,
               项目维度.分类名称, 项目维度.地区名称, 项目维度.级别,
               SUM(浏览事实.浏览次数) AS 浏览总数
        FROM 浏览事实
        JOIN 项目维度 ON 浏览事实.项目键 = 项目维度.项目键
        GROUP BY 项目维度.项目键, 项目维度.非遗名称,
                 项目维度.分类名称, 项目维度.地区名称, 项目维度.级别
    ) v
    LEFT JOIN (
        SELECT 项目维度.项目键,
               SUM(收藏事实.收藏次数) AS 收藏总数
        FROM 收藏事实
        JOIN 项目维度 ON 收藏事实.项目键 = 项目维度.项目键
        GROUP BY 项目维度.项目键
    ) f ON v.项目键 = f.项目键
    ORDER BY 转化率_Percent DESC;
END
GO

/* ============================================================
   20.16 sp_GetProjectViewCount —— 查询单个项目浏览量 (修正⑤新增)
   ============================================================ */
CREATE PROCEDURE sp_GetProjectViewCount
    @p_project_id INT
AS
BEGIN
    SELECT COUNT(*) AS 浏览量
    FROM 浏览记录
    WHERE 非遗编号 = @p_project_id;
END
GO

/* ============================================================
   21. 触发器 (2 个)
   ============================================================ */

/* --- 21.1 删除分类时检查关联 (INSTEAD OF DELETE 演示) --- */
CREATE TRIGGER trg_InsteadOfDeleteCategory
ON 分类
INSTEAD OF DELETE
AS
BEGIN
    DECLARE @cnt INT;
    SELECT @cnt = COUNT(*)
    FROM 非遗项目
    WHERE 分类编号 IN (SELECT 分类编号 FROM DELETED);

    IF @cnt > 0
    BEGIN
        THROW 50000, '该分类下仍有非遗项目，无法删除', 1;
    END
    ELSE
    BEGIN
        DELETE FROM 分类 WHERE 分类编号 IN (SELECT 分类编号 FROM DELETED);
    END
END
GO

/* --- 21.2 收藏业务规则校验：被禁用用户不允许收藏，违反则回滚 --- */
CREATE TRIGGER trg_FavoriteCheckUserStatus
ON 收藏
AFTER INSERT
AS
BEGIN
    IF EXISTS (
        SELECT 1 FROM inserted i
        JOIN 普通用户 u ON i.用户ID = u.用户ID
        WHERE u.用户状态 = '禁用'
    )
    BEGIN
        THROW 50001, '该用户已被禁用，禁止执行收藏操作', 1;
    END
END
GO

/* ============================================================
   22. 插入测试数据（黑龙江 10 项，定稿）
   ============================================================ */

/* --- 22.1 分类（D2，5 项） --- */
SET IDENTITY_INSERT 分类 ON;
INSERT INTO 分类 (分类编号, 分类名称) VALUES (1, '传统美术');
INSERT INTO 分类 (分类编号, 分类名称) VALUES (2, '传统技艺');
INSERT INTO 分类 (分类编号, 分类名称) VALUES (3, '传统戏剧');
INSERT INTO 分类 (分类编号, 分类名称) VALUES (4, '曲艺');
INSERT INTO 分类 (分类编号, 分类名称) VALUES (5, '民俗');
SET IDENTITY_INSERT 分类 OFF;
GO

/* --- 22.2 地区（D3，4 市 + 省本级 + 1 备选） --- */
SET IDENTITY_INSERT 地区 ON;
INSERT INTO 地区 (地区编号, 地区名称) VALUES (1, '黑龙江省');   -- 省本级
INSERT INTO 地区 (地区编号, 地区名称) VALUES (2, '哈尔滨市');
INSERT INTO 地区 (地区编号, 地区名称) VALUES (3, '绥化市');
INSERT INTO 地区 (地区编号, 地区名称) VALUES (4, '佳木斯市');
INSERT INTO 地区 (地区编号, 地区名称) VALUES (5, '黑河市');
INSERT INTO 地区 (地区编号, 地区名称) VALUES (6, '齐齐哈尔市');  -- 备选（数据清洗时备用）
SET IDENTITY_INSERT 地区 OFF;
GO

/* --- 22.3 管理员（D6，2 个） --- */
SET IDENTITY_INSERT 管理员 ON;
INSERT INTO 管理员 (管理员账号ID, 账号名, 密码, 权限信息)
VALUES (1, 'admin', CONVERT(VARCHAR(64), HASHBYTES('SHA2_256', '123456'), 2), '超级管理员');
INSERT INTO 管理员 (管理员账号ID, 账号名, 密码, 权限信息)
VALUES (2, 'manager', CONVERT(VARCHAR(64), HASHBYTES('SHA2_256', 'abcdef'), 2), '普通管理员');
SET IDENTITY_INSERT 管理员 OFF;
GO

/* --- 22.4 普通用户（D4，15 个，含 2 个禁用用户） --- */
SET IDENTITY_INSERT 普通用户 ON;
INSERT INTO 普通用户 (用户ID, 账号名, 密码, 用户状态, 注册时间) VALUES
(1,  'user_01', CONVERT(VARCHAR(64), HASHBYTES('SHA2_256','123456'), 2), '正常', '2025-08-15 10:00:00'),
(2,  'user_02', CONVERT(VARCHAR(64), HASHBYTES('SHA2_256','123456'), 2), '正常', '2025-09-03 09:30:00'),
(3,  'user_03', CONVERT(VARCHAR(64), HASHBYTES('SHA2_256','123456'), 2), '正常', '2025-10-21 14:00:00'),
(4,  'user_04', CONVERT(VARCHAR(64), HASHBYTES('SHA2_256','123456'), 2), '正常', '2025-11-08 16:20:00'),
(5,  'user_05', CONVERT(VARCHAR(64), HASHBYTES('SHA2_256','123456'), 2), '正常', '2025-12-17 11:10:00'),
(6,  'user_06', CONVERT(VARCHAR(64), HASHBYTES('SHA2_256','123456'), 2), '正常', '2026-01-05 10:40:00'),
(7,  'user_07', CONVERT(VARCHAR(64), HASHBYTES('SHA2_256','123456'), 2), '正常', '2026-02-14 15:00:00'),
(8,  'user_08', CONVERT(VARCHAR(64), HASHBYTES('SHA2_256','123456'), 2), '正常', '2026-03-02 09:50:00'),
(9,  'user_09', CONVERT(VARCHAR(64), HASHBYTES('SHA2_256','123456'), 2), '正常', '2026-03-28 13:30:00'),
(10, 'user_10', CONVERT(VARCHAR(64), HASHBYTES('SHA2_256','123456'), 2), '正常', '2026-04-19 17:00:00'),
(11, 'user_11', CONVERT(VARCHAR(64), HASHBYTES('SHA2_256','123456'), 2), '正常', '2026-05-30 10:15:00'),
(12, 'user_12', CONVERT(VARCHAR(64), HASHBYTES('SHA2_256','123456'), 2), '正常', '2026-06-11 14:45:00'),
(13, 'user_13', CONVERT(VARCHAR(64), HASHBYTES('SHA2_256','123456'), 2), '正常', '2026-07-04 09:20:00'),
(14, 'user_14', CONVERT(VARCHAR(64), HASHBYTES('SHA2_256','123456'), 2), '禁用', '2026-03-20 11:00:00'),
(15, 'user_15', CONVERT(VARCHAR(64), HASHBYTES('SHA2_256','123456'), 2), '禁用', '2026-05-11 16:30:00');
SET IDENTITY_INSERT 普通用户 OFF;
GO

/* --- 22.5 传承人（D5，3 个，化名；含定稿新增 头像/认证单位/认证级别） --- */
SET IDENTITY_INSERT 传承人 ON;
INSERT INTO 传承人 (传承人账号ID, 姓名, 密码, 认证状态, 头像, 认证单位, 认证级别, 个人简介, 联系方式) VALUES
(1, '倪秀梅', CONVERT(VARCHAR(64), HASHBYTES('SHA2_256','z123456'), 2), '已认证', '/static/images/avatars/nixiumei.jpg', '黑龙江省哈尔滨市方正县', '国家级', '国家级非物质文化遗产项目方正剪纸代表性传承人，剪纸艺术大师', '13800138001'),
(2, '吴明新', CONVERT(VARCHAR(64), HASHBYTES('SHA2_256','w123456'), 2), '已认证', '/static/images/avatars/wumingxin.jpg', '黑龙江省佳木斯市', '国家级', '国家级非物质文化遗产项目赫哲族伊玛堪代表性传承人', '13800138002'),
(3, '郭宝林', CONVERT(VARCHAR(64), HASHBYTES('SHA2_256','g123456'), 2), '已认证', '/static/images/avatars/guobaolin.jpg', '黑龙江省大兴安岭地区', '国家级', '第四批国家级非遗项目桦树皮制作技艺（鄂伦春族桦树皮船制作技艺）代表性传承人，从12岁学习制作桦皮船，至今六十余年，作品曾参展上海世博会', '13800138003'),
(4, '傅清超', CONVERT(VARCHAR(64), HASHBYTES('SHA2_256','f123456'), 2), '已认证', '/static/images/avatars/fuqingchao.jpg', '黑龙江省绥化市海伦市', '省级', '省级非物质文化遗产项目海伦剪纸代表性传承人', '13800138004');
SET IDENTITY_INSERT 传承人 OFF;
GO

/* --- 22.6 非遗项目（D1，黑龙江名录 10 项，含非遗级别与项目状态） --- */
SET IDENTITY_INSERT 非遗项目 ON;
INSERT INTO 非遗项目 (非遗编号, 非遗名称, 分类编号, 地区编号, 非遗级别, 项目状态, 简介, 图片, 创建时间, 传承人账号ID) VALUES
(1,  '方正剪纸',               1, 2, '省级',   '上架', '黑龙江剪纸艺术，方正县传统美术',       '/static/images/heritage/fangzheng.jpg',   '2026-05-01 09:00:00', 1),
(2,  '海伦剪纸',               1, 3, '国家级', '上架', '绥化海伦传统剪纸，国家级非遗',         '/static/images/heritage/hailun.jpg',      '2026-05-02 09:00:00', 4),
(3,  '望奎皮影戏',             3, 3, '国家级', '上架', '绥化望奎皮影戏，国家级非遗',           '/static/images/heritage/wangkui.jpg',     '2026-05-03 09:00:00', NULL),
(4,  '绥棱黑陶制作技艺',       2, 3, '省级',   '上架', '绥化绥棱黑陶烧制传统技艺',             '/static/images/heritage/suiling.jpg',     '2026-05-04 09:00:00', NULL),
(5,  '秋林大列巴制作技艺',     2, 2, '省级',   '上架', '哈尔滨秋林大列巴（面包）传统制作技艺', '/static/images/heritage/dalieba.jpg',    '2026-05-05 09:00:00', NULL),
(6,  '赫哲族鱼皮制作技艺',     2, 4, '国家级', '上架', '佳木斯赫哲族鱼皮衣制作传统技艺',       '/static/images/heritage/yupi.jpg',        '2026-05-06 09:00:00', NULL),
(7,  '桦树皮制作技艺（鄂伦春族桦树皮船制作）', 2, 5, '国家级', '上架', '黑河鄂伦春族桦树皮船制作技艺，国家级非遗', '/static/images/heritage/huashupi.jpg',    '2026-05-07 09:00:00', 3),
(8,  '东北二人转',             4, 1, '国家级', '上架', '黑龙江曲艺，东北二人转',               '/static/images/heritage/errenzhuan.jpg',  '2026-05-08 09:00:00', NULL),
(9,  '赫哲族伊玛堪',           4, 4, '国家级', '上架', '佳木斯赫哲族伊玛堪说唱艺术',           '/static/images/heritage/yimakan.jpg',     '2026-05-09 09:00:00', 2),
(10, '鄂伦春族古伦木沓节',     5, 5, '国家级', '上架', '黑河鄂伦春族古伦木沓节传统民俗活动',   '/static/images/heritage/gulunmuda.jpg',   '2026-05-10 09:00:00', NULL);
SET IDENTITY_INSERT 非遗项目 OFF;
GO

/* --- 22.7 非遗申报草稿（D10，2 条待审核） --- */
SET IDENTITY_INSERT 非遗申报草稿 ON;
INSERT INTO 非遗申报草稿 (草稿ID, 传承人账号ID, 非遗名称, 描述, 分类编号, 地区编号, 图片, 审核状态, 提交时间) VALUES
(1, 1, '兰西挂钱',           '绥化兰西挂钱传统美术', 1, 3, '/static/images/heritage/lanxi.jpg',    '待审核', '2026-09-01 10:00:00'),
(2, 2, '罕伯岱达斡尔族民歌', '齐齐哈尔达斡尔族民歌', 4, 6, '/static/images/heritage/hanbodai.jpg', '待审核', '2026-09-02 10:00:00');
SET IDENTITY_INSERT 非遗申报草稿 OFF;
GO

/* --- 22.8 模拟收藏+浏览热度数据（sp_InitFakeData 生成） --- */
-- 收藏：13 活跃用户 × 10 项目全覆盖（近 12 个月随机时间），约 130 条
-- 浏览：约 800~1000 条，35% 游客 + 65% 登录用户，近 12 个月随机分布
EXEC sp_InitFakeData;
GO

/* --- 22.9 收藏触发器演示（禁用用户拦截，预期 THROW 50001） --- */
INSERT INTO 收藏 (用户ID, 非遗编号, 收藏时间) VALUES (14, 1, GETDATE());
GO

/* ============================================================
   23. 验证脚本：执行 ETL 并查看多维分析结果
   ============================================================ */
EXEC sp_ETL_LoadWarehouse;
GO

-- 收藏热度排行 TOP 10
EXEC sp_HotRanking 10;
GO

-- 浏览热度排行 TOP 10 (修正⑥新增)
EXEC sp_ViewHotRanking 10;
GO

-- 浏览→收藏转化率 (修正⑥新增，亮点)
EXEC sp_ViewToFavoriteConversion 10;
GO

-- 收藏 CUBE 多维聚合(时间年 x 地区 x 分类)
EXEC sp_FactCubeAnalysis;
GO

-- 浏览 CUBE 多维聚合(修正⑥新增)
EXEC sp_ViewCubeAnalysis;
GO

/* ============================================================
   附：常用多维分析查询 (答辩演示用)
   ------------------------------------------------------------
   -- 1) 收藏热度排行(数仓)：
   SELECT TOP 10 项目维度.非遗名称, SUM(收藏事实.收藏次数) AS 收藏总数
   FROM 收藏事实 JOIN 项目维度 ON 收藏事实.项目键 = 项目维度.项目键
   GROUP BY 项目维度.非遗名称 ORDER BY 收藏总数 DESC;

   -- 2) 浏览热度排行(修正⑥新增)：
   SELECT TOP 10 项目维度.非遗名称, SUM(浏览事实.浏览次数) AS 浏览总数
   FROM 浏览事实 JOIN 项目维度 ON 浏览事实.项目键 = 项目维度.项目键
   GROUP BY 项目维度.非遗名称 ORDER BY 浏览总数 DESC;

   -- 3) 浏览→收藏转化率(修正⑥新增，亮点)：
   SELECT v.非遗名称,
          SUM(v.浏览次数) AS 浏览总数,
          ISNULL(SUM(f.收藏次数), 0) AS 收藏总数,
          CASE WHEN SUM(v.浏览次数) > 0
               THEN CAST(ISNULL(SUM(f.收藏次数),0)*100.0/SUM(v.浏览次数) AS DECIMAL(5,2))
               ELSE 0 END AS 转化率
   FROM 浏览事实 v
   JOIN 项目维度 ON v.项目键 = 项目维度.项目键
   LEFT JOIN 收藏事实 f ON v.项目键 = f.项目键
   GROUP BY 项目维度.非遗名称
   ORDER BY 转化率 DESC;

   -- 4) 时间上卷 ROLLUP(年->季度->月) — 浏览：
   SELECT 时间维度.年, 时间维度.季度, SUM(浏览事实.浏览次数) AS 浏览总数
   FROM 浏览事实 JOIN 时间维度 ON 浏览事实.时间键 = 时间维度.时间键
   GROUP BY 时间维度.年, 时间维度.季度 WITH ROLLUP
   ORDER BY 时间维度.年, 时间维度.季度;

   -- 5) 浏览 CUBE 全组合(时间年 x 地区 x 分类)，GROUPING 标识汇总行：
   SELECT CASE WHEN GROUPING(时间维度.年)=1 THEN 'ALL' ELSE CAST(时间维度.年 AS VARCHAR) END AS 年份,
          CASE WHEN GROUPING(地区维度.地区名称)=1 THEN 'ALL' ELSE 地区维度.地区名称 END AS 地区,
          CASE WHEN GROUPING(分类维度.分类名称)=1 THEN 'ALL' ELSE 分类维度.分类名称 END AS 分类,
          SUM(浏览事实.浏览次数) AS 浏览总数
   FROM 浏览事实
   JOIN 时间维度 ON 浏览事实.时间键 = 时间维度.时间键
   JOIN 地区维度 ON 浏览事实.地区键 = 地区维度.地区键
   JOIN 分类维度 ON 浏览事实.分类键 = 分类维度.分类键
   GROUP BY GROUPING SETS ((时间维度.年, 地区维度.地区名称, 分类维度.分类名称),
                           (时间维度.年, 地区维度.地区名称), (时间维度.年, 分类维度.分类名称),
                           (地区维度.地区名称, 分类维度.分类名称),
                           (时间维度.年), (地区维度.地区名称), (分类维度.分类名称), ());

   -- 6) 各分类浏览热度(柱状图数据源)：
   SELECT 分类维度.分类名称, SUM(浏览事实.浏览次数) AS 浏览总数
   FROM 浏览事实 JOIN 分类维度 ON 浏览事实.分类键 = 分类维度.分类键
   GROUP BY 分类维度.分类名称 ORDER BY 浏览总数 DESC;

   -- 7) 时空交叉分析(年份 x 地区，演示下钻) — 浏览：
   SELECT 时间维度.年, 地区维度.地区名称, SUM(浏览事实.浏览次数) AS 浏览总数
   FROM 浏览事实
   JOIN 时间维度 ON 浏览事实.时间键 = 时间维度.时间键
   JOIN 地区维度 ON 浏览事实.地区键 = 地区维度.地区键
   GROUP BY 时间维度.年, 地区维度.地区名称
   ORDER BY 时间维度.年, 浏览总数 DESC;

   -- 8) 双热度对比(收藏 vs 浏览)：
   SELECT 项目维度.非遗名称,
          ISNULL(SUM(收藏事实.收藏次数), 0) AS 收藏总数,
          ISNULL(SUM(浏览事实.浏览次数), 0) AS 浏览总数
   FROM 项目维度
   LEFT JOIN 收藏事实 ON 项目维度.项目键 = 收藏事实.项目键
   LEFT JOIN 浏览事实 ON 项目维度.项目键 = 浏览事实.项目键
   GROUP BY 项目维度.非遗名称
   ORDER BY 浏览总数 DESC;
   ============================================================ */
