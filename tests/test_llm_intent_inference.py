from __future__ import annotations

import threading
import time

from PyQt6.QtCore import QCoreApplication, QObject, pyqtSlot

from main import FileReadySignaler


class Receiver(QObject):
    def __init__(self):
        super().__init__()
        self.result = None

    @pyqtSlot(object, str)
    def receive(self, toast, folder):
        self.result = (toast, folder)


def test_llm_worker_result_is_queued_to_qt_main_thread():
    app = QCoreApplication.instance() or QCoreApplication([])
    signaler = FileReadySignaler()
    receiver = Receiver()
    signaler.llm_recommendation_ready.connect(receiver.receive)
    marker = object()

    thread = threading.Thread(
        target=lambda: signaler.llm_recommendation_ready.emit(marker, "论文"),
        daemon=True,
    )
    thread.start()
    thread.join(timeout=2)

    deadline = time.monotonic() + 2
    while receiver.result is None and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.01)

    assert receiver.result == (marker, "论文")
