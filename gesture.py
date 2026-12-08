from ableton.v2.control_surface.elements import EncoderElement


class GestureEncoderElement(EncoderElement):
    """EncoderElement that wraps connected-parameter value changes in a gesture.

    begin_gesture() / end_gesture() are called on self, which propagates to the
    connected parameter via Live's connect_to mechanism — no changes needed in
    the device component. The gesture stays open as long as the encoder keeps
    moving; end_gesture() fires after IDLE_TICKS of inactivity.
    """
    IDLE_TICKS = 4

    def __init__(self, *a, schedule_fn=None, **k):
        super().__init__(*a, **k)
        self._schedule_fn = schedule_fn
        self._gesture_open = False
        self._gesture_gen = 0

    def receive_value(self, value):
        if self._schedule_fn is not None:
            if not self._gesture_open:
                p = self._parameter_to_map_to
                if p is not None:
                    try:
                        p.begin_gesture()
                    except Exception:
                        pass
                self._gesture_open = True
            self._gesture_gen += 1
            gen = self._gesture_gen
            self._schedule_fn(self.IDLE_TICKS, lambda: self._maybe_end(gen))
        super().receive_value(value)

    def _maybe_end(self, gen):
        if gen != self._gesture_gen:
            return
        self._gesture_open = False
        p = self._parameter_to_map_to
        if p is not None:
            try:
                p.end_gesture()
            except Exception:
                pass


class GestureManager:
    """Groups rapid successive value changes on a LiveParameter into a single Undo entry.

    Call touch(param) before setting param.value. The first touch opens a gesture
    via begin_gesture(); end_gesture() is called automatically after IDLE_TICKS of
    inactivity. Overlapping touches reset the timer (via generation counter) so only
    the last scheduled callback actually fires end_gesture().
    """
    IDLE_TICKS = 4  # ~400 ms at Live's default 100 ms/tick

    def __init__(self, schedule_fn):
        self._schedule = schedule_fn
        self._params = {}   # id(param) -> param
        self._gen    = {}   # id(param) -> current generation

    def touch(self, param):
        if param is None:
            return
        pid = id(param)
        if pid not in self._params:
            try:
                param.begin_gesture()
            except Exception:
                pass
            self._params[pid] = param
        gen = self._gen.get(pid, 0) + 1
        self._gen[pid] = gen
        self._schedule(self.IDLE_TICKS, lambda: self._maybe_end(pid, gen))

    def _maybe_end(self, pid, gen):
        if self._gen.get(pid) != gen:
            return
        param = self._params.pop(pid, None)
        self._gen.pop(pid, None)
        if param is not None:
            try:
                param.end_gesture()
            except Exception:
                pass
