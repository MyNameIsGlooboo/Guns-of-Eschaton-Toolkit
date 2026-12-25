"""Live cheats: put UE4SS and the toolkit's script mod into the game folder, and remove them again.

The install manifest lists every file the toolkit wrote and its hash. Only those
are ever removed or replaced. Files someone else put there are left alone.
"""
import functools
import hashlib
import json
import os
import shutil
import sys
import time
import zipfile

from . import core, files
from .savegame import SaveError

ROOT = getattr(sys, "_MEIPASS", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
UE4SS_ZIP = os.path.join(ROOT, "vendor", "UE4SS_v3.0.1-1176-g1ba38db4.zip")
UE4SS_SHA256 = "E615EE7A2C24344EA5AEEF85183D6CFD550F4F6352225976679F9FEFFFD0B9A5"
MOD_NAME = "GoeCheats"
MOD_SCRIPT = os.path.join(ROOT, "goe", "cheatmod", "Scripts", "main.lua")
MANIFEST = os.path.join(core.APP_DIR, "cheats-install.json")
# key -> (label, numpad key, what it does)
SWITCHES = {
    "god": ("God mode", "1", "Health stays full and bleeding, plague, fear and burning clear at once."),
    "stamina": ("Endless stamina", "2", "Stamina never runs out."),
    "powder": ("Endless powder", "3", "Powder never runs out."),
    "items": ("Endless bullets and consumables", "4", "Used bullets, consumables and throwables come back."),
    "speed": ("Fast hero", "5", "Movement, attacks and reloads run 35% faster."),
    "memory": ("Memory x5", "6", "Earn five times as much Memory."),
    "carry": ("No weight limit", "7", "Carry as much as you like."),
    "loot": ("Better loot chance x5", "8", "Raises the loot chance multiplier."),
    "fly": ("Flying", "+", "Hold Space to go up and C to go down. Switching it off sets you on the ground."),
}


SCRIPT_REL = f"ue4ss/Mods/{MOD_NAME}/Scripts/main.lua"
# Files a user may edit: kept when they exist.
CONFIG = ("ue4ss/Mods/mods.txt", "ue4ss/Mods/mods.json", "ue4ss/UE4SS-settings.ini")
GENERATED = ("ue4ss/UE4SS.log", "ue4ss/imgui.ini")  # written by UE4SS while it runs


def win64_dir(game_dir):
    return os.path.join(game_dir, "DG", "Binaries", "Win64") if core.is_game_dir(game_dir) else None


def mod_dir(win64):
    return os.path.join(win64, "ue4ss", "Mods", MOD_NAME)


def _path(win64, rel):
    return os.path.join(win64, *rel.split("/"))


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _file_sha(path):
    with open(path, "rb") as f:
        return _sha(f.read())


def _payload():
    """Every file an install writes: {path relative to Win64: content}."""
    with open(UE4SS_ZIP, "rb") as f:
        if hashlib.sha256(f.read()).hexdigest().upper() != UE4SS_SHA256:
            raise SaveError("The bundled UE4SS file is damaged.")
    with zipfile.ZipFile(UE4SS_ZIP) as z:
        out = {i.filename: z.read(i) for i in z.infolist() if not i.is_dir()}
    out["ue4ss/Mods/mods.txt"] = f"{MOD_NAME} : 1\r\n".encode()
    entry = [{"mod_name": MOD_NAME, "mod_enabled": True}]
    out["ue4ss/Mods/mods.json"] = json.dumps(entry, indent=4).replace("\n", "\r\n").encode()
    with open(MOD_SCRIPT, "rb") as f:
        out[SCRIPT_REL] = f.read()
    return out


@functools.lru_cache(maxsize=None)
def _shipped():
    # Manifests from 0.3.0 and earlier name only the folder, and were made from the
    # 1176 UE4SS zip. Before upgrading UE4SS, write that zip's hashes down here.
    return {rel: _sha(data) for rel, data in _payload().items()}


def _manifest():
    m = core._load_json(MANIFEST, {})
    return m if isinstance(m.get("win64"), str) else {}


def _same(a, b):
    return os.path.normcase(os.path.normpath(a)) == os.path.normcase(os.path.normpath(b))


def installed(game_dir):
    """Did the toolkit install into this folder? Says nothing about missing files."""
    w, m = win64_dir(game_dir), _manifest()
    return bool(w and m and _same(m["win64"], w))


def healthy(win64):
    needed = ("dwmapi.dll", "ue4ss/UE4SS.dll", "ue4ss/Mods/mods.txt", SCRIPT_REL)
    return all(os.path.isfile(_path(win64, rel)) for rel in needed)


def _owned_files(m):
    """{path: hashes the toolkit may have written there}."""
    listed = m.get("files")
    if not isinstance(listed, dict):
        return {rel: (digest,) for rel, digest in _shipped().items()}
    previous = m.get("previous")  # an update that did not finish
    previous = previous if isinstance(previous, dict) else {}

    def ours(rel):  # never follow a damaged manifest outside UE4SS
        return rel == "dwmapi.dll" or (rel.startswith("ue4ss/") and ".." not in rel.split("/"))

    return {rel: (digest, previous.get(rel)) for rel, digest in listed.items() if ours(rel)}


def _elsewhere(win64):
    """Another folder that still holds the toolkit's install."""
    m = _manifest()
    if m and not (win64 and _same(m["win64"], win64)):
        if any(os.path.isfile(_path(m["win64"], rel)) for rel in ("dwmapi.dll", "ue4ss/UE4SS.dll")):
            return m["win64"]
    return None


def update_available(game_dir):
    w = win64_dir(game_dir)
    try:
        with open(_path(w, SCRIPT_REL), "rb") as old, open(MOD_SCRIPT, "rb") as new:
            return old.read().replace(b"\r\n", b"\n") != new.read().replace(b"\r\n", b"\n")
    except (OSError, TypeError):
        return False


def install(game_dir):
    """Install, repair or update."""
    w = win64_dir(game_dir)
    if not w:
        raise SaveError("Game folder not found.")
    if core.game_running():
        raise SaveError("Quit the game first.")
    mine = installed(game_dir)
    if not mine:
        other = _elsewhere(w)
        if other:
            raise SaveError(f"Cheats are still installed in {other}. Uninstall them first.")
        if any(os.path.exists(os.path.join(w, n)) for n in ("dwmapi.dll", "UE4SS.dll", "ue4ss")):
            raise SaveError("Another dwmapi.dll or UE4SS is already in the game folder. It was left alone. "
                            "If it is left over from an uninstall, move it away first.")
    payload = _payload()
    before = _owned_files(_manifest()) if mine else {}
    writes = {}
    for rel, data in payload.items():
        path = _path(w, rel)
        if os.path.isfile(path):
            if rel in CONFIG:
                continue
            current = _file_sha(path)
            if current == _sha(data):
                continue
            if rel != SCRIPT_REL and current not in before.get(rel, ()):
                raise SaveError(f"{rel} in the game folder was changed by something else. It was left alone.")
        writes[rel] = data
    # Record ownership first, so a failed install can still be removed.
    manifest = {"win64": w, "files": {rel: _sha(data) for rel, data in payload.items()}}
    old = {rel: _file_sha(_path(w, rel)) for rel in writes if os.path.isfile(_path(w, rel))}
    core._save_json(MANIFEST, {**manifest, "previous": old} if old else manifest)
    for rel, data in writes.items():
        files.write_atomic(_path(w, rel), data)
    if old:
        core._save_json(MANIFEST, manifest)


def uninstall(game_dir):
    """Remove the toolkit's files. Returns the files left behind, relative to Win64."""
    if core.game_running():
        raise SaveError("Quit the game first.")
    m = _manifest()
    w = m.get("win64")
    if not w or not os.path.normcase(os.path.normpath(w)).endswith(os.path.normcase(r"DG\Binaries\Win64")):
        raise SaveError("The toolkit didn't install cheats, so nothing was removed.")
    owned = _owned_files(m)
    failed = []

    def remove(rel):
        try:
            files.retry(lambda: os.remove(_path(w, rel)))
        except FileNotFoundError:
            pass
        except OSError:
            failed.append(rel)

    def ours(rel):
        path = _path(w, rel)
        try:
            return os.path.isfile(path) and (rel == SCRIPT_REL or _file_sha(path) in owned[rel])
        except OSError:
            failed.append(rel)
            return False

    # The loader goes first: without it, whatever stays behind does nothing.
    if "dwmapi.dll" in owned and ours("dwmapi.dll"):
        remove("dwmapi.dll")
    if failed:
        raise SaveError("dwmapi.dll is in use, so nothing was removed. Quit the game and try again.")
    for rel in owned:
        if rel not in CONFIG and rel != "dwmapi.dll" and ours(rel):
            remove(rel)
    mod = mod_dir(w)
    if os.path.isdir(mod):  # the toolkit's own folder, including what the mod wrote
        try:
            files.retry(lambda: shutil.rmtree(mod))
        except OSError:
            failed.append(f"ue4ss/Mods/{MOD_NAME}")
    def present():
        out = []
        for folder, _, names in os.walk(os.path.join(w, "ue4ss")):
            out += [os.path.relpath(os.path.join(folder, n), w).replace(os.sep, "/") for n in names]
        return out

    foreign = any(rel not in CONFIG + GENERATED and rel not in failed for rel in present())
    if not foreign:  # otherwise the log and settings may belong to whoever else is there
        for rel in GENERATED:
            remove(rel)
    for rel in CONFIG:
        if rel in owned and (not foreign or ours(rel)):
            remove(rel)
    # Empty folders the toolkit made, deepest first.
    made = {os.path.dirname(_path(w, rel)) for rel in owned}
    made |= {mod, os.path.join(mod, "Scripts")}
    for folder in list(made):
        while len(folder) > len(w):
            made.add(folder)
            folder = os.path.dirname(folder)
    for folder in sorted(made - {w}, key=len, reverse=True):
        try:
            os.rmdir(folder)
        except OSError:
            pass  # not empty, or already gone
    if failed:
        raise SaveError("Could not remove: " + ", ".join(sorted(set(failed))) + ". Close what uses them and try again.")
    left = present()
    if os.path.isfile(_path(w, "dwmapi.dll")):
        left.append("dwmapi.dll")
    files.retry(lambda: os.remove(MANIFEST))
    return left


def status(game_dir):
    w = win64_dir(game_dir)
    mine = installed(game_dir)
    out = {"gameFound": bool(w), "installed": mine, "healthy": mine and healthy(w), "elsewhere": _elsewhere(w),
           "connected": False, "hero": False, "on": [], "memory": None, "message": "", "graphicsFailed": []}
    if not mine:
        return out
    try:
        with open(os.path.join(mod_dir(w), "status.txt"), encoding="utf-8", errors="replace") as f:
            data = dict(line.split("=", 1) for line in f.read().splitlines() if "=" in line)
        if time.time() - float(data["time"]) > 5:  # the game stopped or is loading
            return out
    except (OSError, KeyError, ValueError):
        return out
    out.update(connected=True, hero=data.get("hero") == "1", on=[k for k in data.get("on", "").split(",") if k],
               memory=data.get("memory") or None, message=data.get("message", ""),
               graphicsFailed=[n for n in data.get("graphics", "").split(",") if n])
    return out


WINDOW_METHODS = ("fill", "toggle", "console", "full1080", "fullnative")


def send(game_dir, command, arg=""):
    """Queue one command for the running game."""
    if command == "set":
        key, _, value = arg.partition("=")
        if key not in SWITCHES or value not in ("0", "1"):
            raise SaveError("Unknown cheat.")
    elif command == "memory":
        arg = str(int(arg))
    elif command == "window":
        if arg not in WINDOW_METHODS:
            raise SaveError("Unknown window repair.")
    elif command not in ("heal", "off", "mark", "back", "bar"):
        raise SaveError("Unknown cheat.")
    if not status(game_dir)["connected"]:
        raise SaveError("The game isn't connected. Start it and load your save.")
    with open(os.path.join(mod_dir(win64_dir(game_dir)), "commands.txt"), "a", encoding="utf-8") as f:
        f.write(f"{time.time_ns() // 1_000_000}\t{command}\t{arg}\n")
