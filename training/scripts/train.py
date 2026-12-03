"""训练 YOLOv8n 靶子检测器，并导出 TFLite 供 Android 部署。

注意：当前训练数据是 SolidWorks 渲染图（纯色/白背景），训出的模型
只验证「链路可用」，实景必须用手拍图重新标注 + 微调（见 README）。

用法：
    python training/scripts/train.py --epochs 80
"""
from __future__ import annotations

import argparse
from pathlib import Path

from ultralytics import YOLO

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "yolo" / "dataset.yaml"
OUT = ROOT / "runs"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--epochs", type=int, default=80)
    ap.add_argument("--imgsz", type=int, default=640)
    ap.add_argument("--device", default="0")
    ap.add_argument("--init", default="", help="微调起点权重（阶段2用阶段1的best.pt）")
    args = ap.parse_args()

    # 阶段1：优先用本地 yolov8n.pt（COCO 预训练，低层特征更通用）；
    #         若权重缺失/损坏（本机 GitHub 下载常被 SSL 挡），自动回退到
    #         yolov8n.yaml 从零训练——SolidWorks 纯色靶子结构简单，从零可收敛。
    # 阶段2：--init 指定阶段1的 best.pt，在其基础上用实景数据微调。
    init = args.init or "training/weights/yolov8n.pt"
    try:
        model = YOLO(init)
        print(f"初始化权重：{init}")
    except Exception as e:
        print(f"权重不可用（{str(e)[:80]}），回退到从零训练 yolov8n.yaml")
        model = YOLO("yolov8n.yaml")
    model.train(
        data=str(DATA),
        epochs=args.epochs,
        imgsz=args.imgsz,
        device=args.device,
        batch=16,
        name="targets_solidworks",
        project=str(OUT),
        # 小数据集增强：防过拟合 + 弥补域差异
        hsv_h=0.015, hsv_s=0.7, hsv_v=0.4,  # 颜色扰动（模拟不同光照）
        degrees=15, translate=0.15, scale=0.5, shear=5,  # 角度/尺度
        flipud=0.3, fliplr=0.5,  # 翻转（靶子可任意朝向）
        mosaic=1.0, mixup=0.1,
        patience=20,
    )
    best = OUT / "targets_solidworks" / "weights" / "best.pt"
    print(f"最佳权重：{best}")

    # 导出 TFLite / LiteRT（Android 可用）。
    # ultralytics 8.4.83+ 把 tflite 更名为 litert，且不再支持 half=FP16；
    # 用 quantize=32 (FP32) 最稳，体积小且兼容性最好。若老版本不认 litert
    # 则回退到 tflite。
    m = YOLO(str(best))
    for fmt in ("litert", "tflite"):
        try:
            m.export(format=fmt, imgsz=args.imgsz, quantize=32)
            print(f"{fmt} 已导出到权重同目录")
            break
        except Exception as e:
            print(f"{fmt} 导出失败：{str(e)[:120]}")
    else:
        print("警告：TFLite 导出失败，但 best.pt 已训练完成，可后续单独导出")


if __name__ == "__main__":
    main()
