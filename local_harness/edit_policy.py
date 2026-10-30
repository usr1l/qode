"""Validate text patch targets before handing effects to native Codex."""

import os

from .workspaces import open_source, resolve_path

MAX_PATCH_CHARS = 16000
MAX_EDIT_FILES = 16
MAX_EDIT_SOURCE_BYTES = 128 * 1024
MAX_EDIT_DIFF_CHARS = 300000
DOCUMENT_SUFFIXES = {".pdf", ".doc", ".docx", ".docm", ".xls", ".xlsx", ".xlsm", ".xlsb",
                     ".ppt", ".pptx", ".pptm", ".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".ico"}


def _text_source(path):
    descriptor, identity = open_source(path)
    with os.fdopen(descriptor, "rb") as stream:
        if os.fstat(stream.fileno()).st_nlink != 1:
            raise ValueError("Editing hard-linked files is unsupported.")
        if identity[2] > MAX_EDIT_SOURCE_BYTES:
            raise ValueError("Text editing allows at most 128 KiB of original file content per patch.")
        data = stream.read(MAX_EDIT_SOURCE_BYTES + 1)
        info = os.fstat(stream.fileno())
        current = (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)
        if identity != current or len(data) != identity[2]:
            raise ValueError("An edit source changed during validation. Read it again.")
    try:
        text = data.decode("utf-8")
    except UnicodeError as exc:
        raise ValueError("Native text editing requires UTF-8 files.") from exc
    if any(ord(char) < 32 and char not in "\t\r\n" for char in text):
        raise ValueError("Binary or control-character file content cannot be patched.")
    return len(data)


def validate_patch(patch, workspace, *, protected_root=None, application_root=None):
    """Normalize headers and enforce format/size limits, never write or approve.

    Codex parses and applies the patch and enforces the frozen permission preset.
    These checks occur before any complete tool input reaches its native parser.
    """
    if not workspace:
        raise ValueError("Choose a workspace before editing files.")
    if not isinstance(patch, str) or not patch or len(patch) > MAX_PATCH_CHARS:
        raise ValueError("A text patch must contain at most 16,000 characters.")
    if any(ord(char) < 32 and char not in "\t\r\n" for char in patch):
        raise ValueError("Binary or control-character patch input is unsupported.")
    lines = patch.replace("\r\n", "\n").split("\n")
    if lines[-1] == "":
        lines.pop()
    if len(lines) < 3 or lines[0] != "*** Begin Patch" or lines[-1] != "*** End Patch":
        raise ValueError("Use the native Begin Patch / End Patch text format.")
    workspace = resolve_path(str(workspace))
    if not workspace.is_dir():
        raise ValueError("The selected workspace is unavailable.")
    protected = resolve_path(str(protected_root), strict=False) if protected_root is not None else None
    application = resolve_path(str(application_root), strict=False) if application_root is not None else None
    output, visited = [lines[0]], set()
    actions, original_bytes, active = 0, 0, None
    moved, body_started = False, False
    for line in lines[1:-1]:
        if line != line.lstrip() and line.lstrip().startswith("***"):
            raise ValueError("Native patch markers must start at the beginning of a line.")
        operation = next((name for name in ("Add File", "Update File", "Delete File", "Move to")
                          if line.startswith("*** " + name + ": ")), None)
        if operation:
            if operation == "Move to":
                if active != "Update File" or moved or body_started:
                    raise ValueError("Move to must immediately follow an Update File header.")
                moved = True
            else:
                actions += 1
                if actions > MAX_EDIT_FILES:
                    raise ValueError("A text patch may change at most 16 files.")
                active, moved, body_started = operation, False, False
            raw_path = line[len("*** " + operation + ": "):]
            path = resolve_path(raw_path, str(workspace), strict=False)
            if protected is not None and path.is_relative_to(protected):
                raise ValueError("Application-owned runtime state cannot be changed through file tools.")
            if application is not None and path.is_relative_to(application):
                raise ValueError("The running application's files cannot be changed through file tools.")
            if len(str(path)) > 4096 or any(char in str(path) for char in "\r\n"):
                raise ValueError("The edit path cannot be represented in a bounded text patch.")
            if path.suffix.lower() in DOCUMENT_SUFFIXES:
                raise ValueError("Editing supports text and code; Office documents, PDFs and images are unsupported.")
            if path in visited:
                raise ValueError("A patch cannot address the same resolved file more than once.")
            visited.add(path)
            if operation in ("Add File", "Move to"):
                if path.exists() or path.is_symlink():
                    raise ValueError("Create and move destinations must not already exist.")
            else:
                original_bytes += _text_source(path)
                if original_bytes > MAX_EDIT_SOURCE_BYTES:
                    raise ValueError("Text editing allows at most 128 KiB of original file content per patch.")
            output.append("*** " + operation + ": " + str(path))
        else:
            if active is None or active == "Delete File":
                raise ValueError("Patch content must follow an Add File or Update File header.")
            if active == "Add File" and not line.startswith("+"):
                raise ValueError("Every Add File content line must begin with +.")
            if line.startswith("***") and line != "*** End of File":
                raise ValueError("Unsupported native patch marker.")
            body_started = True
            output.append(line)
    if not actions:
        raise ValueError("The patch contains no file changes.")
    output.append(lines[-1])
    normalized = "\n".join(output) + "\n"
    if len(normalized) > MAX_PATCH_CHARS:
        raise ValueError("The patch including resolved paths exceeds 16,000 characters.")
    return normalized
