# 巡逻终端（显示层）

这是最早那套 CRT 界面：本地 `127.0.0.1:8899`，只监听回环。
它本身不含任何 AI 逻辑——`ui_state.json` 给叙事与选项，`zoo_state.json` 给左侧状态板。

## 在仓库里独立跑

```bash
python terminal/zoo_supervisor.py            # 起服务，掉线自启
# 另一个终端：
python -m zoo_ai.bridge --ui terminal --reset    # 推到第一夜开场
python -m zoo_ai.bridge --ui terminal --watch    # 常驻：点击即结算
```

打开 <http://127.0.0.1:8899/>。

> `zoo_engine.py` 是最早的数值原型，现已被 `zoo_ai/state.py` 取代，保留仅作对照。
> `gm_push.py` 是纯文本推送工具，不依赖 AI，可单独用来手推剧情。
