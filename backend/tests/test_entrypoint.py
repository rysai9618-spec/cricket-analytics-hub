"""Regression for the documented Uvicorn factory entry point; no database I/O."""
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from uvicorn import Config


class EntrypointTests(unittest.TestCase):
    def test_uvicorn_loads_documented_factory_and_serves_liveness_lazily(self):
        # Exercise Uvicorn's import/factory loader, rather than calling the
        # application factory directly as the API unit tests already do.
        with patch("backend.app.database.load_settings") as settings, \
             patch("backend.app.database.create_engine") as engine:
            settings.side_effect = AssertionError("Startup must not load credentials")
            engine.side_effect = AssertionError("Startup must not connect to MySQL")
            config = Config("backend.app.main:create_app", factory=True,
                            log_config=None, access_log=False)
            config.load()
            self.assertTrue(config.loaded)
            with TestClient(config.loaded_app) as client:
                response = client.get("/api/v1/health/live")
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json(), {"status": "ok", "api_version": "v1"})
            settings.assert_not_called()
            engine.assert_not_called()
