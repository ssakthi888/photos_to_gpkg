import os
from qgis.core import Qgis, QgsApplication, QgsProject, QgsTask, QgsVectorLayer
from qgis.PyQt.QtGui import QIcon
from qgis.PyQt.QtWidgets import QAction, QMessageBox

from .dialog import PhotosToGpkgDialog
from .exporter import (
    export_folders,
    extract_photos_from_gpkg,
    strip_photos_from_gpkg,
)


class ExportPhotosTask(QgsTask):
    def __init__(self, params, iface):
        super().__init__("Exporting Photos to GPKG", QgsTask.Flag.CanCancel)
        self.params = params
        self.iface = iface
        self.summary = None
        self.error_msg = None

    def run(self):
        try:
            self.summary = export_folders(
                folders=self.params["folders"],
                combine_mode=self.params["combine_mode"],
                output_dir=self.params["output_dir"],
                gpkg_no_photos=self.params["gpkg_no_photos"],
                gpkg_with_photos=self.params["gpkg_with_photos"],
                export_no_photos=self.params["export_no_photos"],
                export_with_photos=self.params["export_with_photos"],
                append_mode=self.params["append_mode"],
                max_size=self.params["max_size"],
                quality=self.params["quality"],
                watermark=self.params["watermark"],
                instant_action=self.params["instant_action"],
                show_attr_table=self.params["show_attr_table"],
                html_form=self.params["html_form"],
                map_tips=self.params["map_tips"],
                progress_callback=self.setProgress,
                is_canceled=self.isCanceled,
            )
            return not self.isCanceled()
        except Exception as exc:
            self.error_msg = str(exc)
            return False

    def finished(self, result):
        if result and self.summary:
            if self.params["load_layer"]:
                for gpkg_path, tbl_name in self.summary["files"]:
                    uri = f"{gpkg_path}|layername={tbl_name}"
                    layer_name = os.path.splitext(os.path.basename(gpkg_path))[0]
                    layer = QgsVectorLayer(uri, layer_name, "ogr")
                    if layer.isValid():
                        QgsProject.instance().addMapLayer(layer)

            imp = self.summary["imported"]
            skp = self.summary["skipped"]
            msg = f"Imported {imp} geotagged photos."
            if skp > 0:
                msg += f" ({skp} skipped — missing GPS)"
            self.iface.messageBar().pushMessage(
                "Success", msg, level=Qgis.MessageLevel.Success, duration=8
            )
        elif self.isCanceled():
            self.iface.messageBar().pushMessage(
                "Canceled", "Export was canceled.", level=Qgis.MessageLevel.Warning, duration=5
            )
        else:
            QMessageBox.critical(
                self.iface.mainWindow(),
                "Export Error",
                self.error_msg or "Unknown error during export.",
            )


class StripPhotosTask(QgsTask):
    def __init__(self, params, iface):
        super().__init__("Removing Embedded Photos from GPKG", QgsTask.Flag.CanCancel)
        self.params = params
        self.iface = iface
        self.table_name = None
        self.error_msg = None

    def run(self):
        try:
            self.table_name = strip_photos_from_gpkg(
                input_gpkg=self.params["input_gpkg"],
                output_gpkg=self.params["output_gpkg"],
                progress_callback=self.setProgress,
            )
            return True
        except Exception as exc:
            self.error_msg = str(exc)
            return False

    def finished(self, result):
        if result:
            if self.params["load_layer"] and self.table_name:
                uri = f"{self.params['output_gpkg']}|layername={self.table_name}"
                layer_name = os.path.splitext(
                    os.path.basename(self.params["output_gpkg"])
                )[0]
                layer = QgsVectorLayer(uri, layer_name, "ogr")
                if layer.isValid():
                    QgsProject.instance().addMapLayer(layer)

            self.iface.messageBar().pushMessage(
                "Success",
                "Embedded photos removed and GeoPackage compacted.",
                level=Qgis.MessageLevel.Success,
                duration=6,
            )
        else:
            QMessageBox.critical(
                self.iface.mainWindow(),
                "Strip Photos Error",
                self.error_msg or "Unknown error while removing photos.",
            )


class ExtractPhotosTask(QgsTask):
    def __init__(self, params, iface):
        super().__init__("Extracting Photos from GPKG", QgsTask.Flag.CanCancel)
        self.params = params
        self.iface = iface
        self.count = 0
        self.error_msg = None

    def run(self):
        try:
            self.count = extract_photos_from_gpkg(
                input_gpkg=self.params["input_gpkg"],
                output_folder=self.params["output_folder"],
                progress_callback=self.setProgress,
            )
            return True
        except Exception as exc:
            self.error_msg = str(exc)
            return False

    def finished(self, result):
        if result:
            self.iface.messageBar().pushMessage(
                "Success",
                f"Extracted {self.count} photos to {self.params['output_folder']}.",
                level=Qgis.MessageLevel.Success,
                duration=8,
            )
        else:
            QMessageBox.critical(
                self.iface.mainWindow(),
                "Extract Photos Error",
                self.error_msg or "Unknown error while extracting photos.",
            )


class PhotosToGpkgPlugin:
    def __init__(self, iface):
        self.iface = iface
        self.menu_name = "&Photos to GPKG"
        self.plugin_dir = os.path.dirname(__file__)
        self.toolbar = None
        self.import_action = None
        self.current_task = None

    def initGui(self):
        icon_path = os.path.join(self.plugin_dir, "icon.png")
        icon = QIcon(icon_path)

        self.toolbar = self.iface.addToolBar("Photos to GPKG")
        self.toolbar.setObjectName("PhotosToGpkgToolbar")

        self.import_action = QAction(
            icon, "Photos to GPKG", self.iface.mainWindow()
        )
        self.import_action.triggered.connect(self.run_plugin)

        self.iface.addPluginToMenu(self.menu_name, self.import_action)
        self.toolbar.addAction(self.import_action)

    def unload(self):
        self.iface.removePluginMenu(self.menu_name, self.import_action)
        if self.toolbar:
            self.toolbar.removeAction(self.import_action)
            del self.toolbar

    def run_plugin(self):
        dialog = PhotosToGpkgDialog(self.iface.mainWindow())
        if not dialog.exec():
            return

        params = dialog.get_values()
        if params["mode"] == "import":
            self.current_task = ExportPhotosTask(params, self.iface)
            msg = "Exporting geotagged photos in the background..."
        elif params["mode"] == "strip":
            self.current_task = StripPhotosTask(params, self.iface)
            msg = "Removing embedded photos and compacting GPKG..."
        else:
            self.current_task = ExtractPhotosTask(params, self.iface)
            msg = "Extracting embedded photos to folder..."

        QgsApplication.taskManager().addTask(self.current_task)
        self.iface.messageBar().pushMessage(
            "Running", msg, level=Qgis.MessageLevel.Info, duration=4
        )
