# -*- coding: utf-8 -*-
"""页面在线状态：记录每个标签页的最后心跳，用于「关闭网页后自动退出」。

- 前端每个标签页有自己的 tab_id，每 10 秒发一次心跳；
- 超过 AUTO_EXIT_TAB_TTL 没心跳的标签页视为已关闭，避免页面被强杀后服务永不退出；
- 只要还有一个标签页在心跳，就不退出；最后一个标签页关闭 / 心跳超时后才开始倒计时。
"""

import threading
import time

from ..config import AUTO_EXIT_TAB_TTL

_lock = threading.Lock()
_tabs = {}            # tab_id -> 最后一次心跳（time.monotonic）
_last_beat = None     # 最近一次任何标签页的心跳 / 离开时间


def touch(tab_id):
    """记录一次心跳。"""
    global _last_beat
    now = time.monotonic()
    with _lock:
        _tabs[tab_id] = now
        _last_beat = now
        # 清掉长期离线的标签，避免字典无限增长
        for key in [k for k, seen in _tabs.items() if now - seen > AUTO_EXIT_TAB_TTL * 3]:
            _tabs.pop(key, None)


def drop(tab_id):
    """标签页主动关闭（pagehide / beforeunload）。"""
    global _last_beat
    now = time.monotonic()
    with _lock:
        _tabs.pop(tab_id, None)
        _last_beat = now


def snapshot():
    """返回当前活跃标签数与「距上次心跳过了多久」（秒）。"""
    now = time.monotonic()
    with _lock:
        alive = sum(1 for seen in _tabs.values() if now - seen <= AUTO_EXIT_TAB_TTL)
        idle = None if _last_beat is None else now - _last_beat
    return {"tabs": alive, "idle": idle}


def should_exit(timeout):
    """没有任何活跃标签页、且最后一次心跳已超过 timeout 秒时返回 True。"""
    state = snapshot()
    if state["idle"] is None:
        # 还没有页面连过（刚启动、还没打开浏览器），不主动退出
        return False
    if state["tabs"]:
        return False
    return state["idle"] >= timeout


def reset():
    """清空状态（仅供测试使用）。"""
    global _last_beat
    with _lock:
        _tabs.clear()
        _last_beat = None
