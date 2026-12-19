# -*- coding: utf-8 -*-
"""章节体系服务：科目下的章节 / 小节增删改、排序与使用量统计。"""

from ..db import execute, query
from .search import sync_knowledge
from .subjects import children_of, get_subject_by_id, subject_tree


def leaf_subjects():
    """可维护章节的科目：没有子板块的科目 + 408 的四个子板块。"""
    leaves = []
    for subject in subject_tree():
        if subject["children"]:
            leaves.extend(subject["children"])
        else:
            leaves.append(subject)
    return leaves


def get_chapter(chapter_id):
    row = query("SELECT * FROM chapters WHERE id = ?", (chapter_id,), one=True)
    return dict(row) if row else None


def chapter_counts():
    """返回 {chapter_id: 知识点数量}，小节与章节分别统计。"""
    counts = {}
    for row in query("""SELECT chapter_id, COUNT(*) AS c FROM knowledge_points
                        WHERE chapter_id IS NOT NULL GROUP BY chapter_id"""):
        counts[row["chapter_id"]] = row["c"]
    for row in query("""SELECT section_id, COUNT(*) AS c FROM knowledge_points
                        WHERE section_id IS NOT NULL GROUP BY section_id"""):
        counts[row["section_id"]] = counts.get(row["section_id"], 0) + row["c"]
    return counts


def chapter_tree(subject_id):
    """某科目下的章节列表，每个章节带 sections。"""
    rows = [dict(row) for row in query(
        "SELECT * FROM chapters WHERE subject_id = ? ORDER BY sort_order, id", (subject_id,))]
    counts = chapter_counts()
    chapters = []
    index = {}
    for row in rows:
        if row["parent_id"]:
            continue
        row["sections"] = []
        row["usage"] = counts.get(row["id"], 0)
        chapters.append(row)
        index[row["id"]] = row
    for row in rows:
        parent = index.get(row["parent_id"])
        if parent:
            row["usage"] = counts.get(row["id"], 0)
            parent["sections"].append(row)
    return chapters


def _next_order(subject_id, parent_id):
    row = query(
        "SELECT COALESCE(MAX(sort_order), 0) AS m FROM chapters "
        "WHERE subject_id = ? AND parent_id IS ?",
        (subject_id, parent_id), one=True)
    return (row["m"] or 0) + 1


def add_chapter(subject_id, name, keywords="", parent_id=None):
    subject = get_subject_by_id(subject_id)
    if not subject:
        return None
    if parent_id:
        parent = get_chapter(parent_id)
        if not parent or parent["subject_id"] != subject_id or parent["parent_id"]:
            return None
    return execute(
        """INSERT INTO chapters (subject_id, parent_id, name, keywords, sort_order)
           VALUES (?, ?, ?, ?, ?)""",
        (subject_id, parent_id, name, keywords, _next_order(subject_id, parent_id)),
    )


def update_chapter(chapter_id, name, keywords=""):
    execute("UPDATE chapters SET name = ?, keywords = ? WHERE id = ?",
            (name, keywords, chapter_id))
    _resync_points(chapter_id)


def _points_of_chapter(chapter_id):
    return [row["id"] for row in query(
        """SELECT k.id FROM knowledge_points k
           WHERE k.chapter_id = ? OR k.section_id = ?
              OR k.section_id IN (SELECT id FROM chapters WHERE parent_id = ?)""",
        (chapter_id, chapter_id, chapter_id))]


def _resync_points(chapter_id):
    """章节 / 小节改名或删除后，刷新受影响知识点的检索索引。"""
    for point_id in _points_of_chapter(chapter_id):
        sync_knowledge(point_id)


def delete_chapter(chapter_id):
    point_ids = _points_of_chapter(chapter_id)
    execute("DELETE FROM chapters WHERE id = ?", (chapter_id,))
    for point_id in point_ids:
        sync_knowledge(point_id)


def move_chapter(chapter_id, direction):
    """在同一父节点下与相邻章节交换排序（direction: up / down）。"""
    chapter = get_chapter(chapter_id)
    if not chapter:
        return False
    siblings = [dict(row) for row in query(
        """SELECT id, sort_order FROM chapters
           WHERE subject_id = ? AND parent_id IS ?
           ORDER BY sort_order, id""",
        (chapter["subject_id"], chapter["parent_id"]))]
    position = next((i for i, row in enumerate(siblings) if row["id"] == chapter_id), -1)
    if position < 0:
        return False
    target = position - 1 if direction == "up" else position + 1
    if target < 0 or target >= len(siblings):
        return False

    first, second = siblings[position], siblings[target]
    execute("UPDATE chapters SET sort_order = ? WHERE id = ?", (second["sort_order"], first["id"]))
    execute("UPDATE chapters SET sort_order = ? WHERE id = ?", (first["sort_order"], second["id"]))
    return True


def subject_children(subject_id):
    return children_of(subject_id)
