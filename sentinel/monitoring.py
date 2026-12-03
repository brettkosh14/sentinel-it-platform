import time
import platform
import shutil
import psutil

from flask import Blueprint, jsonify, render_template

monitor = Blueprint("monitor", __name__)


def collect_metrics():
    cpu = psutil.cpu_percent(interval=0.2)
    memory = psutil.virtual_memory()
    disk = shutil.disk_usage("/")
    network = psutil.net_io_counters()

    temperatures = []

    try:
        sensors = psutil.sensors_temperatures()

        for entries in sensors.values():
            for sensor in entries:
                if sensor.current is not None:
                    temperatures.append(sensor.current)

    except (AttributeError, OSError):
        pass

    processes = []

    for process in psutil.process_iter(
        ["pid", "name", "cpu_percent", "memory_percent"]
    ):
        try:
            info = process.info

            processes.append({
                "pid": info["pid"],
                "name": info["name"] or "Unknown",
                "cpu": round(info["cpu_percent"] or 0, 1),
                "memory": round(info["memory_percent"] or 0, 1)
            })

        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue

    processes.sort(
        key=lambda p: (p["cpu"], p["memory"]),
        reverse=True
    )

    return {
        "timestamp": time.time(),
        "system": platform.system(),
        "architecture": platform.machine(),
        "uptime": int(time.time() - psutil.boot_time()),
        "cpu": {
            "percent": cpu,
            "cores": psutil.cpu_count(logical=True)
        },
        "memory": {
            "percent": memory.percent,
            "total_gb": round(memory.total / 1024**3, 2),
            "available_gb": round(memory.available / 1024**3, 2)
        },
        "disk": {
            "percent": round(disk.used / disk.total * 100, 1),
            "total_gb": round(disk.total / 1024**3, 2),
            "free_gb": round(disk.free / 1024**3, 2)
        },
        "network": {
            "bytes_sent": network.bytes_sent,
            "bytes_received": network.bytes_recv
        },
        "temperature": round(max(temperatures), 1)
            if temperatures else None,
        "process_count": len(processes),
        "processes": processes[:10]
    }


@monitor.get("/monitoring")
def dashboard():
    return render_template("monitoring.html")


@monitor.get("/api/metrics")
def metrics():
    response = jsonify(collect_metrics())
    response.headers["Cache-Control"] = "no-store"
    return response
