"""Minimal geometric Nordic icons generated dynamically via QPainter (zero copyrighted assets)."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap, QPolygonF

from ui.theme import PALETTE


def make_nav_icon(kind: str, color: str = PALETTE["gold"], size: int = 20) -> QIcon:
    pix = QPixmap(size, size)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    pen = QPen(QColor(color), 1.6)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)

    m = size / 20.0
    if kind == "dashboard":
        p.drawRect(QRectF(3 * m, 3 * m, 6 * m, 6 * m))
        p.drawRect(QRectF(11 * m, 3 * m, 6 * m, 6 * m))
        p.drawRect(QRectF(3 * m, 11 * m, 6 * m, 6 * m))
        p.drawRect(QRectF(11 * m, 11 * m, 6 * m, 6 * m))
    elif kind == "sword":
        p.drawLine(QPointF(4 * m, 16 * m), QPointF(16 * m, 4 * m))
        p.drawLine(QPointF(12 * m, 4 * m), QPointF(16 * m, 4 * m))
        p.drawLine(QPointF(16 * m, 4 * m), QPointF(16 * m, 8 * m))
        p.drawLine(QPointF(5 * m, 11 * m), QPointF(9 * m, 15 * m))
    elif kind == "bow":
        p.drawArc(QRectF(2 * m, 3 * m, 13 * m, 14 * m), -90 * 16, 180 * 16)
        p.drawLine(QPointF(8.5 * m, 3 * m), QPointF(8.5 * m, 17 * m))
        p.drawLine(QPointF(4 * m, 10 * m), QPointF(17 * m, 10 * m))
        p.drawLine(QPointF(14.5 * m, 7.5 * m), QPointF(17 * m, 10 * m))
        p.drawLine(QPointF(14.5 * m, 12.5 * m), QPointF(17 * m, 10 * m))
    elif kind == "shield":
        poly = QPolygonF([
            QPointF(10 * m, 2.5 * m),
            QPointF(16.5 * m, 5 * m),
            QPointF(15.5 * m, 12.5 * m),
            QPointF(10 * m, 17.5 * m),
            QPointF(4.5 * m, 12.5 * m),
            QPointF(3.5 * m, 5 * m),
        ])
        p.drawPolygon(poly)
        p.drawLine(QPointF(10 * m, 5 * m), QPointF(10 * m, 14.5 * m))
    elif kind == "inventory":
        p.drawRoundedRect(QRectF(3.5 * m, 6 * m, 13 * m, 11 * m), 2 * m, 2 * m)
        p.drawArc(QRectF(7 * m, 3 * m, 6 * m, 6 * m), 0, 180 * 16)
    elif kind == "alchemy":
        poly = QPolygonF([
            QPointF(8 * m, 3 * m),
            QPointF(12 * m, 3 * m),
            QPointF(12 * m, 8 * m),
            QPointF(16 * m, 16 * m),
            QPointF(4 * m, 16 * m),
            QPointF(8 * m, 8 * m),
        ])
        p.drawPolygon(poly)
        p.drawLine(QPointF(6 * m, 12.5 * m), QPointF(14 * m, 12.5 * m))
    elif kind == "character":
        p.drawEllipse(QRectF(7 * m, 3 * m, 6 * m, 6 * m))
        p.drawArc(QRectF(4 * m, 10.5 * m, 12 * m, 9 * m), 0, 180 * 16)
    elif kind == "skills":
        poly = QPolygonF([
            QPointF(10 * m, 2.5 * m),
            QPointF(12.2 * m, 7.6 * m),
            QPointF(17.5 * m, 8.1 * m),
            QPointF(13.5 * m, 11.7 * m),
            QPointF(14.7 * m, 17 * m),
            QPointF(10 * m, 14.2 * m),
            QPointF(5.3 * m, 17 * m),
            QPointF(6.5 * m, 11.7 * m),
            QPointF(2.5 * m, 8.1 * m),
            QPointF(7.8 * m, 7.6 * m),
        ])
        p.drawPolygon(poly)
    elif kind == "spells":
        p.drawEllipse(QRectF(3.5 * m, 3.5 * m, 13 * m, 13 * m))
        p.drawLine(QPointF(10 * m, 5.5 * m), QPointF(14 * m, 12.5 * m))
        p.drawLine(QPointF(14 * m, 12.5 * m), QPointF(6 * m, 12.5 * m))
        p.drawLine(QPointF(6 * m, 12.5 * m), QPointF(10 * m, 5.5 * m))
    elif kind == "npcs":
        p.drawEllipse(QRectF(4.5 * m, 4.5 * m, 5 * m, 5 * m))
        p.drawEllipse(QRectF(11 * m, 5.5 * m, 4 * m, 4 * m))
        p.drawArc(QRectF(2.5 * m, 11 * m, 9 * m, 7 * m), 0, 180 * 16)
        p.drawArc(QRectF(9.5 * m, 11.5 * m, 8 * m, 6 * m), 0, 180 * 16)
    elif kind == "world":
        p.drawEllipse(QRectF(3 * m, 3 * m, 14 * m, 14 * m))
        p.drawLine(QPointF(3 * m, 10 * m), QPointF(17 * m, 10 * m))
        p.drawEllipse(QRectF(7 * m, 3 * m, 6 * m, 14 * m))
    elif kind == "scripts":
        p.drawRect(QRectF(3 * m, 4 * m, 14 * m, 12 * m))
        p.drawLine(QPointF(6 * m, 8.5 * m), QPointF(9 * m, 10.5 * m))
        p.drawLine(QPointF(9 * m, 10.5 * m), QPointF(6 * m, 12.5 * m))
        p.drawLine(QPointF(10.5 * m, 12.5 * m), QPointF(14 * m, 12.5 * m))
    elif kind == "history":
        p.drawEllipse(QRectF(3 * m, 3 * m, 14 * m, 14 * m))
        p.drawLine(QPointF(10 * m, 6 * m), QPointF(10 * m, 10.5 * m))
        p.drawLine(QPointF(10 * m, 10.5 * m), QPointF(13.5 * m, 12.5 * m))
    elif kind == "presets":
        poly = QPolygonF([
            QPointF(11.5 * m, 2.5 * m),
            QPointF(5.5 * m, 11 * m),
            QPointF(10 * m, 11 * m),
            QPointF(8.5 * m, 17.5 * m),
            QPointF(14.5 * m, 9 * m),
            QPointF(10 * m, 9 * m),
        ])
        p.drawPolygon(poly)
    elif kind == "settings":
        p.drawEllipse(QRectF(6.5 * m, 6.5 * m, 7 * m, 7 * m))
        for deg in range(0, 360, 45):
            import math
            rad = math.radians(deg)
            p.drawLine(
                QPointF((10 + 4.8 * math.cos(rad)) * m, (10 + 4.8 * math.sin(rad)) * m),
                QPointF((10 + 7.2 * math.cos(rad)) * m, (10 + 7.2 * math.sin(rad)) * m),
            )
    else:
        # Crest diamond
        poly = QPolygonF([
            QPointF(10 * m, 2 * m),
            QPointF(17 * m, 10 * m),
            QPointF(10 * m, 18 * m),
            QPointF(3 * m, 10 * m),
        ])
        p.drawPolygon(poly)

    p.end()
    return QIcon(pix)


def make_app_pixmap(size: int = 128) -> QPixmap:
    """Create a Nordic diamond crest app emblem (original artwork, no copyrighted assets)."""
    pix = QPixmap(size, size)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)

    # Background dark slate shield/octagon
    p.setBrush(QColor("#14171d"))
    p.setPen(QPen(QColor(PALETTE["gold"]), size * 0.045))
    pad = size * 0.08
    outer = QPolygonF([
        QPointF(size * 0.5, pad),
        QPointF(size - pad * 1.4, size * 0.28),
        QPointF(size - pad * 1.4, size * 0.72),
        QPointF(size * 0.5, size - pad),
        QPointF(pad * 1.4, size * 0.72),
        QPointF(pad * 1.4, size * 0.28),
    ])
    p.drawPolygon(outer)

    # Inner diamond rune
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(QColor(PALETTE["gold_bright"]), size * 0.035))
    inner = QPolygonF([
        QPointF(size * 0.5, size * 0.22),
        QPointF(size * 0.73, size * 0.5),
        QPointF(size * 0.5, size * 0.78),
        QPointF(size * 0.27, size * 0.5),
    ])
    p.drawPolygon(inner)

    # Center vertical spire
    p.drawLine(QPointF(size * 0.5, size * 0.17), QPointF(size * 0.5, size * 0.83))
    p.drawEllipse(QRectF(size * 0.43, size * 0.43, size * 0.14, size * 0.14))

    p.end()
    return pix
