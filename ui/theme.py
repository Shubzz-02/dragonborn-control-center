"""Dark-fantasy Nordic charcoal & muted gold PySide6 theme."""

from __future__ import annotations

PALETTE = {
    "bg_deep": "#111317",
    "bg_panel": "#181b21",
    "bg_card": "#1f232b",
    "bg_input": "#14171c",
    "bg_hover": "#272c36",
    "bg_selected": "#2e2a1f",
    "border": "#2e3440",
    "border_strong": "#434b5c",
    "gold": "#c9a45c",
    "gold_bright": "#e2c588",
    "gold_dim": "#876d3b",
    "text": "#e4e6ea",
    "text_muted": "#9aa1ae",
    "text_faint": "#6d7482",
    "success": "#63a375",
    "warning": "#d19a4f",
    "danger": "#c45b5b",
    "info": "#6c9bc9",
}

STYLESHEET = f"""
QMainWindow, QWidget {{
    background-color: {PALETTE['bg_deep']};
    color: {PALETTE['text']};
    font-family: 'Segoe UI', 'Inter', sans-serif;
    font-size: 13px;
}}

QFrame#Sidebar {{
    background-color: {PALETTE['bg_panel']};
    border-right: 1px solid {PALETTE['border']};
}}

QFrame#Card, QGroupBox {{
    background-color: {PALETTE['bg_card']};
    border: 1px solid {PALETTE['border']};
    border-radius: 6px;
}}

QGroupBox {{
    margin-top: 10px;
    padding: 12px 10px 10px 10px;
    font-weight: 600;
    color: {PALETTE['gold_bright']};
}}

QGroupBox::title {{
    subcontrol-origin: margin;
    left: 10px;
    padding: 0 5px;
    color: {PALETTE['gold']};
}}

QFrame#QueuePanel {{
    background-color: {PALETTE['bg_panel']};
    border-top: 1px solid {PALETTE['border_strong']};
}}

QLabel#AppTitle {{
    font-family: 'Georgia', 'Cambria', serif;
    font-size: 16px;
    font-weight: 700;
    color: {PALETTE['gold_bright']};
    letter-spacing: 0.6px;
}}

QLabel#PageTitle {{
    font-family: 'Georgia', 'Cambria', serif;
    font-size: 20px;
    font-weight: 700;
    color: {PALETTE['gold_bright']};
}}

QLabel#PageSubtitle {{
    color: {PALETTE['text_muted']};
    font-size: 12px;
}}

QLabel#StatValue {{
    font-size: 18px;
    font-weight: 600;
    color: {PALETTE['text']};
}}

QLabel#StatLabel {{
    font-size: 11px;
    color: {PALETTE['text_muted']};
    text-transform: uppercase;
    letter-spacing: 0.5px;
}}

QListWidget#NavList {{
    background-color: transparent;
    border: none;
    outline: none;
    padding: 4px 6px;
}}

QListWidget#NavList::item {{
    padding: 8px 10px;
    margin: 1px 0;
    border-radius: 4px;
    color: {PALETTE['text_muted']};
    border-left: 2px solid transparent;
}}

QListWidget#NavList::item:hover {{
    background-color: {PALETTE['bg_hover']};
    color: {PALETTE['text']};
}}

QListWidget#NavList::item:selected {{
    background-color: {PALETTE['bg_selected']};
    color: {PALETTE['gold_bright']};
    border-left: 2px solid {PALETTE['gold']};
    font-weight: 600;
}}

QPushButton {{
    background-color: {PALETTE['bg_hover']};
    color: {PALETTE['text']};
    border: 1px solid {PALETTE['border_strong']};
    border-radius: 4px;
    padding: 6px 12px;
    font-weight: 500;
}}

QPushButton:hover {{
    background-color: #303643;
    border-color: {PALETTE['gold_dim']};
}}

QPushButton:pressed {{
    background-color: {PALETTE['bg_selected']};
}}

QPushButton:disabled {{
    color: {PALETTE['text_faint']};
    background-color: {PALETTE['bg_panel']};
    border-color: {PALETTE['border']};
}}

QPushButton#PrimaryButton {{
    background-color: #3a311e;
    color: {PALETTE['gold_bright']};
    border: 1px solid {PALETTE['gold']};
    font-weight: 600;
}}

QPushButton#PrimaryButton:hover {{
    background-color: #4b3f25;
    border-color: {PALETTE['gold_bright']};
}}

QPushButton#DangerButton {{
    background-color: #382022;
    color: #ef9c9c;
    border: 1px solid {PALETTE['danger']};
}}

QPushButton#DangerButton:hover {{
    background-color: #4a282b;
}}

QLineEdit, QTextEdit, QPlainTextEdit, QComboBox, QSpinBox, QDoubleSpinBox {{
    background-color: {PALETTE['bg_input']};
    color: {PALETTE['text']};
    border: 1px solid {PALETTE['border']};
    border-radius: 4px;
    padding: 5px 8px;
    selection-background-color: {PALETTE['gold_dim']};
}}

QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {{
    border-color: {PALETTE['gold']};
}}

QComboBox::drop-down {{
    border: none;
    width: 20px;
}}

QTableWidget, QTreeWidget, QListWidget {{
    background-color: {PALETTE['bg_input']};
    alternate-background-color: #171a20;
    border: 1px solid {PALETTE['border']};
    border-radius: 4px;
    gridline-color: {PALETTE['border']};
    selection-background-color: {PALETTE['bg_selected']};
    selection-color: {PALETTE['gold_bright']};
}}

QHeaderView::section {{
    background-color: {PALETTE['bg_card']};
    color: {PALETTE['gold']};
    padding: 6px 8px;
    border: none;
    border-right: 1px solid {PALETTE['border']};
    border-bottom: 1px solid {PALETTE['border_strong']};
    font-weight: 600;
    font-size: 12px;
}}

QTabWidget::pane {{
    border: 1px solid {PALETTE['border']};
    background-color: {PALETTE['bg_card']};
    border-radius: 4px;
}}

QTabBar::tab {{
    background-color: {PALETTE['bg_panel']};
    color: {PALETTE['text_muted']};
    padding: 7px 14px;
    border: 1px solid {PALETTE['border']};
    border-bottom: none;
    border-top-left-radius: 4px;
    border-top-right-radius: 4px;
    margin-right: 2px;
}}

QTabBar::tab:selected {{
    background-color: {PALETTE['bg_card']};
    color: {PALETTE['gold_bright']};
    border-top: 2px solid {PALETTE['gold']};
}}

QProgressBar {{
    background-color: {PALETTE['bg_input']};
    border: 1px solid {PALETTE['border']};
    border-radius: 4px;
    height: 16px;
    text-align: center;
    color: {PALETTE['text']};
    font-size: 11px;
}}

QProgressBar::chunk {{
    background-color: {PALETTE['gold']};
    border-radius: 3px;
}}

QScrollBar:vertical {{
    background-color: {PALETTE['bg_panel']};
    width: 10px;
    border: none;
}}

QScrollBar::handle:vertical {{
    background-color: #363d4b;
    min-height: 24px;
    border-radius: 4px;
    margin: 2px;
}}

QScrollBar::handle:vertical:hover {{
    background-color: {PALETTE['gold_dim']};
}}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0;
}}

QStatusBar {{
    background-color: {PALETTE['bg_panel']};
    border-top: 1px solid {PALETTE['border']};
    color: {PALETTE['text_muted']};
    font-size: 12px;
}}

QSplitter::handle {{
    background-color: {PALETTE['border']};
}}

QCheckBox::indicator {{
    width: 15px;
    height: 15px;
    border: 1px solid {PALETTE['border_strong']};
    border-radius: 3px;
    background-color: {PALETTE['bg_input']};
}}

QCheckBox::indicator:checked {{
    background-color: {PALETTE['gold']};
    border-color: {PALETTE['gold_bright']};
}}
"""
