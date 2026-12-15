"""Read-only Vanguard service/driver status snapshots for troubleshooting."""
import os
import subprocess

from debug_log import event, exception


def _query_service(name):
    if os.name != "nt":
        return {"status": "unsupported", "detail": "Windows only"}

    try:
        result = subprocess.run(
            ["sc.exe", "query", name],
            capture_output=True,
            text=True,
            timeout=4,
            check=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)
        )
        lines = [line.strip() for line in (result.stdout or "").splitlines()
                 if "STATE" in line or "WIN32_EXIT_CODE" in line
                 or "SERVICE_EXIT_CODE" in line or "FAILED" in line]
        detail = " | ".join(lines) if lines else (result.stderr or result.stdout or "").strip()
        return {
            "return_code": result.returncode,
            "detail": detail[:500] or "No service status text"
        }
    except subprocess.TimeoutExpired:
        return {"status": "timeout"}
    except Exception as error:
        exception("vanguard", "service_query_failed")
        return {"status": "error", "detail": str(error)[:250]}


def snapshot(reason):
    """Log vgc service and vgk driver state. This function never changes them."""
    data = {
        "reason": reason,
        "vgc_service": _query_service("vgc"),
        "vgk_driver": _query_service("vgk")
    }
    event("vanguard", "read_only_status_snapshot", **data)
    return data
