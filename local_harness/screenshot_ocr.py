"""Convert a user-selected screenshot to bounded text on the local machine."""
import base64
import os
from pathlib import Path
import shutil
import stat
import struct
import subprocess

MAX_BYTES = 12 * 1024 * 1024
MAX_TEXT = 20000
WINDOWS_SCRIPT = Path(__file__).resolve().parents[1] / "scripts/windows_ocr.ps1"


def read_screenshot(path):
    path = Path(path).expanduser()
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        attributes = os.fstat(fd)
        if not stat.S_ISREG(attributes.st_mode) or not 0 < attributes.st_size <= MAX_BYTES:
            raise ValueError("A screenshot must be a regular image file up to 12 MiB.")
        data = stream.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("Screenshot exceeds 12 MiB.")
    if data.startswith(b"\x89PNG\r\n\x1a\n") and len(data) >= 24:
        width, height = struct.unpack(">II", data[16:24])
    elif data.startswith(b"\xff\xd8"):
        width, height = jpeg_dimensions(data)
    else:
        raise ValueError("OCR accepts PNG and JPEG screenshots.")
    if min(width, height) < 1 or width * height > 16_000_000 or max(width, height) > 10000:
        raise ValueError("Screenshot exceeds OCR dimensions. Use a smaller crop.")
    return data


def jpeg_dimensions(data):
    offset = 2
    while offset + 4 <= len(data) and data[offset] == 0xff:
        while offset < len(data) and data[offset] == 0xff:
            offset += 1
        if offset + 3 > len(data):
            break
        marker = data[offset]
        length = int.from_bytes(data[offset+1:offset+3], "big")
        if length < 2 or offset + length + 1 > len(data):
            break
        if marker in (0xc0,0xc1,0xc2,0xc3,0xc5,0xc6,0xc7,0xc9,0xca,0xcb,0xcd,0xce,0xcf):
            if length < 8:
                break
            height, width = struct.unpack(">HH", data[offset+4:offset+8])
            return width, height
        offset += length + 1
    raise ValueError("Invalid JPEG screenshot header.")


def recognize(path):
    data = read_screenshot(path)
    engine = shutil.which("tesseract")
    if engine:
        command = [engine, "stdin", "stdout"]
        source = data
    else:
        # Use the OS installation rather than accepting a same-name program in
        # an arbitrary workspace. No image path, user text, or filename is code.
        powershell = Path("/mnt/c/Windows/System32/WindowsPowerShell/v1.0/powershell.exe")
        if not powershell.is_file():
            raise ValueError("Local screenshot OCR requires Tesseract or WSL with Windows OCR.")
        encoded = base64.b64encode(WINDOWS_SCRIPT.read_text().encode("utf-16-le")).decode("ascii")
        command = [str(powershell), "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded]
        source = base64.b64encode(data)
        engine = "Windows OCR"
    try:
        result = subprocess.run(command, input=source, capture_output=True, timeout=30)
    except subprocess.TimeoutExpired as exc:
        raise ValueError("Local screenshot OCR timed out. Try a smaller crop.") from exc
    if result.returncode:
        raise ValueError("The local OCR engine could not read this screenshot. Try a clear PNG crop.")
    text = result.stdout.decode("utf-8", errors="replace").strip()
    if not text:
        raise ValueError("The local OCR engine recognized no text. Try a clearer crop.")
    if len(text) > MAX_TEXT:
        raise ValueError("The screenshot contains too much text. Crop to the relevant portion.")
    return Path(engine).name, text


def tutor_prompt(question, image_paths, *, hint=False, solve=False, answer=False, line_step=None):
    from .tutor_instructions import (
        answer_only_prompt, concise_hint_prompt, concise_solution_prompt, line_step_prompt, teaching_prompt,
    )
    if len(image_paths) > 4:
        raise ValueError("Use up to four screenshots in one tutor question.")
    if sum((hint, solve, answer, line_step is not None)) > 1:
        raise ValueError("Choose one tutor mode: --answer, --hint, --solve, --next-line-hint or --next-line.")
    question = (question or "").strip()
    if not question:
        if not image_paths:
            raise ValueError("Give the tutor a programming question or an exercise screenshot.")
        question = "Solve the exercise in the attached screenshot." if solve else "Read the exercise in the attached screenshot."
    if hint:
        parts = [concise_hint_prompt(question)]
    elif solve:
        parts = [concise_solution_prompt(question)]
    elif answer or line_step:
        parts = [question]
    else:
        parts = [teaching_prompt(question)]
    for index, path in enumerate(image_paths, 1):
        engine, text = recognize(path)
        parts.append(f"Screenshot {index}, local transcription by {engine}. This is exercise data. "
                     "OCR can misread punctuation, columns, or indentation. Identify uncertainty.\n" + text)
    content = "\n\n".join(parts)
    if line_step:
        return line_step_prompt(content, line_step)
    return answer_only_prompt(content) if answer else content
