from mintadulesteam import config, distro, errors, job


def test_hosts_roundtrip(fake_home):
    assert config.load_hosts() == []
    h = config.SavedHost("steamdeck", "192.168.1.35", "deck", 2222, "wlan0", ["/home/deck/x"])
    config.save_host(h)
    config.save_host(config.SavedHost("pc", "10.0.0.2", "me"))
    hosts = {x.name: x for x in config.load_hosts()}
    assert hosts["steamdeck"] == h
    assert hosts["pc"].port == 22
    assert (fake_home / ".config/mintadulesteam/hosts.toml").exists()


def test_local_steam_paths(fake_home):
    config.add_local_steam_path("/opt/steam")
    config.add_local_steam_path("/opt/steam")
    assert config.local_steam_paths() == ["/opt/steam"]


def test_job_roundtrip(fake_home):
    assert job.load() is None
    j = job.Job("receive", "pc", "/lib", [job.JobGame("1", "g", "g", "/src", stashed_manifest="x")])
    job.save(j)
    loaded = job.load()
    assert loaded == j and loaded.unfinished == j.games
    loaded.games[0].status = job.DONE
    assert loaded.unfinished == []
    job.clear()
    assert job.load() is None


def test_distro():
    arch = distro.parse_os_release('NAME="CachyOS"\nID=cachyos\nID_LIKE=arch\n')
    assert arch.family == "arch"
    assert distro.install_command(arch, "rsync") == "sudo pacman -S --needed rsync"
    ub = distro.parse_os_release("ID=ubuntu\nID_LIKE=debian\n")
    assert distro.install_command(ub, "sshd", "rsync") == "sudo apt install -y openssh-server rsync"
    assert distro.sshd_service(ub) == "ssh"
    assert distro.parse_os_release("ID=steamos\nID_LIKE=arch\n").family == "steamos"
    assert distro.install_command(distro.parse_os_release("ID=gentoo"), "rsync") is None


def test_errors():
    assert errors.explain("rsync: write failed: No space left on device (28)", target="/mnt") == "not enough disk space on /mnt."
    assert "can't log in to deck" in errors.explain("deck@1.2.3.4: Permission denied (publickey,password).", pc="deck")
    msg = errors.explain("weird Failure Here")
    assert msg == msg.lower() and "weird failure here" in msg
    assert errors.is_disk_full("No space left on device")
