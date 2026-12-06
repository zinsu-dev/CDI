import tempfile
import unittest
from pathlib import Path

from app.storage import get_upload_directory


class UploadStorageTests(unittest.TestCase):
    def test_upload_directory_uses_writable_temporary_storage(self):
        upload_dir = get_upload_directory()

        self.assertTrue(Path(upload_dir).is_dir())
        self.assertTrue(
            Path(upload_dir).is_relative_to(Path(tempfile.gettempdir()))
        )


if __name__ == "__main__":
    unittest.main()
