# -*- coding: utf-8 -*-
"""PDF 拆页工具：解析页码范围，把页面渲染成 PNG 供识别。"""

import os
import re


def pdf_page_count(pdf_path):
    try:
        import pypdfium2 as pdfium
    except ImportError as exc:
        raise RuntimeError("缺少 pypdfium2，请运行 pip install pypdfium2") from exc
    try:
        document = pdfium.PdfDocument(pdf_path)
        total = len(document)
        document.close()
        return total
    except Exception as exc:
        raise RuntimeError("无法读取 PDF：%s" % exc) from exc


def parse_page_range(expression, total, max_pages=20):
    """支持 "3"、"2-5"、"1,4,7-9"，留空表示从第 1 页开始（最多 max_pages 页）。"""
    expression = (expression or "").strip().lower()
    if not expression or expression in ("all", "全部"):
        return list(range(1, min(total, max_pages) + 1))

    pages = set()
    for part in re.split(r"[,，;；\s]+", expression):
        if not part:
            continue
        match = re.match(r"^(\d+)(?:\s*-\s*(\d+))?$", part)
        if not match:
            raise ValueError("无法识别「%s」，请用 1-5,8 这样的格式" % part)
        start = int(match.group(1))
        end = int(match.group(2)) if match.group(2) else start
        if start > end:
            start, end = end, start
        if start < 1 or end > total:
            raise ValueError("页码超出范围：PDF 共 %d 页" % total)
        pages.update(range(start, end + 1))

    if not pages:
        raise ValueError("没有选择任何页面")
    if len(pages) > max_pages:
        raise ValueError("一次最多处理 %d 页，当前选择了 %d 页" % (max_pages, len(pages)))
    return sorted(pages)


def render_pages(pdf_path, pages, out_dir, scale=2.0):
    """把指定页渲染为 PNG，返回 [(页码, 图片绝对路径)]。"""
    try:
        import pypdfium2 as pdfium
    except ImportError as exc:
        raise RuntimeError("缺少 pypdfium2，请运行 pip install pypdfium2") from exc

    os.makedirs(out_dir, exist_ok=True)
    rendered = []
    try:
        document = pdfium.PdfDocument(pdf_path)
    except Exception as exc:
        raise RuntimeError("无法打开 PDF：%s" % exc) from exc

    try:
        for page_no in pages:
            try:
                page = document[page_no - 1]
                image = page.render(scale=scale).to_pil()
                target = os.path.join(out_dir, "page_%03d.png" % page_no)
                image.save(target, format="PNG")
                image.close()
                page.close()
                rendered.append((page_no, target))
            except Exception as exc:
                raise RuntimeError("第 %d 页渲染失败：%s" % (page_no, exc)) from exc
    finally:
        document.close()
    return rendered
