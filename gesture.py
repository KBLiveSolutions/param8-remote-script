from ableton.v2.control_surface.elements import EncoderElement


class UndoGrouper:
    """Groups rapid encoder movements into a single Undo entry.

    Uses song.begin_undo_step() / end_undo_step() — the correct API for Undo
    grouping, as used by Push's UndoStepHandler. param.begin_gesture() /
    end_gesture() only affects automation recording, not Undo history.

    Call touch() before or after each value change. The first touch opens an
    undo step; end_undo_step() fires automatically after IDLE_TICKS of
    inactivity. The generation counter ensures only the last scheduled
    callback actually closes the step.
    """
    IDLE_TICKS = 4

    def __init__(self, song, schedule_fn):
        self._song = song
        self._schedule = schedule_fn
        self._open = False
        self._gen = 0

    def touch(self):
        if not self._open:
            try:
                self._song.begin_undo_step()
            except Exception:
                pass
            self._open = True
        self._gen += 1
        gen = self._gen
        self._schedule(self.IDLE_TICKS, lambda: self._maybe_end(gen))

    def _maybe_end(self, gen):
        if gen != self._gen:
            return
        if self._open:
            self._open = False
            try:
                self._song.end_undo_step()
            except Exception:
                pass


class GestureEncoderElement(EncoderElement):
    """EncoderElement that groups its value changes into a single Undo step.

    Calls song.begin_undo_step() on first receive_value() in a burst and
    song.end_undo_step() after IDLE_TICKS of inactivity. Works for parameters
    connected via connect_to() whose values are set by the C++ MIDI map.
    """
    IDLE_TICKS = 4

    def __init__(self, *a, schedule_fn=None, song=None, **k):
        super().__init__(*a, **k)
        self._schedule_fn = schedule_fn
        self._song = song
        self._undo_open = False
        self._gen = 0

    def receive_value(self, value):
        if self._schedule_fn is not None and self._song is not None:
            if not self._undo_open:
                try:
                    self._song.begin_undo_step()
                except Exception:
                    pass
                self._undo_open = True
            self._gen += 1
            gen = self._gen
            self._schedule_fn(self.IDLE_TICKS, lambda: self._maybe_end(gen))
        super().receive_value(value)

    def _maybe_end(self, gen):
        if gen != self._gen:
            return
        if self._undo_open:
            self._undo_open = False
            try:
                self._song.end_undo_step()
            except Exception:
                pass
