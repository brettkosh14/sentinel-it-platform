"""Fixed, bounded local maintenance actions. Never accept shell input."""
import http.client
import subprocess

UNIT = 'sentinel-lab-demo.service'
PORT = 18765
MARKER = b'SENTINEL LAB OK\n'
ACTIONS = {
    'dns_check': ('DNS diagnostic', 'Resolve example.com using the local resolver; no configuration changes.'),
    'restart_lab': ('Restart isolated lab service', 'Restart only sentinel-lab-demo.service and verify its localhost HTTP response.')
}


def command(argv):
    try:
        result = subprocess.run(argv, capture_output=True, text=True, errors='replace', timeout=10, check=False)
        return result.returncode, (result.stdout + result.stderr).strip()[:2000]
    except (OSError, subprocess.TimeoutExpired) as exc:
        return -1, str(exc)[:500]


def probe():
    conn = http.client.HTTPConnection('127.0.0.1', PORT, timeout=2)
    try:
        conn.request('GET', '/health')
        response = conn.getresponse()
        return response.status == 200 and response.read(128) == MARKER
    except (OSError, http.client.HTTPException):
        return False
    finally:
        conn.close()


def execute(action):
    if action == 'dns_check':
        code, output = command(['getent', 'ahostsv4', 'example.com'])
        return code == 0 and bool(output), f'Resolver exit: {code}\n{output}'
    if action != 'restart_lab':
        raise ValueError('Unknown action')
    before = probe()
    code, output = command(['systemctl', '--user', 'restart', UNIT])
    if code != 0:
        return False, f'HTTP before: {before}\nRestart exit: {code}\n{output}'
    import time
    for _ in range(5):
        if probe():
            return True, f'HTTP before: {before}\nRestart exit: 0\nHTTP after: healthy (expected lab marker)'
        time.sleep(0.3)
    return False, f'HTTP before: {before}\nRestart exit: 0\nHTTP after: verification failed'
