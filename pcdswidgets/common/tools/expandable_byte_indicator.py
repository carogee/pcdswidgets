"""Compact byte indicator that opens a labeled detail view on click.

Meant for bitmask status PVs with many flags (e.g. a motor's channel-state
word): the embedded widget is a small unlabeled row of bits, and left-clicking
it pops up a vertical, labeled copy of the same indicator.
"""

from contextlib import contextmanager
from functools import partial

from pydm import config as pydm_config
from pydm.utilities import is_qt_designer
from pydm.widgets import PyDMByteIndicator
from pydm.widgets.byte import PyDMBitIndicator
from qtpy.QtCore import Property, Qt
from qtpy.QtGui import QMouseEvent
from qtpy.QtWidgets import QLabel, QVBoxLayout, QWidget

from pcdswidgets.builder.designer_options import DesignerOptions
from pcdswidgets.builder.designer_widget import DesignerWidget
from pcdswidgets.builder.icon_options import IconOptions
from pcdswidgets.common.tools.pv_channel import PVChannel


def _disconnect_all(pvs: list[PVChannel], destroying: bool = False) -> None:
    for pv in pvs:
        pv.disconnect(destroying=destroying)
    pvs.clear()


class ExpandableByteIndicator(PyDMByteIndicator, DesignerWidget):
    """``PyDMByteIndicator`` with a click-to-open detail window.

    The PV can be set either with the inherited ``channel`` property
    (macros like ``ca://${motor}:STATE_RBV`` work as usual), or with
    ``prefix`` + ``suffix``, which build ``<prefix><suffix>``.
    ``prefix`` is normally given a macro in Designer, e.g. ``${motor}``.

    Extra single-bit PVs can be appended after the main word's bits with
    ``extraChannels`` (full addresses, so they may use different prefixes)
    and ``extraLabels`` (matched by index). Each extra PV is shown as "on"
    when its value is nonzero.

    The compact view defaults to a horizontal row of unlabeled rectangles.
    The detail window is always a vertical column of labeled circles.

    ``numBits``, ``labels``, ``shift``, ``bigEndian``, the on/off colors and
    the extra PVs are copied to the detail window each time it opens, so it
    always reflects the compact view's configuration.
    """

    # Designer Widget handlers
    _macro_to_widget = {}
    _widget_to_macro = {}
    _widget_to_pre_template = {}

    designer_options = DesignerOptions(
        group="ECS Common Widgets",
        is_container=False,
        icon=IconOptions.ellipsis_v,
    )

    editable_str_properties = {"prefix": "", "suffix": "", "detailTitle": ""}

    # Class-level empties: PyDMByteIndicator.__init__ calls rebuild_layout()
    # before our __init__ body runs. These are only ever replaced, never mutated.
    _extra_indicators: list[PyDMBitIndicator] = ()
    _extra_labels: list[QLabel] = ()
    _extra_values: list[bool] = ()
    _extra_connected: list[bool] = ()
    _swapped_in_extras = False
    # Set on the detail popup only: bits with a blank label are left out of it.
    _hide_unlabeled_bits = False

    def __init__(
        self,
        parent: QWidget | None = None,
        init_channel: str | None = None,
    ):
        super().__init__(parent, init_channel=init_channel)
        self._macro_values = {}
        self._prefix = ""
        self._suffix = ""
        self._detail_title = "Status Flags"
        self._detail_enabled = True
        self._detail_window: QWidget | None = None
        self._detail_indicator: ExpandableByteIndicator | None = None

        self._extra_channel_addresses: list[str] = []
        self._extra_label_texts: list[str] = []
        # Mutated in place so the destroyed hook below always sees the live list.
        self._extra_pvs: list[PVChannel] = []
        self.destroyed.connect(partial(_disconnect_all, self._extra_pvs, True))

        # Compact defaults; anything set in the .ui file overrides these.
        self.setOrientation(Qt.Horizontal)
        self.setShowLabels(False)
        self.setCircles(False)
        self.setCursor(Qt.PointingHandCursor)

    # ------------------------------------------------------------------
    # PV address from prefix/suffix
    # ------------------------------------------------------------------
    def _update_channel_from_parts(self) -> None:
        if not self._prefix or not self._suffix:
            return
        self.channel = f"{self._prefix}{self._suffix}"

    def readPrefix(self) -> str:
        return self._prefix

    def setPrefix(self, value: str) -> None:
        """Device prefix, typically a macro such as ``${motor}``."""
        if value != self._prefix:
            self._prefix = value
            self._update_channel_from_parts()

    prefix = Property("QString", readPrefix, setPrefix)

    def readSuffix(self) -> str:
        return self._suffix

    def setSuffix(self, value: str) -> None:
        """PV suffix appended to ``prefix``, e.g. ``:STATE_RBV``."""
        if value != self._suffix:
            self._suffix = value
            self._update_channel_from_parts()

    suffix = Property("QString", readSuffix, setSuffix)

    # ------------------------------------------------------------------
    # Detail window configuration
    # ------------------------------------------------------------------
    def readDetailTitle(self) -> str:
        return self._detail_title

    def setDetailTitle(self, value: str) -> None:
        """Window title of the detail popup."""
        self._detail_title = value
        if self._detail_window is not None:
            self._detail_window.setWindowTitle(value)

    detailTitle = Property("QString", readDetailTitle, setDetailTitle)

    def readDetailEnabled(self) -> bool:
        return self._detail_enabled

    def setDetailEnabled(self, value: bool) -> None:
        """Whether left-clicking opens the detail popup."""
        self._detail_enabled = value
        self.setCursor(Qt.PointingHandCursor if value else Qt.ArrowCursor)

    detailEnabled = Property(bool, readDetailEnabled, setDetailEnabled)

    # ------------------------------------------------------------------
    # Extra single-bit PVs
    # ------------------------------------------------------------------
    def readExtraChannels(self) -> list[str]:
        return list(self._extra_channel_addresses)

    def setExtraChannels(self, addresses: list[str]) -> None:
        """Full PV addresses of extra single-bit PVs shown after the main bits."""
        addresses = [str(a).strip() for a in addresses]
        if addresses != self._extra_channel_addresses:
            self._extra_channel_addresses = addresses
            self._rebuild_extras()

    extraChannels = Property("QStringList", readExtraChannels, setExtraChannels)

    def readExtraLabels(self) -> list[str]:
        return list(self._extra_label_texts)

    def setExtraLabels(self, labels: list[str]) -> None:
        """Labels for ``extraChannels``, matched by index."""
        self._extra_label_texts = [str(text) for text in labels]
        for label, text in zip(self._extra_labels, self._extra_label_texts_for_display(), strict=False):
            label.setText(text)

    extraLabels = Property("QStringList", readExtraLabels, setExtraLabels)

    def _extra_label_texts_for_display(self) -> list[str]:
        """One label per non-empty address, falling back to the address itself."""
        texts = []
        for i, address in enumerate(self._extra_channel_addresses):
            if not address:
                continue
            text = self._extra_label_texts[i] if i < len(self._extra_label_texts) else ""
            texts.append(text or address)
        return texts

    def _rebuild_extras(self) -> None:
        """Recreate the extra indicators, labels and channels from the addresses."""
        # Widget is alive here, so a full manual disconnect is correct.
        for pv in self._extra_pvs:
            pv.deleteLater()
        _disconnect_all(self._extra_pvs)
        for widget in (*self._extra_indicators, *self._extra_labels):
            widget.hide()
            widget.deleteLater()

        addresses = [a for a in self._extra_channel_addresses if a]
        texts = self._extra_label_texts_for_display()
        # Same rule PyDM applies to the main channel: Designer stays offline
        # unless PYDM_DESIGNER_ONLINE is set.
        connect = not is_qt_designer() or pydm_config.DESIGNER_ONLINE

        self._extra_indicators = [PyDMBitIndicator(parent=self, circle=self._circles) for _ in addresses]
        self._extra_labels = [QLabel(text, parent=self) for text in texts]
        self._extra_values = [False] * len(addresses)
        # Offline Designer never gets callbacks, so draw the extras as connected/off there.
        self._extra_connected = [not connect] * len(addresses)

        if connect:
            for index, address in enumerate(addresses):
                # PVChannel calls these from its own bound methods, so the
                # partials never reach PyDM's signal teardown.
                pv = PVChannel(
                    parent=self,
                    value_slot=partial(self._extra_value_changed, index),
                    connection_slot=partial(self._extra_connection_changed, index),
                )
                pv.set_address(address)
                self._extra_pvs.append(pv)

        self.setShowLabels(self._show_labels)
        self.rebuild_layout()

    def _extra_value_changed(self, index: int, value) -> None:
        try:
            self._extra_values[index] = bool(int(value))
        except (TypeError, ValueError):
            self._extra_values[index] = False
        self.update_indicators()

    def _extra_connection_changed(self, index: int, connected: bool) -> None:
        self._extra_connected[index] = connected
        self.update_indicators()

    @contextmanager
    def _extras_swapped_in(self):
        """Temporarily swap the displayed bits into the base class's lists.

        The extras are appended after the main bits, and with
        ``_hide_unlabeled_bits`` set, bits with a blank label are dropped.
        This lets the inherited layout/visibility/shape code handle both
        without duplicating it. Outside this block the base lists only hold
        the main word's bits, so ``labels``/``numBits`` stay clean.
        """
        if self._swapped_in_extras or not (self._extra_indicators or self._hide_unlabeled_bits):
            yield
            return
        main_indicators, main_labels = self._indicators, self._labels
        indicators = [*main_indicators, *self._extra_indicators]
        labels = [*main_labels, *self._extra_labels]

        dropped: list[QWidget] = []
        if self._hide_unlabeled_bits:
            kept_indicators, kept_labels = [], []
            for i, indicator in enumerate(indicators):
                label = labels[i] if i < len(labels) else None
                if label is not None and not label.text().strip():
                    dropped += [indicator, label]
                    continue
                # Re-show in case it was dropped by an earlier rebuild.
                indicator.setVisible(True)
                kept_indicators.append(indicator)
                if label is not None:
                    kept_labels.append(label)
            indicators, labels = kept_indicators, kept_labels

        self._indicators, self._labels = indicators, labels
        self._swapped_in_extras = True
        try:
            yield
        finally:
            self._indicators, self._labels = main_indicators, main_labels
            self._swapped_in_extras = False
            if self._hide_unlabeled_bits:
                # Out of the layout but still children, so hide them explicitly.
                for widget in dropped:
                    widget.setVisible(False)
                # Colors were applied against the filtered list; reapply by bit.
                self.update_indicators()

    def rebuild_layout(self) -> None:
        with self._extras_swapped_in():
            super().rebuild_layout()

    def setShowLabels(self, show: bool) -> None:
        with self._extras_swapped_in():
            super().setShowLabels(show)

    showLabels = Property(bool, PyDMByteIndicator.readShowLabels, setShowLabels)

    def setCircles(self, draw_circles: bool) -> None:
        with self._extras_swapped_in():
            super().setCircles(draw_circles)

    circles = Property(bool, PyDMByteIndicator.readCircles, setCircles)

    def update_indicators(self) -> None:
        super().update_indicators()
        for indicator, value, connected in zip(
            self._extra_indicators, self._extra_values, self._extra_connected, strict=False
        ):
            if not connected:
                color = self._disconnected_color
            else:
                color = self._on_color if value else self._off_color
            indicator.setColor(color)

    # ------------------------------------------------------------------
    # Detail window behavior
    # ------------------------------------------------------------------
    def mousePressEvent(self, event: QMouseEvent) -> None:
        # Only left click is taken; PyDM's middle-click (copy PV) and
        # right-click (context menu) behavior is left alone.
        if self._detail_enabled and event.button() == Qt.LeftButton:
            self.open_detail_window()
            event.accept()
            return
        super().mousePressEvent(event)

    def open_detail_window(self) -> None:
        """Show (creating if needed) the labeled detail popup."""
        if self._detail_window is None:
            # Parented to self with the Window flag: a separate top-level
            # window that is destroyed together with this widget.
            self._detail_window = QWidget(self, Qt.Window)
            layout = QVBoxLayout(self._detail_window)
            self._detail_indicator = ExpandableByteIndicator(self._detail_window)
            self._detail_indicator.setDetailEnabled(False)
            self._detail_indicator._hide_unlabeled_bits = True
            layout.addWidget(self._detail_indicator)

        self._sync_detail_indicator()
        self._detail_window.setWindowTitle(self._detail_title)
        self._detail_window.adjustSize()
        self._detail_window.show()
        self._detail_window.raise_()
        self._detail_window.activateWindow()

    def _sync_detail_indicator(self) -> None:
        """Copy the compact indicator's configuration into the detail one."""
        detail = self._detail_indicator
        # numBits resets labels, so it has to come before labels.
        detail.setNumBits(self.numBits)
        detail.setLabels(self.labels)
        detail.setShift(self.shift)
        detail.setBigEndian(self.bigEndian)
        detail.setOnColor(self.onColor)
        detail.setOffColor(self.offColor)
        # Labels before channels so the rebuilt extras pick up the right text.
        detail.setExtraLabels(self.extraLabels)
        detail.setExtraChannels(self.extraChannels)
        detail.setCircles(True)
        detail.setOrientation(Qt.Vertical)
        detail.setShowLabels(True)
        detail.channel = self.channel
