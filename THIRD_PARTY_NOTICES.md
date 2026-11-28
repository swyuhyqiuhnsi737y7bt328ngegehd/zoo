# 第三方软件与素材说明（THIRD-PARTY NOTICES）

本项目以 **Apache License 2.0** 发布（见 `LICENSE`）。各第三方许可证的**全文**归档在
`LICENSES/` 目录（含 Apache-2.0 / BSD-3-Clause / MIT / PSF-2.0）。以下为运行、训练与构建过程中使用的
第三方组件，均按其原始许可证使用。本项目不修改、不重新分发这些组件的源码。

## 1. 运行时与训练依赖

| 组件 | 版本（开发时） | 许可证 | 用途 |
|---|---|---|---|
| PyTorch | 2.11.0+cu128 | BSD-3-Clause | 训练与推理 |
| Transformers | 4.57.6 | Apache-2.0 | 模型加载与生成 |
| PEFT | 0.20.0 | Apache-2.0 | LoRA 适配器 |
| TRL | 0.24.0 | Apache-2.0 | SFT 训练器 |
| Datasets | 4.3.0 | Apache-2.0 | 数据加载 |
| Accelerate | 1.14.0 | Apache-2.0 | 设备与分布式 |
| bitsandbytes | 0.50.2 | MIT | 4-bit 量化 |
| huggingface_hub | 0.36.2 | Apache-2.0 | 模型下载与上传 |
| Python 标准库 | 3.12 | PSF-2.0 | 运行时 |

> 符号层（`zoo_ai/state.py`、`rules.py`、`judge.py`、`understand.py`、`narrator.py`、
> `arbiter.py`、`host.py`、`player.py`、`behavior.py`、`cognitive.py`）**零第三方依赖**，
> 仅用标准库即可运行。

## 2. 基座模型

| 模型 | 许可证 | 说明 |
|---|---|---|
| Qwen2.5-1.5B-Instruct | Apache-2.0 | 本项目的 LoRA 适配器需配合该基座使用；基座权重不随本仓库分发 |

微调产物（LoRA 适配器）以 Apache-2.0 发布，见
<https://huggingface.co/GZC-unoffical/night-watch-lora>。

## 3. 架构参考

| 项目 | 许可证 | 关系 |
|---|---|---|
| PyBot（HuggingFace） | Apache-2.0 | **仅参考其“多模块提议 + 仲裁器”的架构思想，未复制任何代码** |

## 4. 文本与语料

- 本仓库**不包含**任何 SCP 文档原文或译文。`data/style_scp.jsonl` 仅用于本地文风对照，
  已在 `.gitignore` 中排除，不入库、不随仓库分发。
- 训练数据 `data/*.jsonl` 由本项目脚本从《动物园巡逻计划》设定文档**结构化生成**，
  不包含该文档原文的成段复制；设定文本的著作权归原作者所有。
- 手册条目、状态描述、叙事模板均由本项目自行撰写。

## 5. 界面与素材

- CRT 终端界面（`terminal/ui/index.html`）为本项目原创，未使用第三方 UI 框架、图标库或字体文件。
- 无内嵌音频、图片或视频资源。

## 6. 合规提示（给二次使用者）

1. 若你分发本项目的二进制或模型产物，请保留 `LICENSE` 与本 `THIRD-PARTY NOTICES`。
2. 若你替换基座模型，请自行核对该模型的许可证（尤其注意非商用条款）。
3. 若你把 `data/style_scp.jsonl` 或任何 SCP 译文加入自己的分支，请自行取得授权——
   SCP 中文译文通常由译者持有著作权，不适用本项目的 Apache-2.0。
