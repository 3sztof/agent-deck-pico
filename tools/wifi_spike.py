"""Wi-Fi spike, step 2, from your computer (board attached, the app stopped):

    uv run python tools/wifi_spike.py

Asks for your Wi-Fi in this terminal (the password isn't echoed), starts a small echo
server on this computer, puts the network on the board as /wifi_spike.json for the run only,
runs tools/deck-device/wifi_spike_net.py, and deletes the file from the board afterwards,
whatever happens. Nothing is written to the repo or to this computer's disk.
"""

import getpass
import json
import pathlib
import socket
import sys
import threading

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import dev  # noqa: E402


def echo_server():
    srv = socket.socket()
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("0.0.0.0", 0))
    srv.listen(1)

    def serve():
        while True:
            conn, _ = srv.accept()
            with conn:
                while True:
                    data = conn.recv(65536)
                    if not data:
                        break
                    conn.sendall(data)

    threading.Thread(target=serve, daemon=True).start()
    return srv.getsockname()[1]


def my_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("192.0.2.1", 9))  # no packet is sent; picks the LAN interface
        return s.getsockname()[0]
    finally:
        s.close()


def main():
    ssid = input("Wi-Fi name (2.4 GHz): ").strip()
    password = getpass.getpass("Wi-Fi password: ")
    port, host = echo_server(), my_ip()
    print("echo server on {}:{}".format(host, port))
    cfg = json.dumps({"ssid": ssid, "password": password})
    dev.push_tools()
    dev.reset(quiet=True)
    try:
        dev.exec_py("f = open('/wifi_spike.json', 'w')\nf.write({!r})\nf.close()".format(cfg))
        script = (pathlib.Path(__file__).parent / "deck-device" / "wifi_spike_net.py").read_text()
        script = "HOST, PORT = {!r}, {}\n".format(host, port) + script
        print(dev.run_device(script, timeout=300))
    finally:
        dev.exec_py("import os\ntry: os.remove('/wifi_spike.json')\nexcept OSError: pass")
        print("removed /wifi_spike.json from the board")


if __name__ == "__main__":
    main()
