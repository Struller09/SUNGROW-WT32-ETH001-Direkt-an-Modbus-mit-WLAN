"""Simulierte Wallbox (OCPP 1.6-J Client) zum Testen des Dienstes.

Aufruf: python3 fake_wallbox.py [host] [port] [sekunden]   (Standard: 127.0.0.1 8099, 30 s)
Verbindet sich als Wallbox, meldet sich an, sendet Messwerte und bestätigt alle Befehle des Servers
(z. B. "Ladestrom setzen" in den Optionen). Die Befehle werden ausgegeben.
"""
import base64
import json
import os
import socket
import struct
import sys
import time

HOST = sys.argv[1] if len(sys.argv) > 1 else "127.0.0.1"
PORT = int(sys.argv[2]) if len(sys.argv) > 2 else 8099
DURATION = float(sys.argv[3]) if len(sys.argv) > 3 else 30


def frame(text):
    d = text.encode()
    m = os.urandom(4)
    n = len(d)
    h = bytes([0x81]) + (bytes([0x80 | n]) if n < 126 else b"\xfe" + struct.pack(">H", n))
    return h + m + bytes(b ^ m[i % 4] for i, b in enumerate(d))


def rn(s, n):
    b = b""
    while len(b) < n:
        c = s.recv(n - len(b))
        if not c:
            raise EOFError
        b += c
    return b


def read(s):
    h = rn(s, 2)
    ln = h[1] & 0x7F
    if ln == 126:
        ln = struct.unpack(">H", rn(s, 2))[0]
    return h[0] & 0xF, rn(s, ln)


s = socket.create_connection((HOST, PORT), timeout=3)
key = base64.b64encode(os.urandom(16)).decode()
s.sendall(("GET /ocpp/FAKE-WB HTTP/1.1\r\nHost: %s:%d\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
           "Sec-WebSocket-Key: %s\r\nSec-WebSocket-Version: 13\r\nSec-WebSocket-Protocol: ocpp1.6\r\n\r\n"
           % (HOST, PORT, key)).encode())
resp = b""
while b"\r\n\r\n" not in resp:
    resp += s.recv(1)
print(resp.decode().split("\r\n")[0])
n = [0]


def call(action, payload):
    n[0] += 1
    s.sendall(frame(json.dumps([2, "w%d" % n[0], action, payload])))


call("BootNotification", {"chargePointVendor": "Sungrow", "chargePointModel": "AC011E-01", "firmwareVersion": "SIM"})
call("StatusNotification", {"connectorId": 1, "errorCode": "NoError", "status": "Charging"})
call("StartTransaction", {"connectorId": 1, "idTag": "SIM", "meterStart": 1000, "timestamp": "2026-01-01T00:00:00Z"})
end = time.time() + DURATION
last = 0
energy = 1000
s.settimeout(1)
while time.time() < end:
    if time.time() - last >= 5:
        last = time.time()
        energy += 10
        call("MeterValues", {"connectorId": 1, "meterValue": [{"timestamp": "t", "sampledValue": [
            {"value": str(energy), "measurand": "Energy.Active.Import.Register", "unit": "Wh"},
            {"value": "7360", "measurand": "Power.Active.Import", "unit": "W"},
            {"value": "10.7", "measurand": "Current.Import", "phase": "L1", "unit": "A"},
            {"value": "10.7", "measurand": "Current.Import", "phase": "L2", "unit": "A"},
            {"value": "10.7", "measurand": "Current.Import", "phase": "L3", "unit": "A"},
            {"value": "230.4", "measurand": "Voltage", "phase": "L1", "unit": "V"},
            {"value": "230.1", "measurand": "Voltage", "phase": "L2", "unit": "V"},
            {"value": "229.8", "measurand": "Voltage", "phase": "L3", "unit": "V"}]}]})
    try:
        op, p = read(s)
    except socket.timeout:
        continue
    except EOFError:
        print("Verbindung vom Server beendet")
        break
    if op != 1:
        continue
    m = json.loads(p)
    if m[0] == 2:                                   # Befehl des Servers: bestätigen
        print("Befehl vom Server:", m[2], json.dumps(m[3])[:100])
        s.sendall(frame(json.dumps([3, m[1], {"status": "Accepted"}])))
    else:
        print("Antwort:", json.dumps(m)[:100])
s.close()
