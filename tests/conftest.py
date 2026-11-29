"""Keep one QApplication alive for the entire widget test session.

Qt requires a single application owner. Per-class references can otherwise
release the application while deferred widget deletions still remain queued.
"""
import pytest
from PyQt5.QtWidgets import QApplication


@pytest.fixture(scope='session', autouse=True)
def qt_application():
    app = QApplication.instance() or QApplication([])
    yield app
    app.processEvents()


@pytest.fixture(autouse=True)
def drain_deferred_widgets(qt_application):
    """Finish scheduled QObject destruction before the next test owns focus."""
    from PyQt5.QtCore import QCoreApplication, QEvent
    yield
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    qt_application.processEvents()
