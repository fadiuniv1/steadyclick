"""Macro Builder popup: step list + contextual inspector + find-color canvas.

Edits a working copy of the step list; the caller applies `result_steps()`
only when the dialog is accepted. Opening the builder — and every edit
inside it — never starts a macro or a click.
"""

from __future__ import annotations

import time
from dataclasses import replace

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import (
    QColor,
    QImage,
    QKeySequence,
    QMouseEvent,
    QPainter,
    QPen,
    QPixmap,
    QShortcut,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from steadyclick.core.durations import format_duration_ms
from steadyclick.core.keyboard import create_keyboard
from steadyclick.core.macro import (
    ChordStep,
    ClickStep,
    DelayStep,
    FindColorStep,
    ImageMatchStep,
    KeyStep,
    MacroRunner,
    MoveStep,
    SectionStep,
    step_from_dict,
    step_to_dict,
)
from steadyclick.core.mouse import create_mouse
from steadyclick.core.pixels import ScreenFrame, extract_palette
from steadyclick.core.profiles import MacroStore
from steadyclick.core.screen import QtScreenCapture, load_image_frame
from steadyclick.core.state import MouseButton
from steadyclick.ui.collapsible import CollapsibleSection
from steadyclick.ui.duration_spin import DurationSpinBox

BUTTONS = (
    ("Left", "left"),
    ("Right", "right"),
    ("Middle", "middle"),
)


def step_icon(step) -> str:
    """Return a short plain-text tag for a step (no emoji structural icons)."""
    if isinstance(step, ChordStep):
        return "Chord"
    if isinstance(step, SectionStep):
        return "Section"
    if isinstance(step, ImageMatchStep):
        return "Image"
    if isinstance(step, FindColorStep):
        return "Color"
    if isinstance(step, ClickStep):
        return "Fixed" if step.is_fixed else "Click"
    if isinstance(step, DelayStep):
        return "Delay"
    if isinstance(step, KeyStep):
        return "Key"
    if isinstance(step, MoveStep):
        return "Move"
    return "Step"


def _frame_to_qimage(frame: ScreenFrame) -> QImage:
    image = QImage(frame.width, frame.height, QImage.Format.Format_RGB888)
    view = image.bits()
    raw = bytearray(bytes(view))
    stride = image.bytesPerLine()
    for y in range(frame.height):
        row_start = y * frame.width
        dest = y * stride
        raw[dest : dest + frame.width * 3] = bytes(
            channel
            for pixel in frame.pixels[row_start : row_start + frame.width]
            for channel in pixel
        )
    view[:] = bytes(raw)
    return image


class ThumbnailCanvas(QWidget):
    """Captured frame with object/scan box overlays and a match marker.

    Clicking a pixel emits `pixel_clicked(frame_x, frame_y)` in device
    pixel coordinates of the captured frame.
    """

    pixel_clicked = Signal(int, int)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("findCanvas")
        self.setAccessibleName("Captured screen thumbnail")
        self.setAccessibleDescription(
            "Screenshot thumbnail with object and scan boxes. "
            "Click a pixel to add its color to the palette."
        )
        self.setMinimumHeight(130)
        self._frame: ScreenFrame | None = None
        self._scan_region: tuple[int, int, int, int] | None = None
        self._match_global: tuple[int, int] | None = None
        self._match_rect: tuple[int, int, int, int] | None = None
        self._display_rect = None  # (x, y, w, h) of the scaled pixmap

    def set_frame(
        self,
        frame: ScreenFrame | None,
        scan_region: tuple[int, int, int, int] | None = None,
        match_global: tuple[int, int] | None = None,
        match_rect: tuple[int, int, int, int] | None = None,
    ) -> None:
        self._frame = frame
        self._scan_region = scan_region
        self._match_global = match_global
        self._match_rect = match_rect
        self.update()

    def _pixmap(self) -> QPixmap | None:
        if self._frame is None or self._frame.is_empty():
            return None
        frame = self._frame
        image = QImage(frame.width, frame.height, QImage.Format.Format_RGB888)
        view = image.bits()
        raw = bytearray(bytes(view))
        stride = image.bytesPerLine()
        for y in range(frame.height):
            row_start = y * frame.width * 3
            dest = y * stride
            raw[dest : dest + frame.width * 3] = bytes(
                channel
                for pixel in frame.pixels[row_start // 3 : (row_start // 3) + frame.width]
                for channel in pixel
            )
        view[:] = bytes(raw)
        return QPixmap.fromImage(image)

    def _to_display(self, frame_x: float, frame_y: float) -> tuple[float, float]:
        _x, _y, w, h = self._display_rect
        frame = self._frame
        assert frame is not None
        return (_x + frame_x / frame.width * w, _y + frame_y / frame.height * h)

    def paintEvent(self, event) -> None:  # noqa: N802
        super().paintEvent(event)
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("#20302C"))
        pixmap = self._pixmap()
        if pixmap is None:
            painter.setPen(QColor("#FFFFFF"))
            painter.drawText(
                self.rect(),
                Qt.AlignmentFlag.AlignCenter,
                "No capture yet — Pick object colors to see a thumbnail",
            )
            painter.end()
            return
        scaled = pixmap.scaled(
            self.size(),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        dx = (self.width() - scaled.width()) // 2
        dy = (self.height() - scaled.height()) // 2
        self._display_rect = (dx, dy, scaled.width(), scaled.height())
        painter.drawPixmap(dx, dy, scaled)
        # Object box = the captured frame extent (teal).
        painter.setPen(QPen(QColor("#2AB7A7"), 2))
        painter.drawRect(dx, dy, scaled.width() - 1, scaled.height() - 1)
        # Scan box (orange), mapped from global logical coords.
        if self._scan_region is not None:
            frame = self._frame
            sx, sy, sw, sh = self._scan_region
            scale = frame.pixel_scale or 1.0
            lx = (sx - frame.origin_x) * scale
            ly = (sy - frame.origin_y) * scale
            lw = sw * scale
            lh = sh * scale
            x0, y0 = self._to_display(lx, ly)
            x1, y1 = self._to_display(lx + lw, ly + lh)
            painter.setPen(QPen(QColor("#F0A028"), 2))
            painter.drawRect(int(x0), int(y0), max(1, int(x1 - x0)), max(1, int(y1 - y0)))
        # Best-match rectangle (red) when a template search ran.
        if self._match_rect is not None:
            frame = self._frame
            scale = frame.pixel_scale or 1.0
            rx, ry, rw, rh = self._match_rect
            x0, y0 = self._to_display((rx - frame.origin_x) * scale, (ry - frame.origin_y) * scale)
            x1, y1 = self._to_display(
                (rx + rw - frame.origin_x) * scale, (ry + rh - frame.origin_y) * scale
            )
            painter.setPen(QPen(QColor("#FF3B30"), 2))
            painter.drawRect(int(x0), int(y0), max(1, int(x1 - x0)), max(1, int(y1 - y0)))
        # Match marker (red crosshair).
        if self._match_global is not None:
            frame = self._frame
            scale = frame.pixel_scale or 1.0
            lx = (self._match_global[0] - frame.origin_x) * scale
            ly = (self._match_global[1] - frame.origin_y) * scale
            mx, my = self._to_display(lx, ly)
            painter.setPen(QPen(QColor("#FF3B30"), 2))
            painter.drawLine(int(mx) - 10, int(my), int(mx) + 10, int(my))
            painter.drawLine(int(mx), int(my) - 10, int(mx), int(my) + 10)
        painter.end()

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        super().mousePressEvent(event)
        if self._frame is None or self._display_rect is None:
            return
        if event.button() != Qt.MouseButton.LeftButton:
            return
        dx, dy, dw, dh = self._display_rect
        pos = event.pos()
        if not (dx <= pos.x() < dx + dw and dy <= pos.y() < dy + dh):
            return
        frame = self._frame
        fx = int((pos.x() - dx) / dw * frame.width)
        fy = int((pos.y() - dy) / dh * frame.height)
        fx = max(0, min(frame.width - 1, fx))
        fy = max(0, min(frame.height - 1, fy))
        self.pixel_clicked.emit(fx, fy)


class MacroBuilderDialog(QDialog):
    record_toggle_requested = Signal()
    exclude_current_requested = Signal()

    def __init__(
        self,
        parent=None,
        steps=(),
        runner: MacroRunner | None = None,
        store: MacroStore | None = None,
        pick_region=None,
        clipboard: list | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Macro Builder")
        self.setMinimumSize(680, 480)
        self.resize(820, 560)

        self._runner = runner or MacroRunner(
            create_mouse(), create_keyboard(), screen=QtScreenCapture()
        )
        self._store = store or MacroStore()
        self._pick_region = pick_region or self._default_pick_region
        self._steps = list(steps)
        self._syncing = False
        self._undo_stack: list[list] = []
        self._redo_stack: list[list] = []
        self._inspector_checkpoint_pending = False
        self._collapsed_sections: set[int] = set()  # id() of SectionStep objects
        self._clipboard: list = clipboard if clipboard is not None else []

        self._find_palette: list = []
        self._find_palette_dirty = False
        self._find_frame: ScreenFrame | None = None
        self._find_match: tuple[int, int] | None = None
        self._find_match_rect: tuple[int, int, int, int] | None = None
        self._image_template_name: str = ""
        self._image_dirty = False

        root = QHBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(12)

        root.addWidget(self._build_left())
        right = QVBoxLayout()
        self.inspector_stack = QStackedWidget(self)
        self._build_pages()
        right.addWidget(self.inspector_stack, 1)
        self.builderStepPosition = QLabel("", self)
        self.builderStepPosition.setObjectName("builderStepPosition")
        self.builderStepPosition.setProperty("class", "muted")
        right.addWidget(self.builderStepPosition)
        self.builderStepSummary = QLabel("", self)
        self.builderStepSummary.setObjectName("builderStepSummary")
        self.builderStepSummary.setWordWrap(True)
        right.addWidget(self.builderStepSummary)
        self.status_label = QLabel("", self)
        self.status_label.setWordWrap(True)
        self.status_label.setObjectName("sectionHint")
        right.addWidget(self.status_label)
        self.post_record_row = QWidget(self)
        self.post_record_row.setObjectName("builderPostRecordRow")
        post_row = QHBoxLayout(self.post_record_row)
        post_row.setContentsMargins(0, 0, 0, 0)
        self.post_record_label = QLabel("", self, objectName="builderPostRecordLabel")
        self.post_record_label.setWordWrap(True)
        self.undo_recording_button = self._small_button("Undo recording", "builderUndoRecording")
        self.undo_recording_button.clicked.connect(self._undo_last_recording)
        post_row.addWidget(self.post_record_label, 1)
        post_row.addWidget(self.undo_recording_button)
        self.post_record_row.setVisible(False)
        self._last_recorded_count = 0
        right.addWidget(self.post_record_row)
        self._buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel, parent=self
        )
        self._buttons.accepted.connect(self.accept)
        self._buttons.rejected.connect(self.reject)
        right.addWidget(self._buttons)
        root.addLayout(right, 1)

        self._refresh_list(select_row=0 if self._steps else None)
        self._refresh_boxes()
        self._update_undo_buttons()
        self._on_selection_changed()

    # -- construction ----------------------------------------------------------------
    def _default_pick_region(self):
        from steadyclick.ui.region_picker import RegionPickerDialog

        dialog = RegionPickerDialog(parent=self)
        if dialog.exec() == dialog.DialogCode.Accepted:
            return dialog.result_region()
        return None

    def _build_left(self) -> QWidget:
        box = QWidget(self)
        layout = QVBoxLayout(box)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        header_row = QHBoxLayout()
        title = QLabel("Steps", self, objectName="sectionLabel")
        header_row.addWidget(title)
        header_row.addStretch(1)
        self.help_button = QPushButton("?", self, objectName="builderHelpButton")
        self.help_button.setFixedSize(28, 28)
        self.help_button.setAccessibleName("Keyboard shortcuts")
        self.help_button.setToolTip("Keyboard shortcuts")
        self.help_button.clicked.connect(self._show_shortcuts_help)
        header_row.addWidget(self.help_button)
        layout.addLayout(header_row)
        self.search_edit = QLineEdit(self, objectName="builderSearchEdit")
        self.search_edit.setPlaceholderText("Search steps…")
        self.search_edit.setMinimumHeight(32)
        self.search_edit.setAccessibleName("Search steps")
        self.search_edit.textChanged.connect(lambda *_a: self._apply_section_visibility())
        layout.addWidget(self.search_edit)
        self.step_list = QListWidget(self, objectName="builderStepList")
        self.step_list.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.step_list.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.step_list.setAccessibleName("Macro steps")
        self.step_list.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.step_list.model().rowsMoved.connect(lambda *_a: self._sync_from_list())
        self.step_list.currentItemChanged.connect(lambda *_a: self._on_selection_changed())
        layout.addWidget(self.step_list, 1)
        self.builderEmptyHint = QLabel(
            "No steps yet - use the Add step buttons to create your first step.",
            self,
        )
        self.builderEmptyHint.setObjectName("builderEmptyHint")
        self.builderEmptyHint.hide()
        layout.addWidget(self.builderEmptyHint)

        move_row = QHBoxLayout()
        self.move_up_button = self._small_button("Move up", "builderMoveUp")
        self.move_up_button.clicked.connect(lambda: self._move_step(-1))
        self.move_down_button = self._small_button("Move down", "builderMoveDown")
        self.move_down_button.clicked.connect(lambda: self._move_step(1))
        self.duplicate_button = self._small_button("Duplicate", "builderDuplicate")
        self.duplicate_button.clicked.connect(self._duplicate_step)
        self.delete_button = self._small_button("Delete", "builderDelete")
        self.delete_button.clicked.connect(self._delete_step)
        for btn in (
            self.move_up_button,
            self.move_down_button,
            self.duplicate_button,
            self.delete_button,
        ):
            move_row.addWidget(btn)
        layout.addLayout(move_row)

        undo_row = QHBoxLayout()
        self.undo_button = self._small_button("Undo", "builderUndo")
        self.undo_button.clicked.connect(self._undo)
        self.redo_button = self._small_button("Redo", "builderRedo")
        self.redo_button.clicked.connect(self._redo)
        self.copy_button = self._small_button("Copy", "builderCopy")
        self.copy_button.clicked.connect(self._copy_selected)
        self.paste_button = self._small_button("Paste", "builderPaste")
        self.paste_button.clicked.connect(self._paste_copied)
        undo_row.addWidget(self.undo_button)
        undo_row.addWidget(self.redo_button)
        undo_row.addWidget(self.copy_button)
        undo_row.addWidget(self.paste_button)
        undo_row.addStretch(1)
        layout.addLayout(undo_row)
        QShortcut(QKeySequence.StandardKey.Undo, self).activated.connect(self._undo)
        QShortcut(QKeySequence.StandardKey.Redo, self).activated.connect(self._redo)
        QShortcut(QKeySequence("Ctrl+D"), self).activated.connect(self._duplicate_step)
        QShortcut(QKeySequence(Qt.Key.Key_Delete), self).activated.connect(self._delete_step)

        outline_row = QHBoxLayout()
        self.section_outline_combo = QComboBox(self, objectName="builderSectionOutline")
        self.section_outline_combo.setMinimumHeight(32)
        self.section_outline_combo.setAccessibleName("Jump to section")
        self.section_outline_combo.currentIndexChanged.connect(self._jump_to_section)
        self.section_toggle_button = self._small_button(
            "Collapse/expand section", "builderSectionToggle"
        )
        self.section_toggle_button.clicked.connect(self._toggle_current_section)
        outline_row.addWidget(self.section_outline_combo, 1)
        outline_row.addWidget(self.section_toggle_button)
        layout.addLayout(outline_row)

        gallery_title = QLabel("Add step", self, objectName="sectionLabel")
        layout.addWidget(gallery_title)
        gallery = []
        self.add_click_button = self._small_button("Click", "builderAddClick")
        self.add_click_button.setToolTip("Add a left-click step at the mouse position")
        self.add_click_button.clicked.connect(lambda: self._gallery_add(ClickStep()))
        self.add_fixed_button = self._small_button("Fixed click", "builderAddFixed")
        self.add_fixed_button.setToolTip("Add a click at fixed screen coordinates")
        self.add_fixed_button.clicked.connect(lambda: self._gallery_add(ClickStep(x=0, y=0)))
        self.add_find_button = self._small_button("Pixel search", "builderAddFind")
        self.add_find_button.setToolTip("Add a step that clicks when a colour appears")
        self.add_find_button.clicked.connect(
            lambda: self._gallery_add(
                FindColorStep(region=(0, 0, 300, 180), palette=((255, 0, 0),))
            )
        )
        self.add_delay_button = self._small_button("Delay", "builderAddDelay")
        self.add_delay_button.setToolTip("Add a wait step (accepts ms, s, or min)")
        self.add_delay_button.clicked.connect(lambda: self._gallery_add(DelayStep()))
        self.add_key_button = self._small_button("Key", "builderAddKey")
        self.add_key_button.setToolTip("Add a key press step")
        self.add_key_button.clicked.connect(lambda: self._gallery_add(KeyStep()))
        self.add_move_button = self._small_button("Move", "builderAddMove")
        self.add_move_button.setToolTip("Move the pointer to fixed coordinates")
        self.add_move_button.clicked.connect(lambda: self._gallery_add(MoveStep()))
        self.add_section_button = self._small_button("Section", "builderAddSection")
        self.add_section_button.setToolTip("Add a named, collapsible section")
        self.add_section_button.clicked.connect(self._add_section_step)
        self.add_chord_button = self._small_button("Chord", "builderAddChord")
        self.add_chord_button.setToolTip("Add a key combination with a hold time")
        self.add_chord_button.setAccessibleName("Add chord step")
        self.add_chord_button.clicked.connect(lambda: self._gallery_add(ChordStep()))
        self.add_image_button = self._small_button("Image search", "builderAddImage")
        self.add_image_button.setToolTip("Image search: find an image on screen and click it.")
        self.add_image_button.setAccessibleName("Add image search step")
        self.add_image_button.clicked.connect(lambda: self._gallery_add(ImageMatchStep()))
        gallery = [
            (self.add_click_button, self.add_fixed_button, self.add_find_button),
            (self.add_delay_button, self.add_key_button, self.add_move_button),
            (self.add_section_button, self.add_chord_button, self.add_image_button),
        ]
        for row in gallery:
            grow = QHBoxLayout()
            for btn in row:
                grow.addWidget(btn)
            layout.addLayout(grow)

        templates = CollapsibleSection("Templates", expanded=False, parent=self)
        templates.setObjectName("builderTemplatesSection")
        template_row = QHBoxLayout()
        self.template_click3_button = self._small_button("Click x3", "builderTplClick3")
        self.template_click3_button.setToolTip("Insert 3 click steps")
        self.template_click3_button.clicked.connect(lambda: self._insert_template("click3"))
        self.template_wait_find_button = self._small_button(
            "Wait -> find + click", "builderTplWaitFind"
        )
        self.template_wait_find_button.setToolTip("Wait then find a color and click it")
        self.template_wait_find_button.clicked.connect(lambda: self._insert_template("wait_find"))
        self.template_repeat_fixed_button = self._small_button(
            "Repeat fixed x10", "builderTplRepeatFixed"
        )
        self.template_repeat_fixed_button.setToolTip("Repeat a fixed click 10 times")
        self.template_repeat_fixed_button.clicked.connect(
            lambda: self._insert_template("repeat_fixed")
        )
        self.template_find_image_button = self._small_button(
            "Image search + click", "builderTplFindImage"
        )
        self.template_find_image_button.setToolTip(
            "Insert an image search step (pick a template image after inserting)"
        )
        self.template_find_image_button.clicked.connect(lambda: self._insert_template("find_image"))
        template_row.addWidget(self.template_click3_button)
        template_row.addWidget(self.template_wait_find_button)
        template_row.addWidget(self.template_repeat_fixed_button)
        template_row.addWidget(self.template_find_image_button)
        templates.content_layout.addLayout(template_row)
        layout.addWidget(templates)

        record_row = QHBoxLayout()
        self.record_button = self._small_button("Record", "builderRecordButton")
        self.record_button.setAccessibleName("Record macro actions")
        self.record_button.setToolTip(
            "Record mouse/special-key actions into steps. Typed characters are never recorded."
        )
        self.record_button.clicked.connect(self.record_toggle_requested.emit)
        self.exclude_current_button = self._small_button("Exclude current app", "builderExcludeApp")
        self.exclude_current_button.setToolTip(
            "Pause recording while this app is in the foreground"
        )
        self.exclude_current_button.clicked.connect(self.exclude_current_requested.emit)
        record_row.addWidget(self.record_button)
        record_row.addWidget(self.exclude_current_button)
        record_row.addStretch(1)
        layout.addLayout(record_row)
        return box

    def _small_button(self, text: str, name: str) -> QPushButton:
        btn = QPushButton(text, self, objectName=name)
        btn.setMinimumHeight(32)
        return btn

    def _build_pages(self) -> None:
        self._page_click = self._build_click_page()
        self._page_fixed = self._build_fixed_page()
        self._page_find = self._build_find_page()
        self._page_delay = self._build_delay_page()
        self._page_key = self._build_key_page()
        self._page_move = self._build_move_page()
        for page in (
            self._page_click,
            self._page_fixed,
            self._page_find,
            self._page_delay,
            self._page_key,
            self._page_move,
        ):
            self.inspector_stack.addWidget(page)

    def _button_combo(self, name: str) -> QComboBox:
        combo = QComboBox(self, objectName=name)
        combo.setAccessibleName(
            {
                "builderClickButton": "Click mouse button",
                "builderFixedButton": "Fixed click mouse button",
                "builderFindButton": "Find-color click mouse button",
            }.get(name, name)
        )
        for label, value in BUTTONS:
            combo.addItem(label, value)
        combo.setMinimumHeight(32)
        combo.currentIndexChanged.connect(lambda *_a: self._apply_inspector())
        return combo

    _SPIN_LABELS = {
        "builderDelay": "Delay in milliseconds",
        "builderChordHold": "Hold duration in milliseconds",
        "builderFixedX": "Fixed click X coordinate",
        "builderFixedY": "Fixed click Y coordinate",
        "builderMoveX": "Move X coordinate",
        "builderMoveY": "Move Y coordinate",
        "builderFindThreshold": "Similarity threshold percent",
        "builderFindTolerance": "Color tolerance",
        "builderFindOffsetX": "Custom click offset X",
        "builderFindOffsetY": "Custom click offset Y",
        "builderFindX": "Scan box X",
        "builderFindY": "Scan box Y",
        "builderFindW": "Scan box width",
        "builderFindH": "Scan box height",
    }

    def _spin(self, name: str, lo: int, hi: int, value: int = 0, suffix: str = "") -> QSpinBox:
        spin = QSpinBox(self, objectName=name)
        spin.setAccessibleName(self._SPIN_LABELS.get(name, name))
        spin.setRange(lo, hi)
        spin.setValue(value)
        spin.setSuffix(suffix)
        spin.setMinimumHeight(32)
        spin.setMinimumWidth(100)
        spin.valueChanged.connect(lambda *_a: self._apply_inspector())
        return spin

    def _duration_spin(
        self,
        name: str,
        lo: int,
        hi: int,
        value: int,
        default_unit: str,
        accessible_name: str,
    ) -> DurationSpinBox:
        spin = DurationSpinBox(default_unit, self)
        spin.setObjectName(name)
        spin.setAccessibleName(accessible_name)
        spin.setRange(lo, hi)
        spin.setValue(value)
        spin.setMinimumHeight(32)
        spin.setMinimumWidth(120)
        spin.valueChanged.connect(lambda *_a: self._apply_inspector())
        return spin

    def _page(self, title_text: str) -> tuple[QWidget, QVBoxLayout]:
        page = QWidget(self)
        layout = QVBoxLayout(page)
        title = QLabel(title_text, self, objectName="sectionLabel")
        layout.addWidget(title)
        return page, layout

    def _build_click_page(self) -> QWidget:
        page, layout = self._page("Click at the current mouse position")
        self.click_button_combo = self._button_combo("builderClickButton")
        row = QHBoxLayout()
        row.addWidget(QLabel("Button:", self))
        row.addWidget(self.click_button_combo)
        row.addStretch(1)
        layout.addLayout(row)
        layout.addStretch(1)
        return page

    def _build_fixed_page(self) -> QWidget:
        page, layout = self._page("Click at a fixed position")
        self.fixed_button_combo = self._button_combo("builderFixedButton")
        self.fixed_x_spin = self._spin("builderFixedX", 0, 100_000)
        self.fixed_x_spin.setPrefix("X ")
        self.fixed_y_spin = self._spin("builderFixedY", 0, 100_000)
        self.fixed_y_spin.setPrefix("Y ")
        self.fixed_cursor_button = self._small_button("From cursor", "builderFixedCursor")
        self.fixed_cursor_button.clicked.connect(self._fixed_from_cursor)
        row = QHBoxLayout()
        row.addWidget(QLabel("Button:", self))
        row.addWidget(self.fixed_button_combo)
        row.addWidget(self.fixed_x_spin)
        row.addWidget(self.fixed_y_spin)
        row.addWidget(self.fixed_cursor_button)
        row.addStretch(1)
        layout.addLayout(row)
        fixed_hint = QLabel(
            "X = horizontal position, Y = vertical position.",
            self,
            objectName="fixedFieldHint",
        )
        fixed_hint.setWordWrap(True)
        layout.addWidget(fixed_hint)
        layout.addStretch(1)
        return page

    def _build_delay_page(self) -> QWidget:
        page, layout = self._page("Wait before the next step")
        self.delay_spin = self._duration_spin(
            "builderDelay", 0, 60_000, 100, "ms", "Delay duration (ms, s, or min)"
        )
        row = QHBoxLayout()
        row.addWidget(QLabel("Delay:", self))
        row.addWidget(self.delay_spin)
        row.addStretch(1)
        layout.addLayout(row)
        hint = QLabel(
            "Accepts ms, s, min, or m:ss — e.g. 250 ms, 1.5 s, 1 min, 1:30 (max 1 min).",
            self,
            objectName="sectionHint",
        )
        hint.setWordWrap(True)
        layout.addWidget(hint)
        layout.addStretch(1)
        return page

    def _build_key_page(self) -> QWidget:
        page, layout = self._page("Press a key or combination")
        self.key_edit = QLineEdit(self, objectName="builderKeyEdit")
        self.key_edit.setMinimumHeight(32)
        self.key_edit.setPlaceholderText("e.g. Enter, Ctrl+Shift+Q")
        self.key_edit.setAccessibleName("Key or combination")
        self.key_edit.editingFinished.connect(self._apply_inspector)
        row = QHBoxLayout()
        row.addWidget(QLabel("Key:", self))
        row.addWidget(self.key_edit, 1)
        layout.addLayout(row)
        hold_row = QHBoxLayout()
        hold_row.addWidget(QLabel("Hold:", self))
        self.chord_hold_spin = self._duration_spin(
            "builderChordHold", 0, 60_000, 0, "ms", "Hold duration (ms, s, or min)"
        )
        hold_row.addWidget(self.chord_hold_spin)
        hold_row.addStretch(1)
        layout.addLayout(hold_row)
        hold_hint = QLabel(
            "Hold time accepts ms, s, min, or m:ss (0 = quick press; max 1 min).",
            self,
            objectName="sectionHint",
        )
        hold_hint.setWordWrap(True)
        layout.addWidget(hold_hint)
        layout.addStretch(1)
        return page

    def _build_move_page(self) -> QWidget:
        page, layout = self._page("Move the mouse (no click)")
        self.move_x_spin = self._spin("builderMoveX", 0, 100_000)
        self.move_x_spin.setPrefix("X ")
        self.move_y_spin = self._spin("builderMoveY", 0, 100_000)
        self.move_y_spin.setPrefix("Y ")
        row = QHBoxLayout()
        row.addWidget(self.move_x_spin)
        row.addWidget(self.move_y_spin)
        row.addStretch(1)
        layout.addLayout(row)
        move_hint = QLabel(
            "X = horizontal position, Y = vertical position.",
            self,
            objectName="moveFieldHint",
        )
        move_hint.setWordWrap(True)
        layout.addWidget(move_hint)
        layout.addStretch(1)
        return page

    def _build_find_page(self) -> QWidget:
        page, layout = self._page("Find a color in a box, then click it")
        hint = QLabel(
            "Palette = colors of the object. Scan box = where to look.",
            self,
            objectName="sectionHint",
        )
        hint.setWordWrap(True)
        layout.addWidget(hint)
        guided_hint = QLabel(
            "Guided capture: pick object colors, then pick scan box, then Test scan.",
            self,
            objectName="findGuidedHint",
        )
        guided_hint.setWordWrap(True)
        layout.addWidget(guided_hint)

        self.find_canvas = ThumbnailCanvas(parent=self)
        self.find_canvas.pixel_clicked.connect(self._find_canvas_clicked)
        layout.addWidget(self.find_canvas)

        mode_row = QHBoxLayout()
        mode_row.addWidget(QLabel("Match by:", self))
        self.find_mode_combo = QComboBox(self, objectName="builderFindMode")
        self.find_mode_combo.addItem("Colors palette", "color")
        self.find_mode_combo.addItem("Image template", "image")
        self.find_mode_combo.setMinimumHeight(32)
        self.find_mode_combo.setAccessibleName("Match by")
        self.find_mode_combo.currentIndexChanged.connect(self._on_find_mode_changed)
        mode_row.addWidget(self.find_mode_combo)
        mode_row.addStretch(1)
        layout.addLayout(mode_row)

        advanced = CollapsibleSection("Advanced find options", expanded=False, parent=self)

        self.find_image_group = QWidget(self)
        image_layout = QVBoxLayout(self.find_image_group)
        image_layout.setContentsMargins(0, 0, 0, 0)
        image_layout.setSpacing(6)
        image_row = QHBoxLayout()
        self.find_pick_image_button = self._small_button("Pick image", "builderPickImage")
        self.find_pick_image_button.setToolTip(
            "Drag over the object to capture it as a template image."
        )
        self.find_pick_image_button.clicked.connect(self._find_pick_image)
        self.find_template_preview = QLabel(self.find_image_group)
        self.find_template_preview.setFixedSize(120, 70)
        self.find_template_preview.setStyleSheet("border: 1px solid #5F6B68;")
        self.find_template_label = QLabel(
            "(no image picked)", self.find_image_group, objectName="sectionHint"
        )
        self.find_template_label.setWordWrap(True)
        image_row.addWidget(self.find_pick_image_button)
        image_row.addWidget(self.find_template_preview)
        image_row.addWidget(self.find_template_label, 1)
        image_layout.addLayout(image_row)
        thresh_row = QHBoxLayout()
        thresh_row.addWidget(QLabel("Similarity:", self))
        self.find_threshold_spin = self._spin("builderFindThreshold", 50, 100, 90, "%")
        thresh_row.addWidget(self.find_threshold_spin)
        thresh_row.addWidget(QLabel("Click:", self))
        self.find_click_at_combo = QComboBox(self, objectName="builderFindClickAt")
        self.find_click_at_combo.addItem("Match center", "center")
        self.find_click_at_combo.addItem("Top-left", "top_left")
        self.find_click_at_combo.addItem("Custom offset", "custom")
        self.find_click_at_combo.setMinimumHeight(32)
        self.find_click_at_combo.setAccessibleName("Click point in match")
        self.find_click_at_combo.currentIndexChanged.connect(lambda *_a: self._apply_inspector())
        thresh_row.addWidget(self.find_click_at_combo)
        self.find_offset_x_spin = self._spin("builderFindOffsetX", -100_000, 100_000)
        self.find_offset_x_spin.setPrefix("OX ")
        self.find_offset_y_spin = self._spin("builderFindOffsetY", -100_000, 100_000)
        self.find_offset_y_spin.setPrefix("OY ")
        thresh_row.addWidget(self.find_offset_x_spin)
        thresh_row.addWidget(self.find_offset_y_spin)
        thresh_row.addStretch(1)
        advanced.add_layout(thresh_row)
        scale_row = QHBoxLayout()
        scale_row.addWidget(QLabel("Scales:", self))
        self.find_scale_combo = QComboBox(self, objectName="builderFindScale")
        self.find_scale_combo.addItem("Single (100%)", "single")
        self.find_scale_combo.addItem("Multi (75/100/150%)", "multi")
        self.find_scale_combo.setMinimumHeight(32)
        self.find_scale_combo.setAccessibleName("Template scale search")
        self.find_scale_combo.currentIndexChanged.connect(lambda *_a: self._apply_inspector())
        scale_row.addWidget(self.find_scale_combo)
        self.find_grayscale_check = QCheckBox(
            "Grayscale match", self, objectName="builderFindGrayscale"
        )
        self.find_grayscale_check.toggled.connect(lambda *_a: self._apply_inspector())
        scale_row.addWidget(self.find_grayscale_check)
        scale_row.addStretch(1)
        advanced.add_layout(scale_row)
        layout.addWidget(self.find_image_group)

        row = QHBoxLayout()
        self.find_pick_object_button = self._small_button("Pick object colors", "builderPickObject")
        self.find_pick_object_button.clicked.connect(self._find_pick_object)
        self.find_pick_scan_button = self._small_button("Pick scan box", "builderPickScan")
        self.find_pick_scan_button.clicked.connect(self._find_pick_scan)
        self.find_test_scan_button = self._small_button("Test scan", "builderTestScan")
        self.find_test_scan_button.clicked.connect(self._find_test_scan)
        row.addWidget(self.find_pick_object_button)
        row.addWidget(self.find_pick_scan_button)
        row.addWidget(self.find_test_scan_button)
        row.addStretch(1)
        layout.addLayout(row)

        palette_row = QHBoxLayout()
        self.find_palette_label = QLabel("Palette:", self)
        palette_row.addWidget(self.find_palette_label)
        self.find_palette_row = QWidget(self, objectName="builderPaletteRow")
        self.find_palette_layout = QHBoxLayout(self.find_palette_row)
        self.find_palette_layout.setContentsMargins(0, 0, 0, 0)
        self.find_palette_layout.setSpacing(4)
        palette_row.addWidget(self.find_palette_row, 1)
        layout.addLayout(palette_row)

        scan_row = QHBoxLayout()
        scan_row.addWidget(QLabel("Scan box:", self))
        self.find_x_spin = self._find_spin("X", 0)
        self.find_y_spin = self._find_spin("Y", 0)
        self.find_w_spin = self._find_spin("W", 300, lo=1)
        self.find_h_spin = self._find_spin("H", 180, lo=1)
        for spin in (self.find_x_spin, self.find_y_spin, self.find_w_spin, self.find_h_spin):
            scan_row.addWidget(spin)
        scan_row.addStretch(1)
        layout.addLayout(scan_row)

        box_row = QHBoxLayout()
        box_row.addWidget(QLabel("Named box:", self))
        self.find_box_combo = QComboBox(self, objectName="builderBoxCombo")
        self.find_box_combo.setMinimumHeight(32)
        self.find_box_combo.setAccessibleName("Named scan box")
        self.find_box_combo.setMinimumWidth(140)
        self.find_box_combo.currentIndexChanged.connect(self._find_apply_named_box)
        self.find_save_box_button = self._small_button("Save box…", "builderSaveBox")
        self.find_save_box_button.clicked.connect(self._find_save_named_box)
        box_row.addWidget(self.find_box_combo)
        box_row.addWidget(self.find_save_box_button)
        box_row.addStretch(1)
        advanced.add_layout(box_row)

        opt_row = QHBoxLayout()
        self.find_button_combo = self._button_combo("builderFindButton")
        self.find_tolerance_spin = self._spin("builderFindTolerance", 0, 64, 5)
        self.find_not_found_combo = QComboBox(self, objectName="builderFindNotFound")
        self.find_not_found_combo.addItem("If no match: skip step", "skip")
        self.find_not_found_combo.addItem("If no match: stop macro", "stop")
        self.find_not_found_combo.setMinimumHeight(32)
        self.find_not_found_combo.setAccessibleName("If no match")
        self.find_not_found_combo.currentIndexChanged.connect(lambda *_a: self._apply_inspector())
        opt_row.addWidget(QLabel("Button:", self))
        opt_row.addWidget(self.find_button_combo)
        self.find_tolerance_label = QLabel("Tolerance:", self)
        opt_row.addWidget(self.find_tolerance_label)
        opt_row.addWidget(self.find_tolerance_spin)
        opt_row.addStretch(1)
        advanced.add_layout(opt_row)
        advanced.add_widget(self.find_not_found_combo)
        layout.addWidget(advanced)
        layout.addStretch(1)
        # The find inspector is tall (canvas + palette + boxes); let it scroll
        # inside the stack page instead of compressing/overlapping rows.
        scroll = QScrollArea(self)
        scroll.setObjectName("findInspectorScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(page)
        return scroll

    def _find_spin(self, prefix: str, value: int, lo: int = 0) -> QSpinBox:
        spin = self._spin(f"builderFind{prefix}", lo, 100_000, value)
        spin.setPrefix(f"{prefix} ")
        spin.setObjectName(f"macroFind{prefix}Spin")
        return spin

    # -- step list -------------------------------------------------------------------
    def result_steps(self) -> list:
        return list(self._steps)

    def _item_text(self, index: int) -> str:
        from steadyclick.core.macro import step_display_label

        step = self._steps[index]
        total_ms = 0
        unknown = False
        for prior in self._steps[: index + 1]:
            if isinstance(prior, DelayStep):
                total_ms += prior.ms
            elif isinstance(prior, ChordStep):
                total_ms += prior.hold_ms
            elif isinstance(prior, (FindColorStep, ImageMatchStep)):
                unknown = True
                break
        estimate = "…" if unknown else format_duration_ms(total_ms)
        return f"{step_display_label(step)}  ·  +{estimate}"

    def _refresh_list(self, select_row: int | None = None) -> None:
        if hasattr(self, "builderEmptyHint"):
            self.builderEmptyHint.setVisible(not self._steps)
        self.step_list.clear()
        for index, step in enumerate(self._steps):
            item = QListWidgetItem(self._item_text(index))
            item.setData(Qt.ItemDataRole.UserRole, step)
            if isinstance(step, SectionStep):
                font = item.font()
                font.setBold(True)
                item.setFont(font)
            self.step_list.addItem(item)
        self._refresh_outline()
        self._apply_section_visibility()
        if select_row is not None and 0 <= select_row < len(self._steps):
            self.step_list.setCurrentRow(select_row)
        self._on_selection_changed()

    def _refresh_outline(self) -> None:
        if not hasattr(self, "section_outline_combo"):
            return
        self.section_outline_combo.blockSignals(True)
        try:
            self.section_outline_combo.clear()
            self.section_outline_combo.addItem("Jump to section…", -1)
            for row, step in enumerate(self._steps):
                if isinstance(step, SectionStep):
                    self.section_outline_combo.addItem(step.name, row)
        finally:
            self.section_outline_combo.blockSignals(False)

    def _jump_to_section(self, index: int) -> None:
        row = self.section_outline_combo.itemData(index)
        if isinstance(row, int) and row >= 0:
            # Expand ancestors: unhide by expanding the target section's parent chain is implicit —
            # section rows themselves are never hidden, so just select it.
            self.step_list.setCurrentRow(row)

    def _apply_section_visibility(self) -> None:
        query = ""
        if hasattr(self, "search_edit"):
            query = self.search_edit.text().strip().lower()
        collapsed = False
        for row, step in enumerate(self._steps):
            item = self.step_list.item(row)
            if item is None:
                continue
            if isinstance(step, SectionStep):
                collapsed = id(step) in self._collapsed_sections and not query
                item.setHidden(False)
            else:
                searchable = f"{type(step).__name__} {step.describe()}".lower()
                item.setHidden(collapsed or (bool(query) and query not in searchable))
        if hasattr(self, "section_toggle_button"):
            selected = self._selected_index()
            is_section = selected >= 0 and isinstance(self._steps[selected], SectionStep)
            self.section_toggle_button.setEnabled(is_section)

    def _toggle_current_section(self) -> None:
        index = self._selected_index()
        if index < 0 or not isinstance(self._steps[index], SectionStep):
            return
        key = id(self._steps[index])
        if key in self._collapsed_sections:
            self._collapsed_sections.discard(key)
        else:
            self._collapsed_sections.add(key)
        self._apply_section_visibility()

    def _add_section_step(self) -> None:
        name, ok = QInputDialog.getText(self, "New section", "Section name:")
        if not ok or not name.strip():
            return
        self._gallery_add(SectionStep(name.strip()))

    def _sync_from_list(self) -> None:
        steps = []
        for row in range(self.step_list.count()):
            step = self.step_list.item(row).data(Qt.ItemDataRole.UserRole)
            if step is None:
                return
            steps.append(step)
        if len(steps) == len(self._steps) and steps != self._steps:
            self._push_undo()
            self._steps = steps
        self._load_current_inspector()

    def _push_undo(self) -> None:
        self._undo_stack.append(list(self._steps))
        if len(self._undo_stack) > 50:
            self._undo_stack.pop(0)
        self._redo_stack.clear()
        self._update_undo_buttons()

    def _checkpoint_inspector(self) -> None:
        """First edit of the currently loaded step pushes one undo snapshot."""
        if self._inspector_checkpoint_pending:
            self._push_undo()
            self._inspector_checkpoint_pending = False

    def _update_undo_buttons(self) -> None:
        if hasattr(self, "undo_button"):
            self.undo_button.setEnabled(bool(self._undo_stack))
            self.redo_button.setEnabled(bool(self._redo_stack))

    def _undo(self) -> None:
        if not self._undo_stack:
            return
        self._redo_stack.append(list(self._steps))
        row = self._selected_index()
        self._steps = self._undo_stack.pop()
        if self._steps:
            row = max(0, min(row if row >= 0 else 0, len(self._steps) - 1))
        self._inspector_checkpoint_pending = False
        self._refresh_list(select_row=row if self._steps else None)
        self._update_undo_buttons()

    def _redo(self) -> None:
        if not self._redo_stack:
            return
        self._undo_stack.append(list(self._steps))
        row = self._selected_index()
        self._steps = self._redo_stack.pop()
        if self._steps:
            row = max(0, min(row if row >= 0 else 0, len(self._steps) - 1))
        self._inspector_checkpoint_pending = False
        self._refresh_list(select_row=row if self._steps else None)
        self._update_undo_buttons()

    def _update_list_item(self, index: int) -> None:
        """Refresh one row in place (keeps long lists responsive while editing)."""
        if not (0 <= index < self.step_list.count()):
            return
        item = self.step_list.item(index)
        item.setText(self._item_text(index))
        item.setData(Qt.ItemDataRole.UserRole, self._steps[index])

    def _selected_index(self) -> int:
        row = self.step_list.currentRow()
        return row if 0 <= row < len(self._steps) else -1

    def set_recording_state(self, active: bool) -> None:
        if hasattr(self, "record_button"):
            self.record_button.setText("Stop & review" if active else "Record")
            self.record_button.setAccessibleName(
                "Stop recording and review" if active else "Record macro actions"
            )
        if active and hasattr(self, "post_record_row"):
            self.post_record_row.setVisible(False)

    def show_post_record_review(self, count: int) -> None:
        self._last_recorded_count = max(0, int(count))
        if self._last_recorded_count <= 0:
            if hasattr(self, "post_record_row"):
                self.post_record_row.setVisible(False)
            return
        if hasattr(self, "post_record_label"):
            self.post_record_label.setText(
                f"Recorded {self._last_recorded_count} steps. Review them, then Play or Save."
            )
        if hasattr(self, "post_record_row"):
            self.post_record_row.setVisible(True)

    def _undo_last_recording(self) -> None:
        n = min(self._last_recorded_count, len(self._steps))
        if n <= 0:
            return
        del self._steps[len(self._steps) - n :]
        self._last_recorded_count = 0
        if hasattr(self, "post_record_row"):
            self.post_record_row.setVisible(False)
        self._refresh_list(select_row=len(self._steps) - 1 if self._steps else None)
        self.status_label.setText("Recording undone.")

    def _insert_steps(self, steps) -> None:
        if not steps:
            return
        self._push_undo()
        start = len(self._steps)
        self._steps.extend(steps)
        self._refresh_list(select_row=start)

    def _insert_template(self, kind: str) -> None:
        if kind == "click3":
            self._insert_steps([ClickStep(), ClickStep(), ClickStep()])
        elif kind == "wait_find":
            self._insert_steps([DelayStep(500), FindColorStep()])
        elif kind == "repeat_fixed":
            self._insert_steps([ClickStep(x=0, y=0) for _ in range(10)])
        elif kind == "find_image":
            self._insert_steps([ImageMatchStep()])

    def _show_shortcuts_help(self) -> None:
        QMessageBox.information(
            self,
            "Keyboard shortcuts",
            "Ctrl+Z — Undo\n"
            "Ctrl+Y — Redo\n"
            "Ctrl+D — Duplicate selected step(s)\n"
            "Delete — Delete selected step(s)\n"
            "Drag steps to reorder; search filters the list.",
        )

    def _gallery_add(self, step) -> None:
        self._push_undo()
        self._steps.append(step)
        self._refresh_list(select_row=len(self._steps) - 1)

    def _select_row_range(self, start: int, count: int) -> None:
        if count <= 0 or start < 0 or start >= self.step_list.count():
            return
        self.step_list.clearSelection()
        self.step_list.setCurrentRow(start)
        for row in range(start, min(start + count, self.step_list.count())):
            self.step_list.item(row).setSelected(True)

    def _selected_rows(self) -> list[int]:
        return sorted(idx.row() for idx in self.step_list.selectedIndexes())

    def _move_step(self, delta: int) -> None:
        rows = self._selected_rows() or (
            [self._selected_index()] if self._selected_index() >= 0 else []
        )
        if not rows:
            return
        selected = [self._steps[r] for r in rows]
        remaining = [s for i, s in enumerate(self._steps) if i not in set(rows)]
        if delta < 0:
            insert_at = max(0, rows[0] + delta)
            if insert_at == rows[0]:
                return  # already at the top
        else:
            insert_at = rows[-1] + delta - len(rows) + 1
            insert_at = min(insert_at, len(remaining))
            if insert_at == rows[0]:
                return  # already at the bottom
        self._push_undo()
        self._steps = remaining[:insert_at] + selected + remaining[insert_at:]
        self._refresh_list(select_row=insert_at)
        self._select_row_range(insert_at, len(selected))

    def _duplicate_step(self) -> None:
        rows = self._selected_rows() or (
            [self._selected_index()] if self._selected_index() >= 0 else []
        )
        if not rows:
            return
        self._push_undo()
        copies = [step_from_dict(step_to_dict(self._steps[r])) for r in rows]
        insert_at = rows[-1] + 1
        for offset, copied in enumerate(copies):
            self._steps.insert(insert_at + offset, copied)
        self._refresh_list(select_row=insert_at)
        self._select_row_range(insert_at, len(copies))

    def _delete_step(self) -> None:
        rows = self._selected_rows() or (
            [self._selected_index()] if self._selected_index() >= 0 else []
        )
        if not rows:
            return
        self._push_undo()
        for row in sorted(rows, reverse=True):
            del self._steps[row]
        select = min(rows[0], len(self._steps) - 1) if self._steps else None
        self._refresh_list(select_row=select)

    def _copy_selected(self) -> None:
        rows = self._selected_rows() or (
            [self._selected_index()] if self._selected_index() >= 0 else []
        )
        if not rows:
            return
        self._clipboard[:] = [step_from_dict(step_to_dict(self._steps[r])) for r in rows]

    def _paste_copied(self) -> None:
        if not self._clipboard:
            return
        self._push_undo()
        current = self._selected_index()
        insert_at = current + 1 if current >= 0 else len(self._steps)
        pasted = [step_from_dict(step_to_dict(s)) for s in self._clipboard]
        for offset, step in enumerate(pasted):
            self._steps.insert(insert_at + offset, step)
        self._refresh_list(select_row=insert_at)
        self._select_row_range(insert_at, len(pasted))

    # -- inspector ---------------------------------------------------------------------
    def _page_for(self, step) -> int:
        if isinstance(step, (FindColorStep, ImageMatchStep)):
            return 2
        if isinstance(step, DelayStep):
            return 3
        if isinstance(step, (KeyStep, ChordStep)):
            return 4
        if isinstance(step, MoveStep):
            return 5
        if isinstance(step, ClickStep):
            return 1 if step.is_fixed else 0
        return 0

    def _on_selection_changed(self) -> None:
        index = self._selected_index()
        has = index >= 0
        self.duplicate_button.setEnabled(has)
        self.delete_button.setEnabled(has)
        self.move_up_button.setEnabled(index > 0)
        self.move_down_button.setEnabled(0 <= index < len(self._steps) - 1)
        self._load_current_inspector()
        self._apply_section_visibility()

    def _load_current_inspector(self) -> None:
        index = self._selected_index()
        total = len(self._steps)
        if hasattr(self, "builderStepPosition"):
            if index < 0 or index >= total:
                self.builderStepPosition.setText("No step selected")
            else:
                self.builderStepPosition.setText(f"Step {index + 1} of {total}")
        if hasattr(self, "builderStepSummary"):
            if index < 0 or index >= total:
                self.builderStepSummary.setText("Select a step to see its details.")
            else:
                self.builderStepSummary.setText(self._steps[index].describe())
        if index < 0 or index >= total:
            return
        self._inspector_checkpoint_pending = True
        step = self._steps[index]
        self._syncing = True
        try:
            self.inspector_stack.setCurrentIndex(self._page_for(step))
            if isinstance(step, ImageMatchStep):
                self._load_image_controls(step)
            elif isinstance(step, FindColorStep):
                self._load_find_controls(step)
            elif isinstance(step, DelayStep):
                self.delay_spin.setValue(step.ms)
            elif isinstance(step, ChordStep):
                self.key_edit.setText(step.spec)
                self.chord_hold_spin.setValue(step.hold_ms)
            elif isinstance(step, KeyStep):
                self.key_edit.setText(step.spec)
                self.chord_hold_spin.setValue(0)
            elif isinstance(step, MoveStep):
                self.move_x_spin.setValue(step.x)
                self.move_y_spin.setValue(step.y)
            elif isinstance(step, ClickStep):
                if step.is_fixed:
                    self._set_combo(self.fixed_button_combo, step.button.value)
                    self.fixed_x_spin.setValue(step.x or 0)
                    self.fixed_y_spin.setValue(step.y or 0)
                else:
                    self._set_combo(self.click_button_combo, step.button.value)
        finally:
            self._syncing = False

    @staticmethod
    def _set_combo(combo: QComboBox, value: str) -> None:
        index = combo.findData(value)
        if index >= 0:
            combo.setCurrentIndex(index)

    def _combo_button(self, combo: QComboBox) -> MouseButton:
        return MouseButton.from_value(combo.currentData())

    def _apply_inspector(self) -> None:
        if self._syncing:
            return
        index = self._selected_index()
        if index < 0:
            return
        step = self._steps[index]
        self._checkpoint_inspector()
        page = self.inspector_stack.currentIndex()
        try:
            if page == 0 and isinstance(step, ClickStep):
                self._steps[index] = replace(
                    step, button=self._combo_button(self.click_button_combo)
                )
            elif page == 1 and isinstance(step, ClickStep):
                self._steps[index] = replace(
                    step,
                    button=self._combo_button(self.fixed_button_combo),
                    x=self.fixed_x_spin.value(),
                    y=self.fixed_y_spin.value(),
                )
            elif page == 2 and isinstance(step, (FindColorStep, ImageMatchStep)):
                self._apply_find_controls(index, step)
                return  # find apply refreshes list itself on palette changes
            elif page == 3 and isinstance(step, DelayStep):
                self._steps[index] = replace(step, ms=self.delay_spin.value())
            elif page == 4 and isinstance(step, (KeyStep, ChordStep)):
                from steadyclick.core.hotkeys import normalize_hotkey

                spec = normalize_hotkey(self.key_edit.text().strip())
                if isinstance(step, ChordStep):
                    self._steps[index] = replace(
                        step, spec=spec, hold_ms=self.chord_hold_spin.value()
                    )
                else:
                    self._steps[index] = replace(step, spec=spec)
                self.status_label.setText("")
                self._update_list_item(index)
                return
            elif page == 5 and isinstance(step, MoveStep):
                self._steps[index] = replace(
                    step, x=self.move_x_spin.value(), y=self.move_y_spin.value()
                )
            else:
                return
        except ValueError as exc:
            self.status_label.setText(f"Not applied: {exc}")
            return
        self._update_list_item(index)

    def _fixed_from_cursor(self) -> None:
        x, y = self._runner.mouse_position()
        self._syncing = True
        try:
            self.fixed_x_spin.setValue(x)
            self.fixed_y_spin.setValue(y)
        finally:
            self._syncing = False
        self._apply_inspector()

    # -- find-color inspector ------------------------------------------------------------
    def _find_region(self) -> tuple[int, int, int, int]:
        return (
            self.find_x_spin.value(),
            self.find_y_spin.value(),
            self.find_w_spin.value(),
            self.find_h_spin.value(),
        )

    def _set_find_mode_visibility(self, mode: str) -> None:
        self.find_image_group.setVisible(mode == "image")
        for widget in (
            self.find_pick_object_button,
            self.find_palette_row,
            self.find_palette_label,
            self.find_tolerance_label,
            self.find_tolerance_spin,
        ):
            widget.setVisible(mode == "color")

    def _on_find_mode_changed(self, _index: int = -1) -> None:
        if self._syncing:
            return
        self._set_find_mode_visibility(str(self.find_mode_combo.currentData()))
        self._apply_inspector()

    def _load_find_controls(self, step: FindColorStep) -> None:
        x, y, w, h = step.region
        self.find_x_spin.setValue(x)
        self.find_y_spin.setValue(y)
        self.find_w_spin.setValue(w)
        self.find_h_spin.setValue(h)
        self.find_tolerance_spin.setValue(step.tolerance)
        self._set_combo(self.find_button_combo, step.button.value)
        self._set_combo(self.find_not_found_combo, step.on_not_found)
        self._set_combo(self.find_mode_combo, "color")
        self._set_find_mode_visibility("color")
        if not self._find_palette_dirty:
            self._find_palette = list(step.palette)
            self._refresh_find_swatches()
        self._refresh_canvas()

    def _load_image_controls(self, step: ImageMatchStep) -> None:
        x, y, w, h = step.region
        self.find_x_spin.setValue(x)
        self.find_y_spin.setValue(y)
        self.find_w_spin.setValue(w)
        self.find_h_spin.setValue(h)
        self.find_threshold_spin.setValue(int(round(step.threshold * 100)))
        self._set_combo(self.find_button_combo, step.button.value)
        self._set_combo(self.find_not_found_combo, step.on_not_found)
        self._set_combo(self.find_click_at_combo, step.click_at)
        self._set_combo(self.find_scale_combo, step.scale_mode)
        self.find_grayscale_check.setChecked(step.grayscale)
        self.find_offset_x_spin.setValue(step.offset_x)
        self.find_offset_y_spin.setValue(step.offset_y)
        self._update_offset_enabled()
        self._set_combo(self.find_mode_combo, "image")
        self._set_find_mode_visibility("image")
        self._image_template_name = step.template
        self._image_dirty = False
        self.find_template_label.setText(step.template)
        self._refresh_template_preview()
        self._refresh_canvas()

    def _update_offset_enabled(self) -> None:
        custom = str(self.find_click_at_combo.currentData()) == "custom"
        self.find_offset_x_spin.setEnabled(custom)
        self.find_offset_y_spin.setEnabled(custom)

    def _templates_dir(self):
        return self._store.path.parent / "templates"

    def _refresh_template_preview(self) -> None:
        name = self._image_template_name
        path = self._templates_dir() / name if name else None
        if path is not None and path.exists():
            try:
                frame = load_image_frame(path)
                pixmap = QPixmap.fromImage(_frame_to_qimage(frame)).scaled(
                    self.find_template_preview.size(),
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
                self.find_template_preview.setPixmap(pixmap)
                return
            except Exception:
                pass
        self.find_template_preview.clear()

    def _apply_find_controls(self, index: int, step) -> None:
        mode = str(self.find_mode_combo.currentData())
        if mode == "image":
            template_name = self._image_template_name or (
                step.template if isinstance(step, ImageMatchStep) else ""
            )
            if not template_name:
                self.status_label.setText(
                    "Pick an image first (Pick image), then it can be matched."
                )
                self._syncing = True
                try:
                    self._set_combo(self.find_mode_combo, "color")
                finally:
                    self._syncing = False
                self._set_find_mode_visibility("color")
                return
            self._steps[index] = ImageMatchStep(
                button=self._combo_button(self.find_button_combo),
                region=self._find_region(),
                template=template_name,
                threshold=self.find_threshold_spin.value() / 100.0,
                click_at=str(self.find_click_at_combo.currentData()),
                offset_x=self.find_offset_x_spin.value(),
                offset_y=self.find_offset_y_spin.value(),
                on_not_found=str(self.find_not_found_combo.currentData()),
                scale_mode=str(self.find_scale_combo.currentData()),
                grayscale=self.find_grayscale_check.isChecked(),
            )
            self._image_dirty = False
            self._update_list_item(index)
            self._update_offset_enabled()
            self._refresh_canvas()
            return
        # color mode
        if isinstance(step, ImageMatchStep):
            if not self._find_palette:
                self.status_label.setText("Capture object colors first (Pick object colors).")
                self._syncing = True
                try:
                    self._set_combo(self.find_mode_combo, "image")
                finally:
                    self._syncing = False
                self._set_find_mode_visibility("image")
                return
            palette = tuple(self._find_palette)
        else:
            if self._find_palette_dirty and not self._find_palette:
                self.status_label.setText("Palette is empty — capture colors first.")
                return
            palette = tuple(self._find_palette) if self._find_palette_dirty else step.palette
        self._steps[index] = FindColorStep(
            button=self._combo_button(self.find_button_combo),
            region=self._find_region(),
            palette=palette,
            tolerance=self.find_tolerance_spin.value(),
            on_not_found=str(self.find_not_found_combo.currentData()),
        )
        self._find_palette_dirty = False
        self._update_list_item(index)
        self._refresh_canvas()

    def _find_pick_image(self) -> None:
        region = self._pick_region()
        if region is None:
            return
        try:
            frame = self._runner.capture_region(region)
        except Exception as exc:
            self.status_label.setText(f"Capture failed: {exc}")
            return
        name = self._save_template_frame(frame)
        self._image_template_name = name
        self._image_dirty = True
        self._find_frame = frame
        self._find_match = None
        self._find_match_rect = None
        self.find_template_label.setText(name)
        self._refresh_template_preview()
        self._syncing = True
        try:
            self._set_combo(self.find_mode_combo, "image")
        finally:
            self._syncing = False
        self._set_find_mode_visibility("image")
        self._refresh_canvas()
        self.status_label.setText(
            f"Picked image {name}. Set the scan box and threshold, then Test scan."
        )
        self._apply_inspector()

    def _save_template_frame(self, frame) -> str:
        directory = self._templates_dir()
        directory.mkdir(parents=True, exist_ok=True)
        name = f"template-{int(time.time() * 1000)}.png"
        _frame_to_qimage(frame).save(str(directory / name), "PNG")
        return name

    def _refresh_canvas(self) -> None:
        self.find_canvas.set_frame(
            self._find_frame, self._find_region(), self._find_match, self._find_match_rect
        )

    def _find_pick_object(self) -> None:
        region = self._pick_region()
        if region is None:
            return
        try:
            frame = self._runner.capture_region(region)
        except Exception as exc:
            self.status_label.setText(f"Capture failed: {exc}")
            return
        palette = list(extract_palette(frame))
        if not palette:
            self.status_label.setText("No colors found in that region.")
            return
        self._find_frame = frame
        self._find_palette = palette
        self._find_palette_dirty = True
        self._find_match = None
        self._refresh_find_swatches()
        self._refresh_canvas()
        self.status_label.setText(
            f"Captured {len(palette)} colors. Click the thumbnail to add a color, "
            "click a swatch to remove one."
        )
        self._apply_inspector()

    def _find_pick_scan(self) -> None:
        region = self._pick_region()
        if region is None:
            return
        x, y, w, h = region
        self._syncing = True
        try:
            self.find_x_spin.setValue(x)
            self.find_y_spin.setValue(y)
            self.find_w_spin.setValue(w)
            self.find_h_spin.setValue(h)
        finally:
            self._syncing = False
        self._refresh_canvas()
        self._apply_inspector()

    def _find_canvas_clicked(self, frame_x: int, frame_y: int) -> None:
        if str(self.find_mode_combo.currentData()) == "image":
            self.status_label.setText(
                "Switch to Colors mode to add palette colors from the canvas."
            )
            return
        if self._find_frame is None:
            return
        color = self._find_frame.pixel_at(frame_x, frame_y)
        if color not in self._find_palette:
            self._find_palette.append(color)
        self._find_palette_dirty = True
        self._refresh_find_swatches()
        self._apply_inspector()

    def _find_test_scan(self) -> None:
        if (
            str(self.find_mode_combo.currentData()) == "image"
            or isinstance(self._steps[self._selected_index()], ImageMatchStep)
            if self._selected_index() >= 0
            else False
        ):
            self._find_test_scan_image()
            return
        if not self._find_palette:
            self.status_label.setText("Capture object colors first (Pick object colors).")
            self._find_match = None
            self._refresh_canvas()
            return
        try:
            frame = self._runner.capture_region(self._find_region())
        except Exception as exc:
            self.status_label.setText(f"Test scan failed: {exc}")
            return
        self._find_frame = frame
        match = self._runner.find_color_match(
            self._find_region(), tuple(self._find_palette), self.find_tolerance_spin.value()
        )
        self._find_match = match
        self._refresh_canvas()
        if match is None:
            self.status_label.setText("No match in the scan box — nothing was clicked.")
        else:
            self.status_label.setText(
                f"Match found at ({match[0]}, {match[1]}) — nothing was clicked."
            )

    def _find_test_scan_image(self) -> None:
        index = self._selected_index()
        step = self._steps[index] if index >= 0 else None
        template_name = self._image_template_name or (
            step.template if isinstance(step, ImageMatchStep) else ""
        )
        if not template_name:
            self.status_label.setText("Pick an image first (Pick image).")
            return
        threshold = self.find_threshold_spin.value() / 100.0
        try:
            frame, best = self._runner.template_search(
                self._find_region(),
                template_name,
                scales=(0.75, 1.0, 1.5)
                if str(self.find_scale_combo.currentData()) == "multi"
                else (1.0,),
                grayscale=self.find_grayscale_check.isChecked(),
            )
        except Exception as exc:
            self.status_label.setText(f"Test scan failed: {exc}")
            return
        self._find_frame = frame
        if best is None:
            self._find_match = None
            self._find_match_rect = None
            self._refresh_canvas()
            self.status_label.setText("No match in the scan box — nothing was clicked.")
            return
        scale = frame.pixel_scale or 1.0
        rect_global = (
            frame.origin_x + int(round(best.x / scale)),
            frame.origin_y + int(round(best.y / scale)),
            max(1, int(round(best.width / scale))),
            max(1, int(round(best.height / scale))),
        )
        self._find_match_rect = rect_global
        if best.score < threshold:
            self._find_match = None
            self._refresh_canvas()
            self.status_label.setText(
                f"Best match {best.score:.0%} is below the "
                f"{threshold:.0%} threshold — nothing was clicked."
            )
            return
        if isinstance(step, ImageMatchStep):
            local = step.click_point(best)
        else:
            local = (best.x + best.width // 2, best.y + best.height // 2)
        self._find_match = (
            frame.origin_x + int(round(local[0] / scale)),
            frame.origin_y + int(round(local[1] / scale)),
        )
        self._refresh_canvas()
        scale_note = f" (scale ×{best.scale:g})" if best.scale != 1.0 else ""
        self.status_label.setText(
            f"Match found at ({self._find_match[0]}, {self._find_match[1]}) "
            f"({best.score:.0%}{scale_note}) — nothing was clicked."
        )

    def _refresh_find_swatches(self) -> None:
        if not hasattr(self, "find_palette_layout"):
            return
        layout = self.find_palette_layout
        while layout.count():
            item = layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.hide()
                widget.setParent(None)
                widget.deleteLater()
        if not self._find_palette:
            empty = QLabel("(none captured)", self.find_palette_row)
            empty.setObjectName("sectionHint")
            layout.addWidget(empty)
            return
        for index, (r, g, b) in enumerate(self._find_palette):
            swatch = QPushButton("", self.find_palette_row)
            swatch.setFixedSize(22, 22)
            swatch.setStyleSheet(f"background-color: rgb({r},{g},{b}); border: 1px solid #5F6B68;")
            swatch.setToolTip(f"rgb({r}, {g}, {b}) — click to remove")
            swatch.setAccessibleName(f"Remove color rgb({r}, {g}, {b})")
            swatch.clicked.connect(lambda _checked=False, i=index: self._find_remove_color(i))
            layout.addWidget(swatch)
        layout.addStretch(1)

    def _find_remove_color(self, index: int) -> None:
        if 0 <= index < len(self._find_palette):
            del self._find_palette[index]
            self._find_palette_dirty = True
            self._refresh_find_swatches()
            self._apply_inspector()

    def _refresh_boxes(self, select_name: str | None = None) -> None:
        if not hasattr(self, "find_box_combo"):
            return
        self.find_box_combo.blockSignals(True)
        try:
            self.find_box_combo.clear()
            self.find_box_combo.addItem("", "")
            self.find_box_combo.addItems(self._store.list_box_names())
            if select_name:
                index = self.find_box_combo.findText(select_name)
                if index >= 0:
                    self.find_box_combo.setCurrentIndex(index)
        finally:
            self.find_box_combo.blockSignals(False)

    def _find_apply_named_box(self, _index: int = -1) -> None:
        if self._syncing:
            return
        name = self.find_box_combo.currentText()
        box = self._store.get_box(name) if name else None
        if box is None:
            return
        x, y, w, h = box
        self._syncing = True
        try:
            self.find_x_spin.setValue(x)
            self.find_y_spin.setValue(y)
            self.find_w_spin.setValue(w)
            self.find_h_spin.setValue(h)
        finally:
            self._syncing = False
        self._refresh_canvas()
        self._apply_inspector()

    def _find_save_named_box(self) -> None:
        name, ok = QInputDialog.getText(self, "Save scan box", "Box name:")
        if not ok or not name.strip():
            return
        self._store.save_box(name.strip(), self._find_region())
        self._refresh_boxes(select_name=name.strip())
        self.status_label.setText(f"Saved scan box '{name.strip()}'.")
