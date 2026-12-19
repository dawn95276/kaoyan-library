# -*- coding: utf-8 -*-
"""学习数据聚合：时长、连续打卡、倒计时、热力图。"""

from datetime import date, datetime, timedelta

from ..db import query


def minutes_by_subject():
    rows = query("SELECT subject_id, COALESCE(SUM(minutes), 0) AS m FROM study_logs GROUP BY subject_id")
    return {row["subject_id"]: row["m"] for row in rows}


def week_minutes():
    monday = date.today() - timedelta(days=date.today().weekday())
    row = query("SELECT COALESCE(SUM(minutes), 0) AS m FROM study_logs WHERE log_date >= ?",
                (monday.isoformat(),), one=True)
    return row["m"]


def today_minutes(day=None):
    day = day or date.today()
    row = query("SELECT COALESCE(SUM(minutes), 0) AS m FROM study_logs WHERE log_date = ?",
                (day.isoformat(),), one=True)
    return row["m"]


def study_streak():
    """连续打卡天数：今天还没记录时从昨天开始算，避免白天打断。"""
    rows = query("SELECT DISTINCT log_date FROM study_logs WHERE minutes > 0 ORDER BY log_date DESC")
    days = {row["log_date"] for row in rows}
    cursor = date.today()
    if cursor.isoformat() not in days:
        cursor -= timedelta(days=1)
    streak = 0
    while cursor.isoformat() in days:
        streak += 1
        cursor -= timedelta(days=1)
    return streak


def countdown_info(settings):
    """根据设置里的考试日期计算倒计时。"""
    try:
        target = datetime.strptime(settings.get("exam_date", ""), "%Y-%m-%d").date()
    except ValueError:
        return None
    days = (target - date.today()).days
    return {
        "target": target,
        "days": days,
        "passed": days < 0,
        "label": settings.get("exam_name") or "考研初试",
    }


def greeting():
    hour = datetime.now().hour
    if hour < 5:
        return "夜深了"
    if hour < 11:
        return "早上好"
    if hour < 13:
        return "中午好"
    if hour < 18:
        return "下午好"
    return "晚上好"


def daily_series(days=14):
    """最近 N 天每天的专注分钟数，用于柱状图。"""
    series = []
    for offset in range(days - 1, -1, -1):
        day = date.today() - timedelta(days=offset)
        row = query("SELECT COALESCE(SUM(minutes), 0) AS m FROM study_logs WHERE log_date = ?",
                    (day.isoformat(),), one=True)
        series.append({"date": day, "minutes": row["m"],
                       "label": "%d/%d" % (day.month, day.day)})
    return series


def heatmap_data(weeks=13):
    """按周一对齐的每日热力数据（默认 13 周 ≈ 91 天）。"""
    start = date.today() - timedelta(days=weeks * 7 - 1)
    start -= timedelta(days=start.weekday())
    values = {row["log_date"]: row["m"] for row in query(
        "SELECT log_date, SUM(minutes) AS m FROM study_logs WHERE log_date >= ? GROUP BY log_date",
        (start.isoformat(),))}
    cells = []
    cursor = start
    while cursor <= date.today():
        minutes = values.get(cursor.isoformat(), 0)
        level = 0
        if minutes >= 180:
            level = 4
        elif minutes >= 90:
            level = 3
        elif minutes >= 30:
            level = 2
        elif minutes > 0:
            level = 1
        cells.append({"date": cursor, "minutes": minutes, "level": level})
        cursor += timedelta(days=1)
    return cells
