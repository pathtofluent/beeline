"""Test that Quit stops Beeline. It is started on a spare port with a scratch
settings file, asked to quit, and must be gone within a few seconds.
Run:  python3 tests/test_quit.py"""
import json, os, socket, subprocess, sys, tempfile, time, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "..", "beeline.py")
passed = failed = 0


def check(name, ok):
    global passed, failed
    if ok:
        passed += 1
    else:
        failed += 1
        print("FAIL:", name)


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def post(port, path, body):
    req = urllib.request.Request("http://127.0.0.1:%d%s" % (port, path), data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=5) as r:
        return r.status, json.loads(r.read())


with tempfile.TemporaryDirectory() as tmp:
    port = free_port()
    proc = subprocess.Popen([sys.executable, SCRIPT, "--no-browser", "--port", str(port),
                             "--settings", os.path.join(tmp, "settings.json")],
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        up = False
        for _ in range(50):
            try:
                with urllib.request.urlopen("http://127.0.0.1:%d/" % port, timeout=1) as r:
                    page = r.read().decode("utf-8")
                up = True
                break
            except OSError:
                time.sleep(0.1)
        check("Beeline starts", up)
        check("the page has a Quit button", up and '<button id="quit">Quit</button>' in page)
        status, body = post(port, "/api/quit", {"x": 1})
        check("quit answers ok", status == 200 and body == {"ok": True})
        try:
            proc.wait(timeout=5)
            gone = True
        except subprocess.TimeoutExpired:
            gone = False
        check("Beeline is gone within five seconds", gone)
        check("it leaves cleanly", gone and proc.returncode == 0)
        check("no settings file was written by quitting", not os.path.exists(os.path.join(tmp, "settings.json")))
    finally:
        if proc.poll() is None:
            proc.kill()
        proc.stdout.close()

print("%d passed, %d failed" % (passed, failed))
sys.exit(1 if failed else 0)
