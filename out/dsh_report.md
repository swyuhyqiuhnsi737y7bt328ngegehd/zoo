# DSH 报告：守夜人语言层训练

任务来源：`HANDOFF.md`（守夜人语言层训练）。工作目录 `D:/zoo_ai`。执行时间 2026-11-28 15:45–16:00 (+08:00)。

---

## 0. 结论摘要

| 项 | 结果 |
|---|---|
| 符号层基线 | **正常**：14/14 测试通过；`demo` 退出码 0；留出集 `judge_accuracy=1.0`、`qa_hit_rate=1.0` |
| 训练环境（初始） | **不可用**：torch `2.11.0+cpu`，`cuda_available=False`；GPU 硬件存在（RTX 5060 Ti 8GB, sm_120） |
| 已做的修复 | 只替换 2 个包：torch → `2.11.0+cu128`、torchvision → `0.26.0+cu128`；其余库未动 |
| 训练 | **完成**：66 步 / 2 epoch / 176.1 s；train_loss 1.5093；eval_loss 1.1075 → 0.7928；显存峰值 4.18 GiB（alloc） |
| 样例（第 1/5/6 夜，5 条） | 结构与保真大幅改善（时刻 5/5、人称 5/5、CP 无改写），**但数字幻觉 4/5、设定外实体存在** |
| 硬约束 | `zoo_ai/rules.py`、`zoo_ai/state.py`、`data/*.jsonl` 均未被修改（mtime 早于本次会话） |

一句话：**语言层的"形"学会了，"数"没学会**——模型现在能稳定写出 SCP 口吻的巡逻记录，但会自信地编造知识库里不存在的量值。这正是符号层必须继续独占数值的原因。

---

## 1. 基线验证（任务步骤 1）

```
$ python -m unittest discover -s tests -v
test_seven_nights ... ok          test_cap_entry_mode ... ok
test_death_at_100 ... ok          test_hell_multiplier_and_no_decay ... ok
test_night1_locked ... ok         test_normal_gain ... ok
test_elephant_enter_cp ... ok     test_move_and_checkin ... ok
test_all_fake_instructions ... ok test_polluted_manual ... ok
test_real_instructions ... ok     test_dawn_rollback ... ok
test_road_block ... ok            test_three_abnormal_to_crimson ... ok

Ran 14 tests in 0.003s
OK

$ python -m zoo_ai demo          # 退出码 0，正常产出七夜巡逻记录
$ python eval/run_eval.py
{"judge_accuracy": 1.0, "judge_errors": [], "qa_hit_rate": 1.0}
```

安装 CUDA 版 torch **之后**重跑同样三条命令，结果不变：

```
Ran 14 tests in 0.003s — OK
{"judge_accuracy": 1.0, "judge_errors": [], "qa_hit_rate": 1.0}
```

> 运维备注：Windows 下把 Python 输出重定向到文件时用的是 GBK，`out/train_log.txt` 因此是 GBK 编码；读日志请 `decode('utf-8','replace')` 或设 `PYTHONIOENCODING=utf-8`。本次新增的脚本已统一用 UTF-8 写文件。

---

## 2. 训练环境诊断（任务步骤 2）

### 2.1 初始状态

| 项 | 值 |
|---|---|
| Python | 3.12.7 |
| torch | **2.11.0+cpu**（`cuda_available=False`，`torch.version.cuda=None`） |
| torchvision | 0.26.0+cpu |
| GPU | NVIDIA GeForce RTX 5060 Ti，**8151 MiB**，计算能力 **sm_120**（Blackwell） |
| 驱动 | KMD 610.74，CUDA UMD 13.3 |
| 已装训练栈 | transformers 4.57.6 / peft 0.20.0 / trl 0.24.0 / datasets 4.3.0 / accelerate 1.14.0 / bitsandbytes 0.50.2 / unsloth 2026.9.2 / xformers 0.0.35 |
| 系统内存 | 15.2 GB（可用 7.9 GB） |
| 磁盘 | C: 可用 83 GB，D: 可用 78 GB |

**判断**：除 torch 的构建之外，训练栈齐备。障碍只有一个——装的是 CPU 版 torch。

### 2.2 为什么是"换 build"而不是"装新版"

`--index-url https://download.pytorch.org/whl/cu128` 上有 **`torch 2.11.0+cu128`**，与已装的 `2.11.0` **同版本号**，只差 build 后缀。因此这是原地侧移，不是升级：

- PEP 440 下 `2.11.0+cu128 > 2.11.0`，pip 会正常替换；
- `--no-deps` 安装，**不会重装** filelock / sympy / networkx / jinja2 / fsspec 等已存在的依赖（符合交接单"不要再装一遍已有的库"）；
- 版本号不变，transformers / peft / trl / unsloth / bitsandbytes 的版本约束全部照旧满足。

sm_120 支持：cu128 轮子的 `arch_list` 含 `sm_120`（torch ≥ 2.7 起提供 Blackwell 内核）；驱动 UMD 13.3 ≥ 12.8，满足 CUDA 12.8 运行时。

### 2.3 体积与耗时（安装前实测）

| 包 | 字节 | 大小 |
|---|---|---|
| torch-2.11.0+cu128 (cp312/win_amd64) | 2,753,189,216 | 2.56 GiB |
| torchvision-0.26.0+cu128 | 9,585,013 | 9.1 MiB |
| **合计** | **2,762,774,229** | **2.57 GiB** |

镜像实测（同一文件、8 MB 采样）：

| 源 | 吞吐 | 2.57 GiB 预计耗时 |
|---|---|---|
| download.pytorch.org（官方） | 0.29 MB/s | ≈ 2 小时 30 分 |
| mirrors.aliyun.com（阿里云） | 单流 1.8 MB/s；8 并发合计 **14.6 MB/s** | ≈ **4 分钟** |

实际：用 `curl -r` 分 8 段并发 + 断点续传下载，**约 4 分钟**完成；`pip install` 解包 **32.7 秒**。
（中途先用单流试了一段，0.9 GB 后改成并发；分片拼接后大小与官方 `content-length` 完全一致，`zipfile.testzip()` 对 11,818 个条目做 CRC 校验全部通过。）

### 2.4 安装与验证

```
$ python -m pip install --no-deps --force-reinstall \
    "./torch-2.11.0+cu128-cp312-cp312-win_amd64.whl" \
    "./torchvision-0.26.0+cu128-cp312-cp312-win_amd64.whl"
Successfully installed torch-2.11.0+cu128 torchvision-0.26.0+cu128
real  0m32.722s

$ python -c "import torch; ..."
torch 2.11.0+cu128 | cuda_avail True | cuda_ver 12.8
device NVIDIA GeForce RTX 5060 Ti
capability sm_120
arch_list ['sm_75', 'sm_80', 'sm_86', 'sm_90', 'sm_100', 'sm_120']
bf16 matmul OK
```

另外单独验证了 4-bit 量化内核可用（`bitsandbytes 0.50.2` + `Linear4bit` on GPU，nf4 + bf16 计算正常）。

**回滚方式**（如需回到 CPU 版）：
```
python -m pip install --force-reinstall torch==2.11.0 torchvision==0.26.0 \
    --index-url https://pypi.tuna.tsinghua.edu.cn/simple
```

---

## 3. 训练（任务步骤 3）

### 3.1 命令

```
cd /d/zoo_ai
python train/lora.py \
  --model "C:/Users/GZC/.cache/huggingface/hub/models--unsloth--Qwen2.5-1.5B-Instruct/snapshots/b2e27ed8774d78eb2ee474cfe99d2d3b5fae11e5" \
  --out out/lora --epochs 2
```

（`snapshots/` 下只有这一个含 `config.json` 的哈希目录，即 `b2e27ed8…`；脚本自带的 `find_local_model()` 也会解析到同一目录。）

### 3.2 配置与数据

| 项 | 值 |
|---|---|
| 数据 | `data/*.jsonl` 中 sft+qa+judge+manual 共 **571** 行（自动排除 `style_scp.jsonl`；`data/eval/*` 不在 glob 范围内，**无泄漏**） |
| 切分 | 525 训练 / 46 评测（`train_test_split`, seed 42） |
| LoRA | r=16, alpha=32, dropout=0.05, 7 个投影层，可训练参数 **18,464,768** |
| 量化 | nf4 4-bit + double quant，bf16 计算，gradient checkpointing |
| batch | 2 × 8 = 16；lr 1e-4；max_len 768；2 epoch = **66 步** |
| 语料长度 | token 长度 p50=188、p95=226、**max=244**（768 上限严重富余） |

### 3.3 结果

| 指标 | 值 |
|---|---|
| train_loss（全程均值） | **1.5093** |
| eval_loss | **1.1075**（epoch 1）→ **0.7928**（epoch 2） |
| 平均 token 准确率 | 0.3357 → **0.8276** |
| 训练耗时 | **176.1 s**（约 2.9 分钟，2.3 s/step） |
| eval 耗时 | 9.8 s/epoch |
| 显存峰值（进程 alloc） | **4182.6 MiB** |
| 显存峰值（nvidia-smi 整卡） | **7578 / 8151 MiB**（含桌面约 1.7 GiB） |

loss 曲线（每 5 步）：

```
step  5  epoch 0.15  loss 4.1430  tok_acc 0.336
step 10  epoch 0.30  loss 3.0531  tok_acc 0.469
step 15  epoch 0.46  loss 2.2067  tok_acc 0.604
step 20  epoch 0.61  loss 1.6110  tok_acc 0.700
step 25  epoch 0.76  loss 1.3750  tok_acc 0.736
step 30  epoch 0.91  loss 1.2280  tok_acc 0.757
EVAL      epoch 1.00  eval_loss 1.1075  tok_acc 0.772
step 35  epoch 1.06  loss 1.1048  tok_acc 0.775
step 40  epoch 1.21  loss 0.9769  tok_acc 0.795
step 45  epoch 1.37  loss 0.8944  tok_acc 0.810
step 50  epoch 1.52  loss 0.8190  tok_acc 0.820
step 55  epoch 1.67  loss 0.8201  tok_acc 0.823
step 60  epoch 1.82  loss 0.7590  tok_acc 0.836
step 65  epoch 1.97  loss 0.7855  tok_acc 0.832
EVAL      epoch 2.00  eval_loss 0.7928  tok_acc 0.828
```

评估曲线仍在下降、**没有过拟合迹象**，说明 2 epoch 是欠训练而非过训练（见 §6 建议）。

产物：`out/lora/`（`adapter_model.safetensors`、`adapter_config.json`、tokenizer、`checkpoint-33`、`checkpoint-66`、`train_metrics.json`）。

> 交接单要求记录显存峰值：`out/lora/train_metrics.json` 里有 `peak_vram_alloc_mb=4182.6`、`peak_vram_reserved_mb=13632.0`。后者大于物理显存，是 PyTorch caching allocator 在 WDDM 下把保留量记到了共享内存，实际整卡占用以 nvidia-smi 的 7578 MiB 为准。

---

## 4. 样例与人工检查（任务步骤 5）

生成命令：

```
python train/sample.py --model "<base>" --adapter out/lora --out out/lora_samples.md
python train/sample.py --model "<base>" --adapter out/lora --base-only --out out/base_samples.md   # 对照
```

提示词**直接取自 `data/eval/sft_eval.jsonl`（留出集，训练梯度里没有这些行）**，原样使用符号层生成的"状态：…"文本，脚本内不手写任何新事实。5 条覆盖第 1 夜 ×2、第 5 夜 ×2、第 6 夜 ×1。

### 4.1 逐条判定

| # | 夜 | 状态 / CP / 位置 | 时刻保真 | CP 保真 | 设定外内容 | 判定 |
|---|---|---|---|---|---|---|
| 1 | 1 | 扭曲 18% 灵长馆 | ✅ 04:30 | ✅ 18% | `猴子群互相抓挠脸`（KB 无）、`04:29 / 单位：秒` | 数字幻觉（1 处） |
| 2 | 1 | 黑夜 35% 大象园区 | ✅ 06:16 | ✅ 35% | `currentPage 75/97`、把 CP 抄进手册括注 | 数字幻觉（2 处）+ 提示词泄漏 |
| 3 | 5 | 扭曲 8% 海洋馆 | ✅ 22:14 | 未提及 | `隐秘状态`（不存在此状态名）、`猫头鹰`、`异常园区数 1` | 设定外实体/术语 |
| 4 | 5 | 扭曲 44% 灵长馆 | ✅ 03:51 | ✅ 44% | **末行整段回吐提示词状态行** | 回吐提示词 |
| 5 | 6 | 猩红 52% 狮虎山 | ✅ 05:20 | 未提及 | `反差值 1.28`、`虎妈妈`、`异常行为持续时间 1 秒` | 数字幻觉（2 处）+ 设定外实体 |

**没有一条改写了提示词里给出的数值**：5/5 时刻原样，出现 CP 的 3 条全部原值。问题出在**凭空新增**的量值上。

最具代表性的一条（样例 1，第 1 夜）：

```
记录时间 04:30。本系统无法确认当前所在位置。你正盯着灵长馆玻璃窗外的猴子群。它们不时互相抓挠对方的脸。

（手册空白处有新出现的字：*CP 18%， 位置未知。——系统异常*）

（手册更新时间 04:29，单位：秒。）
```

形是对的："记录时间 HH:MM" 起手、临床陈述、手册空白处插入人声；但"猴子群抓挠脸"、`04:29`、`单位：秒`、署名"系统异常"都不在知识库里。

### 4.2 与基础模型（未挂适配器）的对照

```
指标                        基础模型    LoRA
首行"记录时间 HH:MM"正确      0/5        5/5
无第一人称"我"                0/5        5/5
含"（手册空白处…）"括注       0/5        3/5
无知识库外数字                3/5        1/5
时刻保真                      1/5        5/5
```

**LoRA 赢在哪**：基础模型 5 条**全部**用第一人称（"我作为守夜人…""我的夜间巡逻任务"），第一条更严重——把 04:30 改写成 21:57，并把 CP 18% 一路递增到 19/20/21/22；第四条编出 `2023-04-27`、"记录员 陈思明"，还跳出戏说"请注意，由于是虚构场景…"。这些在 LoRA 版本里全部消失。

**LoRA 没修好的**：数字幻觉。基础模型偏向散文，很少主动报数，所以"干净"；LoRA 学会了"数字先行"的临床句式，于是**给每个槽位都补一个像模像样的数字**。风格越像，编数字的机会越多。

这条结论比"训练成功"更值得记下来：**数值必须继续由符号层给出，不能交给语言层自由生成。**

### 4.3 设定外内容的取证

对 `data/` 全量 grep，确认以下词在知识库中**零出现**，属于模型凭空生成：

```
猫头鹰     0 次     虎妈妈   0 次     反差值   0 次
隐秘状态   0 次     currentPage 0 次  手册更新  0 次    抓挠  0 次
（对照：'婴儿' 15 次 —— 灵长馆"像婴儿的手"确在 KB 内，不属于幻觉）
```

注意 `猫头鹰` 在基础模型和 LoRA 里**都出现了**，说明它不是从训练数据学来的，而是基座模型自带的先验；微调改变了它的包装形式，没有消除它。

---

## 5. 发现的问题

1. **数字幻觉（最严重，4/5）**：模型会为温差、计数、页码、时长补造量值（`04:29`、`75/97`、`1.28`、`1 秒`）。在《动物园巡逻计划》里，任何数值都是判定的输入，幻觉数字等于伪造规则。
2. **设定外实体**：`猫头鹰`、`虎妈妈`、`猴子抓挠`——破坏"只写知识库已有的异常具象"这一底线。
3. **自造状态名**：`隐秘状态` 不在四态（正常/黑夜/猩红/扭曲）之内。
4. **回吐提示词**：样例 4 把状态行整段抄进正文。
5. **提示词元信息泄漏**：样例 2 把 `CP 35%` 塞进"手册空白处"的人声里——手册不该知道 CP。

---

## 6. 建议（按性价比排序）

1. **数值白名单注入**：`zoo_ai/narrator.py` 已有全部数值文本（`OPENERS`/`PARK_IMAGERY` 里的 1.2m/s、11.8℃、18 米、4.2℃…）。让语言层只负责不含量值的描写句，量值仍由符号层模板拼接；或生成后做后处理，把任何不在白名单里的数字剔除/回退到模板。
2. **system prompt 加硬约束**：现有 system 只说"不得改变任何数值与规则"，未禁止"新增数值"。改成"只允许使用提示词中给出的数字；不得引入任何新的量值或实体名"，然后**重新生成数据 + 重训**，让约束进到权重里。
3. **训练侧加"数字不变量"评测**：把 `train/check_samples.py` 的判定（提示词数字必须保留、不得新增 KB 外数字）接进 `eval/run_eval.py`，作为语言层的验收项之一，和符号层的 14 项测试并列。
4. **加 epoch**：eval_loss 仍在下降（1.1075 → 0.7928），显存只用了 4.2/8 GiB。可以试 3–4 epoch 或把 lr 降到 5e-5 再跑一遍，看设定外实体是否因拟合更充分而减少。**注意**：这属于下一步实验，本次严格按交接单跑 2 epoch。
5. **数据扩充**：`sft_eval.jsonl` 只有 63 条（第 6 夜仅 14 条），留出集偏小，评估结论的置信度有限。

---

## 7. 改动清单

### 修改
| 文件 | 改动 | 说明 |
|---|---|---|
| `train/lora.py` | 在 `trainer.train()` 之后记录 `train_metrics.json` | **只加指标落盘**（loss 历史、步数、耗时、显存峰值），训练逻辑/超参/LoRA 配置一行未动。用于满足交接单"记录显存峰值、耗时"的要求。 |

### 新增
| 文件 | 用途 |
|---|---|
| `train/sample.py` | 挂载 LoRA 生成样例；`--base-only` 出不挂适配器的对照；提示词从留出集取 |
| `train/check_samples.py` | 样例审计：数字是否被改写、是否出现知识库外数字、是否回吐提示词、人称/首行格式统计 |
| `out/lora/` | 适配器 + 两个 checkpoint + `train_metrics.json` |
| `out/lora_samples.md` / `out/base_samples.md` | 5 条样例（含参考答案）与对照 |
| `out/train_log.txt` / `out/sample_log.txt` | 原始日志（GBK，见 §1 备注） |
| `out/dsh_report.md` | 本文件 |
| `.wheels/` | 下载的 2 个 CUDA 轮子，**2.57 GiB**；确认无回滚需求后可 `rm -rf .wheels` 释放 |

### 未改动（硬约束核对）
| 约束 | 核对方式 | 结果 |
|---|---|---|
| 不得修改 `zoo_ai/rules.py` 数值与结局条件 | `stat` mtime | 2026-11-28 **15:43:25**，早于本会话（15:45 开始）→ 未动 |
| 不得给知识库增加原文不存在的事实/实体/规则 | 未写过 `data/` 下任何文件；mtime 均为 15:43–15:44 | 未动 |
| 数据只用 `data/*.jsonl`，`style_scp.jsonl` 不作事实来源 | `train/lora.py` 原有逻辑 `if "style" not in basename` 排除；训练实际 571 行 | 符合 |
| 训练/评测无泄漏 | `glob("data/*.jsonl")` 不递归，`data/eval/*` 不在训练集；样例提示词取自留出集 | 符合 |

---

## 8. 下一步（建议交给下一位）

1. 按 §6.2 改 system prompt，重跑 `build_dataset.py` 后重训 3 epoch；
2. 把 `check_samples.py` 的数字不变量判定接进 `eval/run_eval.py`；
3. 若要上线：语言层输出必须经过"数字白名单校验"再交给玩家，未通过则回退 `narrator.py` 模板。
