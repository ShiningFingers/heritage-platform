> 对话总结 + 当前完整环境详情 + 常见问题&解决办法
>
> 📋 一、本次做了什么（问题→解决方案）
>
> 1. 问题：原有SQL Server只有数据库引擎，课程设计需要SSAS多维分析组件，需要向现有默认实例追加安装Analysis Services。
>
> - ✅ 解决：在原有 MSSQLSERVER 默认实例上追加安装SSAS多维分析服务，没有重装数据库引擎，上学期的练习数据库全部保留。
>
> 2. 问题：纠结SSAS选【多维模式】还是【表格模式】，分不清和传统数据库的关系
>
> - ✅ 解决：选择多维和数据挖掘模式（适配课程星座模型、OLAP立方体、MDX；表格模式DAX/PowerBI路线本项目不用）；
> - 明确：SSAS ≠ 关系数据库，SSAS只做分析，业务数据表仍然由SQL数据库引擎保管。
>
> 3. 问题：不想SSAS开机常驻吃内存
>
> - ✅ 解决：SSAS服务启动类型设置为手动；数据库引擎保持自动启动。不用Cube就不开SSAS，释放内存。
>
> 4. 问题：不想SSAS立方体数据占用C盘
>
> - ✅ 解决：SSAS的Data/Log/Temp/Backup全部改到D盘 MSAS17.MSSQLSERVER 目录；
>
> ⚠️注意：这里只存放SSAS立方体文件，不影响业务库mdf/ldf，业务库数据在另一个文件夹 MSSQL17.MSSQLSERVER 。
>
> 5. 问题：SSMS更新弹窗、连接写法 .  /  (local)  /  localhost 的疑问
>
> - ✅ 解决：三者连接本机数据库引擎完全等价；SSMS是客户端工具，更新不影响SQL服务本体；可关闭“启动时检查更新”杜绝弹窗。
>
> 6. 误区澄清：不是两套数据库引擎！
>
> 是1个SQL数据库引擎（必用） + 1个SSAS OLAP分析服务（可选加分），属于同一个SQL Server默认实例，两套独立Windows服务，数据文件夹相互隔离。
>
>  
>
> 💻 二、当下本机完整环境详情
>
> 1、后台Windows服务（services.msc可以查看）
>
> 1. SQL Server (MSSQLSERVER) —【数据库引擎｜必须使用】
>
> - 用途：存放 HeritageDB 非遗业务库、9张业务表、6维度+2事实数仓表、存储过程、触发器、ETL；执行全部T‑SQL脚本。
> - 启动类型：自动，开机自动运行。
> - 数据目录： D:\MSSQL17.MSSQLSERVER （上学期就已存在，旧练习数据库还在这里）
>
> 2. SQL Server Analysis Services (MSSQLSERVER) —【SSAS多维｜选做加分】
>
> - 用途：生成OLAP多维Cube、MDX查询；只读读取数据库引擎里面的表，本身不存储业务原始数据。
> - 模式：多维和数据挖掘模式
> - 启动类型：手动，默认不运行；做Cube实验才手动启动，用完可以停止释放内存。
> - 数据目录： D:\MSAS17.MSSQLSERVER （本次安装新配置）
>
> 2、客户端工具：SSMS（SQL Server管理工具）
>
> - 作用：图形界面写SQL、管理数据库；只是客户端，本身不存数据
> - 连接区分（极其重要，不要选错）
> ① 做课程主体业务：服务器类型=数据库引擎，服务器名： .  /  (local)  /  localhost ，Windows身份验证。
> ② 做多维Cube（后期加分）：服务器类型=Analysis Services，服务器名 (local) ，必须先手动启动SSAS服务，否则连不上。
>
> 3、项目工作划分（非遗保护平台课程设计）
>
> ✅ 必做部分（完全不需要SSAS服务）
>
> 只用【SQL数据库引擎】，SSAS保持关闭即可
>
> 1. 创建 HeritageDB 数据库
> 2. 9张OLTP业务表，索引、视图、触发器、16个存储过程
> 3. 6张维度表+2张事实表（关系型数仓，同一个库内）
> 4. 插入测试数据，执行 sp_ETL_LoadWarehouse 做ETL
> 5. T‑SQL使用 GROUPING SETS/CUBE 完成多维聚合分析。
>
> ⭐ 选做加分部分（需要SSAS + Visual Studio SSDT多维项目）
>
> 完成上面全部内容之后再碰
>
> 1. services.msc手动启动SSAS服务
> 2. VS创建SSAS多维项目，读取HeritageDB的维度、事实表
> 3. 部署Cube，MDX切片/上卷/下钻多维查询。
>
>  
>
> ⚠️ 三、安全红线（避免出事，牢记）
>
> 1. 不要手动在资源管理器里面修改、删除、剪切  MSSQL17.MSSQLSERVER 、 MSAS17.MSSQLSERVER  内的任何文件！数据库备份请用SSMS备份功能。
> 2. SSAS是手动启动，不做Cube就不要启动它，不影响主项目。
> 3. SSMS连接时看清楚【服务器类型】，不要把数据库引擎和Analysis Services搞混。
> 4. 更新SSMS只是更新界面工具，不会修改/删除你的数据库数据。
>
> 🛠️ 四、常见问题快速解决
>
> 问题 处理方式 
> SSMS连不上数据库引擎 确认 SQL Server(MSSQLSERVER) 服务正在运行；连接类型选数据库引擎；服务器名填 (local)  
> SSMS连不上Analysis Services 去services.msc手动启动SSAS服务；服务器类型切换为Analysis Services 
> 开机内存占用高 检查SSAS服务是否被意外开启，不需要就停止，它是手动类型，正常开机不会自启 
> SSMS反复弹出更新 打开SSMS→工具→选项→环境→启动，取消勾选【启动时检查更新】 
>
> 🚀 明天开始操作顺序
>
> 1. 打开SSMS，连接 (local) 【数据库引擎】
> 2. 新建查询，粘贴非遗项目全套SQL脚本，分步执行，搭建 HeritageDB 
> 3. 测试业务表、触发器、存储过程、ETL、T‑SQL多维分析。
> 4. 全部调通后，有余力再研究SSAS多维Cube加分内容。
>
> 如果后续报错，直接复制报错截图/错误文字，即可定位解决。
