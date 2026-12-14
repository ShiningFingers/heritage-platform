# -*- coding: utf-8 -*-
"""第 2 章 E-R 图、第 3 章关系模式图、第 5 章星座模型、第 6 章架构图。

统一视觉规范见 fig_style.py。只输出 PNG 到 figures/ 目录。
"""
from fig_style import (canvas, box, proc, store, io, arrow, line, note, note_box,
                       table, text_w, save, C_ENTITY, C_PROC, C_STORE, C_DIM,
                       C_FACT, C_WEAK, C_EDGE, C_NOTE, LW_SHAPE, LW_LINE, LW_EMPH,
                       FS_NODE, FS_NODE_S, FS_EDGE, FS_NOTE, FS_TITLE, FS_BOX,
                       ARROW_SCALE, PAD)
from matplotlib.patches import Rectangle, Polygon, FancyArrowPatch, FancyBboxPatch


def center(b):
    return (b[0] + b[2] / 2, b[1] + b[3] / 2)


def edge_pt(b, target):
    x, y, w, h = b
    cx, cy = x + w / 2, y + h / 2
    dx, dy = target[0] - cx, target[1] - cy
    if dx == 0 and dy == 0:
        return (cx, cy)
    ts = []
    if dx:
        ts += [(x - cx) / dx, (x + w - cx) / dx]
    if dy:
        ts += [(y - cy) / dy, (y + h - cy) / dy]
    ts = [t for t in ts if t > 0]
    t = min(ts) if ts else 1.0
    return (cx + dx * t, cy + dy * t)


def diamond(ax, cx, cy, w, h, text, fs=FS_BOX, weak=False, fc=C_PROC):
    ax.add_patch(Polygon([(cx, cy - h / 2), (cx + w / 2, cy), (cx, cy + h / 2),
                          (cx - w / 2, cy)], closed=True, facecolor=fc,
                         edgecolor=C_EDGE, lw=LW_SHAPE, zorder=4))
    if weak:
        k = 0.76
        ax.add_patch(Polygon([(cx, cy - h * k / 2), (cx + w * k / 2, cy),
                              (cx, cy + h * k / 2), (cx - w * k / 2, cy)],
                             closed=True, facecolor='none', edgecolor=C_EDGE,
                             lw=0.8, zorder=5))
    ax.text(cx, cy, text, ha='center', va='center', fontsize=fs, color=C_EDGE,
            linespacing=1.2, zorder=5)


def rel(ax, b1, b2, dtext, l1, l2, dw=11, dh=7, dx=0, dy=0, weak=False):
    """实体—菱形联系—实体，连线在框外结束。"""
    c1, c2 = center(b1), center(b2)
    cx, cy = (c1[0] + c2[0]) / 2 + dx, (c1[1] + c2[1]) / 2 + dy
    diamond(ax, cx, cy, dw, dh, dtext, weak=weak)
    p1 = edge_pt(b1, (cx, cy))
    p2 = edge_pt(b2, (cx, cy))
    line(ax, p1, (cx - dw / 2, cy), l1)
    line(ax, (cx + dw / 2, cy), p2, l2)


def link1(ax, b1, b2, l1='', l2=''):
    p1, p2 = center(b1), center(b2)
    line(ax, edge_pt(b1, p2), edge_pt(b2, p1), l1)


# ================================================================
# 图 2-1 总体 E-R 图（表格式记法，全图统一声明）
# ================================================================
fig, ax = canvas(18.8, 11.4, 200, 116)
cat = table(ax, 4, 94, 32, '分类', ['分类编号', '分类名称'], pk_n=1)
reg = table(ax, 4, 44, 32, '地区', ['地区编号', '地区名称'], pk_n=1)
draft = table(ax, 4, 70, 32, '非遗申报草稿',
              ['草稿ID', '传承人账号ID', '分类编号', '地区编号'], pk_n=1)
inh = table(ax, 4, 16, 32, '传承人',
            ['传承人账号ID', '姓名', '认证状态', '认证级别'], pk_n=1)
proj = table(ax, 52, 60, 36, '非遗项目',
             ['非遗编号', '非遗名称', '分类编号', '地区编号', '传承人账号ID'], pk_n=1)
fav = table(ax, 100, 62, 32, '收藏',
            ['用户ID', '非遗编号', '收藏时间', '守护寄语'], pk_n=2)
user = table(ax, 150, 86, 32, '普通用户', ['用户ID', '账号名', '用户状态'], pk_n=1)
adm = table(ax, 152, 54, 32, '管理员', ['管理员账号ID', '账号名', '权限信息'], pk_n=1)
kw = table(ax, 128, 28, 34, '寄语关键词',
           ['用户ID', '非遗编号', '关键词', '排序'], weak=True, pk_n=2, partial_n=1)
view = table(ax, 100, 4, 34, '浏览记录',
             ['浏览ID', '用户ID', '非遗编号', '浏览时间'], pk_n=1)
log = table(ax, 150, 12, 34, '操作日志',
            ['日志ID', '管理员ID（逻辑关联）', '操作类型', '操作时间'], pk_n=1)

# 联系（基数：1 : N / 0..1 等）
rel(ax, cat, draft, '归类', '1', 'N', dw=11, dh=7, dx=0, dy=0)
rel(ax, reg, draft, '所属', '1', 'N', dw=11, dh=7)
rel(ax, cat, proj, '属于', '1', 'N', dw=11, dh=7, dx=4, dy=0)
rel(ax, reg, proj, '坐落于', '1', 'N', dw=11, dh=7, dx=-6, dy=0)
rel(ax, fav, kw, '包含', '1', '1..3', dw=13, dh=8, weak=True)
link1(ax, proj, fav, '1', 'N')
link1(ax, user, fav, '1', 'N')

# 传承人—提交—草稿（右侧走廊上行）
diamond(ax, 46, 48, 11, 7, '提交')
line(ax, (36, 30), (46, 30), '1')
line(ax, (46, 30), (46, 44.5))
line(ax, (46, 51.5), (46, 80))
line(ax, (46, 80), (36, 80), 'N')
# 传承人—维护—项目（底边走廊）
diamond(ax, 70, 30, 11, 7, '维护')
line(ax, (20, 16), (20, 8), '1')
line(ax, (20, 8), (70, 8))
line(ax, (70, 8), (70, 26.5))
line(ax, (70, 33.5), (70, 60), '0..1')
# 项目—被浏览—浏览记录
rel(ax, proj, view, '被浏览', '1', 'N', dw=16, dh=8, dx=-2, dy=-2)
# 普通用户—产生—浏览记录（右侧外围绕行）
diamond(ax, 191, 60, 11, 7, '产生')
line(ax, (182, 92), (191, 92), '1')
line(ax, (191, 92), (191, 63.5))
line(ax, (191, 56.5), (191, 10))
line(ax, (191, 10), (134, 10), '0..N')
# 管理员—记录—操作日志
rel(ax, adm, log, '记录', '1', '0..N', dw=11, dh=7)

note(ax, 4, 112, '记法说明：本图采用表格式记法（不画属性椭圆）——矩形上半部为实体名，下半部为属性，'
                 '图中属性为示意；实线下划线为主键，虚线下划线为弱实体部分键；完整属性见表 2-1。', fs=7.2)
save(fig, 'ch2_fig1_er')

# ================================================================
# 图 2-2 收藏与寄语关键词弱实体
# ================================================================
fig, ax = canvas(11.6, 6.6, 120, 70)
fav2 = table(ax, 8, 26, 40, '收藏（强实体）',
             ['用户ID', '非遗编号', '收藏时间', '守护寄语', '寄语时间'],
             fs=8.2, head_fs=FS_NODE, pk_n=2)
kw2 = table(ax, 76, 22, 38, '寄语关键词（弱实体）',
            ['用户ID', '非遗编号', '关键词', '排序'], fs=8.2, head_fs=FS_NODE,
            weak=True, pk_n=2, partial_n=1)
diamond(ax, 62, 38, 18, 13, '包含', fs=FS_NODE, weak=True)
line(ax, (48, 40), (53, 38), '1')
line(ax, (71, 38), (76, 38), '1..3')
# 原先用椭圆装说明文字，改为虚线注释框
note_box(ax, 30, 56, 58, 10,
         '弱实体主键 = 收藏主键（用户ID、非遗编号）+ 部分键 关键词', fs=7.2)
line(ax, (59, 56), (59, 45), dashed=True)
note(ax, 8, 12, '弱实体随收藏级联删除；排序 1 为主词。部分键“关键词”以下划虚线表示。', fs=7.4)
save(fig, 'ch2_fig2_weak')

# ================================================================
# 图 2-3 浏览记录与操作日志的位置
# ================================================================
fig, ax = canvas(12.4, 7.4, 136, 88)
u3 = table(ax, 6, 50, 30, '普通用户', ['用户ID', '账号名', '用户状态'], pk_n=1)
p3 = table(ax, 44, 50, 32, '非遗项目', ['非遗编号', '非遗名称', '项目状态'], pk_n=1)
v3 = table(ax, 96, 46, 32, '浏览记录', ['浏览ID', '用户ID', '非遗编号', '浏览时间'], pk_n=1)
m3 = table(ax, 100, 8, 28, '管理员', ['管理员账号ID', '账号名'], pk_n=1)
l3 = table(ax, 44, 4, 32, '操作日志', ['日志ID', '管理员ID', '操作类型', '操作时间'], pk_n=1)

# 产生：顶部绕行
diamond(ax, 64, 78, 12, 7, '产生')
line(ax, (21, 64.1), (21, 78), '1')
line(ax, (21, 78), (58, 78))
line(ax, (70, 78), (112, 78))
line(ax, (112, 78), (112, 62.6), '0..N')
rel(ax, p3, v3, '被浏览', '1', 'N', dw=16, dh=8)
rel(ax, m3, l3, '记录', '1', '0..N', dw=11, dh=7)
note_box(ax, 96, 32, 36, 6, '行为扩展：进入浏览事实', fs=7.0)
line(ax, (114, 38), (114, 46), dashed=True)
note_box(ax, 44, 26, 32, 6, '审计扩展：不进数仓', fs=7.0)
line(ax, (60, 26), (60, 20.6), dashed=True)
save(fig, 'ch2_fig3_ext')

# ================================================================
# 图 3-1 关系模式图（业务库 11 + 数仓 8）
# ================================================================
fig, ax = canvas(19.0, 14.2, 196, 138, ymin=-20)
ax.add_patch(Rectangle((2, 2), 110, 134, facecolor='none', edgecolor=C_EDGE, lw=LW_EMPH))
ax.add_patch(Rectangle((116, 2), 78, 134, facecolor='none', edgecolor=C_EDGE, lw=LW_EMPH))
note(ax, 6, 132, '业务库（11 张关系模式）', fs=FS_TITLE, color=C_EDGE)
note(ax, 120, 132, '数据仓库（8 张关系模式）', fs=FS_TITLE, color=C_EDGE)

# ---- 业务库 11 张 ----
r1 = table(ax, 8, 104, 30, '传承人', ['PK 传承人账号ID', '姓名', '认证状态', '认证级别'],
           fs=7.0, head_fs=FS_NODE_S)
r2 = table(ax, 44, 106, 30, '分类', ['PK 分类编号', 'UQ 分类名称'], fs=7.0, head_fs=FS_NODE_S)
r3 = table(ax, 80, 106, 30, '地区', ['PK 地区编号', 'UQ 地区名称'], fs=7.0, head_fs=FS_NODE_S)
r4 = table(ax, 8, 78, 34, '非遗申报草稿',
           ['PK 草稿ID', 'FK 传承人账号ID', 'FK 分类编号', 'FK 地区编号'], fs=6.8, head_fs=FS_NODE_S)
r5 = table(ax, 44, 78, 34, '非遗项目',
           ['PK 非遗编号', 'FK 分类编号', 'FK 地区编号', 'FK 传承人账号ID'], fs=6.8, head_fs=FS_NODE_S)
r6 = table(ax, 80, 86, 28, '普通用户', ['PK 用户ID', 'UQ 账号名'], fs=7.0, head_fs=FS_NODE_S)
r7 = table(ax, 8, 52, 34, '收藏', ['PK 用户+非遗编号', 'FK 用户ID', 'FK 非遗编号', '收藏时间'],
           fs=6.8, head_fs=FS_NODE_S)
r8 = table(ax, 44, 52, 34, '浏览记录', ['PK 浏览ID', 'FK 用户ID', 'FK 非遗编号', '浏览时间'],
           fs=6.8, head_fs=FS_NODE_S)
r9 = table(ax, 80, 56, 28, '管理员', ['PK 管理员账号ID', 'UQ 账号名'], fs=7.0, head_fs=FS_NODE_S)
r10 = table(ax, 8, 26, 34, '寄语关键词', ['PK 用户+非遗编号+关键词', 'FK 收藏'],
            fs=6.8, head_fs=FS_NODE_S)
r11 = table(ax, 46, 26, 34, '操作日志', ['PK 日志ID', '管理员ID（逻辑关联）', '操作类型', '操作时间'],
            fs=6.8, head_fs=FS_NODE_S)

# 外键引用（细实线箭头）
def fk(src, dst, dashed=False):
    p1, p2 = center(src), center(dst)
    arrow(ax, edge_pt(src, p2), edge_pt(dst, p1), lw=0.8,
          color='#6B7280' if dashed else C_EDGE, ls='--' if dashed else '-',
          z=1, style='-|>' if not dashed else '-')

fk(r4, r1)
fk(r4, r2)
fk(r4, r3)
fk(r5, r2)
fk(r5, r3)
fk(r5, r1)
fk(r7, r6)
fk(r7, r5)
fk(r8, r6)
fk(r8, r5)
fk(r10, r7)
fk(r11, r9, dashed=True)

# ---- 数仓 8 张 ----
dims = []
for i, (nm, rows) in enumerate([
        ('① 时间维度', ['PK 时间键', 'UQ 时间编号', '年/季/月/日']),
        ('② 地区维度', ['PK 地区键', 'UQ 地区编号', '地区名称']),
        ('③ 分类维度', ['PK 分类键', 'UQ 分类编号', '分类名称']),
        ('④ 用户维度', ['PK 用户键', 'UQ 用户ID', '账号名']),
        ('⑤ 传承人维度', ['PK 传承人键', 'UQ 传承人账号ID', '姓名']),
        ('⑥ 项目维度', ['PK 项目键', 'UQ 非遗编号', '非遗名称'])]):
    b = table(ax, 120, 112 - i * 16, 30, nm, rows, fs=6.8, head_fs=FS_NODE_S, fc=C_DIM)
    dims.append(b)

f1 = table(ax, 160, 62, 32, '收藏事实',
           ['PK 事实ID', '① FK 时间键', '② FK 地区键', '③ FK 分类键',
            '④ FK 用户键', '⑤ FK 传承人键', '⑥ FK 项目键', '收藏次数（度量）'],
           fs=6.4, head_fs=FS_NODE_S, fc=C_FACT)
f2 = table(ax, 160, 18, 32, '浏览事实',
           ['PK 事实ID', '① FK 时间键', '② FK 地区键', '③ FK 分类键',
            '④ FK 用户键', '⑤ FK 传承人键', '⑥ FK 项目键', '浏览次数（度量）'],
           fs=6.4, head_fs=FS_NODE_S, fc=C_FACT)

# 维度 → 事实：外键线分别落到事实表对应 FK 行，编号一一对应
for i, d in enumerate(dims):
    for f in (f1, f2):
        target_y = f[1] + f[3] - 5.2 - 1.2 - (1 + i) * 2.5
        arrow(ax, (d[0] + d[2], d[1] + d[3] / 2), (f[0], target_y),
              lw=0.7, color='#6B7280', z=1)

note(ax, 4, -8, 'PK 主键　FK 外键　UQ 唯一约束　→ 外键引用（实线）　虚线→ 逻辑关联（未建外键约束）', fs=7.2)
note(ax, 4, -14, '左右编号①–⑥表示维度键与事实表 FK 行一一对应；两事实表各含 6 个维度键。'
                 '操作日志.管理员ID 为受控反范式，仅建立逻辑关联、不建外键约束。', fs=7.2)
save(fig, 'ch3_fig1_relmodel')

# ================================================================
# 图 5-1 星座模型（每个维度一条线，事实表间以双向箭头表示共享）
# ================================================================
fig, ax = canvas(13.6, 9.6, 150, 110)
f1 = table(ax, 30, 42, 32, '收藏事实',
           ['事实ID', '时间键', '地区键', '分类键', '用户键', '传承人键', '项目键', '收藏次数'],
           fs=7.2, head_fs=FS_NODE, fc=C_FACT)
f2 = table(ax, 66, 42, 32, '浏览事实',
           ['事实ID', '时间键', '地区键', '分类键', '用户键', '传承人键', '项目键', '浏览次数'],
           fs=7.2, head_fs=FS_NODE, fc=C_FACT)
d_time = table(ax, 2, 84, 30, '时间维度', ['时间键', '年', '季度', '月', '日'],
               fs=7.2, head_fs=FS_NODE, fc=C_DIM)
d_reg = table(ax, 32, 84, 30, '地区维度', ['地区键', '地区编号', '所属省份', '所属区域'],
              fs=7.2, head_fs=FS_NODE, fc=C_DIM)
d_user = table(ax, 62, 84, 30, '用户维度', ['用户键', '用户ID', '账号名', '注册时间'],
               fs=7.2, head_fs=FS_NODE, fc=C_DIM)
d_cat = table(ax, 2, 4, 30, '分类维度', ['分类键', '分类编号', '所属大类'],
              fs=7.2, head_fs=FS_NODE, fc=C_DIM)
d_proj = table(ax, 32, 4, 30, '项目维度', ['项目键', '非遗编号', '非遗名称', '级别'],
               fs=7.2, head_fs=FS_NODE, fc=C_DIM)
d_inh = table(ax, 62, 4, 30, '传承人维度', ['传承人键', '传承人账号ID', '姓名', '认证状态'],
              fs=7.2, head_fs=FS_NODE, fc=C_DIM)

# 6 个维度分别连到两张事实表：每个维度画两条线，标签只标一次
for d, lab, ly in [(d_time, '时间键', 1.4), (d_reg, '地区键', 1.2), (d_user, '用户键', 1.4),
                   (d_cat, '分类键', -1.4), (d_proj, '项目键', -1.2), (d_inh, '传承人键', -1.4)]:
    arrow(ax, edge_pt(d, center(f1)), edge_pt(f1, center(d)),
          lw=0.8, color='#6B7280', z=1)
    arrow(ax, edge_pt(d, center(f2)), edge_pt(f2, center(d)), lab,
          lw=0.8, color='#6B7280', z=1, ly=ly, fs=6.8)
note(ax, 64, 107, '两事实表共享同一组 6 个维度键；6 个维度均同时连接收藏事实与浏览事实。', fs=7.4, ha='center')
note(ax, 2, 0.5, '事实表粒度：用户 × 项目 × 日期；收藏次数、浏览次数为度量；用户维度/传承人维度保留 -1 未知行。', fs=7.0)
save(fig, 'ch5_fig1_star')

# ================================================================
# 图 6-1 总体架构（层间协议标注）
# ================================================================
fig, ax = canvas(10.5, 9.2, 120, 102)


def layer(y, h, title, items, color):
    ax.add_patch(FancyBboxPatch((6, y), 108, h, boxstyle='round,pad=0.5',
                                facecolor=color, edgecolor=C_EDGE, lw=LW_SHAPE))
    ax.text(10, y + h - 3.4, title, fontsize=FS_NODE_S, fontweight='bold', color=C_EDGE)
    for i, it in enumerate(items):
        ax.text(12 + i * 26, y + h / 2 - 3, it, fontsize=7.2, ha='left',
                va='center', linespacing=1.4, color=C_EDGE)


layer(82, 16, '表现层', ['Vue 3 + Bootstrap 5\n首页/详情/地图', '收藏/寄语/个人中心',
                     '传承人工作台', '管理后台/数据大屏'], '#EAF2FB')
layer(58, 16, '应用层（Flask 3.1.3）', ['90 个路由\nJWT + 角色装饰器', '业务接口\n收藏/寄语/浏览',
                                   '管理接口\nETL/备份/日志', '分析接口\n5 个存储过程'], C_PROC)
layer(38, 12, '数据访问层', ['pyodbc 5.3.0\n连接池 10，预热 3', '参数化 SQL\n事务提交/回滚',
                          '文件上传校验\nPillow'], '#F3F4F6')
layer(6, 22, '数据层（SQL Server 2025 / HeritageDB）',
      ['业务表 11 张\n分类/地区/用户/项目…', '数仓表 8 张\n6 维 + 2 事实',
       '13 视图 / 16 存储过程\n2 触发器 / 60 索引', '备份文件\nD:\\Backup\\*.bak'], C_DIM)
for y1, y2, lab in [(82, 74, 'HTTP / REST（JSON，本机演示）'), (58, 50, 'Python 函数调用'),
                    (38, 28, 'TDS / TCP 1433')]:
    arrow(ax, (52, y1), (52, y2), style='<|-|>', lw=LW_EMPH)
    note(ax, 56, (y1 + y2) / 2, lab, fs=7.2)
save(fig, 'ch6_fig1_arch')

# ================================================================
# 图 6-2 分析链路（区分数据符号与处理符号，补协议标注）
# ================================================================
fig, ax = canvas(13.6, 5.8, 176, 78)
store(ax, 2, 30, 28, 16, 'D1–D8', '业务表 11 张', fs=7.6)
proc(ax, 40, 30, 26, 16, 'ETL\n8 步 / 单事务', fs=8.0)
store(ax, 76, 30, 28, 16, 'D12–D19', '维度 6 + 事实 2', fs=7.4)
proc(ax, 114, 30, 26, 16, '存储过程\n热度/转化/CUBE', fs=8.0)
io(ax, 150, 30, 24, 16, '接口与大屏\nJSON/Excel', fs=7.8)

for x1, x2, lab in [(30, 40, 'T-SQL\n读取'), (66, 76, 'T-SQL\n单事务'),
                    (104, 114, 'T-SQL\n查询'), (140, 150, '结果集\nJSON')]:
    arrow(ax, (x1, 38), (x2, 38), fs=7.0)
    note(ax, (x1 + x2) / 2, 22, lab, fs=7.0, ha='center')
note(ax, 56, 27, '失败 → 整体回滚', fs=7.0, color='#B91C1C')
arrow(ax, (53, 30), (53, 24), color='#B91C1C', ls='--')
note(ax, 4, 10, '分析链路：写业务 → ETL 刷新数仓 → 存储过程计算 → 接口输出 → 大屏/导出；'
                '分析层只读数仓，不写业务表。数据符号用开口矩形，处理符号用圆角矩形。', fs=7.2)
save(fig, 'ch6_fig2_chain')
