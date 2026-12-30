"""Keep provider SDK clients private to the threads that use them."""
import logging
from threading import Lock, local

log = logging.getLogger(__name__)


class WorkerClient:
    def __init__(self, factory):
        self._factory = factory
        self._local = local()
        self._lock = Lock()
        self._clients = []

    def __getattr__(self, name):
        client = getattr(self._local, "client", None)
        if client is None:
            client = self._factory()
            self._local.client = client
            with self._lock:
                self._clients.append(client)
        return getattr(client, name)

    def close(self):
        """Called only after the executor has joined all workers."""
        with self._lock:
            clients, self._clients = self._clients, []
        for client in clients:
            try:
                client.close()
            except Exception as exc:
                # Closing a connection must not rewrite a completed batch as failed.
                log.warning("Provider client cleanup failed (%s)", type(exc).__name__)
