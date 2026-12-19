# -*- coding: utf-8 -*-
"""全文检索服务：SQLite FTS5（trigram 分词）统一索引资料 / 知识点 / 笔记。

设计要点：
- 三类对象共用一张 FTS5 虚表 search_index，用 kind + ref_id 标识记录；
  rowid 由 kind 的偏移量 + ref_id 确定，便于按记录精确增删；
- trigram 分词让中文能命中词中间的内容（例如「据结构」命中「数据结构」），
  但 FTS5 的 trigram 至少需要 3 个字，1–2 字关键词回退到 LIKE 子串匹配；
- 新建 / 修改 / 删除时由业务代码调用 sync_* 自动同步，也可 rebuild_index() 全量重建。
"""

import re
from html import escape

from ..db import execute, query
from .subjects import subject_scope

MIN_MATCH_LEN = 3
KIND_LABELS = {"material": "资料", "knowledge": "知识点", "note": "笔记"}

# 三类对象的 rowid 区间，保证同一个 fts 表内不冲突
_ROWID_BASE = {"material": 0, "knowledge": 1000000000, "note": 2000000000}


def _rowid(kind, ref_id):
    return _ROWID_BASE[kind] + int(ref_id)


def _write(kind, ref_id, subject_id, chapter_id, title, body, tags):
    """按 rowid 覆盖写入一行索引（先删后插，避免 FTS5 多行残留）。"""
    rowid = _rowid(kind, ref_id)
    execute("DELETE FROM search_index WHERE rowid = ?", (rowid,))
    execute(
        """INSERT INTO search_index (rowid, kind, ref_id, subject_id, chapter_id, title, body, tags)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (rowid, kind, int(ref_id), subject_id, chapter_id,
         title or "", body or "", tags or ""),
    )


def remove(kind, ref_id):
    execute("DELETE FROM search_index WHERE rowid = ?", (_rowid(kind, ref_id),))


def _chapter_of(text, subject_id):
    """按章节关键词给资料 / 笔记猜一个章节，供「按章节筛选」使用。"""
    if not subject_id or not text:
        return None
    from .knowledge import classify  # 延迟导入，避免与 knowledge 服务循环依赖
    return classify(text[:4000], subject_id).get("chapter_id")


# ------------------------------------------------------------------ 索引同步

def sync_material(material_id):
    row = query("SELECT * FROM materials WHERE id = ?", (material_id,), one=True)
    if not row:
        remove("material", material_id)
        return
    tags = " ".join(item["name"] for item in query(
        """SELECT t.name FROM material_tags mt JOIN tags t ON t.id = mt.tag_id
           WHERE mt.material_id = ? ORDER BY t.name""", (material_id,)))
    body = "\n".join(part for part in (row["description"], row["file_name"],
                                       row["content_text"]) if part)
    guess_text = " ".join(part for part in (row["title"], row["description"],
                                            (row["content_text"] or "")[:2000]) if part)
    _write("material", material_id, row["subject_id"],
           _chapter_of(guess_text, row["subject_id"]),
           row["title"], body, tags)


def sync_note(note_id):
    row = query("SELECT * FROM notes WHERE id = ?", (note_id,), one=True)
    if not row:
        remove("note", note_id)
        return
    guess_text = " ".join(part for part in (row["title"], (row["content"] or "")[:2000]) if part)
    _write("note", note_id, row["subject_id"],
           _chapter_of(guess_text, row["subject_id"]),
           row["title"], row["content"], "")


def sync_knowledge(point_id):
    row = query(
        """SELECT k.*, c.name AS chapter_name, c.parent_id AS chapter_parent,
                  sec.name AS section_name, sec.parent_id AS section_parent
           FROM knowledge_points k
           LEFT JOIN chapters c ON c.id = k.chapter_id
           LEFT JOIN chapters sec ON sec.id = k.section_id
           WHERE k.id = ?""", (point_id,), one=True)
    if not row:
        remove("knowledge", point_id)
        return
    # 统一存到「章节」层级：有小节时取小节所属章节，方便按章节筛选
    chapter_id = row["chapter_id"]
    if not chapter_id and row["section_id"]:
        chapter_id = row["section_parent"] or row["section_id"]
    tags = " ".join(part for part in (row["chapter_name"], row["section_name"]) if part)
    _write("knowledge", point_id, row["subject_id"], chapter_id,
           row["title"], row["content"], tags)


# ------------------------------------------------------------------ 重建索引

def _ids(sql):
    return [row["id"] for row in query(sql)]


def rebuild_index():
    """全量重建：清空后按资料 / 知识点 / 笔记重新写入。"""
    execute("DELETE FROM search_index")
    material_ids = _ids("SELECT id FROM materials")
    knowledge_ids = _ids("SELECT id FROM knowledge_points")
    note_ids = _ids("SELECT id FROM notes")
    for material_id in material_ids:
        sync_material(material_id)
    for point_id in knowledge_ids:
        sync_knowledge(point_id)
    for note_id in note_ids:
        sync_note(note_id)
    return {"material": len(material_ids), "knowledge": len(knowledge_ids),
            "note": len(note_ids)}


def ensure_index():
    """索引为空但库里已有内容时自动重建一次（首次升级或索引被清空）。"""
    if query("SELECT COUNT(*) AS c FROM search_index", one=True)["c"]:
        return 0
    total = 0
    for table in ("materials", "knowledge_points", "notes"):
        total += query("SELECT COUNT(*) AS c FROM %s" % table, one=True)["c"]
    if not total:
        return 0
    return sum(rebuild_index().values())


def index_stats():
    rows = query("SELECT kind, COUNT(*) AS c FROM search_index GROUP BY kind")
    by_kind = {row["kind"]: row["c"] for row in rows}
    return {"total": sum(by_kind.values()), "by_kind": by_kind}


# -------------------------------------------------------------------- 检索

def _filters(kind, subject_ids, chapter_id):
    clauses, args = [], []
    if kind:
        clauses.append("kind = ?")
        args.append(kind)
    if subject_ids:
        clauses.append("subject_id IN (%s)" % ",".join(["?"] * len(subject_ids)))
        args.extend(subject_ids)
    if chapter_id:
        clauses.append("chapter_id = ?")
        args.append(chapter_id)
    return clauses, args


def _raw_rows(keyword, kind="", subject_ids=None, chapter_id=None, limit=60):
    """返回按相关度排好序的索引行；3 字以上走 MATCH，1–2 字回退 LIKE。"""
    clauses, args = _filters(kind, subject_ids, chapter_id)
    where_extra = (" AND " + " AND ".join(clauses)) if clauses else ""
    if len(keyword) >= MIN_MATCH_LEN:
        sql = ("SELECT kind, ref_id, subject_id, chapter_id, title, body, tags,"
               " bm25(search_index, 0.0, 0.0, 0.0, 0.0, 8.0, 1.0, 3.0) AS score"
               " FROM search_index WHERE search_index MATCH ?" + where_extra +
               " ORDER BY score LIMIT ?")
        return [dict(row) for row in query(sql, ['"%s"' % keyword.replace('"', '""')]
                                           + args + [limit])]

    like = "%%%s%%" % keyword
    sql = ("SELECT kind, ref_id, subject_id, chapter_id, title, body, tags, 0.0 AS score"
           " FROM search_index WHERE (title LIKE ? OR body LIKE ? OR tags LIKE ?)" +
           where_extra)
    rows = [dict(row) for row in query(sql, [like, like, like] + args)]
    rows.sort(key=lambda row: _fallback_score(row, keyword), reverse=True)
    return rows[:limit]


def _fallback_score(row, keyword):
    score = 0
    for field, weight in (("title", 10), ("tags", 5), ("body", 1)):
        if keyword in (row.get(field) or ""):
            score += weight
    return score


def highlight(text, keyword):
    """把关键词包成 <mark>；先转义再匹配，返回可直接输出的安全 HTML。"""
    escaped = escape(text or "")
    if not keyword:
        return escaped
    pattern = re.escape(escape(keyword))
    return re.sub(pattern, lambda match: "<mark>%s</mark>" % match.group(0),
                  escaped, flags=re.IGNORECASE)


def _snippet(text, keyword, width=110):
    text = re.sub(r"\s+", " ", text or "").strip()
    if not text:
        return ""
    position = text.lower().find(keyword.lower())
    if position < 0:
        return text[:width] + ("…" if len(text) > width else "")
    start = max(0, position - width // 3)
    end = min(len(text), start + width)
    return ("…" if start else "") + text[start:end] + ("…" if end < len(text) else "")


def match_ids(kind, keyword, subject_ids=None, limit=500):
    """给列表页复用：返回按相关度排序的 ref_id 列表。"""
    keyword = (keyword or "").strip()
    if not keyword:
        return []
    return [row["ref_id"] for row in _raw_rows(keyword, kind, subject_ids, None, limit)]


def search(keyword, kind="", subject_slug="", chapter_id=None, limit=60):
    """统一检索入口：返回带高亮片段与科目 / 章节信息的结果列表。"""
    keyword = (keyword or "").strip()
    if not keyword:
        return []
    subject_ids = None
    if subject_slug:
        subject, subject_ids = subject_scope(subject_slug)
        if not subject:
            return []

    rows = _raw_rows(keyword, kind, subject_ids, chapter_id, limit)
    if not rows:
        return []

    subject_map = {row["id"]: dict(row) for row in query(
        "SELECT id, name, slug, color FROM subjects")}
    chapter_map = {row["id"]: row["name"] for row in query("SELECT id, name FROM chapters")}

    results = []
    for row in rows:
        subject = subject_map.get(row["subject_id"])
        results.append({
            "kind": row["kind"],
            "kind_label": KIND_LABELS.get(row["kind"], "记录"),
            "ref_id": row["ref_id"],
            "title_html": highlight(row["title"], keyword),
            "snippet_html": highlight(_snippet(row["body"], keyword), keyword),
            "tags": (row["tags"] or "").split(),
            "subject": subject,
            "chapter_name": chapter_map.get(row["chapter_id"]),
            "score": row["score"],
        })
    return results
