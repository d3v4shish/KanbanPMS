from PyQt5.QtWidgets import QSplitter, QWidget, QApplication
from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QLineEdit, QStackedWidget, QApplication, QWidget, QLabel, QPushButton, QTextEdit
from PyQt5.QtCore import Qt, pyqtSignal, QSignalBlocker
from PyQt5.QtCore import QRect
from PyQt5.QtGui import QPainter
from PyQt5.QtWidgets import QComboBox, QStyle, QStyleOptionComboBox

from .const import *
from .utils import *
import time

##
# Custom Splitter 
##
class MinimizableSplitter(QSplitter):
    """
    - Minimized if size is less than 1920
    """
    def __init__(self, parent: QWidget = None, orientation=Qt.Horizontal):
        super().__init__(orientation, parent)

        self.left_visible = True  # State of the left widget (collapsed or not)

        # Setup after widgets are added
        QApplication.instance().aboutToQuit.connect(self.cleanup)

    def initializeSizes(self):
        """Call this after adding widgets to the splitter."""
        screen_width = getScreenWidth()
        if screen_width < MINIMUM_SPLITTER_THRESHOLD:
            self.setSizes([SIDEBAR_CLOSED_WIDTH, 1])  # Minimize the left panel
            self.left_visible = False
        else:
            self.setSizes([SIDEBAR_OPEN_WIDTH, 1000])
            self.left_visible = True

    def toggleLeftPanel(self):
        """Toggle the visibility of the left pane."""
        if not self.count() >= 2:
            return  # Not enough widgets to toggle

        if self.left_visible:
            self.setSizes([SIDEBAR_CLOSED_WIDTH, 1])
        else:
            self.setSizes([SIDEBAR_OPEN_WIDTH, max(1, self.sizes()[1])])
        self.left_visible = not self.left_visible

    def setOpenWidth(self, width):
        width = max(90, int(width))
        if self.left_visible:
            self.setSizes([width, max(1, self.sizes()[1])])

    def cleanup(self):
        """Any cleanup actions on app exit."""
        pass

##
# Custom Selectable Button
##
class ChevronComboBox(QComboBox):
    """Paint the shared palette chevron for styled dropdowns."""

    def paintEvent(self, event):
        super().paintEvent(event)
        option = QStyleOptionComboBox()
        self.initStyleOption(option)
        arrow = self.style().subControlRect(QStyle.CC_ComboBox, option, QStyle.SC_ComboBoxArrow, self)
        bounds = QRect(0, 0, 12, 12)
        bounds.moveCenter(arrow.center())
        painter = QPainter(self)
        getAppIcon("expand_more", getIconTint()).paint(painter, bounds)
        painter.end()


class SelectableButton(QPushButton):
    """ 
    - keeps the clicked button highlighted.
    
    Emits  : text on the button when clicked.
    """
    clickedButton = pyqtSignal(str)
    def __init__(self, text):
        super().__init__(text)
        self.selected = False
        self.menu_scale = DEFAULT_MENU_SCALE
        self.applyMenuScale(self.menu_scale)
        self.clicked.connect(self.selectButton)  # Connect click event

    def applyMenuScale(self, scale):
        self.menu_scale = clampMenuScale(scale)
        self.setStyleSheet(getSelectableButtonStyle(self.menu_scale, self.selected))

    def selectButton(self):
        if not self.selected:
            self.setStyleSheet(getSelectableButtonStyle(self.menu_scale, True))
        self.selected = True
        self.clickedButton.emit(self.text())

    def deselectButton(self):
        if self.selected:
            self.setStyleSheet(getSelectableButtonStyle(self.menu_scale, False))
        self.selected = False


class ClickableStatusLabel(QLabel):
    clicked = pyqtSignal()

    def __init__(self, text="", parent=None):
        super().__init__(text, parent)
        self._interactive = False
        self.setInteractive(False)

    def setInteractive(self, interactive):
        self._interactive = bool(interactive)
        self.setFocusPolicy(Qt.StrongFocus if self._interactive else Qt.NoFocus)
        self.setCursor(Qt.PointingHandCursor if self._interactive else Qt.ArrowCursor)

    def isInteractive(self):
        return self._interactive

    def keyPressEvent(self, event):
        if self._interactive and event.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.clicked.emit()
            event.accept()
            return
        super().keyPressEvent(event)

    def mouseReleaseEvent(self, ev):
        if self._interactive and ev.button() == Qt.LeftButton:
            self.clicked.emit()
            ev.accept()
            return
        super().mouseReleaseEvent(ev)

# CustomWidget
# - on doubleClick - editable
# - on focusOut - ReadOnly
# - CustomQLabel = background can act like progress bar:

class TitleLabel(QLabel):
    clicked = pyqtSignal()
    def __init__(self, parent: QStackedWidget):
        super().__init__(parent)
        self.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        setWidgetTitle(self, f"title-label-{self.parent().name}")
        self.time = 0
        leading = 10 if self.parent().name == "board" else 8
        trailing = 6 if self.parent().name == "board" else 4
        vertical = 0
        self.setContentsMargins(leading, vertical, trailing, vertical)

    # create click event
    # 
    def mouseReleaseEvent(self, ev):
        n = time.time()
        if (n - self.time) > 0.08:
            self.clicked.emit()
    
    def mousePressEvent(self, ev):
        self.time = time.time()

    def mouseDoubleClickEvent(self, a0):
        if self.parent() and self.parent().isEditingEnabled():
            setNextWidgetInQStackedWidget(self.parent())

class TitleLineEdit(QLineEdit):
    def __init__(self, parent: QStackedWidget):
        super().__init__(parent)
        setWidgetTitle(self, f"title-edit-{self.parent().name}")
        leading = 10 if self.parent().name == "board" else 8
        trailing = 6 if self.parent().name == "board" else 4
        self.setContentsMargins(leading, 0, trailing, 0)
        self.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    
    def focusOutEvent(self, a0):
        if self.parent():
            # setNextWidgetInQStackedWidget(self.parent())
            self.parent().toggle()

class Title(QStackedWidget):
    titleChanged = pyqtSignal(str)
    def __init__(self, parent, text, name=None):
        super().__init__(parent=parent)
        ## for QSS: children are dependent on name, not title-name
        setWidgetName(self, f"title-{name}")
        self.name = name
        ##
        self.initUi()
        self._editing_enabled = True
        self.text = text
        self.setText(text)
        
        self.text_changed = False
        self.line_edit.textChanged.connect(self.textChangedHandler)
        
    
    def initUi(self):
        self.line_edit = TitleLineEdit(self)
        self.label     = TitleLabel(self)
        self.addWidget(self.line_edit)
        self.addWidget(self.label)
        self.setCurrentWidget(self.label)
        self.line_edit.returnPressed.connect(self.toggle)
        self.currentChanged.connect(self.updateGeometry)

    def sizeHint(self):
        if self.property("naturalTitleWidth") and self.currentWidget() is self.label:
            return self.label.sizeHint()
        return super().sizeHint()

    def getEditor(self):
        return self.line_edit
    
    def getViewer(self):
        return self.label

    def isEditingEnabled(self):
        return self._editing_enabled

    def setEditingEnabled(self, enabled):
        self._editing_enabled = bool(enabled)
        self.line_edit.setReadOnly(not self._editing_enabled)
        if not self._editing_enabled and self.currentWidget() == self.line_edit:
            self.setCurrentWidget(self.label)

    def toggle(self):
        # When we focus out of Editor, this should be called.
        if self.text_changed:
            self.titleChanged.emit(self.getViewer().text())
            self.text_changed = False

        if self.currentWidget() == self.line_edit:
            self.setCurrentWidget(self.label)
        elif self._editing_enabled:
            self.setCurrentWidget(self.line_edit)

    def _displayText(self, text):
        return str(text)

    def setText(self, text):
        if not isinstance(text, str):
            text = str(text)
        display_text = self._displayText(text)
        if self.label.text() != display_text:
            self.label.setText(display_text)
            self.updateGeometry()
        if self.line_edit.text() != text:
            blocker = QSignalBlocker(self.line_edit)
            self.line_edit.setText(text)
            del blocker
        
    # handler:
    def textChangedHandler(self):
        text = self.line_edit.text()
        display_text = self._displayText(text)
        if self.label.text() != display_text:
            self.label.setText(display_text)
        self.text_changed = True


#
#
# used in MarkdownViewer
# 
class RichTextEdit(QTextEdit):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
    
    #
    # Events 
    #
    def wheelEvent(self, event):
        #https://stackoverflow.com/questions/25813912/enable-text-zoom-via-ctrlwheel-in-qplaintextedit
        super().wheelEvent(event)
    
