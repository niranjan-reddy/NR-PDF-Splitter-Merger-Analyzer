import io
import logging
import os
import sys
import tempfile
import time
import unittest
from types import ModuleType, SimpleNamespace
from unittest.mock import patch
from pathlib import Path
from typing import cast
from zipfile import ZipFile

from PIL import Image
from pypdf import PdfReader, PdfWriter
from pypdf.generic import DecodedStreamObject, FloatObject, NameObject
from werkzeug.datastructures import MultiDict

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.serialization import pkcs12
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID
from datetime import datetime, timedelta, timezone

from app import create_app
from pdf_tools import InputError, parse_ranges


def pdf_bytes(widths=(101, 102, 103, 104), encrypted=False):
    stream = io.BytesIO()
    with PdfWriter() as writer:
        for width in widths:
            writer.add_blank_page(width=width, height=200)
        if encrypted:
            writer.encrypt("password")
        writer.write(stream)
    stream.seek(0)
    return stream


def widths(data):
    return [int(page.mediabox.width) for page in PdfReader(io.BytesIO(data)).pages]


def image_bytes(size, color, image_format="PNG"):
    stream = io.BytesIO()
    Image.new("RGB", size, color).save(stream, format=image_format)
    stream.seek(0)
    return stream


class RangeTests(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(parse_ranges(" 1 - 3, 4, 2-2 ", 4), [(1, 3), (4, 4), (2, 2)])

    def test_invalid(self):
        for value in ("", " ", "0", "-1", "3-2", "1-5", "5", "1,", ",1",
                      "1,,2", "1.5", "a", "1-2-3", "1;2", "1 2", "9" * 5000):
            with self.subTest(value=value[:40]), self.assertRaises(InputError):
                parse_ranges(value, 4)


class AppTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name) / "outputs"
        self.app = create_app({
            "TESTING": True,
            "OUTPUT_DIR": str(self.root),
            "OUTPUT_TTL_SECONDS": 3600,
            "SIGNING_HISTORY_FILE": str(Path(self.directory.name) / "signing-history.json"),
            "USER_PROFILE_FILE": str(Path(self.directory.name) / "profile.json"),
        })
        self.client = self.app.test_client()

    def tearDown(self):
        for handler in self.app.logger.handlers:
            handler.close()
        self.directory.cleanup()

    def download(self, url):
        response = self.client.get(url)
        data = response.get_data()
        response.close()
        self.assertEqual(response.status_code, 200)
        return data

    def split(self, ranges="1-2, 3, 4"):
        return self.client.post("/api/split", data={
            "file": (pdf_bytes(), "report.pdf"), "ranges": ranges,
        })

    def test_application_logging_and_rotation(self):
        log_file = self.root.parent / "application.log"
        self.client.post("/api/encrypt?secret=query-secret", data={"password": "password-secret"})
        contents = log_file.read_text(encoding="utf-8")
        self.assertIn("Application initialized", contents)
        self.assertIn("endpoint=encrypt status=400", contents)
        self.assertNotIn("query-secret", contents)
        self.assertNotIn("password-secret", contents)
        handler = self.app.logger.handlers[0]
        self.assertEqual(handler.maxBytes, 10 * 1024 * 1024)
        self.assertEqual(handler.backupCount, 1)
        handler.maxBytes = 250
        for _ in range(10):
            self.client.get("/api/version")
        self.assertTrue(log_file.with_name("application.log.1").exists())
        self.assertLessEqual(log_file.stat().st_size, handler.maxBytes)

    def test_application_logs_to_console(self):
        stream = io.StringIO()
        handler = cast(logging.StreamHandler, self.app.logger.handlers[1])
        with patch.object(handler, "stream", stream):
            self.client.get("/api/version")
        self.assertIn("endpoint=application_version status=200", stream.getvalue())

    def test_compress_pdfs_returns_metadata_and_downloads(self):
        response = self.client.post("/api/compress", data={
            "files": [(pdf_bytes(), "document.pdf")],
        })
        self.assertEqual(response.status_code, 200)
        payload = response.get_json()
        self.assertEqual(len(payload["files"]), 1)
        file = payload["files"][0]
        self.assertTrue(file["name"].endswith("_compressed.pdf"))
        self.assertEqual(file["page_count"], 4)
        self.assertGreaterEqual(file["original_size"], file["compressed_size"])
        self.assertGreaterEqual(file["saved_percent"], 0)
        downloaded = self.download(file["url"])
        self.assertEqual(widths(downloaded), [101, 102, 103, 104])

    def test_compress_recompresses_embedded_images(self):
        image = Image.effect_noise((600, 600), 150).convert("RGB")
        pdf_stream = io.BytesIO()
        image.save(pdf_stream, "PDF", resolution=150.0, quality=100)
        response = self.client.post("/api/compress", data={
            "files": [(io.BytesIO(pdf_stream.getvalue()), "image-document.pdf")],
        })
        self.assertEqual(response.status_code, 200)
        file = response.get_json()["files"][0]
        self.assertGreater(file["recompressed_images"], 0)
        downloaded = self.download(file["url"])
        self.assertLessEqual(len(downloaded), len(pdf_stream.getvalue()))

    def test_compress_requires_pdf_upload(self):
        response = self.client.post("/api/compress", data={})
        self.assertEqual(response.status_code, 400)
        self.assertIn("at least one PDF", response.get_json()["error"])

    def test_signing_history_remembers_only_text_fields(self):
        first = self.client.post("/api/signing-history", json={
            "reason": "Approval", "location": "Hyderabad", "contact": "test@example.com",
        })
        self.assertEqual(first.status_code, 200)
        second = self.client.post("/api/signing-history", json={
            "reason": "Review", "location": "Hyderabad", "contact": "test@example.com",
        })
        self.assertEqual(second.status_code, 200)
        history = self.client.get("/api/signing-history").get_json()
        self.assertEqual(history["reason"], ["Review", "Approval"])
        self.assertEqual(history["location"][0], "Hyderabad")
        self.assertEqual(history["contact"][0], "test@example.com")

    def test_user_profile_and_pdf_encryption_use_master_password(self):
        profile = self.client.post("/api/profile", json={
            "name": "Test User", "email": "test@example.com",
            "organization": "Test Org", "phone": "123", "address": "Test Address",
            "master_password": "MasterSecret123", "master_password_confirm": "MasterSecret123",
        })
        self.assertEqual(profile.status_code, 200)
        public = self.client.get("/api/profile").get_json()
        self.assertTrue(public["master_password_configured"])
        self.assertNotIn("master_password", public)

        response = self.client.post("/api/encrypt", data={
            "files": [(pdf_bytes(), "document.pdf")],
            "password": "ShareSecret123",
        })
        self.assertEqual(response.status_code, 200)
        file = response["files"][0] if isinstance(response, dict) else response.get_json()["files"][0]
        encrypted = self.download(file["url"])
        reader = PdfReader(io.BytesIO(encrypted))
        self.assertTrue(reader.is_encrypted)
        self.assertNotEqual(reader.decrypt("ShareSecret123"), 0)
        self.assertNotEqual(reader.decrypt("MasterSecret123"), 0)

    def test_sign_requires_certificate_or_pfx(self):
        response = self.client.post("/api/sign", data={
            "files": [(pdf_bytes(), "document.pdf")],
            "reason": "Approval",
        })
        self.assertEqual(response.status_code, 400)
        self.assertIn("PKCS#12/PFX", response.get_json()["error"])

    def test_sign_with_pkcs12_returns_signed_pdf(self):
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Test Signer")])
        cert = (x509.CertificateBuilder().subject_name(subject).issuer_name(subject)
                .public_key(key.public_key()).serial_number(x509.random_serial_number())
                .not_valid_before(datetime.now(timezone.utc) - timedelta(days=1))
                .not_valid_after(datetime.now(timezone.utc) + timedelta(days=30))
                .sign(key, hashes.SHA256()))
        p12 = pkcs12.serialize_key_and_certificates(
            b"Test Signer", key, cert, None, serialization.BestAvailableEncryption(b"secret")
        )
        response = self.client.post("/api/sign", data={
            "files": [(pdf_bytes(), "document.pdf")],
            "p12_certificate": (io.BytesIO(p12), "signer.p12"),
            "certificate_password": "secret",
            "reason": "Test approval",
            "location": "Test location",
            "contact": "signer@example.test",
        })
        if response.status_code != 200:
            self.fail(response.get_json())
        payload = response.get_json()
        downloaded = self.download(payload["files"][0]["url"])
        self.assertTrue(payload["files"][0]["name"].endswith("_signed.pdf"))
        self.assertGreater(len(downloaded), len(pdf_bytes().getvalue()))

    def test_uninstallers_never_delete_local_profile_or_cache(self):
        project = Path(__file__).resolve().parents[1]
        setup_script = (project / "build_windows" / "setup.iss").read_text(encoding="utf-8")
        uninstaller_source = (project / "build_windows" / "uninstaller.py").read_text(encoding="utf-8")
        self.assertNotIn("DelTree", setup_script)
        self.assertNotIn("REMOVEUSERDATA=1", setup_script)
        self.assertNotIn("REMOVEUSERDATA=1", uninstaller_source)
        self.assertIn("REMOVEUSERDATA=0", uninstaller_source)

    def test_shutdown_endpoint_requests_termination(self):
        response = self.client.post("/api/shutdown")
        self.assertEqual(response.status_code, 200)
        self.assertIn("shutting down", response.get_json()["message"])

    def test_home_and_assets(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Split a PDF", response.data)
        self.assertIn(b"Images to PDF", response.data)
        self.assertIn(b"Documents to PDF", response.data)
        self.assertEqual(response.data.count(b'class="secondary reset"'), 8)
        for label in (b'Split PDF', b'Merge PDFs', b'Convert to PDF', b'Analyze / Compress PDFs', b'Sign / Encrypt PDFs', b'Encrypt PDFs'):
            self.assertIn(label, response.data)
        self.assertIn(b'id="compress-title"', response.data)
        self.assertIn(b'id="sign-title"', response.data)
        self.assertIn(b'app-version', response.data)
        self.assertIn(b'id="exit-app"', response.data)
        self.assertIn(b'v2.2.0', response.data)
        version = self.client.get("/api/version")
        self.assertEqual(version.get_json()["version"], "2.2.0")
        self.assertGreater(response.data.index(b'id="analyze-title"'),
                           response.data.index(b'id="merge-title"'))
        self.assertIn("script-src 'self'", response.headers["Content-Security-Policy"])
        for path in ("/static/app.js", "/static/style.css"):
            response = self.client.get(path)
            self.assertEqual(response.status_code, 200)
            response.close()

    def test_split_pages_names_and_zip(self):
        response = self.split()
        self.assertEqual(response.status_code, 200)
        payload = response.get_json()
        self.assertEqual([file["pages"] for file in payload["files"]], [2, 1, 1])
        expected = [[101, 102], [103], [104]]
        for file, pages in zip(payload["files"], expected):
            self.assertTrue(file["name"].startswith("report_part_"))
            self.assertEqual(widths(self.download(file["url"])), pages)
        with ZipFile(io.BytesIO(self.download(payload["archive"]["url"]))) as archive:
            self.assertEqual(archive.namelist(), [file["name"] for file in payload["files"]])
            for file, pages in zip(payload["files"], expected):
                self.assertEqual(widths(archive.read(file["name"])), pages)

    def test_duplicate_and_overlapping_ranges_preserve_request_order(self):
        payload = self.split("4, 1-2, 1-2").get_json()
        self.assertEqual(len({file["name"] for file in payload["files"]}), 3)
        self.assertEqual(
            [widths(self.download(file["url"])) for file in payload["files"]],
            [[104], [101, 102], [101, 102]],
        )

    def test_out_of_bounds_is_atomic(self):
        response = self.split("1, 5")
        self.assertEqual(response.status_code, 400)
        self.assertIn("4 pages", response.get_json()["error"])
        self.assertEqual(list(self.root.iterdir()), [])

    def test_merge_preserves_file_and_page_order(self):
        response = self.client.post("/api/merge", data=MultiDict([
            ("files", (pdf_bytes((301, 302)), "same.pdf")),
            ("files", (pdf_bytes((101,)), "same.pdf")),
            ("files", (pdf_bytes((201, 202)), "third.pdf")),
        ]))
        self.assertEqual(response.status_code, 200)
        file = response.get_json()["file"]
        self.assertRegex(file["name"], r"^Merged PDFs \d{8}-\d{6}\.pdf$")
        self.assertEqual(file["pages"], 5)
        self.assertEqual(widths(self.download(file["url"])), [301, 302, 101, 201, 202])

    def test_images_to_pdf_sorts_filenames_and_returns_one_page_per_image(self):
        response = self.client.post("/api/images-to-pdf", data=MultiDict([
            ("files", (image_bytes((30, 40), "blue"), "z-last.png")),
            ("files", (image_bytes((50, 60), "red", "JPEG"), "A-first.jpg")),
        ]))
        self.assertEqual(response.status_code, 200)
        payload = response.get_json()
        self.assertEqual(payload["file"]["pages"], 2)
        reader = PdfReader(io.BytesIO(self.download(payload["file"]["url"])))
        self.assertEqual(len(reader.pages), 2)
        self.assertAlmostEqual(float(reader.pages[0].mediabox.width), 36, places=1)
        self.assertAlmostEqual(float(reader.pages[1].mediabox.width), 21.6, places=1)

    def test_images_to_pdf_rejects_missing_invalid_and_unsupported_images(self):
        self.assertEqual(self.client.post("/api/images-to-pdf").status_code, 400)
        cases = [
            (io.BytesIO(b"not an image"), "broken.png"),
            (image_bytes((10, 10), "red"), "unsupported.svg"),
        ]
        for stream, filename in cases:
            with self.subTest(filename=filename):
                response = self.client.post("/api/images-to-pdf", data={
                    "files": (stream, filename),
                })
                self.assertEqual(response.status_code, 400)
                self.assertIn("error", response.get_json())
        self.assertEqual(list(self.root.iterdir()), [])

    def test_document_to_pdf_uses_word_automation_and_publishes_download(self):
        class ComError(Exception):
            pass

        document = SimpleNamespace(Close=unittest.mock.Mock())

        def open_document(source, **kwargs):
            self.assertTrue(Path(source).is_file())
            self.assertTrue(kwargs["ReadOnly"])
            self.assertFalse(kwargs["AddToRecentFiles"])
            return document

        def export_pdf(filename, export_format):
            self.assertEqual(export_format, 17)
            Path(filename).write_bytes(pdf_bytes((777,)).getvalue())

        document.ExportAsFixedFormat = export_pdf
        application = SimpleNamespace(
            Documents=SimpleNamespace(Open=open_document),
            Quit=unittest.mock.Mock(),
        )
        pythoncom = ModuleType("pythoncom")
        pythoncom.CoInitialize = unittest.mock.Mock()
        pythoncom.CoUninitialize = unittest.mock.Mock()
        pywintypes = ModuleType("pywintypes")
        pywintypes.com_error = ComError
        win32com = ModuleType("win32com")
        win32com.__path__ = []
        client = ModuleType("win32com.client")
        client.DispatchEx = unittest.mock.Mock(return_value=application)
        with patch.dict(sys.modules, {
            "pythoncom": pythoncom,
            "pywintypes": pywintypes,
            "win32com": win32com,
            "win32com.client": client,
        }):
            response = self.client.post("/api/document-to-pdf", data={
                "file": (io.BytesIO(b"document contents"), "report.docx"),
            })
        self.assertEqual(response.status_code, 200)
        payload = response.get_json()
        self.assertEqual(payload["file"]["name"], "Converted report.pdf")
        self.assertEqual(widths(self.download(payload["file"]["url"])), [777])
        self.assertEqual(client.DispatchEx.call_args.args, ("Word.Application",))
        self.assertEqual(application.AutomationSecurity, 3)
        pythoncom.CoInitialize.assert_called_once()
        pythoncom.CoUninitialize.assert_called_once()
        document.Close.assert_called_once_with(False)
        application.Quit.assert_called_once()

    def test_document_to_pdf_requires_one_supported_file_and_office(self):
        self.assertEqual(self.client.post("/api/document-to-pdf").status_code, 400)
        response = self.client.post("/api/document-to-pdf", data={
            "file": (io.BytesIO(b"contents"), "report.exe"),
        })
        self.assertEqual(response.status_code, 400)
        response = self.client.post("/api/document-to-pdf", data=MultiDict([
            ("file", (io.BytesIO(b"first"), "first.docx")),
            ("file", (io.BytesIO(b"second"), "second.docx")),
        ]))
        self.assertEqual(response.status_code, 400)
        with patch.dict(sys.modules, {
            "pythoncom": None,
            "pywintypes": None,
            "win32com": None,
            "win32com.client": None,
        }):
            response = self.client.post("/api/document-to-pdf", data={
                "file": (io.BytesIO(b"document contents"), "report.docx"),
            })
        self.assertEqual(response.status_code, 503)
        self.assertIn("pywin32", response.get_json()["error"])
        self.assertEqual(list(self.root.iterdir()), [])

    def test_document_to_pdf_routes_excel_and_powerpoint_to_their_apps(self):
        class ComError(Exception):
            pass

        for filename, prog_id, collection_name, export_kind in (
            ("report.xlsx", "Excel.Application", "Workbooks", "excel"),
            ("slides.pptx", "PowerPoint.Application", "Presentations", "powerpoint"),
        ):
            with self.subTest(filename=filename):
                document = SimpleNamespace(Close=unittest.mock.Mock())
                if export_kind == "excel":
                    def export_pdf(export_type, destination):
                        self.assertEqual(export_type, 0)
                        Path(destination).write_bytes(pdf_bytes((888,)).getvalue())

                    document.ExportAsFixedFormat = export_pdf
                    open_document = unittest.mock.Mock(return_value=document)
                else:
                    def export_pdf(destination, file_type):
                        self.assertEqual(file_type, 32)
                        Path(destination).write_bytes(pdf_bytes((999,)).getvalue())

                    document.SaveAs = export_pdf
                    open_document = unittest.mock.Mock(return_value=document)
                application = SimpleNamespace(
                    Quit=unittest.mock.Mock(),
                    **{collection_name: SimpleNamespace(Open=open_document)},
                )
                pythoncom = ModuleType("pythoncom")
                pythoncom.CoInitialize = unittest.mock.Mock()
                pythoncom.CoUninitialize = unittest.mock.Mock()
                pywintypes = ModuleType("pywintypes")
                pywintypes.com_error = ComError
                win32com = ModuleType("win32com")
                win32com.__path__ = []
                client = ModuleType("win32com.client")
                client.DispatchEx = unittest.mock.Mock(return_value=application)
                with patch.dict(sys.modules, {
                    "pythoncom": pythoncom,
                    "pywintypes": pywintypes,
                    "win32com": win32com,
                    "win32com.client": client,
                }):
                    response = self.client.post("/api/document-to-pdf", data={
                        "file": (io.BytesIO(b"document contents"), filename),
                    })
                self.assertEqual(response.status_code, 200)
                self.assertEqual(client.DispatchEx.call_args.args, (prog_id,))
                self.assertEqual(
                    widths(self.download(response.get_json()["file"]["url"])),
                    [888 if export_kind == "excel" else 999],
                )
                document.Close.assert_called_once_with(False)
                application.Quit.assert_called_once()

    def test_missing_uploads(self):
        for endpoint in ("split", "merge"):
            response = self.client.post(f"/api/{endpoint}", data={})
            self.assertEqual(response.status_code, 400)
        response = self.client.post("/api/merge", data={"files": (pdf_bytes(), "one.pdf")})
        self.assertEqual(response.status_code, 400)
        response = self.client.post("/api/split", data=MultiDict([
            ("file", (pdf_bytes(), "a.pdf")), ("file", (pdf_bytes(), "b.pdf")),
            ("ranges", "1"),
        ]))
        self.assertEqual(response.status_code, 400)

    def test_invalid_pdf_inputs(self):
        cases = [
            (b"not a PDF", "bad.pdf"), (b"", "empty.pdf"),
            (pdf_bytes().getvalue(), "wrong.txt"),
            (pdf_bytes(encrypted=True).getvalue(), "locked.pdf"),
            (pdf_bytes(()).getvalue(), "no-pages.pdf"),
            (pdf_bytes().getvalue(), ""),
        ]
        for data, filename in cases:
            with self.subTest(filename=filename):
                response = self.client.post("/api/split", data={
                    "file": (io.BytesIO(data), filename), "ranges": "1",
                })
                self.assertEqual(response.status_code, 400)
                self.assertIn("error", response.get_json())
        self.assertEqual(list(self.root.iterdir()), [])

    def test_bad_merge_does_not_publish_partial_output(self):
        response = self.client.post("/api/merge", data=MultiDict([
            ("files", (pdf_bytes(), "valid.pdf")),
            ("files", (io.BytesIO(b"bad"), "invalid.pdf")),
        ]))
        self.assertEqual(response.status_code, 400)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_safe_output_names_and_isolated_operations(self):
        response = self.client.post("/api/split", data={
            "file": (pdf_bytes(), "../../report.pdf"), "ranges": "1",
        })
        file = response.get_json()["files"][0]
        self.assertEqual(file["name"], "report_part_01_pages_1.pdf")
        second_file = self.split("1").get_json()["files"][0]
        self.assertNotEqual(file["url"], second_file["url"])
        self.assertEqual(widths(self.download(file["url"])), [101])

    def test_expiration_and_cleanup(self):
        payload = self.split().get_json()
        job = next(self.root.iterdir())
        old = time.time() - 3700
        os.utime(job, (old, old))
        response = self.client.get(payload["files"][0]["url"])
        self.assertEqual(response.status_code, 410)
        result = self.app.test_cli_runner().invoke(args=["cleanup-outputs"])
        self.assertEqual(result.exit_code, 0)
        self.assertFalse(job.exists())
        self.assertEqual(self.client.get(payload["archive"]["url"]).status_code, 404)

    def test_new_operation_cleans_expired_outputs(self):
        self.split()
        old_job = next(self.root.iterdir())
        old = time.time() - 3700
        os.utime(old_job, (old, old))
        self.assertEqual(self.split().status_code, 200)
        self.assertFalse(old_job.exists())

    def test_unknown_and_traversal_downloads(self):
        for url in ("/downloads/no-job/test.pdf",
                    f"/downloads/{'a' * 32}/test.pdf",
                    "/missing"):
            self.assertEqual(self.client.get(url).status_code, 404)
        file = self.split("1").get_json()["files"][0]
        base = file["url"].rsplit("/", 1)[0]
        self.assertEqual(self.client.get(base + "/..%5Capp.py").status_code, 404)

    def test_request_limit(self):
        self.app.config["MAX_CONTENT_LENGTH"] = 512
        response = self.client.post("/api/split", data={
            "file": (io.BytesIO(b"x" * 1024), "large.pdf"), "ranges": "1",
        })
        self.assertEqual(response.status_code, 413)
        self.assertIn("Upload too large", response.get_json()["error"])

    def test_reset_deletes_only_selected_job(self):
        split = self.split().get_json()
        merge = self.client.post("/api/merge", data=MultiDict([
            ("files", (pdf_bytes(), "a.pdf")),
            ("files", (pdf_bytes(), "b.pdf")),
        ])).get_json()
        self.assertEqual(self.client.delete(split["cleanup_url"]).status_code, 204)
        for file in [*split["files"], split["archive"]]:
            self.assertEqual(self.client.get(file["url"]).status_code, 404)
        self.assertEqual(widths(self.download(merge["file"]["url"])), [101, 102, 103, 104] * 2)
        self.assertEqual(self.client.delete(merge["cleanup_url"]).status_code, 204)
        self.assertEqual(self.client.get(merge["file"]["url"]).status_code, 404)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_reset_missing_or_invalid_job(self):
        payload = self.split().get_json()
        for _ in range(2):
            self.assertEqual(self.client.delete(payload["cleanup_url"]).status_code, 204)
        self.assertEqual(self.client.delete("/api/jobs/" + "a" * 32).status_code, 204)
        self.assertEqual(self.client.delete("/api/jobs/invalid").status_code, 404)
        self.assertEqual(self.client.delete("/api/jobs/..%5Coutputs").status_code, 404)

    def test_reset_reports_cleanup_failure(self):
        payload = self.split("1").get_json()
        with patch("app.shutil.rmtree", side_effect=PermissionError("File in use")):
            with self.assertLogs(self.app.logger, level="ERROR"):
                response = self.client.delete(payload["cleanup_url"])
        self.assertEqual(response.status_code, 409)
        self.assertIn("try Reset again", response.get_json()["error"])
        self.assertEqual(widths(self.download(payload["files"][0]["url"])), [101])
        self.assertEqual(self.client.delete(payload["cleanup_url"]).status_code, 204)

    def test_analysis_summary_metadata_and_page_dimensions(self):
        stream = io.BytesIO()
        with PdfWriter() as writer:
            portrait = writer.add_blank_page(width=100, height=200)
            portrait[NameObject("/UserUnit")] = FloatObject(2)
            writer.add_blank_page(width=100, height=200).rotate(90)
            writer.add_blank_page(width=100, height=100)
            writer.add_metadata({"/Title": "<script>Example</script>", "/Author": "Test Author"})
            writer.write(stream)
        size = stream.tell()
        stream.seek(0)
        response = self.client.post("/api/analyze", data={"file": (stream, "summary.pdf")})
        self.assertEqual(response.status_code, 200)
        analysis = response.get_json()["analysis"]
        self.assertEqual(analysis["filename"], "summary.pdf")
        self.assertEqual(analysis["size_bytes"], size)
        self.assertFalse(analysis["encrypted"])
        self.assertEqual(analysis["page_count"], 3)
        self.assertEqual(analysis["metadata"]["Title"], "<script>Example</script>")
        self.assertEqual(analysis["metadata"]["Author"], "Test Author")
        self.assertEqual(analysis["document_properties"]["Author"], "Test Author")
        self.assertIsNone(analysis["document_properties"]["Subject"])
        self.assertEqual(analysis["pages"], [
            {"number": 1, "width_points": 200, "height_points": 400,
             "rotation": 0, "orientation": "Portrait"},
            {"number": 2, "width_points": 200, "height_points": 100,
             "rotation": 90, "orientation": "Landscape"},
            {"number": 3, "width_points": 100, "height_points": 100,
             "rotation": 0, "orientation": "Square"},
        ])
        self.assertEqual(list(self.root.iterdir()), [])

    def test_analysis_encrypted_pdf(self):
        stream = pdf_bytes(encrypted=True)
        size = len(stream.getvalue())
        response = self.client.post("/api/analyze", data={"file": (stream, "locked.pdf")})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["analysis"], {
            "filename": "locked.pdf", "size_bytes": size, "encrypted": True,
            "page_count": None, "metadata": {}, "document_properties": {}, "pages": [],
        })
        self.assertEqual(list(self.root.iterdir()), [])

    def test_analysis_invalid_uploads(self):
        self.assertEqual(self.client.post("/api/analyze").status_code, 400)
        for stream, filename in [
            (io.BytesIO(b"invalid"), "bad.pdf"), (io.BytesIO(), "empty.pdf"),
            (pdf_bytes(()), "zero.pdf"), (pdf_bytes(), "wrong.txt"),
        ]:
            with self.subTest(filename=filename):
                response = self.client.post("/api/analyze", data={"file": (stream, filename)})
                self.assertEqual(response.status_code, 400)
                self.assertIn("error", response.get_json())
        self.assertEqual(list(self.root.iterdir()), [])

    def test_analysis_multiple_files_and_individual_errors(self):
        response = self.client.post("/api/analyze", data=MultiDict([
            ("file", (pdf_bytes((100,)), "same.pdf")),
            ("file", (io.BytesIO(b"invalid"), "broken.pdf")),
            ("file", (pdf_bytes((200, 300)), "same.pdf")),
            ("file", (pdf_bytes(encrypted=True), "locked.pdf")),
            ("file", (pdf_bytes(), "wrong.txt")),
        ]))
        self.assertEqual(response.status_code, 200)
        results = response.get_json()["analyses"]
        self.assertEqual(len(results), 5)
        self.assertEqual(results[0]["analysis"]["page_count"], 1)
        self.assertEqual(results[1]["filename"], "broken.pdf")
        self.assertIn("error", results[1])
        self.assertEqual(results[2]["analysis"]["page_count"], 2)
        self.assertTrue(results[3]["analysis"]["encrypted"])
        self.assertIn("error", results[4])
        self.assertEqual(list(self.root.iterdir()), [])

    def test_analysis_xmp_metadata_and_info_precedence(self):
        stream = io.BytesIO()
        with PdfWriter() as writer:
            writer.add_blank_page(width=100, height=200)
            writer.add_metadata({"/Title": "Info title", "/Author": " "})
            xmp = DecodedStreamObject()
            xmp.set_data(b'''<x:xmpmeta xmlns:x="adobe:ns:meta/">
              <rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">
                <rdf:Description rdf:about=""
                  xmlns:dc="http://purl.org/dc/elements/1.1/"
                  xmlns:xmp="http://ns.adobe.com/xap/1.0/"
                  xmlns:pdf="http://ns.adobe.com/pdf/1.3/">
                  <dc:creator><rdf:Seq><rdf:li>First Author</rdf:li>
                    <rdf:li>Second Author</rdf:li></rdf:Seq></dc:creator>
                  <dc:title><rdf:Alt><rdf:li xml:lang="x-default">XMP title</rdf:li></rdf:Alt></dc:title>
                  <dc:description><rdf:Alt><rdf:li xml:lang="x-default">XMP subject</rdf:li></rdf:Alt></dc:description>
                  <dc:subject><rdf:Bag><rdf:li>Example</rdf:li></rdf:Bag></dc:subject>
                  <xmp:CreatorTool>Example Tool</xmp:CreatorTool>
                  <xmp:CreateDate>2026-10-19T10:00:00Z</xmp:CreateDate>
                </rdf:Description>
              </rdf:RDF>
            </x:xmpmeta>''')
            xmp[NameObject("/Type")] = NameObject("/Metadata")
            xmp[NameObject("/Subtype")] = NameObject("/XML")
            writer.root_object[NameObject("/Metadata")] = writer._add_object(xmp)
            writer.write(stream)
        stream.seek(0)
        response = self.client.post("/api/analyze", data={"file": (stream, "xmp.pdf")})
        self.assertEqual(response.status_code, 200)
        payload = response.get_json()
        self.assertEqual(payload["analysis"], payload["analyses"][0]["analysis"])
        properties = payload["analysis"]["document_properties"]
        self.assertEqual(properties["Author"], "First Author, Second Author")
        self.assertEqual(properties["Title"], "Info title")
        self.assertEqual(properties["Subject"], "XMP subject")
        self.assertEqual(properties["Keywords"], "Example")
        self.assertEqual(properties["Creator"], "Example Tool")
        self.assertTrue(properties["CreationDate"].startswith("2026-10-19"))
        self.assertIsNone(properties["ModDate"])

    def test_analysis_does_not_change_existing_job(self):
        payload = self.split("1").get_json()
        response = self.client.post("/api/analyze", data={"file": (pdf_bytes(), "test.pdf")})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(widths(self.download(payload["files"][0]["url"])), [101])

    def test_analysis_request_limit(self):
        self.app.config["MAX_CONTENT_LENGTH"] = 512
        response = self.client.post("/api/analyze", data={
            "file": (io.BytesIO(b"x" * 1024), "large.pdf"),
        })
        self.assertEqual(response.status_code, 413)


if __name__ == "__main__":
    unittest.main()
