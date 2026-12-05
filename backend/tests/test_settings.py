import os
import unittest
from pathlib import Path
from unittest.mock import patch

from backend.app.settings import ConfigurationError, PROJECT_ROOT, load_settings


class SettingsTests(unittest.TestCase):
    def values(self):
        # Constructed credential sentinel only; never actual local credentials.
        return {"DB_HOST": "db.invalid", "DB_PORT": "3307", "DB_USER": "fixture_user",
                "DB_NAME": "fixture_schema", "DB_PASSWORD": "fixture:@/#%$password"}

    def test_root_relative_env_and_reserved_password_are_preserved(self):
        with patch("backend.app.settings.dotenv_values", return_value=self.values()) as read:
            settings = load_settings(environment={})
        read.assert_called_once_with(PROJECT_ROOT / ".env", interpolate=False)
        self.assertEqual(settings.url.password, self.values()["DB_PASSWORD"])
        self.assertEqual(settings.port, 3307)
        self.assertNotIn("fixture", repr(settings))
        self.assertNotIn(self.values()["DB_PASSWORD"], repr(settings.password))

    def test_process_override_does_not_mutate_environment(self):
        before = dict(os.environ)
        with patch("backend.app.settings.dotenv_values", return_value=self.values()):
            settings = load_settings(environment={"DB_PORT": "3308"})
        self.assertEqual(settings.port, 3308)
        self.assertEqual(dict(os.environ), before)

    def test_invalid_settings_errors_are_sanitized(self):
        values = self.values() | {"DB_PORT": "credential-shaped-invalid-input"}
        with patch("backend.app.settings.dotenv_values", return_value=values):
            with self.assertRaises(ConfigurationError) as caught:
                load_settings(environment={})
        self.assertNotIn("credential-shaped", str(caught.exception))

    def test_missing_user_does_not_default_to_root(self):
        values = self.values() | {"DB_USER": ""}
        with patch("backend.app.settings.dotenv_values", return_value=values):
            with self.assertRaises(ConfigurationError):
                load_settings(environment={})

if __name__ == "__main__":
    unittest.main()
