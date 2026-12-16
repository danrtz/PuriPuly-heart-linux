import pathlib
import socket
import subprocess
import sys

exe = (
    pathlib.Path.home()
    / "Library/Application Support/com.zagrios.obelisk/Voile/current/linux/engine/fexdarwin-run"
)
env = dict(
    FEXDARWIN_LKD="1",
    FEXDARWIN_ROOT=str(pathlib.Path(sys.argv[1]).resolve()),
    FEXDARWIN_ROOT_RO="1",
)
with subprocess.Popen([exe, "/receiver"], env=env, stdout=subprocess.PIPE) as p:
    port = int(p.stdout.readline())
    assert port > 1024 and port not in (9000, 9001)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.settimeout(4)
        sock.connect(("127.0.0.1", port))
        packet = b"/puripuly/probe\0,s\0\0macOS\0\0\0"
        sock.send(packet)
        reply = sock.recv(512)
        assert reply == packet
        print("FEX echoed", len(reply), "bytes from", port, reply)
    assert p.wait(timeout=2) == 0

if len(sys.argv) == 3:
    with subprocess.Popen([exe, "/receiver"], env=env, stdout=subprocess.PIPE) as p:
        port = int(p.stdout.readline())
        assert 49152 <= port <= 65535
        subprocess.run([sys.argv[2], str(port)], check=True)
        received = p.stdout.read()
        assert p.wait(timeout=3) == 0
        assert received == b"/chatbox/input\0\0,sTF\0\0\0\0PuriPuly test\0\0\0", received
        print(
            "Verified Swift chatbox packet inside the isolated Linux receiver, bytes", len(received)
        )
