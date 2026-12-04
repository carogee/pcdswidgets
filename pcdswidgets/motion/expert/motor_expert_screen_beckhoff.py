"""Module for MotorExpertScreenBeckhoff"""
# Originally generated from jinja template ui_main_widget.j2
# This file can be safely edited to change the runtime behavior of the widget.

from pcdswidgets.builder.designer_options import DesignerOptions
from pcdswidgets.builder.icon_options import IconOptions
from pcdswidgets.generated.motion.expert.motor_expert_screen_beckhoff_base import MotorExpertScreenBeckhoffBase

# Operator-facing labels for the eEnableMode enum, in PLC enum-value order
# (E_StageEnableMode: 0 = ALWAYS, 1 = NEVER, 2 = DURING_MOTION):
#   ALWAYS        -> "Holding Current On"  (axis stays energized)
#   NEVER         -> "Never"               (other cases)
#   DURING_MOTION -> "Holding Current Off" (energized only while moving)
# Used by the readback, which still shows "Never" if the PV genuinely reads it.
ENABLE_MODE_ALIASES = ("Holding Current On", "Never", "Holding Current Off")

# Operator-selectable setpoint options, each paired with its PLC enum value.
# NEVER (1) is deliberately omitted from the dropdown. A PyDMEnumComboBox
# normally writes/reads the item's *position*, so with the middle option gone
# we remap position <-> PLC value to keep ALWAYS (0) and DURING_MOTION (2)
# correct.
ENABLE_MODE_SETPOINT_CHOICES = (
    ("Holding Current On", 0),   # ALWAYS
    ("Holding Current Off", 2),  # DURING_MOTION
)


class MotorExpertScreenBeckhoff(MotorExpertScreenBeckhoffBase):
    designer_options = DesignerOptions(
        group="ECS Motion Expert",
        is_container=False,
        icon=IconOptions.NONE,
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._install_enable_mode_aliases()

    def _install_enable_mode_aliases(self):
        """Present friendly eEnableMode names client-side, and drop NEVER.

        The PV's own enum values/ordering are untouched. The setpoint combo is
        reduced to the two selectable options (NEVER omitted) with an explicit
        index <-> PLC-value map so writes and the reflected selection stay
        correct even though the combo is no longer position-indexed. The
        readback label is driven straight off the integer value, so it still
        shows "Never" if the PV genuinely reads NEVER.
        """
        combo = self.enableMode_set
        labels = [text for text, _ in ENABLE_MODE_SETPOINT_CHOICES]
        combo_to_pv = [value for _, value in ENABLE_MODE_SETPOINT_CHOICES]
        pv_to_combo = {value: i for i, (_, value) in enumerate(ENABLE_MODE_SETPOINT_CHOICES)}
        original_set_items = combo.set_items

        def set_items(_enums):
            # Ignore the PV's enum strings; always show just our filtered list.
            original_set_items(labels)

        combo.set_items = set_items
        set_items(None)  # populate now so NEVER never appears, even pre-connect

        # Writing: a user picking option N must write its PLC value, not N.
        try:
            combo.activated[int].disconnect()
        except (TypeError, RuntimeError):
            pass

        def on_activated(index):
            if 0 <= index < len(combo_to_pv):
                combo.send_value_signal.emit(combo_to_pv[index])

        combo.activated[int].connect(on_activated)
        self._enable_mode_activated = on_activated  # keep a strong reference

        # Reading back: select the option matching the PV value (blank if the
        # value is NEVER or otherwise not offered).
        original_combo_value_changed = combo.value_changed

        def combo_value_changed(new_value):
            original_combo_value_changed(new_value)
            try:
                value = int(new_value)
            except (TypeError, ValueError):
                return
            combo.setCurrentIndex(pv_to_combo.get(value, -1))

        combo.value_changed = combo_value_changed

        # Readback label: map the integer enum value straight to the alias so the
        # readback shows the same words as the setpoint. Driving this off the
        # value (not the PV's enum strings) means it works even if
        # eEnableMode_RBV is a plain integer that carries no enum strings --
        # which would otherwise leave the label showing a bare number.
        # value_changed is re-invoked on every value/enum-strings update, so
        # the alias always has the final say on the displayed text.
        label = self.enableMode_rbv
        original_value_changed = label.value_changed

        def value_changed(new_value):
            original_value_changed(new_value)
            try:
                index = int(new_value)
            except (TypeError, ValueError):
                return
            if 0 <= index < len(ENABLE_MODE_ALIASES):
                label.setText(ENABLE_MODE_ALIASES[index])

        label.value_changed = value_changed
