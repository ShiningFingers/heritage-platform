# -*- coding: utf-8 -*-
"""
修改PPT第13、14页内容
第13页：系统亮点（改写为更有冲击力的表述）
第14页：总结 + 下一步 + 分工（全部重写）
"""

import re

base_path = r"D:\大型数据库系统项目\基于数据仓库与多维数据分析的非遗项目数据库应用系统——设计与实现\_ppt_unpacked\ppt\slides"

# ============================================================
# 第13页：系统亮点
# ============================================================
slide13 = base_path + r"\slide13.xml"

with open(slide13, "r", encoding="utf-8") as f:
    content = f.read()

# --- 亮点1标题 ---
content = content.replace(
    "01 数据仓库多维分析",
    "01 双库分离与多维分析"
)

# --- 亮点1场景应用 ---
old_scene1 = "场景应用： 前台展示非遗守护榜（收藏热度排行）与地区分布地图，管理员可快速分析&#x201C;今年哪个地区非遗守护最多&#x201D;，为资源分配提供数据支持。"
new_scene1 = "应用价值： 基于收藏行为数据生成非遗守护榜与多维分布分析，直观呈现项目热度与地域特征，为保护资源分配与政策制定提供数据决策支撑。"
content = content.replace(old_scene1, new_scene1)

# --- 亮点1技术实现 ---
old_tech1 = "技术实现： 构建星型模型，支持CUBE/ROLLUP等多维聚合操作；业务库支撑日常操作，数仓支撑决策分析，实现双库分离。"
new_tech1 = "技术亮点： 采用星型模型设计数据仓库（1事实表+6维度表），支持CUBE/ROLLUP/GROUPING SETS等OLAP多维聚合；业务库与分析库物理分离，兼顾运行效率与决策深度。"
content = content.replace(old_tech1, new_tech1)

# --- 亮点2标题 ---
content = content.replace(
    "02 ETL数据加载流程",
    "02 ETL全链路自动化"
)

# --- 亮点2场景应用 ---
old_scene2 = "场景应用： 确保剪纸传承人作品数据及时、准确同步至数仓，为非遗热度分析与传播奠定坚实数据基础。"
new_scene2 = "应用价值： 自动化完成业务数据向分析库的同步流转，确保非遗项目、用户收藏等核心数据的时效性与一致性，为多维分析提供高质量数据底座。"
content = content.replace(old_scene2, new_scene2)

# --- 亮点2技术实现 ---
old_tech2 = "技术实现： 从业务库抽取源数据，经清洗、转换、校验等标准化处理后，精准写入数据仓库，保障数据一致性。"
new_tech2 = "技术亮点： 实现抽取（Extraction）—清洗（Cleaning）—转换（Transformation）—加载（Loading）全链路自动化，通过存储过程完成维度代理键映射与事实表聚合，数据流转全程可追溯。"
content = content.replace(old_tech2, new_tech2)

# --- 亮点3标题 ---
content = content.replace(
    "03 申报审核闭环",
    "03 全流程业务闭环"
)

# --- 亮点3场景应用 ---
old_scene3 = "场景应用： 传承人在线提交申报草稿，管理员远程在线审核，流程透明可查，大幅提升非遗项目申报效率。"
new_scene3 = "应用价值： 从传承人申报、管理员审核到用户守护收藏，形成&#x201C;供给—审核—展示—互动&#x201D;完整业务闭环；守护寄语功能让用户参与感更强，传承更有温度。"
content = content.replace(old_scene3, new_scene3)

# --- 亮点3技术实现 ---
old_tech3 = "技术实现： 打造&#x201C;待审核→审核操作→状态更新→正式归档&#x201D;全链路流程，实现申报全轨迹可追溯，合规可控。"
new_tech3 = "技术亮点： 草稿表（D10）承载申报中间态，审核通过后自动归档至正式项目库（D1）；收藏表（D7）记录用户守护关系与寄语，M:N关联设计符合第三范式，数据完整可追溯。"
content = content.replace(old_tech3, new_tech3)

# --- 底部总结 ---
old_summary = "总结： 系统通过多维数据模型赋能决策，依托标准化ETL保障数据质量，以闭环审核流程筑牢数据合规根基，全方位支撑非遗数字化保护与传承工作的高效开展。"
new_summary = "总结： 以双库架构为技术底座，以ETL自动化为数据纽带，以全流程闭环为业务骨架，将数据驱动的理念贯穿非遗保护与传承全链路，让数字化真正赋能文化传承。"
content = content.replace(old_summary, new_summary)

with open(slide13, "w", encoding="utf-8") as f:
    f.write(content)

print("第13页（系统亮点）修改完成")

# ============================================================
# 第14页：总结与下一步计划 + 分工
# ============================================================
slide14 = base_path + r"\slide14.xml"

with open(slide14, "r", encoding="utf-8") as f:
    content = f.read()

# --- 总结部分：导言 ---
old_sum_intro = "以非遗传承场景为切入点，重新梳理系统需求与逻辑，确保功能贴合实际使用场景，本次优化主要完成以下核心工作："
new_sum_intro = "本次课程设计围绕非遗数字化保护主题，完成了从需求分析到数据库设计的全链路工作，核心成果如下："
content = content.replace(old_sum_intro, new_sum_intro)

# --- 总结要点1：场景化故事线 ---
old_p1_title = "场景化故事线"
new_p1_title = "场景化需求分析"
content = content.replace(old_p1_title, new_p1_title)

old_p1_desc = "引入剪纸传承人真实案例贯穿设计，强化系统功能的场景落地性与用户共情。"
new_p1_desc = "以剪纸传承人为典型用户构建场景故事线，梳理四类角色（游客/用户/传承人/管理员）的业务流程与权限边界。"
content = content.replace(old_p1_desc, new_p1_desc)

# --- 总结要点2：数据流修正 ---
old_p2_title = "数据流修正"
new_p2_title = "分层数据流设计"
content = content.replace(old_p2_title, new_p2_title)

old_p2_desc = " 修正0层数据流图中D4与D7的读写逻辑错误，确保数据流转闭环准确。"
new_p2_desc = " 完成顶层图、0层总图及1层子图的分层设计，覆盖10个数据存储、48条数据流，确保流转逻辑完整闭环。"
content = content.replace(old_p2_desc, new_p2_desc)

# --- 总结要点3：角色体系完善 ---
old_p3_title = "角色体系完善"
new_p3_title = "双库架构设计"
content = content.replace(old_p3_title, new_p3_title)

old_p3_desc = "新增游客/匿名用户角色，细化权限控制规则，适配不同用户层级的访问需求。"
new_p3_desc = " 业务库（3NF）支撑日常运营，数据仓库（星型模型）支撑多维决策，实现OLTP与OLAP双引擎驱动。"
content = content.replace(old_p3_desc, new_p3_desc)

# --- 总结要点4：模块定义优化 ---
old_p4_title = "模块定义优化"
new_p4_title = "六大功能模块"
content = content.replace(old_p4_title, new_p4_title)

old_p4_desc = "精准修订ETL数据处理、传承人服务模块的功能描述，匹配实际业务逻辑。"
new_p4_desc = " 覆盖浏览收藏、搜索筛选、多维分析、后台管理、ETL同步、传承人服务六大模块，功能完整且边界清晰。"
content = content.replace(old_p4_desc, new_p4_desc)

# --- 下一步计划：导言 ---
old_next_intro = "聚焦系统设计深化与落地开发，分阶段推进图表细化、模型优化与工程实现："
new_next_intro = "下一阶段将进入系统实现与验证期，重点推进以下工作："
content = content.replace(old_next_intro, new_next_intro)

# --- 下一步要点1：可视化图表绘制 ---
old_n1 = "• 可视化图表绘制： 完成0层数据流总图、各功能模块1层子图及数据库E-R模型图的标准化绘制。"
new_n1 = "• 数据库物理实现： 完成SQL Server数据库部署，编写建表脚本、存储过程与ETL调度逻辑，实现数据仓库全流程自动化。"
content = content.replace(old_n1, new_n1)

# --- 下一步要点2：数据范式优化 ---
old_n2 = "• 数据范式优化： 对数据库关系模式进行第三范式（3NF）校验与优化，降低数据冗余，提升一致性。"
new_n2 = "• 前端界面开发： 搭建非遗浏览、收藏互动、传承人申报及后台管理等核心页面，实现前后端数据联调。"
content = content.replace(old_n2, new_n2)

# --- 下一步要点3：工程化开发启动 ---
old_n3 = "• 工程化开发启动： 启动数据库物理部署与系统联调测试，完成核心功能落地。"
new_n3 = "• 系统测试与优化： 开展功能测试、性能测试与数据一致性校验，完善多维分析报表展示，优化用户体验。"
content = content.replace(old_n3, new_n3)

# --- 分工：刘浩宇 ---
old_lhy_title = "刘浩宇：需求与文档统筹"
new_lhy_title = "刘浩宇：后端与整体设计"
content = content.replace(old_lhy_title, new_lhy_title)

old_lhy_desc = "主导用户需求调研与分析，统筹数据流图绘制，负责项目汇报PPT的制作、优化与现场展示。"
new_lhy_desc = "负责需求调研与分析、数据库设计（概念/逻辑/物理）、后端开发与存储过程编写，统筹文档体系，制作汇报PPT并负责现场展示。"
content = content.replace(old_lhy_desc, new_lhy_desc)

# --- 分工：冯午阳 ---
old_fwy_title = "冯午阳：数据库设计与系统开发"
new_fwy_title = "冯午阳：前端与界面实现"
content = content.replace(old_fwy_title, new_fwy_title)

old_fwy_desc = "负责E-R图设计与优化，完成数据库逻辑与物理结构设计（SQL Server），编写数据字典并开展范式校验，负责前端开发、系统联调与成果演示。"
new_fwy_desc = "负责前端页面开发与界面实现，包括用户端浏览收藏、传承人端申报管理、管理员端操作后台等核心模块的前端交互与展示。"
content = content.replace(old_fwy_desc, new_fwy_desc)

with open(slide14, "w", encoding="utf-8") as f:
    f.write(content)

print("第14页（总结+下一步+分工）修改完成")
print()
print("两页内容修改完毕，可以打包了")
