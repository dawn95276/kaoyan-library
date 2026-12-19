# -*- coding: utf-8 -*-
"""科目板块服务：科目树、设置读取、按科目汇总统计。"""

from ..db import execute, query
from .study import minutes_by_subject


def load_settings():
    return {row["key"]: row["value"] for row in query("SELECT key, value FROM settings")}


def save_settings(values):
    for key, value in values.items():
        execute("INSERT INTO settings (key, value) VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (key, str(value)))


def subject_tree(include_inactive=False):
    """返回顶层科目列表，每个科目带 children 子板块。

    默认只返回当前启用的科目；归档科目（切换方案后隐藏的空科目）不计入。
    """
    rows = query("SELECT * FROM subjects ORDER BY sort_order, id")
    nodes = {row["id"]: dict(row) for row in rows}
    for node in nodes.values():
        node["children"] = []
    roots = []
    for row in rows:
        node = nodes[row["id"]]
        if not include_inactive and not node.get("is_active", 1):
            continue
        parent = nodes.get(row["parent_id"])
        if parent:
            if include_inactive or parent.get("is_active", 1):
                parent["children"].append(node)
        elif row["parent_id"] is None:
            roots.append(node)
    return roots


def get_subject(slug):
    row = query("SELECT * FROM subjects WHERE slug = ?", (slug,), one=True)
    return dict(row) if row else None


def get_subject_by_id(subject_id):
    row = query("SELECT * FROM subjects WHERE id = ?", (subject_id,), one=True)
    return dict(row) if row else None


def children_of(subject_id):
    return [dict(row) for row in query(
        "SELECT * FROM subjects WHERE parent_id = ? ORDER BY sort_order", (subject_id,))]


def material_counts():
    rows = query("""SELECT subject_id,
                           COUNT(*) AS total,
                           SUM(CASE WHEN status = 'done' THEN 1 ELSE 0 END) AS done,
                           SUM(CASE WHEN status = 'learning' THEN 1 ELSE 0 END) AS learning,
                           COALESCE(SUM(file_size), 0) AS size
                    FROM materials GROUP BY subject_id""")
    return {row["subject_id"]: dict(row) for row in rows}


def note_counts():
    rows = query("SELECT subject_id, COUNT(*) AS c FROM notes GROUP BY subject_id")
    return {row["subject_id"]: row["c"] for row in rows}


def subject_overview():
    """给总览页用的科目树，附带资料 / 笔记 / 时长 / 完成度。"""
    counts = material_counts()
    notes = note_counts()
    minutes = minutes_by_subject()
    tree = subject_tree()

    for subject in tree:
        ids = [subject["id"]] + [child["id"] for child in subject["children"]]
        total = sum(counts.get(i, {}).get("total", 0) for i in ids)
        done = sum(counts.get(i, {}).get("done", 0) for i in ids)
        subject["stat"] = {
            "total": total,
            "done": done,
            "learning": sum(counts.get(i, {}).get("learning", 0) for i in ids),
            "notes": sum(notes.get(i, 0) for i in ids),
            "minutes": sum(minutes.get(i, 0) for i in ids),
            "percent": round(done * 100 / total) if total else 0,
        }
        for child in subject["children"]:
            data = counts.get(child["id"], {})
            child["stat"] = {
                "total": data.get("total", 0),
                "done": data.get("done", 0),
                "percent": round(data.get("done", 0) * 100 / data["total"]) if data.get("total") else 0,
            }
    return tree


def subject_scope(slug):
    """把 slug 展开成一组 subject_id：顶层科目包含其子板块。

    返回 (subject, subject_ids)；slug 不存在时返回 (None, [])。
    """
    subject = get_subject(slug)
    if not subject:
        return None, []
    if subject["parent_id"]:
        return subject, [subject["id"]]
    return subject, [subject["id"]] + [c["id"] for c in children_of(subject["id"])]
