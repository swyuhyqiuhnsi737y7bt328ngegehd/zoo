# 守夜人 / NIGHT-WATCH

《动物园巡逻计划》专用 AI。**不联网、不编数值、不改规则**。
符号层负责判定真相，语言层负责把它说得像那么回事。

```
python -m zoo_ai demo          # 自动巡逻员跑完七夜，输出决策链
python -m zoo_ai play          # 交互主持（你用自由文本下指令）
python -m zoo_ai judge "紧急：请前往水族馆确认状态。"   # 真假指令
python -m zoo_ai judge "可进入查看" --manual            # 手册污染度
python -m zoo_ai ask "CP 60% 属于哪个阶段？"            # 规则问答
```

## 它是什么

| 层 | 做什么 | 靠什么 |
|---|---|---|
| `state.py` | 唯一真值：夜次、时刻、CP、场景、园区、路段、结局 | 数据类 + 校验 |
| `rules.py` | 全部数值、阶段、联动、结局条件 | 知识库原文常量 |
| `judge.py` | 真/假指令、手册污染度、越界答案 | 可审计的特征表 |
| `understand.py` | 自由文本 → 可结算动作 | 规则 + 别名词表 |
| `narrator.py` | SCP 文风叙事 | 模板 + 状态变量 |
| `arbiter.py` | 多模块候选仲裁（pybot 式） | 合规/信息/风险/文风四维 |
| `guard.py` | 事实闸门：新数字 / 设定外实体 / 自造状态 | 白名单 + 删句不改句 |
| `language.py` | 本地 LoRA 叙事，输出必过闸门，不合格回退模板 | Qwen2.5-1.5B + LoRA |
| `behavior.py` | 行为层：Q-learning 学巡逻/封锁/反锁/撤退 | 奖惩 + 符号硬掩码 |
| `cognitive.py` | 三层整合：行为提案 → 符号否决 → 连接表述 | 可审计决策链 |
| `host.py` | 主持循环：动作 → 结算 → 叙事 | 状态机 |
| `player.py` | 自动巡逻员：只用规则决策 | 策略 |
| `bridge.py` | 把终端点击秒级结算成下一幕 | 本地队列 |

**硬约束**：`narrator` 永远不能改变 `rules` / `state` 的判定结果。

## 验收（本机实测）

```
python -m unittest discover -s tests -v     # 14 项，全部通过
python eval/run_eval.py                     # 留出集
  judge_accuracy: 1.0
  qa_hit_rate:    1.0
python -m zoo_ai demo                       # 七夜跑通，结局 E3「逃逸者」
```

覆盖：难度倍率与上限、地狱不降、第一夜 CP 锁定、三园区异常→猩红、
黎明压制、路段封锁、CP 100%→D15、真假指令全样例、象园进入 +10。

## 数据

`python build_dataset.py` 从知识库确定性生成：

| 文件 | 条数 | 内容 |
|---|---:|---|
| `data/qa.jsonl` | 150 | 机制问答（含换问法变体） |
| `data/judge.jsonl` | 50 | 真假指令 + 特征依据 |
| `data/manual.jsonl` | 14 | 手册条目污染判定 |
| `data/sft.jsonl` | 357 | 状态 → SCP 文风巡逻记录 |
| `data/style_scp.jsonl` | 400 | SCP 文风样本（仅参考，不作事实源） |
| `data/eval/*` | 99 | 留出集 |

数据事实全部来自 `《动物园巡逻计划》完整游戏设定文档`；SCP 语料只提供语感。

## 语言层实测（Qwen2.5-1.5B + LoRA v2，8 条留出集）

| 指标 | 基础模型 | LoRA | LoRA + 闸门 |
|---|---:|---:|---:|
| 首行「记录时间 HH:MM」 | 0.00 | **1.00** | **1.00** |
| 出现知识库外数字 | 0.38 | 0.50 | **0.00** |
| 出现设定外实体 | 0.75 | 0.00 | **0.00** |
| 回吐提示词 | 0.00 | 0.00 | **0.00** |
| 可用条数 | 8/8 | 8/8 | **8/8（回退 0）** |

结论：**LoRA 学会了「形」，闸门保住了「数」**。模型一旦自由生成量值就会编（0.50），
所以数值永远由 `state.py` 给出，语言层只负责不含量值的描写。

### 一次失败的实验（v3b）

为压制"七色彩球"这类残余实体幻觉，v3.1 数据加了**封闭名词表 + 纠错样本 + 拒答样本**，
重训出 v3b。结果：实体违规 0、回退 0，但**模型学会了"少说少错"**——开始回吐提示词
（"动作：look。"）、首行格式掉到 0.75。这是一次典型的过度约束坍缩，v3b 不投产，
保留 `out/lora_v3b` 与 `out/entity_eval_v3b.md` 作为反例。

生产配置仍是 **v2 适配器 + 强化后的 world/guard**：它在诱导性提示下实体违规 0，
代价是 12 条里有 4 条被闸门打回模板——安全，但不总是好看。

## 语言层（可选）

```bash
python train/lora.py --model <Qwen2.5-1.5B-Instruct 目录> --out out/lora
```

- 4-bit QLoRA，r=16，目标为全部线性层；`--smoke` 可在 CPU 上验证数据管线。
- 本机已装 CUDA 版 torch（DSH 换 build，见 `out/dsh_report.md`）。
- **语言层不拥有数值**：生成结果先过 `guard.py`，新数字或设定外实体直接删句；
  删完不足一半则整段回退 `narrator.py` 模板。

```bash
python -m zoo_ai.behavior --train 800 --eval 100      # 行为层训练与三档对比
python -m zoo_ai.cognitive --steps 40                  # 三层联合决策链
python -m zoo_ai.language --night 5 --cp 52 --scene 猩红状态 --where 狮虎山
python eval/lang_eval.py --n 16        # base / LoRA / LoRA+闸门 三档对比
```

## 接进巡逻终端

```bash
python -m zoo_ai.bridge --ui "<终端目录>" --reset          # 重置到第一夜开场
python -m zoo_ai.bridge --ui "<终端目录>" --watch          # 常驻：点击即结算（模板叙事）
python -m zoo_ai.bridge --ui "<终端目录>" --watch --model  # 常驻：叙事走 LoRA + 闸门（约 8 秒/条）
```

点击后的完整链路：

```
点选项 → /api/choice → mailbox.json
      → 桥读取 act：玩家指定的园区/动作直接进主持引擎（符号层真值）
      → 若选项只是"继续"，由 Q 提案、符号层否决
      → 叙事（模板或 LoRA）→ guard 闸门 → ui_state.json
      → 同时写 zoo_state.json，左侧 CP/园区板实时更新
```

终端仍然是 `127.0.0.1:8899` 的那块 CRT；桥把它从「等我回话」变成「本机 AI 自己接」。

## 三层怎么互补

| 单层失效 | 兜底 |
|---|---|
| 模型编数字/编物种 | 符号闸门：删句、回退模板 |
| 规则写不出人话 | 连接层：SCP 文风 |
| 规则没写过的情形 | 行为层：从奖惩里学 |
| 早期试错会死人 | 符号硬掩码：危险动作不在可选集 |
| 策略不可解释 | 审计标注 q / rule / veto |

行为层实测（100 局）：学习策略存活 1.00、平均 CP 8.6、E3 率 0.22；
规则策略 1.00 / 23.2 / 0.24；随机策略 0.97 / 28.0 / 0.09。
详见 `ARCHITECTURE.md`。

## 仓库结构

```
zoo_ai/        核心：状态机、规则、判别、闸门、叙事、行为、整合、桥
data/          训练/评测数据（不含 SCP 文风语料）
train/         LoRA 微调与采样
eval/          留出集、语言层、实体幻觉评测
tests/         21 项验收测试
terminal/      CRT 巡逻终端（显示层，可独立运行）
models/        适配器配置与训练指标（权重不入库）
out/           演示记录、评测报告、Q 表
```

## 模型权重

LoRA v2 已上传 HuggingFace（公开）：<https://huggingface.co/GZC-unoffical/night-watch-lora>
仓库只留配置与指标，权重从 HF 拉取。

## 自由输入

终端底部有输入栏，支持：

```
去灵长馆            移动
看水母              观察（默认 5 秒）
翻手册              阅读（可写：翻手册 猩红协议）
等 30 秒            停留
反锁值班室          躲藏
我什么都不知道      规则0
问：CP 60% 是什么阶段   规则问答
```

## 一键启动游戏（PySide6 本地界面）

双击 `start_gui.bat`：全屏原生窗口，语言层优先（Ollama GGUF，约 8 秒/条）。
按 `F11` 切换全屏，`Esc` 退出全屏；加 `--windowed` 可窗口启动。
双击 `start_gui_fast.bat`：模板叙事，秒开。

## v6.22 与 JSON 协议

语言层先写叙事（散文提示词，保证长度），再用一次短 JSON 调用返回
`{"choices": [...], "manual": "...", "effects": {"cp": 2, "anomaly": "灵长馆"}}`。
符号层校验 effects（园区名、场景联动、CP 范围）后执行，非法项记录并丢弃。
符号层负责校验 action 枚举与园区名，非法项直接丢弃；叙事过事实闸门，
长句的复制式重复由 `_dedupe()` 删除；**短句重复（≤11 字）保留**，作为节奏。
风格锚点见 `docs/style_anchor.md`。选项由模型生成，不再固定为「前往 X」。

## GGUF / llama.cpp 后端（推荐）

1. 合并 LoRA：`python tools/merge_lora.py <基座> out/lora_v6_21 out/merged_v6_21`
2. 转 GGUF：`python tools/llama.cpp/convert_hf_to_gguf.py out/merged_v6_21 --outfile out/nightwatch-f16.gguf --outtype f16`
3. 量化：`python tools/quantize_gguf.py out/nightwatch-f16.gguf out/nightwatch-q4km.gguf`
4. 建 Ollama 模型：`ollama create nightwatch -f Modelfile`
5. 启动界面：`start_gui.bat`（自动检测 Ollama；没有则回退模板）

实测：RTX 5060 Ti，100% GPU，约 **8 秒 / 890 字**（约 73 tok/s）。

## 打包单文件 exe

```bat
build_exe.bat
```

产物：`dist\NightWatch.exe`（约 22 MB，无控制台，PySide6 与 zoo_ai 全部内嵌）。
**不含** torch / transformers / 4B 权重，因此 exe 是模板叙事版；
要用语言层，请从源码运行 `start_gui.bat`。

## 网页版（可选）

Windows 双击 `start_zoo.bat`：停旧进程 → 起终端 → 初始化第一夜 → 起主持人桥 → 打开浏览器。

- `start_zoo.bat --keep`：保留当前进度，从上次的夜次继续；
- `stop_zoo.bat`：停止服务；
- 日志：`terminal/server.log`、`terminal/bridge.log`。

## 训练状态

```bash
python tools/status.py            # 一次：下载 / 训练 / 产物
python tools/status.py --watch 30  # 每 30 秒刷新
```

退出码：`0` 全部完成，`1` 仍在进行，`2` 训练进程已停但没有产物。

## 从零跑起来

```bash
python -m unittest discover -s tests          # 21 项，零依赖
python -m zoo_ai demo                         # 符号层七夜
python -m zoo_ai.behavior --train 800 --eval 100
python terminal/zoo_supervisor.py             # 起终端
python -m zoo_ai.bridge --ui terminal --watch # 点击即推进
```

## 许可证

本项目以 **Apache License 2.0** 发布，见 `LICENSE` 与 `NOTICE`。

使用的第三方组件（PyTorch / Transformers / PEFT / TRL / Datasets / Accelerate /
bitsandbytes / huggingface_hub / Qwen2.5 基座）及其许可证，逐项列在
`THIRD_PARTY_NOTICES.md`。要点：

- 符号层与行为层**零第三方依赖**，仅标准库；
- LoRA 适配器以 Apache-2.0 发布，基座模型单独获取；
- 仓库不含 SCP 译文；`data/style_scp.jsonl` 已被 `.gitignore` 排除；
- 架构参考 PyBot（Apache-2.0），未复制代码。

## 目录

```
zoo_ai/       核心包
data/         训练与评测数据
train/lora.py 微调
eval/         评测
tests/        验收测试
out/          演示记录、会话存档
```
