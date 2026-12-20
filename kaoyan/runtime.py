# -*- coding: utf-8 -*-
"""进程级运行环境：无窗口日志、浏览器唤起、页面关闭后自动退出。

只有由 `app.py` 直接启动（双击 bat 或 python app.py）时才启用这些逻辑；
用 flask run / WSGI 方式部署时不会启动看门狗线程。
"""

import logging
import os
import re
import socket
import sys
import threading
import time
import webbrowser

from .config import (AUTO_EXIT_POLL, DEFAULT_SETTINGS, LOGS_DIR)
from .services import presence

LOG_PATH = os.path.join(LOGS_DIR, "server.log")
LOG_MAX_BYTES = 2 * 1024 * 1024

logger = logging.getLogger("kaoyan.runtime")


class _Tee(object):
    """把输出同时写到日志文件和控制台（pythonw 下没有控制台，只写文件）。"""

    ANSI = re.compile(r"\x1b\[[0-9;]*m")

    def __init__(self, handle, console=None):
        self.handle = handle
        self.console = console

    @property
    def encoding(self):
        return getattr(self.handle, "encoding", "utf-8")

    @property
    def errors(self):
        return getattr(self.handle, "errors", "replace")

    def write(self, text):
        if isinstance(text, (bytes, bytearray)):
            text = text.decode(self.encoding, "replace")
        text = self.ANSI.sub("", text or "")
        self.handle.write(text)
        if self.console is not None:
            try:
                self.console.write(text)
            except (OSError, ValueError):
                self.console = None
        return len(text)

    def flush(self):
        self.handle.flush()
        if self.console is not None:
            try:
                self.console.flush()
            except (OSError, ValueError):
                self.console = None

    def isatty(self):
        return False

    def fileno(self):
        return self.handle.fileno()


class _QuietPresence(logging.Filter):
    """心跳请求太频繁，不写进访问日志。"""

    def filter(self, record):
        return "/api/presence/" not in record.getMessage()


def setup_logging():
    """日志统一写到 logs/server.log；pythonw 下 stdout/stderr 为 None，必须接管。"""
    os.makedirs(LOGS_DIR, exist_ok=True)
    if os.path.exists(LOG_PATH) and os.path.getsize(LOG_PATH) > LOG_MAX_BYTES:
        try:
            os.replace(LOG_PATH, LOG_PATH + ".1")
        except OSError:
            pass

    handle = open(LOG_PATH, "a", encoding="utf-8", buffering=1)
    stream = _Tee(handle, sys.__stdout__)
    sys.stdout = stream
    sys.stderr = stream

    logging.basicConfig(stream=sys.stderr, level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s")
    for name in ("werkzeug", "kaoyan"):
        logging.getLogger(name).addFilter(_QuietPresence())
    logger.info("日志开始写入 %s", LOG_PATH)
    return LOG_PATH


def port_in_use(host, port):
    """端口已被占用说明已经有一个实例在跑（不设 SO_REUSEADDR，避免误判）。"""
    probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        probe.bind((host, port))
        return False
    except OSError:
        return True
    finally:
        probe.close()


def open_browser_later(url, delay=1.0):
    timer = threading.Timer(delay, lambda: webbrowser.open(url))
    timer.daemon = True
    timer.start()


def auto_exit_settings(app):
    """读取「关闭网页后自动退出」配置，返回 (是否启用, 超时秒数)。"""
    from .services.subjects import load_settings

    with app.app_context():
        values = load_settings()
    enabled = str(values.get("auto_exit_enabled", DEFAULT_SETTINGS["auto_exit_enabled"]))
    try:
        seconds = int(values.get("auto_exit_seconds") or DEFAULT_SETTINGS["auto_exit_seconds"])
    except (TypeError, ValueError):
        seconds = int(DEFAULT_SETTINGS["auto_exit_seconds"])
    return enabled not in ("", "0", "false", "False"), max(5, min(seconds, 3600))


def start_auto_exit(app):
    """启动看门狗线程：页面全部关闭且心跳超时后退出进程。"""
    thread = threading.Thread(target=_watch, args=(app,), name="kaoyan-auto-exit")
    thread.daemon = True
    thread.start()
    return thread


def _watch(app):
    while True:
        time.sleep(AUTO_EXIT_POLL)
        try:
            enabled, seconds = auto_exit_settings(app)
        except Exception as exc:  # noqa: BLE001 - 后台线程不能因为一次读库失败就退出
            logger.warning("读取自动退出配置失败：%s", exc)
            continue
        if not enabled:
            continue
        if presence.should_exit(seconds):
            shutdown(app, "浏览器页面已全部关闭，%d 秒内没有心跳，服务自动退出" % seconds)
            return


def shutdown(app, reason=""):
    """退出前关闭数据库连接，然后直接结束进程（释放端口）。"""
    if reason:
        logger.info(reason)
    try:
        _close_db(app)
    finally:
        logger.info("服务已停止，端口已释放")
        try:
            sys.stdout.flush()
            sys.stderr.flush()
        except (OSError, ValueError):
            pass
        os._exit(0)


def _close_db(app):
    """走一遍正常的连接建立 / 关闭，确保没有残留连接与未落盘的写操作。"""
    from .db import close_db, get_db

    with app.app_context():
        get_db()
        close_db()
