"""Module for StateMoverExpert.

The ``.ui``-backed state mover expert screen: it loads
``pcdswidgets/ui/motion/expert/state_mover_expert.ui`` (via the generated
:class:`StateMoverExpertBase`) for the base layout -- title, State Control and
Status -- and then modifies it in Python:

* the Status readbacks (busy / done / error / error_id / message) are swapped for
  the colored alarm bars (``_BoolBar`` / ``_ErrorMessage``) shared with
  :class:`~pcdswidgets.motion.common.motor_state_mover_expanded.MotorStateMoverExpanded`;
* the Configured Positions area is rebuilt as a per-motor readback grid (one
  column per device token, e.g. m1/m2/m3) when a token list / state count is
  available (from the properties or the IOC's pytmc metadata);
* a tab strip is added below for the Diagnostics (per-motor MOVING/STATUS) and,
  for the PMPS variant, the PMPS controls.

The state-table discovery and the grid builders come from
:class:`~pcdswidgets.motion.common.motor_state_mover_expanded._StateMoverEngine`,
so this screen and the code-built expanded screen stay in sync.

Styling layers the IBM Carbon "Gray 10" theme (``stylesheets/carbon_gray10.qss``)
as the base look under the role/variant/state bar rules
(``motor_state_mover_expanded.qss``).
"""

from __future__ import annotations

import logging
from pathlib import Path

from qtpy import QtWidgets

import pcdswidgets
from pcdswidgets.builder.designer_options import DesignerOptions
from pcdswidgets.builder.icon_options import IconOptions
from pcdswidgets.generated.motion.expert.state_mover_expert_base import StateMoverExpertBase
from pcdswidgets.motion.common.motor_state_mover_expanded import (
    _MOTOR_TYPES,
    _bool_bar,
    _error_message,
    _StateMoverEngine,
    _stylesheet,
)

try:
    from qtpy.QtCore import pyqtProperty
except ImportError:  # PySide fallback
    from qtpy.QtCore import Property as pyqtProperty  # type: ignore

logger = logging.getLogger(__name__)

# IBM Carbon Gray 10 base theme, vendored next to the master stylesheet.
_CARBON_QSS = Path(pcdswidgets.__file__).parent / "stylesheets" / "carbon_gray10.qss"

# Status readbacks in state_mover_expert.ui and the bar they become. The error
# message is handled separately (it needs the error-flag channel).
_STATUS_BARS = (
    ("PyDMLabel_busy", "STATE:BUSY_RBV", "always-on"),
    ("PyDMLabel_done", "STATE:DONE_RBV", "always-on"),
    ("PyDMLabel_errid", "STATE:ERRID_RBV", "always-on"),
    ("PyDMLabel_err", "STATE:ERR_RBV", "error"),
)


def _composed_stylesheet() -> str:
    """Carbon Gray 10 as the base look, with the bar/role rules layered on top
    (their ``#expertTabs`` / ``[role=...]`` selectors win by specificity)."""
    bars = _stylesheet()
    try:
        carbon = _CARBON_QSS.read_text(encoding="utf-8")
    except OSError:
        logger.warning("carbon_gray10.qss not found at %s; using the bar stylesheet only", _CARBON_QSS)
        return bars
    return f"{carbon}\n{bars}"


class StateMoverExpert(_StateMoverEngine, StateMoverExpertBase):
    designer_options = DesignerOptions(
        group="ECS Motion Expert",
        is_container=False,
        icon=IconOptions.NONE,
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)  # loads the .ui form (StateMoverExpertBase)
        self._init_engine()
        self._pmps = False
        self._bars_installed = False
        self._ready = False

        self.setStyleSheet(_composed_stylesheet())

        # per-motor Configured Positions go here, replacing the .ui's static
        # single-motor table (configBox) when a token list is available
        self._states_holder = QtWidgets.QWidget(self.screenFrame)
        self._states_layout = QtWidgets.QVBoxLayout(self._states_holder)
        self._states_layout.setContentsMargins(0, 0, 0, 0)
        self.verticalLayout.addWidget(self._states_holder)

        # supplementary tabs below the overview: PMPS (variant) and Diagnostics
        self.tabs = QtWidgets.QTabWidget(self.screenFrame)
        self.tabs.setObjectName("expertTabs")
        self._pmps_tab = QtWidgets.QWidget()
        self._pmps_layout = QtWidgets.QVBoxLayout(self._pmps_tab)
        self._pmps_layout.setContentsMargins(12, 12, 12, 12)
        self._diag_tab = QtWidgets.QWidget()
        self._diag_layout = QtWidgets.QVBoxLayout(self._diag_tab)
        self._diag_layout.setContentsMargins(12, 12, 12, 12)
        self.verticalLayout.addWidget(self.tabs)

        self._ready = True
        self._rebuild_all()

    # DEVICE arrives through the macro system (StateMoverExpertBase.device); sync
    # the engine and rebuild once the .ui channels have been substituted.
    def after_set_macro(self, macro_name: str, value: str) -> None:
        super().after_set_macro(macro_name=macro_name, value=value)
        if macro_name == "DEVICE":
            self._device = value
            self._connect_metadata()
            if self._ready:
                self._rebuild_all()

    # properties (set by MotorStateMoverExpert from macros; DEVICE is the .ui macro)
    def get_device_tokens(self) -> str:
        return self._device_tokens

    def set_device_tokens(self, value: str) -> None:
        self._device_tokens = value
        self._rebuild_if_ready()

    deviceTokens = pyqtProperty(str, get_device_tokens, set_device_tokens)

    def get_state_count(self) -> int:
        return self._state_count

    def set_state_count(self, value: int) -> None:
        self._state_count = max(0, int(value))
        self._rebuild_if_ready()

    stateCount = pyqtProperty(int, get_state_count, set_state_count)

    def get_motor_type(self) -> str:
        return self._motor_type

    def set_motor_type(self, value: str) -> None:
        value = str(value).strip().upper()
        self._motor_type = value if value in _MOTOR_TYPES else "BECKHOFF"
        self._rebuild_if_ready()

    motorType = pyqtProperty(str, get_motor_type, set_motor_type)

    def get_max_visible_states(self) -> int:
        return self._max_visible_states

    def set_max_visible_states(self, value: int) -> None:
        self._max_visible_states = max(1, int(value))
        self._rebuild_if_ready()

    maxVisibleStates = pyqtProperty(int, get_max_visible_states, set_max_visible_states)

    def get_max_visible_motors(self) -> int:
        return self._max_visible_motors

    def set_max_visible_motors(self, value: int) -> None:
        self._max_visible_motors = max(1, int(value))
        self._rebuild_if_ready()

    maxVisibleMotors = pyqtProperty(int, get_max_visible_motors, set_max_visible_motors)

    def get_pmps(self) -> bool:
        return self._pmps

    def set_pmps(self, value: bool) -> None:
        self._pmps = bool(value)
        self._rebuild_if_ready()

    pmps = pyqtProperty(bool, get_pmps, set_pmps)

    # build
    def _rebuild_if_ready(self) -> None:
        if getattr(self, "_ready", False):
            self._rebuild_all()

    def _rebuild_all(self) -> None:
        if self._device and not self._bars_installed:
            self._install_status_bars()
            self._bars_installed = True

        # per-motor Configured Positions: use the dynamic grid when tokens/count
        # are available, otherwise fall back to the .ui's static single-motor table
        self._clear_layout(self._states_layout)
        grid = self._build_state_grid()
        if grid is not None:
            self.configBox.hide()
            self._states_layout.addWidget(grid)
        else:
            self.configBox.show()

        self._sync_tabs()

    def _sync_tabs(self) -> None:
        # Diagnostics
        self._clear_layout(self._diag_layout)
        diag = self._build_diag_group()
        if diag is not None:
            self._diag_layout.addWidget(diag)
            self._diag_layout.addStretch(1)

        # PMPS
        self._clear_layout(self._pmps_layout)
        pmps_on = self._pmps and bool(self._device)
        if pmps_on:
            self._pmps_layout.addWidget(self._build_pmps_box())
            self._pmps_layout.addStretch(1)

        # attach/detach, PMPS before Diagnostics
        self._set_tab(self._pmps_tab, "PMPS", pmps_on)
        self._set_tab(self._diag_tab, "Diagnostics", diag is not None)
        self.tabs.setVisible(self.tabs.count() > 0)

    def _set_tab(self, page: QtWidgets.QWidget, title: str, present: bool) -> None:
        idx = self.tabs.indexOf(page)
        if present and idx == -1:
            self.tabs.addTab(page, title)
        elif not present and idx != -1:
            self.tabs.removeTab(idx)

    def _set_note_tooltip(self, tip: str) -> None:
        self._states_holder.setToolTip(tip)
        self.tabs.setToolTip(tip)

    def _install_status_bars(self) -> None:
        """Replace the .ui Status readbacks with the colored alarm bars. The old
        labels are reparented out (not deleted) so the macro system can still
        address them harmlessly on a later DEVICE change."""
        dev = self._device
        error_channel = f"ca://{dev}:STATE:ERR_RBV"
        for attr, suffix, variant in _STATUS_BARS:
            old = getattr(self, attr, None)
            if old is None:
                continue
            self._swap_in_grid(self.statusGrid, old, _bool_bar(f"ca://{dev}:{suffix}", variant))

        old = getattr(self, "PyDMLabel_errmsg", None)
        if old is not None:
            self._swap_in_grid(self.statusGrid, old, _error_message(f"ca://{dev}:STATE:ERRMSG_RBV", error_channel))

    @staticmethod
    def _swap_in_grid(grid: QtWidgets.QGridLayout, old: QtWidgets.QWidget, new: QtWidgets.QWidget) -> None:
        idx = grid.indexOf(old)
        if idx < 0:
            return
        row, col, row_span, col_span = grid.getItemPosition(idx)
        grid.removeWidget(old)
        old.setParent(None)  # keep the object alive (macro updates still getattr it); just unmap it
        old.hide()
        grid.addWidget(new, row, col, row_span, col_span)
