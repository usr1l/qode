"""Bounded pipe reads for an owned child's line-oriented output."""

import os
import selectors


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
