"""e72.py against a simulated E72: a TCP server that answers like the real chip."""

import socket
import threading

import e72
import pytest

HOST = "127.0.0.1"


class FakeE72:
    """Runs handler(connection) for each client, on a free port."""

    def __init__(self, handler):
        self.server = socket.create_server((HOST, 0))
        self.handler = handler
        threading.Thread(target=self.run, daemon=True).start()

    def run(self):
        while True:
            try:
                conn, _ = self.server.accept()
            except OSError:
                return
            with conn:
                try:
                    self.handler(conn)
                except (ConnectionError, OSError):
                    pass


@pytest.fixture
def fake(monkeypatch):
    servers = []

    def start(handler):
        server = FakeE72(handler)
        servers.append(server)
        monkeypatch.setattr(e72, "PORT", server.server.getsockname()[1])

    yield start
    for server in servers:
        server.server.close()


def answer_each_read(replies):
    """A handler that sends the next reply each time something arrives."""
    def handler(conn):
        for reply in replies:
            if not conn.recv(512):
                return
            conn.sendall(reply)
        conn.recv(512)
    return handler


class SpinelRadio:
    """The radio's table of sleepy children, with the original firmware's crash if asked."""

    def __init__(self, crash_on_remove=False, never_frees=False):
        self.crash_on_remove = crash_on_remove
        self.never_frees = never_frees
        self.table = []

    def __call__(self, conn):
        data = b""
        while part := conn.recv(512):
            data += part
            while data.count(b"\x7e") >= 2:
                frame, _, data = data[1:].partition(b"\x7e")
                frame = e72.unescape(frame)
                body, crc = frame[:-2], frame[-2:]
                assert e72.crc16_x25(body).to_bytes(2, "little") == crc
                reply = self.reply(body[1:])
                if reply is None:
                    while conn.recv(512):  # crashed: takes data, never answers
                        pass
                    return
                conn.sendall(e72.hdlc(body[:1] + reply))

    def reply(self, body):
        command, rest = body[0], body[1:]
        if command == 3:
            return b"\x06" + rest
        address = rest[2:]
        if command == 4:
            if len(self.table) == 10:
                return b"\x06\x00\x03"
            self.table.append(address)
            return b"\x07" + rest
        assert command == 5
        if self.crash_on_remove:
            return None
        if not self.never_frees:
            self.table.remove(address)
        return b"\x08" + rest


def test_crc_matches_the_published_check_value():
    assert e72.crc16_x25(b"123456789") == 0x906E


def test_hdlc_escapes_and_unescape_reverses_it():
    payload = bytes(range(256))
    frame = e72.hdlc(payload)
    assert frame[0] == frame[-1] == 0x7E
    assert not set(frame[1:-1]) & {0x7E, 0x11, 0x13, 0xF8}
    assert e72.unescape(frame[1:-1])[:-2] == payload


def test_zigbee_answers(fake, capsys):
    fake(answer_each_read([bytes.fromhex("FE0261015906")]))
    e72.zigbee(HOST)
    assert "the Zigbee firmware answered" in capsys.readouterr().out


def test_thread_answers_with_its_version(fake, capsys):
    fake(answer_each_read([e72.hdlc(b"\x81\x06\x02OPENTHREAD/1.4.0\0")]))
    e72.thread(HOST)
    assert "answered: OPENTHREAD/1.4.0" in capsys.readouterr().out


def test_thread_ignores_other_data(fake, monkeypatch):
    monkeypatch.setattr(e72, "listen", lambda sock, seconds, stop=None: b"\xfe\x02\x61\x01")
    fake(lambda conn: [None for _ in iter(lambda: conn.recv(512), b"")])
    with pytest.raises(SystemExit, match="No valid Thread reply"):
        e72.thread(HOST)


def test_children_passes_on_a_healthy_radio(fake, capsys):
    fake(SpinelRadio())
    e72.children(HOST)
    assert "12 addresses added and removed" in capsys.readouterr().out


def test_children_reports_the_original_firmwares_crash(fake):
    fake(SpinelRadio(crash_on_remove=True))
    with pytest.raises(SystemExit, match="remove 1: no answer"):
        e72.children(HOST)


def test_children_reports_entries_that_are_never_freed(fake):
    fake(SpinelRadio(never_frees=True))
    with pytest.raises(SystemExit, match="add 11: refused"):
        e72.children(HOST)


class FakeBootloader:
    """TI's serial bootloader: sync, memory read and status."""

    def __init__(self, flash, corrupt=False):
        self.flash = flash
        self.corrupt = corrupt

    def __call__(self, conn):
        def take(count):
            data = b""
            while len(data) < count:
                part = conn.recv(count - len(data))
                if not part:
                    raise ConnectionError
                data += part
            return data

        def packet(body):
            checksum = (sum(body) + self.corrupt) & 0xFF
            conn.sendall(bytes([len(body) + 2, checksum]) + body)
            take(2)

        assert take(2) == b"\x55\x55"
        conn.sendall(b"\x00\xcc")
        while True:
            size, checksum = take(2)
            body = take(size - 2)
            assert sum(body) & 0xFF == checksum
            conn.sendall(b"\x00\xcc")
            if body[0] == 0x2A:
                address, words = int.from_bytes(body[1:5], "big"), body[6]
                packet(self.flash[address:address + words * 4])
            else:
                assert body == b"\x23"
                packet(b"\x40")


@pytest.fixture
def small_flash(monkeypatch):
    monkeypatch.setattr(e72, "FLASH_SIZE", 1000)  # not a multiple of the read size
    return bytes(i * 7 & 0xFF for i in range(1000))


def test_backup_saves_the_whole_flash(fake, small_flash, tmp_path):
    fake(FakeBootloader(small_flash))
    path = tmp_path / "e72.bin"
    e72.backup(HOST, str(path))
    assert path.read_bytes() == small_flash


def test_backup_never_overwrites(tmp_path):
    path = tmp_path / "e72.bin"
    path.write_bytes(b"old")
    with pytest.raises(SystemExit, match="already exists"):
        e72.backup(HOST, str(path))
    assert path.read_bytes() == b"old"


@pytest.mark.parametrize("flash, corrupt, message", [
    (bytes(range(250)) * 4, True, "Checksum error"),
    (b"\xff" * 1000, False, "reads as blank"),
])
def test_backup_saves_nothing_when_the_read_is_bad(fake, small_flash, tmp_path, flash, corrupt, message):
    fake(FakeBootloader(flash, corrupt))
    path = tmp_path / "e72.bin"
    with pytest.raises(SystemExit, match=message):
        e72.backup(HOST, str(path))
    assert not path.exists()
