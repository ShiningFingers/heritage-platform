-- =====================================================
-- 传承人 + 图片路径 更新脚本
-- 用途：给已有的 HeritageDB 更新传承人信息和图片路径
-- 执行前请先备份数据库（可选）
-- =====================================================

USE HeritageDB;
GO

PRINT '========================================';
PRINT '  开始更新传承人 + 图片路径';
PRINT '========================================';
GO

-- -----------------------------------------------------
-- 1. 更新传承人表（3个旧的改名 + 新增第4个）
-- -----------------------------------------------------
PRINT '1. 更新传承人信息...';

-- 传承人1：老张 → 倪秀梅
UPDATE 传承人
SET 姓名 = '倪秀梅',
    头像 = '/static/images/avatars/nixiumei.jpg',
    认证单位 = '黑龙江省哈尔滨市方正县',
    认证级别 = '国家级',
    个人简介 = '国家级非物质文化遗产项目方正剪纸代表性传承人，剪纸艺术大师',
    联系方式 = '13800138001'
WHERE 传承人账号ID = 1;

-- 传承人2：老吴 → 吴明新
UPDATE 传承人
SET 姓名 = '吴明新',
    头像 = '/static/images/avatars/wumingxin.jpg',
    认证单位 = '黑龙江省佳木斯市',
    认证级别 = '国家级',
    个人简介 = '国家级非物质文化遗产项目赫哲族伊玛堪代表性传承人',
    联系方式 = '13800138002'
WHERE 传承人账号ID = 2;

-- 传承人3：老关 → 郭宝林
UPDATE 传承人
SET 姓名 = '郭宝林',
    头像 = '/static/images/avatars/guobaolin.jpg',
    认证单位 = '黑龙江省大兴安岭地区',
    认证级别 = '国家级',
    个人简介 = '第四批国家级非遗项目桦树皮制作技艺（鄂伦春族桦树皮船制作技艺）代表性传承人，从12岁学习制作桦皮船，至今六十余年，作品曾参展上海世博会',
    联系方式 = '13800138003'
WHERE 传承人账号ID = 3;

-- 传承人4：新增傅清超
IF NOT EXISTS (SELECT 1 FROM 传承人 WHERE 传承人账号ID = 4)
BEGIN
    SET IDENTITY_INSERT 传承人 ON;
    INSERT INTO 传承人 (传承人账号ID, 姓名, 密码, 认证状态, 头像, 认证单位, 认证级别, 个人简介, 联系方式)
    VALUES (
        4,
        '傅清超',
        CONVERT(VARCHAR(64), HASHBYTES('SHA2_256','f123456'), 2),
        '已认证',
        '/static/images/avatars/fuqingchao.jpg',
        '黑龙江省绥化市海伦市',
        '省级',
        '省级非物质文化遗产项目海伦剪纸代表性传承人',
        '13800138004'
    );
    SET IDENTITY_INSERT 传承人 OFF;
    PRINT '   → 新增传承人：傅清超（海伦剪纸）';
END
GO

-- -----------------------------------------------------
-- 2. 更新非遗项目表
-- -----------------------------------------------------
PRINT '2. 更新非遗项目信息...';

-- 海伦剪纸（id=2）：关联传承人傅清超（4）
UPDATE 非遗项目
SET 传承人账号ID = 4
WHERE 非遗编号 = 2 AND 传承人账号ID IS NULL;

-- 桦树皮制作技艺（id=7）：项目名改得更准确
UPDATE 非遗项目
SET 非遗名称 = '桦树皮制作技艺（鄂伦春族桦树皮船制作）',
    简介 = '黑河鄂伦春族桦树皮船制作技艺，国家级非遗'
WHERE 非遗编号 = 7;

-- -----------------------------------------------------
-- 3. 更新项目图片路径（如果还没更新的话）
-- -----------------------------------------------------
PRINT '3. 更新项目图片路径...';

UPDATE 非遗项目
SET 图片 = CASE 非遗编号
    WHEN 1 THEN '/static/images/heritage/fangzheng.jpg'
    WHEN 2 THEN '/static/images/heritage/hailun.jpg'
    WHEN 3 THEN '/static/images/heritage/wangkui.jpg'
    WHEN 4 THEN '/static/images/heritage/suiling.jpg'
    WHEN 5 THEN '/static/images/heritage/dalieba.jpg'
    WHEN 6 THEN '/static/images/heritage/yupi.jpg'
    WHEN 7 THEN '/static/images/heritage/huashupi.jpg'
    WHEN 8 THEN '/static/images/heritage/errenzhuan.jpg'
    WHEN 9 THEN '/static/images/heritage/yimakan.jpg'
    WHEN 10 THEN '/static/images/heritage/gulunmuda.jpg'
END
WHERE 非遗编号 BETWEEN 1 AND 10
  AND (图片 NOT LIKE '/static/%' OR 图片 = '' OR 图片 IS NULL);

-- 草稿表也更新
UPDATE 非遗申报草稿
SET 图片 = CASE 草稿ID
    WHEN 1 THEN '/static/images/heritage/lanxi.jpg'
    WHEN 2 THEN '/static/images/heritage/hanbodai.jpg'
END
WHERE 草稿ID BETWEEN 1 AND 2
  AND (图片 NOT LIKE '/static/%' OR 图片 = '' OR 图片 IS NULL);

GO

-- -----------------------------------------------------
-- 4. 验证结果
-- -----------------------------------------------------
PRINT '';
PRINT '========================================';
PRINT '  更新完成！验证一下：';
PRINT '========================================';

PRINT '';
PRINT '--- 传承人列表 ---';
SELECT 传承人账号ID, 姓名, 认证级别, 认证单位, 头像
FROM 传承人
ORDER BY 传承人账号ID;

PRINT '';
PRINT '--- 有传承人的项目 ---';
SELECT p.非遗编号, p.非遗名称, p.非遗级别, i.姓名 AS 传承人, p.图片
FROM 非遗项目 p
JOIN 传承人 i ON p.传承人账号ID = i.传承人账号ID
ORDER BY p.非遗编号;

PRINT '';
PRINT '全部更新完成 ✓';
GO
