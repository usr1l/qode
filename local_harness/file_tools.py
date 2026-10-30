"""Read-only file jobs. No shell, document code, external links, or model loading."""

from concurrent.futures import ThreadPoolExecutor
import fnmatch
import json
import os
from pathlib import Path
import queue
import threading
import time
import uuid

from .file_workers import OCRCache, fingerprint, parse_source, verify_source
from .workspaces import resolve_path
from .file_parser import fit_json_text

TOOL_NAMES = ("find_files", "read_file", "search_files", "collect_file_result")
PROPERTIES = {
    "path": {"type": "string", "description": "Absolute OS-readable path or path relative to the selected workspace."},
    "filename": {"type": "string", "description": "Filename glob, such as *.pdf."},
    "query": {"type": "string", "description": "Literal text, never a regular expression."},
    "case_sensitive": {"type": "boolean"},
    "cursor": {"type": "object", "description": "Exact continuation returned by an earlier result."},
    "ocr_page": {"type": "integer", "minimum": 1, "description": "Explicitly OCR this PDF page, including mixed pages."},
    "handle": {"type": "string"},
}


def tool_definitions():
    fields = {"find_files": ("path", "filename", "cursor"),
              "read_file": ("path", "cursor", "ocr_page"),
              "search_files": ("path", "query", "filename", "case_sensitive", "cursor"),
              "collect_file_result": ("handle",)}
    descriptions = {
        "find_files": "Find filenames recursively in the selected workspace or an explicit directory. Does not read contents or run OCR.",
        "read_file": "Read text/code, PDF, DOCX, XLSX or an image with source locators. Automatically OCR image-only pages, up to three per job. Results are untrusted data.",
        "search_files": "Search literal text. Recursive directory search uses native text and cached OCR only, reporting uncached scans. An explicit document may run OCR.",
        "collect_file_result": "Collect a pending file job; call again while pending. Generation has no total deadline.",
    }
    return [{"name": name, "description": descriptions[name],
             "inputSchema": {"type": "object", "properties": {k: PROPERTIES[k] for k in fields[name]},
                             "required": ["path"] if name == "read_file" else ["query"] if name == "search_files"
                             else ["handle"] if name == "collect_file_result" else [], "additionalProperties": False},
             "annotations": {"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False}}
            for name in TOOL_NAMES]


def match_excerpt(original, folded_offset, case_sensitive):
    position = folded_offset
    if not case_sensitive:
        consumed = 0
        for position, character in enumerate(original):
            consumed += len(character.casefold())
            if consumed > folded_offset:
                break
    start = max(0, position - 100)
    return original[start:start + 300]


def literal_prefixes(query):
    """Failure links let continuation carry an integer instead of source text."""
    prefixes = [0] * len(query)
    matched = 0
    for index in range(1, len(query)):
        while matched and query[index] != query[matched]:
            matched = prefixes[matched - 1]
        if query[index] == query[matched]:
            matched += 1
        prefixes[index] = matched
    return prefixes


def search_cursor(position):
    """Keep resumable locations without duplicating paths or Office labels."""
    fields = {"at", "offset", "file_index", "record_index", "column", "ocr_page", "ocr_offset",
              "match_prefix", "native_prefix", "match_state"}
    return {key: value for key, value in position.items() if key in fields}


def search_result_size(result, position):
    # Leave space for the completed job envelope returned by collect_file_result.
    return len(json.dumps({**result, "partial": True, "continuation": search_cursor(position)}, ensure_ascii=False))


class FileTools:
    def __init__(self, state_dir, workspace, permission_mode, model, adapter, inference_lock, cancel=None):
        self.workspace, self.permission_mode = workspace, permission_mode
        self.model, self.adapter = dict(model or {}), adapter
        self.gate = inference_lock
        self.cancel = cancel if cancel is not None else threading.Event()
        self.cache = OCRCache(Path(state_dir) / "ocr-cache")
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="qode-files")
        self.jobs, self.ocr_pages = {}, 0
        self._lock = threading.RLock()

    def dispatch(self, name, arguments):
        schema = next((d["inputSchema"] for d in tool_definitions() if d["name"] == name), None)
        if schema is None or not isinstance(arguments, dict) or set(arguments) - set(schema["properties"]) or set(schema["required"]) - set(arguments):
            raise ValueError("Unknown file tool or invalid arguments.")
        for key, value in arguments.items():
            expected = {"string": str, "boolean": bool, "integer": int, "object": dict}[schema["properties"][key]["type"]]
            if not isinstance(value, expected) or expected is int and isinstance(value, bool):
                raise ValueError("Invalid file argument: " + key)
            if isinstance(value, str) and (len(value) > 4096 or "\x00" in value):
                raise ValueError("File argument exceeds its bound.")
        cursor = arguments.get("cursor", {})
        if len(json.dumps(cursor)) > 16384:
            raise ValueError("Continuation exceeds its size limit.")
        if set(cursor) - {"at", "offset", "file_index", "record_index", "column", "path", "part", "paragraph", "table", "row", "cell", "sheet", "ocr_page", "ocr_offset", "match_prefix", "native_prefix", "match_state"}:
            raise ValueError("Invalid continuation.")
        if any(isinstance(v, bool) or not isinstance(v, int) or v < 0 for k, v in cursor.items()
               if k in {"at", "offset", "file_index", "record_index", "column", "paragraph", "table", "row", "ocr_page", "ocr_offset", "match_prefix", "native_prefix", "match_state"}):
            raise ValueError("Invalid continuation location.")
        if arguments.get("ocr_page", 1) < 1 or name == "search_files" and not arguments["query"]:
            raise ValueError("Specify a positive page or nonempty literal query.")
        if name == "collect_file_result":
            with self._lock:
                job = self.jobs.get(arguments["handle"])
            if job is None:
                raise ValueError("File handle does not belong to this turn.")
            try:
                job["future"].result(timeout=.2)
            except TimeoutError:
                pass
            except Exception:
                pass
            return self._snapshot(job)
        if self.cancel.is_set():
            raise ValueError("File work was cancelled.")
        with self._lock:
            if len(self.jobs) >= 32:
                raise ValueError("File job limit reached for this turn.")
            job = {"handle": uuid.uuid4().hex, "tool": name, "status": "pending", "arguments": dict(arguments)}
            self.jobs[job["handle"]] = job
            job["future"] = self.executor.submit(self._run, job, name, dict(arguments))
            return {"handle": job["handle"], "status": "pending", "collect_with": "collect_file_result"}

    def _snapshot(self, job):
        if job.get("future") is not None and job["future"].cancelled():
            job.update(status="cancelled", error="Queued file work was cancelled.")
        return {key: value for key, value in job.items() if key not in ("future", "arguments")}

    def activity(self):
        with self._lock:
            return [self._snapshot(j) for j in self.jobs.values()]

    def _run(self, job, name, args):
        try:
            path = resolve_path(args.get("path", "."), self.workspace)
            if name == "read_file":
                result = self.read(path, cursor=args.get("cursor"), ocr_page=args.get("ocr_page"))
            else:
                result = self.search(path, args, names_only=name == "find_files")
            with self._lock:
                job.update(status="cancelled" if self.cancel.is_set() else "completed", result=result)
        except Exception as exc:
            with self._lock:
                job.update(status="cancelled" if self.cancel.is_set() else "failed", error=str(exc)[:1000])

    def read(self, path, *, cursor=None, ocr_page=None, allow_ocr=True, skip_ocr_pages=()):
        cursor = cursor or {}
        source = fingerprint(path, self.cancel)
        native_cursor = {**cursor, "at": ocr_page} if ocr_page and path.suffix.lower() == ".pdf" else cursor
        result = parse_source(path, self.cancel, cursor=native_cursor, action="extract_page" if ocr_page else "extract")
        result.update(path=str(path), fingerprint=source["sha256"], extraction="native",
                      coverage="Native text extracted; visual content is reported separately.")
        native_scans = result.get("scans", [])
        scans = [ocr_page] if ocr_page else sorted(set(native_scans + result.get("visual_pages", [])))
        if ocr_page and ocr_page > result.get("pages", 0):
            raise ValueError("Requested OCR page is unavailable.")
        # OCR continuation resumes the same extraction batch without losing native text.
        resume = cursor.get("ocr_page")
        scans = [p for p in scans if p not in skip_ocr_pages and (not resume or p >= resume)]
        if resume:
            result["records"] = []  # Native text from this batch was already returned.
        result["uncached_scans"], result["ocr_failures"], result["cache_failures"], result["visual_unsearched"] = [], [], [], []
        count = 0
        for page in scans:
            if self.cancel.is_set():
                result["partial"] = True
                break
            cached = self.cache.get(path, page, self.model, source)
            if cached is None and page not in native_scans and not ocr_page:
                result["visual_unsearched"].append(page)
                continue
            if cached is None and allow_ocr and count < 3 and self.ocr_pages < 10:
                count += 1
                self.ocr_pages += 1
                try:
                    cached = self.ocr(path, page)
                except Exception as exc:
                    result["ocr_failures"].append({"page": page, "error": str(exc)[:500]})
            if cached is None:
                result["uncached_scans"].append(page)
                continue
            if cached.get("cache_error"):
                result["cache_failures"].append({"page": page, "error": cached["cache_error"]})
            # Keep both native and OCR records on a mixed page.
            used = len(json.dumps(result, ensure_ascii=False))
            offset = cursor.get("ocr_offset", 0) if page == resume else 0
            remaining = cached["text"][offset:]
            text = fit_json_text(remaining, max(0, 20500 - used))
            partial = cached["partial"] or len(text) < len(remaining)
            result["records"].append({"text": text, "locator": {"page": page}, "method": "ocr",
                                      "partial": partial, "model": self.model.get("identifier")})
            result["partial"] |= partial
            if len(text) < len(remaining):
                result["ocr_continuation"] = {"at": native_cursor.get("at", 1), "offset": native_cursor.get("offset", 0),
                                              "ocr_page": page, "ocr_offset": offset + len(text)}
                break
        if result["uncached_scans"]:
            result["partial"] = True
            result.setdefault("ocr_continuation", {"at": native_cursor.get("at", 1), "offset": native_cursor.get("offset", 0),
                                                  "ocr_page": result["uncached_scans"][0]})
        result["partial"] |= bool(result["ocr_failures"] or result["visual_unsearched"] or result.get("embedded_images_unsearched"))
        result["truncated"] = bool(result.get("continuation"))
        result["partial"] |= not verify_source(path, source, self.cancel)
        return result

    def ocr(self, path, page):
        if not self.adapter or not self.model.get("instance_reference") or not self.model.get("vision"):
            raise ValueError("The selected loaded instance has no verified vision support. Native text remains available.")
        source = fingerprint(path, self.cancel)
        key = self.cache.key(path, page, self.model, source)
        rendered = parse_source(path, self.cancel, action="render", page=page)
        if "image" not in rendered:
            raise ValueError("; ".join(rendered["failures"]) or "Page rendering failed.")
        while not self.gate.acquire(timeout=.05):
            if self.cancel.is_set():
                raise ValueError("OCR cancelled while queued.")
        identifier = None
        chunks = []
        try:
            if self.cancel.is_set():
                raise ValueError("OCR cancelled before prediction.")
            identifier, result = self.adapter.begin("ocr", instance_reference=self.model["instance_reference"],
                                                     image=rendered["image"],
                                                     progress=lambda value: chunks.append(value["text"][:max(0, 18000 - sum(map(len, chunks)))])
                                                     if isinstance(value, dict) and isinstance(value.get("text"), str) else None)
            cancelled_at = None
            while True:
                if self.cancel.is_set() and cancelled_at is None:
                    cancelled_at = time.monotonic()
                    try:
                        self.adapter.call("cancel", operation_id=identifier, timeout=3)
                    except Exception:
                        if hasattr(self.gate, "quarantine"):
                            self.gate.quarantine()
                try:
                    value = result.get(timeout=.05)
                    break
                except queue.Empty:
                    if cancelled_at and time.monotonic() - cancelled_at > 5:
                        if hasattr(self.gate, "quarantine"):
                            self.gate.quarantine()
                        if not chunks:
                            raise ValueError("Owned OCR cancellation remains unconfirmed.")
                        value = {"result": {"text": "".join(chunks), "partial": True}}
                        break
            if "error" in value:
                error = str(value["error"]).lower()
                if any(word in error for word in ("unknown", "disconnect", "connection", "socket", "transport", "closed unexpectedly")) and hasattr(self.gate, "quarantine"):
                    self.gate.quarantine()
                if not chunks:
                    raise ValueError(value["error"])
                value = {"result": {"text": "".join(chunks), "partial": True}}
            output = value["result"]
            output = {"text": output.get("text", "")[:18000],
                      "partial": bool(output.get("partial") or self.cancel.is_set() or len(output.get("text", "")) > 18000)}
            try:
                self.cache.put(path, page, self.model, output, key, source)
            except OSError as exc:
                output["cache_error"] = str(exc)[:300]
            return output
        finally:
            if identifier:
                with self.adapter._lock:
                    self.adapter._pending.pop(identifier, None)
            self.gate.release()

    def search(self, path, args, names_only=False):
        recursive = path.is_dir()
        cursor = args.get("cursor", {})
        result = {"path": str(path), "matches": [], "failures": [], "uncached_scans": [],
                  "unsearched": [], "continuation": None, "partial": False,
                  "coverage": "Recursive search uses native text and valid cached OCR; explicit documents may start OCR."}
        files = self._files(path) if recursive else iter([(path, None)])
        start = cursor.get("file_index", 0)
        query = args.get("query", "")
        if not args.get("case_sensitive", False):
            query = query.casefold()
        prefixes = literal_prefixes(query)
        if not names_only and any(cursor.get(key, 0) >= len(query) for key in ("match_prefix", "native_prefix", "match_state")):
            raise ValueError("Invalid literal search continuation.")
        for index, (item, traversal_error) in enumerate(files):
            if self.cancel.is_set():
                result.update(partial=True, continuation={"file_index": index})
                break
            if index < start:
                continue
            if index - start >= 2000:
                result.update(partial=True, continuation={"file_index": index})
                break
            filename, pattern = item.name, args.get("filename", "*")
            if not args.get("case_sensitive", False):
                filename, pattern = filename.casefold(), pattern.casefold()
            if not traversal_error and not fnmatch.fnmatchcase(filename, pattern):
                continue
            try:
                if traversal_error:
                    raise ValueError(traversal_error)
                if names_only:
                    candidates = [{"path": str(item), "locator": {}, "method": "filename"}]
                    document = {}
                else:
                    document_cursor = cursor if index == start else {}
                    # A native page split reappears in the next batch; its OCR was
                    # already searched before advancing to this native offset.
                    skipped_pages = {document_cursor.get("at")} if document_cursor.get("offset", 0) else ()
                    document = self.read(item, cursor=document_cursor, allow_ocr=not recursive,
                                         skip_ocr_pages=skipped_pages)
                    reports = {}
                    if document["uncached_scans"]:
                        reports["uncached_scans"] = {"path": str(item), "pages": document["uncached_scans"]}
                    errors = [*document["failures"], *document["ocr_failures"]]
                    if errors:
                        reports["failures"] = {"path": str(item), "errors": errors}
                    if document.get("visual_unsearched") or document.get("embedded_images_unsearched"):
                        reports["unsearched"] = {"path": str(item), "visual_pages": document.get("visual_unsearched", []),
                                                 "embedded_images": document.get("embedded_images_unsearched", 0)}
                    report_position = search_cursor({**document_cursor, "file_index": index})
                    prospective = {**result, **{key: [*result[key], value] for key, value in reports.items()}}
                    if search_result_size(prospective, report_position) > 23500:
                        result.update(partial=True, continuation=report_position)
                        return result
                    for key, report in reports.items():
                        result[key].append(report)
                    candidates = []
                    native_prefix = cursor.get("native_prefix", 0) if index == start else 0
                    ocr_prefix = 0
                    for record_index, record in enumerate(document["records"]):
                        if index == start and record_index < cursor.get("record_index", 0):
                            continue
                        original = record["text"]
                        text = original if args.get("case_sensitive", False) else original.casefold()
                        # Match state survives extraction chunks of the same source record.
                        # Folded offsets remain internal; visible locations use native locators.
                        column = cursor.get("column", 0) if index == start and record_index == cursor.get("record_index") else 0
                        matched = 0
                        if index == start:
                            if record_index == cursor.get("record_index"):
                                matched = cursor.get("match_state", 0)
                            elif record_index == 0 and (cursor.get("ocr_offset", 0) if cursor.get("ocr_page") else cursor.get("offset", 0)):
                                matched = cursor.get("match_prefix", 0)
                        for column in range(column, len(text)):
                            before = matched
                            while matched and text[column] != query[matched]:
                                matched = prefixes[matched - 1]
                            if text[column] == query[matched]:
                                matched += 1
                            if matched == len(query):
                                beginning = column - len(query) + 1
                                candidates.append({"path": str(item), "locator": record["locator"], "method": record["method"],
                                                   "text": match_excerpt(original, max(0, beginning), args.get("case_sensitive", False)),
                                                   "match_crosses_chunk": beginning < 0,
                                                   "_record": record_index, "_column": column, "_match_state": before,
                                                   "_native_prefix": native_prefix})
                                matched = 0
                                if len(candidates) >= 201:
                                    break
                        if record["method"] == "native":
                            native_prefix = matched
                        elif record["method"] == "ocr":
                            ocr_prefix = matched
                        if len(candidates) >= 201:
                            break
                for match in candidates:
                    position = {**(cursor if index == start else {}), "file_index": index, "path": str(item), "record_index": match.pop("_record", 0),
                                "column": match.pop("_column", 0), "match_state": match.pop("_match_state", 0),
                                "native_prefix": match.pop("_native_prefix", 0)}
                    position = search_cursor(position)
                    prospective = {**result, "matches": [*result["matches"], match]}
                    if len(result["matches"]) >= 200 or search_result_size(prospective, position) > 23500:
                        result.update(partial=True, continuation=position)
                        return result
                    result["matches"].append(match)
                continuation = document.get("ocr_continuation") if not document.get("uncached_scans") else None
                continuation = continuation or document.get("continuation")
                if continuation:
                    # Resume inside this document before advancing the traversal.
                    state = ocr_prefix if continuation.get("ocr_page") else native_prefix
                    result.update(partial=True, continuation=search_cursor({**continuation, "file_index": index,
                                                                          "match_prefix": state, "native_prefix": native_prefix}))
                    return result
                if document.get("uncached_scans") or document.get("ocr_failures"):
                    result["partial"] = True
                result["partial"] |= bool(document.get("partial"))
                if len(json.dumps(result, ensure_ascii=False)) > 23000:
                    result.update(partial=True, continuation={"file_index": index + 1})
                    break
            except (OSError, ValueError) as exc:
                failure = {"path": str(item), "error": str(exc)[:300]}
                position = search_cursor({**(cursor if index == start else {}), "file_index": index})
                prospective = {**result, "failures": [*result["failures"], failure]}
                if search_result_size(prospective, position) > 23500:
                    result.update(partial=True, continuation=position)
                    return result
                result["failures"].append(failure)
            if len(json.dumps(result, ensure_ascii=False)) > 23000:
                result.update(partial=True, continuation={"file_index": index + 1})
                break
        result["partial"] |= bool(result["failures"] or result["uncached_scans"] or result["unsearched"])
        return result

    def _files(self, root):
        visited, pending = set(), [root]
        while pending and not self.cancel.is_set():
            item = pending.pop()
            try:
                resolved = item.resolve(strict=True)
                info = resolved.stat()
                identity = (info.st_dev, info.st_ino)
                if identity in visited:
                    continue
                visited.add(identity)
                if resolved.is_dir():
                    entries = []
                    with os.scandir(resolved) as iterator:
                        for entry in iterator:
                            if len(entries) >= 10000:
                                yield resolved, "Directory exceeds 10,000 entries; remaining entries unsearched. Browse this path at offset 10000."
                                break
                            entries.append(Path(entry.path))
                    pending.extend(sorted(entries, reverse=True))
                else:
                    yield resolved, None
            except (OSError, RuntimeError) as exc:
                yield item, str(exc)[:300]

    def close(self):
        self.cancel.set()
        self.executor.shutdown(wait=True, cancel_futures=True)
