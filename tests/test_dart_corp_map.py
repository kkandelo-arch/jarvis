import io
import os
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import Mock, patch

os.environ.setdefault("DART_API_KEY", "unit-test-key")
import build_dart_corp_map as dart_map


def make_zip(xml_bytes):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("CORPCODE.xml", xml_bytes)
    return buffer.getvalue()


class DartCorpMapTests(unittest.TestCase):
    def test_extracts_xml_from_valid_zip(self):
        xml = b"<result><list><corp_code>001</corp_code></list></result>"
        self.assertEqual(dart_map.extract_corp_xml(make_zip(xml)), xml)

    def test_reports_dart_status_and_message_from_error_xml(self):
        response = b"<result><status>800</status><message>system maintenance</message></result>"
        with self.assertRaisesRegex(RuntimeError, "DART API 오류 800: system maintenance"):
            dart_map.extract_corp_xml(response)

    def test_rejects_non_zip_non_xml_response(self):
        with self.assertRaisesRegex(RuntimeError, "오류 XML도 아닙니다"):
            dart_map.extract_corp_xml(b"upstream gateway failure")

    def test_rejects_zip_without_xml_entry(self):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("README.txt", "no xml")
        with self.assertRaisesRegex(RuntimeError, "XML 파일이 없습니다"):
            dart_map.extract_corp_xml(buffer.getvalue())

    def test_zero_stock_mapping_preserves_existing_output(self):
        empty_xml = b"<result><list><corp_code>001</corp_code><corp_name>Private Co</corp_name><stock_code></stock_code></list></result>"
        response = Mock(content=make_zip(empty_xml), headers={"content-type": "application/zip"})
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            (root / "data").mkdir()
            output = root / "data" / "dart_corp_map.json"
            output.write_text('{"existing": true}', encoding="utf-8")
            with patch.object(dart_map.requests, "get", return_value=response), patch("os.getcwd", return_value=temp_dir):
                # main uses relative paths; execute with a temporary working directory.
                previous = os.getcwd()
                try:
                    os.chdir(temp_dir)
                    with self.assertRaisesRegex(RuntimeError, "매핑이 0건"):
                        dart_map.main()
                finally:
                    os.chdir(previous)
            self.assertEqual(output.read_text(encoding="utf-8"), '{"existing": true}')
            self.assertFalse((root / "data" / "dart_corp_map.json.tmp").exists())

    def test_successfully_writes_nonempty_mapping(self):
        xml = b"<result><list><corp_code>00123456</corp_code><corp_name>Example Corp</corp_name><stock_code>005930</stock_code></list></result>"
        response = Mock(content=make_zip(xml), headers={"content-type": "application/zip"})
        with tempfile.TemporaryDirectory() as temp_dir:
            previous = os.getcwd()
            try:
                os.chdir(temp_dir)
                with patch.object(dart_map.requests, "get", return_value=response):
                    dart_map.main()
                import json
                saved = json.loads(Path("data/dart_corp_map.json").read_text(encoding="utf-8"))
                self.assertEqual(saved["total_count"], 1)
                self.assertEqual(saved["mapping"]["005930"]["corp_code"], "00123456")
            finally:
                os.chdir(previous)


if __name__ == "__main__":
    unittest.main()
