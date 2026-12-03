"""SolidWorks 靶子截图自动标注（生成 YOLO 格式 txt）。

原理：SolidWorks 渲染图的靶子是纯色（亮绿 / 品红-红），背景白/灰，
用 HSV 阈值即可高质量分割，无需人工标注。生成的标注用于**预训练**
（结构设计学习），实景数据到手后必须重新标注 + 微调。

用法：
    python training/scripts/auto_label.py

输出：与图片同目录的 .txt（YOLO 归一化格式：cls cx cy w h）
      training/data/dataset.yaml
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "solidworks"

# cls 0 = highland(绿色面板/整组靶), cls 1 = base(红色圆靶)
CLASS_IDS = {"highland": 0, "base": 1}

# HSV 阈值（OpenCV: H 0-179, S/V 0-255）
# 绿色面板：SolidWorks 高亮绿 H≈55-75，高饱和
GREEN = ((40, 90, 60), (90, 255, 255))
# 红色圆靶：品红偏红，H≈160-179 与 0-10
RED1 = ((0, 110, 90), (12, 255, 255))
RED2 = ((155, 110, 90), (179, 255, 255))


def mask_boxes(mask: np.ndarray, min_area: int, group: bool = False):
    """从二值掩码取外接框（归一化 0..1），group=True 时合并为一个大框。"""
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    boxes = []
    for c in contours:
        area = cv2.contourArea(c)
        if area < min_area:
            continue
        x, y, w, h = cv2.boundingRect(c)
        if w < 8 or h < 8:
            continue
        boxes.append((x, y, w, h, area))
    if not boxes:
        return []
    if group and len(boxes) >= 2:
        # 高地靶：4 块面板合并为整组一个框（与目标检测 Target 语义一致）
        xs = [b[0] for b in boxes]; ys = [b[1] for b in boxes]
        x2 = [b[0] + b[2] for b in boxes]; y2 = [b[1] + b[3] for b in boxes]
        boxes = [(min(xs), min(ys), max(x2) - min(xs), max(y2) - min(ys),
                  sum(b[4] for b in boxes))]
    H, W = mask.shape
    out = []
    for x, y, w, h, _ in boxes:
        out.append(((x + w / 2) / W, (y + h / 2) / H, w / W, h / H))
    return out


def label_image(path: Path, kind: str) -> list[tuple[int, float, float, float, float]]:
    img = cv2.imread(str(path))
    if img is None:
        return []
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    H, W = img.shape[:2]
    if kind == "highland":
        mask = cv2.inRange(hsv, np.array(GREEN[0]), np.array(GREEN[1]))
        boxes = mask_boxes(mask, min_area=W * H * 0.002, group=True)
        cls = CLASS_IDS["highland"]
    else:
        m1 = cv2.inRange(hsv, np.array(RED1[0]), np.array(RED1[1]))
        m2 = cv2.inRange(hsv, np.array(RED2[0]), np.array(RED2[1]))
        mask = cv2.bitwise_or(m1, m2)
        boxes = mask_boxes(mask, min_area=W * H * 0.001, group=False)
        cls = CLASS_IDS["base"]
    return [(cls, cx, cy, w, h) for cx, cy, w, h in boxes]


def main():
    total = 0
    empty = 0
    for kind in CLASS_IDS:
        folder = DATA / kind
        imgs = sorted(folder.glob("*.jpg")) + sorted(folder.glob("*.png"))
        print(f"[{kind}] {len(imgs)} 张图片")
        for img in imgs:
            boxes = label_image(img, kind)
            txt = img.with_suffix(".txt")
            if boxes:
                lines = [f"{c} {cx:.6f} {cy:.6f} {w:.6f} {h:.6f}"
                         for c, cx, cy, w, h in boxes]
                txt.write_text("\n".join(lines) + "\n", encoding="utf-8")
                total += len(boxes)
            else:
                txt.write_text("", encoding="utf-8")
                empty += 1
    print(f"完成：{total} 个框，{empty} 张图标注为空")

    yaml = DATA / "dataset.yaml"
    yaml.write_text(
        f"path: {DATA.as_posix()}\n"
        "train: images/train\n"
        "val: images/val\n"
        "names:\n"
        "  0: highland\n"
        "  1: base\n",
        encoding="utf-8",
    )
    print(f"数据集配置：{yaml}")


if __name__ == "__main__":
    main()
