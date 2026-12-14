# -*- coding: utf-8 -*-
"""
解析并检查用户手绘的ER图
对照 ER图绘制参考.md 中的设计规范
"""

import re

path = r"D:\大型数据库系统项目\基于数据仓库与多维数据分析的非遗项目数据库应用系统——设计与实现\ER图手绘.drawio"

with open(path, "r", encoding="utf-8") as f:
    content = f.read()

print(f"文件大小: {len(content)} 字符")
print()

# 1. 提取所有顶点（vertex=1）及其value
print("=" * 60)
print("一、所有顶点（实体/联系/属性）")
print("=" * 60)

vertex_pattern = r'<mxCell\s+id="([^"]+)"[^>]*vertex="1"[^>]*>'
vertices = re.findall(vertex_pattern, content)

vertex_info = []
for vid in vertices:
    # 找value
    val_m = re.search(r'<mxCell\s+id="' + re.escape(vid) + r'"[^>]*value="([^"]*)"', content)
    val = val_m.group(1) if val_m else ""
    # 找style
    style_m = re.search(r'<mxCell\s+id="' + re.escape(vid) + r'"[^>]*style="([^"]*)"', content)
    style = style_m.group(1) if style_m else ""
    # 找位置
    geo_m = re.search(r'<mxCell\s+id="' + re.escape(vid) + r'"[^>]*>.*?<mxGeometry\s+x="([^"]+)"\s+y="([^"]+)"\s+width="([^"]+)"\s+height="([^"]+)"', content, re.DOTALL)
    x = geo_m.group(1) if geo_m else "?"
    y = geo_m.group(2) if geo_m else "?"
    w = geo_m.group(3) if geo_m else "?"
    h = geo_m.group(4) if geo_m else "?"
    
    # 判断类型
    vtype = "未知"
    if "rhombus" in style:
        vtype = "联系(菱形)"
    elif "ellipse" in style:
        vtype = "属性(椭圆)"
    elif "rectangle" in style or "rounded=1" in style:
        vtype = "实体(矩形)"
    
    # 清理HTML标签
    clean_val = re.sub(r'<[^>]+>', '', val).strip()
    
    vertex_info.append({
        "id": vid,
        "value": clean_val,
        "type": vtype,
        "x": float(x) if x != "?" else 0,
        "y": float(y) if y != "?" else 0,
        "style": style[:50]
    })

# 按类型分组
entities = [v for v in vertex_info if v["type"] == "实体(矩形)"]
relations = [v for v in vertex_info if v["type"] == "联系(菱形)"]
attributes = [v for v in vertex_info if v["type"] == "属性(椭圆)"]

print(f"\n实体（矩形）: {len(entities)} 个")
for v in entities:
    print(f"  [{v['id']}] {v['value']}  (x={v['x']:.0f}, y={v['y']:.0f})")

print(f"\n联系（菱形）: {len(relations)} 个")
for v in relations:
    print(f"  [{v['id']}] {v['value']}  (x={v['x']:.0f}, y={v['y']:.0f})")

print(f"\n属性（椭圆）: {len(attributes)} 个")
for v in attributes:
    print(f"  [{v['id']}] {v['value']}  (x={v['x']:.0f}, y={v['y']:.0f})")

# 2. 提取所有连线
print()
print("=" * 60)
print("二、所有连线")
print("=" * 60)

edge_pattern = r'<mxCell\s+id="([^"]+)"[^>]*edge="1"[^>]*source="([^"]+)"[^>]*target="([^"]+)"[^>]*>'
edges = re.findall(edge_pattern, content)

# 建立 id->name 映射
id_map = {v["id"]: v["value"] for v in vertex_info}

print(f"\n共 {len(edges)} 条连线:")
for eid, src, tgt in edges:
    src_name = id_map.get(src, f"ID:{src}")
    tgt_name = id_map.get(tgt, f"ID:{tgt}")
    
    # 找连线标签（edgeLabel子元素）
    label_pattern = r'<mxCell\s[^>]*parent="' + re.escape(eid) + r'"[^>]*edgeLabel[^>]*value="([^"]*)"'
    lbl_m = re.search(label_pattern, content)
    label = re.sub(r'<[^>]+>', '', lbl_m.group(1)).strip() if lbl_m else ""
    
    # 找连线样式中的颜色
    style_m = re.search(r'<mxCell\s+id="' + re.escape(eid) + r'"[^>]*style="([^"]*)"', content)
    style = style_m.group(1) if style_m else ""
    stroke_color = ""
    sc_m = re.search(r'strokeColor=([^;]+)', style)
    if sc_m:
        stroke_color = sc_m.group(1)
    
    label_str = f"  [{label}]" if label else ""
    color_str = f"  color={stroke_color}" if stroke_color else ""
    print(f"  {src_name} → {tgt_name}{label_str}{color_str}")

# 3. 检查每个实体的属性数量
print()
print("=" * 60)
print("三、各实体属性统计（通过连线关联）")
print("=" * 60)

# 找出每个实体连接了多少个属性椭圆
for ent in entities:
    # 找从该实体出发的连线 或 指向该实体的连线
    connected_attrs = []
    connected_rels = []
    for eid, src, tgt in edges:
        if src == ent["id"]:
            other = tgt
        elif tgt == ent["id"]:
            other = src
        else:
            continue
        
        other_val = id_map.get(other, "")
        # 判断另一端是属性还是联系
        other_v = next((v for v in vertex_info if v["id"] == other), None)
        if other_v:
            if other_v["type"] == "属性(椭圆)":
                connected_attrs.append(other_val)
            elif other_v["type"] == "联系(菱形)":
                connected_rels.append(other_val)
    
    print(f"\n实体: {ent['value']}")
    print(f"  属性数: {len(connected_attrs)}")
    if connected_attrs:
        print(f"  属性列表: {', '.join(connected_attrs)}")
    print(f"  联系数: {len(connected_rels)}")
    if connected_rels:
        print(f"  联系列表: {', '.join(connected_rels)}")

# 4. 检查每个联系的两端
print()
print("=" * 60)
print("四、各联系的两端实体")
print("=" * 60)

for rel in relations:
    ends = []
    attrs = []
    for eid, src, tgt in edges:
        if src == rel["id"]:
            other = tgt
        elif tgt == rel["id"]:
            other = src
        else:
            continue
        
        other_v = next((v for v in vertex_info if v["id"] == other), None)
        if other_v:
            if other_v["type"] == "实体(矩形)":
                ends.append(other_v["value"])
            elif other_v["type"] == "属性(椭圆)":
                attrs.append(other_v["value"])
    
    print(f"\n联系: {rel['value']}")
    print(f"  两端实体: {' - '.join(ends) if ends else '未找到'}")
    print(f"  联系属性: {', '.join(attrs) if attrs else '无'}")

print()
print("=" * 60)
print("检查完成")
print("=" * 60)
