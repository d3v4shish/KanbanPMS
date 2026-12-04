from PyQt5.QtCore import QEvent, QPoint, QRect, QRectF, Qt, pyqtSignal
from PyQt5.QtGui import QColor, QPainter, QPainterPath, QPen
from PyQt5.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from .const import UI_COLORS, clampMenuScale, getMenuMetrics, getTopToolbarButtonStyle, isClassicGtk


class OnboardingTour(QWidget):
    closed = pyqtSignal()

    def __init__(self, parent, steps, scale_provider=None):
        super().__init__(parent)
        self._parent = parent
        self._steps = list(steps or [])
        self._index = -1
        self._target_rect = QRect()
        self._scale_provider = scale_provider
        self._closed_emitted = False
        self.setObjectName("onboarding-tour-overlay")
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAttribute(Qt.WA_StyledBackground, False)
        self.hide()
        if self._parent is not None:
            self._parent.installEventFilter(self)
        self._initUi()

    def _initUi(self):
        self.card = QFrame(self)
        self.card.setObjectName("onboarding-tour-card")
        layout = QVBoxLayout()
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(9)
        self.card.setLayout(layout)

        self.lbl_counter = QLabel(self.card)
        self.lbl_counter.setObjectName("onboarding-tour-counter")
        self.lbl_title = QLabel(self.card)
        self.lbl_title.setObjectName("onboarding-tour-title")
        self.lbl_body = QLabel(self.card)
        self.lbl_body.setObjectName("onboarding-tour-body")
        self.lbl_body.setWordWrap(True)
        self.lbl_body.setMinimumWidth(260)
        self.lbl_body.setMaximumWidth(380)

        self.actions = QHBoxLayout()
        self.actions.setContentsMargins(0, 4, 0, 0)
        self.actions.setSpacing(8)
        self.btn_back = QPushButton("Back", self.card)
        self.btn_next = QPushButton("Next", self.card)
        self.btn_skip = QPushButton("Skip", self.card)
        self.actions.addWidget(self.btn_back)
        self.actions.addStretch(1)
        self.actions.addWidget(self.btn_skip)
        self.actions.addWidget(self.btn_next)

        layout.addWidget(self.lbl_counter)
        layout.addWidget(self.lbl_title)
        layout.addWidget(self.lbl_body)
        layout.addLayout(self.actions)

        self.btn_back.clicked.connect(self.previousStep)
        self.btn_next.clicked.connect(self.nextStep)
        self.btn_skip.clicked.connect(self.closeTour)
        self._applyStyle()

    def _scale(self):
        if self._scale_provider:
            try:
                return clampMenuScale(self._scale_provider())
            except Exception:
                return 1.0
        return 1.0

    def _applyStyle(self):
        scale = self._scale()
        metrics = getMenuMetrics(scale)
        self.card.setStyleSheet(
            f"""
QFrame#onboarding-tour-card {{
    background-color: {UI_COLORS['surface_bg']};
    color: {UI_COLORS['text_primary']};
    border: 1px solid {UI_COLORS['border_strong']};
    border-radius: 8px;
}}
QLabel#onboarding-tour-counter {{
    color: {UI_COLORS['text_muted']};
    font-size: {metrics["toolbar_font"] if isClassicGtk() else max(10, round(11 * scale))}px;
    font-weight: 700;
}}
QLabel#onboarding-tour-title {{
    color: {UI_COLORS['text_primary']};
    font-size: {max(14, int(round(17 * scale)))}px;
    font-weight: 800;
}}
QLabel#onboarding-tour-body {{
    color: {UI_COLORS['text_secondary']};
    font-size: {max(13, metrics["toolbar_font"]) if isClassicGtk() else max(12, round(13 * scale))}px;
    line-height: {max(18, int(round(19 * scale)))}px;
}}
"""
        )
        button_style = getTopToolbarButtonStyle(scale)
        for button in (self.btn_back, self.btn_next, self.btn_skip):
            button.setStyleSheet(button_style)

    def start(self):
        if self._parent is None or not self._steps:
            return False
        self._closed_emitted = False
        self.setGeometry(self._parent.rect())
        self.show()
        self.raise_()
        self.setFocus(Qt.OtherFocusReason)
        if not self._showStep(self._nextAvailableIndex(-1)):
            self.hide()
            return False
        return True

    def isActive(self):
        return self.isVisible()

    def currentIndex(self):
        return self._index

    def closeTour(self):
        self.hide()
        if not self._closed_emitted:
            self._closed_emitted = True
            self.closed.emit()

    def nextStep(self):
        next_index = self._nextAvailableIndex(self._index)
        if next_index < 0:
            self.closeTour()
            return
        self._showStep(next_index)

    def previousStep(self):
        previous_index = self._previousAvailableIndex(self._index)
        if previous_index >= 0:
            self._showStep(previous_index)

    def eventFilter(self, watched, event):
        if watched is self._parent and event.type() == QEvent.Resize:
            self.setGeometry(self._parent.rect())
            self._positionCard()
            self.update()
        return super().eventFilter(watched, event)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.closeTour()
            event.accept()
            return
        if event.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.nextStep()
            event.accept()
            return
        super().keyPressEvent(event)

    def closeEvent(self, event):
        self.closeTour()
        event.accept()

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        overlay = QPainterPath()
        overlay.addRect(QRectF(self.rect()))
        if not self._target_rect.isNull():
            spotlight = QRectF(self._target_rect.adjusted(-8, -8, 8, 8))
            overlay.addRoundedRect(spotlight, 8, 8)
            overlay.setFillRule(Qt.OddEvenFill)
        painter.fillPath(overlay, QColor(0, 0, 0, 145))
        if not self._target_rect.isNull():
            painter.setPen(QPen(QColor(UI_COLORS["accent"]), 3))
            painter.drawRoundedRect(QRectF(self._target_rect.adjusted(-7, -7, 7, 7)), 8, 8)

    def _showStep(self, index):
        if index < 0 or index >= len(self._steps):
            return False
        target = self._targetForStep(index)
        if target is None:
            return False
        self._index = index
        step = self._steps[index]
        self.lbl_counter.setText(f"Step {index + 1} of {len(self._steps)}")
        self.lbl_title.setText(str(step.get("title", "") or ""))
        self.lbl_body.setText(str(step.get("body", "") or ""))
        self._target_rect = self._rectForTarget(target)
        self.btn_back.setEnabled(self._previousAvailableIndex(index) >= 0)
        self.btn_next.setText("Finish" if self._nextAvailableIndex(index) < 0 else "Next")
        self._applyStyle()
        self.card.adjustSize()
        self._positionCard()
        self.raise_()
        self.card.raise_()
        self.update()
        return True

    def _targetForStep(self, index):
        if index < 0 or index >= len(self._steps):
            return None
        provider = self._steps[index].get("target")
        target = provider() if callable(provider) else provider
        if isinstance(target, QRect):
            return target if target.isValid() else None
        if target is None:
            return None
        try:
            if not target.isVisible() or not target.isEnabled():
                return None
            rect = target.rect()
            if rect.width() <= 0 or rect.height() <= 0:
                return None
        except Exception:
            return None
        return target

    def _nextAvailableIndex(self, index):
        for candidate in range(index + 1, len(self._steps)):
            if self._targetForStep(candidate) is not None:
                return candidate
        return -1

    def _previousAvailableIndex(self, index):
        for candidate in range(index - 1, -1, -1):
            if self._targetForStep(candidate) is not None:
                return candidate
        return -1

    def _rectForTarget(self, target):
        if isinstance(target, QRect):
            return target
        if target is None or self._parent is None:
            return QRect()
        top_left = target.mapTo(self._parent, QPoint(0, 0))
        return QRect(top_left, target.size())

    def _positionCard(self):
        if self.card is None:
            return
        margin = 14
        size = self.card.sizeHint()
        width = min(max(320, size.width()), max(320, self.width() - (margin * 2)))
        height = size.height()
        target = self._target_rect
        if target.isNull():
            x = (self.width() - width) // 2
            y = (self.height() - height) // 2
        else:
            x = target.right() + 18
            if x + width + margin > self.width():
                x = target.left() - width - 18
            if x < margin:
                x = min(max(margin, target.left()), max(margin, self.width() - width - margin))
            y = target.top()
            if y + height + margin > self.height():
                y = self.height() - height - margin
            if y < margin:
                y = margin
        self.card.setGeometry(int(x), int(y), int(width), int(height))

    def deleteLater(self):
        if self._parent is not None:
            try:
                self._parent.removeEventFilter(self)
            except Exception:
                pass
        super().deleteLater()
