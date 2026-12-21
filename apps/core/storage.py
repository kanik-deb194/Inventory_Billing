"""
Cloudinary storage backend for uploaded images.

Enabled automatically when CLOUDINARY_URL is set (see config/settings.py).
Files are uploaded to Cloudinary; only the Cloudinary public id is kept in the database,
so no image is stored inside the project folder.
"""

import cloudinary
import cloudinary.uploader
import cloudinary.utils
from django.core.files.storage import Storage
from django.utils.deconstruct import deconstructible


@deconstructible
class CloudinaryMediaStorage(Storage):
    folder = "inventory_billing"

    def _public_id(self, name):
        # "folder/abc123.jpg" -> "folder/abc123"
        return name.rsplit(".", 1)[0] if "." in name.rsplit("/", 1)[-1] else name

    def _save(self, name, content):
        directory = name.rsplit("/", 1)[0] if "/" in name else ""
        folder = f"{self.folder}/{directory}".rstrip("/")
        content.seek(0)
        result = cloudinary.uploader.upload(content, folder=folder, resource_type="image", unique_filename=True)
        return f"{result['public_id']}.{result.get('format', 'jpg')}"

    def _open(self, name, mode="rb"):
        raise NotImplementedError("Images are served directly from Cloudinary.")

    def exists(self, name):
        return False  # Cloudinary generates unique names

    def delete(self, name):
        if name:
            cloudinary.uploader.destroy(self._public_id(name), resource_type="image")

    def url(self, name):
        url, _ = cloudinary.utils.cloudinary_url(name, secure=True, fetch_format="auto", quality="auto")
        return url

    def size(self, name):
        return 0

    def get_available_name(self, name, max_length=None):
        return name
