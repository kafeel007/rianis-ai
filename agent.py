import json
import os
import subprocess
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

try:
    import psutil
except ImportError:
    psutil = None

HOST = "127.0.0.1"
PORT = 8765
ALLOWED_ORIGINS = {
    "http://127.0.0.1:5500",
    "http://localhost:5500",
    "https://kafeel007.github.io",
}

APP_PATHS = {
    "chrome": r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    "vscode": r"C:\Users\moham\AppData\Local\Programs\Microsoft VS Code\Code.exe",
    "terminal": r"C:\Windows\System32\WindowsTerminal.exe",
    "spotify": r"C:\Users\moham\AppData\Roaming\Spotify\Spotify.exe",
    "notes": r"C:\Windows\System32\notepad.exe",
}


def powershell(script):
    return subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
        capture_output=True,
        text=True,
        timeout=20,
    )


def laptop_status():
    cpu = psutil.cpu_percent(interval=0.25) if psutil else 0
    memory = psutil.virtual_memory().percent if psutil else 0
    battery = psutil.sensors_battery() if psutil else None
    disk = psutil.disk_usage(os.environ.get("SystemDrive", "C:") + "\\") if psutil else None

    return {
        "connected": True,
        "computer": os.environ.get("COMPUTERNAME", "Windows Laptop"),
        "platform": "Windows",
        "cpu": round(cpu, 1),
        "memory": round(memory, 1),
        "battery": round(battery.percent, 1) if battery else None,
        "charging": battery.power_plugged if battery else None,
        "storage": round(disk.percent, 1) if disk else None,
        "agent": "RIANIS Local Agent 1.0",
    }


def run_action(action, params=None):
    params = params or {}

    if action == "lock":
        subprocess.Popen(["rundll32.exe", "user32.dll,LockWorkStation"])
        return "Laptop locked"

    if action == "sleep":
        subprocess.Popen(["rundll32.exe", "powrprof.dll,SetSuspendState", "0", "1", "0"])
        return "Laptop set to sleep"

    if action == "shutdown":
        if params.get("confirmed") is not True:
            raise PermissionError("Shutdown confirmation required")
        subprocess.Popen(["shutdown.exe", "/s", "/t", "3"])
        return "Shutdown initiated"

    if action == "restart":
        if params.get("confirmed") is not True:
            raise PermissionError("Restart confirmation required")
        subprocess.Popen(["shutdown.exe", "/r", "/t", "3"])
        return "Restart initiated"

    if action == "open_app":
        app = str(params.get("app", "")).lower()
        path = APP_PATHS.get(app)
        if not path:
            raise ValueError("App is not in the allowlist")
        if not os.path.exists(path):
            raise FileNotFoundError(f"App not found: {path}")
        subprocess.Popen([path], shell=False)
        return f"Opened {app}"

    if action == "volume":
        volume = max(0, min(100, int(params.get("value", 50))))
        script = (
            "$w=New-Object -ComObject WScript.Shell;"
            f"$v=New-Object -ComObject Shell.Application;"
            f"[void]$w.SendKeys('{{VOLUME_MUTE}}');"
        )
        # Use Windows Core Audio API through Windows Shell commands.
        result = powershell(
            f"$shell = New-Object -ComObject WScript.Shell;"
            f"1..100 | ForEach-Object {{ [void]$shell.SendKeys('{{VOLUME_DOWN}}') }};"
            f"1..{volume} | ForEach-Object {{ [void]$shell.SendKeys('{{VOLUME_UP}}') }}"
        )
        if result.returncode != 0:
            raise RuntimeError(result.stderr.strip())
        return f"Volume set to {volume}%"

    raise ValueError("Unknown action")


class AgentHandler(BaseHTTPRequestHandler):
    server_version = "RIANISAgent/1.0"

    def _cors(self):
        origin = self.headers.get("Origin")
        if origin in ALLOWED_ORIGINS:
            self.send_header("Access-Control-Allow-Origin", origin)
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Cache-Control", "no-store")

    def _send_json(self, status, payload):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self._cors()
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        self.send_response(204)
        self._cors()
        self.end_headers()

    def do_GET(self):
        path = urllib.parse.urlparse(self.path).path
        if path == "/api/status":
            self._send_json(200, laptop_status())
            return
        if path == "/api/ping":
            self._send_json(200, {"ok": True, "service": "RIANIS Local Agent"})
            return
        self._send_json(404, {"error": "Not found"})

    def do_POST(self):
        path = urllib.parse.urlparse(self.path).path
        if path != "/api/action":
            self._send_json(404, {"error": "Not found"})
            return

        try:
            length = int(self.headers.get("Content-Length", "0"))
            data = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
            message = run_action(str(data.get("action", "")), data)
            self._send_json(200, {"ok": True, "message": message})
        except Exception as exc:
            self._send_json(400, {"ok": False, "error": str(exc)})

    def log_message(self, fmt, *args):
        print("%s - %s" % (self.address_string(), fmt % args))


if __name__ == "__main__":
    print(f"RIANIS Local Agent running at http://{HOST}:{PORT}")
    server = ThreadingHTTPServer((HOST, PORT), AgentHandler)
    server.serve_forever()
