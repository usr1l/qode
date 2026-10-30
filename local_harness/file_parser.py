"""Owned parser worker. JSON lines preserve records completed before failure."""

import base64
import hashlib
import io
import json
import os
from pathlib import Path
import posixpath
import resource
import sys
import xml.etree.ElementTree as ET
import zipfile

MAX_OUTPUT = 18000
NS_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
NS_S = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
NS_R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
IMAGE_TYPES = {".png", ".jpg", ".jpeg", ".webp"}
UNSUPPORTED = {".doc", ".xls", ".ppt", ".pptx", ".xlsm", ".docm", ".xlsb"}


def fit_json_text(text, budget):
    """Largest prefix fitting a JSON character budget, including escaped controls."""
    low, high = 0, min(len(text), max(0, budget))
    while low < high:
        middle = (low + high + 1) // 2
        if len(json.dumps(text[:middle], ensure_ascii=False)) <= budget:
            low = middle
        else:
            high = middle - 1
    return text[:low]


def emit(kind, **value):
    print(json.dumps({"event": kind, **value}, ensure_ascii=False), flush=True)


def safe_xml(data):
    if b"<!DOCTYPE" in data.upper() or b"<!ENTITY" in data.upper():
        raise ValueError("Document XML entities are unsupported.")
    return ET.fromstring(data)


def safe_archive(data):
    archive = zipfile.ZipFile(io.BytesIO(data))
    members = archive.infolist()
    if (len(members) > 10000 or sum(m.file_size for m in members) > 128 * 1024 * 1024
            or len({m.filename for m in members}) != len(members)
            or any(m.flag_bits & 1 or len(m.filename) > 4096 or m.filename.startswith("/") or ".." in m.filename.split("/")
                   or m.file_size > 32 * 1024 * 1024
                   or m.file_size > max(1, m.compress_size) * 1000 for m in members)):
        archive.close()
        raise ValueError("Encrypted or excessive archive expansion is unsupported.")
    return archive


class Output:
    def __init__(self, cursor):
        self.remaining = MAX_OUTPUT
        self.cursor = cursor

    def record(self, text, locator, position, method="native"):
        offset = self.cursor.get("offset", 0) if self.cursor.get("at") == position else 0
        text = text[offset:]
        # Bound locator overhead as well as text. Parent bounds complete tool envelopes.
        available = self.remaining - len(json.dumps(locator)) - 160
        if available < 2:  # Even an empty string and its record metadata need space.
            return {"at": position, "offset": offset}
        chunk = fit_json_text(text, available)
        if chunk or not text:
            emit("record", text=chunk, locator=locator, method=method,
                 next_cursor={"at": position, "offset": offset + len(chunk)} if len(chunk) < len(text) else {"at": position + 1})
            self.remaining -= len(json.dumps(chunk, ensure_ascii=False)) + len(json.dumps(locator)) + 160
        if len(chunk) < len(text):
            return {"at": position, "offset": offset + len(chunk)}
        return None


def parse(data, suffix, cursor, action="extract", page=1):
    if action == "fingerprint":
        return {"sha256": hashlib.sha256(data).hexdigest(), "continuation": None}
    if data.startswith(b"\xd0\xcf\x11\xe0") or suffix in UNSUPPORTED:
        raise ValueError("Legacy, encrypted, or macro-enabled Office formats are unsupported.")
    out = Output(cursor)
    if action == "render":
        if suffix == ".pdf":
            import pymupdf
            with pymupdf.open(stream=data, filetype="pdf") as doc:
                if doc.is_encrypted or doc.metadata.get("encryption"):
                    raise ValueError("Encrypted PDFs are unsupported.")
                item = doc[page - 1]
                scale = min(2, 2048 / max(item.rect.width, item.rect.height))
                image = item.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False, annots=False).tobytes("png")
        elif suffix in IMAGE_TYPES:
            from PIL import Image
            Image.MAX_IMAGE_PIXELS = 20_000_000
            with Image.open(io.BytesIO(data)) as item:
                if item.width * item.height > 20_000_000:
                    raise ValueError("Image exceeds the 20 megapixel render limit.")
                item.thumbnail((2048, 2048))
                buffer = io.BytesIO()
                item.convert("RGB").save(buffer, format="PNG")
                image = buffer.getvalue()
        else:
            raise ValueError("Only PDF pages and images can be rendered.")
        if len(image) > 8 * 1024 * 1024:
            raise ValueError("Rendered image exceeds 8 MiB.")
        emit("image", data=base64.b64encode(image).decode())
        return {}
    if suffix == ".pdf":
        import pymupdf
        with pymupdf.open(stream=data, filetype="pdf") as doc:
            if doc.is_encrypted or doc.metadata.get("encryption"):
                raise ValueError("Encrypted PDFs are unsupported.")
            start = cursor.get("at", 1)
            if not 1 <= start <= max(1, len(doc)):
                raise ValueError("PDF continuation page is unavailable.")
            scans, visual = [], []
            batch = 1 if action == "extract_page" else 20
            for index in range(start - 1, min(len(doc), start - 1 + batch)):
                item = doc[index]
                text = item.get_text(sort=True).strip()
                if not text:
                    scans.append(index + 1)
                elif item.get_images() or item.get_drawings():
                    visual.append(index + 1)
                continuation = out.record(text, {"page": index + 1}, index + 1)
                if continuation:
                    return {"continuation": continuation, "pages": len(doc), "scans": scans, "visual_pages": visual}
            end = min(len(doc), start - 1 + batch)
            return {"pages": len(doc), "scans": scans, "visual_pages": visual,
                    "continuation": {"at": end + 1} if end < len(doc) and action != "extract_page" else None}
    if suffix in IMAGE_TYPES:
        return {"scans": [1], "pages": 1, "continuation": None}
    if suffix in (".docx", ".xlsx"):
        with safe_archive(data) as archive:
            names = archive.namelist()
            images = sum("/media/" in n and not n.endswith("/") for n in names)
            records = word_records(archive) if suffix == ".docx" else excel_records(archive)
            if action == "preview":
                requested = cursor.get("locator")
                if not isinstance(requested, dict) or not requested:
                    raise ValueError("An Office source locator is required for preview.")
                for index, (text, locator) in enumerate(records):
                    if locator == requested:
                        continuation = out.record(text, locator, index)
                        return {"continuation": {**continuation, **locator} if continuation else None,
                                "embedded_images_unsearched": images}
                raise ValueError("The requested Office source location was not found.")
            start, count = cursor.get("at", 0), 0
            for index, (text, locator) in enumerate(records):
                if index < start:
                    continue
                if suffix == ".xlsx" and count >= 20000:
                    return {"continuation": {"at": index, **locator}, "embedded_images_unsearched": images}
                count += 1
                continuation = out.record(text, locator, index)
                if continuation:
                    return {"continuation": {**continuation, **locator}, "embedded_images_unsearched": images}
            return {"continuation": None, "embedded_images_unsearched": images, "cells_in_batch": count if suffix == ".xlsx" else None}
    if b"\x00" in data[:8192] and not data.startswith((b"\xff\xfe", b"\xfe\xff")):
        raise ValueError("Binary content is unsupported.")
    try:
        text = data.decode("utf-16" if data.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig")
    except UnicodeError as exc:
        raise ValueError("Text must be UTF-8 or BOM-marked UTF-16.") from exc
    for index, line in enumerate(text.splitlines(), 1):
        if index < cursor.get("at", 1):
            continue
        continuation = out.record(line, {"line": index}, index)
        if continuation:
            return {"continuation": continuation}
    return {"continuation": None}


def word_blocks(parent):
    """Unwrap Word content controls without visiting their properties."""
    for child in parent:
        if child.tag in {NS_W + name for name in ("p", "tbl", "tr", "tc")}:
            yield child
        elif child.tag in {NS_W + name for name in ("sdt", "sdtContent", "customXml")}:
            yield from word_blocks(child)


def word_records(archive):
    parts = [n for n in archive.namelist() if n == "word/document.xml"
             or n in ("word/footnotes.xml", "word/endnotes.xml")
             or n.startswith(("word/header", "word/footer")) and n.endswith(".xml")]
    if "word/document.xml" not in parts:
        raise ValueError("Malformed DOCX: missing document.")
    for part in sorted(parts):
        root = safe_xml(archive.read(part))
        body = root.find(NS_W + "body") if part == "word/document.xml" else root
        if body is None:
            raise ValueError("Malformed Word body.")
        paragraph, table = 0, 0
        blocks = word_blocks(body)
        if part in ("word/footnotes.xml", "word/endnotes.xml"):
            blocks = (block for note in body for block in word_blocks(note))
        for block in blocks:
            if block.tag == NS_W + "p":
                paragraph += 1
                yield word_text(block), {"part": part, "paragraph": paragraph}
            elif block.tag == NS_W + "tbl":
                table += 1
                for row, tr in enumerate((b for b in word_blocks(block) if b.tag == NS_W + "tr"), 1):
                    for cell, tc in enumerate((b for b in word_blocks(tr) if b.tag == NS_W + "tc"), 1):
                        # Include nested table paragraphs in their owning outer cell.
                        yield "\n".join(word_text(p) for p in tc.iter(NS_W + "p")), {
                            "part": part, "table": table, "row": row, "cell": cell}


def word_text(paragraph):
    return "".join(n.text or "" if n.tag == NS_W + "t" else "\t" if n.tag == NS_W + "tab" else "\n"
                   for n in paragraph.iter() if n.tag in {NS_W + "t", NS_W + "tab", NS_W + "br", NS_W + "cr"})


def excel_records(archive):
    workbook = safe_xml(archive.read("xl/workbook.xml"))
    relations = safe_xml(archive.read("xl/_rels/workbook.xml.rels"))
    paths = {r.attrib["Id"]: r.attrib.get("Target", "") for r in relations if r.attrib.get("TargetMode") != "External"}
    strings = []
    if "xl/sharedStrings.xml" in archive.namelist():
        strings = ["".join(n.text or "" for n in item.iter(NS_S + "t"))
                   for item in safe_xml(archive.read("xl/sharedStrings.xml"))]
    for sheet in workbook.findall(NS_S + "sheets/" + NS_S + "sheet"):
        if not 1 <= len(sheet.attrib.get("name", "")) <= 128:
            raise ValueError("Invalid Excel sheet name.")
        target = paths.get(sheet.attrib.get(NS_R + "id"), "")
        path = posixpath.normpath(target.lstrip("/") if target.startswith("/") else "xl/" + target)
        if not path.startswith("xl/worksheets/"):
            raise ValueError("Unsupported or external Excel sheet.")
        root = safe_xml(archive.read(path))
        for cell in root.iter(NS_S + "c"):
            locator = {"sheet": sheet.attrib["name"], "cell": cell.attrib.get("r", "?")}
            if len(locator["cell"]) > 16:
                raise ValueError("Invalid Excel cell reference.")
            formula, value = cell.find(NS_S + "f"), cell.find(NS_S + "v")
            text = value.text or "" if value is not None else ""
            if formula is not None:
                text = "=" + (formula.text or "") + " [formula; not evaluated]"
            elif cell.attrib.get("t") == "s":
                index = int(text)
                if not 0 <= index < len(strings):
                    raise ValueError("Invalid shared-string reference.")
                text = strings[index]
            elif cell.attrib.get("t") == "inlineStr":
                text = "".join(n.text or "" for n in cell.iter(NS_S + "t"))
            yield text, locator


def main():
    resource.setrlimit(resource.RLIMIT_AS, (1024 ** 3, 1024 ** 3))
    resource.setrlimit(resource.RLIMIT_CPU, (30, 30))
    resource.setrlimit(resource.RLIMIT_FSIZE, (16 * 1024 * 1024, 16 * 1024 * 1024))
    try:
        request = json.loads(sys.stdin.readline(65536))
        with os.fdopen(request["fd"], "rb") as stream:
            data = stream.read(50 * 1024 * 1024 + 1)
        if len(data) > 50 * 1024 * 1024:
            raise ValueError("Input exceeds 50 MiB.")
        result = parse(data, request["suffix"], request.get("cursor", {}), request.get("action", "extract"), request.get("page", 1))
        emit("done", **result)
    except Exception as exc:
        emit("error", error=str(exc)[:1000])


if __name__ == "__main__":
    main()
