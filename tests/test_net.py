import socket
import threading

from mintadulesteam import net

ADDR_JSON = [
    {"ifname": "lo", "flags": ["LOOPBACK", "UP"], "addr_info": [{"family": "inet", "local": "127.0.0.1", "prefixlen": 8, "scope": "host"}]},
    {"ifname": "eno1", "flags": ["BROADCAST", "UP"], "addr_info": [{"family": "inet", "local": "10.0.0.7", "prefixlen": 24}]},
    {"ifname": "wlan0", "flags": ["BROADCAST", "UP"], "addr_info": [{"family": "inet6", "local": "fe80::1", "prefixlen": 64}, {"family": "inet", "local": "192.168.1.37", "prefixlen": 24}]},
    {"ifname": "docker0", "flags": ["UP"], "addr_info": [{"family": "inet", "local": "172.17.0.1", "prefixlen": 16}]},
    {"ifname": "enp9s0", "flags": ["BROADCAST"], "addr_info": [{"family": "inet", "local": "10.9.9.9", "prefixlen": 24}]},
    {"ifname": "tailscale0", "flags": ["UP"], "addr_info": [{"family": "inet", "local": "100.64.0.5", "prefixlen": 32}]},
]


def test_parse_interfaces_filters_and_orders():
    ifs = net.parse_interfaces(ADDR_JSON, "wlan0")
    assert [i.name for i in ifs] == ["wlan0", "eno1", "tailscale0"]
    assert ifs[0].is_default and ifs[0].cidr == "192.168.1.0/24"


def test_in_network():
    wlan = net.Iface("wlan0", "192.168.1.37", 24)
    assert net.in_network("192.168.1.20", wlan) is True
    assert net.in_network("10.0.0.5", wlan) is False
    assert net.in_network("desktop.local", wlan) is None


def _server(reply: bytes | None):
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    s.listen(1)

    def serve():
        c, _ = s.accept()
        if reply:
            c.sendall(reply)
        c.close()
        s.close()

    threading.Thread(target=serve, daemon=True).start()
    return s.getsockname()[1]


def test_reach_ssh():
    port = _server(b"SSH-2.0-OpenSSH_10.2\r\n")
    r = net.check_reach("127.0.0.1", port)
    assert r.status is net.Reach.OK and r.banner.startswith("SSH-2.0")


def test_reach_not_ssh():
    port = _server(b"HTTP/1.1 400 Bad Request\r\n")
    assert net.check_reach("127.0.0.1", port).status is net.Reach.NOT_SSH


def test_reach_refused():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    assert net.check_reach("127.0.0.1", port).status is net.Reach.REFUSED


def test_reach_no_name():
    assert net.check_reach("no-such-host.invalid").status is net.Reach.NO_NAME


def test_reach_timeout_classified(monkeypatch):
    def boom(*a, **k):
        raise socket.timeout()
    monkeypatch.setattr(net.socket, "create_connection", boom)
    monkeypatch.setattr(net, "ping", lambda ip: True)
    assert net.check_reach("127.0.0.1").status is net.Reach.BLOCKED
    monkeypatch.setattr(net, "ping", lambda ip: False)
    assert net.check_reach("127.0.0.1").status is net.Reach.OFFLINE
