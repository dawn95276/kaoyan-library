# -*- coding: utf-8 -*-
"""资料服务：查询筛选、标签维护、文件落盘与删除。"""

import mimetypes
import os
import re
import uuid

from ..config import DATA_DIR, SORT_OPTIONS, UPLOAD_DIR
from ..db import execute, query
from ..utils import file_kind, now_str, safe_filename
from .search import match_ids, remove as remove_index, sync_material


def attach_tags(rows):
    """为资料行补充 tags_list 与 kind 字段。"""
    if not rows:
        return rows
    ids = [row["id"] for row in rows]
    holders = ",".join(["?"] * len(ids))
    tag_rows = query("""SELECT mt.material_id, t.name FROM material_tags mt
                        JOIN tags t ON t.id = mt.tag_id
                        WHERE mt.material_id IN (%s) ORDER BY t.name""" % holders, ids)
    mapping = {}
    for row in tag_rows:
        mapping.setdefault(row["material_id"], []).append(row["name"])
    for row in rows:
        row["tags_list"] = mapping.get(row["id"], [])
        row["kind"] = file_kind(row["file_name"]) if row["file_name"] else "note"
    return rows


def tags_of(material_id):
    rows = query("""SELECT t.name FROM material_tags mt JOIN tags t ON t.id = mt.tag_id
                    WHERE mt.material_id = ? ORDER BY t.name""", (material_id,))
    return [row["name"] for row in rows]


def set_tags(material_id, raw):
    """把逗号 / 顿号 / 空格分隔的标签写入数据库，并重建关联。"""
    execute("DELETE FROM material_tags WHERE material_id = ?", (material_id,))
    names = [n.strip() for n in re.split(r"[,，、;；\s]+", raw or "") if n.strip()]
    seen = set()
    for name in names:
        if name in seen or len(name) > 20:
            continue
        seen.add(name)
        execute("INSERT OR IGNORE INTO tags (name) VALUES (?)", (name,))
        tag_id = query("SELECT id FROM tags WHERE name = ?", (name,), one=True)["id"]
        execute("INSERT OR IGNORE INTO material_tags (material_id, tag_id) VALUES (?, ?)",
                (material_id, tag_id))
    sync_material(material_id)


def fetch_materials(subject_ids=None, keyword="", category="", status="", tag="",
                    sort="new", limit=200):
    """按科目范围与筛选条件查询资料列表；有关键词时按全文索引相关度排序。"""
    keyword = (keyword or "").strip()
    ranked_ids = None
    if keyword:
        ranked_ids = match_ids("material", keyword, subject_ids, limit=max(limit * 4, 200))
        if not ranked_ids:
            return []

    sql = """SELECT m.*, s.name AS subject_name, s.slug AS subject_slug,
                    s.color AS subject_color, s.parent_id AS subject_parent_id
             FROM materials m JOIN subjects s ON s.id = m.subject_id WHERE 1 = 1"""
    args = []

    if subject_ids:
        sql += " AND m.subject_id IN (%s)" % ",".join(["?"] * len(subject_ids))
        args.extend(subject_ids)
    if ranked_ids is not None:
        sql += " AND m.id IN (%s)" % ",".join(["?"] * len(ranked_ids))
        args.extend(ranked_ids)
    if category:
        sql += " AND m.category = ?"
        args.append(category)
    if status:
        sql += " AND m.status = ?"
        args.append(status)
    if tag:
        sql += """ AND EXISTS (SELECT 1 FROM material_tags mt JOIN tags t ON t.id = mt.tag_id
                               WHERE mt.material_id = m.id AND t.name = ?)"""
        args.append(tag)

    if ranked_ids is None:
        sql += " ORDER BY " + SORT_OPTIONS.get(sort, SORT_OPTIONS["new"])
    sql += " LIMIT ?"
    args.append(limit)

    rows = [dict(row) for row in query(sql, args)]
    if ranked_ids is not None:
        order = {mid: index for index, mid in enumerate(ranked_ids)}
        rows.sort(key=lambda row: order.get(row["id"], len(order)))
    return attach_tags(rows)


def get_material(material_id):
    row = query("""SELECT m.*, s.name AS subject_name, s.slug AS subject_slug,
                          s.color AS subject_color, s.parent_id AS subject_parent_id
                   FROM materials m JOIN subjects s ON s.id = m.subject_id
                   WHERE m.id = ?""", (material_id,), one=True)
    if not row:
        return None
    material = dict(row)
    material["kind"] = file_kind(material["file_name"]) if material["file_name"] else "note"
    return material


def mark_viewed(material_id):
    execute("UPDATE materials SET view_count = view_count + 1, last_viewed_at = ? WHERE id = ?",
            (now_str(), material_id))


def related_materials(subject_id, exclude_id, limit=4):
    rows = query("""SELECT m.*, s.name AS subject_name, s.slug AS subject_slug, s.color AS subject_color
                    FROM materials m JOIN subjects s ON s.id = m.subject_id
                    WHERE m.subject_id = ? AND m.id != ?
                    ORDER BY m.created_at DESC LIMIT ?""", (subject_id, exclude_id, limit))
    return attach_tags([dict(row) for row in rows])


def _file_size(abs_path):
    try:
        return os.path.getsize(abs_path)
    except OSError:
        return 0


def create_file_material(subject, storage, title, category="其他", description=""):
    """把上传的文件存到 data/uploads/<科目 slug>/ 下并写入资料记录。"""
    original = safe_filename(storage.filename)
    if not original:
        return None
    folder = os.path.join(UPLOAD_DIR, subject["slug"])
    os.makedirs(folder, exist_ok=True)
    stored_name = "%s_%s" % (uuid.uuid4().hex[:10], original)
    abs_path = os.path.join(folder, stored_name)
    storage.save(abs_path)

    mime = mimetypes.guess_type(original)[0] or "application/octet-stream"
    stamp = now_str()
    material_id = execute(
        """INSERT INTO materials (subject_id, title, category, description, file_path,
                                  file_name, file_size, mime, status, progress,
                                  created_at, updated_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'todo', 0, ?, ?)""",
        (subject["id"], title, category, description,
         os.path.relpath(abs_path, DATA_DIR).replace("\\", "/"),
         original, _file_size(abs_path), mime, stamp, stamp),
    )
    sync_material(material_id)
    return material_id


def create_text_material(subject, title, content_text, category="笔记", description=""):
    """保存一份纯文本 / Markdown 资料。"""
    stamp = now_str()
    material_id = execute(
        """INSERT INTO materials (subject_id, title, category, description, content_text,
                                  file_size, mime, status, progress, created_at, updated_at)
           VALUES (?, ?, ?, ?, ?, ?, 'text/markdown', 'todo', 0, ?, ?)""",
        (subject["id"], title, category, description, content_text,
         len(content_text.encode("utf-8")), stamp, stamp),
    )
    sync_material(material_id)
    return material_id


def delete_material(material_id):
    """删除资料记录，同时清理磁盘文件与检索索引。"""
    material = query("SELECT * FROM materials WHERE id = ?", (material_id,), one=True)
    if not material:
        return None
    if material["file_path"]:
        abs_path = os.path.join(DATA_DIR, material["file_path"])
        if os.path.exists(abs_path):
            try:
                os.remove(abs_path)
            except OSError:
                pass
    execute("DELETE FROM materials WHERE id = ?", (material_id,))
    remove_index("material", material_id)
    return dict(material)
