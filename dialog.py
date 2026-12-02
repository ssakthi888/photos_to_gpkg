from qgis.core import QgsSettings
from qgis.gui import QgsFileWidget
from qgis.PyQt.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QListView,
    QListWidget,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QSpinBox,
    QTabWidget,
    QTreeView,
    QVBoxLayout,
    QWidget,
)

SETTINGS_PREFIX = "PhotosToGpkg/"


class PhotosToGpkgDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Photos to GPKG")
        self.setMinimumWidth(560)
        self.settings = QgsSettings()

        main_layout = QVBoxLayout(self)
        self.tabs = QTabWidget()

        # ================= TAB 1: IMPORT PHOTOS =================
        import_tab = QWidget()
        layout = QVBoxLayout(import_tab)

        # Multi-folder selector
        folder_group = QGroupBox("Input Photo Folder(s)")
        folder_v = QVBoxLayout(folder_group)
        self.folder_list = QListWidget()
        self.folder_list.setMaximumHeight(90)
        folder_v.addWidget(self.folder_list)

        f_btns = QHBoxLayout()
        btn_add = QPushButton("Add Folder(s)...")
        btn_remove = QPushButton("Remove Selected")
        btn_clear = QPushButton("Clear All")
        btn_add.clicked.connect(self._add_folder)
        btn_remove.clicked.connect(self._remove_selected_folder)
        btn_clear.clicked.connect(self.folder_list.clear)
        f_btns.addWidget(btn_add)
        f_btns.addWidget(btn_remove)
        f_btns.addWidget(btn_clear)
        folder_v.addLayout(f_btns)
        layout.addWidget(folder_group)

        # Multi-folder export mode
        mode_layout = QHBoxLayout()
        self.rb_combine = QRadioButton("Combine all folders into single GPKG(s)")
        self.rb_separate = QRadioButton("Separate GPKG(s) per folder")
        self.rb_combine.setChecked(True)
        mode_layout.addWidget(self.rb_combine)
        mode_layout.addWidget(self.rb_separate)
        layout.addLayout(mode_layout)

        # Export options
        export_group = QGroupBox("GeoPackage Export Options")
        export_form = QFormLayout(export_group)

        self.cb_no_photos = QCheckBox("Export GPKG without photos (metadata only)")
        self.cb_no_photos.setChecked(True)
        self.gpkg_no_photos = QgsFileWidget()
        self.gpkg_no_photos.setStorageMode(QgsFileWidget.StorageMode.SaveFile)
        self.gpkg_no_photos.setFilter("GeoPackage (*.gpkg)")
        export_form.addRow(self.cb_no_photos)
        self.lbl_no_photos = QLabel("Output Path:")
        export_form.addRow(self.lbl_no_photos, self.gpkg_no_photos)

        self.cb_with_photos = QCheckBox("Export GPKG with embedded photos (BLOB)")
        self.cb_with_photos.setChecked(True)
        self.gpkg_with_photos = QgsFileWidget()
        self.gpkg_with_photos.setStorageMode(QgsFileWidget.StorageMode.SaveFile)
        self.gpkg_with_photos.setFilter("GeoPackage (*.gpkg)")
        export_form.addRow(self.cb_with_photos)
        self.lbl_with_photos = QLabel("Output Path:")
        export_form.addRow(self.lbl_with_photos, self.gpkg_with_photos)

        # Output folder (only used in Separate per folder mode)
        self.lbl_out_dir = QLabel("Output Directory:")
        self.out_dir_widget = QgsFileWidget()
        self.out_dir_widget.setStorageMode(QgsFileWidget.StorageMode.GetDirectory)
        export_form.addRow(self.lbl_out_dir, self.out_dir_widget)

        self.cb_append = QCheckBox(
            "Append to existing GPKG (skip duplicates by filename, Date & Time)"
        )
        export_form.addRow(self.cb_append)
        layout.addWidget(export_group)

        # Compression & Watermark
        self.compress_group = QGroupBox("Embedded Photo Compression & Watermark (Pillow)")
        compress_form = QFormLayout(self.compress_group)

        self.max_size_spin = QSpinBox()
        self.max_size_spin.setRange(320, 4096)
        self.max_size_spin.setSingleStep(128)
        self.max_size_spin.setSuffix(" px")
        compress_form.addRow("Max Dimension:", self.max_size_spin)

        self.quality_spin = QSpinBox()
        self.quality_spin.setRange(10, 100)
        self.quality_spin.setSuffix(" %")
        compress_form.addRow("JPEG Quality:", self.quality_spin)

        self.cb_watermark = QCheckBox(
            "Add Date, Time & Lat/Lon footer bar below photos"
        )
        compress_form.addRow(self.cb_watermark)
        layout.addWidget(self.compress_group)

        # Viewer & Style options
        self.viewer_group = QGroupBox("Photo Viewer & Style Options (Saved in GPKG)")
        viewer_layout = QVBoxLayout(self.viewer_group)

        self.cb_instant_action = QCheckBox(
            "Instant Native Viewer (Prev/Next, Arrow keys, Double-click Full Screen)"
        )
        self.cb_show_attr_table = QCheckBox(
            "Show Attribute Table in Instant Viewer (editable when QGIS Pencil is ON)"
        )
        self.cb_html_form = QCheckBox("Show HTML preview in Attribute Form (Slower)")
        self.cb_map_tips = QCheckBox("Enable Map Tips on hover (Slight hover delay)")

        viewer_layout.addWidget(self.cb_instant_action)
        viewer_layout.addWidget(self.cb_show_attr_table)
        viewer_layout.addWidget(self.cb_html_form)
        viewer_layout.addWidget(self.cb_map_tips)
        layout.addWidget(self.viewer_group)

        self.load_layers_cb = QCheckBox("Add exported layer(s) to map canvas")
        self.load_layers_cb.setChecked(True)
        layout.addWidget(self.load_layers_cb)

        self.tabs.addTab(import_tab, "Import Photos")

        # ================= TAB 2: REMOVE PHOTOS FROM GPKG =================
        strip_tab = QWidget()
        strip_layout = QVBoxLayout(strip_tab)
        strip_info = QLabel(
            "Create a lightweight copy of an embedded-photo GeoPackage with all "
            "photo BLOBs removed and disk space compacted (VACUUM)."
        )
        strip_info.setWordWrap(True)
        strip_layout.addWidget(strip_info)

        strip_form = QFormLayout()
        self.strip_input_gpkg = QgsFileWidget()
        self.strip_input_gpkg.setStorageMode(QgsFileWidget.StorageMode.GetFile)
        self.strip_input_gpkg.setFilter("GeoPackage (*.gpkg)")
        strip_form.addRow("Input Embedded GPKG:", self.strip_input_gpkg)

        self.strip_output_gpkg = QgsFileWidget()
        self.strip_output_gpkg.setStorageMode(QgsFileWidget.StorageMode.SaveFile)
        self.strip_output_gpkg.setFilter("GeoPackage (*.gpkg)")
        strip_form.addRow("Output Clean GPKG:", self.strip_output_gpkg)
        strip_layout.addLayout(strip_form)

        self.strip_load_cb = QCheckBox("Add clean layer to map canvas")
        self.strip_load_cb.setChecked(True)
        strip_layout.addWidget(self.strip_load_cb)
        strip_layout.addStretch()
        self.tabs.addTab(strip_tab, "Remove Photos")

        # ================= TAB 3: BULK EXTRACT PHOTOS =================
        extract_tab = QWidget()
        extract_layout = QVBoxLayout(extract_tab)
        extract_info = QLabel(
            "Extract all embedded photos from a GeoPackage back into a folder as JPG files."
        )
        extract_info.setWordWrap(True)
        extract_layout.addWidget(extract_info)

        extract_form = QFormLayout()
        self.extract_input_gpkg = QgsFileWidget()
        self.extract_input_gpkg.setStorageMode(QgsFileWidget.StorageMode.GetFile)
        self.extract_input_gpkg.setFilter("GeoPackage (*.gpkg)")
        extract_form.addRow("Input Embedded GPKG:", self.extract_input_gpkg)

        self.extract_output_dir = QgsFileWidget()
        self.extract_output_dir.setStorageMode(QgsFileWidget.StorageMode.GetDirectory)
        extract_form.addRow("Output Photo Folder:", self.extract_output_dir)
        extract_layout.addLayout(extract_form)
        extract_layout.addStretch()
        self.tabs.addTab(extract_tab, "Extract Photos")

        main_layout.addWidget(self.tabs)

        # Load remembered settings
        self._load_settings()

        # Signals
        self.rb_combine.toggled.connect(self._toggle_inputs)
        self.cb_no_photos.toggled.connect(self._toggle_inputs)
        self.cb_with_photos.toggled.connect(self._toggle_inputs)
        self.cb_instant_action.toggled.connect(self._toggle_inputs)
        self._toggle_inputs()

        self.buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        self.buttons.accepted.connect(self._validate_and_accept)
        self.buttons.rejected.connect(self.reject)
        main_layout.addWidget(self.buttons)

    def _add_folder(self):
        last_dir = self.settings.value(SETTINGS_PREFIX + "last_dir", "", type=str)
        dlg = QFileDialog(self, "Select One or More Photo Folders", last_dir)
        dlg.setFileMode(QFileDialog.FileMode.Directory)
        dlg.setOption(QFileDialog.Option.ShowDirsOnly, True)
        dlg.setOption(QFileDialog.Option.DontUseNativeDialog, True)

        for view in dlg.findChildren((QListView, QTreeView)):
            view.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)

        if dlg.exec():
            selected = dlg.selectedFiles()
            existing = [
                self.folder_list.item(i).text()
                for i in range(self.folder_list.count())
            ]
            for folder in selected:
                if folder and folder not in existing:
                    self.folder_list.addItem(folder)
                    existing.append(folder)
            if selected:
                self.settings.setValue(SETTINGS_PREFIX + "last_dir", selected[0])

    def _remove_selected_folder(self):
        for item in self.folder_list.selectedItems():
            self.folder_list.takeItem(self.folder_list.row(item))

    def _load_settings(self):
        s = self.settings
        self.max_size_spin.setValue(s.value(SETTINGS_PREFIX + "max_size", 1024, type=int))
        self.quality_spin.setValue(s.value(SETTINGS_PREFIX + "quality", 70, type=int))
        self.cb_watermark.setChecked(s.value(SETTINGS_PREFIX + "watermark", False, type=bool))
        self.cb_instant_action.setChecked(s.value(SETTINGS_PREFIX + "instant_action", True, type=bool))
        self.cb_show_attr_table.setChecked(s.value(SETTINGS_PREFIX + "show_attr_table", True, type=bool))
        self.cb_html_form.setChecked(s.value(SETTINGS_PREFIX + "html_form", False, type=bool))
        self.cb_map_tips.setChecked(s.value(SETTINGS_PREFIX + "map_tips", False, type=bool))

    def _save_settings(self):
        s = self.settings
        s.setValue(SETTINGS_PREFIX + "max_size", self.max_size_spin.value())
        s.setValue(SETTINGS_PREFIX + "quality", self.quality_spin.value())
        s.setValue(SETTINGS_PREFIX + "watermark", self.cb_watermark.isChecked())
        s.setValue(SETTINGS_PREFIX + "instant_action", self.cb_instant_action.isChecked())
        s.setValue(SETTINGS_PREFIX + "show_attr_table", self.cb_show_attr_table.isChecked())
        s.setValue(SETTINGS_PREFIX + "html_form", self.cb_html_form.isChecked())
        s.setValue(SETTINGS_PREFIX + "map_tips", self.cb_map_tips.isChecked())

    def _toggle_inputs(self):
        combine = self.rb_combine.isChecked()
        no_photos = self.cb_no_photos.isChecked()
        with_photos = self.cb_with_photos.isChecked()

        self.lbl_no_photos.setVisible(combine)
        self.gpkg_no_photos.setVisible(combine)
        self.gpkg_no_photos.setEnabled(combine and no_photos)

        self.lbl_with_photos.setVisible(combine)
        self.gpkg_with_photos.setVisible(combine)
        self.gpkg_with_photos.setEnabled(combine and with_photos)

        self.lbl_out_dir.setVisible(not combine)
        self.out_dir_widget.setVisible(not combine)

        self.compress_group.setEnabled(with_photos)
        self.viewer_group.setEnabled(with_photos)
        self.cb_show_attr_table.setEnabled(with_photos and self.cb_instant_action.isChecked())

    def _validate_and_accept(self):
        tab = self.tabs.currentIndex()
        if tab == 0:
            if self.folder_list.count() == 0:
                QMessageBox.warning(self, "Missing Input", "Please add at least one photo folder.")
                return
            if not self.cb_no_photos.isChecked() and not self.cb_with_photos.isChecked():
                QMessageBox.warning(self, "No Export Selected", "Check at least one GeoPackage export option.")
                return
            if self.rb_combine.isChecked():
                if self.cb_no_photos.isChecked() and not self.gpkg_no_photos.filePath():
                    QMessageBox.warning(self, "Missing Output", "Specify the output path for GPKG without photos.")
                    return
                if self.cb_with_photos.isChecked() and not self.gpkg_with_photos.filePath():
                    QMessageBox.warning(self, "Missing Output", "Specify the output path for GPKG with photos.")
                    return
            else:
                if not self.out_dir_widget.filePath():
                    QMessageBox.warning(self, "Missing Output", "Specify the Output Directory for per-folder GPKGs.")
                    return
            self._save_settings()
        elif tab == 1:
            if not self.strip_input_gpkg.filePath() or not self.strip_output_gpkg.filePath():
                QMessageBox.warning(self, "Missing Path", "Specify both input and output GeoPackage paths.")
                return
        else:
            if not self.extract_input_gpkg.filePath() or not self.extract_output_dir.filePath():
                QMessageBox.warning(self, "Missing Path", "Specify both the input GeoPackage and output folder.")
                return

        self.accept()

    def get_values(self):
        tab = self.tabs.currentIndex()
        if tab == 0:
            folders = [self.folder_list.item(i).text() for i in range(self.folder_list.count())]
            return {
                "mode": "import",
                "folders": folders,
                "combine_mode": self.rb_combine.isChecked(),
                "output_dir": self.out_dir_widget.filePath(),
                "export_no_photos": self.cb_no_photos.isChecked(),
                "gpkg_no_photos": self.gpkg_no_photos.filePath(),
                "export_with_photos": self.cb_with_photos.isChecked(),
                "gpkg_with_photos": self.gpkg_with_photos.filePath(),
                "append_mode": self.cb_append.isChecked(),
                "max_size": self.max_size_spin.value(),
                "quality": self.quality_spin.value(),
                "watermark": self.cb_watermark.isChecked(),
                "instant_action": self.cb_instant_action.isChecked(),
                "show_attr_table": self.cb_show_attr_table.isChecked(),
                "html_form": self.cb_html_form.isChecked(),
                "map_tips": self.cb_map_tips.isChecked(),
                "load_layer": self.load_layers_cb.isChecked(),
            }
        if tab == 1:
            return {
                "mode": "strip",
                "input_gpkg": self.strip_input_gpkg.filePath(),
                "output_gpkg": self.strip_output_gpkg.filePath(),
                "load_layer": self.strip_load_cb.isChecked(),
            }
        return {
            "mode": "extract",
            "input_gpkg": self.extract_input_gpkg.filePath(),
            "output_folder": self.extract_output_dir.filePath(),
        }
