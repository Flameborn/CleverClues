"""Speech output through Prism, on a thread of its own.

Prism picks the running screen reader first (VoiceOver on macOS; NVDA, JAWS and
others on Windows) and falls back to a speech engine (AVSpeech / SAPI / OneCore)
when no screen reader is running. Screen readers are monitored, so starting or
quitting VoiceOver while the game is open switches the output automatically.

Everything Prism does happens on one worker thread. On macOS the VoiceOver
backend talks to VoiceOver with synchronous Apple Events, and creating a backend
can take a second or more; done on the main thread that kept the window from
appearing and made VoiceOver report the game as not responding. ``say`` only
queues the text, so the window stays responsive whatever the backend does.
"""

from __future__ import annotations

import logging
import queue
import sys
import threading

log = logging.getLogger(__name__)

try:
    import prism
except Exception:  # pragma: no cover - missing native library
    prism = None
    log.exception("Prism could not be loaded; speech is disabled")

# Speech modes, stored in settings.
ALWAYS = "always"
SCREEN_READER = "screen_reader"
OFF = "off"
MODES = (ALWAYS, SCREEN_READER, OFF)
MODE_NAMES = {
    ALWAYS: "Always",
    SCREEN_READER: "Screen reader only",
    OFF: "Off",
}

_SAY, _STOP, _SELECT, _QUIT = "say", "stop", "select", "quit"


class Speech:
    def __init__(self, mode: str = ALWAYS) -> None:
        self.mode = mode
        self._lock = threading.Lock()
        self._queue: queue.Queue = queue.Queue()
        self._ready = threading.Event()
        self._backend = None
        self._is_screen_reader = False
        self._name = "starting"
        self._ctx = None
        self._thread = threading.Thread(target=self._run, name="speech", daemon=True)
        self._thread.start()

    # -- worker thread -------------------------------------------------------

    def _run(self) -> None:
        self._start()
        self._ready.set()
        while True:
            item = self._queue.get()
            op = item[0]
            if op == _QUIT:
                self._shutdown()
                return
            try:
                if op == _SAY:
                    self._output(item[1], item[2])
                elif op == _STOP:
                    if self._backend is not None:
                        self._backend.stop()
                elif op == _SELECT:
                    self._select()
            except Exception:
                log.exception("speech %s failed", op)

    def _start(self) -> None:
        if prism is None:
            self._set(None, False)
            return
        try:
            self._ctx = prism.Context(
                on_availability=self._on_availability,
                poll_interval_ms=1000,
                debounce_samples=2,
                backoff_max_ms=4000,
            )
        except Exception:
            log.exception("Prism context with monitoring failed; retrying without")
            try:
                self._ctx = prism.Context()
            except Exception:
                log.exception("Prism is unavailable")
                self._set(None, False)
                return
        self._select()

    def _create(self):
        ctx = self._ctx
        if sys.platform == "darwin":
            # Prefer VoiceOver whenever it is running, otherwise AVSpeech.
            for bid in (prism.BackendId.VOICE_OVER, prism.BackendId.AV_SPEECH):
                try:
                    return ctx.create(bid)
                except Exception:
                    continue
        try:
            return ctx.create_best()
        except Exception:
            return None

    def _select(self) -> None:
        if self._ctx is None:
            return
        backend = self._create()
        sr = False
        if backend is not None:
            try:
                sr = backend.features.is_screen_reader
            except Exception:
                sr = False
        self._set(backend, sr)
        log.info("speech backend: %s", self._name)

    def _set(self, backend, sr: bool) -> None:
        with self._lock:
            self._backend = backend
            self._is_screen_reader = sr
            self._name = backend.name if backend is not None else "none"

    def _output(self, text: str, interrupt: bool) -> None:
        backend, sr = self._backend, self._is_screen_reader
        if backend is None or self.mode == OFF or (self.mode == SCREEN_READER and not sr):
            return
        backend.output(text, interrupt)

    def _shutdown(self) -> None:
        if self._backend is not None:
            try:
                self._backend.stop()
            except Exception:
                pass

    def _on_availability(self, backend_id, name: str, available: bool) -> None:
        # Called on Prism's notification thread: hand the work to the worker.
        log.info("availability changed: %s available=%s", name, available)
        self._queue.put((_SELECT,))

    # -- public API --------------------------------------------------------

    def wait_ready(self, timeout: float | None = None) -> bool:
        return self._ready.wait(timeout)

    @property
    def backend_name(self) -> str:
        with self._lock:
            return self._name

    @property
    def screen_reader_active(self) -> bool:
        with self._lock:
            return self._is_screen_reader

    def say(self, text: str, interrupt: bool = True) -> None:
        text = " ".join(text.split())
        if not text or self.mode == OFF:
            return
        if interrupt:
            self._drop_pending()
        self._queue.put((_SAY, text, interrupt))

    def _drop_pending(self) -> None:
        """Forget queued speech that an interrupting message would cut off anyway."""
        keep = []
        try:
            while True:
                item = self._queue.get_nowait()
                if item[0] != _SAY:
                    keep.append(item)
        except queue.Empty:
            pass
        for item in keep:
            self._queue.put(item)

    def stop(self) -> None:
        self._drop_pending()
        self._queue.put((_STOP,))

    def close(self, timeout: float = 1.0) -> None:
        self._drop_pending()
        self._queue.put((_QUIT,))
        self._thread.join(timeout)
