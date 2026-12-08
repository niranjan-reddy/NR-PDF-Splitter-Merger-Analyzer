"""Flask application and temporary download lifecycle."""

import json
import logging
import os
import threading
import re
import shutil
import tempfile
import time
from datetime import datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path
from uuid import uuid4
from zipfile import ZIP_DEFLATED, ZipFile

import click
from flask import Flask, g, jsonify, render_template, request, send_from_directory, url_for
from pypdf.errors import PdfReadError
from werkzeug.exceptions import HTTPException

from version import __version__

from pdf_tools import (
    InputError,
    OfficeUnavailable,
    analyze_pdf,
    compress_pdf,
    document_to_pdf,
    encrypt_pdf,
    images_to_pdf as convert_images_to_pdf,
    merge_pdfs,
    parse_ranges,
    read_pdf,
    sign_pdf,
    split_pdf,
)


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.from_mapping(
        MAX_CONTENT_LENGTH=int(os.environ.get("MAX_UPLOAD_MB", "100")) * 1024 * 1024,
        OUTPUT_TTL_SECONDS=int(os.environ.get("OUTPUT_TTL_SECONDS", "3600")),
        DESKTOP_MODE=os.environ.get("PDF_DESKTOP_MODE", "0") == "1",
        OUTPUT_DIR=os.environ.get(
            "PDF_OUTPUT_DIR", str(Path(app.instance_path) / "outputs")
        ),
    )
    if test_config:
        app.config.update(test_config)
    if app.config["OUTPUT_TTL_SECONDS"] <= 0:
        raise ValueError("OUTPUT_TTL_SECONDS must be positive.")
    if app.config["MAX_CONTENT_LENGTH"] <= 0:
        raise ValueError("MAX_UPLOAD_MB must be positive.")
    output_root = Path(app.config["OUTPUT_DIR"]).resolve()
    output_root.mkdir(parents=True, exist_ok=True)

    log_path = Path(app.config.get("LOG_FILE") or os.environ.get(
        "PDF_LOG_FILE", str(output_root.parent / "application.log")
    )).resolve()
    log_path.parent.mkdir(parents=True, exist_ok=True)
    logger = logging.Logger(f"pdf_workshop.{id(app)}", logging.INFO)
    formatter = logging.Formatter("%(asctime)s %(levelname)s %(message)s")
    file_handler = RotatingFileHandler(
        log_path, maxBytes=10 * 1024 * 1024, backupCount=1, encoding="utf-8", delay=True
    )
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)
    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)
    app.logger = logger
    app.logger.info("Application initialized")

    profile_path = Path(app.config.get(
        "USER_PROFILE_FILE",
        str(Path(os.environ.get("APPDATA", str(Path.home() / "AppData" / "Roaming"))) / "NR PDF Workshop Profile" / "profile.json"),
    ))
    profile_path.parent.mkdir(parents=True, exist_ok=True)

    signing_history_path = Path(app.config.get(
        "SIGNING_HISTORY_FILE",
        str(Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local"))) / "NR PDF Workshop" / "signing-history.json"),
    ))
    signing_history_path.parent.mkdir(parents=True, exist_ok=True)

    def read_signing_history():
        try:
            data = json.loads(signing_history_path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except (FileNotFoundError, json.JSONDecodeError, OSError):
            pass
        return {"reason": [], "location": [], "contact": []}

    def read_user_profile():
        try:
            data = json.loads(profile_path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except (FileNotFoundError, json.JSONDecodeError, OSError):
            pass
        return {
            "name": "", "email": "", "organization": "", "phone": "",
            "address": "", "master_password": "",
        }

    def public_user_profile(profile):
        return {
            key: profile.get(key, "")
            for key in ("name", "email", "organization", "phone", "address")
        } | {"master_password_configured": bool(profile.get("master_password", ""))}

    def remember_signing_value(history, field, value):
        value = (value or "").strip()
        if not value:
            return
        values = [item for item in history[field] if item != value]
        history[field] = [value] + values[:24]

    def cleanup_outputs():
        cutoff = time.time() - app.config["OUTPUT_TTL_SECONDS"]
        for directory in output_root.iterdir():
            if re.fullmatch(r"[0-9a-f]{32}", directory.name) and directory.is_dir():
                try:
                    if directory.stat().st_mtime < cutoff:
                        shutil.rmtree(directory)
                except FileNotFoundError:
                    # Another worker may have removed the same expired output.
                    continue

    @app.post("/api/shutdown")
    def shutdown():
        def terminate():
            time.sleep(0.25)
            os._exit(0)

        if app.config.get("DESKTOP_MODE") and not app.config.get("TESTING"):
            threading.Thread(target=terminate, daemon=True).start()
        return jsonify(message="NR PDF Workshop is shutting down."), 200

    @app.get("/api/profile")
    def user_profile():
        return jsonify(public_user_profile(read_user_profile()))

    @app.post("/api/profile")
    def save_user_profile():
        data = request.get_json(silent=True) or {}
        profile = read_user_profile()
        for field in ("name", "email", "organization", "phone", "address"):
            profile[field] = str(data.get(field, profile.get(field, "")))[:500]

        master_password = data.get("master_password")
        master_password_confirm = data.get("master_password_confirm")
        if master_password is not None:
            master_password = str(master_password)
            if master_password or master_password_confirm:
                if master_password != str(master_password_confirm or ""):
                    return jsonify(error="Master Password and confirmation do not match."), 400
                if len(master_password) < 8:
                    return jsonify(error="Master Password must contain at least 8 characters."), 400
                profile["master_password"] = master_password

        try:
            profile_path.write_text(json.dumps(profile, ensure_ascii=False, indent=2), encoding="utf-8")
        except OSError:
            app.logger.exception("Could not save user profile")
            return jsonify(error="Could not save the permanent local user profile."), 500
        return jsonify(public_user_profile(profile))

    @app.get("/api/signing-history")
    def signing_history():
        return jsonify(read_signing_history())

    @app.post("/api/signing-history")
    def save_signing_history():
        data = request.get_json(silent=True) or {}
        history = read_signing_history()
        for field in ("reason", "location", "contact"):
            if field not in history:
                history[field] = []
            remember_signing_value(history, field, data.get(field, ""))
        try:
            signing_history_path.write_text(json.dumps(history, ensure_ascii=False, indent=2), encoding="utf-8")
        except OSError as error:
            app.logger.exception("Could not save signing history")
            return jsonify(error="Could not save signing field history on this computer."), 500
        return jsonify(history)

    @app.get("/api/version")
    def application_version():
        return jsonify(version=__version__)

    @app.cli.command("cleanup-outputs")
    def cleanup_command():
        """Remove expired output directories."""
        cleanup_outputs()
        app.logger.info("Expired output cleanup completed")
        click.echo("Expired outputs removed.")

    @app.get("/")
    def index():
        return render_template(
            "index.html",
            max_upload_mb=app.config["MAX_CONTENT_LENGTH"] // (1024 * 1024),
            retention_minutes=app.config["OUTPUT_TTL_SECONDS"] / 60,
            app_version=__version__,
        )

    def download_info(job, name, **metadata):
        return {
            "name": name,
            "url": url_for("download", job=job, filename=name),
            **metadata,
        }

    @app.post("/api/analyze")
    def analyze():
        uploads = request.files.getlist("file")
        if not uploads:
            raise InputError("Upload at least one PDF to analyze.")
        if len(uploads) == 1:
            analysis = analyze_pdf(uploads[0])
            return jsonify(analysis=analysis, analyses=[{"analysis": analysis}])
        results = []
        for upload in uploads:
            try:
                results.append({"analysis": analyze_pdf(upload)})
            except InputError as error:
                results.append({"filename": upload.filename, "error": str(error)})
            except PdfReadError as error:
                app.logger.warning("PDF could not be analyzed: %s", error)
                results.append({
                    "filename": upload.filename,
                    "error": "This PDF is empty, damaged, or unreadable. Upload a valid PDF.",
                })
        return jsonify(analyses=results)

    @app.post("/api/split")
    def split():
        cleanup_outputs()
        uploads = request.files.getlist("file")
        if len(uploads) != 1:
            raise InputError("Upload exactly one PDF to split.")
        reader = read_pdf(uploads[0])
        ranges = parse_ranges(request.form.get("ranges", ""), len(reader.pages))
        job = uuid4().hex
        with tempfile.TemporaryDirectory(prefix="split-") as working:
            work = Path(working)
            results = split_pdf(reader, ranges, uploads[0].filename, work)
            archive_name = "Split PDFs.zip"
            with ZipFile(work / archive_name, "w", ZIP_DEFLATED) as archive:
                for result in results:
                    archive.write(work / result["name"], result["name"])
            shutil.copytree(work, output_root / job)
            os.utime(output_root / job, None)
        return jsonify(
            cleanup_url=url_for("delete_job", job=job),
            files=[download_info(job, **result) for result in results],
            archive=download_info(job, archive_name),
        )

    @app.post("/api/merge")
    def merge():
        cleanup_outputs()
        uploads = request.files.getlist("files")
        if len(uploads) < 2:
            raise InputError("Upload at least two PDFs to merge.")
        readers = [read_pdf(upload) for upload in uploads]
        job = uuid4().hex
        name = f"Merged PDFs {datetime.now():%Y%m%d-%H%M%S}.pdf"
        with tempfile.TemporaryDirectory(prefix="merge-") as working:
            work = Path(working)
            pages = merge_pdfs(readers, work / name)
            shutil.copytree(work, output_root / job)
            os.utime(output_root / job, None)
        return jsonify(
            cleanup_url=url_for("delete_job", job=job),
            file=download_info(job, name, pages=pages),
        )

    @app.post("/api/images-to-pdf")
    def images_to_pdf():
        cleanup_outputs()
        uploads = request.files.getlist("files")
        if not uploads:
            raise InputError("Upload at least one image to convert.")
        job = uuid4().hex
        name = f"Images to PDF {datetime.now():%Y%m%d-%H%M%S}.pdf"
        with tempfile.TemporaryDirectory(prefix="images-to-pdf-") as working:
            work = Path(working)
            pages = convert_images_to_pdf(uploads, work / name)
            shutil.copytree(work, output_root / job)
            os.utime(output_root / job, None)
        return jsonify(
            cleanup_url=url_for("delete_job", job=job),
            file=download_info(job, name, pages=pages),
        )

    @app.post("/api/document-to-pdf")
    def document_to_pdf_route():
        cleanup_outputs()
        uploads = request.files.getlist("file")
        if len(uploads) != 1:
            raise InputError("Upload exactly one document to convert.")
        stem = re.sub(
            r"[^A-Za-z0-9_.-]+",
            "_",
            Path(uploads[0].filename or "document").stem,
        ).strip("._")[:120] or "document"
        name = f"Converted {stem}.pdf"
        job = uuid4().hex
        with tempfile.TemporaryDirectory(prefix="document-to-pdf-") as working:
            work = Path(working)
            document_to_pdf(uploads[0], work / name)
            shutil.copytree(work, output_root / job)
            os.utime(output_root / job, None)
        return jsonify(
            cleanup_url=url_for("delete_job", job=job),
            file=download_info(job, name),
        )

    @app.delete("/api/jobs/<job>")
    def delete_job(job):
        if not re.fullmatch(r"[0-9a-f]{32}", job):
            return jsonify(error="Job not found."), 404
        try:
            shutil.rmtree(output_root / job)
        except FileNotFoundError:
            # Reset also succeeds if expiry cleanup already removed the job.
            pass
        except OSError:
            app.logger.exception("Could not remove output job %s", job)
            return jsonify(
                error="Could not clean up the previous job. Finish any active downloads and try Reset again."
            ), 409
        return "", 204

    @app.post("/api/compress")
    def compress():
        cleanup_outputs()
        uploads = request.files.getlist("files")
        if not uploads:
            raise InputError("Upload at least one PDF to compress.")
        job = uuid4().hex
        results = []
        with tempfile.TemporaryDirectory(prefix="compress-") as working:
            work = Path(working)
            for upload in uploads:
                results.append(compress_pdf(upload, work))
            archive_name = "Compressed PDFs.zip"
            with ZipFile(work / archive_name, "w", ZIP_DEFLATED) as archive:
                for result in results:
                    archive.write(work / result["name"], result["name"])
            shutil.copytree(work, output_root / job)
            os.utime(output_root / job, None)
        return jsonify(
            cleanup_url=url_for("delete_job", job=job),
            files=[download_info(job, **result) for result in results],
            archive=download_info(job, archive_name),
        )

    @app.post("/api/encrypt")
    def encrypt():
        cleanup_outputs()
        uploads = request.files.getlist("files")
        if not uploads:
            raise InputError("Upload at least one PDF to encrypt.")
        document_password = request.form.get("password", "")
        master_password = read_user_profile().get("master_password", "")
        if not master_password:
            raise InputError("Set a Master Password in the gear/User Profile before encrypting PDFs.")

        job = uuid4().hex
        results = []
        with tempfile.TemporaryDirectory(prefix="encrypt-") as working:
            work = Path(working)
            for upload in uploads:
                results.append(encrypt_pdf(upload, work, document_password, master_password))
            archive_name = "Encrypted PDFs.zip"
            with ZipFile(work / archive_name, "w", ZIP_DEFLATED) as archive:
                for result in results:
                    archive.write(work / result["name"], result["name"])
            shutil.copytree(work, output_root / job)
            os.utime(output_root / job, None)
        return jsonify(
            cleanup_url=url_for("delete_job", job=job),
            files=[download_info(job, **result) for result in results],
            archive=download_info(job, archive_name),
        )

    @app.post("/api/sign")
    def sign():
        cleanup_outputs()
        uploads = request.files.getlist("files")
        if not uploads:
            raise InputError("Upload at least one PDF to sign.")

        cert_password = request.form.get("certificate_password", "")
        p12 = request.files.get("p12_certificate")
        cert_file = request.files.get("certificate")
        key_file = request.files.get("private_key")

        try:
            from cryptography.hazmat.primitives.serialization import pkcs12, load_pem_private_key
            from cryptography.x509 import load_pem_x509_certificate
        except ImportError as error:
            raise OfficeUnavailable("Digital signing dependencies are not available in this installation.") from error

        key = cert = None
        other_certs = []
        if p12 and p12.filename:
            p12.stream.seek(0)
            try:
                key, cert, other_certs = pkcs12.load_key_and_certificates(
                    p12.read(), cert_password.encode("utf-8") if cert_password else None
                )
            except (ValueError, TypeError) as error:
                raise InputError("The PFX/PKCS#12 certificate or password is invalid.") from error
            if key is None or cert is None:
                raise InputError("The PKCS#12/PFX file does not contain a private key and certificate.")
        else:
            if not cert_file or not cert_file.filename or not key_file or not key_file.filename:
                raise InputError("Upload a PKCS#12/PFX file or both a PEM certificate and PEM private key.")
            cert_file.stream.seek(0)
            key_file.stream.seek(0)
            try:
                cert = load_pem_x509_certificate(cert_file.read())
                key = load_pem_private_key(
                    key_file.read(),
                    password=cert_password.encode("utf-8") if cert_password else None,
                )
            except (ValueError, TypeError) as error:
                raise InputError("The PEM certificate, private key, or certificate password is invalid.") from error

        job = uuid4().hex
        results = []
        with tempfile.TemporaryDirectory(prefix="sign-") as working:
            work = Path(working)
            for upload in uploads:
                results.append(sign_pdf(
                    upload,
                    work,
                    key,
                    cert,
                    other_certs or [],
                    request.form.get("reason", ""),
                    request.form.get("location", ""),
                    request.form.get("contact", ""),
                    request.form.get("pdf_password", "") or read_user_profile().get("master_password", ""),
                ))
            archive_name = "Signed PDFs.zip"
            with ZipFile(work / archive_name, "w", ZIP_DEFLATED) as archive:
                for result in results:
                    archive.write(work / result["name"], result["name"])
            shutil.copytree(work, output_root / job)
            os.utime(output_root / job, None)
        history = read_signing_history()
        signing_values = {
            "reason": request.form.get("reason", ""),
            "location": request.form.get("location", ""),
            "contact": request.form.get("contact", ""),
        }
        for field, value in signing_values.items():
            remember_signing_value(history, field, value)
        try:
            signing_history_path.write_text(json.dumps(history, ensure_ascii=False, indent=2), encoding="utf-8")
        except OSError:
            app.logger.exception("Could not save signing history")
        return jsonify(
            cleanup_url=url_for("delete_job", job=job),
            files=[download_info(job, **result) for result in results],
            archive=download_info(job, archive_name),
        )

    @app.get("/downloads/<job>/<filename>")
    def download(job, filename):
        if not re.fullmatch(r"[0-9a-f]{32}", job):
            return jsonify(error="Download not found."), 404
        directory = output_root / job
        try:
            expired = time.time() - directory.stat().st_mtime >= app.config["OUTPUT_TTL_SECONDS"]
        except FileNotFoundError:
            return jsonify(error="Download not found or expired. Process your PDFs again."), 404
        if expired:
            return jsonify(error="Download expired. Process your PDFs again."), 410
        return send_from_directory(directory, filename, as_attachment=True, max_age=0)

    @app.errorhandler(InputError)
    def invalid_input(error):
        return jsonify(error=str(error)), 400

    @app.errorhandler(OfficeUnavailable)
    def office_unavailable(error):
        return jsonify(error=str(error)), 503

    @app.errorhandler(PdfReadError)
    def invalid_pdf(error):
        app.logger.warning("PDF could not be processed: %s", error)
        return jsonify(error="A PDF is empty, damaged, or unreadable. Upload a valid PDF."), 400

    @app.errorhandler(HTTPException)
    def http_error(error):
        if error.code == 413:
            message = "Upload too large. The total request limit is " + str(
                app.config["MAX_CONTENT_LENGTH"] // (1024 * 1024)
            ) + " MB."
        else:
            message = error.description
        return jsonify(error=message), error.code

    @app.errorhandler(500)
    def server_error(error):
        return jsonify(error="Processing failed unexpectedly. Please check the server logs."), 500

    @app.before_request
    def start_request_timer():
        g.request_started = time.monotonic()

    @app.after_request
    def response_headers(response):
        if request.endpoint != "static":
            elapsed = (time.monotonic() - g.get("request_started", time.monotonic())) * 1000
            level = logging.WARNING if response.status_code >= 400 else logging.INFO
            app.logger.log(level, "Request method=%s endpoint=%s status=%s duration_ms=%.0f",
                           request.method, request.endpoint or "unmatched", response.status_code, elapsed)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self'; "
            "object-src 'none'; base-uri 'self'; frame-ancestors 'none'; form-action 'self'"
        )
        return response

    return app


if __name__ == "__main__":
    create_app().run(host="127.0.0.1", port=5000)
