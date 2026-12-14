-- ============================================================
-- 增量脚本：新增 寄语关键词 表（可重复执行）
-- 背景：一条守护寄语需要落 2~3 个可检索词，属于多值属性。
--       若把多个词塞进收藏表的一列（如 "词1|词2"），违反第一范式，
--       也无法按词建索引、无法按词统计。因此独立成表。
-- 关系：收藏(用户ID, 非遗编号) 1 : N 寄语关键词
--       (用户ID, 非遗编号, 关键词) 为联合主键，同一用户同一项目下词不重复。
-- 影响：不新增业务实体、不触碰数仓/ETL/事实表/维度表；
--       业务库表数量 18 → 19。
-- 执行方式：SSMS 打开本文件整体执行，或用 sqlcmd -i 本文件。
-- ============================================================

USE HeritageDB;
SET NOCOUNT ON;

IF OBJECT_ID(N'dbo.寄语关键词', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.寄语关键词
    (
        用户ID   INT           NOT NULL,
        非遗编号 INT           NOT NULL,
        关键词   NVARCHAR(30)  NOT NULL,
        排序     TINYINT       NOT NULL,
        CONSTRAINT PK_寄语关键词
            PRIMARY KEY CLUSTERED (用户ID, 非遗编号, 关键词),
        CONSTRAINT FK_寄语关键词_收藏
            FOREIGN KEY (用户ID, 非遗编号)
            REFERENCES dbo.收藏 (用户ID, 非遗编号)
            ON DELETE CASCADE
    );

    -- 按条取词：一条寄语的全部词按 排序 升序取出
    CREATE NONCLUSTERED INDEX IX_寄语关键词_用户_项目
        ON dbo.寄语关键词 (用户ID, 非遗编号);

    PRINT '已创建表：dbo.寄语关键词（含主键、级联外键、非聚集索引）';
END
ELSE
BEGIN
    PRINT '表 dbo.寄语关键词 已存在，跳过建表';
END;
GO

-- 兼容性兜底：若表曾被建过但缺索引，这里补上（同样可重复执行）
IF OBJECT_ID(N'dbo.寄语关键词', N'U') IS NOT NULL
   AND NOT EXISTS (
        SELECT 1 FROM sys.indexes
        WHERE object_id = OBJECT_ID(N'dbo.寄语关键词')
          AND name = N'IX_寄语关键词_用户_项目'
   )
BEGIN
    CREATE NONCLUSTERED INDEX IX_寄语关键词_用户_项目
        ON dbo.寄语关键词 (用户ID, 非遗编号);
    PRINT '已补充索引：IX_寄语关键词_用户_项目';
END;
GO
