"""BookLens Flask application and API routes."""

import base64
import logging
import os
import re
from getpass import getpass
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, jsonify, request, send_file, session
from werkzeug.security import check_password_hash, generate_password_hash

from backend.auth import admin_required, login_required, student_or_admin_required
from backend.config import Config
from backend.services.image_processing import crop_book_cover
from backend.services.ocr import extract_metadata
from backend.services.subject_classifier import predict_subject
from backend.services.storage import delete_cover, signed_cover_url, upload_cover
from backend.supabase_client import get_supabase

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")

BRANCHES = [
    "Computer Science and Engineering",
    "Artificial Intelligence and Machine Learning",
    "Information Science and Engineering",
    "Electronics and Communication Engineering",
    "Electrical and Electronics Engineering",
    "Mechanical Engineering",
    "Civil Engineering",
    "Other",
]
ALLOWED_IMAGES = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}
USERNAME_RE = re.compile(r"^[A-Za-z0-9_.-]{3,40}$")


def create_app(test_config=None):
    app = Flask(__name__, static_folder=str(ROOT / "frontend" / "dist" / "assets"), static_url_path="/assets")
    app.config.from_object(Config)
    if test_config:
        app.config.update(test_config)
    if not app.config.get("SECRET_KEY"):
        raise RuntimeError("Set FLASK_SECRET_KEY in the root .env file before starting BookLens")
    logging.basicConfig(level=logging.INFO)

    @app.after_request
    def add_cors_headers(response):
        origin = request.headers.get("Origin")
        allowed_origin = app.config.get("FRONTEND_ORIGIN", "")
        if origin and allowed_origin and origin == allowed_origin:
            response.headers["Access-Control-Allow-Origin"] = origin
            response.headers["Access-Control-Allow-Credentials"] = "true"
            response.headers["Access-Control-Allow-Headers"] = "Content-Type"
            response.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, PATCH, DELETE, OPTIONS"
            response.headers.add("Vary", "Origin")
        return response

    @app.get("/")
    def frontend_index():
        index = ROOT / "frontend" / "dist" / "index.html"
        if index.is_file():
            return send_file(index)
        return jsonify(error="Frontend is not built yet. Run npm run build in frontend."), 503

    @app.get("/<path:frontend_path>")
    def frontend_route(frontend_path):
        if frontend_path.startswith("api/"):
            return jsonify(error="API route not found"), 404
        dist = (ROOT / "frontend" / "dist").resolve()
        target = (dist / frontend_path).resolve()
        if target.is_relative_to(dist) and target.is_file():
            return send_file(target)
        index = dist / "index.html"
        if index.is_file():
            return send_file(index)
        return jsonify(error="Frontend is not built yet. Run npm run build in frontend."), 503

    @app.get("/api/health")
    def health():
        return jsonify(status="ok")

    @app.post("/api/auth/login")
    def login():
        payload = request.get_json(silent=True) or {}
        username = str(payload.get("username", "")).strip()
        password = payload.get("password", "")
        if not username or not isinstance(password, str) or not password:
            return jsonify(error="Username and password are required"), 400
        try:
            result = get_supabase().table("users").select("id,username,password_hash,role").eq("username", username).limit(1).execute()
            user = result.data[0] if result.data else None
        except Exception:
            app.logger.exception("Could not look up account during login")
            return jsonify(error="Authentication service is unavailable"), 503
        if not user or not check_password_hash(user["password_hash"], password):
            return jsonify(error="Invalid username or password"), 401
        session.clear()
        session.permanent = True
        session["user_id"] = user["id"]
        session["username"] = user["username"]
        session["role"] = user["role"]
        return jsonify(user={"id": user["id"], "username": user["username"], "role": user["role"]})

    @app.post("/api/auth/logout")
    def logout():
        session.clear()
        return jsonify(message="Logged out")

    @app.get("/api/auth/me")
    @login_required
    def current_user():
        return jsonify(user={key: session[key] for key in ("user_id", "username", "role")})

    @app.get("/api/branches")
    @student_or_admin_required
    def branches():
        return jsonify(branches=BRANCHES)

    @app.get("/api/books")
    @student_or_admin_required
    def student_books():
        query = get_supabase().table("books").select("*").order("created_at", desc=True)
        branch, subject, search = request.args.get("branch"), request.args.get("subject"), request.args.get("search", "").strip()
        if branch:
            query = query.eq("branch", branch)
        if subject:
            query = query.eq("subject", subject)
        if search:
            safe = re.sub(r"[^A-Za-z0-9 _-]", "", search).strip()
            if safe:
                query = query.or_(f"title.ilike.%{safe}%,author.ilike.%{safe}%,subject.ilike.%{safe}%")
        data = query.execute().data or []
        return jsonify(books=[serialize_book(book) for book in data])

    @app.get("/api/books/<book_id>")
    @student_or_admin_required
    def student_book(book_id):
        book = find_book(book_id)
        if not book:
            return jsonify(error="Book not found"), 404
        return jsonify(book=serialize_book(book))

    @app.get("/api/admin/dashboard")
    @admin_required
    def dashboard():
        data = get_supabase().table("books").select("*").order("created_at", desc=True).execute().data or []
        return jsonify(
            total=len(data),
            available=sum(bool(book["availability"]) for book in data),
            unavailable=sum(not bool(book["availability"]) for book in data),
            recently_added=[serialize_book(book) for book in data[:5]],
        )

    @app.get("/api/admin/books")
    @admin_required
    def list_admin_books():
        data = get_supabase().table("books").select("*").order("created_at", desc=True).execute().data or []
        return jsonify(books=[serialize_book(book) for book in data])

    @app.post("/api/admin/books/scan")
    @admin_required
    def scan_cover():
        image = request.files.get("image")
        if not image:
            return jsonify(error="Choose a cover image first"), 400
        if image.mimetype not in ALLOWED_IMAGES:
            return jsonify(error="Use a JPEG, PNG, or WebP image"), 415
        raw = image.read()
        if not raw:
            return jsonify(error="The selected image is empty"), 400
        try:
            cropped = crop_book_cover(raw)
        except ValueError as exc:
            return jsonify(error=str(exc)), 400
        try:
            ocr = extract_metadata(cropped)
        except Exception as exc:
            app.logger.exception("OCR failed while scanning a cover")
            ocr = {"title": "", "author": "", "text": []}
            warning = "The cover was processed, but OCR is unavailable. Enter the details manually and check the EasyOCR installation."
        else:
            warning = ""
        prediction = predict_subject(ocr.get("title", ""), ocr.get("author", ""))
        return jsonify(image=base64.b64encode(cropped).decode("ascii"), mime_type="image/jpeg",
                       metadata=ocr, prediction=prediction, warning=warning)

    @app.post("/api/admin/books")
    @admin_required
    def create_book():
        values, error = validate_book_fields(request.form if request.files else (request.get_json(silent=True) or {}))
        if error:
            return jsonify(error=error), 400
        image_file = request.files.get("cover") if request.files else None
        if not image_file:
            return jsonify(error="A cover image is required"), 400
        raw = image_file.read()
        content_type = image_file.mimetype or ""
        if content_type not in ALLOWED_IMAGES:
            return jsonify(error="Cover must be JPEG, PNG, or WebP"), 415
        try:
            processed = crop_book_cover(raw)
        except ValueError as exc:
            return jsonify(error=str(exc)), 400
        try:
            path = upload_cover(processed, "image/jpeg", "jpg")
            values["cover_image"] = path
            saved = get_supabase().table("books").insert(values).execute().data[0]
            return jsonify(book=serialize_book(saved)), 201
        except Exception:
            app.logger.exception("Could not save book")
            try:
                if "path" in locals():
                    delete_cover(path)
            except Exception:
                app.logger.exception("Could not clean up an unlinked cover upload")
            return jsonify(error="Could not save the book. Check the Supabase database and Storage configuration."), 502

    @app.put("/api/admin/books/<book_id>")
    @admin_required
    def update_book(book_id):
        existing = find_book(book_id)
        if not existing:
            return jsonify(error="Book not found"), 404
        source = request.form if request.files else (request.get_json(silent=True) or {})
        values, error = validate_book_fields(source)
        if error:
            return jsonify(error=error), 400
        new_path = None
        image_file = request.files.get("cover") if request.files else None
        try:
            if image_file:
                content_type = image_file.mimetype or ""
                if content_type not in ALLOWED_IMAGES:
                    return jsonify(error="Cover must be JPEG, PNG, or WebP"), 415
                try:
                    processed = crop_book_cover(image_file.read())
                except ValueError as exc:
                    return jsonify(error=str(exc)), 400
                new_path = upload_cover(processed, "image/jpeg", "jpg")
                values["cover_image"] = new_path
            saved = get_supabase().table("books").update(values).eq("id", book_id).execute().data
            if not saved:
                if new_path:
                    delete_cover(new_path)
                return jsonify(error="Book was not updated"), 404
            if new_path:
                try:
                    delete_cover(existing.get("cover_image"))
                except Exception:
                    app.logger.exception("Updated book but could not remove its previous cover")
            return jsonify(book=serialize_book(saved[0]))
        except Exception:
            app.logger.exception("Could not update book")
            if new_path:
                try:
                    delete_cover(new_path)
                except Exception:
                    app.logger.exception("Could not clean up a failed replacement cover")
            return jsonify(error="Could not update the book"), 502

    @app.patch("/api/admin/books/<book_id>/availability")
    @admin_required
    def set_availability(book_id):
        book = find_book(book_id)
        if not book:
            return jsonify(error="Book not found"), 404
        value = (request.get_json(silent=True) or {}).get("availability")
        if not isinstance(value, bool):
            return jsonify(error="Availability must be true or false"), 400
        saved = get_supabase().table("books").update({"availability": value}).eq("id", book_id).execute().data
        return jsonify(book=serialize_book(saved[0]))

    @app.delete("/api/admin/books/<book_id>")
    @admin_required
    def remove_book(book_id):
        book = find_book(book_id)
        if not book:
            return jsonify(error="Book not found"), 404
        get_supabase().table("books").delete().eq("id", book_id).execute()
        try:
            delete_cover(book.get("cover_image"))
        except Exception:
            app.logger.exception("Deleted book row but cover cleanup failed")
            return jsonify(message="Book deleted; its cover could not be removed from Storage"), 200
        return jsonify(message="Book deleted")

    @app.cli.command("create-user")
    def create_user_command():
        """Create an admin or student account without accepting passwords in shell history."""
        import click

        username = click.prompt("Username").strip()
        role = click.prompt("Role", type=click.Choice(["admin", "student"], case_sensitive=False)).lower()
        if not USERNAME_RE.fullmatch(username):
            raise click.ClickException("Username must be 3–40 characters (letters, numbers, dot, underscore, hyphen).")
        password = getpass("Password (minimum 10 characters): ")
        confirmation = getpass("Confirm password: ")
        if len(password) < 10 or password != confirmation:
            raise click.ClickException("Passwords must match and contain at least 10 characters.")
        try:
            get_supabase().table("users").insert({"username": username, "password_hash": generate_password_hash(password), "role": role}).execute()
        except Exception as exc:
            raise click.ClickException("Could not create the user; check the username and Supabase connection.") from exc
        click.echo(f"Created {role} account for {username}.")

    @app.errorhandler(413)
    def too_large(_error):
        return jsonify(error="File is too large; the maximum upload size is 10 MB"), 413

    @app.errorhandler(404)
    def not_found(_error):
        if request.path.startswith("/api/"):
            return jsonify(error="API route not found"), 404
        return "Not found", 404

    @app.errorhandler(Exception)
    def unexpected_error(error):
        app.logger.exception("Unhandled request error", exc_info=error)
        return jsonify(error="An unexpected server error occurred"), 500

    return app


def find_book(book_id):
    rows = get_supabase().table("books").select("*").eq("id", book_id).limit(1).execute().data
    return rows[0] if rows else None


def serialize_book(book):
    output = dict(book)
    output["cover_url"] = signed_cover_url(book.get("cover_image"))
    return output


def validate_book_fields(source):
    title = str(source.get("title", "")).strip()
    branch = str(source.get("branch", "")).strip()
    subject = str(source.get("subject", "")).strip()
    author = str(source.get("author", "")).strip()
    if not title or not branch or not subject:
        return None, "Title, branch, and subject are required"
    if len(title) > 300 or len(author) > 200 or len(subject) > 160:
        return None, "One or more fields exceed the allowed length"
    if branch not in BRANCHES:
        return None, "Choose one of the supported engineering branches"
    if not subject:
        return None, "Subject is required"
    availability = source.get("availability", "true")
    if isinstance(availability, str):
        if availability.lower() not in {"true", "false"}:
            return None, "Availability must be true or false"
        availability = availability.lower() == "true"
    if not isinstance(availability, bool):
        return None, "Availability must be true or false"
    return {"title": title, "author": author or None, "branch": branch, "subject": subject, "availability": availability}, None


app = create_app()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", 5000)), debug=os.environ.get("FLASK_DEBUG", "false").lower() == "true")
