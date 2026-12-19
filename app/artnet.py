"""Play a show live over Art-Net, so it can be checked on the lights before it goes on the SD card."""
import ipaddress
import math
import queue
import socket
import struct
import threading
import time

import layout
import render
from leds import num

PORT = 6454
IDLE_STOP = 90            # seconds without hearing from the browser before the output stops (background tabs check in once a minute)
PER_PORT = [1, 2, 3, 4, 6]   # universes per controller port the K8/K16 offer (H170, H340, H510, H680, HA20)
NETS = [ipaddress.ip_network(n) for n in ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16', '169.254.0.0/16', '2.0.0.0/8', '127.0.0.0/8')]


def packet(universe, data, seq):
    """One ArtDMX packet. data is padded to an even length."""
    if len(data) % 2:
        data += b'\0'
    return (b'Art-Net\0' + struct.pack('<H', 0x5000) + bytes([0, 14, seq, 0, universe & 0xFF, universe >> 8 & 0x7F])
            + struct.pack('>H', len(data)) + data)


SYNC = b'Art-Net\0' + struct.pack('<H', 0x5200) + bytes([0, 14, 0, 0])


class Patch:
    """Which universes carry which port."""

    def __init__(self, comp, live):
        ips = [str(x).strip() for x in (live.get('ips') or []) if str(x).strip()]
        if not ips:
            raise ValueError('enter the IP address of the controller')
        for ip in ips:
            try:
                a = ipaddress.ip_address(ip)
            except ValueError:
                raise ValueError('"%s" is not an IP address' % ip[:40])
            if a.version != 4 or not any(a in n for n in NETS):
                raise ValueError('%s is not an address on a local network' % ip)
        self.size = 512 if int(num(live.get('channels'), 510, 512, 510)) == 512 else 510
        need = max(comp.used, default=0)
        want = int(num(live.get('perPort'), 0, 6, 0))
        fit = [n for n in PER_PORT if n * self.size >= need]
        self.per = want or (fit[0] if fit else 6)
        if self.per * self.size < need:
            raise ValueError('a port has %d channels, but %d universes per port carry only %d' % (need, self.per, self.per * self.size))
        first = int(num(live.get('first'), 0, 32767, 0))
        D = comp.dev['ports']
        self.ports = []                                               # (port, ip, first universe)
        for p in range(comp.ports):
            k = p // D
            restart = bool(live.get('restart'))
            self.ports.append((p, ips[min(k, len(ips) - 1)], first + ((p % D) if restart else p) * self.per))
        if self.ports and self.ports[-1][2] + self.per > 32768:
            raise ValueError('the universe numbers are too high')
        self.ips = list(dict.fromkeys(x[1] for x in self.ports))
        self.sync = bool(live.get('sync'))
        self.universes = len(self.ports) * self.per

    def packets(self, wire, seq):
        """wire: (ports, bytes) for one frame -> [(ip, packet)]"""
        out = []
        n = self.per * self.size
        for p, ip, u in self.ports:
            data = wire[p].tobytes()[:n].ljust(n, b'\0')
            out += [(ip, packet(u + i, data[i * self.size:(i + 1) * self.size], seq)) for i in range(self.per)]
        if self.sync:
            out += [(ip, SYNC) for ip in self.ips]
        return out


class Player:
    """Streams one program at a time. Changes to the show are picked up while it plays."""

    def __init__(self):
        self.lock = threading.Lock()
        self.run = None

    def start(self, show, program, pos=0.0, freeze=False):
        job = _Job(show, program, pos, freeze)                              # validates before anything stops
        with self.lock:
            old, self.run = self.run, job
            if old:
                old.halt(dark=False)
            job.begin()
        return self.status()

    def stop(self):
        with self.lock:
            if self.run:
                self.run.halt()
                self.run = None

    def status(self, touch=False):
        r = self.run
        if not r:
            return dict(running=False)
        if touch:
            r.seen = time.monotonic()
        return r.status()


class _Job:
    def __init__(self, show, program, pos, freeze):
        self.live = show.get('live') or {}
        self.tree = render.tree_of(show)
        render.devices.check_tree(self.tree)
        self.comp = layout.of_show(show, self.tree)
        if not self.comp.M:
            raise ValueError('the design has no LEDs')
        self.patch = Patch(self.comp, self.live)
        self.program, self.freeze = program, bool(freeze)
        self.fps = float(self.tree['fps'])
        self.rate = num(self.live.get('rate'), 1, 60, 30)
        self.total = render.program_frames(program, self.fps)
        self.pos = num(pos, 0, 1e7, 0.0)
        render.render_program(program, self.tree, 0, 1, self.comp)            # fail now rather than in the thread
        self.keep = bool(self.live.get('keep'))
        self.seen = time.monotonic()
        self.stopping = threading.Event()
        self.q = queue.Queue(maxsize=8)
        self.frame, self.sent, self.error, self.behind = 0, 0, '', 0
        self.threads = []

    def begin(self):
        for fn in (self._render, self._send):
            t = threading.Thread(target=fn, daemon=True)
            t.start()
            self.threads.append(t)

    def halt(self, dark=True):
        self.dark = dark
        self.stopping.set()
        for t in self.threads:
            if t is not threading.current_thread():
                t.join(3)

    def _render(self):
        i, chunk = 0, max(1, int(self.rate / 4))
        try:
            while not self.stopping.is_set():
                frames = [int(math.floor((self.pos + (0 if self.freeze else (i + j) / self.rate)) * self.fps + 1e-6)) % self.total for j in range(chunk)]
                uniq = sorted(set(frames))
                parts, a = {}, 0
                while a < len(uniq):                                    # render runs of consecutive frames together
                    b = a
                    while b + 1 < len(uniq) and uniq[b + 1] == uniq[b] + 1:
                        b += 1
                    w = render.to_wire(render.render_program(self.program, self.tree, uniq[a], uniq[b] + 1, self.comp), self.tree, self.comp)
                    parts.update({uniq[a + j]: w[j] for j in range(b - a + 1)})
                    a = b + 1
                item = [(f, parts[f]) for f in frames]
                i += chunk
                while not self.stopping.is_set():
                    try:
                        self.q.put(item, timeout=0.2)
                        break
                    except queue.Full:
                        pass
        except Exception as e:
            self.error = 'render failed: %s' % e
            self.stopping.set()

    def _send(self):
        self.dark = True
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        seq, last = 1, None
        nxt = None
        try:
            while not self.stopping.is_set():
                if not self.keep and time.monotonic() - self.seen > IDLE_STOP:
                    self.error = 'stopped because the app was closed'
                    break
                try:
                    item = self.q.get(timeout=0.2)
                except queue.Empty:
                    continue
                for f, wire in item:
                    now = time.monotonic()
                    if nxt is None or now - nxt > 0.5:                  # first frame, or far behind: start the clock again
                        self.behind += nxt is not None
                        nxt = now
                    if nxt > now and self.stopping.wait(nxt - now):
                        break
                    for ip, data in self.patch.packets(wire, seq):
                        sock.sendto(data, (ip, PORT))
                        self.sent += 1
                    seq = seq % 255 + 1
                    self.frame, last = f, wire
                    nxt += 1 / self.rate
            if self.dark and last is not None:
                for _ in range(3):
                    for ip, data in self.patch.packets(last * 0, seq):
                        sock.sendto(data, (ip, PORT))
                    seq = seq % 255 + 1
                    time.sleep(0.03)
        except OSError as e:
            self.error = 'could not send: %s' % e.strerror
        finally:
            self.stopping.set()
            sock.close()

    def status(self):
        p = self.patch
        return dict(running=not self.stopping.is_set(), error=self.error, frame=self.frame, total=self.total, sent=self.sent, rate=self.rate, late=self.behind,
                    ips=p.ips, per=p.per, channels=p.size, universes=p.universes, first=p.ports[0][2] if p.ports else 0)


player = Player()
