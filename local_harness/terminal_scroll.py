"""Keep terminal wheel events separate from editable buffers and prompt history."""


class TerminalScroll:
    def __init__(self, screen):
        from prompt_toolkit.key_binding import KeyBindings
        from prompt_toolkit.keys import Keys
        from prompt_toolkit.mouse_events import MouseEventType

        self.screen = screen
        self.keys = KeyBindings()

        # Some terminals send wheel events without coordinates. Override the
        # toolkit fallback that converts those events into Up/Down history keys.
        @self.keys.add(Keys.ScrollUp)
        def up(event):
            self.move(-1)

        @self.keys.add(Keys.ScrollDown)
        def down(event):
            self.move(1)

        def bind(control, *, conversation=False):
            original = control.mouse_handler

            def mouse(event):
                if event.event_type in (MouseEventType.SCROLL_UP, MouseEventType.SCROLL_DOWN):
                    if conversation:
                        self.move(-1 if event.event_type == MouseEventType.SCROLL_UP else 1)
                    return None
                return original(event)

            control.mouse_handler = mouse

        bind(screen.transcript.control, conversation=True)
        bind(screen.composer.control)
        bind(screen.field.editor.control)

    def move(self, direction):
        screen = self.screen
        if screen.small() or screen.picker.active or screen.field.active:
            return
        window = screen.transcript.window
        info = window.render_info
        if info is None:
            return
        # Use the pinned toolkit's pane scrolling, including its cursor visibility
        # rules, without moving keyboard focus away from the composer.
        if direction < 0:
            screen.follow = False
            window._scroll_up()
        else:
            window._scroll_down()
            screen.follow = window.vertical_scroll >= max(0, info.content_height - info.window_height)
            if screen.follow:
                screen.transcript.buffer.cursor_position = len(screen.transcript.text)

