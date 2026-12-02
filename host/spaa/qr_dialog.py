"""spaa.qr_dialog — 按 0 弹出的配对二维码。

二维码内容是与 Android `net/Pairing.kt` 约定的 JSON（见 `netstack/pairing.py`）：
本机 IP、视频端口基址、槽位/队伍；手机扫码后据此连接，不用手填 IP。

弹窗里列出本机所有"已连接"网卡的 IP 供切换——多网卡（VPN/热点/以太网）时
自动猜的出口 IP 未必是手机能连到的那个，让用户扫之前自己确认，避免扫完
图传包发到错误地址、电脑黑屏。

没装 `qrcode` 时不报错，退化成"显示文本 + 复制"面板。
"""
from __future__ import annotations

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QImage, QPixmap
from PyQt5.QtWidgets import (
    QApplication, QComboBox, QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout,
)

from netstack import ipcfg, pairing

STYLE = """
QDialog { background: #0E1418; }
QLabel { color: #E8F0F4; font-family: "Microsoft YaHei UI"; }
QLabel#title { font-size: 16px; font-weight: 600; }
QLabel#sub { color: #7A8B94; font-size: 12px; }
QLabel#hint { color: #FFC53D; font-size: 11px; }
QLabel#code { color: #B9C7CE; font-family: Consolas; font-size: 11px; }
QComboBox {
    background: #16303A; color: #E8F0F4; border: 1px solid #1F4A57;
    border-radius: 6px; padding: 5px 10px; font-family: "Microsoft YaHei UI";
}
QComboBox QAbstractItemView { background: #16303A; color: #E8F0F4; selection-background-color: #1B4150; }
QPushButton {
    background: #16303A; color: #E8F0F4; border: 1px solid #1F4A57;
    border-radius: 6px; padding: 6px 14px;
}
QPushButton:hover { background: #1B4150; }
"""


def _pil_to_pixmap(img) -> QPixmap:
    img = img.convert("RGB")
    w, h = img.size
    data = img.tobytes("raw", "RGB")
    qimg = QImage(data, w, h, 3 * w, QImage.Format_RGB888).copy()
    return QPixmap.fromImage(qimg)


def _candidate_ips(current: str) -> list[tuple[str, str]]:
    """[(显示文本, IP)]：当前 IP 永远排第一，其次所有 up 且拿到 IPv4 的网卡。"""
    out: list[tuple[str, str]] = []
    seen: set[str] = set()
    if current and current not in ("127.0.0.1",):
        out.append((f"{current}   （当前）", current))
        seen.add(current)
    try:
        addrs = ipcfg.list_adapters()
    except Exception:
        addrs = []
    for a in addrs:
        ip = a.get("ipv4") or ""
        up = bool(a.get("up"))
        if not up or not ip or ip.startswith("169.254.") or ip in seen:
            continue  # 跳过未连接 / APIPA 自动地址 / 重复
        seen.add(ip)
        out.append((f"{ip}   ·   {a.get('name', '')}", ip))
    if not out:
        out.append((current or "127.0.0.1", current or "127.0.0.1"))
    return out


class QrDialog(QDialog):

    def __init__(self, payload: dict, parent=None):
        super().__init__(parent)
        self.payload = dict(payload)
        self.setWindowTitle("扫码配对")
        self.setStyleSheet(STYLE)
        self.setMinimumWidth(460)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 16)
        lay.setSpacing(10)

        title = QLabel("手机扫码连接本机")
        title.setObjectName("title")
        lay.addWidget(title)

        # ── IP 选择：多网卡时让用户确认 ──
        cands = _candidate_ips(self.payload.get("ip", ""))
        ip_row = QHBoxLayout()
        ip_lbl = QLabel("本机 IP：")
        ip_lbl.setObjectName("sub")
        ip_row.addWidget(ip_lbl)
        self.ip_combo = QComboBox()
        for text, ip in cands:
            self.ip_combo.addItem(text, ip)
        ip_row.addWidget(self.ip_combo, 1)
        lay.addLayout(ip_row)

        hint = QLabel("手机必须和所选网卡在同一网络（同一 WiFi / 手机热点）。扫错 IP 会导致手机有画面、电脑黑屏。")
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        lay.addWidget(hint)

        self.sub = QLabel()
        self.sub.setObjectName("sub")
        self.sub.setWordWrap(True)
        lay.addWidget(self.sub)

        self.qr_label = QLabel()
        self.qr_label.setAlignment(Qt.AlignCenter)
        lay.addWidget(self.qr_label)

        self.code = QLabel()
        self.code.setObjectName("code")
        self.code.setWordWrap(True)
        self.code.setTextInteractionFlags(Qt.TextSelectableByMouse)
        lay.addWidget(self.code)

        row = QHBoxLayout()
        row.addStretch(1)
        btn_copy = QPushButton("复制内容")
        btn_copy.clicked.connect(self._copy)
        row.addWidget(btn_copy)
        btn_ok = QPushButton("关闭")
        btn_ok.clicked.connect(self.accept)
        row.addWidget(btn_ok)
        lay.addLayout(row)

        self.ip_combo.currentIndexChanged.connect(self._rebuild)
        self._rebuild()

    def _rebuild(self) -> None:
        ip = self.ip_combo.currentData() or self.payload.get("ip", "")
        self.payload["ip"] = ip
        self.text = pairing.to_json(self.payload)
        self.sub.setText(pairing.describe(self.payload) +
                         f"   ·   UDP {self.payload.get('udp')} / TCP {self.payload.get('tcp')}")
        self.code.setText(self.text)
        img = pairing.qr_image(self.text, box_size=8)
        if img is not None:
            self.qr_label.setPixmap(_pil_to_pixmap(img))
        else:
            self.qr_label.setText("未安装 qrcode，无法生成二维码。\n"
                                  "pip install qrcode   （装完重开即可）\n"
                                  "可复制下面的连接码发到手机粘贴。")

    def _copy(self) -> None:
        QApplication.clipboard().setText(self.text)
