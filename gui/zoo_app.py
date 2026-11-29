# SPDX-License-Identifier: Apache-2.0
# -*- coding: utf-8 -*-
"""守夜人 · PySide6 本地界面（无网页）。

    python gui/zoo_app.py            # 语言层优先（4B，首次加载约 30 秒）
    python gui/zoo_app.py --template # 模板兜底，秒开
"""
from __future__ import annotations

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtCore import QThread, Signal, Qt
from PySide6.QtGui import QFont, QTextCursor
from PySide6.QtWidgets import (
    QApplication, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
    QListWidget, QMainWindow, QProgressBar, QPushButton, QSplitter,
    QTabWidget, QTextBrowser, QVBoxLayout, QWidget,
)

from zoo_ai import understand
from zoo_ai.session import GameSession

QSS = """
QMainWindow, QWidget { background: #05070a; color: #b8c9bf; }
QLabel { color: #b8c9bf; }
QLabel#title { color: #79f0b8; letter-spacing: 3px; font-size: 15px; }
QLabel#dim { color: #5d7268; font-size: 11px; }
QLabel#cpnum { color: #e8fff5; font-size: 26px; }
QLabel#stage { color: #79f0b8; font-size: 12px; letter-spacing: 2px; }
QLabel#park { padding: 4px 2px; }
QFrame#panel { border: 1px solid #16302a; }
QProgressBar { border: 1px solid #1d3a32; background: #0c1512; height: 10px; text-align: center; }
QProgressBar::chunk { background: #79f0b8; }
QTextBrowser { background: #070d0b; border: 1px solid #14261f; padding: 10px; color: #cbd9d1; }
QPushButton { background: transparent; border: 1px solid #1b332c; color: #c3d3ca;
              padding: 8px 12px; text-align: left; }
QPushButton:hover { border-color: #39705c; background: rgba(121,240,184,0.07); color: #eafff6; }
QPushButton:disabled { color: #43584f; border-color: #14261f; }
QLineEdit { background: #070d0b; border: 1px solid #1b332c; padding: 8px; color: #cfe0d7; }
QLineEdit:focus { border-color: #39705c; }
QTabWidget::pane { border: 1px solid #14261f; }
QTabBar::tab { background: #05070a; color: #5d7268; padding: 7px 16px; border: 0; }
QTabBar::tab:selected { color: #79f0b8; border-bottom: 2px solid #79f0b8; }
QListWidget { background: #070d0b; border: 1px solid #14261f; color: #9fb5a9; }
QListWidget::item:selected { background: #0e1c17; color: #79f0b8; }
"""


class Worker(QThread):
    finished = Signal(dict)

    def __init__(self, session: GameSession, action: dict):
        super().__init__()
        self.session = session
        self.action = action

    def run(self):
        try:
            self.finished.emit(self.session.act(self.action))
        except Exception as e:  # noqa: BLE001
            self.finished.emit({"error": str(e)})


class Window(QMainWindow):
    def __init__(self, session: GameSession):
        super().__init__()
        self.session = session
        self.worker = None
        self.setWindowTitle("守夜人 · 夜间巡逻终端")
        self.resize(1180, 760)
        self.setStyleSheet(QSS)
        self._build()
        self.refresh()
        self.render_choices(self.session.choices())
        self.man_list.setCurrentRow(0)
        self.append_narration("第 1 夜 · 22:00 · 值班室",
                              "记录时间 22:00。值班室。终端屏幕的刷新率是 60Hz。\n\n"
                              "本系统记录完毕。")

    # ---------- 布局 ----------
    def _build(self):
        root = QWidget()
        self.setCentralWidget(root)
        outer = QHBoxLayout(root)
        outer.setContentsMargins(14, 14, 14, 14)
        outer.setSpacing(12)

        # 左：状态
        scr_w = QApplication.primaryScreen().size().width()
        left = QFrame()
        left.setObjectName("panel")
        left.setFixedWidth(max(300, min(520, int(scr_w * 0.19))))
        lv = QVBoxLayout(left)
        lv.setContentsMargins(14, 14, 14, 14)
        self.title = QLabel("夜间巡逻系统 v4.7")
        self.title.setObjectName("title")
        lv.addWidget(self.title)
        self.sub = QLabel("收容矩阵 · 巡逻员 07")
        self.sub.setObjectName("dim")
        lv.addWidget(self.sub)

        self.cpnum = QLabel("CP 0.0%")
        self.cpnum.setObjectName("cpnum")
        lv.addWidget(self.cpnum)
        self.cpbar = QProgressBar()
        self.cpbar.setRange(0, 100)
        self.cpbar.setTextVisible(False)
        lv.addWidget(self.cpbar)
        self.stage = QLabel("清醒")
        self.stage.setObjectName("stage")
        lv.addWidget(self.stage)
        lv.addSpacing(10)

        grid = QGridLayout()
        grid.setVerticalSpacing(6)
        self.park_labels = {}
        for i, name in enumerate(["狮虎山", "灵长馆", "爬行馆", "海洋馆", "大象园区", "百鸟园"]):
            n = QLabel(name)
            s = QLabel("正常")
            s.setAlignment(Qt.AlignRight)
            self.park_labels[name] = s
            grid.addWidget(n, i, 0)
            grid.addWidget(s, i, 1)
        lv.addLayout(grid)
        lv.addSpacing(10)
        self.meta = QLabel("")
        self.meta.setObjectName("dim")
        lv.addWidget(self.meta)
        lv.addStretch(1)
        outer.addWidget(left)

        # 中：叙事
        center = QWidget()
        cv = QVBoxLayout(center)
        cv.setContentsMargins(0, 0, 0, 0)
        self.narr = QTextBrowser()
        self.narr.setOpenExternalLinks(False)
        cv.addWidget(self.narr, 1)

        self.choice_box = QVBoxLayout()
        self.choice_box.setSpacing(6)
        cv.addLayout(self.choice_box)

        row = QHBoxLayout()
        self.input = QLineEdit()
        self.input.setPlaceholderText("自由输入：去灵长馆 / 翻手册 / 我什么都不知道 / 问：CP 60% 是什么阶段")
        self.input.returnPressed.connect(self.send_text)
        self.send_btn = QPushButton("送入")
        self.send_btn.setFixedWidth(90)
        self.send_btn.clicked.connect(self.send_text)
        row.addWidget(self.input, 1)
        row.addWidget(self.send_btn)
        cv.addLayout(row)
        outer.addWidget(center, 1)

        # 右：手册/日志
        right = QTabWidget()
        right.setFixedWidth(max(330, min(560, int(scr_w * 0.21))))
        man = QWidget()
        mv = QVBoxLayout(man)
        mv.setContentsMargins(8, 8, 8, 8)
        self.man_list = QListWidget()
        self.man_list.addItems(list(self.session.manual().keys()))
        self.man_list.currentTextChanged.connect(self.show_page)
        self.man_text = QTextBrowser()
        mv.addWidget(self.man_list, 1)
        mv.addWidget(self.man_text, 2)
        right.addTab(man, "手册")
        self.log_text = QTextBrowser()
        right.addTab(self.log_text, "日志")
        outer.addWidget(right)

        self.status = self.statusBar()
        self.status.showMessage("就绪")

    # ---------- 渲染 ----------
    def refresh(self):
        st = self.session.st
        self.cpnum.setText(f"CP {st.cp:.1f}%")
        self.cpbar.setValue(int(st.cp))
        self.stage.setText(st.stage())
        for name, lab in self.park_labels.items():
            p = st.parks[name]
            txt = "异常" if p.abnormal else ("封锁" if p.locked else "正常")
            color = "#ff3b4e" if p.abnormal else ("#ffb347" if p.locked else "#5d7268")
            lab.setText(txt)
            lab.setStyleSheet(f"color: {color};")
        self.meta.setText(f"第 {st.night} 夜　{st.clock()}　{st.scene}\n"
                          f"异常园区 {st.abnormal_count()} 个")
        self.title.setText(f"夜间巡逻系统　第 {st.night} 夜")

    def append_narration(self, title: str, text: str):
        self.narr.append(f'<div style="color:#5d7268;font-size:11px;letter-spacing:2px;">{title}</div>')
        safe = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        for para in safe.split("\n\n"):
            self.narr.append(f'<p style="color:#cbd9d1;line-height:170%;margin:6px 0;">{para}</p>')
        self.narr.moveCursor(QTextCursor.End)

    def render_choices(self, choices):
        while self.choice_box.count():
            item = self.choice_box.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        for i, c in enumerate(choices):
            btn = QPushButton(f"{'ABCD'[i]}　{c['label']}\n　　{c['desc']}")
            btn.clicked.connect(lambda _, a=c["act"]: self.run_action(a))
            self.choice_box.addWidget(btn)

    def show_page(self, name: str):
        if name == "现场批注":
            body = (chr(10) + chr(10)).join(self.session.notes) or "（还没有）"
        else:
            body = self.session.manual().get(name, "")
        self.man_text.setPlainText(body)

    # ---------- 动作 ----------
    def run_action(self, action: dict):
        if self.worker and self.worker.isRunning():
            return
        self.set_busy(True, "语言层生成中…" if self.session.use_model else "结算中…")
        self.worker = Worker(self.session, action)
        self.worker.finished.connect(self.on_result)
        self.worker.start()

    def send_text(self):
        text = self.input.text().strip()
        if not text:
            return
        self.input.clear()
        if text.startswith(("问：", "问:", "?", "？")):
            from zoo_ai import qa
            q = text.split("：", 1)[-1].split(":", 1)[-1].lstrip("?？ ")
            self.append_narration(f"规则问答 · {self.session.st.clock()}", qa.answer(q))
            return
        it = understand.parse(text)
        mapping = {
            "move": {"kind": "move", "target": it.target},
            "look": {"kind": "look", "target": it.target or self.session.st.location},
            "read": {"kind": "read", "page": it.target or "规则"},
            "wait": {"kind": "wait", "seconds": 30},
            "hide": {"kind": "hide"},
            "run": {"kind": "run"},
            "answer": {"kind": "answer", "question": text, "text": it.arg},
            "sign": {"kind": "sign", "text": it.arg},
        }
        if it.kind not in mapping or (it.kind == "move" and not it.target):
            self.append_narration("输入未识别", "可用：去狮虎山 / 看水母 / 翻手册 / 等 30 秒 / 反锁值班室 / 我什么都不知道")
            return
        self.run_action(mapping[it.kind])

    def on_result(self, res: dict):
        self.set_busy(False, f"就绪 · {res.get('source','—')}")
        if "error" in res:
            self.append_narration("错误", res["error"])
            return
        self.append_narration(f"第 {self.session.st.night} 夜 · {self.session.st.clock()} · {self.session.st.location}",
                              res["text"])
        self.refresh()
        self.render_choices(res["choices"])
        self.log_text.append(f"[{self.session.st.clock()}] {res['source']}")
        if res.get("manual"):
            if self.man_list.findText("现场批注") < 0:
                self.man_list.addItem("现场批注")
            self.man_list.setCurrentRow(self.man_list.count() - 1)
            self.show_page("现场批注")
        if res.get("ending"):
            self.append_narration("判定", f"{res['ending']}")

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_F11:
            self.showNormal() if self.isFullScreen() else self.showFullScreen()
        elif event.key() == Qt.Key_Escape and self.isFullScreen():
            self.showNormal()
        else:
            super().keyPressEvent(event)

    def set_busy(self, busy: bool, msg: str):
        self.status.showMessage(msg)
        self.send_btn.setEnabled(not busy)
        self.input.setEnabled(not busy)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--template", action="store_true", help="不加载模型，用模板叙事")
    ap.add_argument("--windowed", action="store_true", help="窗口模式（默认全屏）")
    args = ap.parse_args()
    app = QApplication(sys.argv)
    scr_w = app.primaryScreen().size().width()
    app.setFont(QFont("Sarasa Mono SC, Consolas, Microsoft YaHei", 12 if scr_w >= 2000 else 10))
    win = Window(GameSession(use_model=not args.template))
    if args.windowed:
        win.show()
    else:
        win.showFullScreen()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
