# DSH 交接单：守夜人语言层训练

工作目录：`D:/zoo_ai`

## 背景

`D:/zoo_ai` 是一个《动物园巡逻计划》专用 AI：符号层已完成（规则、状态机、判别器、主持、自动巡逻员），
14 项验收测试通过，留出集判别准确率 1.0。缺的是**语言层**：用知识库生成的数据微调 Qwen2.5-1.5B-Instruct，
让叙事更接近 SCP 文风。

## 你的任务（按顺序）

1. `python -m unittest discover -s tests -v` 与 `python -m zoo_ai demo`，确认基线可跑。
2. 检查训练环境：
   ```
   python -c "import torch;print(torch.__version__, torch.cuda.is_available(), torch.version.cuda)"
   nvidia-smi
   ```
   目标是 RTX 5060 Ti 8GB（sm_120）。若 torch 是 CPU 版或 CUDA 版本过旧，先报告版本情况，再决定是否安装
   CUDA 版 torch（不要再装一遍已有的库；安装前先说明体积与预计耗时）。
3. 若 GPU 可用：
   ```
   python train/lora.py --model "C:/Users/GZC/.cache/huggingface/hub/models--unsloth--Qwen2.5-1.5B-Instruct/snapshots/<hash>" --out out/lora --epochs 2
   ```
   记录 train loss、eval loss、显存峰值、耗时。
4. 若 GPU 不可用：不要强行在 CPU 上训练。改为产出一份《训练环境诊断 + 最小可行替代方案》，
   包含：缺失组件、安装命令、预计时间、以及用 llama.cpp LoRA 的备选路径。
5. 训练完成后用 `out/lora` 生成 5 条样例（第 1/5/6 夜各一条），人工检查是否出现设定外内容或数值被改写。

## 硬约束

- 不得修改 `zoo_ai/rules.py` 中的任何数值与结局条件。
- 不得给知识库增加原文不存在的事实、实体或规则。
- 数据只用 `data/*.jsonl`；不要用 `data/style_scp.jsonl` 作为事实来源（它只是文风参考）。
- 任何改动请写进 `out/dsh_report.md`，并在结束时贴出关键命令与输出摘要。
