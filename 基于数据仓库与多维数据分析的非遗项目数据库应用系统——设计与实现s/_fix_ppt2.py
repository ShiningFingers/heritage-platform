# -*- coding: utf-8 -*-
"""
彻底修复第14页所有未替换的文本
处理被拆成多段的<a:t>文本
"""

import re

slide14_path = r"D:\大型数据库系统项目\基于数据仓库与多维数据分析的非遗项目数据库应用系统——设计与实现\_ppt_unpacked\ppt\slides\slide14.xml"

with open(slide14_path, "r", encoding="utf-8") as f:
    content = f.read()

def replace_paragraph_text(xml, paragraph_contains, new_description):
    """
    找到包含特定文本的 <a:p> 段落，替换其中所有非粗体描述文本为新的描述
    保留第一个a:r（bullet + 粗体标题 + ：），把后面所有描述性的a:r合并替换
    """
    # 找到包含目标文本的位置
    idx = xml.find(paragraph_contains)
    if idx < 0:
        return xml, False
    
    # 往前找最近的 <a:p>
    p_start = xml.rfind("<a:p>", 0, idx)
    if p_start < 0:
        return xml, False
    
    # 往后找最近的 </a:p>
    p_end = xml.find("</a:p>", idx) + len("</a:p>")
    if p_end < 0:
        return xml, False
    
    old_p = xml[p_start:p_end]
    
    # 提取所有 <a:r>...</a:r>
    runs = re.findall(r'<a:r>.*?</a:r>', old_p, re.DOTALL)
    
    if len(runs) < 2:
        return xml, False
    
    # 找到描述性文本开始的位置（第一个非粗体的run，或"："之后的）
    # 策略：保留前几个run（bullet + 空格 + 粗体标题 + ：+ 空格），从第一个描述run开始替换
    
    # 找第一个包含"："的run（标题结束的标记）
    desc_start_idx = None
    for i, run in enumerate(runs):
        if "：" in run or ":</" in run:
            desc_start_idx = i + 1  # 下一个run开始是描述
            break
    
    if desc_start_idx is None or desc_start_idx >= len(runs):
        # 没找到"："，试试找粗体结束
        for i, run in enumerate(runs):
            if 'b="1"' not in run and i > 0:
                desc_start_idx = i
                break
    
    if desc_start_idx is None or desc_start_idx >= len(runs):
        return xml, False
    
    # 描述部分的第一个run - 把它的文本替换成新描述
    first_desc_run = runs[desc_start_idx]
    
    # 找到这个run中的<a:t>...</a:t>并替换内容
    # 保留所有格式（a:rPr），只改<a:t>里的文本
    new_first_desc_run = re.sub(
        r'(<a:t[^>]*>)([^<]*)(</a:t>)',
        lambda m: m.group(1) + " " + new_description + m.group(3),
        first_desc_run
    )
    
    # 构建新的段落：保留描述前的runs + 新的第一个描述run + 删掉后面多余的描述run
    # 但最后一个run可能是endParaRPr，需要保留
    # 简单做法：替换第一个描述run的内容，然后把后面多余的描述run清空（保留a:r结构但清空文本）
    
    new_runs = runs[:desc_start_idx + 1]  # 保留到第一个描述run
    new_runs[desc_start_idx] = new_first_desc_run  # 替换第一个描述run的内容
    
    # 把剩下的描述run（如果有的话）的文本清空，保留结构
    for i in range(desc_start_idx + 1, len(runs)):
        # 清空文本但保留结构
        emptied_run = re.sub(
            r'(<a:t[^>]*>)([^<]*)(</a:t>)',
            r'\1\3',
            runs[i]
        )
        new_runs.append(emptied_run)
    
    # 重新构建段落
    new_p = old_p
    for old_run, new_run in zip(runs, new_runs):
        new_p = new_p.replace(old_run, new_run, 1)
    
    new_xml = xml[:p_start] + new_p + xml[p_end:]
    return new_xml, True


# ============================================================
# 修复要点3：双库架构设计
# ============================================================
content, ok = replace_paragraph_text(
    content,
    "双库架构设计",
    "业务库（3NF）支撑日常运营，数据仓库（星型模型）支撑多维决策，实现OLTP与OLAP双引擎驱动。"
)
print(f"双库架构描述: {'✅ 成功' if ok else '❌ 失败'}")

# ============================================================
# 修复要点4：六大功能模块
# ============================================================
content, ok = replace_paragraph_text(
    content,
    "六大功能模块",
    "覆盖浏览收藏、搜索筛选、多维分析、后台管理、ETL同步、传承人服务六大模块，功能完整且边界清晰。"
)
print(f"六大功能模块描述: {'✅ 成功' if ok else '❌ 失败'}")

# ============================================================
# 检查：导言句末的冒号
# ============================================================
# 原始导言以"核心工作："结尾，新导言以"核心成果如下"结尾
# 应该已经被替换了，但可能"："在另一个run里
# 检查一下
if "本次课程设计围绕非遗数字化保护主题" in content:
    print("  ✅ 总结导言已替换")
else:
    print("  ⚠️ 总结导言可能未完全替换")

with open(slide14_path, "w", encoding="utf-8") as f:
    f.write(content)

print("\n第14页修复完成")
