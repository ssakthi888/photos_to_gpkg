import io
import os
import shutil
import sqlite3
from PIL import Image, ImageDraw, ImageFont, ImageOps
from qgis import processing
from qgis.core import (
    QgsAction,
    QgsAttributeEditorField,
    QgsAttributeEditorHtmlElement,
    QgsCoordinateTransformContext,
    QgsEditFormConfig,
    QgsEditorWidgetSetup,
    QgsFeature,
    QgsField,
    QgsMarkerSymbol,
    QgsSingleSymbolRenderer,
    QgsVectorFileWriter,
    QgsVectorLayer,
)
from qgis.PyQt.QtCore import QByteArray, QDateTime, QVariant

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".heic", ".webp"}


INSTANT_VIEWER_ACTION_CODE = r"""
from qgis.core import QgsProject
from qgis.utils import iface
from qgis.PyQt.QtCore import Qt, QByteArray, QDate, QVariant
from qgis.PyQt.QtGui import QPixmap, QTransform
from qgis.PyQt.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QScrollArea, QFileDialog, QWidget, QSplitter, QTableWidget,
    QTableWidgetItem, QHeaderView, QMessageBox
)

SHOW_ATTR_TABLE = __SHOW_ATTR_TABLE__
layer = QgsProject.instance().mapLayer('[% @layer_id %]')
clicked_fid = [% $id %]

if layer:
    main_win = iface.mainWindow()
    dlg = getattr(main_win, '_gpkg_fast_photo_viewer', None)

    if dlg is not None and not hasattr(dlg, '_refresh_edit_state'):
        dlg.close()
        dlg = None

    if dlg is None:
        class _FastPhotoDialog(QDialog):
            def keyPressEvent(self, event):
                if event.key() == Qt.Key_Escape and self.isFullScreen():
                    self.toggle_fullscreen()
                    return
                if not self._attr_table.hasFocus() and self._attr_table.state() != QTableWidget.EditingState:
                    if event.key() == Qt.Key_Right:
                        self.step_feature(1)
                        return
                    if event.key() == Qt.Key_Left:
                        self.step_feature(-1)
                        return
                super().keyPressEvent(event)

            def toggle_fullscreen(self):
                if self.isFullScreen():
                    self.showNormal()
                    self._attr_table.setVisible(self._show_attr_table)
                    self._btn_bar_widget.show()
                else:
                    self.showFullScreen()
                    self._attr_table.hide()
                    self._btn_bar_widget.hide()
                self._fit_to_window()

            def _fit_to_window(self):
                if not hasattr(self, '_orig_pm') or self._orig_pm.isNull():
                    return
                tr = QTransform().rotate(self._rot)
                rot_pm = self._orig_pm.transformed(tr, Qt.SmoothTransformation)
                vp = self._scroll.viewport().size()
                if rot_pm.width() > 0 and rot_pm.height() > 0:
                    self._scale = min(
                        max(0.1, (vp.width() - 10) / rot_pm.width()),
                        max(0.1, (vp.height() - 10) / rot_pm.height()),
                    )
                self._render()

            def _render(self):
                tr = QTransform().rotate(self._rot)
                rot_pm = self._orig_pm.transformed(tr, Qt.SmoothTransformation)
                w = max(100, int(rot_pm.width() * self._scale))
                h = max(100, int(rot_pm.height() * self._scale))
                self._lbl.setPixmap(
                    rot_pm.scaled(w, h, Qt.KeepAspectRatio, Qt.SmoothTransformation)
                )

            def _on_item_changed(self, item):
                if not self._populating and item.column() == 1:
                    self._dirty = True

            def _refresh_edit_state(self):
                editable = bool(self._layer and self._layer.isEditable())
                self._save_btn.setEnabled(editable)
                self._save_btn.setToolTip(
                    'Apply edits to QGIS edit buffer' if editable
                    else 'Toggle Editing (yellow pencil) in QGIS to edit attributes'
                )
                self._attr_table.setHorizontalHeaderLabels([
                    'Attribute',
                    'Value (Editing ON)' if editable else 'Value (Read-Only — Turn on Pencil in QGIS)'
                ])
                self._populating = True
                for row in range(self._attr_table.rowCount()):
                    fname = self._attr_table.item(row, 0).text()
                    val_item = self._attr_table.item(row, 1)
                    if editable and fname != 'fid':
                        val_item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable | Qt.ItemIsEditable)
                    else:
                        val_item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                self._populating = False

            def _populate_attributes(self, feat):
                self._populating = True
                self._dirty = False
                self._attr_table.setRowCount(0)
                fields = feat.fields()
                row = 0
                for idx, field in enumerate(fields):
                    fname = field.name()
                    if fname == 'photo_blob':
                        continue
                    self._attr_table.insertRow(row)

                    name_item = QTableWidgetItem(fname)
                    name_item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                    self._attr_table.setItem(row, 0, name_item)

                    val = feat[idx]
                    if val is None or str(val) == 'NULL':
                        val_str = ''
                    elif isinstance(val, QDate):
                        val_str = val.toString('yyyy-MM-dd')
                    else:
                        val_str = str(val)

                    val_item = QTableWidgetItem(val_str)
                    self._attr_table.setItem(row, 1, val_item)
                    row += 1
                self._populating = False
                self._refresh_edit_state()

            def save_attributes(self):
                if not self._layer or self._current_fid is None:
                    return False
                if not self._layer.isEditable():
                    QMessageBox.information(
                        self, 'Read-Only Mode',
                        'Enable Toggle Editing (yellow pencil icon) on this layer in QGIS to edit attributes.'
                    )
                    return False
                try:
                    fields = self._layer.fields()
                    for row in range(self._attr_table.rowCount()):
                        fname = self._attr_table.item(row, 0).text()
                        val_text = self._attr_table.item(row, 1).text().strip()
                        idx = fields.indexOf(fname)
                        if idx == -1 or fname in ('fid', 'photo_blob'):
                            continue

                        field = fields[idx]
                        if val_text == '' or val_text.upper() == 'NULL':
                            val = None
                        elif field.type() in (QVariant.Int, QVariant.LongLong, QVariant.UInt, QVariant.ULongLong):
                            val = int(val_text)
                        elif field.type() == QVariant.Double:
                            val = float(val_text)
                        elif field.type() == QVariant.Date:
                            d = QDate.fromString(val_text, 'yyyy-MM-dd')
                            if not d.isValid():
                                raise ValueError(f"Invalid date for '{fname}'. Use YYYY-MM-DD.")
                            val = d
                        else:
                            val = val_text

                        self._layer.changeAttributeValue(self._current_fid, idx, val)

                    self._dirty = False
                    iface.messageBar().pushMessage(
                        'Updated', 'Attributes updated in edit buffer (click Save Layer Edits in QGIS to commit).', duration=3
                    )
                    return True
                except Exception as exc:
                    QMessageBox.warning(self, 'Invalid Value', str(exc))
                    return False

            def _check_unsaved_edits(self):
                if self._dirty and self._layer and self._layer.isEditable():
                    reply = QMessageBox.question(
                        self,
                        'Unsaved Attribute Changes',
                        'You modified attributes for this photo. Save changes before switching?',
                        QMessageBox.Yes | QMessageBox.No | QMessageBox.Cancel,
                        QMessageBox.Yes,
                    )
                    if reply == QMessageBox.Cancel:
                        return False
                    if reply == QMessageBox.Yes:
                        return self.save_attributes()
                    self._dirty = False
                return True

            def load_feature(self, lyr, fid):
                feat = lyr.getFeature(fid)
                if not feat or not feat.isValid():
                    return
                raw = feat['photo_blob']
                pm = QPixmap()
                if isinstance(raw, QByteArray):
                    pm.loadFromData(raw)
                elif isinstance(raw, (bytes, bytearray)):
                    pm.loadFromData(bytes(raw))
                if pm.isNull():
                    return

                self._current_fid = fid
                fields = [f.name() for f in feat.fields()]
                fname = str(feat['filename']) if 'filename' in fields else f'Feature {fid}'
                idx_txt = f' ({self._idx + 1}/{len(self._fids)})' if self._fids else ''
                self.setWindowTitle(f'{fname}{idx_txt}')
                self._orig_pm = pm
                self._rot = 0

                if self._show_attr_table:
                    self._populate_attributes(feat)

                self.show()
                self.raise_()
                self._fit_to_window()

                lyr.selectByIds([fid])
                iface.mapCanvas().flashFeatureIds(lyr, [fid])

            def step_feature(self, delta):
                if not self._fids or not self._layer:
                    return
                if not self._check_unsaved_edits():
                    return
                self._idx = (self._idx + delta) % len(self._fids)
                self.load_feature(self._layer, self._fids[self._idx])

        dlg = _FastPhotoDialog(main_win)
        dlg.resize(820, 720)
        dlg._populating = False
        dlg._dirty = False
        dlg._connected_layer = None
        layout = QVBoxLayout(dlg)
        layout.setContentsMargins(4, 4, 4, 4)

        dlg._lbl = QLabel()
        dlg._lbl.setAlignment(Qt.AlignCenter)
        dlg._lbl.setToolTip('Double-click for Full Screen | Left/Right arrows for Prev/Next')
        dlg._lbl.mouseDoubleClickEvent = lambda e: dlg.toggle_fullscreen()

        dlg._scroll = QScrollArea()
        dlg._scroll.setWidgetResizable(True)
        dlg._scroll.setWidget(dlg._lbl)

        dlg._attr_table = QTableWidget(0, 2)
        dlg._attr_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        dlg._attr_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        dlg._attr_table.verticalHeader().setVisible(False)
        dlg._attr_table.setAlternatingRowColors(True)
        dlg._attr_table.itemChanged.connect(dlg._on_item_changed)

        splitter = QSplitter(Qt.Vertical)
        splitter.addWidget(dlg._scroll)
        splitter.addWidget(dlg._attr_table)
        splitter.setSizes([460, 220])
        layout.addWidget(splitter)

        dlg._btn_bar_widget = QWidget()
        btns = QHBoxLayout(dlg._btn_bar_widget)
        btns.setContentsMargins(0, 0, 0, 0)

        dlg._save_btn = QPushButton('Save Attributes')
        dlg._save_btn.clicked.connect(lambda: dlg.save_attributes())

        for text, fn in [
            ('◀ Prev', lambda: dlg.step_feature(-1)),
            ('Next ▶', lambda: dlg.step_feature(1)),
            ('Zoom +', lambda: (setattr(dlg, '_scale', dlg._scale * 1.25), dlg._render())),
            ('Zoom -', lambda: (setattr(dlg, '_scale', dlg._scale * 0.8), dlg._render())),
            ('Fit', lambda: dlg._fit_to_window()),
            ('Rotate 90°', lambda: (setattr(dlg, '_rot', (dlg._rot + 90) % 360), dlg._render())),
            ('Full Screen', lambda: dlg.toggle_fullscreen()),
        ]:
            b = QPushButton(text)
            b.clicked.connect(fn)
            btns.addWidget(b)

        btns.addWidget(dlg._save_btn)

        save_jpg_btn = QPushButton('Save JPG...')
        save_jpg_btn.clicked.connect(lambda: (
            (p := QFileDialog.getSaveFileName(dlg, 'Save Photo', dlg.windowTitle().split(' (')[0], 'JPEG (*.jpg)')[0])
            and dlg._orig_pm.save(p, 'JPG')
        ))
        btns.addWidget(save_jpg_btn)

        layout.addWidget(dlg._btn_bar_widget)
        main_win._gpkg_fast_photo_viewer = dlg

    if dlg._connected_layer != layer:
        if dlg._connected_layer is not None:
            try:
                dlg._connected_layer.editingStarted.disconnect(dlg._refresh_edit_state)
                dlg._connected_layer.editingStopped.disconnect(dlg._refresh_edit_state)
            except Exception:
                pass
        layer.editingStarted.connect(dlg._refresh_edit_state)
        layer.editingStopped.connect(dlg._refresh_edit_state)
        dlg._connected_layer = layer

    dlg._layer = layer
    dlg._show_attr_table = SHOW_ATTR_TABLE
    dlg._attr_table.setVisible(SHOW_ATTR_TABLE)
    dlg._save_btn.setVisible(SHOW_ATTR_TABLE)
    dlg._fids = [f.id() for f in layer.getFeatures()]
    dlg._idx = dlg._fids.index(clicked_fid) if clicked_fid in dlg._fids else 0
    dlg.load_feature(layer, clicked_fid)
"""


def _load_font(size):
    font = None
    for font_name in ("arial.ttf", "DejaVuSans.ttf", "LiberationSans-Regular.ttf"):
        try:
            font = ImageFont.truetype(font_name, size)
            break
        except OSError:
            font = None
    return font or ImageFont.load_default()


def _apply_watermark(img, text):
    font_size = max(14, int(min(img.width, img.height) * 0.03))
    font = _load_font(font_size)

    tmp_draw = ImageDraw.Draw(img)
    bbox = tmp_draw.textbbox((0, 0), text, font=font)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    pad = max(8, font_size // 2)
    strip_h = th + pad * 2

    new_img = Image.new("RGB", (img.width, img.height + strip_h), (255, 255, 255))
    new_img.paste(img, (0, 0))

    draw = ImageDraw.Draw(new_img)
    x = max(pad, (img.width - tw) // 2)
    y = img.height + pad - bbox[1]
    draw.text((x, y), text, fill=(0, 0, 0), font=font)
    return new_img


def compress_image_to_bytes(photo_path, max_size=1024, quality=70, watermark_text=None):
    with Image.open(photo_path) as img:
        img = ImageOps.exif_transpose(img)
        if img.mode != "RGB":
            img = img.convert("RGB")
        resample = getattr(Image, "Resampling", Image).LANCZOS
        img.thumbnail((max_size, max_size), resample)

        if watermark_text:
            img = _apply_watermark(img, watermark_text)

        buffer = io.BytesIO()
        img.save(buffer, format="JPEG", quality=quality, optimize=True)
        return buffer.getvalue()


def count_image_files(folder_path):
    total = 0
    for _, _, files in os.walk(folder_path):
        for f in files:
            if os.path.splitext(f)[1].lower() in IMAGE_EXTS:
                total += 1
    return total


def split_timestamp(ts_value):
    if isinstance(ts_value, QDateTime) and ts_value.isValid():
        return ts_value.date(), ts_value.time().toString("HH:mm:ss")

    if ts_value:
        dt = QDateTime.fromString(str(ts_value), "yyyy-MM-ddTHH:mm:ss")
        if not dt.isValid():
            dt = QDateTime.fromString(str(ts_value), "MM/dd/yyyy HH:mm:ss")
        if dt.isValid():
            return dt.date(), dt.time().toString("HH:mm:ss")

    return None, None


def _get_existing_keys(gpkg_path, layer_name):
    """Return set of (filename, Date_str, Time_str) already in an existing GPKG."""
    keys = set()
    layer = QgsVectorLayer(f"{gpkg_path}|layername={layer_name}", layer_name, "ogr")
    if not layer.isValid():
        return keys
    fields = [f.name() for f in layer.fields()]
    if "filename" not in fields:
        return keys
    for feat in layer.getFeatures():
        d_val = str(feat["Date"].toString("yyyy-MM-dd")) if "Date" in fields and feat["Date"] else ""
        t_val = str(feat["Time"]) if "Time" in fields and feat["Time"] else ""
        keys.add((str(feat["filename"]), d_val, t_val))
    return keys


def _write_or_append_layer(mem_layer, gpkg_path, layer_name, append_mode=False):
    if append_mode and os.path.exists(gpkg_path):
        target = QgsVectorLayer(f"{gpkg_path}|layername={layer_name}", layer_name, "ogr")
        if target.isValid():
            existing_keys = _get_existing_keys(gpkg_path, layer_name)
            to_add = []
            fields = [f.name() for f in mem_layer.fields()]
            for feat in mem_layer.getFeatures():
                d_val = str(feat["Date"].toString("yyyy-MM-dd")) if "Date" in fields and feat["Date"] else ""
                t_val = str(feat["Time"]) if "Time" in fields and feat["Time"] else ""
                key = (str(feat["filename"]), d_val, t_val)
                if key not in existing_keys:
                    new_f = QgsFeature(target.fields())
                    new_f.setGeometry(feat.geometry())
                    for fld in target.fields():
                        if fld.name() in fields:
                            new_f[fld.name()] = feat[fld.name()]
                    to_add.append(new_f)
            if to_add:
                target.dataProvider().addFeatures(to_add)
            return len(to_add)

    options = QgsVectorFileWriter.SaveVectorOptions()
    options.driverName = "GPKG"
    options.layerName = layer_name
    QgsVectorFileWriter.writeAsVectorFormatV3(
        mem_layer, gpkg_path, QgsCoordinateTransformContext(), options
    )
    return mem_layer.featureCount()


def configure_and_save_gpkg_style(
    gpkg_path,
    layer_name="photos_embedded",
    instant_action=True,
    show_attr_table=True,
    html_form=False,
    map_tips=False,
):
    layer = QgsVectorLayer(f"{gpkg_path}|layername={layer_name}", layer_name, "ogr")
    if not layer.isValid():
        return

    blob_idx = layer.fields().indexOf("photo_blob")
    if blob_idx != -1:
        layer.setEditorWidgetSetup(blob_idx, QgsEditorWidgetSetup("Hidden", {}))

    marker = QgsMarkerSymbol.createSimple(
        {"name": "circle", "color": "#00897b", "outline_color": "#ffffff", "size": "3.0"}
    )
    layer.setRenderer(QgsSingleSymbolRenderer(marker))

    if instant_action:
        action_code = INSTANT_VIEWER_ACTION_CODE.replace(
            "__SHOW_ATTR_TABLE__", str(bool(show_attr_table))
        )
        action = QgsAction(
            QgsAction.ActionType.GenericPython,
            "View Photo (Instant)",
            action_code,
            "",
            False,
            "View Photo",
            {"Feature", "Canvas"},
        )
        layer.actions().addAction(action)

    if html_form:
        form_config = layer.editFormConfig()
        form_config.setLayout(QgsEditFormConfig.EditorLayout.TabLayout)
        root = form_config.invisibleRootContainer()
        root.clear()

        html_widget = QgsAttributeEditorHtmlElement("Photo Preview", root)
        html_widget.setHtmlCode(
            '<div style="text-align:center;">'
            '<img src="data:image/jpeg;base64,[% to_base64("photo_blob") %]" '
            'style="max-width:100%; max-height:400px; border-radius:4px;" />'
            "</div>"
        )
        root.addChildElement(html_widget)

        for idx, field in enumerate(layer.fields()):
            if field.name() != "photo_blob":
                root.addChildElement(QgsAttributeEditorField(field.name(), idx, root))

        layer.setEditFormConfig(form_config)

    if map_tips:
        layer.setMapTipTemplate(
            '<img src="data:image/jpeg;base64,[% to_base64("photo_blob") %]" width="300" />'
        )

    layer.saveStyleToDatabase(
        name="default",
        description="Embedded photo viewer style",
        useAsDefault=True,
        uiFileContent="",
    )


def _build_memory_layer(
    source_layers,
    layer_name,
    include_blob=False,
    max_size=1024,
    quality=70,
    watermark=False,
    progress_callback=None,
    is_canceled=None,
):
    first = source_layers[0]
    out_layer = QgsVectorLayer("Point?crs=EPSG:4326", layer_name, "memory")
    provider = out_layer.dataProvider()

    source_fields = first.fields()
    ts_idx = source_fields.indexOf("timestamp")

    new_fields = []
    for idx, field in enumerate(source_fields):
        if idx == ts_idx:
            new_fields.append(QgsField("Date", QVariant.Date))
            new_fields.append(QgsField("Time", QVariant.String, len=8))
        else:
            new_fields.append(field)

    if include_blob:
        new_fields.append(QgsField("photo_blob", QVariant.ByteArray))

    provider.addAttributes(new_fields)
    out_layer.updateFields()

    total = max(1, sum(lyr.featureCount() for lyr in source_layers))
    processed = 0
    new_features = []

    for src in source_layers:
        for feat in src.getFeatures():
            if is_canceled and is_canceled():
                return None

            new_feat = QgsFeature(out_layer.fields())
            new_feat.setGeometry(feat.geometry())

            date_val, time_val = None, None
            attrs = []
            for idx, val in enumerate(feat.attributes()):
                if idx == ts_idx:
                    date_val, time_val = split_timestamp(val)
                    attrs.append(date_val)
                    attrs.append(time_val)
                else:
                    attrs.append(val)

            if include_blob:
                photo_path = feat["photo"]
                if photo_path and os.path.exists(photo_path):
                    wm_text = None
                    if watermark:
                        d_str = date_val.toString("yyyy-MM-dd") if date_val else ""
                        t_str = time_val or ""
                        pt = feat.geometry().asPoint()
                        wm_text = f"{d_str} {t_str} | {pt.y():.6f}, {pt.x():.6f}".strip(" |")
                    try:
                        compressed = compress_image_to_bytes(
                            photo_path,
                            max_size=max_size,
                            quality=quality,
                            watermark_text=wm_text,
                        )
                        attrs.append(QByteArray(compressed))
                    except Exception:
                        attrs.append(None)
                else:
                    attrs.append(None)

            new_feat.setAttributes(attrs)
            new_features.append(new_feat)
            processed += 1

            if progress_callback and include_blob:
                progress_callback(15 + int((processed / total) * 75))

    provider.addFeatures(new_features)
    return out_layer


def _deduplicate_nested_folders(folders):
    """Remove child folders if their parent folder is already selected."""
    norm = sorted({os.path.abspath(f) for f in folders}, key=len)
    kept = []
    for folder in norm:
        is_child = any(
            os.path.commonpath([parent, folder]) == parent for parent in kept
        )
        if not is_child:
            kept.append(folder)
    return kept


def export_folders(
    folders,
    combine_mode=True,
    output_dir=None,
    gpkg_no_photos=None,
    gpkg_with_photos=None,
    export_no_photos=True,
    export_with_photos=True,
    append_mode=False,
    max_size=1024,
    quality=70,
    watermark=False,
    instant_action=True,
    show_attr_table=True,
    html_form=False,
    map_tips=False,
    progress_callback=None,
    is_canceled=None,
):
    folders = _deduplicate_nested_folders(folders)
    total_images_found = sum(count_image_files(f) for f in folders)
    imported_total = 0
    created_files = []

    if progress_callback:
        progress_callback(5)

    if combine_mode:
        source_layers = []
        for folder in folders:
            if is_canceled and is_canceled():
                return {"imported": 0, "skipped": 0, "files": []}
            res = processing.run(
                "native:importphotos",
                {"FOLDER": folder, "RECURSIVE": True, "OUTPUT": "memory:"},
            )
            if res["OUTPUT"].featureCount() > 0:
                source_layers.append(res["OUTPUT"])

        if not source_layers:
            raise ValueError("No geotagged photos were found in the selected folder(s).")

        imported_total = sum(lyr.featureCount() for lyr in source_layers)
        if progress_callback:
            progress_callback(15)

        if export_no_photos and gpkg_no_photos:
            meta_lyr = _build_memory_layer(
                source_layers, "photos_metadata", include_blob=False, is_canceled=is_canceled
            )
            if meta_lyr is None:
                return {"imported": 0, "skipped": 0, "files": []}
            _write_or_append_layer(meta_lyr, gpkg_no_photos, "photos_metadata", append_mode)
            created_files.append((gpkg_no_photos, "photos_metadata"))

        if export_with_photos and gpkg_with_photos:
            blob_lyr = _build_memory_layer(
                source_layers,
                "photos_embedded",
                include_blob=True,
                max_size=max_size,
                quality=quality,
                watermark=watermark,
                progress_callback=progress_callback,
                is_canceled=is_canceled,
            )
            if blob_lyr is None:
                return {"imported": 0, "skipped": 0, "files": []}
            _write_or_append_layer(blob_lyr, gpkg_with_photos, "photos_embedded", append_mode)
            configure_and_save_gpkg_style(
                gpkg_with_photos,
                layer_name="photos_embedded",
                instant_action=instant_action,
                show_attr_table=show_attr_table,
                html_form=html_form,
                map_tips=map_tips,
            )
            created_files.append((gpkg_with_photos, "photos_embedded"))
    else:
        os.makedirs(output_dir, exist_ok=True)
        for idx, folder in enumerate(folders, start=1):
            if is_canceled and is_canceled():
                return {"imported": 0, "skipped": 0, "files": []}

            res = processing.run(
                "native:importphotos",
                {"FOLDER": folder, "RECURSIVE": True, "OUTPUT": "memory:"},
            )
            src = res["OUTPUT"]
            if src.featureCount() == 0:
                continue

            imported_total += src.featureCount()
            base_name = os.path.basename(os.path.normpath(folder))

            if export_no_photos:
                out_meta = os.path.join(output_dir, f"{base_name}_metadata.gpkg")
                meta_lyr = _build_memory_layer(
                    [src], "photos_metadata", include_blob=False, is_canceled=is_canceled
                )
                if meta_lyr is None:
                    return {"imported": 0, "skipped": 0, "files": []}
                _write_or_append_layer(meta_lyr, out_meta, "photos_metadata", append_mode)
                created_files.append((out_meta, "photos_metadata"))

            if export_with_photos:
                out_emb = os.path.join(output_dir, f"{base_name}_embedded.gpkg")
                blob_lyr = _build_memory_layer(
                    [src],
                    "photos_embedded",
                    include_blob=True,
                    max_size=max_size,
                    quality=quality,
                    watermark=watermark,
                    is_canceled=is_canceled,
                )
                if blob_lyr is None:
                    return {"imported": 0, "skipped": 0, "files": []}
                _write_or_append_layer(blob_lyr, out_emb, "photos_embedded", append_mode)
                configure_and_save_gpkg_style(
                    out_emb,
                    layer_name="photos_embedded",
                    instant_action=instant_action,
                    show_attr_table=show_attr_table,
                    html_form=html_form,
                    map_tips=map_tips,
                )
                created_files.append((out_emb, "photos_embedded"))

            if progress_callback:
                progress_callback(10 + int((idx / len(folders)) * 85))

        if imported_total == 0:
            raise ValueError("No geotagged photos were found in any of the selected folders.")

    if progress_callback:
        progress_callback(100)

    skipped = max(0, total_images_found - imported_total)
    return {"imported": imported_total, "skipped": skipped, "files": created_files}


def strip_photos_from_gpkg(input_gpkg, output_gpkg, progress_callback=None):
    if not os.path.exists(input_gpkg):
        raise FileNotFoundError("Input GeoPackage file not found.")
    if progress_callback:
        progress_callback(15)
    if os.path.abspath(input_gpkg) != os.path.abspath(output_gpkg):
        shutil.copy2(input_gpkg, output_gpkg)
    if progress_callback:
        progress_callback(45)

    conn = sqlite3.connect(output_gpkg)
    cur = conn.cursor()
    cur.execute("SELECT table_name FROM gpkg_contents WHERE data_type = 'features'")
    feature_tables = [row[0] for row in cur.fetchall()]

    stripped_tables = []
    for tbl in feature_tables:
        cur.execute(f'PRAGMA table_info("{tbl}")')
        cols = [row[1] for row in cur.fetchall()]
        if "photo_blob" in cols:
            cur.execute(f'ALTER TABLE "{tbl}" DROP COLUMN "photo_blob";')
            stripped_tables.append(tbl)

    if not stripped_tables:
        conn.close()
        raise ValueError("No 'photo_blob' column was found in the selected GeoPackage.")

    cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='layer_styles'")
    if cur.fetchone():
        for tbl in stripped_tables:
            cur.execute("DELETE FROM layer_styles WHERE f_table_name = ?;", (tbl,))

    conn.commit()
    if progress_callback:
        progress_callback(75)
    cur.execute("VACUUM;")
    conn.close()
    if progress_callback:
        progress_callback(100)
    return stripped_tables[0]


def extract_photos_from_gpkg(input_gpkg, output_folder, progress_callback=None):
    """Extract all embedded photo_blob images from a GPKG into a folder as JPGs."""
    if not os.path.exists(input_gpkg):
        raise FileNotFoundError("Input GeoPackage file not found.")
    os.makedirs(output_folder, exist_ok=True)

    conn = sqlite3.connect(input_gpkg)
    cur = conn.cursor()
    cur.execute("SELECT table_name FROM gpkg_contents WHERE data_type = 'features'")
    tables = [row[0] for row in cur.fetchall()]
    conn.close()

    target_layer = None
    for tbl in tables:
        lyr = QgsVectorLayer(f"{input_gpkg}|layername={tbl}", tbl, "ogr")
        if lyr.isValid() and lyr.fields().indexOf("photo_blob") != -1:
            target_layer = lyr
            break

    if target_layer is None:
        raise ValueError("No 'photo_blob' column was found in the selected GeoPackage.")

    has_filename = target_layer.fields().indexOf("filename") != -1
    total = max(1, target_layer.featureCount())
    extracted = 0

    for i, feat in enumerate(target_layer.getFeatures(), start=1):
        raw = feat["photo_blob"]
        if not raw:
            continue
        blob = bytes(raw) if isinstance(raw, (QByteArray, bytearray)) else raw
        if not isinstance(blob, bytes) or not blob:
            continue

        fname = feat["filename"] if has_filename else None
        base = os.path.splitext(str(fname))[0] if fname else f"photo_{feat.id()}"
        out_path = os.path.join(output_folder, f"{base}.jpg")
        counter = 1
        while os.path.exists(out_path):
            out_path = os.path.join(output_folder, f"{base}_{counter}.jpg")
            counter += 1
        with open(out_path, "wb") as f:
            f.write(blob)
        extracted += 1
        if progress_callback:
            progress_callback(int((i / total) * 100))

    return extracted
