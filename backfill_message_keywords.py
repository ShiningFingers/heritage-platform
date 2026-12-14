# -*- coding: utf-8 -*-
"""
历史寄语关键词回填（可重复执行）
=============================================================
数据源：app/static/js/danmaku_keywords.json（人工校过的词表）
目标表：HeritageDB.dbo.寄语关键词

规则：
1. 按「寄语文本」精确匹配 收藏 表；同一文本有多个作者时，全部回填；
2. 只做 INSERT，不 UPDATE / DELETE；
3. 某个 (用户ID, 非遗编号) 已有任意关键词行时直接跳过，绝不覆盖；
4. 不改动 收藏 表的 守护寄语 / 寄语时间 / 收藏时间；
5. 只接受原句的连续子串，最多 3 个，主词排在第 1 位。

用法：python backfill_message_keywords.py [--dry-run]
=============================================================
"""
import io
import json
import os
import sys

import pyodbc

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
JSON_PATH = os.path.join(BASE_DIR, 'app', 'static', 'js', 'danmaku_keywords.json')

CONN_STR = (
    r'DRIVER={ODBC Driver 18 for SQL Server};'
    r'SERVER=localhost;'
    r'DATABASE=HeritageDB;'
    r'Trusted_Connection=yes;'
    r'Encrypt=No;'
)

DRY_RUN = '--dry-run' in sys.argv


def load_word_dict():
    """读取词表：{hash: {text, keywords, primary, fallback}} -> {text: [words]}"""
    with io.open(JSON_PATH, 'r', encoding='utf-8') as f:
        raw = json.load(f)
    entries = raw.get('words', raw)
    by_text = {}
    for _, item in entries.items():
        if not isinstance(item, dict):
            continue
        text = (item.get('text') or '').strip()
        words = item.get('keywords') or []
        if not text or not isinstance(words, list):
            continue
        primary = item.get('primary') or ''
        cleaned = []
        for word in words:
            if not isinstance(word, str):
                continue
            word = word.strip()
            if not word or word in cleaned:
                continue
            if '|' in word:                       # 分隔符会破坏接口拼接
                continue
            if len(word) > 30:                    # NVARCHAR(30)
                continue
            if word not in text:                  # 必须是原句子串
                continue
            cleaned.append(word)
        if not cleaned:
            continue
        # 主词排第 1 位
        if primary in cleaned:
            cleaned.remove(primary)
            cleaned.insert(0, primary)
        by_text[text] = cleaned[:3]
    return by_text


def main():
    word_dict = load_word_dict()
    print('词表条目：%d 条（按文本去重）' % len(word_dict))

    conn = pyodbc.connect(CONN_STR)
    cursor = conn.cursor()

    inserted_rows = 0
    touched_messages = 0
    skipped_existing = 0
    unmatched_texts = []

    for text, words in word_dict.items():
        cursor.execute(
            "SELECT 用户ID, 非遗编号 FROM 收藏 "
            "WHERE LTRIM(RTRIM(守护寄语)) = ?",
            text
        )
        rows = cursor.fetchall()
        if not rows:
            unmatched_texts.append(text)
            continue
        for user_id, pid in rows:
            cursor.execute(
                "SELECT COUNT(*) FROM 寄语关键词 WHERE 用户ID = ? AND 非遗编号 = ?",
                user_id, pid
            )
            if cursor.fetchone()[0] > 0:
                skipped_existing += 1
                continue
            if not DRY_RUN:
                for order, word in enumerate(words, 1):
                    cursor.execute(
                        "INSERT INTO 寄语关键词 (用户ID, 非遗编号, 关键词, 排序) "
                        "VALUES (?, ?, ?, ?)",
                        user_id, pid, word, order
                    )
            inserted_rows += len(words)
            touched_messages += 1

    if not DRY_RUN:
        conn.commit()

    # ---- 回填后核对 ----
    cursor.execute(
        "SELECT COUNT(*) FROM 收藏 "
        "WHERE 守护寄语 IS NOT NULL AND LTRIM(RTRIM(守护寄语)) <> ''"
    )
    msg_total = cursor.fetchone()[0]

    cursor.execute(
        "SELECT COUNT(*) FROM (SELECT DISTINCT 用户ID, 非遗编号 FROM 寄语关键词) t"
    )
    kw_messages = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM 寄语关键词")
    kw_total = cursor.fetchone()[0]

    avg_words = (kw_total / kw_messages) if kw_messages else 0

    print('---- 结果 ----')
    print('本次写入词行数：%d（涉及寄语条数：%d）' % (inserted_rows, touched_messages))
    print('已有词而跳过：%d 条' % skipped_existing)
    if unmatched_texts:
        print('词表中未匹配到收藏记录的文本：%d 条' % len(unmatched_texts))
        for t in unmatched_texts[:5]:
            print('   -', t)
    print('有寄语的收藏条数：%d' % msg_total)
    print('有关键词的条数：%d' % kw_messages)
    print('平均词数：%.2f（%d 词 / %d 条）' % (avg_words, kw_total, kw_messages))

    cursor.close()
    conn.close()


if __name__ == '__main__':
    main()
