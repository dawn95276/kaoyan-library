# -*- coding: utf-8 -*-
"""考研资料库 · 本地服务入口。

启动方式：python app.py
浏览器访问：http://127.0.0.1:5000
"""

import os
import webbrowser
from threading import Timer

from kaoyan import create_app

app = create_app()


if __name__ == "__main__":
    port = int(os.environ.get("KAOYAN_PORT", "5000"))
    url = "http://127.0.0.1:%d" % port
    print("\n  Kaoyan Library is running: %s" % url)
    print("  Press Ctrl+C to stop\n")
    Timer(1.0, lambda: webbrowser.open(url)).start()
    app.run(host="127.0.0.1", port=port, debug=False)
