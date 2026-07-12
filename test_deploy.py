"""Tests for handlers/deploy.py — VPS deployment logic.

The deployment runs real shell commands over SSH, so we mock paramiko's
SSHClient/SFTP, record every command, and assert the deploy sequence is
correct. The deploy module only needs `is_owner` and `load_env` from the
project, which we stub locally — so this test does NOT import the full bot
stack (aiogram/pyrogram/etc.).

Run:  python -m pytest test_deploy.py -v
Deps: pip install paramiko pytest
"""

import os
import sys
import types

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# --------------------------------------------------------------------------- #
# Minimal stubs for the project modules deploy.py imports, so we don't pull in
# the entire bot (aiogram / pyrogram / config which requires a live .env).
# deploy.py imports:
#   config (settings), utils.logger, utils.permissions.is_owner,
#   utils.env_utils.load_env
# We register these as packages so `handlers/__init__.py`'s transitive imports
# (from utils.permissions import is_owner) resolve against the stubs.
# --------------------------------------------------------------------------- #
import types

# --- config package ---
_config_pkg = types.ModuleType("config")
_config_pkg.__path__ = []  # mark as package
_config_pkg.settings = types.SimpleNamespace(OWNER_ID=8271315461, MONGO_URI="mongodb://localhost:27017/broadcast_bot")
sys.modules["config"] = _config_pkg

# --- utils package + submodules ---
# In the real code `from utils import logger` imports a logging.Logger object,
# so utils.logger must BE that object (not a module).
_utils_pkg = types.ModuleType("utils")
_utils_pkg.__path__ = []
_utils_pkg.logger = types.SimpleNamespace(info=print, warning=print, error=print, exception=print)
sys.modules["utils"] = _utils_pkg
# Register the submodule name too, so `from utils import logger` and the
# `utils.logger` attribute both resolve to the same object.
sys.modules["utils.logger"] = _utils_pkg.logger

_utils_perms = types.ModuleType("utils.permissions")
_utils_perms.is_owner = lambda uid: uid == 8271315461
_utils_perms.is_owner_or_assistant = lambda uid: uid == 8271315461
sys.modules["utils.permissions"] = _utils_perms

_utils_env = types.ModuleType("utils.env_utils")
_utils_env.ENV_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
_utils_env.load_env = lambda: {"BOT_TOKEN": "faketoken", "OWNER_ID": "8271315461"}
_utils_env.save_env = lambda d: None
_utils_env.add_session_string = lambda *a, **k: ""
sys.modules["utils.env_utils"] = _utils_env

import importlib.util

# Load deploy.py directly WITHOUT triggering handlers/__init__.py (which would
# pull in the entire bot: aiogram/pyrogram/etc.). Its own imports (config,
# utils.*) are satisfied by the stubs we registered above.
_deploy_path = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "handlers", "deploy.py"
)
_spec = importlib.util.spec_from_file_location("handlers.deploy", _deploy_path)
deploy = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(deploy)


# --------------------------------------------------------------------------- #
# Mocks
# --------------------------------------------------------------------------- #
class FakeChannel:
    def recv_exit_status(self):
        return 0


class FakeFile:
    def __init__(self, buf=None):
        self._buf = buf if buf is not None else []

    def write(self, data):
        self._buf.append(data)

    def flush(self):
        pass

    def read(self):
        return "".join(self._buf).encode()

    def readline(self):
        return ""

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeSFTP:
    def __init__(self, store):
        self.store = store

    def put(self, local, remote):
        with open(local) as f:
            self.store[remote] = f.read()

    def open(self, path, mode="r"):
        self.store.setdefault("_opened", {})
        f = FakeFile()
        self.store["_opened"][path] = f
        self.store[path] = f
        return f

    def close(self):
        pass


class FakeSSHClient:
    def __init__(self):
        self.execs = []
        self.sftp_store = {}
        self.closed = False
        self._connect_args = None

    def set_missing_host_key_policy(self, policy):
        pass

    def connect(self, *args, **kwargs):
        self._connect_args = (args, kwargs)

    def exec_command(self, command, get_pty=False):
        self.execs.append(command)
        stdin = FakeFile()
        stdout = FakeFile([""])
        stdout.channel = FakeChannel()
        stderr = FakeFile()
        return stdin, stdout, stderr

    def open_sftp(self):
        return FakeSFTP(self.sftp_store)

    def close(self):
        self.closed = True


# --------------------------------------------------------------------------- #
# Tests
# --------------------------------------------------------------------------- #
def test_looks_like_host():
    assert deploy._looks_like_host("203.0.113.10")
    assert deploy._looks_like_host("example.com")
    assert not deploy._looks_like_host("")
    assert not deploy._looks_like_host("bad ip with space")
    assert not deploy._looks_like_host("a" * 300)


def test_systemd_unit_content():
    unit = deploy._systemd_unit("deployuser")
    assert "[Unit]" in unit
    assert "ExecStart=/opt/broadcast2.0/.venv/bin/python main.py" in unit
    assert "User=deployuser" in unit
    assert "WantedBy=multi-user.target" in unit


def test_deploy_to_vps_happy_path(monkeypatch):
    fake = FakeSSHClient()
    # deploy_to_vps constructs paramiko.SSHClient() internally — swap it for our fake.
    import paramiko
    monkeypatch.setattr(paramiko, "SSHClient", lambda: fake)
    summary = deploy.deploy_to_vps("203.0.113.10", "root", "secret")
    joined = "\n".join(fake.execs)
    assert "apt-get update" in joined
    assert "git clone https://github.com/nishkarshk212/broadcast2.0.git /opt/broadcast2.0" in joined
    assert "python3 -m venv .venv" in joined
    assert "pip install -r requirements.txt" in joined
    assert f"cp /tmp/broadcast2.0.service /etc/systemd/system/{deploy.SERVICE_NAME}.service" in joined
    assert f"systemctl daemon-reload && systemctl enable --now {deploy.SERVICE_NAME}" in joined
    assert fake.closed is True
    assert "systemd service installed" in summary


def test_deploy_to_vps_non_root_prefixes_sudo(monkeypatch):
    fake = FakeSSHClient()
    import paramiko
    monkeypatch.setattr(paramiko, "SSHClient", lambda: fake)
    deploy.deploy_to_vps("203.0.113.10", "deployuser", "secret")
    joined = "\n".join(fake.execs)
    assert "sudo -S bash -c" in joined
    assert any("mkdir -p /opt/broadcast2.0" in c for c in fake.execs)


def test_upload_env_writes_dotenv(tmp_path):
    fake = FakeSSHClient()
    deploy.INSTALL_DIR = "/opt/broadcast2.0"
    # Override load_env to return a controlled .env payload
    orig_load = deploy.load_env
    deploy.load_env = lambda: {"BOT_TOKEN": "xyz"}
    try:
        deploy._upload_env(fake, "secret", True)
    finally:
        deploy.load_env = orig_load
    uploaded = fake.sftp_store["/opt/broadcast2.0/.env"].read().decode()
    assert "BOT_TOKEN=xyz" in uploaded
    assert "OWNER_ID=8271315461" in uploaded
    assert "MONGO_URI=mongodb://localhost:27017/broadcast_bot" in uploaded


if __name__ == "__main__":
    import pytest
    raise SystemExit(pytest.main([__file__, "-v"]))
