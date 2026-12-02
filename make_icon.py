"""Gera um icon.ico simples (so usado se o icon.ico do GSTX nao estiver na pasta)."""
import os, sys
if os.path.exists("icon.ico"): print("icon.ico ja existe, nada a fazer"); sys.exit(0)
from PySide6.QtCore import Qt, QRectF
from PySide6.QtGui import QGuiApplication, QImage, QPainter, QColor, QLinearGradient, QFont, QPainterPath

app = QGuiApplication([])
img = QImage(256, 256, QImage.Format_ARGB32)
img.fill(Qt.transparent)
p = QPainter(img)
p.setRenderHint(QPainter.Antialiasing)
path = QPainterPath()
path.addRoundedRect(QRectF(8, 8, 240, 240), 56, 56)
g = QLinearGradient(0, 0, 256, 256)
g.setColorAt(0, QColor("#4da3ff"))
g.setColorAt(1, QColor("#1b2a49"))
p.fillPath(path, g)
p.setPen(Qt.white)
p.setFont(QFont("Segoe UI", 110, QFont.Bold))
p.drawText(QRectF(0, 0, 256, 256), Qt.AlignCenter, "G")
p.end()
print("icon.ico criado" if img.save("icon.ico") else "Nao consegui gerar o icon.ico (o exe sai sem icone)")
