from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import FileSystemStorage, Storage
from django.utils.deconstruct import deconstructible


@deconstructible
class PrivatePaymentReceiptStorage(Storage):
    def __init__(self):
        self.local_storage = FileSystemStorage(
            location=settings.PRIVATE_UPLOAD_ROOT,
            base_url="/private-payment-receipts/",
            file_permissions_mode=0o600,
            directory_permissions_mode=0o700,
        )

    def _blob_client(self):
        from vercel.blob import sync as blob

        return blob

    def _save(self, name, content):
        if not settings.USE_VERCEL_BLOB:
            return self.local_storage._save(name, content)

        content.seek(0)
        uploaded = self._blob_client().put_blob(
            name,
            content,
            access="private",
            content_length=content.size,
            content_type=getattr(content, "content_type", None),
            add_random_suffix=True,
        )
        return uploaded.pathname

    def _open(self, name, mode="rb"):
        if not settings.USE_VERCEL_BLOB:
            return self.local_storage.open(name, mode)

        blob = self._blob_client()
        try:
            result = blob.get_blob(name, access="private")
        except blob.BlobNotFoundError as exc:
            raise FileNotFoundError(name) from exc
        return ContentFile(result.body, name=name)

    def delete(self, name):
        if not settings.USE_VERCEL_BLOB:
            return self.local_storage.delete(name)
        self._blob_client().delete_blob(name)

    def exists(self, name):
        if not settings.USE_VERCEL_BLOB:
            return self.local_storage.exists(name)

        blob = self._blob_client()
        try:
            blob.head_blob(name)
        except blob.BlobNotFoundError:
            return False
        return True

    def size(self, name):
        if not settings.USE_VERCEL_BLOB:
            return self.local_storage.size(name)
        return self._blob_client().head_blob(name).size

    def path(self, name):
        if not settings.USE_VERCEL_BLOB:
            return self.local_storage.path(name)
        return super().path(name)

    def url(self, name):
        raise ValueError("Payment receipt blobs are private and have no public URL.")
