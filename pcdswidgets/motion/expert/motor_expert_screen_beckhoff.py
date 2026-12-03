"""Module for MotorExpertScreenBeckhoff"""
# Originally generated from jinja template ui_main_widget.j2
# This file can be safely edited to change the runtime behavior of the widget.

from pydm.widgets.label import PyDMLabel

from pcdswidgets.builder.designer_options import DesignerOptions
from pcdswidgets.builder.icon_options import IconOptions
from pcdswidgets.generated.motion.expert.motor_expert_screen_beckhoff_base import MotorExpertScreenBeckhoffBase

# Operator-facing labels for the eEnableMode enum, in PLC enum-value order
# (E_StageEnableMode: 0 = ALWAYS, 1 = NEVER, 2 = DURING_MOTION):
#   ALWAYS        -> "Holding Current On"  (axis stays energized)
#   NEVER         -> "Never"               (other cases)
#   DURING_MOTION -> "Holding Current Off" (energized only while moving)
# The index position is preserved, so the integer written to / read back from
# the PV is unchanged -- only the text shown to the operator is aliased. This
# lets us present friendly names without the IOC record having to define them.
ENABLE_MODE_ALIASES = ("Holding Current On", "Never", "Holding Current Off")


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
        """Display friendly labels for the eEnableMode enum, client-side.

        The PV's own enum values and ordering are left untouched; we only swap
        the strings shown by position. Because PyDMEnumComboBox reads/writes by
        index (== the PV's integer value), relabeling in place keeps both the
        setpoint writes and the readback correct even though the IOC record does
        not define these names.
        """
        combo = self.enableMode_set
        original_set_items = combo.set_items

        def set_items(enums):
            if enums and len(enums) == len(ENABLE_MODE_ALIASES):
                enums = ENABLE_MODE_ALIASES
            original_set_items(enums)

        combo.set_items = set_items

        label = self.enableMode_rbv

        def enum_strings_changed(new_enum_strings):
            if new_enum_strings and len(new_enum_strings) == len(ENABLE_MODE_ALIASES):
                new_enum_strings = ENABLE_MODE_ALIASES
            PyDMLabel.enum_strings_changed(label, new_enum_strings)

        label.enum_strings_changed = enum_strings_changed
