"""Dataset directory management, incoming import, and raw cleanup service."""

from pathlib import Path
import shutil

from PIL import Image, UnidentifiedImageError
from werkzeug.utils import secure_filename

ALLOWED_EXTENSIONS = {".webp", ".jpg", ".jpeg", ".png"}
FORMAT_TO_EXT = {"JPEG": ".jpeg", "PNG": ".png", "WEBP": ".webp"}


class DatasetService:
    """Manages per-student raw dataset folders without modifying incoming originals."""

    def __init__(self, raw_root: str | Path, incoming_root: str | Path | None = None):
        self.raw_root = Path(raw_root)
        self.raw_root.mkdir(parents=True, exist_ok=True)
        self.incoming_root = (
            Path(incoming_root)
            if incoming_root is not None
            else self.raw_root.parent / "incoming"
        )

    @staticmethod
    def detect_image_format(path: Path) -> str | None:
        """Detect actual image format ('JPEG', 'PNG', 'WEBP') from file content."""
        try:
            with Image.open(path) as img:
                fmt = (img.format or "").upper()
                return fmt if fmt in FORMAT_TO_EXT else None
        except (UnidentifiedImageError, OSError, ValueError):
            return None

    @staticmethod
    def normalize_filename(filename: str, actual_format: str | None = None) -> str:
        """Strip double image extensions (e.g., 'photo.webp.jpeg' -> 'photo.jpeg')."""
        safe = secure_filename(filename) or "image"
        p = Path(safe)
        stem = p.name
        while True:
            sp = Path(stem)
            if sp.suffix.lower() in ALLOWED_EXTENSIONS and sp.stem:
                stem = sp.stem
            else:
                break
        if actual_format and actual_format.upper() in FORMAT_TO_EXT:
            ext = FORMAT_TO_EXT[actual_format.upper()]
        else:
            ext = p.suffix.lower() if p.suffix.lower() in ALLOWED_EXTENSIONS else ".jpeg"
        return f"{stem}{ext}"

    def get_student_raw_dir(self, roll_number: str) -> Path:
        """Return the raw directory path for a student's enrollment number."""
        safe_roll = roll_number.strip()
        return self.raw_root / safe_roll

    def ensure_student_raw_dir(self, roll_number: str) -> Path:
        """Create the student's raw dataset directory if it does not exist."""
        target = self.get_student_raw_dir(roll_number)
        target.mkdir(parents=True, exist_ok=True)
        return target

    def discover_student_images(self, roll_number: str) -> list[Path]:
        """Return sorted image files found in dataset/raw/<roll_number>/."""
        target = self.get_student_raw_dir(roll_number)
        if not target.is_dir():
            return []
        return sorted(
            p
            for p in target.iterdir()
            if p.is_file() and not p.name.startswith(".") and p.suffix.lower() in ALLOWED_EXTENSIONS
        )

    def import_from_incoming(
        self, roll_number: str, file_mapping: list[tuple[str, str]]
    ) -> dict:
        """Copy explicitly mapped files from dataset/incoming/ to dataset/raw/<roll_number>/.

        Preserves original files in dataset/incoming/.
        """
        target_dir = self.ensure_student_raw_dir(roll_number)
        copied = []
        missing = []

        for src_name, dest_name in file_mapping:
            src_path = self.incoming_root / src_name
            if not src_path.is_file():
                missing.append(src_name)
                continue
            fmt = self.detect_image_format(src_path)
            norm_dest = self.normalize_filename(dest_name, actual_format=fmt)
            dest_path = target_dir / norm_dest
            shutil.copy2(src_path, dest_path)
            copied.append(str(dest_path))

        return {"copied": copied, "missing": missing}

    def cleanup_raw_images(self, roll_number: str) -> int:
        """Delete temporary raw image files for a student after embedding verification.

        Never touches dataset/incoming/.
        """
        removed = 0
        for img_path in self.discover_student_images(roll_number):
            img_path.unlink(missing_ok=True)
            removed += 1
        return removed
