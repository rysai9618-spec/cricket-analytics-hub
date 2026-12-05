"""Non-destructive connection and schema diagnosis; never prints connection values.

Run: backend/.venv/Scripts/python.exe -B -m backend.diagnose
Exit 0: schema and read privileges checked; reconciliation still unverified.
Exit 1: source unavailable/incompatible. No service is started or reconfigured.
"""
import json
import socket
import re
from .app.settings import load_settings, ConfigurationError
from .app.database import Database
from .app.services.readiness import check_readiness
from .app.errors import APIError


def main():
    report = {"credentials_displayed": False, "reconciliation": "unverified"}
    try:
        settings = load_settings()
    except (ConfigurationError, OSError):
        report.update(configuration="invalid", status="unavailable")
        print(json.dumps(report))
        return 1
    report["configuration"] = "loaded"
    try:
        with socket.create_connection((settings.host, settings.port), timeout=settings.connect_timeout):
            report["tcp"] = "reachable"
    except OSError as error:
        report["tcp"] = "unreachable"
        report["socket_error_code"] = error.winerror if hasattr(error, "winerror") else error.errno
        # Continue to collect a driver classification; no raw exception text.
    database = Database(settings)
    try:
        with database.read() as session:
            version = check_readiness(session, settings.database)
        numeric = re.match(r"\d+\.\d+\.\d+", version)
        report.update(status="ready", mysql_version=numeric.group(0) if numeric else "unrecognized",
                      schema="required_columns_and_engines_present", select_privileges="checked")
        code = 0
    except APIError as error:
        report.update(status="unavailable", reason=error.code)
        code = 1
    except Exception as error:
        original = getattr(error, "orig", error)
        args = getattr(original, "args", ())
        number = args[0] if args and isinstance(args[0], int) else None
        report.update(status="unavailable", mysql_error_code=number,
                      reason={2003: "connection_failed", 1045: "authentication_denied",
                              1049: "database_not_found", 1142: "select_privilege_denied"}.get(number, "connection_or_driver_failure"))
        code = 1
    finally:
        database.close()
    print(json.dumps(report, sort_keys=True))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
