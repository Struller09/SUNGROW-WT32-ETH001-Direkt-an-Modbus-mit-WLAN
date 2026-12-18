#!/usr/bin/env python3
"""Modbus-TCP-Simulator fuer die Sungrow-Steuerung (ESP32).

Spielt Wechselrichter (Unit-ID 1) und Wallbox (Unit-ID 248) auf EINEM Port nach.
Auf dem Board unter Optionen als Sungrow-IP UND Wallbox-IP die IP dieses PCs eintragen.
Die Firmware verwendet Port 502 (unter Windows ggf. als Administrator starten),
zum Testen am PC kann mit --port ein anderer Port gewaehlt werden.

Aufruf:  python modbus_sim.py [--port 502] [--scenario normal|discharge|blackout|fault|idle]
"""
import argparse
import socketserver
import struct


def u32(v):            # 32 Bit, niederwertiges Wort zuerst
    return [v & 0xFFFF, (v >> 16) & 0xFFFF]


def s32(v):
    return u32(v & 0xFFFFFFFF)


def ascii_regs(text, n):
    b = text.encode().ljust(n * 2, b"\0")
    return [(b[2 * i] << 8) | b[2 * i + 1] for i in range(n)]


def inverter_regs(scenario):
    inp, hold = {}, {}
    charging = scenario in ("normal", "fault", "blackout")
    discharging = scenario == "discharge"
    inp[13022] = 681 if scenario != "idle" else 146            # Akkustand in 0,1 %
    inp[13020] = 123 if (charging or discharging) else 0       # Batteriestrom (0,1 A)
    inp[13021] = 1234 if (charging or discharging) else 0      # Batterieleistung (W)
    run = 0
    if charging:
        run |= 0x0002 | 0x0020          # laedt, Netzbezug
    if discharging:
        run |= 0x0004                   # entlaedt
    inp[13000] = run
    inp[12999] = 0x1000 if scenario == "blackout" else (0x0100 if scenario == "fault" else 0x0040)
    inp[13029] = 0xAA if scenario == "blackout" else 0x55      # Inselbetrieb / am Netz
    for i, v in enumerate(s32(1500)): inp[13007 + i] = v        # Hausleistung
    for i, v in enumerate(u32(3200 if scenario != "idle" else 0)): inp[5016 + i] = v   # PV-Leistung
    grid = -800 if charging else (400 if discharging else 0)    # negativ = Netzbezug
    for i, v in enumerate(s32(grid)): inp[13009 + i] = v
    inp[13001] = 123;  inp[13002], inp[13003] = u32(45678)      # PV heute / gesamt (0,1 kWh)
    inp[13016] = 50;   inp[13017], inp[13018] = u32(1000)       # direkt verbraucht
    inp[13025] = 30;   inp[13026], inp[13027] = u32(2000)       # aus Batterie
    inp[13035] = 40;   inp[13036], inp[13037] = u32(3000)       # Netzbezug
    inp[13044] = 60;   inp[13045], inp[13046] = u32(4000)       # Einspeisung
    inp[13019] = 5120; inp[13023] = 980; inp[13024] = 253       # Spannung, SOH, Temperatur
    inp[13039] = 70;   inp[13028] = 755
    inp[5035] = 500;   inp[5007] = 410
    inp[5018], inp[5019], inp[5020] = 2300, 2310, 2295
    inp[13030], inp[13031], inp[13032] = 25, 26, 24
    inp[13014], inp[13015] = u32(12345)
    for a in range(13049, 13077):
        inp[a] = 0
    if scenario == "fault":
        inp[13065] = 0x10               # Gruppe "Batteriefehler"
    inp[4999] = 0xE03
    for i, v in enumerate(ascii_regs("A2412345678", 10)): inp[4989 + i] = v
    for i, v in enumerate(ascii_regs("SAPPHIRE-H_03011.95.01", 15)): inp[4953 + i] = v
    hold[13099] = 20                    # Notreserve
    hold[13057] = 1000; hold[13058] = 100
    for i, v in enumerate([2026, 11, 22, 14, 5, 33]): hold[4999 + i] = v
    return inp, hold


def wallbox_regs():
    inp, hold = {}, {}
    inp[21316] = 3
    for i, v in enumerate(u32(11000)): inp[21307 + i] = v
    inp[21302], inp[21304], inp[21306] = 160, 161, 159
    inp[21301], inp[21303], inp[21305] = 2301, 2305, 2299
    inp[21269] = 0
    inp[21262] = 6
    for i, v in enumerate(u32(3699765)): inp[21299 + i] = v
    hold[21202] = 160
    return inp, hold


class Handler(socketserver.BaseRequestHandler):
    def handle(self):
        devices = self.server.devices
        while True:
            hdr = self.recv_exact(7)
            if hdr is None:
                return
            tid, proto, ln, unit = struct.unpack(">HHHB", hdr)
            pdu = self.recv_exact(ln - 1)
            if pdu is None:
                return
            fc = pdu[0]
            regs = devices.get(unit)
            if fc in (3, 4):
                addr, cnt = struct.unpack(">HH", pdu[1:5])
                table = None if regs is None else (regs[0] if fc == 4 else regs[1])
                if table is None or any(a not in table for a in range(addr, addr + cnt)):
                    resp = bytes([fc | 0x80, 2])             # Register nicht vorhanden
                else:
                    data = b"".join(struct.pack(">H", table[a]) for a in range(addr, addr + cnt))
                    resp = bytes([fc, len(data)]) + data
            elif fc == 6 and regs is not None:
                addr, val = struct.unpack(">HH", pdu[1:5])
                regs[1][addr] = val
                print("Schreibzugriff: Unit %d, Register %d = %d" % (unit, addr, val), flush=True)
                resp = pdu[:5]
            else:
                resp = bytes([fc | 0x80, 1])
            self.request.sendall(struct.pack(">HHHB", tid, 0, len(resp) + 1, unit) + resp)

    def recv_exact(self, n):
        buf = b""
        while len(buf) < n:
            chunk = self.request.recv(n - len(buf))
            if not chunk:
                return None
            buf += chunk
        return buf


class Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=502)
    ap.add_argument("--scenario", default="normal",
                    choices=["normal", "discharge", "blackout", "fault", "idle"])
    args = ap.parse_args()
    srv = Server(("0.0.0.0", args.port), Handler)
    srv.devices = {1: inverter_regs(args.scenario), 248: wallbox_regs()}
    print("Simulator bereit auf Port %d, Szenario '%s' (Wechselrichter ID 1, Wallbox ID 248)"
          % (args.port, args.scenario), flush=True)
    srv.serve_forever()
