# -*- coding: utf-8 -*-
"""考试方案模块：切换预设方案，增删改科目与专业课子板块。"""

from flask import Blueprint, flash, redirect, render_template, request, url_for

from ..config import SCHEME_PRESETS
from ..services.schemes import (add_subject, apply_scheme, current_key,
                                current_preset, delete_subject, overview,
                                update_subject)

bp = Blueprint("schemes", __name__)


@bp.route("/schemes")
def index():
    return render_template(
        "schemes.html",
        page="schemes",
        presets=SCHEME_PRESETS,
        current=current_key(),
        current_info=current_preset(),
        subjects=overview(),
    )


@bp.route("/schemes/apply", methods=["POST"])
def apply():
    ok, message = apply_scheme(request.form.get("scheme", ""))
    flash(message, "success" if ok else "error")
    return redirect(url_for("schemes.index"))


@bp.route("/schemes/subjects/add", methods=["POST"])
def add():
    parent_id = request.form.get("parent_id", type=int)
    ok, message = add_subject(request.form.get("name", ""),
                              request.form.get("short_name", ""), parent_id)
    flash(message, "success" if ok else "error")
    return redirect(url_for("schemes.index"))


@bp.route("/schemes/subjects/<int:subject_id>/edit", methods=["POST"])
def edit(subject_id):
    ok, message = update_subject(subject_id, request.form.get("name", ""),
                                 request.form.get("short_name", ""))
    flash(message, "success" if ok else "error")
    return redirect(url_for("schemes.index"))


@bp.route("/schemes/subjects/<int:subject_id>/delete", methods=["POST"])
def delete(subject_id):
    ok, message = delete_subject(subject_id)
    flash(message, "success" if ok else "error")
    return redirect(url_for("schemes.index"))
