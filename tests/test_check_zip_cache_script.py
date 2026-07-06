import zipfile

from scripts.check_zip_cache import scan_zip_cache


def test_scan_zip_cache_reports_corrupt_zip(tmp_path):
    good = tmp_path / "350234_350234_1_good.zip"
    with zipfile.ZipFile(good, "w") as zf:
        zf.writestr("001.jpg", b"fake")

    bad = tmp_path / "1426877_1426877_1_bad.zip"
    bad.write_bytes(b"PK\x03\x04broken")

    results = scan_zip_cache(tmp_path)

    assert len(results) == 1
    assert results[0].path == bad
    assert results[0].ids == ["1426877"]
    assert "BadZipFile" in results[0].error


def test_scan_zip_cache_deletes_corrupt_zip_when_requested(tmp_path):
    bad = tmp_path / "1426877_1426877_1_bad.zip"
    bad.write_bytes(b"PK\x03\x04broken")

    results = scan_zip_cache(tmp_path, delete=True)

    assert len(results) == 1
    assert not bad.exists()
