# Photos to GPKG

> **Note:** This plugin works **only for geotagged photos** (photos that have GPS location saved in them). Photos without GPS coordinates in the selected folder(s) are automatically skipped.

A QGIS 3 plugin to import geotagged photos from folders into GeoPackage (`.gpkg`) files, with options to embed compressed photos, view them directly on the map, remove embedded photos, or extract them back to a folder.

---

## Plugin Options

### 1. Import Photos Tab
* **Input Photo Folder(s):** Add one or multiple folders (`Ctrl+Click` / `Shift+Click`). Selecting a parent folder automatically includes all subfolders.
* **Export Mode:** Choose to combine all folders into a single GeoPackage or create separate GeoPackages for each folder.
* **Output Options:**
  * **Export without photos:** Saves only the points and photo details (filename, date, time, coordinates).
  * **Export with embedded photos:** Saves the points along with compressed copies of the photos inside the GeoPackage file.
  * **Append to existing GPKG:** Adds new photos to an existing GeoPackage while skipping duplicates.
* **Compression & Footer Stamp:**
  * Set maximum photo size (pixels) and JPEG quality (%).
  * Optionally add a white footer bar below each photo showing the Date, Time, and Lat/Lon.
* **Viewer Options:**
  * **Instant Photo Viewer:** Opens photos immediately on map click (works even on computers without this plugin).
  * **Show Attribute Table:** Displays photo details below the image in the viewer.
  * **HTML Preview / Map Tips:** Optional previews in the Attribute Form or on map hover.

### 2. Remove Photos Tab
* Select an embedded-photo GeoPackage and save a lightweight copy with all embedded photos removed.

### 3. Extract Photos Tab
* Select an embedded-photo GeoPackage and choose a destination folder to save all embedded photos back as `.jpg` files.

---

## How to Use

### Importing Photos
1. Click the **Photos to GPKG** icon on the QGIS toolbar (or go to **Plugins → Photos to GPKG**).
2. Click **Add Folder(s)...** and select one or more folders containing geotagged photos.
3. Choose your export options and output file path(s).
4. Click **OK**. Once finished, the layer(s) will be added to your map canvas, and a summary will show how many photos were imported or skipped.

### Viewing & Editing Photos on the Map
1. Select your embedded-photo layer in the **Layers** panel.
2. On the QGIS Attributes Toolbar, click **Run Feature Action** and select **View Photo (Instant)**.
3. Click any point on the map to open the photo.
4. Use **◀ Prev / Next ▶** (or Left/Right arrow keys) to browse, **Double-click** the photo for full screen (`Esc` to exit), or click **Save JPG...** to save a single image.
5. To edit attributes inside the viewer, turn on **Toggle Editing (yellow pencil icon)** for the layer in QGIS, edit the values below the photo, and click **Save Attributes**.

---

## Installation

### From QGIS Plugin Manager
1. Open QGIS and go to **Plugins → Manage and Install Plugins...**
2. Search for **Photos to GPKG** and click **Install Plugin**.

### From ZIP
1. Download the plugin ZIP file.
2. In QGIS, go to **Plugins → Manage and Install Plugins... → Install from ZIP**.
3. Select the ZIP file and click **Install Plugin**.

---

## Requirements
* QGIS 3.22 or newer

## Author
**Sakthivel S**  
Email: sakthivelsivakumar888@gmail.com

## License
Licensed under the **GNU General Public License v3.0 (GPL-3.0)**. See the [LICENSE](LICENSE) file for details.
