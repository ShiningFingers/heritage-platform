-- 操作日志表（系统扩展功能：管理员操作留痕）
IF NOT EXISTS (SELECT * FROM sysobjects WHERE name='操作日志' AND xtype='U')
BEGIN
    CREATE TABLE 操作日志 (
        日志ID INT IDENTITY(1,1) PRIMARY KEY,
        管理员ID INT NULL,
        管理员账号 VARCHAR(50) NOT NULL,
        操作类型 VARCHAR(20) NOT NULL,
        操作模块 VARCHAR(50) NOT NULL,
        操作对象 VARCHAR(200) NULL,
        操作结果 VARCHAR(10) NOT NULL DEFAULT '成功',
        IP地址 VARCHAR(50) NULL,
        操作时间 DATETIME NOT NULL DEFAULT GETDATE()
    );
    PRINT '操作日志表创建成功';
END
ELSE
BEGIN
    PRINT '操作日志表已存在，跳过创建';
END
GO
