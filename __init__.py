def classFactory(iface):
    from .plugin import PhotosToGpkgPlugin
    return PhotosToGpkgPlugin(iface)