"""Confirm ATEM display commands before treating an upload as successful."""

from datetime import datetime, timezone


class DisplayConfirmation:
    def __init__(self, connection, dsk_index, player_index, slot_index,
                 fill_source, key_source, on_air):
        self.connection = connection
        self.dsk_index = dsk_index
        self.player_index = player_index
        self.slot_index = slot_index
        self.fill_source = fill_source
        self.key_source = key_source
        self.on_air = bool(on_air)
        self.commands_sent = False
        self.response_received = False
        self.before = None
        self.observed_at = ""
        self.callback_id = connection.on("change:time", self.time_response)

    def close(self):
        self.connection.off("change:time", self.callback_id)

    def snapshot(self):
        mixer = self.connection.mixerstate
        state = mixer.get("dkey-state", {}).get(self.dsk_index)
        base = mixer.get("dkey-properties-base", {}).get(self.dsk_index)
        player = mixer.get("mediaplayer-selected", {}).get(self.player_index)
        return {
            "on_air": None if state is None else state.on_air,
            "fill_source": None if base is None else base.fill_source,
            "key_source": None if base is None else base.key_source,
            "media_player_type": None if player is None else player.source_type,
            "media_player_slot": None if player is None else player.slot + 1,
        }

    def send(self):
        from pyatem.command import (
            DkeyOnairCommand, DkeySetFillCommand, DkeySetKeyCommand,
            MediaplayerSelectCommand, TimeRequestCommand,
        )
        self.before = self.snapshot()
        self.response_received = False
        self.commands_sent = True
        # A time reply keeps the process alive until ATEM has responded to this
        # command packet, even when the requested display state is unchanged.
        self.connection.send_commands([
            MediaplayerSelectCommand(self.player_index, still=self.slot_index),
            DkeySetFillCommand(self.dsk_index, self.fill_source),
            DkeySetKeyCommand(self.dsk_index, self.key_source),
            DkeyOnairCommand(self.dsk_index, self.on_air),
            TimeRequestCommand(),
        ])

    def time_response(self, field):
        if self.commands_sent:
            self.response_received = True
            self.observed_at = datetime.now(timezone.utc).isoformat()

    def confirmed(self):
        state = self.snapshot()
        return self.response_received and state == {
            "on_air": self.on_air,
            "fill_source": self.fill_source,
            "key_source": self.key_source,
            "media_player_type": 1,
            "media_player_slot": self.slot_index + 1,
        }

    def result(self):
        after = self.snapshot()
        return {
            "display_state_confirmed": bool(self.confirmed()),
            "dsk_requested_on_air": self.on_air,
            "dsk_on_air_before": (self.before or {}).get("on_air"),
            "dsk_on_air": after["on_air"],
            "display_state_before": self.before,
            "display_state_after": after,
            "display_state_observed_at": self.observed_at,
        }
