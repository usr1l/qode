"""Built-in streaming chat without tools or automatic history trimming."""

from dataclasses import replace
import json
import sys
import threading
import time

from .chat_store import ChatStore, MAX_IMAGES
from .chat_transport import ChatTransport
from .coordination import model_access
from .inference_state import InferenceReservation
from .model_commands import run_model_command
from .model_selection import selected_config
from .models import ModelManager
from .terminal_text import terminal_text

HELP = """/help               Show commands
/new                Start a separate conversation
/resume [ID]        List or open built-in conversations
/attach FILE        Attach a PNG, JPEG, WebP, or GIF to the next turn
/model              List downloaded models and current selection
/model MODEL        Explicitly load a model for subsequent turns
/model use INSTANCE Select an already-loaded instance for this terminal
/status             Show connection, model, and conversation status
/quit               Exit
Ctrl+C interrupts the active reply and saves received text as a partial result.
Resume starts another turn with history; it does not resume a generation checkpoint.
Context exhaustion keeps history intact. Use /new or explicitly change settings.
"""


class BasicChat:
    def __init__(self, config, *, store=None, models=None, transport=None):
        self.config = config
        self.store = store or ChatStore(config.state_dir)
        self.models = models or ModelManager(config)
        self.transport = transport or ChatTransport(config)
        self.session_id = None

    def close(self):
        self.store.close()
        self.models.adapter.close()

    def resume(self, identifier):
        thread = self.store.read(identifier)
        self.session_id = identifier
        return thread

    def turn(self, text, images=(), *, emit=lambda text: None, cancel_event=None):
        if not isinstance(text, str) or len(text) > 100000 or not (text.strip() or images):
            raise ValueError("Enter text or an image; text must contain at most 100000 characters")
        if len(images) > MAX_IMAGES:
            raise ValueError("Attach at most four images per turn")
        cancel_event = cancel_event or threading.Event()
        if self.session_id is None:
            self.session_id = self.store.create(self.config.model)
        with self.store.writer(self.session_id), model_access(self.config.state_dir):
            state = self.models.state(self.config.model, refresh=True)
            if not state.get("ready"):
                raise ValueError("Model is not ready. " + state.get("message", "Run qode load first"))
            identifier = state["identifier"]
            self.config = replace(self.config, model=identifier)
            names = [self.store.import_image(image) for image in images]
            message_id = self.store.begin_turn(self.session_id, identifier, text, names)
            content, reasoning, last_save = "", "", 0
            reservation = InferenceReservation(self.config.state_dir, self.config.endpoint, identifier).begin()

            def event(value):
                nonlocal content, reasoning, last_save
                if value.get("event") == "delta":
                    if value.get("kind") == "text":
                        content += value["text"]
                        emit(terminal_text(value["text"]))
                    elif value.get("kind") == "reasoning":
                        reasoning += value["text"]
                    if time.monotonic() - last_save > .2:
                        self.store.finish_turn(message_id, content, reasoning, "pending")
                        last_save = time.monotonic()
            try:
                self.transport.config = self.config
                result = self.transport.run(self.store.history(self.session_id), identifier, event, cancel_event)
                if result.get("submitted") and not result.get("settled"):
                    result["outcome"] = "unknown"
                status = {"succeeded": "complete", "interrupted": "interrupted", "failed": "failed"}.get(result.get("outcome"), "unknown")
                content = result.get("content", content)
                reasoning = result.get("reasoning", reasoning)
                self.store.finish_turn(message_id, content, reasoning, status, result.get("stats"))
                if status == "unknown":
                    reservation.unknown(result.get("error", "The SDK did not confirm completion"))
                else:
                    reservation.complete()
                return {**result, "content": content, "session_id": self.session_id, "status": status}
            except BaseException:
                self.store.finish_turn(message_id, content, reasoning, "unknown")
                reservation.unknown("The chat worker exited before confirming completion")
                raise


def run_chat(config, *, prompt=None, images=(), resume=False, session_id=None,
             last=False, no_alt_screen=False, ask=input):
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        raise ValueError("Run built-in Qode in an interactive terminal")
    chat = BasicChat(config)
    attachments = list(images)

    def select(identifier=None, latest=False):
        rows = chat.store.list()
        if not identifier:
            if not rows:
                raise ValueError("No saved built-in conversations. External harness histories are separate")
            if latest:
                identifier = rows[0]["id"]
            else:
                for row in rows:
                    print(terminal_text(row["id"] + "  " + row["title"]))
                identifier = ask("Conversation ID (blank cancels): ").strip()
        if identifier:
            thread = chat.resume(identifier)
            print("Conversation " + thread["id"])
            for message in thread["messages"]:
                print(terminal_text(f"{message['role']} ({message['status']}): {message['content']}"))
            print("The next message starts a new turn with this history.")

    try:
        print(f"Qode | {config.model} | {config.context_tokens:,} context | {config.max_output_tokens:,} output")
        print("Type /help for controls. Server startup and model loading are explicit commands.")
        if resume:
            select(session_id, last)
        initial = prompt
        while True:
            try:
                line, initial = (initial, None) if initial is not None else (ask("you> "), None)
                line = line.strip()
                if not line and not attachments:
                    continue
                if line.startswith("/"):
                    command, _, argument = line.partition(" ")
                    argument = argument.strip()
                    if command == "/quit":
                        return 0
                    if command == "/help":
                        print(HELP)
                    elif command == "/new":
                        chat.session_id = None
                        attachments.clear()
                        print("New conversation.")
                    elif command == "/resume":
                        select(argument)
                    elif command == "/attach":
                        if not argument:
                            raise ValueError("Usage: /attach FILE")
                        if len(attachments) >= MAX_IMAGES:
                            raise ValueError("At most four images per turn")
                        name = chat.store.import_image(argument)
                        attachments.append(chat.store.image_path(name))
                        print("Image attached to the next message.")
                    elif command == "/status":
                        print(terminal_text(json.dumps({"session_id": chat.session_id, "model": chat.config.model,
                            "endpoint": chat.config.endpoint, "context_tokens": chat.config.context_tokens,
                            "max_output_tokens": chat.config.max_output_tokens,
                            "state": chat.models.state(chat.config.model, refresh=True)}, indent=2)))
                    elif command == "/model":
                        if argument.startswith("use "):
                            with model_access(chat.config.state_dir):
                                state = chat.models.state(argument[4:].strip(), refresh=True)
                                if not state.get("ready"):
                                    raise ValueError("That instance is not ready: " + state.get("message", ""))
                                chat.config = replace(chat.config, model=state["identifier"])
                            print("Current terminal selection: " + chat.config.model)
                        elif argument:
                            if run_model_command(chat.config, "load", argument) == 0:
                                chat.config = selected_config(chat.config)
                        else:
                            run_model_command(chat.config, "models")
                            print("Current terminal selection: " + chat.config.model)
                    else:
                        raise ValueError("Unknown command. Use /help")
                    continue
                print("Qode> ", end="", flush=True)
                result = chat.turn(line, attachments, emit=lambda value: print(value, end="", flush=True))
                attachments.clear()
                print()
                if result.get("error"):
                    print(terminal_text(result["error"]))
                if result["status"] != "complete":
                    print("Reply saved as " + result["status"] + ". Conversation " + result["session_id"])
                if (result.get("stats") or {}).get("stopReason") == "contextLengthReached":
                    print("Context limit reached. History retained. Use /new or explicitly increase context.")
            except KeyboardInterrupt:
                print("\nInput cancelled. /quit exits.")
            except (OSError, ValueError, RuntimeError) as exc:
                print(terminal_text(str(exc)), file=sys.stderr)
    except EOFError:
        print()
        return 0
    finally:
        chat.close()
