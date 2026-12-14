# -*- coding: utf-8 -*-
"""
修复 er图.drawio 中的XML注释双横杠问题
XML注释中不能包含 '--'，否则解析报错
"""

import re

path = r"D:\大型数据库系统项目\基于数据仓库与多维数据分析的非遗项目数据库应用系统——设计与实现\er图.drawio"

with open(path, "r", encoding="utf-8") as f:
    content = f.read()

# 找到所有注释并修复其中的 --
def fix_comment(match):
    comment = match.group(1)
    # 把注释内容中的 -- 替换成 -
    fixed = comment.replace("--", "-")
    return "<!--" + fixed + "-->"

# 匹配XML注释
pattern = r'<!--(.*?)-->'
new_content, count = re.subn(pattern, fix_comment, content, flags=re.DOTALL)

with open(path, "w", encoding="utf-8") as f:
    f.write(new_content)

print(f"修复了 {count} 处注释中的双横杠问题")
print(f"文件已保存: {path}")
