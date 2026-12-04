#!/usr/bin/env python3
"""Unit tests for pinterest-autopilot-kit core scripts (zero external dependencies)."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

KIT_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = KIT_ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

import download_pins  # noqa: E402
import validate_manifest  # noqa: E402


class TestDownloadPins(unittest.TestCase):
    def test_extract_urls_dedup_and_punctuation(self) -> None:
        raw = (
            "Check https://pin.it/AbC123, and also (https://www.pinterest.com/pin/987654321/). "
            "Duplicate: https://pin.it/AbC123! "
            "Collection: https://www.pinterest.com/multi-pin-share/555666777."
        )
        urls = download_pins.extract_urls(raw)
        self.assertEqual(
            urls,
            [
                "https://pin.it/AbC123",
                "https://www.pinterest.com/pin/987654321/",
                "https://www.pinterest.com/multi-pin-share/555666777",
            ],
        )

    def test_sanitize_filename(self) -> None:
        self.assertEqual(download_pins.sanitize_filename(None), "pin")
        self.assertEqual(download_pins.sanitize_filename("  | Pinterest"), "pin")
        self.assertEqual(
            download_pins.sanitize_filename('Quiet: "Winter" / Stillness | Harambe'),
            "Quiet_Winter_Stillness",
        )
        long_name = "a" * 60
        self.assertEqual(len(download_pins.sanitize_filename(long_name, max_len=45)), 45)

    def test_get_meta_both_attribute_orders(self) -> None:
        html1 = '<meta property="og:title" content="Stillness &amp; Light">'
        html2 = '<meta content="https://i.pinimg.com/originals/aa/bb/cc/dd.jpg" name="og:image">'
        self.assertEqual(download_pins.get_meta(html1, "og:title"), "Stillness & Light")
        self.assertEqual(
            download_pins.get_meta(html2, "og:image"),
            "https://i.pinimg.com/originals/aa/bb/cc/dd.jpg",
        )


class TestValidateManifest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self.tmp.name)
        self.img_path = self.tmp_path / "sample.jpg"
        self.img_path.write_bytes(b"\xff\xd8\xff" + b"0" * 2048)

        self.config = {
            "default_link": "https://harambestudio.gumroad.com/",
            "boards": ["Quiet Strength", "Winter Reflection"],
            "pinterest_limits": {
                "max_title_chars": 100,
                "max_description_chars": 500,
                "max_alt_text_chars": 500,
                "min_hashtags": 2,
                "max_hashtags": 6,
            },
            "seasonal_seo_presets": {
                "christmas_new_year": {
                    "keywords": ["new year", "winter stillness"],
                    "hashtags": ["#NewYear2027"],
                }
            },
        }

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _write_manifest(self, data: object) -> Path:
        p = self.tmp_path / "manifest.json"
        p.write_text(json.dumps(data), encoding="utf-8")
        return p

    def test_valid_manifest_passes(self) -> None:
        mf = self._write_manifest(
            [
                {
                    "file": str(self.img_path),
                    "title": "Winter Stillness & Quiet Strength",
                    "description": (
                        "Breathe into the quiet. Visit harambestudio.gumroad.com for more. "
                        "#NewYear2027 #QuietStrength"
                    ),
                    "alt_text": "Minimalist monochrome artwork of a lone figure in winter snow.",
                    "board": "Quiet Strength",
                    "link": "https://harambestudio.gumroad.com/l/winter",
                }
            ]
        )
        errors, warnings, count = validate_manifest.validate_manifest(
            mf, self.config, season="christmas_new_year"
        )
        self.assertEqual(errors, [])
        self.assertEqual(warnings, [])
        self.assertEqual(count, 1)

    def test_catches_invalid_fields_and_missing_season(self) -> None:
        small_img = self.tmp_path / "tiny.jpg"
        small_img.write_bytes(b"123")
        mf = self._write_manifest(
            [
                {
                    "file": str(small_img),
                    "title": "Untitled",
                    "description": "No hashtags or season here.",
                    "alt_text": "Short",
                    "board": "Unknown Board",
                    "link": "ftp://invalid.example.com",
                }
            ]
        )
        errors, warnings, _ = validate_manifest.validate_manifest(
            mf, self.config, season="christmas_new_year"
        )
        joined = "\n".join(errors)
        self.assertIn("suspiciously small", joined)
        self.assertIn("placeholder/generic title", joined)
        self.assertIn("only 0 hashtags", joined)
        self.assertIn("link must start with http:// or https://", joined)
        self.assertIn("missing seasonal SEO", joined)
        self.assertTrue(any("alt_text is very short" in w for w in warnings))
        self.assertTrue(any("not in brand_config.json boards" in w for w in warnings))


class TestPrepareBatches(unittest.TestCase):
    def test_chunks_into_10_and_handles_filename_collisions(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            dir_a = tmp_path / "a"
            dir_b = tmp_path / "b"
            dir_a.mkdir()
            dir_b.mkdir()

            pins_a = []
            for i in range(7):
                img = dir_a / f"img_{i}.jpg"
                img.write_bytes(b"0" * 2048)
                pins_a.append(
                    {
                        "file": str(img),
                        "title": f"Title A{i}",
                        "description": "Desc #tag1 #tag2",
                        "alt_text": "Alt text description long enough.",
                        "board": "Quiet Strength",
                        "link": "https://harambestudio.gumroad.com/",
                    }
                )

            # Intentional filename collision on img_0.jpg
            pins_b = []
            for i in range(5):
                img = dir_b / f"img_{i}.jpg"
                img.write_bytes(b"1" * 2048)
                pins_b.append(
                    {
                        "file": str(img),
                        "title": f"Title B{i}",
                        "description": "Desc #tag1 #tag2",
                        "alt_text": "Alt text description long enough.",
                        "board": "Quiet Strength",
                        "link": "https://harambestudio.gumroad.com/",
                    }
                )

            mf_a = tmp_path / "a_copy.json"
            mf_b = tmp_path / "b_copy.json"
            mf_a.write_text(json.dumps(pins_a), encoding="utf-8")
            mf_b.write_text(json.dumps(pins_b), encoding="utf-8")
            out_dir = tmp_path / "batches"

            res = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPTS_DIR / "prepare_batches.py"),
                    str(mf_a),
                    str(mf_b),
                    "--out-dir",
                    str(out_dir),
                    "--batch-size",
                    "10",
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res.returncode, 0, msg=res.stderr)

            b1 = json.loads((out_dir / "batch_01" / "batch.json").read_text(encoding="utf-8"))
            b2 = json.loads((out_dir / "batch_02" / "batch.json").read_text(encoding="utf-8"))
            self.assertEqual(len(b1), 10)
            self.assertEqual(len(b2), 2)
            self.assertTrue((out_dir / "batch_01" / "browser_prompt.md").exists())
            # Colliding filename from manifest 2 should be prefixed
            self.assertTrue(b1[7]["staged_filename"].startswith("m02_01_"))

    def test_rejects_batch_size_over_10(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            mf = tmp_path / "empty.json"
            mf.write_text("[]", encoding="utf-8")
            res = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPTS_DIR / "prepare_batches.py"),
                    str(mf),
                    "--out-dir",
                    str(tmp_path / "out"),
                    "--batch-size",
                    "11",
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(res.returncode, 0)


if __name__ == "__main__":
    unittest.main()
