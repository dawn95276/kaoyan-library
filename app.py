# -*- coding: utf-8 -*-
"""考研资料库 · 本地服务入口。

日常使用：双击 `启动考研资料库.bat`（后台无窗口运行，浏览器页签关掉后自动退出）。
调试用：python app.py --console
"""

import argparse
import os
import webbrowser

from kaoyan import create_app
from kaoyan import runtime

app = create_app()


def main():
    parser = argparse.ArgumentParser(description="考研资料库本地服务")
    parser.add_argument("--console", action="store_true",
                        help="保留控制台窗口输出，便于调试（默认无窗口运行并写日志）")
    parser.add_argument("--port", type=int, default=int(os.environ.get("KAOYAN_PORT", "5000")))
    parser.add_argument("--no-browser", action="store_true", help="启动后不自动打开浏览器")
    args = parser.parse_args()

    log_path = runtime.setup_logging()
    host, port = "127.0.0.1", args.port
    url = "http://%s:%d" % (host, port)
    no_browser = args.no_browser or os.environ.get("KAOYAN_NO_BROWSER") == "1"

    if runtime.port_in_use(host, port):
        # 已经有一个实例在跑：直接把浏览器指过去，避免重复启动和端口报错
        runtime.logger.info("端口 %d 已被占用，判定服务已在运行：%s", port, url)
        if not no_browser:
            webbrowser.open(url)
        return

    runtime.logger.info("服务启动：%s（日志：%s）", url, log_path)
    if not no_browser:
        runtime.open_browser_later(url)

    # 关闭网页后自动退出（设置页可开关、可调超时）
    runtime.start_auto_exit(app)
    print("  Kaoyan Library is running: %s" % url)
    print("  Press Ctrl+C to stop\n")
    app.run(host=host, port=port, debug=False, threaded=True, use_reloader=False)


if __name__ == "__main__":
    main()
