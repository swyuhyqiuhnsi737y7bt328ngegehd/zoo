# SPDX-License-Identifier: Apache-2.0
# -*- coding: utf-8 -*-
"""巡逻终端守护进程：crash 自动重启，端口占用自动等待。"""
import os
import subprocess
import sys
import time

BASE = os.path.dirname(os.path.abspath(__file__))
os.chdir(BASE)

while True:
    try:
        p = subprocess.Popen([sys.executable, "-X", "utf8", "zoo_ui_server.py"],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        p.wait()
    except KeyboardInterrupt:
        break
    except Exception as e:
        print("supervisor:", e)
    time.sleep(1.5)
