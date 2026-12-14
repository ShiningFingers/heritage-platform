# -*- coding: utf-8 -*-
"""
演示数据分布调整脚本（可重复执行）
============================================================
目标：
  1) 收藏数拉开梯度：热门 40~50、中段 15~25、冷门 3~5；
  2) 浏览量同步拉开，并保持“浏览 ≫ 收藏”；
  3) 新增的收藏/浏览时间分散在最近 90 天内；
  4) 不清空、不覆盖现场用户数据：
     - 任何带“守护寄语”的收藏记录一律保留，绝不删除；
     - 只按目标数量补齐或删减“无寄语”的收藏；
     - 浏览量只增删本脚本自己写入的标记记录（IP 前缀 10.77.），
       现场产生的浏览记录一条都不动；
  5) 可重复执行：连跑多次结果一致（按目标数量收敛，不随机新增）。

实现说明：
  - 收藏表主键是 (用户ID, 非遗编号)，热门项目要 40~50 收藏就需要 40~50 个用户，
    现有 15 个正常用户不够，因此脚本会按需补建演示账号（只补缺，不修改任何已有账号）。
    新账号使用自然中文昵称，不出现 demo/seed 字样；演示登录请用 沈书言 / 123456。
    若不希望新增账号，可把 TARGETS 里的热门目标下调后再执行。
  - 浏览量用 IP 前缀 10.77. 标记为本脚本生成，便于重复执行时精确增删。
  - 执行完请到管理后台点“刷新数据(ETL)”，或调用 /api/admin/etl。
"""

import hashlib
import random
from datetime import datetime, timedelta

import pyodbc

CONN_STR = (
    r'DRIVER={ODBC Driver 18 for SQL Server};'
    r'SERVER=localhost;'
    r'DATABASE=HeritageDB;'
    r'Trusted_Connection=yes;'
    r'Encrypt=No;'
)

# 项目编号 -> (目标收藏数, 目标浏览总数)
TARGETS = {
    1: (25, 420),    # 方正剪纸（中）
    2: (48, 900),    # 海伦剪纸（热）
    3: (23, 380),    # 望奎皮影戏（中）
    4: (44, 850),    # 绥棱黑陶制作技艺（热）
    5: (20, 300),    # 秋林大列巴（中）
    6: (5, 90),      # 赫哲族鱼皮制作技艺（冷）
    7: (18, 260),    # 桦树皮制作技艺（中）
    8: (16, 220),    # 东北二人转（中）
    9: (4, 85),      # 赫哲族伊玛堪（冷）
    10: (3, 115),    # 鄂伦春族古伦木沓节（冷）
}

VIEW_IP_PREFIX = '10.77.'
VIEW_DAYS_SPAN = 90
DEMO_PASSWORD = '123456'

# 需要补建账号时优先使用的自然中文昵称（两到三字，不出现 demo/seed 字样）
DEMO_USER_NAMES = [
    '林小雨', '赵北川', '陈思远', '周雪宁', '王岚', '李念安', '张予桐',
    '刘知夏', '孙嘉禾', '吴沐阳', '郑清和', '冯书瑶', '何砚秋', '许南星',
    '邓若溪', '曹景行', '彭听雨', '苏半夏', '蒋云舒', '沈亦舟', '韩知微',
    '唐望舒', '谢明川', '于晚晴', '董笙', '白屿', '顾青', '江映月',
    '罗一诺', '秦朗', '薛见山', '程屿安', '陆朝歌',
]


def connect():
    return pyodbc.connect(CONN_STR)


def snapshot(cur, title):
    print(f"\n== {title} ==")
    cur.execute("""
        SELECT p.非遗编号, p.非遗名称,
               COUNT(f.用户ID) AS 收藏数,
               SUM(CASE WHEN f.守护寄语 IS NOT NULL AND LTRIM(RTRIM(f.守护寄语)) <> ''
                        THEN 1 ELSE 0 END) AS 寄语数,
               (SELECT COUNT(*) FROM 浏览记录 v WHERE v.非遗编号 = p.非遗编号) AS 浏览数
        FROM 非遗项目 p
        LEFT JOIN 收藏 f ON f.非遗编号 = p.非遗编号
        WHERE p.项目状态 = '上架'
        GROUP BY p.非遗编号, p.非遗名称
        ORDER BY p.非遗编号
    """)
    print("编号 | 项目 | 收藏 | 寄语 | 浏览")
    for r in cur.fetchall():
        print(f"{r[0]} | {r[1]} | {r[2]} | {r[3]} | {r[4]}")
    cur.execute("SELECT COUNT(*) FROM 收藏 WHERE 守护寄语 IS NOT NULL AND LTRIM(RTRIM(守护寄语)) <> ''")
    print("寄语总数:", cur.fetchone()[0])


def ensure_demo_users(cur, needed):
    """按需补建演示账号，不动已有账号。"""
    cur.execute("SELECT COUNT(*) FROM 普通用户 WHERE 用户状态 = '正常'")
    normal_count = cur.fetchone()[0]
    if normal_count >= needed:
        return 0, normal_count

    pwd = hashlib.sha256(DEMO_PASSWORD.encode('utf-8')).hexdigest().upper()
    cur.execute("SELECT 账号名 FROM 普通用户")
    used_names = {r[0] for r in cur.fetchall()}
    created = 0
    for account in DEMO_USER_NAMES:
        if normal_count >= needed:
            break
        if account in used_names:
            continue
        # 注册时间散布在近半年内，避免集中同一天
        reg_time = datetime.now() - timedelta(
            days=random.randint(2, 180),
            hours=random.randint(0, 8),
            minutes=random.randint(0, 59)
        )
        cur.execute("""
            INSERT INTO 普通用户 (账号名, 密码, 用户状态, 注册时间)
            VALUES (?, ?, '正常', ?)
        """, [account, pwd, reg_time])
        used_names.add(account)
        normal_count += 1
        created += 1
    return created, normal_count


def normal_user_ids(cur):
    cur.execute("SELECT 用户ID FROM 普通用户 WHERE 用户状态 = '正常' ORDER BY 用户ID")
    return [r[0] for r in cur.fetchall()]


def rebalance_favorites(cur, users):
    """按目标调整收藏；带寄语的记录永远保留。"""
    added = removed = 0
    for pid, (target, _) in TARGETS.items():
        cur.execute("""
            SELECT 用户ID, CASE WHEN 守护寄语 IS NOT NULL AND LTRIM(RTRIM(守护寄语)) <> ''
                               THEN 1 ELSE 0 END AS 有寄语
            FROM 收藏 WHERE 非遗编号 = ?
            ORDER BY 用户ID
        """, [pid])
        rows = [(r[0], int(r[1])) for r in cur.fetchall()]
        current = len(rows)

        if current > target:
            # 只删无寄语的收藏；优先删“从未写过寄语”的高编号用户（多为纯种子账号）
            deletable = [uid for uid, has_msg in rows if not has_msg]
            deleted = 0
            for uid in sorted(deletable, reverse=True):
                if current - deleted <= target:
                    break
                cur.execute("DELETE FROM 收藏 WHERE 用户ID = ? AND 非遗编号 = ?", [uid, pid])
                deleted += 1
            removed += deleted
        elif current < target:
            existing = {uid for uid, _ in rows}
            candidates = [uid for uid in users if uid not in existing]
            for uid in candidates[:target - current]:
                fav_time = datetime.now() - timedelta(seconds=random.randint(0, VIEW_DAYS_SPAN * 86400))
                cur.execute("""
                    INSERT INTO 收藏 (用户ID, 非遗编号, 收藏时间)
                    VALUES (?, ?, ?)
                """, [uid, pid, fav_time])
                added += 1
    return added, removed


def adjust_views(cur, pid, target):
    """浏览量只增删带 10.77. 标记的记录，现场浏览记录原样保留。"""
    cur.execute("SELECT COUNT(*) FROM 浏览记录 WHERE 非遗编号 = ?", [pid])
    total = cur.fetchone()[0]
    cur.execute("""
        SELECT COUNT(*) FROM 浏览记录
        WHERE 非遗编号 = ? AND IP地址 LIKE ?
    """, [pid, VIEW_IP_PREFIX + '%'])
    marked = cur.fetchone()[0]
    unmarked = total - marked
    goal = max(target, unmarked)
    need = goal - total

    added = removed = 0
    if need > 0:
        for i in range(need):
            view_time = datetime.now() - timedelta(seconds=random.randint(0, VIEW_DAYS_SPAN * 86400))
            ip = f"10.77.{pid}.{marked + i + 1}"
            cur.execute("""
                INSERT INTO 浏览记录 (用户ID, 非遗编号, 浏览时间, IP地址)
                VALUES (NULL, ?, ?, ?)
            """, [pid, view_time, ip])
            added += 1
    elif need < 0:
        cur.execute("""
            DELETE FROM (
                SELECT TOP (?) 浏览记录 FROM 浏览记录
                WHERE 非遗编号 = ? AND IP地址 LIKE ?
                ORDER BY 浏览ID DESC
            ) AS t
        """, [-need, pid, VIEW_IP_PREFIX + '%'])
        removed = -need
    return added, removed


def main():
    random.seed('heritage-demo-distribution-2026')
    conn = connect()
    cur = conn.cursor()

    snapshot(cur, '改前')
    created_users, normal_count = ensure_demo_users(cur, max(t for t, _ in TARGETS.values()))
    print(f"\n补建演示账号: {created_users} 个（正常用户共 {normal_count} 个）")

    users = normal_user_ids(cur)
    added_fav, removed_fav = rebalance_favorites(cur, users)

    added_view = removed_view = 0
    for pid, (_, view_target) in TARGETS.items():
        a, r = adjust_views(cur, pid, view_target)
        added_view += a
        removed_view += r

    conn.commit()
    print(f"收藏新增 {added_fav} 条、删除无寄语 {removed_fav} 条")
    print(f"浏览新增 {added_view} 条、删除本脚本标记 {removed_view} 条")

    snapshot(cur, '改后')
    cur.execute("""
        SELECT COUNT(*) FROM 收藏
        WHERE 守护寄语 IS NOT NULL AND LTRIM(RTRIM(守护寄语)) <> ''
    """)
    print("\n寄语总数（必须与改前一致）:", cur.fetchone()[0])

    cur.close()
    conn.close()
    print("\n完成。请到管理后台执行一次 ETL（POST /api/admin/etl 或页面点“刷新数据”）。")


if __name__ == '__main__':
    main()
