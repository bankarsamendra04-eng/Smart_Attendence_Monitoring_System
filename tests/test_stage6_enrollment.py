"""Pytest suite for Stage 6: Dataset discovery, YuNet validation, SFace embeddings, and consent."""

from pathlib import Path
from unittest.mock import patch

import cv2
import numpy as np

from app.extensions import db
from app.models import ClassRoom, DatasetEnrollment, FaceEmbedding, Student
from app.services.dataset_service import DatasetService
from app.services.enrollment_service import EnrollmentService


def _login(client):
    client.post(
        "/auth/login",
        data={"username": "admin", "password": "StrongPass123!"},
        follow_redirects=True,
    )


def _make_student(roll="25310930199", name="Test Student", consent=True):
    cls = ClassRoom.query.filter_by(class_code="IT-3A").first()
    if not cls:
        cls = ClassRoom(class_code="IT-3A", class_name="IT 3A", department="IT")
        db.session.add(cls)
        db.session.flush()
    s = Student(roll_number=roll, full_name=name, class_id=cls.id, consent_given=consent)
    db.session.add(s)
    db.session.commit()
    return s


def _write_synthetic_image(path: Path, brightness: int = 128, size=(240, 240)):
    path.parent.mkdir(parents=True, exist_ok=True)
    img = np.full((size[1], size[0], 3), brightness, dtype=np.uint8)
    # Add high-frequency texture so Laplacian blur variance passes when face ROI is mocked
    img[40:200:4, 40:200] = min(255, brightness + 60)
    cv2.imwrite(str(path), img)


def test_enrollment_routes_require_auth(client):
    """Unauthenticated users are redirected from enrollment endpoints."""
    resp = client.get("/enrollment/", follow_redirects=False)
    assert resp.status_code == 302
    assert "/auth/login" in resp.headers["Location"]


def test_dataset_discovery_and_incoming_mapping(tmp_path):
    """DatasetService maps incoming files to raw/<roll>/ while preserving incoming originals."""
    incoming = tmp_path / "incoming"
    raw = tmp_path / "raw"
    incoming.mkdir()
    _write_synthetic_image(incoming / "p_01.webp")
    _write_synthetic_image(incoming / "p_02.webp")

    ds = DatasetService(raw, incoming)
    res = ds.import_from_incoming(
        "25310930199", [("p_01.webp", "image_01.webp"), ("p_02.webp", "image_02.webp")]
    )
    assert len(res["copied"]) == 2
    assert res["missing"] == []
    assert (incoming / "p_01.webp").is_file()
    assert [p.name for p in ds.discover_student_images("25310930199")] == [
        "image_01.webp",
        "image_02.webp",
    ]


def test_missing_consent_blocks_embedding_generation(app, tmp_path):
    """Without recorded consent, raw folder is prepared but 0 embeddings are persisted."""
    student = _make_student(consent=False)
    ds = DatasetService(tmp_path / "raw")
    _write_synthetic_image(ds.get_student_raw_dir(student.roll_number) / "image_01.png")

    es = EnrollmentService(
        app.config["YUNET_MODEL_PATH"], app.config["SFACE_MODEL_PATH"], ds
    )
    result = es.process_student_enrollment(student)

    assert result.status == "CONSENT_REQUIRED"
    assert ds.get_student_raw_dir(student.roll_number).is_dir()
    assert FaceEmbedding.query.filter_by(student_id=student.id).count() == 0


def test_image_validation_rejects_corrupted_dark_noface_and_multiface(app, tmp_path):
    """Validation rejects corrupted, dark, no-face, and multi-face images with reasons."""
    student = _make_student(consent=True)
    ds = DatasetService(tmp_path / "raw")
    es = EnrollmentService(
        app.config["YUNET_MODEL_PATH"], app.config["SFACE_MODEL_PATH"], ds
    )

    corrupt = tmp_path / "corrupt.webp"
    corrupt.write_bytes(b"not-an-image")
    r_corrupt = es.validate_and_extract(corrupt)
    assert r_corrupt.accepted is False
    assert "Corrupted" in r_corrupt.reason

    dark = tmp_path / "dark.png"
    _write_synthetic_image(dark, brightness=10)
    r_dark = es.validate_and_extract(dark)
    assert r_dark.accepted is False
    assert "too dark" in r_dark.reason

    blank = tmp_path / "blank.png"
    _write_synthetic_image(blank, brightness=128)
    r_noface = es.validate_and_extract(blank)
    assert r_noface.accepted is False
    assert "No detectable face" in r_noface.reason

    # Mock YuNet returning 2 faces
    class _MultiFaceDetector:
        def setInputSize(self, _): pass
        def detect(self, _):
            f = np.array([[10, 10, 100, 100, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0.95],
                          [120, 10, 100, 100, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0.92]], dtype=np.float32)
            return 1, f

    with patch.object(es, "_get_models", return_value=(_MultiFaceDetector(), None)):
        r_multi = es.validate_and_extract(blank)
        assert r_multi.accepted is False
        assert "Multiple faces" in r_multi.reason


def test_embedding_generation_duplicate_prevention_reenroll_cleanup_and_delete(app, tmp_path):
    """Test full lifecycle: embedding persistence, duplicate block, raw cleanup, re-enroll, delete."""
    student = _make_student(roll="24310930326", name="Vinay Test", consent=True)
    incoming = tmp_path / "incoming"
    raw = tmp_path / "raw"
    incoming.mkdir()
    _write_synthetic_image(incoming / "vinay_01.png", brightness=120)
    _write_synthetic_image(incoming / "vinay_02.png", brightness=140)

    ds = DatasetService(raw, incoming)
    ds.import_from_incoming(
        student.roll_number,
        [("vinay_01.png", "image_01.png"), ("vinay_02.png", "image_02.png")],
    )

    class _SingleFaceDetector:
        def setInputSize(self, _): pass
        def detect(self, _):
            return 1, np.array([[40, 40, 120, 120, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0.97]], dtype=np.float32)

    class _MockRecognizer:
        def alignCrop(self, img, _):
            return img[:112, :112]
        def feature(self, _):
            return np.ones((1, 128), dtype=np.float32)

    es = EnrollmentService(
        app.config["YUNET_MODEL_PATH"],
        app.config["SFACE_MODEL_PATH"],
        ds,
        delete_raw_after_verification=True,
    )

    with patch.object(es, "_get_models", return_value=(_SingleFaceDetector(), _MockRecognizer())):
        res1 = es.process_student_enrollment(student)
        assert res1.accepted_count == 2
        assert res1.status == "PARTIAL"
        assert res1.raw_cleaned is True
        assert ds.discover_student_images(student.roll_number) == []
        assert (incoming / "vinay_01.png").is_file()
        assert FaceEmbedding.query.filter_by(student_id=student.id).count() == 2

        # Re-importing same images without force_reenroll skips duplicates
        ds.import_from_incoming(student.roll_number, [("vinay_01.png", "image_01.png")])
        res_dup = es.process_student_enrollment(student, force_reenroll=False)
        assert res_dup.skipped_duplicates == 1
        assert res_dup.accepted_count == 0
        assert FaceEmbedding.query.filter_by(student_id=student.id).count() == 2

        # Re-enroll with force_reenroll=True replaces embeddings cleanly
        ds.import_from_incoming(student.roll_number, [("vinay_01.png", "image_01.png")])
        res_re = es.process_student_enrollment(student, force_reenroll=True)
        assert res_re.accepted_count == 1
        assert FaceEmbedding.query.filter_by(student_id=student.id).count() == 1

    # Withdraw consent & delete embeddings
    removed = es.withdraw_consent_and_delete(student)
    assert removed == 1
    assert student.consent_given is False
    assert FaceEmbedding.query.filter_by(student_id=student.id).count() == 0
    assert DatasetEnrollment.query.filter_by(student_id=student.id).first().enrollment_status == "DELETED"


def test_enrollment_ui_routes(client, admin_user):
    """Admin can view /enrollment/, record consent, and see status."""
    _login(client)
    student = _make_student(consent=False)

    resp = client.get("/enrollment/")
    assert resp.status_code == 200
    assert b"25310930199" in resp.data

    consent_resp = client.post(f"/enrollment/{student.id}/consent", follow_redirects=True)
    assert consent_resp.status_code == 200
    assert b"Informed Consent Recorded" in consent_resp.data


def test_content_based_loading_formats_double_extension_and_exif(tmp_path):
    """Verify JPEG/PNG/WebP content decoding, double-extension normalization, and EXIF rotation."""
    from PIL import Image

    ds = DatasetService(tmp_path / "raw", tmp_path / "incoming")
    assert ds.normalize_filename("vinay_01.webp.jpeg", "JPEG") == "vinay_01.jpeg"
    assert ds.normalize_filename("pranay_01.png.webp", "WEBP") == "pranay_01.webp"

    rgb = np.full((120, 200, 3), 128, dtype=np.uint8)
    for fmt, ext in [("JPEG", ".jpeg"), ("PNG", ".png"), ("WEBP", ".webp")]:
        p = tmp_path / f"sample{ext}"
        Image.fromarray(rgb).save(p, format=fmt)
        assert ds.detect_image_format(p) == fmt
        bgr, err = EnrollmentService._load_bgr_image(p)
        assert err is None and bgr.shape == (120, 200, 3)

    # EXIF Orientation = 6 (90 deg CW -> transposed shape swaps 120x200 to 200x120)
    exif_path = tmp_path / "exif_rot.jpeg"
    im = Image.fromarray(rgb)
    exif = im.getexif()
    exif[274] = 6
    im.save(exif_path, format="JPEG", exif=exif)
    bgr_rot, err_rot = EnrollmentService._load_bgr_image(exif_path)
    assert err_rot is None and bgr_rot.shape == (200, 120, 3)


def test_high_res_resize_input_size_and_yunet_init_failure(app, tmp_path):
    """Verify high-res images downscale cleanly for YuNet and missing model raises FileNotFoundError."""
    from PIL import Image
    import pytest

    ds = DatasetService(tmp_path / "raw")
    bad_es = EnrollmentService(str(tmp_path / "missing_yunet.onnx"), app.config["SFACE_MODEL_PATH"], ds)
    with pytest.raises(FileNotFoundError):
        bad_es._get_models()

    # Too small dimensions rejected
    small_p = tmp_path / "small.png"
    Image.fromarray(np.full((50, 50, 3), 128, dtype=np.uint8)).save(small_p, format="PNG")
    es = EnrollmentService(app.config["YUNET_MODEL_PATH"], app.config["SFACE_MODEL_PATH"], ds)
    res_small = es.validate_and_extract(small_p)
    assert res_small.accepted is False and "too small" in res_small.reason

    # High-res 1600x1200 image triggers aspect-ratio downscale to 800x600
    hi_p = tmp_path / "highres.jpeg"
    hi_arr = np.full((1200, 1600, 3), 128, dtype=np.uint8)
    hi_arr[::4, ::4] = 200
    Image.fromarray(hi_arr).save(hi_p, format="JPEG")

    recorded_sizes = []

    class _SpyDetector:
        def setInputSize(self, sz):
            recorded_sizes.append(sz)
        def detect(self, _):
            return 1, np.array([[200, 150, 200, 200, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0.96]], dtype=np.float32)

    class _SpyRecognizer:
        def alignCrop(self, img, face):
            assert img.shape == (1200, 1600, 3)
            assert int(face[2]) == 400  # 200 / 0.5 scale
            return img[:112, :112]
        def feature(self, _):
            return np.ones((1, 128), dtype=np.float32)

    with patch.object(es, "_get_models", return_value=(_SpyDetector(), _SpyRecognizer())):
        res_hi = es.validate_and_extract(hi_p)
        assert res_hi.accepted is True
        assert recorded_sizes == [(800, 600)]
        assert res_hi.embedding.shape == (1, 128)
