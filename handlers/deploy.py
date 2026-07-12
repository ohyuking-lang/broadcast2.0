"""Deploy broadcast2.0 to a remote VPS over SSH.

Owner-only command: /deploy
Flow:
  1. Collect VPS IP, SSH username and password via a short FSM.
  2. Connect over SSH (password auth).
  3. Install system deps, clone/update the repo, create a venv, install deps.
  4. Upload the controller's .env (BOT_TOKEN, OWNER_ID, MONGO_URI, ...).
  5. Install & start MongoDB (best effort).
  6. Install a systemd service and start the bot.

Note: AutoAddPolicy is used so first-time connections to a fresh VPS are not
blocked on host-key verification. This is acceptable for an owner-operated
deployment tool, but only run it against VPS you control.
"""

import asyncio
import io
import os
import shlex
import tempfile
from typing import List

import paramiko
from aiogram import Router, types
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup

from config import settings
from utils import logger
from utils.permissions import is_owner
from utils.env_utils import load_env


REPO_URL = "https://github.com/nishkarshk212/broadcast2.0.git"
INSTALL_DIR = "/opt/broadcast2.0"
SERVICE_NAME = "broadcast2.0"

router = Router()


class DeployStates(StatesGroup):
    waiting_for_ip = State()
    waiting_for_username = State()
    waiting_for_password = State()


@router.message(Command("deploy"))
async def cmd_deploy(message: types.Message, state: FSMContext):
    if not is_owner(message.from_user.id):
        await message.answer("⛔ This command is owner-only.")
        return
    await state.set_state(DeployStates.waiting_for_ip)
    await message.answer(
        "🚀 <b>VPS Deployment</b>\n\n"
        "Step 1/3 — Send the VPS IP address (e.g. <code>203.0.113.10</code>):",
        parse_mode="HTML",
    )


@router.message(DeployStates.waiting_for_ip)
async def process_ip(message: types.Message, state: FSMContext):
    ip = (message.text or "").strip()
    if not _looks_like_host(ip):
        await message.answer("❌ That doesn't look like a valid IP/host. Send it again:")
        return
    await state.update_data(ip=ip)
    await state.set_state(DeployStates.waiting_for_username)
    await message.answer("Step 2/3 — Send the SSH username (e.g. <code>root</code>):", parse_mode="HTML")


@router.message(DeployStates.waiting_for_username)
async def process_username(message: types.Message, state: FSMContext):
    username = (message.text or "").strip()
    if not username:
        await message.answer("❌ Username cannot be empty. Send it again:")
        return
    await state.update_data(username=username)
    await state.set_state(DeployStates.waiting_for_password)
    await message.answer("Step 3/3 — Send the SSH password:")


@router.message(DeployStates.waiting_for_password)
async def process_password(message: types.Message, state: FSMContext):
    password = (message.text or "").strip()
    data = await state.get_data()
    ip = data["ip"]
    username = data["username"]
    await state.clear()

    await message.answer(f"🔌 Connecting to <code>{username}@{ip}</code> ...", parse_mode="HTML")
    try:
        summary = await asyncio.to_thread(
            deploy_to_vps, ip, username, password
        )
        await message.answer(
            f"✅ <b>Deployment finished!</b>\n\n<pre>{_escape(summary)}</pre>",
            parse_mode="HTML",
        )
    except Exception as e:  # noqa: BLE001 - report any failure to the owner
        logger.exception("VPS deployment failed for %s@%s", username, ip)
        await message.answer(
            f"❌ <b>Deployment failed:</b>\n<pre>{_escape(str(e))}</pre>",
            parse_mode="HTML",
        )


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def _looks_like_host(value: str) -> bool:
    """Very loose validation: non-empty, no whitespace, no obvious junk."""
    if not value or " " in value or "\n" in value:
        return False
    return len(value) <= 253


def _escape(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _systemd_unit(run_user: str) -> str:
    return (
        "[Unit]\n"
        "Description=Broadcast2.0 Telegram Bot\n"
        "After=network.target\n\n"
        "[Service]\n"
        f"User={run_user}\n"
        "WorkingDirectory=/opt/broadcast2.0\n"
        "ExecStart=/opt/broadcast2.0/.venv/bin/python main.py\n"
        "Restart=always\n"
        "RestartSec=5\n\n"
        "[Install]\n"
        "WantedBy=multi-user.target\n"
    )


def deploy_to_vps(ip: str, username: str, password: str) -> str:
    """Connect to a VPS and deploy the bot. Returns a human-readable log."""
    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    client.connect(ip, username=username, password=password, timeout=30, look_for_keys=False, allow_agent=False)

    try:
        is_root = username == "root"
        log: List[str] = []

        def run(cmd: str, sensitive: bool = False) -> str:
            full = cmd if is_root else f"sudo -S bash -c {shlex.quote(cmd)}"
            logger.info("[vps] $ %s", cmd if not sensitive else cmd.split(" ", 1)[0] + " ******")
            stdin, stdout, stderr = client.exec_command(full, get_pty=not is_root)
            if not is_root:
                stdin.write(password + "\n")
                stdin.flush()
            out = stdout.read().decode(errors="replace")
            err = stderr.read().decode(errors="replace")
            code = stdout.channel.recv_exit_status()
            if out.strip():
                log.append(out.strip())
            if code != 0:
                if err.strip():
                    log.append("ERR: " + err.strip())
                raise RuntimeError(f"Command failed (exit {code}): {cmd}\n{err}")
            return out

        # Ensure the install dir is owned by the connecting user (non-root).
        if not is_root:
            client.exec_command(f"sudo -S bash -c {shlex.quote(f'mkdir -p {INSTALL_DIR} && chown -R {username}:{username} {INSTALL_DIR}')}", get_pty=True)[0].write(password + "\n")

        run("apt-get update -y")
        run("DEBIAN_FRONTEND=noninteractive apt-get install -y python3 python3-venv python3-pip git curl")

        # Clone or update the repo.
        run(f"test -d {INSTALL_DIR} || git clone {REPO_URL} {INSTALL_DIR}")
        run(f"cd {INSTALL_DIR} && git pull --ff-only")

        # venv + Python deps.
        run(f"cd {INSTALL_DIR} && python3 -m venv .venv && . .venv/bin/activate && pip install --upgrade pip && pip install -r requirements.txt")

        # Upload .env from the controller.
        _upload_env(client, password, is_root)
        log.append("Uploaded .env")

        # MongoDB (best effort — bot needs it to run).
        try:
            run("DEBIAN_FRONTEND=noninteractive apt-get install -y mongodb || DEBIAN_FRONTEND=noninteractive apt-get install -y mongodb-org")
            run("systemctl enable --now mongodb || systemctl enable --now mongod || service mongodb start || service mongod start || true")
            log.append("MongoDB installed/started (best effort)")
        except Exception as e:  # noqa: BLE001
            log.append(f"MongoDB setup skipped: {e}")

        # systemd service.
        unit = _systemd_unit("root" if is_root else username)
        with tempfile.NamedTemporaryFile("w", delete=False, suffix=".service") as tf:
            tf.write(unit)
            tmp_path = tf.name
        tmp_remote = "/tmp/broadcast2.0.service"
        sftp = client.open_sftp()
        sftp.put(tmp_path, tmp_remote)
        sftp.close()
        os.unlink(tmp_path)
        run(f"cp {tmp_remote} /etc/systemd/system/{SERVICE_NAME}.service && rm -f {tmp_remote}")
        run(f"systemctl daemon-reload && systemctl enable --now {SERVICE_NAME}")
        log.append("systemd service installed and started")

        return "\n".join(log) or "Deployment completed with no output."
    finally:
        client.close()


def _upload_env(client: paramiko.SSHClient, password: str, is_root: bool) -> None:
    env = load_env()
    if not env.get("OWNER_ID"):
        env["OWNER_ID"] = str(getattr(settings, "OWNER_ID", ""))
    if not env.get("MONGO_URI"):
        env["MONGO_URI"] = "mongodb://localhost:27017/broadcast_bot"
    if not env.get("BOT_TOKEN"):
        logger.warning("BOT_TOKEN missing from local .env — the deployed bot will not start until it is set")

    content = "\n".join(f"{k}={v}" for k, v in env.items()) + "\n"
    sftp = client.open_sftp()
    with sftp.open(f"{INSTALL_DIR}/.env", "w") as f:
        f.write(content)
    sftp.close()
