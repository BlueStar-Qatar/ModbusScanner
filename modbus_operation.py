"""One cancellable worker per operation. Tk drains its queue on the main thread."""
from queue import Empty, Queue
from threading import Event, Thread

from modbus_client import interrupt_client


class Operation:
    def __init__(self):
        self.thread = None
        self.client = None
        self.events = Queue()
        self.stop = Event()

    def start(self, target, config):
        self.stop.clear()
        self.thread = Thread(target=target, args=(dict(config), self.stop, self._emit), daemon=True)
        self.thread.start()

    def _emit(self, event):
        if event["type"] in ("client_ready", "read_client_ready"):
            self.client = event["client"]
            if self.stop.is_set():
                interrupt_client(self.client)
            return
        if event["type"] in ("done", "read_done"):
            self.client = None
        self.events.put(event)

    def drain(self, handle):
        # Yield to Tk regularly even on a very fast link.
        for _ in range(64):
            try:
                event = self.events.get_nowait()
            except Empty:
                return
            handle(event)

    def cancel(self):
        self.stop.set()
        interrupt_client(self.client)

    def alive(self):
        return self.thread is not None and self.thread.is_alive()
