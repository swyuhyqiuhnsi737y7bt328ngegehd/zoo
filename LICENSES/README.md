# 许可证全文索引

本目录收集本项目所用第三方组件的许可证全文，供分发时一并保留。

| 文件 | 对应组件 |
|---|---|
| `Apache-2.0.txt` | 本项目自身；Transformers、PEFT、TRL、Datasets、Accelerate、huggingface_hub、Qwen2.5-1.5B-Instruct |
| `BSD-3-Clause.txt` | PyTorch |
| `MIT.txt` | bitsandbytes |
| `PSF-2.0.txt` | Python 标准库（PSF License Agreement） |

组件与版本的完整对应关系见仓库根目录的 `THIRD_PARTY_NOTICES.md`。

## 说明

- 本项目**不随仓库分发**上述组件的源码或二进制，仅通过包管理器依赖；
  这些许可证全文在此归档，便于二次分发者保留。
- 基座模型权重不随仓库分发；LoRA 适配器以 Apache-2.0 发布。
- 仓库不包含任何 SCP 文档译文；`data/style_scp.jsonl` 已被 `.gitignore` 排除。
