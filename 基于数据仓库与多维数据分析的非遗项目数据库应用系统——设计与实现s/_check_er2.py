# -*- coding: utf-8 -*-
"""
重新检查ER图手绘 - 表格画法
实体用表格形式，属性写在实体内部
"""

import re
from html import unescape

path = r"D:\大型数据库系统项目\基于数据仓库与多维数据分析的非遗项目数据库应用系统——设计与实现\ER图手绘.drawio"

with open(path, "r", encoding="utf-8") as f:
    content = f.read()

print("=" * 60)
print("重新检查：表格画法 ER 图")
print("=" * 60)

# 1. 提取所有顶点
vertex_pattern = r'<mxCell\s+id="([^"]+)"[^>]*vertex="1"[^>]*>'
vertices = re.findall(vertex_pattern, content)

vertex_info = []
for vid in vertices:
    val_m = re.search(r'<mxCell\s+id="' + re.escape(vid) + r'"[^>]*value="([^"]*)"', content)
    val = val_m.group(1) if val_m else ""
    style_m = re.search(r'<mxCell\s+id="' + re.escape(vid) + r'"[^>]*style="([^"]*)"', content)
    style = style_m.group(1) if style_m else ""
    geo_m = re.search(r'<mxCell\s+id="' + re.escape(vid) + r'"[^>]*>.*?<mxGeometry\s+x="([^"]+)"\s+y="([^"]+)"\s+width="([^"]+)"\s+height="([^"]+)"', content, re.DOTALL)
    x = float(geo_m.group(1)) if geo_m else 0
    y = float(geo_m.group(2)) if geo_m else 0
    w = float(geo_m.group(3)) if geo_m else 0
    h = float(geo_m.group(4)) if geo_m else 0
    
    # 判断类型
    vtype = "未知"
    if "rhombus" in style:
        vtype = "联系(菱形)"
    elif "ellipse" in style:
        vtype = "属性(椭圆)"
    else:
        vtype = "实体/表格(矩形)"
    
    # 解析value中的HTML内容，提取每一行
    # 把 <div>、<br>、<hr> 等都换成换行
    clean = val
    clean = re.sub(r'<hr[^>]*>', '\n---\n', clean)
    clean = re.sub(r'<br[^>]*>', '\n', clean)
    clean = re.sub(r'</div>', '\n', clean)
    clean = re.sub(r'<div[^>]*>', '', clean)
    clean = re.sub(r'<[^>]+>', '', clean)  # 去掉其他HTML标签
    clean = unescape(clean)
    lines = [l.strip() for l in clean.split('\n') if l.strip()]
    
    vertex_info.append({
        "id": vid,
        "value_raw": val,
        "lines": lines,
        "type": vtype,
        "x": x, "y": y, "w": w, "h": h,
        "style": style
    })

# 2. 按类型分组
entities = [v for v in vertex_info if v["type"] == "实体/表格(矩形)"]
relations = [v for v in vertex_info if v["type"] == "联系(菱形)"]
ellipse_attrs = [v for v in vertex_info if v["type"] == "属性(椭圆)"]

print(f"\n实体（表格）: {len(entities)} 个")
for v in entities:
    title = v["lines"][0] if v["lines"] else "(空)"
    attrs = v["lines"][1:] if len(v["lines"]) > 1 else []
    pk_attrs = [l for l in attrs if 'style="text-decoration: underline"' in v["value_raw"] or '<u>' in v["value_raw"]]
    print(f"\n  [{v['id']}] {title}  ({len(attrs)} 个属性)")
    for attr in attrs:
        # 检查是否有下划线（主键）
        # 简化：在原始HTML中查找属性名附近是否有u标签
        is_pk = False
        # 提取带下划线的文本
        u_texts = re.findall(r'<u>([^<]+)</u>', v["value_raw"])
        for ut in u_texts:
            if ut.strip() in attr or attr.startswith(ut.strip()):
                is_pk = True
                break
        pk_mark = " 🔑(主键)" if is_pk else ""
        print(f"    · {attr}{pk_mark}")

print(f"\n联系（菱形）: {len(relations)} 个")
for v in relations:
    name = v["lines"][0] if v["lines"] else "(空)"
    print(f"  [{v['id']}] {name}")

if ellipse_attrs:
    print(f"\n椭圆属性: {len(ellipse_attrs)} 个")
    for v in ellipse_attrs:
        print(f"  [{v['id']}] {v['lines'][0] if v['lines'] else '(空)'}")

# 3. 提取所有连线
print()
print("=" * 60)
print("二、所有连线及两端连接")
print("=" * 60)

edge_pattern = r'<mxCell\s+id="([^"]+)"[^>]*edge="1"[^>]*source="([^"]+)"[^>]*target="([^"]+)"[^>]*>'
edges = re.findall(edge_pattern, content)

# 建立 id->简要信息 映射
id_map = {}
for v in vertex_info:
    name = v["lines"][0] if v["lines"] else "(空)"
    id_map[v["id"]] = f"{v['type'][:2]}:{name}"

for eid, src, tgt in edges:
    src_name = id_map.get(src, f"ID:{src}")
    tgt_name = id_map.get(tgt, f"ID:{tgt}")
    
    # 找连线标签
    label_pattern = r'<mxCell\s[^>]*parent="' + re.escape(eid) + r'"[^>]*edgeLabel[^>]*value="([^"]*)"'
    lbl_m = re.search(label_pattern, content)
    label = ""
    if lbl_m:
        raw = lbl_m.group(1)
        raw_clean = re.sub(r'<[^>]+>', '', raw).strip()
        raw_clean = unescape(raw_clean)
        label = raw_clean
    
    print(f"  {src_name}  →  {tgt_name}   标签: [{label}]")

# 4. 检查每个联系连接了哪些实体
print()
print("=" * 60)
print("三、各联系的两端（应该各连一个实体）")
print("=" * 60)

for rel in relations:
    rel_name = rel["lines"][0] if rel["lines"] else "(空)"
    connected = []
    for eid, src, tgt in edges:
        if src == rel["id"]:
            other = tgt
        elif tgt == rel["id"]:
            other = src
        else:
            continue
        
        other_v = next((v for v in vertex_info if v["id"] == other), None)
        if other_v:
            other_name = other_v["lines"][0] if other_v["lines"] else "(空)"
            # 获取连线标签
            label_pattern = r'<mxCell\s[^>]*parent="' + re.escape(eid) + r'"[^>]*edgeLabel[^>]*value="([^"]*)"'
            lbl_m = re.search(label_pattern, content)
            label = ""
            if lbl_m:
                raw = lbl_m.group(1)
                raw_clean = re.sub(r'<[^>]+>', '', raw).strip()
                raw_clean = unescape(raw_clean)
                label = raw_clean
            connected.append(f"{other_v['type'][:2]}:{other_name} [{label}]")
    
    print(f"\n  联系: {rel_name}")
    print(f"    连接对象数: {len(connected)}")
    for c in connected:
        print(f"      · {c}")

print()
print("=" * 60)
print("检查完成")
print("=" * 60)
