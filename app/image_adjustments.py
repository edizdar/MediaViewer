"""Image adjustment panel for brightness, contrast, and gamma correction."""

from PySide6.QtCore import Qt, Signal, QTimer
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QSlider,
    QPushButton,
    QFrame,
)

from app.localization import loc


class AdjustmentSlider(QWidget):
    """A labeled slider with value display and optional decimal formatting."""

    value_changed = Signal(int)
    slider_released = Signal()

    def __init__(
        self,
        label: str,
        min_val: int,
        max_val: int,
        default: int,
        divisor: int = 1,
        suffix: str = "",
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._default = default
        self._divisor = divisor
        self._suffix = suffix

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 4, 0, 4)
        layout.setSpacing(2)

        # Label + value row
        label_row = QHBoxLayout()
        self._name_label = QLabel(label)
        self._name_label.setStyleSheet("font-size: 12px; color: #a6adc8;")
        label_row.addWidget(self._name_label)
        label_row.addStretch()

        self._value_label = QLabel(self._format_value(default))
        self._value_label.setStyleSheet(
            "font-size: 12px; color: #89b4fa; font-weight: bold; min-width: 44px;"
        )
        self._value_label.setAlignment(Qt.AlignmentFlag.AlignRight)
        label_row.addWidget(self._value_label)
        layout.addLayout(label_row)

        # Slider
        self._slider = QSlider(Qt.Orientation.Horizontal)
        self._slider.setCursor(Qt.CursorShape.PointingHandCursor)
        self._slider.setRange(min_val, max_val)
        self._slider.setValue(default)
        self._slider.valueChanged.connect(self._on_changed)
        self._slider.sliderReleased.connect(self.slider_released.emit)
        layout.addWidget(self._slider)

    def set_label(self, text: str) -> None:
        self._name_label.setText(text)

    def _format_value(self, value: int) -> str:
        if self._divisor != 1:
            return f"{value / self._divisor:.2f}{self._suffix}"
        return f"{value}{self._suffix}"

    def _on_changed(self, value: int) -> None:
        self._value_label.setText(self._format_value(value))
        self.value_changed.emit(value)

    def value(self) -> int:
        return self._slider.value()

    def set_value(self, value: int) -> None:
        self._slider.setValue(value)
        self._value_label.setText(self._format_value(self._slider.value()))

    def reset(self) -> None:
        self._slider.setValue(self._default)
        self._value_label.setText(self._format_value(self._default))


class AdjustmentsPanel(QWidget):
    """Side panel with brightness, contrast, gamma, and sharpness sliders.

    Emits adjustments_changed(brightness, contrast, gamma, sharpness) with a debounce
    so that heavy recalculations only happen after the user pauses sliding.
    """

    adjustments_changed = Signal(int, int, float, int)  # brightness, contrast, gamma, sharpness
    save_clicked = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("adjustmentsPanel")
        self.setFixedWidth(250)
        self.setStyleSheet(
            """
            QWidget#adjustmentsPanel {
                background-color: #181825;
                border-left: 1px solid #313244;
            }
            """
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(6)

        # Title
        self._title_label = QLabel(loc("adj_panel_title"))
        self._title_label.setStyleSheet(
            "font-size: 15px; font-weight: bold; color: #cdd6f4; padding-bottom: 4px;"
        )
        layout.addWidget(self._title_label)

        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.HLine)
        sep.setStyleSheet("background-color: #313244; max-height: 1px;")
        layout.addWidget(sep)

        # ── Brightness ──
        self._brightness = AdjustmentSlider(
            loc("adj_brightness"), -100, 100, 0
        )
        self._brightness.value_changed.connect(self._schedule_update)
        layout.addWidget(self._brightness)

        # ── Contrast ──
        self._contrast = AdjustmentSlider(
            loc("adj_contrast"), -100, 100, 0
        )
        self._contrast.value_changed.connect(self._schedule_update)
        layout.addWidget(self._contrast)

        # ── Gamma ── (stored as 10..300 → 0.10..3.00)
        self._gamma = AdjustmentSlider(
            loc("adj_gamma"), 10, 300, 100, divisor=100
        )
        self._gamma.value_changed.connect(self._schedule_update)
        layout.addWidget(self._gamma)

        # ── Sharpness / Netlik ── (0..100%)
        self._sharpness = AdjustmentSlider(
            loc("adj_sharpness"), 0, 100, 0, suffix="%"
        )
        self._sharpness.value_changed.connect(self._schedule_update)
        layout.addWidget(self._sharpness)

        # ── Smart Auto Enhance Button ──
        self._smart_btn = QPushButton(loc("adj_smart_btn"))
        self._smart_btn.setToolTip(loc("adj_smart_tip"))
        self._smart_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._smart_btn.setStyleSheet(
            """
            QPushButton {
                background-color: #313244;
                color: #89b4fa;
                border: 1px solid #45475a;
                border-radius: 5px;
                padding: 6px;
                font-size: 12px;
                font-weight: bold;
                margin-top: 8px;
            }
            QPushButton:hover {
                background-color: #45475a;
                color: #b4befe;
                border-color: #89b4fa;
            }
            """
        )
        self._smart_btn.clicked.connect(self.apply_smart_enhance)
        layout.addWidget(self._smart_btn)

        layout.addStretch()

        # ── Buttons row: Reset & Save ──
        btn_row = QHBoxLayout()
        self._reset_btn = QPushButton(loc("adj_reset_btn"))
        self._reset_btn.setToolTip(loc("adj_reset_btn"))
        self._reset_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._reset_btn.clicked.connect(self.reset)
        btn_row.addWidget(self._reset_btn)

        self._save_btn = QPushButton(loc("adj_save_btn"))
        self._save_btn.setObjectName("accentButton")
        self._save_btn.setToolTip(loc("adj_save_btn"))
        self._save_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._save_btn.clicked.connect(self.save_clicked.emit)
        btn_row.addWidget(self._save_btn)
        layout.addLayout(btn_row)

        # Responsive live update timer (25ms) — smooth real-time preview
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(25)
        self._timer.timeout.connect(self._emit_changes)

        # Emit immediately on slider release
        self._brightness.slider_released.connect(self._emit_changes)
        self._contrast.slider_released.connect(self._emit_changes)
        self._gamma.slider_released.connect(self._emit_changes)
        self._sharpness.slider_released.connect(self._emit_changes)

    # ── Public API ──────────────────────────────────────────────────────

    def retranslate_ui(self) -> None:
        """Update slider and button labels for active language."""
        self._title_label.setText(loc("adj_panel_title"))
        self._brightness.set_label(loc("adj_brightness"))
        self._contrast.set_label(loc("adj_contrast"))
        self._gamma.set_label(loc("adj_gamma"))
        self._sharpness.set_label(loc("adj_sharpness"))
        self._smart_btn.setText(loc("adj_smart_btn"))
        self._smart_btn.setToolTip(loc("adj_smart_tip"))
        self._reset_btn.setText(loc("adj_reset_btn"))
        self._reset_btn.setToolTip(loc("adj_reset_btn"))
        self._save_btn.setText(loc("adj_save_btn"))
        self._save_btn.setToolTip(loc("adj_save_btn"))

    def set_save_visible(self, visible: bool) -> None:
        """Show or hide the Save button (e.g. visible for images, hidden for videos)."""
        self._save_btn.setVisible(visible)

    def reset(self) -> None:
        """Reset all sliders to their defaults cleanly."""
        self._timer.stop()
        self._brightness.blockSignals(True)
        self._contrast.blockSignals(True)
        self._gamma.blockSignals(True)
        self._sharpness.blockSignals(True)
        self._brightness.reset()
        self._contrast.reset()
        self._gamma.reset()
        self._sharpness.reset()
        self._brightness.blockSignals(False)
        self._contrast.blockSignals(False)
        self._gamma.blockSignals(False)
        self._sharpness.blockSignals(False)
        self._emit_changes()

    def apply_smart_enhance(self) -> None:
        """Apply an optimal balance of contrast, brightness, shadow lift, and crisp sharpness."""
        self._timer.stop()
        for widget in (self._brightness, self._contrast, self._gamma, self._sharpness):
            widget.blockSignals(True)
        self._brightness.set_value(8)
        self._contrast.set_value(24)
        self._gamma.set_value(125)
        self._sharpness.set_value(35)
        for widget in (self._brightness, self._contrast, self._gamma, self._sharpness):
            widget.blockSignals(False)
        self._emit_changes()

    def has_adjustments(self) -> bool:
        """Return True if any adjustment differs from the default."""
        return (
            self._brightness.value() != 0
            or self._contrast.value() != 0
            or self._gamma.value() != 100
            or self._sharpness.value() != 0
        )

    # ── Private ─────────────────────────────────────────────────────────

    def _schedule_update(self) -> None:
        self._timer.start()

    def _emit_changes(self) -> None:
        self._timer.stop()
        gamma = self._gamma.value() / 100.0
        self.adjustments_changed.emit(
            self._brightness.value(),
            self._contrast.value(),
            gamma,
            self._sharpness.value(),
        )
