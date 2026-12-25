"""Talk to the E72 (CC2652P) through the ESPHome WiFi bridge.

  python e72.py zigbee HOST        does the Zigbee firmware answer? (baud rate select: 115200)
  python e72.py thread HOST        does the Thread firmware answer? (baud rate select: 460800)
  python e72.py children HOST      can the Thread firmware add and remove sleepy devices? (460800)
  python e72.py watch HOST         print everything the E72 sends for 30 seconds
  python e72.py backup HOST FILE   save the E72's flash (E72 in its bootloader, 115200)

None of these commands write to the E72's flash.
"""
import hashlib
import os
import socket
import sys
import time

PORT = 6638
FLASH_SIZE = 0x58000  # CC2652P, 352 KB
CHUNK_WORDS = 63      # largest read that the TI bootloader allows


def connect(host):
    sock = socket.create_connection((host, PORT), timeout=5)
    sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    return sock


def listen(sock, seconds, stop=None):
    """Collect bytes for some seconds, or until stop(data) is true."""
    data = b""
    end = time.monotonic() + seconds
    while (left := end - time.monotonic()) > 0:
        sock.settimeout(left)
        try:
            part = sock.recv(512)
        except TimeoutError:
            break
        if not part:
            sys.exit("The bridge closed the connection")
        data += part
        if stop and stop(data):
            break
    return data


def crc16_x25(data):
    crc = 0xFFFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ 0x8408 if crc & 1 else crc >> 1
    return crc ^ 0xFFFF


def hdlc(payload):
    out = bytearray([0x7E])
    for byte in payload + crc16_x25(payload).to_bytes(2, "little"):
        if byte in (0x7E, 0x7D, 0x11, 0x13, 0xF8):
            out += bytes([0x7D, byte ^ 0x20])
        else:
            out.append(byte)
    out.append(0x7E)
    return bytes(out)


def probe(host, request, wanted, name):
    with connect(host) as sock:
        for attempt in range(1, 6):
            sock.sendall(request)
            data = listen(sock, 1, lambda d: wanted(d) is not None)
            print(f"try {attempt}: {data.hex(' ') or 'nothing received'}")
            found = wanted(data)
            if found is not None:
                print(f"OK: the {name} firmware answered{found}")
                return
    sys.exit(f"No valid {name} reply")


def zigbee(host):
    # Z-Stack SYS_PING
    probe(host, bytes.fromhex("FE00210120"),
          lambda d: "" if bytes.fromhex("FE026101") in d else None, "Zigbee")


def thread(host):
    # Spinel: get NCP_VERSION (property 2), transaction 1
    def wanted(data):
        for frame in data.split(b"\x7e"):
            if frame[:3] == b"\x81\x06\x02":
                return ": " + frame[3:-2].split(b"\0")[0].decode("ascii", "replace")
        return None

    probe(host, hdlc(b"\x81\x02\x02"), wanted, "Thread")


def unescape(frame):
    out = bytearray()
    escaped = False
    for byte in frame:
        if byte == 0x7D:
            escaped = True
        else:
            out.append(byte ^ 0x20 if escaped else byte)
            escaped = False
    return bytes(out)


def spinel(sock, tid, command):
    """Send a Spinel command and return the reply without its header and checksum."""
    header = bytes([0x80 | tid])

    def reply(data):
        for frame in map(unescape, data.split(b"\x7e")[1:-1]):
            if frame[:1] == header and crc16_x25(frame[:-2]).to_bytes(2, "little") == frame[-2:]:
                return frame[1:-2]
        return None

    sock.sendall(hdlc(header + command))
    return reply(listen(sock, 2, lambda d: reply(d) is not None))


def children(host):
    # Koenkk's 2025.3.1 firmware crashes on the first remove, see patch_rcp.py.
    # The radio's table has 10 entries, so 12 rounds also show that they're freed.
    phy_enabled = b"\x20"
    ext_addresses = b"\x85\x26"
    steps = [("radio on", b"\x03" + phy_enabled + b"\x01", b"\x06" + phy_enabled + b"\x01")]
    for n in range(1, 13):
        address = bytes([0x02, 0, 0, 0, 0, 0, 0xE7, n])
        steps.append((f"add {n}", b"\x04" + ext_addresses + address, b"\x07" + ext_addresses + address))
        steps.append((f"remove {n}", b"\x05" + ext_addresses + address, b"\x08" + ext_addresses + address))
    steps.append(("radio off", b"\x03" + phy_enabled + b"\x00", b"\x06" + phy_enabled + b"\x00"))
    with connect(host) as sock:
        listen(sock, 0.5)  # drop anything left over
        for index, (name, command, wanted) in enumerate(steps):
            reply = spinel(sock, index % 15 + 1, command)
            if reply is None:
                sys.exit(f"{name}: no answer. The E72 may have crashed: press \"E72 reset\"")
            if reply != wanted:
                sys.exit(f"{name}: refused ({reply.hex(' ')})")
    print("OK: 12 addresses added and removed, and the radio still answers")


def watch(host):
    print("Listening for 30 seconds")
    with connect(host) as sock:
        data = listen(sock, 30)
    print(data.hex(" ") or "nothing received")
    if bytes.fromhex("FE064180") in data:
        print("The Zigbee firmware reported a restart")


class Bootloader:
    """The few commands of TI's serial bootloader that reading needs."""

    def __init__(self, sock):
        self.sock = sock
        self.pending = bytearray()

    def take(self, count):
        while len(self.pending) < count:
            self.sock.settimeout(3)
            try:
                part = self.sock.recv(1024)
            except TimeoutError:
                sys.exit("The E72 bootloader stopped answering")
            if not part:
                sys.exit("The bridge closed the connection")
            self.pending += part
        out = bytes(self.pending[:count])
        del self.pending[:count]
        return out

    def ack(self):
        reply = self.take(2)
        if reply != b"\x00\xcc":
            sys.exit(f"The E72 bootloader refused a command ({reply.hex(' ')})")

    def sync(self):
        listen(self.sock, 0.2)  # drop anything left over
        self.sock.sendall(b"\x55\x55")
        data = listen(self.sock, 2, lambda d: b"\x00\xcc" in d)
        if b"\x00\xcc" not in data:
            sys.exit("No bootloader answer. Put the E72 in its bootloader and try again. "
                     f"Received: {data.hex(' ') or 'nothing'}")

    def command(self, body):
        self.sock.sendall(bytes([len(body) + 2, sum(body) & 0xFF]) + body)
        self.ack()

    def packet(self):
        size, checksum = self.take(2)
        data = self.take(size - 2)
        if sum(data) & 0xFF != checksum:
            sys.exit("Checksum error, nothing was saved")
        self.sock.sendall(b"\x00\xcc")
        return data

    def read(self, address, words):
        self.command(b"\x2a" + address.to_bytes(4, "big") + bytes([1, words]))
        data = self.packet()
        self.command(b"\x23")
        status = self.packet()
        if status != b"\x40" or len(data) != words * 4:
            sys.exit(f"Read failed at 0x{address:05x} (status {status.hex()})")
        return data


def backup(host, path):
    if os.path.exists(path):
        sys.exit(f"{path} already exists, not overwriting it")
    image = bytearray()
    with connect(host) as sock:
        boot = Bootloader(sock)
        boot.sync()
        while len(image) < FLASH_SIZE:
            words = min(CHUNK_WORDS, (FLASH_SIZE - len(image)) // 4)
            image += boot.read(len(image), words)
            print(f"\r{len(image) * 100 // FLASH_SIZE}%", end="", flush=True)
    print()
    if len(set(image)) == 1:
        sys.exit("The flash reads as blank, nothing was saved")
    with open(path, "xb") as file:
        file.write(image)
    print(f"Saved {len(image)} bytes to {path}")
    print(f"SHA-256 {hashlib.sha256(image).hexdigest()}")


COMMANDS = {"zigbee": (zigbee, 1), "thread": (thread, 1), "children": (children, 1),
            "watch": (watch, 1), "backup": (backup, 2)}

if __name__ == "__main__":
    args = sys.argv[2:]
    if len(sys.argv) < 2 or sys.argv[1] not in COMMANDS or len(args) != COMMANDS[sys.argv[1]][1]:
        sys.exit(__doc__)
    COMMANDS[sys.argv[1]][0](*args)
