"""Bounded pipe reads for an owned child's line-oriented output."""

import os
import queue
import selectors
import threading


class ProcessOutput:
    """Drain stdout and stderr together without blocking signal handling."""

    MAX_LINE_BYTES = 1024 * 1024

    def __init__(self, child, output):
        self.selector = selectors.DefaultSelector()
        self.output = output
        self.buffers = {}
        for name, stream in (("stdout", child.stdout), ("stderr", child.stderr)):
            os.set_blocking(stream.fileno(), False)
            self.selector.register(stream, selectors.EVENT_READ, name)
            self.buffers[name] = bytearray()

    def poll(self, timeout=.1):
        for key, _ in self.selector.select(timeout):
            chunk = os.read(key.fileobj.fileno(), 65536)
            buffer = self.buffers[key.data]
            buffer.extend(chunk)
            while b"\n" in buffer:
                line, _, rest = buffer.partition(b"\n")
                buffer[:] = rest
                self._emit(key.data, line)
            if len(buffer) > self.MAX_LINE_BYTES:
                raise ValueError("DeepSeek output line exceeds the terminal's 1 MiB limit")
            if not chunk:
                if buffer:
                    self._emit(key.data, buffer)
                    buffer.clear()
                self.selector.unregister(key.fileobj)
                key.fileobj.close()

    def _emit(self, channel, line):
        if len(line) > self.MAX_LINE_BYTES:
            raise ValueError("DeepSeek output line exceeds the terminal's 1 MiB limit")
        self.output(channel, line.decode("utf-8", errors="replace"))

    def finish(self):
        # The process group has exited. Drain only immediately available bytes;
        # a detached descendant must never keep the terminal waiting on a pipe.
        for _ in range(32):
            if not self.selector.get_map() or not self.selector.select(0):
                return
            self.poll(0)
        raise ValueError("DeepSeek output continued after the child exited")

    def close(self):
        for key in list(self.selector.get_map().values()):
            key.fileobj.close()
        self.selector.close()


class BufferedProcessOutput:
    """Keep both child pipes draining while the main thread presents an approval."""

    MAX_PENDING_BYTES = 4 * 1024 * 1024

    def __init__(self, child, output, on_error):
        self.output, self.on_error = output, on_error
        self.pending = queue.Queue()
        self.size = 0
        self.lock = threading.Lock()
        self.stop = threading.Event()
        self.error = None
        self.reader = ProcessOutput(child, self._enqueue)
        self.thread = threading.Thread(target=self._run, name='qode-terminal-output', daemon=True)
        self.thread.start()

    def _enqueue(self, channel, line):
        size = len(line.encode('utf-8')) + 1
        with self.lock:
            if self.size + size > self.MAX_PENDING_BYTES:
                raise ValueError('DeepSeek output exceeded the 4 MiB pending display limit')
            self.size += size
        self.pending.put((channel, line, size))

    def _run(self):
        try:
            while not self.stop.is_set() and self.reader.selector.get_map():
                self.reader.poll(.05)
            self.reader.finish()
        except Exception as exc:
            self.error = exc
            self.on_error(exc)
        finally:
            self.reader.close()

    def poll(self, timeout=.1):
        if self.error is not None:
            raise self.error
        for index in range(64):
            try:
                channel, line, size = self.pending.get(timeout=timeout if index == 0 else 0)
            except queue.Empty:
                return
            with self.lock:
                self.size -= size
            self.output(channel, line)

    def finish(self):
        self.stop.set()
        self.thread.join(2)
        if self.thread.is_alive():
            raise ValueError('DeepSeek output reader did not stop')
        while not self.pending.empty():
            self.poll(0)
        if self.error is not None:
            raise self.error

    def close(self):
        self.stop.set()
        self.thread.join(2)
