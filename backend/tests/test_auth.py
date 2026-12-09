"""Focused API checks for login and role authorization."""

import os
import io
import unittest
from datetime import datetime, timezone
from unittest.mock import patch

import cv2
import numpy as np
os.environ.setdefault("FLASK_SECRET_KEY", "booklens-test-secret")

from werkzeug.security import generate_password_hash

from backend.app import create_app


class FakeQuery:
    def __init__(self, tables, table_name):
        self.tables = tables
        self.table_name = table_name
        self.filters = {}
        self.operation = "select"
        self.values = None

    def select(self, *_args):
        return self

    def eq(self, key, value):
        self.filters[key] = value
        return self

    def limit(self, *_args):
        return self

    def order(self, *_args, **_kwargs):
        return self

    def insert(self, values):
        self.operation, self.values = "insert", dict(values)
        return self

    def update(self, values):
        self.operation, self.values = "update", dict(values)
        return self

    def delete(self):
        self.operation = "delete"
        return self

    def execute(self):
        rows = self.tables.get(self.table_name, [])
        matches = [row for row in rows if all(row.get(k) == v for k, v in self.filters.items())]
        if self.operation == "insert":
            import uuid
            row = {"id": str(uuid.uuid4()), "created_at": datetime.now(timezone.utc).isoformat(), **self.values}
            rows.append(row)
            data = [row]
        elif self.operation == "update":
            for row in matches:
                row.update(self.values)
            data = matches
        elif self.operation == "delete":
            self.tables[self.table_name] = [row for row in rows if row not in matches]
            data = matches
        else:
            data = matches
        return type("Response", (), {"data": data})()


class FakeStorageBucket:
    def __init__(self, objects):
        self.objects = objects

    def upload(self, path, content, **_kwargs):
        self.objects[path] = content

    def remove(self, paths):
        for path in paths:
            self.objects.pop(path, None)

    def create_signed_url(self, path, _expires):
        return {"signedURL": f"https://storage.test/{path}?token=test"}


class FakeStorage:
    def __init__(self):
        self.objects = {}

    def from_(self, _bucket):
        return FakeStorageBucket(self.objects)


class FakeSupabase:
    def __init__(self):
        self.tables = {
            "users": [
                {"id": "admin-id", "username": "admin", "role": "admin", "password_hash": generate_password_hash("correct horse battery staple")},
                {"id": "student-id", "username": "student", "role": "student", "password_hash": generate_password_hash("correct horse battery staple")},
            ],
            "books": [],
        }
        self.storage = FakeStorage()

    def table(self, name):
        return FakeQuery(self.tables, name)


class AuthApiTests(unittest.TestCase):
    def setUp(self):
        self.client = create_app({"TESTING": True, "SECRET_KEY": "test-secret-key"}).test_client()
        self.supabase = FakeSupabase()
        self.get_supabase = patch("backend.app.get_supabase", return_value=self.supabase)
        self.get_supabase.start()
        self.addCleanup(self.get_supabase.stop)
        self.get_storage_supabase = patch("backend.services.storage.get_supabase", return_value=self.supabase)
        self.get_storage_supabase.start()
        self.addCleanup(self.get_storage_supabase.stop)

    def login(self, username):
        return self.client.post("/api/auth/login", json={"username": username, "password": "correct horse battery staple"})

    def test_health_and_built_frontend_are_served(self):
        self.assertEqual(self.client.get("/api/health").json["status"], "ok")
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"BookLens", response.data)
        response.close()

    def test_admin_login_returns_identity_without_hash(self):
        response = self.login("admin")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["user"]["role"], "admin")
        self.assertNotIn("password_hash", response.json["user"])

    def test_bad_password_is_rejected(self):
        response = self.client.post("/api/auth/login", json={"username": "admin", "password": "incorrect"})
        self.assertEqual(response.status_code, 401)

    def test_admin_route_requires_login(self):
        response = self.client.get("/api/admin/dashboard")
        self.assertEqual(response.status_code, 401)

    def test_student_cannot_access_admin_dashboard_but_can_browse(self):
        self.login("student")
        self.assertEqual(self.client.get("/api/admin/dashboard").status_code, 403)
        self.assertEqual(self.client.get("/api/books").status_code, 200)

    def test_admin_can_access_dashboard(self):
        self.login("admin")
        response = self.client.get("/api/admin/dashboard")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["total"], 0)

    def test_admin_adds_book_visible_to_student_and_can_update_availability(self):
        self.login("admin")
        cover = np.full((420, 300, 3), 235, dtype=np.uint8)
        cv2.rectangle(cover, (45, 30), (255, 390), (55, 95, 70), -1)
        encoded, image = cv2.imencode(".jpg", cover)
        self.assertTrue(encoded)
        response = self.client.post(
            "/api/admin/books",
            data={
                "title": "A Test Book",
                "author": "A. Author",
                "branch": "Computer Science and Engineering",
                "subject": "Algorithms",
                "availability": "true",
                "cover": (io.BytesIO(image.tobytes()), "cover.jpg", "image/jpeg"),
            },
            content_type="multipart/form-data",
        )
        self.assertEqual(response.status_code, 201, response.json)
        book_id = response.json["book"]["id"]
        self.assertTrue(response.json["book"]["cover_url"].startswith("https://storage.test/"))

        self.client.post("/api/auth/logout")
        self.login("student")
        student_books = self.client.get("/api/books").json["books"]
        self.assertEqual(len(student_books), 1)
        self.assertEqual(student_books[0]["title"], "A Test Book")
        self.assertTrue(student_books[0]["availability"])

        self.client.post("/api/auth/logout")
        self.login("admin")
        updated = self.client.patch(f"/api/admin/books/{book_id}/availability", json={"availability": False})
        self.assertEqual(updated.status_code, 200)
        self.client.post("/api/auth/logout")
        self.login("student")
        refreshed = self.client.get("/api/books").json["books"]
        self.assertFalse(refreshed[0]["availability"])

        self.client.post("/api/auth/logout")
        self.login("admin")
        edited = self.client.put(
            f"/api/admin/books/{book_id}",
            json={
                "title": "Updated Test Book",
                "author": "A. Author",
                "branch": "Computer Science and Engineering",
                "subject": "Data Structures",
                "availability": False,
            },
        )
        self.assertEqual(edited.status_code, 200)
        deleted = self.client.delete(f"/api/admin/books/{book_id}")
        self.assertEqual(deleted.status_code, 200)
        self.assertEqual(self.supabase.tables["books"], [])
        self.assertEqual(self.supabase.storage.objects, {})
        self.client.post("/api/auth/logout")
        self.login("student")
        self.assertEqual(self.client.get("/api/books").json["books"], [])


if __name__ == "__main__":
    unittest.main()
