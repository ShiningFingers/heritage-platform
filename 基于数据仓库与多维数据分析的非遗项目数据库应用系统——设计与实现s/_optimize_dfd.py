# -*- coding: utf-8 -*-
"""
0层数据流图优化脚本
功能：
1. 48条连线编号化（P1-01 ~ P6-09）
2. 按模块分色（6种颜色）
3. 右侧添加图例表格
"""

import re

path = r"D:\大型数据库系统项目\基于数据仓库与多维数据分析的非遗项目数据库应用系统——设计与实现\0层图new_优化版.drawio"

with open(path, "r", encoding="utf-8") as f:
    content = f.read()

orig_len = len(content)

edge_map = {
    # P1.0 浏览收藏 - 深蓝色
    "GALXqmliWhORpFkUqeu4-21": {"label": "P1-01", "color": "#2E5984", "desc": "登录/注册信息"},
    "GALXqmliWhORpFkUqeu4-23": {"label": "P1-02", "color": "#2E5984", "desc": "非遗列表/详情"},
    "GALXqmliWhORpFkUqeu4-29": {"label": "P1-03", "color": "#2E5984", "desc": "注册信息/用户信息更新"},
    "GALXqmliWhORpFkUqeu4-33": {"label": "P1-04", "color": "#2E5984", "desc": "收藏操作/取消收藏"},
    "GALXqmliWhORpFkUqeu4-25": {"label": "P1-05", "color": "#2E5984", "desc": "非遗项目数据（读）"},
    "GALXqmliWhORpFkUqeu4-27": {"label": "P1-06", "color": "#2E5984", "desc": "用户验证信息"},
    "GALXqmliWhORpFkUqeu4-31": {"label": "P1-07", "color": "#2E5984", "desc": "收藏列表/收藏状态"},
    # P2.0 搜索筛选 - 紫色
    "GALXqmliWhORpFkUqeu4-36": {"label": "P2-01", "color": "#6C3483", "desc": "搜索/筛选条件"},
    "GALXqmliWhORpFkUqeu4-38": {"label": "P2-02", "color": "#6C3483", "desc": "搜索结果/筛选结果"},
    "GALXqmliWhORpFkUqeu4-40": {"label": "P2-03", "color": "#6C3483", "desc": "非遗项目数据（搜索）"},
    "GALXqmliWhORpFkUqeu4-42": {"label": "P2-04", "color": "#6C3483", "desc": "分类信息"},
    "GALXqmliWhORpFkUqeu4-44": {"label": "P2-05", "color": "#6C3483", "desc": "地区信息"},
    # P3.0 多维分析 - 红色
    "GALXqmliWhORpFkUqeu4-46": {"label": "P3-01", "color": "#C0392B", "desc": "分析请求"},
    "GALXqmliWhORpFkUqeu4-51": {"label": "P3-02", "color": "#C0392B", "desc": "事实表数据"},
    "GALXqmliWhORpFkUqeu4-53": {"label": "P3-03", "color": "#C0392B", "desc": "维度表数据"},
    "GALXqmliWhORpFkUqeu4-48": {"label": "P3-04", "color": "#C0392B", "desc": "分析结果/报表"},
    # P4.0 后台管理 - 橙色
    "GALXqmliWhORpFkUqeu4-59": {"label": "P4-01", "color": "#E67E22", "desc": "非遗项目列表/详情"},
    "GALXqmliWhORpFkUqeu4-55": {"label": "P4-02", "color": "#E67E22", "desc": "后台操作请求"},
    "GALXqmliWhORpFkUqeu4-57": {"label": "P4-03", "color": "#E67E22", "desc": "操作结果/数据列表"},
    "add-19": {"label": "P4-04", "color": "#E67E22", "desc": "管理员信息（读）"},
    "add-21": {"label": "P4-05", "color": "#E67E22", "desc": "管理员信息（写）"},
    "add-23": {"label": "P4-06", "color": "#E67E22", "desc": "用户数据（读）"},
    "add-25": {"label": "P4-07", "color": "#E67E22", "desc": "用户数据（写）"},
    "add-27": {"label": "P4-08", "color": "#E67E22", "desc": "传承人信息（读）"},
    "add-29": {"label": "P4-09", "color": "#E67E22", "desc": "传承人信息（写）"},
    "add-31": {"label": "P4-10", "color": "#E67E22", "desc": "收藏数据（读）"},
    "add-33": {"label": "P4-11", "color": "#E67E22", "desc": "申报草稿（读）"},
    "add-35": {"label": "P4-12", "color": "#E67E22", "desc": "申报草稿（写）"},
    "add-37": {"label": "P4-13", "color": "#E67E22", "desc": "非遗项目数据（写）"},
    # P5.0 ETL - 灰色
    "add-39": {"label": "P5-01", "color": "#5D6D7E", "desc": "非遗项目数据（抽取）"},
    "add-41": {"label": "P5-02", "color": "#5D6D7E", "desc": "分类信息（抽取）"},
    "add-43": {"label": "P5-03", "color": "#5D6D7E", "desc": "地区信息（抽取）"},
    "add-45": {"label": "P5-04", "color": "#5D6D7E", "desc": "用户数据（抽取）"},
    "add-47": {"label": "P5-05", "color": "#5D6D7E", "desc": "传承人信息（抽取）"},
    "add-49": {"label": "P5-06", "color": "#5D6D7E", "desc": "收藏数据（抽取）"},
    "add-51": {"label": "P5-07", "color": "#5D6D7E", "desc": "事实表数据（写入）"},
    "add-53": {"label": "P5-08", "color": "#5D6D7E", "desc": "维度表数据（写入）"},
    "add-55": {"label": "P5-09", "color": "#5D6D7E", "desc": "ETL触发请求"},
    "add-57": {"label": "P5-10", "color": "#5D6D7E", "desc": "ETL执行结果"},
    # P6.0 传承人服务 - 绿色
    "add-1": {"label": "P6-01", "color": "#27AE60", "desc": "登录/申报/信息管理/审核查询"},
    "add-3": {"label": "P6-02", "color": "#27AE60", "desc": "登录/申报/审核状态/项目列表"},
    "add-5": {"label": "P6-03", "color": "#27AE60", "desc": "传承人信息（读）"},
    "add-7": {"label": "P6-04", "color": "#27AE60", "desc": "传承人信息（写）"},
    "add-9": {"label": "P6-05", "color": "#27AE60", "desc": "分类信息"},
    "add-11": {"label": "P6-06", "color": "#27AE60", "desc": "地区信息"},
    "add-13": {"label": "P6-07", "color": "#27AE60", "desc": "申报草稿（读）"},
    "add-15": {"label": "P6-08", "color": "#27AE60", "desc": "申报草稿（写）"},
    "add-17": {"label": "P6-09", "color": "#27AE60", "desc": "非遗项目数据"},
}

label_count = 0
color_count = 0

for edge_id, info in edge_map.items():
    # 1. 修改标签（edgeLabel子元素的value）
    label_pattern = r'(<mxCell\s[^>]*parent="' + re.escape(edge_id) + r'"[^>]*edgeLabel[^>]*value=")([^"]*)("[^>]*>)'
    new_content, n = re.subn(label_pattern, lambda m: m.group(1) + info["label"] + m.group(3), content)
    if n > 0:
        label_count += n
        content = new_content

    # 2. 修改连线颜色（在edge的style中添加strokeColor）
    edge_pattern = r'(<mxCell\s+id="' + re.escape(edge_id) + r'"[^>]*edge="1"[^>]*style=")([^"]*)("[^>]*>)'
    new_content, n = re.subn(edge_pattern, lambda m: (
        m.group(1) + "strokeColor=" + info["color"] + ";" + m.group(2) + m.group(3)
        if "strokeColor=" not in m.group(2)
        else m.group(0)
    ), content)
    if n > 0 and "strokeColor=" not in re.search(edge_pattern, content).group(2):
        color_count += n
        content = new_content

# 3. 添加图例表格
legend_x = 900
legend_y = 40
row_h = 20
num_w = 50
desc_w = 190
y = legend_y
legend_cells = []

legend_cells.append(
    f'<mxCell id="leg-title" value="数据流图例（48条，6模块）" '
    f'style="rounded=0;whiteSpace=wrap;html=1;fontStyle=1;fontSize=13;'
    f'fillColor=#1E3A5F;fontColor=#FFFFFF;strokeColor=#1E3A5F;" '
    f'vertex="1" parent="1">'
    f'<mxGeometry x="{legend_x}" y="{legend_y}" width="{num_w + desc_w}" height="26" as="geometry"/>'
    f'</mxCell>'
)
y += 30

modules = [
    ("P1 非遗浏览与收藏", "#2E5984", "P1"),
    ("P2 搜索与筛选", "#6C3483", "P2"),
    ("P3 数据仓库多维分析", "#C0392B", "P3"),
    ("P4 后台管理", "#E67E22", "P4"),
    ("P5 ETL数据加载", "#5D6D7E", "P5"),
    ("P6 传承人服务", "#27AE60", "P6"),
]

for mod_name, mod_color, mod_prefix in modules:
    entries = [(eid, info) for eid, info in edge_map.items() if info["label"].startswith(mod_prefix)]
    entries.sort(key=lambda x: x[1]["label"])

    # 模块标题行
    legend_cells.append(
        f'<mxCell id="leg-h-{mod_prefix}" value="{mod_name}（{len(entries)}条）" '
        f'style="rounded=0;whiteSpace=wrap;html=1;fontStyle=1;fontSize=11;'
        f'fillColor={mod_color};fontColor=#FFFFFF;strokeColor={mod_color};" '
        f'vertex="1" parent="1">'
        f'<mxGeometry x="{legend_x}" y="{y}" width="{num_w + desc_w}" height="{row_h}" as="geometry"/>'
        f'</mxCell>'
    )
    y += row_h

    for eid, info in entries:
        # 编号格
        legend_cells.append(
            f'<mxCell id="leg-n-{info["label"]}" value="{info["label"]}" '
            f'style="rounded=0;whiteSpace=wrap;html=1;fontSize=9;fontStyle=1;'
            f'align=center;verticalAlign=middle;fillColor=none;strokeColor={mod_color};" '
            f'vertex="1" parent="1">'
            f'<mxGeometry x="{legend_x}" y="{y}" width="{num_w}" height="{row_h}" as="geometry"/>'
            f'</mxCell>'
        )
        # 描述格
        legend_cells.append(
            f'<mxCell id="leg-d-{info["label"]}" value="{info["desc"]}" '
            f'style="rounded=0;whiteSpace=wrap;html=1;fontSize=9;'
            f'align=left;verticalAlign=middle;fillColor=none;strokeColor={mod_color};" '
            f'vertex="1" parent="1">'
            f'<mxGeometry x="{legend_x + num_w}" y="{y}" width="{desc_w}" height="{row_h}" as="geometry"/>'
            f'</mxCell>'
        )
        y += row_h
    y += 3

# 插入图例到root末尾
root_end = content.rfind("</root>")
content = content[:root_end] + "".join(legend_cells) + content[root_end:]

with open(path, "w", encoding="utf-8") as f:
    f.write(content)

print(f"原始大小: {orig_len} 字符")
print(f"最终大小: {len(content)} 字符")
print(f"修改标签数: {label_count}")
print(f"修改颜色数: {color_count}")
print(f"图例条目数: {len(edge_map)}")
print(f"保存到: {path}")
print("Done!")
