# 模型产物说明

仓库**不包含** LoRA 权重（`adapter_model.safetensors`，v2 约 74 MB，v3b 同量级）。
这里只保留配置与训练指标，权重按下面的命令在本机重训即可复现。

| 文件 | 内容 |
|---|---|
| `adapter_config.lora_v2.json` | 生产用适配器配置（r=16，7 个投影层） |
| `lora_v2_metrics.json` | v2 训练指标：1135 行 / 3 epoch / 192 步 / 869 秒 / 峰值显存 4.18 GiB |
| `adapter_config.lora_v3b.json` | 实体约束实验版（过度约束坍缩，仅作反例） |

## 复现

```bash
python build_dataset.py
python train/lora.py \
  --model "<Qwen2.5-1.5B-Instruct 目录>" \
  --out out/lora_v2 --epochs 3 --lr 5e-5 --max-len 640
```

## 为什么不入库

- 单个适配器 74 MB、检查点三份，会把仓库撑到 1 GB 以上；
- 基座权重本就要单独获取，适配器脱离基座无法使用；
- 训练数据与脚本都在库里，复现成本约 15 分钟（RTX 5060 Ti 8 GB）。
