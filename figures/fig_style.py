# -*- coding: utf-8 -*-
"""课程报告全部配图的统一视觉规范。

一套规范：线宽、字号、配色、圆角、箭头样式。
所有生成脚本（gen_dfd.py / gen_flow.py / gen_model.py）都从这里取样式，
保证整套图风格一致。
"""
import os

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import (FancyBboxPatch, Rectangle, Polygon,
                                FancyArrowPatch, Ellipse)

plt.rcParams['font.sans-serif'] = ['Microsoft YaHei', 'SimHei', 'SimSun']
plt.rcParams['axes.unicode_minus'] = False

OUT = os.path.dirname(os.path.abspath(__file__))

# ------------------------------------------------------------------
# 一、统一配色
# ------------------------------------------------------------------
C_ENTITY = '#E8F1FB'      # 外部实体 / 业务表
C_PROC = '#FFF1DE'        # 处理过程 / 事实表
C_STORE = '#F4F4F4'       # 数据存储
C_DEC = '#E9F6E9'         # 判定
C_TERM = '#E8F1FB'        # 起止
C_IO = '#F1F1F1'          # 输入输出
C_WEAK = '#FBE8E8'        # 弱实体
C_HEAD = '#CFE0F3'        # 实体/表头
C_DIM = '#E9F6E9'         # 维度表
C_FACT = '#FFF1DE'        # 事实表
C_EDGE = '#2F3B4A'        # 统一描边色
C_TEXT = '#1F2937'
C_NOTE = '#4B5563'
C_WARN = '#B45309'

# 二、统一线宽与圆角
LW_SHAPE = 1.1            # 图元描边
LW_LINE = 1.0             # 连线
LW_EMPH = 1.4             # 强调线（外框、主链路）
ARROW_SCALE = 10          # 箭头大小
ROUND_PROC = 1.2          # 处理过程圆角
ROUND_TERM = 3.0          # 起止圆角（胶囊形）
PAD = 0.30                # 圆角框外扩

# 三、统一字号
FS_NODE = 9.0             # 图元内文字
FS_NODE_S = 8.4           # 图元内小字
FS_EDGE = 8.0             # 连线标注
FS_NOTE = 7.4             # 图内注释
FS_TITLE = 9.5            # 图内小标题
FS_BOX = 8.6              # 模型图属性文字


def canvas(w, h, xmax, ymax, ymin=0):
    fig, ax = plt.subplots(figsize=(w, h), dpi=200)
    ax.set_xlim(0, xmax)
    ax.set_ylim(ymin, ymax)
    ax.axis('off')
    return fig, ax


# ------------------------------------------------------------------
# 四、统一图元
# ------------------------------------------------------------------
def box(ax, x, y, w, h, text, fs=FS_NODE, fc=C_PROC, lw=LW_SHAPE, z=2, ls='-'):
    """直角矩形（处理过程 / 表）。"""
    ax.add_patch(Rectangle((x, y), w, h, facecolor=fc, edgecolor=C_EDGE,
                           lw=lw, ls=ls, zorder=z))
    if text:
        ax.text(x + w / 2, y + h / 2, text, ha='center', va='center',
                fontsize=fs, color=C_TEXT, linespacing=1.45, zorder=z + 1)


def proc(ax, x, y, w, h, text, fs=FS_NODE, fc=C_PROC, lw=LW_SHAPE, z=2):
    """圆角矩形（处理过程）。"""
    ax.add_patch(FancyBboxPatch((x, y), w, h,
                                boxstyle=f'round,pad={PAD},rounding_size={ROUND_PROC}',
                                facecolor=fc, edgecolor=C_EDGE, lw=lw, zorder=z))
    ax.text(x + w / 2, y + h / 2, text, ha='center', va='center',
            fontsize=fs, color=C_TEXT, linespacing=1.45, zorder=z + 1)


def term(ax, x, y, w, h, text, fs=FS_NODE, fc=C_TERM, lw=LW_SHAPE, z=2):
    """起止框（胶囊形），只用于“开始/结束”。"""
    ax.add_patch(FancyBboxPatch((x, y), w, h,
                                boxstyle=f'round,pad={PAD},rounding_size={ROUND_TERM}',
                                facecolor=fc, edgecolor=C_EDGE, lw=lw, zorder=z))
    ax.text(x + w / 2, y + h / 2, text, ha='center', va='center',
            fontsize=fs, color=C_TEXT, linespacing=1.4, zorder=z + 1)


def dec(ax, x, y, w, h, text, fs=FS_NODE, fc=C_DEC, lw=LW_SHAPE, z=2):
    """判定菱形。"""
    ax.add_patch(Polygon([(x + w / 2, y), (x + w, y + h / 2),
                          (x + w / 2, y + h), (x, y + h / 2)],
                         closed=True, facecolor=fc, edgecolor=C_EDGE,
                         lw=lw, zorder=z))
    ax.text(x + w / 2, y + h / 2, text, ha='center', va='center',
            fontsize=fs, color=C_TEXT, linespacing=1.3, zorder=z + 1)


def io(ax, x, y, w, h, text, fs=FS_NODE, fc=C_IO, lw=LW_SHAPE, z=2, d=3.0):
    """输入/输出平行四边形。"""
    ax.add_patch(Polygon([(x + d, y), (x + w, y), (x + w - d, y + h), (x, y + h)],
                         closed=True, facecolor=fc, edgecolor=C_EDGE,
                         lw=lw, zorder=z))
    ax.text(x + w / 2, y + h / 2, text, ha='center', va='center',
            fontsize=fs, color=C_TEXT, linespacing=1.4, zorder=z + 1)


def store(ax, x, y, w, h, sid, text, fs=FS_BOX, idw=8.0):
    """标准数据存储：右侧开口矩形 + 左侧编号栏（无顶部多余横线）。"""
    ax.plot([x, x + w], [y + h, y + h], color=C_EDGE, lw=LW_SHAPE, zorder=2)
    ax.plot([x, x + w], [y, y], color=C_EDGE, lw=LW_SHAPE, zorder=2)
    ax.plot([x, x], [y, y + h], color=C_EDGE, lw=LW_SHAPE, zorder=2)
    ax.plot([x + idw, x + idw], [y, y + h], color=C_EDGE, lw=LW_SHAPE, zorder=2)
    ax.text(x + idw / 2, y + h / 2, sid, ha='center', va='center',
            fontsize=fs, color=C_TEXT, zorder=3)
    ax.text(x + idw + 1.6, y + h / 2, text, ha='left', va='center',
            fontsize=fs, color=C_TEXT, linespacing=1.35, zorder=3)


def table(ax, x, y, w, name, rows, fs=FS_BOX, head_fs=FS_NODE, weak=False,
          pk_n=0, partial_n=0, fc=C_ENTITY, row_h=2.5, head_h=5.2):
    """表格式实体：表头 + 属性行。

    pk_n      前若干行为主键（实线下划线）
    partial_n 主键之后的部分键行数（虚线下划线，用于弱实体）
    weak      弱实体：双线矩形
    """
    h = head_h + row_h * len(rows) + 1.4
    ax.add_patch(Rectangle((x, y), w, h, facecolor=fc, edgecolor=C_EDGE,
                           lw=LW_SHAPE, zorder=3))
    ax.add_patch(Rectangle((x, y + h - head_h), w, head_h, facecolor=C_HEAD,
                           edgecolor=C_EDGE, lw=LW_SHAPE, zorder=4))
    if weak:
        ax.add_patch(Rectangle((x + 1.0, y + 1.0), w - 2.0, h - 2.0,
                               facecolor='none', edgecolor=C_EDGE,
                               lw=0.8, zorder=4))
    ax.text(x + w / 2, y + h - head_h / 2, name, ha='center', va='center',
            fontsize=head_fs, fontweight='bold', color=C_TEXT, zorder=5)
    for i, r in enumerate(rows):
        yy = y + h - head_h - 1.2 - i * row_h
        ax.text(x + 1.6, yy, r, ha='left', va='center', fontsize=fs,
                color=C_TEXT, zorder=5)
        tw = text_w(r, fs)
        if i < pk_n:
            ax.plot([x + 1.5, x + 1.5 + tw], [yy - 0.85, yy - 0.85],
                    color=C_EDGE, lw=0.9, zorder=5)
        elif i < pk_n + partial_n:
            ax.plot([x + 1.5, x + 1.5 + tw], [yy - 0.85, yy - 0.85],
                    color=C_EDGE, lw=0.9, ls=(0, (2.2, 1.6)), zorder=5)
    return (x, y, w, h)


def text_w(s, fs=FS_BOX):
    return sum(1.85 if ord(ch) > 127 else 1.0 for ch in s) * fs / 7.0


def note(ax, x, y, text, fs=FS_NOTE, color=C_NOTE, ha='left', va='center'):
    ax.text(x, y, text, ha=ha, va=va, fontsize=fs, color=color, linespacing=1.5, zorder=6)


def note_box(ax, x, y, w, h, text, fs=FS_NOTE, color=C_WARN, ls='--'):
    """虚线注释框（替代原先用椭圆装说明文字的做法）。"""
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle='round,pad=0.3,rounding_size=1.2',
                                facecolor='none', edgecolor=color, lw=LW_SHAPE,
                                ls=ls, zorder=6))
    ax.text(x + w / 2, y + h / 2, text, ha='center', va='center',
            fontsize=fs, color=color, linespacing=1.45, zorder=7)


# ------------------------------------------------------------------
# 五、统一连线
# ------------------------------------------------------------------
def arrow(ax, p1, p2, label=None, rad=0.0, fs=FS_EDGE, lx=0, ly=1.6,
          color=C_EDGE, lw=LW_LINE, style='-|>', ls='-', label_bg=True, z=2):
    ax.add_patch(FancyArrowPatch(p1, p2, arrowstyle=style,
                                 mutation_scale=ARROW_SCALE, lw=lw, color=color,
                                 connectionstyle=f'arc3,rad={rad}',
                                 linestyle=ls, shrinkA=1, shrinkB=1, zorder=z))
    if label:
        mx = (p1[0] + p2[0]) / 2 + lx
        my = (p1[1] + p2[1]) / 2 + ly
        kw = dict(boxstyle='round,pad=0.15', fc='white', ec='none', alpha=0.9) if label_bg else None
        ax.text(mx, my, label, ha='center', va='center', fontsize=fs,
                color=C_TEXT, linespacing=1.3, bbox=kw, zorder=z + 1)


def poly_arrow(ax, pts, label=None, fs=FS_EDGE, lx=0, ly=1.6,
               color=C_EDGE, lw=LW_LINE, ls='-', z=2):
    """折线箭头（用于绕行避免交叉）；最后一段带箭头。"""
    for i in range(len(pts) - 2):
        ax.plot([pts[i][0], pts[i + 1][0]], [pts[i][1], pts[i + 1][1]],
                color=color, lw=lw, ls=ls, zorder=z)
    ax.add_patch(FancyArrowPatch(pts[-2], pts[-1], arrowstyle='-|>',
                                 mutation_scale=ARROW_SCALE, lw=lw, color=color,
                                 linestyle=ls, shrinkA=0, shrinkB=1, zorder=z))
    if label:
        mx = (pts[0][0] + pts[-1][0]) / 2 + lx
        my = (pts[0][1] + pts[-1][1]) / 2 + ly
        ax.text(mx, my, label, ha='center', va='center', fontsize=fs,
                color=C_TEXT, bbox=dict(boxstyle='round,pad=0.15', fc='white',
                                        ec='none', alpha=0.9), zorder=z + 1)


def line(ax, p1, p2, label=None, lx=0, ly=0, fs=FS_EDGE, dashed=False,
         color=C_EDGE, lw=LW_LINE, z=2):
    ax.plot([p1[0], p2[0]], [p1[1], p2[1]], color=color, lw=lw,
            ls='--' if dashed else '-', zorder=z)
    if label:
        mx, my = (p1[0] + p2[0]) / 2 + lx, (p1[1] + p2[1]) / 2 + ly
        ax.text(mx, my, label, ha='center', va='center', fontsize=fs,
                color=C_TEXT, bbox=dict(boxstyle='round,pad=0.15', fc='white',
                                        ec='none', alpha=0.92), zorder=z + 1)


def bracket(ax, x, y1, y2, width=3.0, side='left', color=C_EDGE, lw=LW_LINE):
    """分组花括号：把若干存储归为一组，便于用一条带总称的数据流连接。"""
    s = 1 if side == 'right' else -1
    ax.plot([x, x + s * width], [y2, y2], color=color, lw=lw, zorder=2)
    ax.plot([x, x + s * width], [y1, y1], color=color, lw=lw, zorder=2)
    ax.plot([x + s * width, x + s * width], [y1, y2], color=color, lw=lw, zorder=2)
    mid = (y1 + y2) / 2
    ax.plot([x + s * width, x + s * width * 1.6], [mid, mid], color=color, lw=lw, zorder=2)


def save(fig, name):
    fig.tight_layout(pad=0.2)
    fig.savefig(os.path.join(OUT, name + '.png'), bbox_inches='tight',
                facecolor='white', dpi=200)
    plt.close(fig)
    print('saved', name + '.png')
