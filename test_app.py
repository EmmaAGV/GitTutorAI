"""Pruebas sin red ni modelos. Solo se usan bases temporales."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import web_app as web
from tutor import consultar_github


class Pruebas(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.enterContext(patch.object(web, "data_dir", Path(tmp.name)))
        self.a, self.b = web.app.test_client(), web.app.test_client()

    def post(self, client, path, **data):
        token = client.get("/api/me").json["csrf"]
        return client.post("/api/" + path, json=data, headers={"X-CSRF-Token": token})

    def test_privacidad(self):
        self.assertEqual(self.a.get("/api/threads").status_code, 401)
        self.assertEqual(self.a.post("/api/register", json={}).status_code, 403)
        for client, name in [(self.a, "ana"), (self.b, "leo")]:
            self.assertEqual(self.post(client, "register", username=name, password="solo-pruebas-123").status_code, 201)
        thread = self.post(self.a, "threads").json["id"]
        self.assertEqual(self.b.get("/api/threads").json, [])
        self.assertEqual(self.b.get("/api/threads/" + thread).status_code, 404)
        self.assertEqual(self.post(self.b, "threads/" + thread + "/messages", question="hola").status_code, 404)
        self.post(self.a, "logout")
        self.assertEqual(self.post(self.a, "login", username="ana", password="incorrecta").status_code, 401)
        self.assertEqual(self.post(self.a, "login", username="ana", password="solo-pruebas-123").status_code, 200)
        self.assertEqual(self.a.get("/api/threads").json[0]["id"], thread)

    def test_herramienta(self):
        for value in ["https://example.org", "a/..", "a/b/c"]:
            self.assertIn("error", consultar_github.invoke({"repositorio": value}))
