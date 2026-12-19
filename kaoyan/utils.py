# -*- coding: utf-8 -*-
"""通用工具：时间、文件识别、体积格式化与轻量 Markdown 渲染。"""

import os
import re
from datetime import datetime
from html import escape

IMAGE_EXT = {"png", "jpg", "jpeg", "gif", "webp", "bmp", "svg", "ico", "tif", "tiff"}
VIDEO_EXT = {"mp4", "webm", "ogv", "mov", "m4v", "mkv", "avi"}
AUDIO_EXT = {"mp3", "wav", "flac", "m4a", "ogg", "aac", "wma"}
TEXT_EXT = {"txt", "md", "markdown", "csv", "log", "json", "xml", "yml", "yaml",
            "py", "c", "cpp", "h", "hpp", "java", "js", "ts", "html", "css", "sql"}
WORD_EXT = {"doc", "docx", "rtf"}
EXCEL_EXT = {"xls", "xlsx"}
PPT_EXT = {"ppt", "pptx"}
ARCHIVE_EXT = {"zip", "rar", "7z", "tar", "gz"}

KIND_LABEL = {
    "pdf": "PDF", "image": "图片", "video": "视频", "audio": "音频", "text": "文本",
    "word": "Word", "excel": "Excel", "ppt": "PPT", "archive": "压缩包",
    "other": "文件", "note": "笔记",
}


def now_str():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def safe_filename(name, fallback="资料"):
    """保留中文的“安全文件名”：去掉路径与 Windows 非法字符。"""
    name = (name or "").replace("\\", "/").split("/")[-1]
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip(" .")
    if not name:
        return fallback
    if len(name) > 120:
        stem, ext = os.path.splitext(name)
        name = stem[:110] + ext
    return name


def file_ext(name):
    return os.path.splitext(name or "")[1].lower().lstrip(".")


def file_kind(name):
    """把文件归到便于图标与预览处理的大类。"""
    ext = file_ext(name)
    if ext == "pdf":
        return "pdf"
    if ext in IMAGE_EXT:
        return "image"
    if ext in VIDEO_EXT:
        return "video"
    if ext in AUDIO_EXT:
        return "audio"
    if ext in TEXT_EXT:
        return "text"
    if ext in WORD_EXT:
        return "word"
    if ext in EXCEL_EXT:
        return "excel"
    if ext in PPT_EXT:
        return "ppt"
    if ext in ARCHIVE_EXT:
        return "archive"
    return "other"


def human_size(size):
    try:
        size = float(size or 0)
    except (TypeError, ValueError):
        return "0 B"
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024 or unit == "TB":
            return ("%d %s" % (size, unit)) if unit == "B" else ("%.1f %s" % (size, unit))
        size /= 1024.0
    return "0 B"


def human_minutes(minutes):
    """把分钟数变成「3 小时 20 分」这种更好读的形式。"""
    minutes = int(minutes or 0)
    hour, minute = divmod(minutes, 60)
    if hour and minute:
        return "%d 小时 %d 分" % (hour, minute)
    if hour:
        return "%d 小时" % hour
    return "%d 分钟" % minute


def pretty_datetime(value, with_time=True):
    """'2026-12-19 14:30:00' -> '今天 14:30' / '12月19日 14:30'。"""
    if not value:
        return ""
    try:
        dt = datetime.strptime(str(value)[:19], "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return str(value)
    today = datetime.now()
    stamp = "今天" if dt.date() == today.date() else "%d月%d日" % (dt.month, dt.day)
    if dt.year != today.year:
        stamp = "%d年%s" % (dt.year, stamp)
    return "%s %s" % (stamp, dt.strftime("%H:%M")) if with_time else stamp


# ---------------------------------------------------------------- Markdown

def _inline(text):
    """行内标记：先转义 HTML，再替换轻量 Markdown 语法。"""
    text = escape(text)
    text = re.sub(r"`([^`]+)`", r"<code>\1</code>", text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"(?<!\*)\*([^*\n]+)\*(?!\*)", r"<em>\1</em>", text)
    text = re.sub(r"~~([^~\n]+)~~", r"<del>\1</del>", text)

    def link(match):
        label, url = match.group(1), match.group(2)
        if not re.match(r"^(https?://|mailto:|#|/)", url, re.I):
            return label
        return '<a href="%s" target="_blank" rel="noopener">%s</a>' % (url, label)

    text = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", link, text)
    return text


def md_to_html(text):
    """极简 Markdown 渲染：标题、列表、引用、代码块、行内样式、分割线。

    只覆盖笔记常用语法，零第三方依赖；先转义再渲染，避免 XSS。
    """
    if not text:
        return ""
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    html, buffer = [], []
    in_code, code_lines = False, []
    list_type = None  # 'ul' / 'ol'

    def flush_paragraph():
        if buffer:
            html.append("<p>%s</p>" % "<br>".join(buffer))
            buffer.clear()

    def close_list():
        nonlocal list_type
        if list_type:
            html.append("</%s>" % list_type)
            list_type = None

    for raw in lines:
        line = raw.rstrip()
        stripped = line.strip()

        if stripped.startswith("```"):
            if in_code:
                html.append("<pre><code>%s</code></pre>" % escape("\n".join(code_lines)))
                code_lines, in_code = [], False
            else:
                flush_paragraph()
                close_list()
                in_code = True
            continue
        if in_code:
            code_lines.append(raw)
            continue

        if not stripped:
            flush_paragraph()
            close_list()
            continue

        if re.match(r"^(-{3,}|\*{3,}|_{3,})$", stripped):
            flush_paragraph()
            close_list()
            html.append("<hr>")
            continue

        heading = re.match(r"^(#{1,6})\s+(.*)$", stripped)
        if heading:
            flush_paragraph()
            close_list()
            level = len(heading.group(1))
            html.append("<h%d>%s</h%d>" % (level, _inline(heading.group(2)), level))
            continue

        if stripped.startswith(">"):
            flush_paragraph()
            close_list()
            html.append("<blockquote>%s</blockquote>" % _inline(stripped.lstrip("> ").strip()))
            continue

        bullet = re.match(r"^[-*+]\s+(.*)$", stripped)
        ordered = re.match(r"^\d+[.)]\s+(.*)$", stripped)
        if bullet or ordered:
            flush_paragraph()
            want = "ul" if bullet else "ol"
            if list_type != want:
                close_list()
                html.append("<%s>" % want)
                list_type = want
            html.append("<li>%s</li>" % _inline((bullet or ordered).group(1)))
            continue

        buffer.append(_inline(stripped))

    if in_code and code_lines:
        html.append("<pre><code>%s</code></pre>" % escape("\n".join(code_lines)))
    flush_paragraph()
    if list_type:
        html.append("</%s>" % list_type)
    return "".join(html)
