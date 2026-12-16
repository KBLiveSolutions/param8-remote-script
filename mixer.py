#Embedded file name: /Users/versonator/Jenkins/live/output/Live/mac_64_static/Release/python-bundle/MIDI Remote Scripts/Akai_Force_MPC/mixer.py
from __future__ import absolute_import, print_function, unicode_literals
from functools import partial
from future.moves.itertools import zip_longest
from ableton.v2.base import clamp, listens, sign, liveobj_valid, forward_property
from ableton.v2.control_surface.components import MixerComponent as MixerComponentBase
from ableton.v2.control_surface.control import SendValueEncoderControl, ButtonControl, SendValueControl, ToggleButtonControl, EncoderControl
from .control import SendReceiveValueControl
# from .elements import MAX_NUM_SENDS


PARAM_NAME = 0
PARAM_VALUE = 1
BANK_NAME = 2
DEVICE_NAME = 3
MAX_NUM_SENDS = 4
PARAM_QUANTIZED = 0x1F

class MixerComponent(MixerComponentBase):
    Master_Volume = SendReceiveValueControl()
    Groove = SendReceiveValueControl()
    Cue_Volume = SendReceiveValueControl()
    Track_Volume = SendReceiveValueControl()
    Track_Pan = SendReceiveValueControl()
    Selected_Parameter = SendReceiveValueControl()
    Song_Position = SendReceiveValueControl()
    Capture = ButtonControl()
    next_track_button = ButtonControl()
    prev_track_button = ButtonControl()
    Send_A = SendReceiveValueControl()
    Send_B = SendReceiveValueControl()
    Send_C = SendReceiveValueControl()
    Send_D = SendReceiveValueControl()
    Send_E = SendReceiveValueControl()
    Send_F = SendReceiveValueControl()
    Send_G = SendReceiveValueControl()
    Send_H = SendReceiveValueControl()
    Send_I = SendReceiveValueControl()
    Send_J = SendReceiveValueControl()
    Send_K = SendReceiveValueControl()
    Send_L = SendReceiveValueControl()
    tempo = SendReceiveValueControl()
    scene_select = SendReceiveValueControl()
    track_select = SendReceiveValueControl()
    loop_position = SendReceiveValueControl()
    loop_length = SendReceiveValueControl()
    cue_jump = SendReceiveValueControl()
    horiz_zoom = SendReceiveValueControl()
    Mute = ToggleButtonControl(toggled_color='Mixer.ArmOn', untoggled_color='Mixer.ArmOff')
    Solo = ToggleButtonControl(toggled_color='Mixer.ArmOn', untoggled_color='Mixer.ArmOff')
    Record = ToggleButtonControl(toggled_color='Mixer.ArmOn', untoggled_color='Mixer.ArmOff')
    Play = ToggleButtonControl(toggled_color='Mixer.ArmOn', untoggled_color='Mixer.ArmOff')
    Loop = ToggleButtonControl(toggled_color='Mixer.ArmOn', untoggled_color='Mixer.ArmOff')
    Launch_Scene = ButtonControl()
    Default = ButtonControl()
    Metronome = ToggleButtonControl(toggled_color='Mixer.ArmOn', untoggled_color='Mixer.ArmOff')

    def process_relative_encoder(self, current_value, encoder_value, sensitivity=1, min_val=0.0, max_val=1.0):
        """
        Traite les valeurs d'un encodeur relatif en mode relative_smooth_two_compliment
        
        Args:
            current_value: Valeur actuelle du paramètre (0.0-1.0)
            encoder_value: Valeur MIDI de l'encodeur (1-63 horaire, 127-65 anti-horaire)
            sensitivity: Facteur de sensibilité (par défaut 0.01)
            min_val: Valeur minimale (par défaut 0.0)
            max_val: Valeur maximale (par défaut 1.0)
        
        Returns:
            Nouvelle valeur clampée entre min_val et max_val
        """
        # Conversion en mode two's complement
        if encoder_value <= 64:
            # Rotation horaire : 1, 2, 3... = +1, +2, +3...
            increment = encoder_value * sensitivity
        else:
            # Rotation anti-horaire : 127, 126, 125... = -1, -2, -3...
            increment = (encoder_value - 128) * sensitivity
        
        new_value = clamp(current_value + increment, min_val, max_val)
        return new_value
    
    def __init__(self, *a, **k):
        self._parent = None
        self._selected_track = None
        self._sync_callback = None
        self._last_sync_beat = -1
        self._display_track_idx = 0

        super(MixerComponent, self).__init__(*a, **k)
        self.on_cue_volume_changed.subject = self.song.master_track.mixer_device.cue_volume
        self.on_master_volume_changed.subject = self.song.master_track.mixer_device.volume
        self._on_selected_scene_changed.subject = self.song.view
        self.on_tempo_changed.subject = self.song
        self.on_selected_parameter_changed.subject = self.song.view
        self._on_selected_track_changed.subject = self.song.view
        self._on_song_position_changed.subject = self.song
        self._on_playing_state_changed.subject = self.song
        self._on_record_mode_changed.subject = self.song
        self._on_back_to_arranger_changed.subject = self.song
        self._on_session_record_changed.subject = self.song
        self._on_loop_changed.subject = self.song
        self._on_metronome_changed.subject = self.song
        self._on_can_capture_midi_changed.subject = self.song
        self._on_re_enable_automation_enabled_changed.subject = self.song
        self._on_groove_changed.subject = self.song
        
        # self.update_component()

    @listens('can_capture_midi')
    def _on_can_capture_midi_changed(self):
        self._send_button_led(29, self.song.can_capture_midi)

    @listens('is_playing')
    def _on_playing_state_changed(self):
        self.Play.is_toggled = self.song.is_playing

    @listens('record_mode')
    def _on_record_mode_changed(self):
        self._send_button_led(14, self.song.record_mode)

    @listens('back_to_arranger')
    def _on_back_to_arranger_changed(self):
        self._send_button_led(13, self.song.back_to_arranger)

    @listens('session_record')
    def _on_session_record_changed(self):
        self._send_button_led(22, self.song.session_record)

    @listens('loop')
    def _on_loop_changed(self):
        self.Loop.is_toggled = self.song.loop

    @listens('groove_amount')
    def _on_groove_changed(self):
        norm_val = self.song.groove_amount / 1.3 * 127
        self.Groove.value = norm_val
        self._try_send_fn_display(63, f"{self.song.groove_amount * 100:.0f}%", norm_val)

    @listens('metronome')
    def _on_metronome_changed(self):
        self.Metronome.is_toggled = self.song.metronome

    @listens('re_enable_automation_enabled')
    def _on_re_enable_automation_enabled_changed(self):
        self._send_button_led(8, self.song.re_enable_automation_enabled)

    @listens('current_song_time')
    def _on_song_position_changed(self):
        try:
            sig_num = self.song.signature_numerator
            sig_den = self.song.signature_denominator
            beat = int(self.song.current_song_time * sig_num * (4.0 / sig_den))
            if beat != self._last_sync_beat:
                self._last_sync_beat = beat
                if self._sync_callback is not None:
                    self._sync_callback()
        except Exception as e:
            print(f"_on_song_position_changed sync error: {e}")

        song_length = self.song.song_length
        if song_length > 0:
            ratio = self.song.current_song_time / song_length
            bt = self.song.get_current_beats_song_time()
            self._try_send_fn_display(46, f"{bt.bars}.{bt.beats}.{bt.sub_division}", ratio * 127)

    @listens('selected_parameter')
    def on_selected_parameter_changed(self):
        selected_param = self.song.view.selected_parameter
        if liveobj_valid(selected_param):
            r = selected_param.max - selected_param.min
            cc_val = (selected_param.value - selected_param.min) / r * 127 if r > 0 else 0
            self._try_send_fn_display(47, selected_param.str_for_value(selected_param.value), cc_val, name=selected_param.name)
            self.on_parameter_changed.subject = selected_param
            try:
                items = list(selected_param.value_items)
                num_q = min(len(items), 127) if len(items) >= 2 else 0
            except (RuntimeError, AttributeError):
                num_q = 0
            self._try_send_fn_quantized(47, num_q)
        else:
            self._try_send_fn_quantized(47, 0)
            self._try_send_fn_display(47, "", name="Sel. Param.")

    @listens('value')
    def on_parameter_changed(self):
        selected_param = self.song.view.selected_parameter
        if liveobj_valid(selected_param):
            r = selected_param.max - selected_param.min
            cc_val = (selected_param.value - selected_param.min) / r * 127 if r > 0 else 0
            self._try_send_fn_display(47, selected_param.str_for_value(selected_param.value), cc_val)

    @Capture.pressed
    def on_Capture_pressed(self, button):
        if self.song.can_capture_midi:
            self.song.capture_midi()
            print("Capture MIDI triggered")
        else:
            print("Capture MIDI not available")
            
    @Groove.value
    def on_Groove_changed(self, value, button):
        self.song.groove_amount = self.process_relative_encoder(
            self.song.groove_amount, value, sensitivity=0.005, min_val=0.0, max_val=1.3)
        # norm_val = self.song.groove_amount / 1.3 * 127
        # self._try_send_fn_display(63, f"{self.song.groove_amount * 100:.1f}%", norm_val)
        
    @Selected_Parameter.value
    def on_Selected_Parameter_changed(self, value, button):
        selected_param = self.song.view.selected_parameter
        if liveobj_valid(selected_param):
            current_value = selected_param.value
            if selected_param.is_quantized:
                sensitivity = 1
            else:
                sensitivity = (selected_param.max - selected_param.min) / 127.0
            value = self.process_relative_encoder(current_value, value, sensitivity=sensitivity, min_val=selected_param.min, max_val=selected_param.max)
            self._parent._undo_grouper.touch()
            selected_param.value = value
    
    @Song_Position.value
    def on_Song_Position_changed(self, value, button):
        current_pos = self.song.current_song_time
        if value <= 64:
            delta = value * 4
        else:
            delta = (value - 128) * 4
        new_pos = max(0, current_pos + delta)
        self.song.current_song_time = new_pos
    
    def set_control_names(self):
        self.send_display(PARAM_NAME, 0, "Master Vol.")
        self.send_display(PARAM_NAME, 1, "Cue Vol.")
        self.send_display(PARAM_NAME, 4, "Volume")
        self.send_display(PARAM_NAME, 5, "Pan")
        self.send_display(PARAM_NAME, 7, "Sel. Param.")

    def set_parent(self, parent):
        """Permet de définir le parent pour envoyer des messages"""
        self._parent = parent

    def set_sync_callback(self, cb):
        self._sync_callback = cb

    @listens("selected_track")
    def _on_selected_track_changed(self):
        if not getattr(self._parent, '_device_lock_enabled', False):
            return
        selected_track = self.song.view.selected_track
        tracks = list(self.song.visible_tracks) + list(self.song.return_tracks) + [self.song.master_track]
        t_idx = next((i for i, t in enumerate(tracks) if t == selected_track), 0)
        self._display_track_idx = t_idx
        self._try_send_fn_display(76, selected_track.name, t_idx / max(len(tracks) - 1, 1) * 127)
        self._update_selected_strip()

    def _update_selected_strip(self):
        """Met à jour la channel strip pour la piste sélectionnée"""
        if not getattr(self._parent, '_device_lock_enabled', False):
            selected_track = self._get_display_track()
        else:
            selected_track = self.song.view.selected_track
        
        if selected_track != self._selected_track:
            # Déconnecter l'ancienne piste
            if self._selected_track:
                self._disconnect_track_listeners()
            
            # Connecter la nouvelle piste
            self._selected_track = selected_track
            if self._selected_track:
                self._connect_track_listeners()
                print(f"Channel strip assigned to: {self._selected_track.name}")
            if self._parent is not None:
                selected_track_index = list(self.song.tracks).index(selected_track) if selected_track in self.song.tracks else -1
                # if selected_track_index-1 < 0:
                #     self._parent.send_display(PARAM_NAME, 0+8, "---")
                # elif selected_track_index + 1 >= len(self.song.tracks):
                #     self._parent.send_display(PARAM_NAME, 1+8, "---")
                # self._parent.send_display(PARAM_NAME, 0+8, "Track -")
                # self._parent.send_display(PARAM_NAME, 1+8, "Track +")

    def _connect_track_listeners(self):
        """Connecte les listeners pour la piste sélectionnée"""
        print("Connecting track listeners")
        if self._selected_track and hasattr(self._selected_track, 'mixer_device'):
            self.on_track_volume_changed.subject = self._selected_track.mixer_device.volume
            self.on_track_pan_changed.subject = self._selected_track.mixer_device.panning
            self.on_selected_device_changed.subject = self._selected_track.view
            is_master = (self._selected_track == self.song.master_track)
            self._on_track_mute_changed.subject = None if is_master else self._selected_track
            self._on_track_solo_changed.subject = None if is_master else self._selected_track
            self._on_track_arm_changed.subject = self._selected_track if self._selected_track.can_be_armed else None

            self.on_track_volume_changed()
            self.on_track_pan_changed()
            self._on_track_mute_changed()
            self._on_track_solo_changed()
            self._on_track_arm_changed()
            self._update_fn_sends()

    def _disconnect_track_listeners(self):
        """Déconnecte les listeners de l'ancienne piste"""
        self.on_track_volume_changed.subject = None
        self.on_track_pan_changed.subject = None
        self._on_track_mute_changed.subject = None
        self._on_track_solo_changed.subject = None
        self._on_track_arm_changed.subject = None

    def _get_display_track(self):
        tracks = self._all_navigable_tracks()
        if not tracks:
            return self.song.view.selected_track
        self._display_track_idx = max(0, min(len(tracks) - 1, self._display_track_idx))
        return tracks[self._display_track_idx]

    def _sync_display_track_to_selection(self):
        selected = self.song.view.selected_track
        tracks = self._all_navigable_tracks()
        self._display_track_idx = next((i for i, t in enumerate(tracks) if t == selected), 0)

    def _scroll_display_track(self, delta):
        tracks = self._all_navigable_tracks()
        if not tracks:
            return
        self._display_track_idx = max(0, min(len(tracks) - 1, self._display_track_idx + delta))
        track = tracks[self._display_track_idx]
        self._try_send_fn_display(76, track.name, self._display_track_idx / max(len(tracks) - 1, 1) * 127)
        if self._parent is not None:
            self._parent._send_track_name()
        self._selected_track = None
        self._update_selected_strip()

    @listens('mute')
    def _on_track_mute_changed(self):
        if self._selected_track and self._selected_track != self.song.master_track:
            self.Mute.is_toggled = self._selected_track.mute

    @listens('solo')
    def _on_track_solo_changed(self):
        if self._selected_track and self._selected_track != self.song.master_track:
            self.Solo.is_toggled = self._selected_track.solo

    @listens('arm')
    def _on_track_arm_changed(self):
        if self._selected_track and self._selected_track.can_be_armed:
            self.Record.is_toggled = self._selected_track.arm

    @listens("selected_device")
    def on_selected_device_changed(self):
        print("Selected device changed")

    def _all_navigable_tracks(self):
        return list(self.song.visible_tracks) + list(self.song.return_tracks) + [self.song.master_track]

    @next_track_button.released_immediately
    def on_next_track_button_pressed(self, button):
        if not getattr(self._parent, '_device_lock_enabled', False):
            self._scroll_display_track(1)
        else:
            tracks = self._all_navigable_tracks()
            selected = self.song.view.selected_track
            current_index = next((i for i, t in enumerate(tracks) if t == selected), 0)
            self.song.view.selected_track = tracks[(current_index + 1) % len(tracks)]
            print(f"Selected track: {self.song.view.selected_track.name}")

    @prev_track_button.released_immediately
    def on_prev_track_button_pressed(self, button):
        if not getattr(self._parent, '_device_lock_enabled', False):
            self._scroll_display_track(-1)
        else:
            tracks = self._all_navigable_tracks()
            selected = self.song.view.selected_track
            current_index = next((i for i, t in enumerate(tracks) if t == selected), 0)
            self.song.view.selected_track = tracks[(current_index - 1) % len(tracks)]
            print(f"Selected track: {self.song.view.selected_track.name}")

    @next_track_button.pressed_delayed
    def on_next_track_button_pressed_delayed(self, button):
        tracks = self._all_navigable_tracks()
        selected = self.song.view.selected_track
        current_index = next((i for i, t in enumerate(tracks) if t == selected), 0)
        if hasattr(tracks[current_index], 'is_foldable') and tracks[current_index].is_foldable and tracks[current_index].view.is_collapsed:
            tracks[current_index].view.is_collapsed = False
            print(f"Track {tracks[current_index].name} expanded")

    @prev_track_button.pressed_delayed
    def on_prev_track_button_pressed_delayed(self, button):
        tracks = self._all_navigable_tracks()
        selected = self.song.view.selected_track
        current_index = next((i for i, t in enumerate(tracks) if t == selected), 0)
        if hasattr(tracks[current_index], 'is_foldable') and tracks[current_index].is_foldable and not tracks[current_index].view.is_collapsed:
            tracks[current_index].view.is_collapsed = True
            print(f"Track {tracks[current_index].name} collapsed")

    @Cue_Volume.value
    def on_Cue_Volume_changed(self, value, button):
        p = self.song.master_track.mixer_device.cue_volume
        value = self.process_relative_encoder(p.value, value, sensitivity=0.01)
        self._parent._undo_grouper.touch()
        p.value = value

    @Master_Volume.value
    def on_Master_Volume_changed(self, value, button):
        v = self.song.master_track.mixer_device.volume
        value = self.process_relative_encoder(v.value, value, sensitivity=0.01, min_val=v.min, max_val=v.max)
        self._parent._undo_grouper.touch()
        v.value = value

    @Send_A.value
    def on_Send_A_changed(self, v, _): self._handle_send(0, v)
    @Send_B.value
    def on_Send_B_changed(self, v, _): self._handle_send(1, v)
    @Send_C.value
    def on_Send_C_changed(self, v, _): self._handle_send(2, v)
    @Send_D.value
    def on_Send_D_changed(self, v, _): self._handle_send(3, v)
    @Send_E.value
    def on_Send_E_changed(self, v, _): self._handle_send(4, v)
    @Send_F.value
    def on_Send_F_changed(self, v, _): self._handle_send(5, v)
    @Send_G.value
    def on_Send_G_changed(self, v, _): self._handle_send(6, v)
    @Send_H.value
    def on_Send_H_changed(self, v, _): self._handle_send(7, v)
    @Send_I.value
    def on_Send_I_changed(self, v, _): self._handle_send(8, v)
    @Send_J.value
    def on_Send_J_changed(self, v, _): self._handle_send(9, v)
    @Send_K.value
    def on_Send_K_changed(self, v, _): self._handle_send(10, v)
    @Send_L.value
    def on_Send_L_changed(self, v, _): self._handle_send(11, v)

    def _handle_send(self, idx, value):
        t = self._selected_track
        if not liveobj_valid(t) or not hasattr(t, 'mixer_device'):
            return
        sends = t.mixer_device.sends
        if idx >= len(sends):
            return
        v = sends[idx]
        self._parent._undo_grouper.touch()
        v.value = self.process_relative_encoder(v.value, value, sensitivity=0.01, min_val=v.min, max_val=v.max)
        r = v.max - v.min
        norm_val = (v.value - v.min) / r * 127 if r > 0 else 0
        self._try_send_fn_display(64 + idx, v.str_for_value(v.value), norm_val)

    @Track_Volume.value
    def on_Track_Volume_changed(self, value, button):
        if self._selected_track and hasattr(self._selected_track, 'mixer_device'):
            v = self._selected_track.mixer_device.volume
            self._parent._undo_grouper.touch()
            v.value = self.process_relative_encoder(v.value, value, sensitivity=0.01)

    @Track_Pan.value
    def on_Track_Pan_changed(self, value, button):
        if self._selected_track and hasattr(self._selected_track, 'mixer_device'):
            p = self._selected_track.mixer_device.panning
            self._parent._undo_grouper.touch()
            p.value = self.process_relative_encoder(p.value, value, sensitivity=0.015, min_val=-1.0, max_val=1.0)

    @tempo.value
    def on_Tempo_changed(self, value, button):
        self.song.tempo = self.process_relative_encoder(self.song.tempo, value, sensitivity=1, min_val=20.0, max_val=300.0)

    @scene_select.value
    def on_Scene_Select_changed(self, value, button):
        scenes = self.song.scenes
        if not scenes:
            return
        current_index = list(scenes).index(self.song.view.selected_scene)
        if value <= 64:
            delta = 1
        else:
            delta = -1
        new_index = clamp(current_index + delta, 0, len(scenes) - 1)
        self.song.view.selected_scene = scenes[new_index]

    @cue_jump.value
    def on_Cue_Jump_changed(self, value, button):
        t = self.song.current_song_time
        cues = sorted(self.song.cue_points, key=lambda c: c.time)
        if not cues:
            return
        if value <= 64:
            nxt = next((c for c in cues if c.time > t + 0.01), cues[0])
        else:
            nxt = next((c for c in reversed(cues) if c.time < t - 0.01), cues[-1])
        self.song.current_song_time = nxt.time

    @horiz_zoom.value
    def on_Horiz_Zoom_changed(self, value, button):
        try:
            view = self.application.view
            if value <= 64:
                view.zoom_view(3, '', True)
            else:
                view.zoom_view(2, '', True)
        except Exception as e:
            print(f"horiz_zoom: {e}")

    @loop_position.value
    def on_Loop_Position_changed(self, value, button):
        bar = float(self.song.signature_numerator)
        delta = bar if value <= 64 else -bar
        self.song.loop_start = max(0.0, self.song.loop_start + delta)

    @loop_length.value
    def on_Loop_Length_changed(self, value, button):
        bar = float(self.song.signature_numerator)
        delta = bar if value <= 64 else -bar
        self.song.loop_length = max(bar, self.song.loop_length + delta)

    @track_select.value
    def on_Track_Select_changed(self, value, button):
        tracks = list(self.song.visible_tracks) + list(self.song.return_tracks) + [self.song.master_track]
        if not tracks:
            return
        current_index = next((i for i, t in enumerate(tracks) if t == self.song.view.selected_track), 0)
        if value <= 64:
            delta = 1
        else:
            delta = -1
        new_index = clamp(current_index + delta, 0, len(tracks) - 1)
        self.song.view.selected_track = tracks[new_index]
    
    @Mute.toggled
    def on_Mute_toggled(self, is_toggled, button):
        if self._selected_track:
            self._selected_track.mute = is_toggled
            print(f"Track Mute: {self._selected_track.name} = {is_toggled}")
    @Solo.toggled
    def on_Solo_toggled(self, is_toggled, button):
        if self._selected_track:
            self._selected_track.solo = is_toggled
            print(f"Track Solo: {self._selected_track.name} = {is_toggled}")
    @Record.toggled
    def on_Record_toggled(self, is_toggled, button):
        if self._selected_track:
            self._selected_track.arm = is_toggled
            print(f"Track Record Arm: {self._selected_track.name} = {is_toggled}")
    @Play.toggled
    def on_Play_toggled(self, is_toggled, button):
        self.song.is_playing = is_toggled
        print(f"Song Play: {is_toggled}")
    @Loop.toggled
    def on_Loop_toggled(self, is_toggled, button):
        self.song.loop = is_toggled
        print(f"Song Loop: {is_toggled}")
    @Launch_Scene.pressed
    def on_Launch_Scene_pressed(self, button):
        scene = self.song.view.selected_scene
        if liveobj_valid(scene):
            scene.fire()
            print(f"Scene launched: {scene.name}")
    @Default.pressed
    def on_Default_pressed(self, button):
        selected_param = self.song.view.selected_parameter
        if liveobj_valid(selected_param):
            default_value = selected_param.default_value
            selected_param.value = default_value
            self.send_display(PARAM_VALUE, 7, selected_param.str_for_value(default_value))
            print(f"Parameter reset to default: {selected_param.name} = {selected_param.str_for_value(default_value)}")

    @Metronome.toggled
    def on_Metronome_toggled(self, is_toggled, button):
        self.song.metronome = is_toggled
        print(f"Metronome: {is_toggled}")

    @listens(u'value')
    def on_track_volume_changed(self):
        if self._selected_track and hasattr(self._selected_track, 'mixer_device'):
            v = self._selected_track.mixer_device.volume
            self._try_send_fn_display(44, v.str_for_value(v.value), v.value * 127)

    @listens(u'value')
    def on_track_pan_changed(self):
        if self._selected_track and hasattr(self._selected_track, 'mixer_device'):
            p = self._selected_track.mixer_device.panning
            self._try_send_fn_display(45, p.str_for_value(p.value), (p.value + 1.0) * 63.5)

    @listens(u'tempo')
    def on_tempo_changed(self):
        t = self.song.tempo
        self._try_send_fn_display(42, f"{t:.2f} BPM", (t - 20.0) / (300.0 - 20.0) * 127)

    @listens(u'selected_scene')
    def _on_selected_scene_changed(self):
        scene = self.song.view.selected_scene
        if liveobj_valid(scene):
            scenes = list(self.song.scenes)
            idx = scenes.index(scene)
            name = scene.name if scene.name else f"Scene {idx + 1}"
            self._try_send_fn_display(43, name, idx / max(len(scenes) - 1, 1) * 127)

    @listens(u'value')
    def on_cue_volume_changed(self):
        v = self.song.master_track.mixer_device.cue_volume
        self._try_send_fn_display(41, v.str_for_value(v.value), v.value * 127)

    @listens(u'value')
    def on_master_volume_changed(self):
        v = self.song.master_track.mixer_device.volume
        self._try_send_fn_display(40, v.str_for_value(v.value), v.value * 127)

    def send_display(self, param_type, param_index, value):
        if self._parent:
            self._parent.send_display(param_type, param_index, value)
            print(f"Display sent: {param_type}, {param_index}, {value}")

    def _send_button_led(self, fn_id, state):
        if self._parent:
            self._parent._send_midi((0xB0 | 7, fn_id & 0x7F, 127 if state else 0))

    def _try_send_fn_display(self, fn_id, v_str, cc_val=None, name=None):
        fn_map = getattr(self._parent, '_fn_fader_map', None) if self._parent else None
        if fn_map is None:
            return
        fader_idx = fn_map.get(fn_id)
        if fader_idx is not None:
            if name is not None:
                self.send_display(PARAM_NAME, fader_idx, name)
            self.send_display(PARAM_VALUE, fader_idx, v_str)
            if cc_val is not None and self._parent:
                self._parent._send_midi((0xB0 | 7, fn_id & 0x7F, min(max(int(cc_val), 0), 127)))

    def _try_send_fn_quantized(self, fn_id, num_items):
        fn_map = getattr(self._parent, '_fn_fader_map', None) if self._parent else None
        if fn_map is None:
            return
        fader_idx = fn_map.get(fn_id)
        if fader_idx is not None and self._parent:
            self._parent.send_display(PARAM_QUANTIZED, fader_idx, "", min(num_items, 127))

    def get_snapshotable_params(self):
        params = [None] * 8
        params[0] = self.song.master_track.mixer_device.volume
        params[1] = self.song.master_track.mixer_device.cue_volume
        if self._selected_track and hasattr(self._selected_track, 'mixer_device'):
            params[4] = self._selected_track.mixer_device.volume
            params[5] = self._selected_track.mixer_device.panning
        params[7] = self.song.view.selected_parameter if liveobj_valid(self.song.view.selected_parameter) else None
        return params

    def _update_fn_sends(self):
        fn_map = getattr(self._parent, '_fn_fader_map', None) if self._parent else None
        if fn_map is None:
            return
        t = self._selected_track
        if not liveobj_valid(t) or not hasattr(t, 'mixer_device'):
            return
        sends = t.mixer_device.sends
        for send_idx in range(12):
            fn_id = 64 + send_idx
            if fn_id not in fn_map:
                continue
            if send_idx >= len(sends):
                continue
            v = sends[send_idx]
            r = v.max - v.min
            cc_val = (v.value - v.min) / r * 127 if r > 0 else 0
            self._try_send_fn_display(fn_id, v.str_for_value(v.value), cc_val)

    def update_component(self):
        self._update_selected_strip()
        self.on_cue_volume_changed()
        self.on_master_volume_changed()
        self.on_tempo_changed()
        self._on_selected_scene_changed()
        self.on_track_volume_changed()
        self.on_selected_parameter_changed()
        self.on_track_pan_changed()
        self._on_playing_state_changed()
        self._on_record_mode_changed()
        self._on_back_to_arranger_changed()
        self._on_session_record_changed()
        self._on_loop_changed()
        self._on_metronome_changed()
        self._on_can_capture_midi_changed()
        self._on_re_enable_automation_enabled_changed()
        self._on_selected_track_changed()
        self._update_fn_sends()
        self.force_update_buttons()

    def force_update_buttons(self):
        """Force resend all toggle button states via raw MIDI, bypassing last_sent cache."""
        try:
            song = self.song
            self._send_button_led(50, song.metronome)
            self._send_button_led(52, song.is_playing)
            self._send_button_led(56, song.loop)
            t = self._selected_track
            if liveobj_valid(t) and t != song.master_track:
                self._send_button_led(54, t.mute)
                self._send_button_led(55, t.solo)
                if hasattr(t, 'can_be_armed') and t.can_be_armed:
                    self._send_button_led(51, t.arm)
        except Exception as e:
            print(f"force_update_buttons: {e}")

    def _send_all_value_displays(self):
        print("=== _send_all_value_displays called ===")
        self.send_display(PARAM_VALUE, 0, self.song.master_track.mixer_device.volume.str_for_value(
            self.song.master_track.mixer_device.volume.value))
        self.send_display(PARAM_VALUE, 1, self.song.master_track.mixer_device.cue_volume.str_for_value(
            self.song.master_track.mixer_device.cue_volume.value))
        self.send_display(PARAM_VALUE, 2, f"{self.song.tempo:.2f} BPM")
        scene = self.song.view.selected_scene
        if liveobj_valid(scene):
            scenes = list(self.song.scenes)
            idx = scenes.index(scene)
            self.send_display(PARAM_VALUE, 3, scene.name if scene.name else f"Scene {idx + 1}")
        if self._selected_track and hasattr(self._selected_track, 'mixer_device'):
            self.send_display(PARAM_VALUE, 4, self._selected_track.mixer_device.volume.str_for_value(
                self._selected_track.mixer_device.volume.value))
            self.send_display(PARAM_VALUE, 5, self._selected_track.mixer_device.panning.str_for_value(
                self._selected_track.mixer_device.panning.value))
        bt = self.song.get_current_beats_song_time()
        self.send_display(PARAM_VALUE, 6, f"{bt.bars}.{bt.beats}.{bt.sub_division}")
        selected_param = self.song.view.selected_parameter
        if liveobj_valid(selected_param):
            self.send_display(PARAM_VALUE, 7, selected_param.str_for_value(selected_param.value))

