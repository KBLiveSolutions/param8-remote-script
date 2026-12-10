import Live
import json, os
from ableton.v2.base import const, inject, recursive_map, nop, liveobj_valid, clamp, listenable_property, listens, task, index_if, depends
from ableton.v2.control_surface import ControlSurface, Layer, DeviceDecoratorFactory, PrioritizedResource, MIDI_CC_TYPE, MIDI_NOTE_TYPE, PercussionInstrumentFinder
from ableton.v2.control_surface import MIDI_CC_TYPE, MIDI_NOTE_TYPE, PrioritizedResource

_DEFAULTS_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "defaults.json")
from ableton.v2.control_surface.elements import ButtonElement, EncoderElement, ButtonMatrixElement, ComboElement, EncoderElement
from ableton.v2.control_surface.components import AutoArmComponent, BackgroundComponent, RightAlignTracksTrackAssigner, SessionRingComponent, UndoRedoComponent, ChannelStripComponent, SessionNavigationComponent
from ableton.v2.control_surface.mode import AddLayerMode, DelayMode, ImmediateBehaviour, ModesComponent, ReenterBehaviour
from .skin import make_default_skin
from contextlib import contextmanager
from functools import partial

from .device_navigation import SimpleDeviceNavigationComponent
from .device import SimpleDeviceParameterComponent
from .mixer import MixerComponent
from .colors import LIVE_COLORS_TO_MIDI_VALUES, RGB_COLOR_TABLE
from .fn_dispatch import FnDispatchMixin
from .snapshot import SnapshotMixin
from .name_request import NameRequestMixin
from .gesture import UndoGrouper, GestureEncoderElement

SCRIPT_NAME = 'param8'
SCRIPT_VER = 'v1.1'

_instances = []

MIDI_CHANNEL = 7

import logging, traceback
logger = logging.getLogger(__name__)
def print(text):
    logger.warning(text)  

""" Dictionnaries containing all the actions performed by the buttons/sliders or interpreted by the LEDs.
 It consists of a dictionnary with the name of the action and the associated CC number."""


button_actions = {
    "Shift": 20,
    "BankUp": 27,
    "BankDown": 26,
    "DeviceUp": 25,
    "DeviceDown": 24,
    "Prev Device": 33,
    "Next Device": 32,
    "TrackDown": 20,
    "TrackUp": 21,
    "Metronome": 50,
    "Mute": 54,
    "Solo": 55,
    "Launch_Scene": 53,
    "Record": 51,
    "Play": 52,
    "Loop": 56,
    "Default": 57,
    "A/B": 23,
    "DeviceOn": 22,
    "Capture": 29,
  }
led_actions = {
  }
slider_actions = {
    "Device_Encoder_1": 10,
    "Device_Encoder_2": 11,
    "Device_Encoder_3": 12,
    "Device_Encoder_4": 13,
    "Device_Encoder_5": 14,
    "Device_Encoder_6": 15,
    "Device_Encoder_7": 16,
    "Device_Encoder_8": 17,
    "Tempo": 42,
    "Scene_Select": 43,
    "Track_Select": 76,
    "Loop_Position": 59,
    "Loop_Length": 60,
    "Cue_Jump": 62,
    "Horiz_Zoom": 61,
    "Cue_Volume": 41,
    "Master_Volume": 40,
    "Track Volume": 44,
    "Track Pan": 45,
    "Song Position": 46,
    "Selected Parameter": 47,
    "Groove": 63,
    **{f"Send_{chr(65+i)}": 64 + i for i in range(12)},
  }
display_actions =  {}

class param8(ControlSurface, FnDispatchMixin, SnapshotMixin, NameRequestMixin):
    
    def __init__(self, *a, **k):
        self._param_watchers = {}
        self._last_name_request_sysex = ()
        self._revert_snapshot = None
        self._fn_fader_map = {}  # fnId → fader_idx for current user preset
        _instances.append(self)
        self._instance_id = _instances.index(self)
        super(param8, self).__init__(*a, **k)
        self._undo_grouper = UndoGrouper(self.song, self.schedule_message)
        print("====================================")
        print(f"param8 DEBUG-BUILD v2 INSTANCE_ID={self._instance_id}")
        print(f"param8 INSTANCE_ID={self._instance_id}  (all instances: {len(_instances)})  -> will default to bank {self._instance_id}")
        self._last_sent_layout_byte = None
        self._skin = make_default_skin()
        
        # Initialiser device_bank_registry avant de créer les composants
        self._device_bank_registry = self._create_device_bank_registry()
        
        with self.component_guard():
            self._create_buttons()
            self._create_device_parameters()
            self.create_device_navigation()
            self.create_mixer()
            # self.set_device_component(self._device)
        self.active_mode = 1
        self._device_parameters.look_for_param8_device(self.active_mode)
        self.send_sysex((240, 111, 5, 0, 1, 1, 247))
        self.schedule_message(20, self._delayed_handshake)
        self._restore_param_mappings()
        self._on_transport_changed.subject = self.song
        self._on_tempo_changed.subject = self.song
        self._on_selected_track_for_device.subject = self.song.view
        self._device_lock_enabled = False
        self._locked_device = None
        print("param8 OK")

    def _delayed_handshake(self):
        self.send_sysex((240, 111, 5, 0, 1, 1, 247))
        self.schedule_message(10, self._push_startup_labels)

    def _push_startup_labels(self):
        try:
            self._mixer._sync_display_track_to_selection()
            self._send_track_name()
            self._device_parameters.send_context_labels()
            self._send_midi((0xF0, 0x6F, 0x2A, 0 if self._device_lock_enabled else 1, 0xF7))
            device = self._device_parameters._device
            if not liveobj_valid(device):
                device = self.song.view.selected_device
            if liveobj_valid(device) and not self._device_lock_enabled:
                self._locked_device = device
                self.lock_to_device(device)
        except Exception as e:
            print(f"_push_startup_labels: {e}")
        self.schedule_message(5, self._mixer.update_component)

    def _send_bpm(self):
        try:
            bpm_cents = int(round(self.song.tempo * 100))
            b2 = (bpm_cents >> 14) & 0x7F
            b1 = (bpm_cents >> 7)  & 0x7F
            b0 =  bpm_cents        & 0x7F
            self._send_midi((0xF0, 0x6F, 0x23, b2, b1, b0, 0xF7))
        except Exception as e:
            print(f"_send_bpm error: {e}")

    def _send_song_position(self):
        try:
            self._send_bpm()
            song = self.song
            sig_num = song.signature_numerator
            sig_den = song.signature_denominator
            ticks = int(song.current_song_time * sig_num * (4.0 / sig_den) * 24)
            high = (ticks >> 14) & 0x7F
            mid  = (ticks >> 7)  & 0x7F
            low  =  ticks        & 0x7F
            self._send_midi((0xF0, 0x6F, 0x21, high, mid, low, 0xF7))
        except Exception as e:
            print(f"_send_song_position error: {e}")

    @listens('is_playing')
    def _on_transport_changed(self):
        if self.song.is_playing:
            self._mixer._last_sync_beat = -1
            self._send_song_position()

    @listens('tempo')
    def _on_tempo_changed(self):
        self._send_bpm()

    @listens('selected_track')
    def _on_selected_track_for_device(self):
        if not self._device_lock_enabled:
            return
        self._send_track_name()

    def _send_track_name(self):
        try:
            if not self._device_lock_enabled:
                track = self._mixer._get_display_track()
            else:
                track = self.song.view.selected_track
            name = track.name if liveobj_valid(track) else "---"
            self.send_display(6, 0, name)
        except Exception as e:
            print(f"_send_track_name error: {e}")

    def _scan_set_devices(self):
        """Scan toutes les devices du Live Set actuel. Celles qui ne sont pas
        déjà dans defaults.json sont ajoutées avec leurs banks par défaut.
        Usage: décommenter l'appel dans __init__, recharger le script, recommenter."""
        try:
            if os.path.exists(_DEFAULTS_PATH):
                with open(_DEFAULTS_PATH, "r") as f:
                    result = json.load(f)
            else:
                result = {}

            browser = self.application.browser
            browser_cat = {}
            for cat_key, cat_item in [("audio_effects", browser.audio_effects),
                                       ("instruments", browser.instruments),
                                       ("midi_effects", browser.midi_effects)]:
                for item in cat_item.children:
                    if item.is_folder:
                        for child in item.children:
                            if not child.is_folder:
                                browser_cat[child.name] = cat_key
                    else:
                        browser_cat[item.name] = cat_key

            added = 0
            all_tracks = list(self.song.visible_tracks) + list(self.song.return_tracks) + [self.song.master_track]
            for track in all_tracks:
                for device in track.devices:
                    cn = device.class_name
                    dn = device.class_display_name
                    cat = browser_cat.get(dn, "audio_effects")
                    from .device import _resolve_banks, _auto_banks
                    pbanks, bnames = _resolve_banks(device)
                    if not pbanks or len(pbanks) <= 1:
                        pbanks = _auto_banks(device) or pbanks or []
                        bnames = ["Bank %d" % (i + 1) for i in range(len(pbanks))]
                    banks = []
                    for i, bank in enumerate(pbanks):
                        bname = bnames[i] if i < len(bnames) else "Bank %d" % (i + 1)
                        params = []
                        for p in bank:
                            if liveobj_valid(p):
                                params.append(p.name)
                            else:
                                params.append(None)
                        banks.append({"name": bname, "parameters": params})
                    entry = {"display_name": dn, "category": cat}
                    if banks:
                        entry["banks"] = banks
                    result[cn] = entry
                    added += 1
                    print("param8: + %s (%s, %d banks)" % (dn, cn, len(banks)))

            with open(_DEFAULTS_PATH, "w") as f:
                json.dump(result, f, indent=2, sort_keys=True)
            print("param8: scan done — added %d new devices (total: %d)" % (added, len(result)))
        except Exception as e:
            import traceback
            print("param8: scan failed: %s" % e)
            traceback.print_exc()

    def _create_device_bank_registry(self):
        """Crée le registre des banques de device"""
        from ableton.v2.control_surface.device_bank_registry import DeviceBankRegistry
        return DeviceBankRegistry()

    def create_device_navigation(self):
        self._device_navigation = SimpleDeviceNavigationComponent(
            name="Device_Navigation",
            is_enabled=True,
            navigate_callback=self._navigate_device)
        self._device_navigation.layer = Layer(
            next_button=self.buttons["DeviceUp"],
            prev_button=self.buttons["DeviceDown"])

    def _navigate_device(self, direction):
        try:
            track = self.song.view.selected_track
            devices = list(track.devices)
            if not devices:
                return
            current = self._device_parameters._device
            if liveobj_valid(current) and current in devices:
                idx = devices.index(current)
            else:
                idx = 0
            new_idx = max(0, min(len(devices) - 1, idx + direction))
            new_device = devices[new_idx]
            if not self._device_lock_enabled:
                # Independent mode: lock to new device (blue hand stays)
                if liveobj_valid(self._locked_device):
                    try:
                        self.unlock_from_device(self._locked_device)
                    except Exception:
                        pass
                self._locked_device = new_device
                self.lock_to_device(new_device)
            else:
                # Follow mode: move blue hand to new device, DeviceProvider follows
                self.song.view.select_device(new_device)
        except Exception as e:
            print(f"_navigate_device: {e}")

    def _create_buttons(self):
        """ Create all the buttons one by one then buils the button matrixes if needed"""
        self.buttons = {}
        self.encoders = {}
        for control in button_actions:
            self.buttons[control] = self.make_button(button_actions[control], MIDI_CHANNEL, msg_type=MIDI_CC_TYPE, name=control)
        for control in slider_actions:
            if control.startswith('Device_Encoder_'):
                enc = GestureEncoderElement(
                    MIDI_CC_TYPE, MIDI_CHANNEL, slider_actions[control],
                    Live.MidiMap.MapMode.relative_smooth_two_compliment,
                    schedule_fn=self.schedule_message,
                    song=self.song)
                enc.mapping_sensitivity = 2.0
            else:
                enc = self.make_encoder(slider_actions[control], MIDI_CHANNEL, msg_type=MIDI_CC_TYPE, name=control)
            enc.set_feedback_delay(1)
            self.encoders[control] = enc
        self.parameter_controls_raw = [self.encoders["Device_Encoder_1"], self.encoders["Device_Encoder_2"], self.encoders["Device_Encoder_3"], self.encoders["Device_Encoder_4"], self.encoders["Device_Encoder_5"], self.encoders["Device_Encoder_6"], self.encoders["Device_Encoder_7"], self.encoders["Device_Encoder_8"]]
        self.device_parameter_buttons = ButtonMatrixElement(rows=[self.parameter_controls_raw])
        self.global_param_controls = ButtonMatrixElement(name="Track_Controls", rows=[self.parameter_controls_raw])
        self.send_matrix = ButtonMatrixElement(
            rows=[[self.encoders[f"Send_{chr(65+i)}"] for i in range(12)]]
        )
        self._shift_active = False
        self._create_fn_button_elements()

    # CC22 excluded: mode-dependent (Session Record in user/global, DeviceOn in device mode)
    # CC11-17 moved to 113-119: were conflicting with device mode encoder CCs (10-17)
    _FN_BUTTON_CCS = frozenset({
        2, 3, 4, 5, 6, 7, 8,
        18,
        28,
        36, 37, 38, 39,
        48, 49,
        113, 114, 115, 116, 117, 118, 119,
    })

    def _create_fn_button_elements(self):
        self._fn_button_elements = {}
        for cc in self._FN_BUTTON_CCS:
            btn = self.make_button(cc, MIDI_CHANNEL, name=f'fn_btn_{cc}')
            btn.add_value_listener(partial(self._dispatch_fn_button, cc))
            self._fn_button_elements[cc] = btn

    def make_button(self, identifier, channel, name, msg_type = MIDI_CC_TYPE, skin = None, is_modifier = False):
        return ButtonElement(True, msg_type, channel, identifier, skin=self._skin, name=name, resource_type=PrioritizedResource if is_modifier else None)

    def make_encoder(self, identifier, channel, name, msg_type = MIDI_CC_TYPE, skin = None, is_modifier = False):
        encoder = EncoderElement(MIDI_CC_TYPE, channel, identifier, Live.MidiMap.MapMode.relative_smooth_two_compliment)
        encoder.mapping_sensitivity = 2.0  # Augmente cette valeur pour rendre l'encodeur plus "rapide"
        return encoder

    def _toggle_device_lock(self):
        try:
            self._device_lock_enabled = not self._device_lock_enabled
            device = self._device_parameters._device
            if self._device_lock_enabled:
                # Dev.Lock ON = follow mode: unlock so DeviceProvider follows blue hand
                locked = self._locked_device or device
                self._locked_device = None
                if liveobj_valid(locked):
                    self.unlock_from_device(locked)
            else:
                # Dev.Lock OFF = independent mode: lock to current device
                self._locked_device = device
                if liveobj_valid(device):
                    self.lock_to_device(device)
                self._resync_selected_track()
        except Exception as e:
            print(f"_toggle_device_lock: {e}")
        self._send_midi((0xF0, 0x6F, 0x2A, 0 if self._device_lock_enabled else 1, 0xF7))

    def _set_device_lock(self, enabled):
        if enabled == self._device_lock_enabled:
            return
        try:
            self._device_lock_enabled = enabled
            device = self._device_parameters._device
            if self._device_lock_enabled:
                locked = self._locked_device or device
                self._locked_device = None
                if liveobj_valid(locked):
                    self.unlock_from_device(locked)
            else:
                self._locked_device = device
                if liveobj_valid(device):
                    self.lock_to_device(device)
                self._resync_selected_track()
        except Exception as e:
            print(f"_set_device_lock: {e}")

    def _resync_selected_track(self):
        self._mixer._sync_display_track_to_selection()
        self._send_track_name()
        self._mixer._update_selected_strip()

    def _on_device_lock_changed(self, _):
        try:
            self._send_midi((0xF0, 0x6F, 0x2A, 0 if getattr(self, '_device_lock_enabled', False) else 1, 0xF7))
        except Exception as e:
            print(f"_on_device_lock_changed: {e}")

    def _create_device_parameters(self):
        self._device_parameters = SimpleDeviceParameterComponent(parent=self, name="Device_Parameters",
            is_enabled=True,
            use_parameter_banks=True,
            device_bank_registry = self._device_bank_registry,
            toggle_lock=self._toggle_device_lock,
        )            
        self._device_parameters.layer=Layer(parameter_controls=self.device_parameter_buttons,
                                    next_bank_button=self.buttons["BankUp"],
                                    prev_bank_button=self.buttons["BankDown"],
                                    Compare=self.buttons["A/B"],
                                    DeviceOn=self.buttons["DeviceOn"],
                    #   bank_select_buttons=self._elements.bank_select_buttons
                      )

    def create_mixer(self):
        """ Create the mixer component and assign the buttons to it"""
        self._session_ring = SessionRingComponent(is_enabled=False, num_tracks=1, num_scenes=0, tracks_to_use=lambda : tuple(self.song.visible_tracks) + tuple(self.song.return_tracks) + (self.song.master_track,), name=u'Session_Ring')
        self._mixer = MixerComponent(is_enabled=True, tracks_provider=self._session_ring, track_assigner=RightAlignTracksTrackAssigner(song=self.song, include_master_track=True), channel_strip_component_type=ChannelStripComponent, name=u'Mixer')
        
        # Configurer le layer après création
        self._mixer.layer = Layer(
            Master_Volume=self.encoders["Master_Volume"],
            Cue_Volume=self.encoders["Cue_Volume"],
            Track_Volume=self.encoders["Track Volume"],
            Track_Pan=self.encoders["Track Pan"],
            Selected_Parameter=self.encoders["Selected Parameter"],
            Song_Position=self.encoders["Song Position"],
            next_track_button=self.buttons["TrackUp"],
            prev_track_button=self.buttons["TrackDown"],
            tempo=self.encoders["Tempo"],
            scene_select=self.encoders["Scene_Select"],
            track_select=self.encoders["Track_Select"],
            loop_position=self.encoders["Loop_Position"],
            loop_length=self.encoders["Loop_Length"],
            cue_jump=self.encoders["Cue_Jump"],
            horiz_zoom=self.encoders["Horiz_Zoom"],
            Mute=self.buttons["Mute"],
            Solo=self.buttons["Solo"],
            Record=self.buttons["Record"],
            Play=self.buttons["Play"],
            Loop=self.buttons["Loop"],
            Launch_Scene=self.buttons["Launch_Scene"],
            Default=self.buttons["Default"],
            Metronome=self.buttons["Metronome"],
            Groove=self.encoders["Groove"],
            Capture=self.buttons["Capture"],
            **{f"Send_{chr(65+i)}": self.encoders[f"Send_{chr(65+i)}"] for i in range(12)},
        )
        self._mixer.set_parent(self)


    def send_sysex(self, midi_bytes):
        self._send_midi(midi_bytes)

    def send_display_simple(self, status_byte, param_number, name):
        _len = min(len(name), 10)
        message = [240, 111, status_byte, param_number]
        for i in range(_len):
            char_code = ord(name[i])
            if 0 <= char_code - 32 <= 94:  # Caractères standards (32 à 126)
                message.append(char_code - 32)
            else:  # Autres caractères non valides
                message.append(95)  # Remplace par `_`
        message.append(247)
        print(message)
        self.send_sysex(tuple(message))

    def send_display(self, status_byte, param_number, name, static_overlay=0):
        _name = name[:32].strip()  # Limiter à 14 caractères et enlever les espaces
        _len = len(_name)
        message = [240, 111, status_byte, param_number, static_overlay]
        for i in range(_len):
            char_code = ord(_name[i])
            if 0 <= char_code - 32 <= 94:  # Caractères standards (32 à 126)
                message.append(0)  # Byte spécial pour indiquer un caractère étendu
                message.append(char_code - 32)
            elif 128 <= char_code <= 255:  # Caractères spéciaux (128 à 255)
                message.append(1)  # Byte spécial pour indiquer un caractère étendu
                message.append(char_code - 128)  # Ajout du caractère étendu
            else:  # Autres caractères non valides
                message.append(95)  # Remplace par `_`
        message.append(247)
        self.send_sysex(tuple(message))

    def port_settings_changed(self):
        super(param8, self).port_settings_changed()
        self.set_enabled(True)

    def handle_sysex(self, midi_bytes):
        print(f"=== SYSEX IN: {list(midi_bytes[:8])} ===")
        if midi_bytes[1] == (111):
            if midi_bytes[2] == 17:
                print(f"NameRequest SysEx received: {list(midi_bytes)}")
                self._handle_name_request(midi_bytes[3], midi_bytes[4])
                return
            if midi_bytes[2] == 0x1A:
                val = midi_bytes[3]
                print(f"Revert SysEx 0x1A: val={val}")
                if val == 1:
                    self._enter_revert()
                elif val == 0:
                    self._restore_revert()
                elif val == 2:
                    self._discard_revert()
                return
            if midi_bytes[2] == 0x19:
                preset = midi_bytes[3]
                idx = midi_bytes[4]
                is_button = midi_bytes[5]
                print(f"ClearNaming SysEx received: preset={preset} idx={idx} is_button={is_button}")
                self._clear_param_mapping(preset, idx, is_button)
                return
            if midi_bytes[2] == 0x2A:
                self._set_device_lock(midi_bytes[3] != 0)
                return
            if midi_bytes[2] == 0x0C:  # encoder config response from getPresetControls
                if len(midi_bytes) >= 14:
                    preset = midi_bytes[3]
                    fader_idx = midi_bytes[4]
                    is_fn = midi_bytes[11]
                    fn_id = midi_bytes[12]
                    if preset == self.active_mode and is_fn and fader_idx < 8:
                        self._fn_fader_map[fn_id] = fader_idx
                        self._activate_fn_listener(preset, fader_idx, fn_id)
                return
            if midi_bytes[2] == 0x27:  # Editor saved — rebuild fn_fader_map and push values
                for key in list(self._param_watchers.keys()):
                    old_param, old_cb = self._param_watchers[key]
                    try:
                        if liveobj_valid(old_param) and old_param.value_has_listener(old_cb):
                            old_param.remove_value_listener(old_cb)
                    except Exception:
                        pass
                self._param_watchers = {}
                self._fn_fader_map = {}
                self.schedule_message(1, lambda: self._send_midi((0xF0, 0x6F, 0x07, self.active_mode, 0xF7)))
                return
            if midi_bytes[2] == 0x1C:  # Global encoder fn_id changed from editor
                for key in list(self._param_watchers.keys()):
                    old_param, old_cb = self._param_watchers[key]
                    try:
                        if liveobj_valid(old_param) and old_param.value_has_listener(old_cb):
                            old_param.remove_value_listener(old_cb)
                    except Exception:
                        pass
                self._param_watchers = {}
                self._fn_fader_map = {}
                self.schedule_message(1, lambda: self._send_midi((0xF0, 0x6F, 0x07, self.active_mode, 0xF7)))
                return
            if midi_bytes[2] == 0x1D:  # Global button fn_id changed from editor
                self.schedule_message(1, self._mixer.force_update_buttons)
                return
            if midi_bytes[2] == 4:
                print(f"=== PRESET SYSEX received: {midi_bytes[3]} ===")
                self.active_mode = midi_bytes[3]
                self._fn_fader_map = {}
                self._device_parameters.device_control_enabled = False
                if self.active_mode == 25:
                    self._device_parameters.device_control_enabled = True
                    self._device_parameters._update_parameter_banks()
                    self._device_parameters.update()
                    self._device_parameters._on_device_on_changed()
                    self._send_track_name()
                    self.schedule_message(1, self._force_device_on_state)
                else:  # presets 0-24
                    self._send_midi((0xF0, 0x6F, 0x07, self.active_mode, 0xF7))
                    self._device_parameters.look_for_param8_device(self.active_mode)
                    self._device_parameters.update()
                    if self.active_mode < 24:
                        self._send_preset_names(self.active_mode)
                    self._send_track_name()
                    self._device_parameters.send_context_labels()
                    self.schedule_message(1, self._mixer.update_component)


    def process_midi_bytes(self, midi_bytes, midi_processor):
        if midi_bytes[0] == 240 and midi_bytes[-1] == 247:
            self.handle_sysex(midi_bytes)
            return
        if len(midi_bytes) >= 3:
            status = midi_bytes[0] & 0xF0
            channel = midi_bytes[0] & 0x0F
            if status == 0xB0 and channel == MIDI_CHANNEL:
                cc = midi_bytes[1]
                val = midi_bytes[2]
                if cc == 110:
                    is_shift = val > 63
                    if is_shift != self._shift_active:
                        self._shift_active = is_shift
                        sens = 0.01 if is_shift else 2.0
                        for enc in self.parameter_controls_raw:
                            enc.mapping_sensitivity = sens
                    return
                if self.active_mode < 25:
                    if cc in self._ENCODER_FN_IDS:
                        self._dispatch_fn_encoder(cc, val)
                        return
                    if cc == 22: 
                        self._dispatch_fn_button(22, val)
                        return
        super(param8, self).process_midi_bytes(midi_bytes, midi_processor)

    def _get_fn_param(self, fn_id):
        try:
            song = self.song
            track = song.view.selected_track
            if fn_id == 40: return song.master_track.mixer_device.volume
            if fn_id == 41: return song.master_track.mixer_device.cue_volume
            if fn_id == 44 and liveobj_valid(track): return track.mixer_device.volume
            if fn_id == 45 and liveobj_valid(track): return track.mixer_device.panning
            if fn_id == 47:
                p = song.view.selected_parameter
                return p if liveobj_valid(p) else None
            if 64 <= fn_id <= 75:
                if not liveobj_valid(track): return None
                sends = track.mixer_device.sends
                i = fn_id - 64
                return sends[i] if i < len(sends) else None
            if 80 <= fn_id <= 111:
                device = song.view.selected_device
                if liveobj_valid(device):
                    i = fn_id - 80
                    params = device.parameters
                    return params[i + 1] if len(params) > i + 1 else None
        except Exception as e:
            print(f"_get_fn_param({fn_id}) error: {e}")
        return None

    def _get_fn_current_display(self, fn_id):
        try:
            song = self.song
            track = song.view.selected_track
            if fn_id == 42:
                t = song.tempo
                return f"{t:.2f} BPM", (t - 20.0) / (300.0 - 20.0) * 127
            if fn_id == 43:
                scene = song.view.selected_scene
                if liveobj_valid(scene):
                    scenes = list(song.scenes)
                    idx = scenes.index(scene)
                    name = scene.name if scene.name else f"Scene {idx + 1}"
                    return name, idx / max(len(scenes) - 1, 1) * 127
            if fn_id == 46:
                song_length = song.song_length
                if song_length > 0:
                    bt = song.get_current_beats_song_time()
                    return f"{bt.bars}.{bt.beats}.{bt.sub_division}", song.current_song_time / song_length * 127
            if fn_id == 63:
                v = song.groove_amount
                return f"{v * 100:.1f}%", v / 1.3 * 127
            if fn_id == 76:
                tracks = list(song.visible_tracks) + list(song.return_tracks) + [song.master_track]
                idx = next((i for i, t in enumerate(tracks) if t == track), 0)
                name = track.name if liveobj_valid(track) else "---"
                return name, idx / max(len(tracks) - 1, 1) * 127
            if fn_id == 59:
                return f"{song.loop_start:.2f}", None
            if fn_id == 60:
                return f"{song.loop_length:.2f}", None
            if fn_id == 62:
                cues = sorted(song.cue_points, key=lambda c: c.time)
                if cues:
                    t = song.current_song_time
                    nearest = min(cues, key=lambda c: abs(c.time - t))
                    return nearest.name if nearest.name else f"{nearest.time:.2f}", None
        except Exception as e:
            print(f"_get_fn_current_display({fn_id}): {e}")
        return None, None

    def _activate_fn_listener(self, preset, fader_idx, fn_id):
        param = self._get_fn_param(fn_id)
        if param is None:
            v_str, norm_val = self._get_fn_current_display(fn_id)
            if v_str is not None:
                try:
                    _no_param_names = {63: "Groove"}
                    cc = int(norm_val) if norm_val is not None else None
                    self._mixer._try_send_fn_display(fn_id, v_str, cc, name=_no_param_names.get(fn_id))
                except Exception as e:
                    print(f"_activate_fn_listener (no-param) error: {e}")
            return
        if fn_id == 47:
            self._mixer.on_selected_parameter_changed()
            self._watch_parameter(preset, fader_idx, param)
            return
        try:
            r = param.max - param.min
            cc_val = (param.value - param.min) / r * 127 if r > 0 else 0
            _fn_names = {40: "Master Vol.", 41: "Cue Vol.", 44: "Volume", 45: "Pan"}
            if 64 <= fn_id <= 75:
                fn_name = f"Send {chr(65 + fn_id - 64)}"
            elif fn_id >= 80:
                fn_name = getattr(param, 'name', None)
            else:
                fn_name = _fn_names.get(fn_id)
            self._mixer._try_send_fn_display(fn_id, param.str_for_value(param.value), cc_val, name=fn_name)
        except Exception as e:
            print(f"_activate_fn_listener send_display error: {e}")
        self._watch_parameter(preset, fader_idx, param)

    def _add_control(self, number):
        return ButtonElement(True, MIDI_CC_TYPE, MIDI_CHANNEL, number)

    def _add_slider(self, number):
        return EncoderElement(MIDI_CC_TYPE, MIDI_CHANNEL, number, Live.MidiMap.MapMode.relative_smooth_two_compliment)

    def _force_device_on_state(self):
        try:
            param = self._device_parameters._device_on_param
            if liveobj_valid(param):
                self._send_midi((0xB0 | MIDI_CHANNEL, 22, 127 if param.value > 0.5 else 0))
            else:
                self._send_midi((0xB0 | MIDI_CHANNEL, 22, 0))
        except Exception as e:
            print(f"_force_device_on_state: {e}")

    def disconnect(self):
        try:
            _instances.remove(self)
        except ValueError:
            pass
        super(param8, self).disconnect()
