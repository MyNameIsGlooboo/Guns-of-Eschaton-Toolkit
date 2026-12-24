"""Paths, settings, game detection, item catalog and backups."""
import datetime
import glob
import json
import os
import re
import shutil

import psutil

from . import files, gvas
from .savegame import Slot, SaveError

LOCAL = os.environ.get("LOCALAPPDATA", os.path.expanduser("~"))
APP_DIR = os.environ.get("GOE_APP_DIR") or os.path.join(LOCAL, "GunsOfEschatonToolkit")
SAVE_DIR = os.environ.get("GOE_SAVE_DIR") or os.path.join(LOCAL, "DG", "Saved", "SaveGames")
BACKUP_DIR = os.path.join(APP_DIR, "backups")
SETTINGS_FILE = os.path.join(APP_DIR, "settings.json")
CATALOG_FILE = os.path.join(APP_DIR, "catalog.json")
GAME_FOLDER = "Guns of Eschaton"
# Exact names: a prefix match would also find this toolkit's own exe.
GAME_PROCESSES = {"gunsofeschaton.exe", "gunsofeschaton-win64-shipping.exe"}
MAX_AUTO_BACKUPS = 30


def _load_json(path, default):
    """The file's content, or `default` if it is unreadable or of another type."""
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return default
    return data if isinstance(data, type(default)) else default


def _save_json(path, data):
    files.write_atomic(path, json.dumps(data, indent=1).encode("utf-8"))


def load_settings():
    return _load_json(SETTINGS_FILE, {})


def save_settings(s):
    _save_json(SETTINGS_FILE, s)


def game_running():
    if os.environ.get("GOE_IGNORE_GAME") == "1":  # developer testing on copied saves
        return False
    for p in psutil.process_iter(["name"]):
        try:
            if (p.info["name"] or "").lower() in GAME_PROCESSES:
                return True
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass
    return False


def is_game_dir(path):
    return isinstance(path, str) and bool(path) and os.path.isfile(os.path.join(path, "DG", "Content", "Paks", "pakchunk0-Windows.utoc"))


def game_root(path):
    """The game folder that is `path` or one of its parents, or None. For exe paths."""
    while isinstance(path, str) and os.path.dirname(path) != path:
        if is_game_dir(path):
            return path
        path = os.path.dirname(path)
    return None


def _from_process():
    for p in psutil.process_iter(["name"]):
        try:
            if (p.info["name"] or "").lower() in GAME_PROCESSES:
                yield p.exe()
        except (psutil.Error, OSError):
            pass


def _registry(hive, key):
    """(values of `key`, names of its subkeys); empty if it does not exist."""
    values, children = {}, []
    try:
        import winreg
        with winreg.OpenKey(getattr(winreg, hive), key) as k:
            subkeys, count, _ = winreg.QueryInfoKey(k)
            for i in range(count):
                name, value, _ = winreg.EnumValue(k, i)
                values[name] = value
            children = [winreg.EnumKey(k, i) for i in range(subkeys)]
    except (ImportError, OSError):
        pass
    return values, children


def _from_windows():
    """Paths Windows itself remembers: games that have run, and installed programs."""
    store = r"System\GameConfigStore\Children"
    for child in _registry("HKEY_CURRENT_USER", store)[1]:
        path = _registry("HKEY_CURRENT_USER", store + "\\" + child)[0].get("MatchedExeFullPath")
        if path and "eschaton" in str(path).lower():
            yield str(path)
    for hive in ("HKEY_CURRENT_USER", "HKEY_LOCAL_MACHINE"):
        for base in (r"Software\Microsoft\Windows\CurrentVersion\Uninstall",
                     r"Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"):
            for child in _registry(hive, base)[1]:
                values = _registry(hive, base + "\\" + child)[0]
                if "eschaton" in str(values.get("DisplayName", "")).lower() and values.get("InstallLocation"):
                    yield str(values["InstallLocation"]).strip('"').rstrip("\\")


def _steam_manifests(steamapps):
    """Steam notes each installed game's folder name, which need not be the game's title."""
    for manifest in glob.glob(os.path.join(glob.escape(steamapps), "appmanifest_*.acf")):
        try:
            with open(manifest, encoding="utf-8", errors="replace") as f:
                text = f.read()
        except OSError:
            continue
        name, folder = (re.search(rf'"{key}"\s+"([^"]+)"', text) for key in ("name", "installdir"))
        if name and folder and "gunsofeschaton" in re.sub(r"[^a-z]", "", name.group(1).lower()):
            yield os.path.join(steamapps, "common", folder.group(1))


def _from_steam():
    roots = [_registry("HKEY_CURRENT_USER", r"Software\Valve\Steam")[0].get("SteamPath"),
             _registry("HKEY_LOCAL_MACHINE", r"Software\WOW6432Node\Valve\Steam")[0].get("InstallPath")]
    for steam in [r for r in roots if r]:
        libraries = [steam]
        try:
            with open(os.path.join(steam, "steamapps", "libraryfolders.vdf"), encoding="utf-8") as f:
                libraries += [m.replace("\\\\", "\\") for m in re.findall(r'"path"\s+"([^"]+)"', f.read())]
        except (OSError, ValueError):
            pass
        for library in libraries:
            yield os.path.join(library, "steamapps", "common", GAME_FOLDER)
            yield from _steam_manifests(os.path.join(library, "steamapps"))


def _folders(path):
    try:
        with os.scandir(path) as entries:
            return [e.path for e in entries if e.is_dir() and not e.name.startswith(("$", "."))]
    except OSError:
        return []


def _named_like_game(path):
    """Guns of Eschaton, Guns.of.Eschaton.v1.0, GunsOfEschaton..."""
    return "gunsofeschaton" in re.sub(r"[^a-z]", "", os.path.basename(path).lower())


def search(root):
    """Folders named like the game, up to three levels under `root`. Never a whole-disk walk."""
    skip = {"windows", "programdata", "users", "system volume information", "recovery", "perflogs"}
    level = [root]
    for depth in range(3):
        below = []
        for folder in level:
            for sub in _folders(folder):
                if _named_like_game(sub):
                    yield sub
                    yield os.path.join(sub, GAME_FOLDER)  # an archive unpacked into its own folder
                elif os.path.basename(sub).lower() not in skip:
                    # below the second level only known library layouts are worth opening
                    if depth == 0 or re.search(r"(?i)games?|steam|epic|library|^common$|^program files", sub[len(root):]):
                        below.append(sub)
        level = below


def _from_drives():
    drives = [d.mountpoint for d in psutil.disk_partitions() if "cdrom" not in d.opts and "remote" not in d.opts]
    home = os.path.expanduser("~")
    for root in drives + [os.path.join(home, name) for name in ("Desktop", "Downloads", "Games")]:
        yield from search(root)


def find_game():
    """The saved folder, else the cheapest source that knows: the running game, Windows, Steam, the disks.

    What is found is saved, so the next start does not search again.
    """
    saved = load_settings().get("gameDir")
    if is_game_dir(saved):
        return saved
    for source in (_from_process, _from_windows, _from_steam, _from_drives):
        for path in source():
            found = game_root(path)
            if found:
                found = os.path.normpath(found)
                save_settings({**load_settings(), "gameDir": found})
                return found
    return None


def _saved_at(preview):
    """The time the game shows for a save: SaveTime inside the preview, not the file's date."""
    try:
        with open(preview, "rb") as f:
            ticks = int.from_bytes(gvas.SaveFile(f.read()).props.prop("SaveTime").value, "little")
        return datetime.datetime(1, 1, 1) + datetime.timedelta(microseconds=ticks // 10)
    except (OSError, gvas.GvasError, AttributeError, TypeError, OverflowError):
        return None


def list_slots():
    out = []
    for path in glob.glob(os.path.join(SAVE_DIR, "SaveGame_*_World.sav")):
        m = re.fullmatch(r"SaveGame_(\d+)_World\.sav", os.path.basename(path))
        if m:
            when = datetime.datetime.fromtimestamp(os.path.getmtime(path))
            slot = int(m.group(1))
            preview = os.path.join(SAVE_DIR, f"SaveGame_{slot}.sav")
            when = _saved_at(preview) or when  # a copied or restored file has a newer date
            stamp = [os.stat(p).st_mtime_ns for p in (path, preview) if os.path.isfile(p)]
            out.append({"slot": slot, "modified": when.strftime("%Y-%m-%d %H:%M"),
                        "stamp": "-".join(map(str, stamp))})
    return sorted(out, key=lambda s: s["slot"])


_scanned = {}  # world save path -> modification time already in the catalog


def build_catalog():
    """Every item any of the player's saves has ever listed: {id: [table, row]}.

    Kept between runs, so items stay addable after a save is deleted.
    """
    catalog = {k: v for k, v in _load_json(CATALOG_FILE, {}).items()
               if isinstance(v, list) and len(v) == 2 and all(isinstance(x, str) for x in v)}
    before = len(catalog)
    for s in list_slots():
        path = os.path.join(SAVE_DIR, f"SaveGame_{s['slot']}_World.sav")
        try:
            stamp = os.path.getmtime(path)
            if _scanned.get(path) == stamp and catalog:
                continue
            for item in Slot(SAVE_DIR, s["slot"]).items:
                catalog.setdefault(item.id, [item.table, item.row])
            _scanned[path] = stamp
        except (SaveError, OSError, ValueError):
            pass
    if len(catalog) != before:
        _save_json(CATALOG_FILE, catalog)
    return catalog


def remember(items):
    """Add items read from the game itself to the catalog, so they can be added to a save."""
    catalog = build_catalog()
    have = {k.lower() for k in catalog}  # the game's row names ignore case
    new = {k: v for k, v in items.items() if k.lower() not in have}
    if new:
        catalog.update(new)
        _save_json(CATALOG_FILE, catalog)
    return catalog


# ------------------------------------------------------------------ backups
def _slot_files(slot):
    return (f"SaveGame_{int(slot)}.sav", f"SaveGame_{int(slot)}_World.sav")


def _stamps(paths):
    return [(os.stat(p).st_mtime_ns, os.stat(p).st_size) if os.path.isfile(p) else None for p in paths]


def _prune():
    """Keep the newest automatic backups, and the first one of every slot."""
    autos = sorted(glob.glob(os.path.join(BACKUP_DIR, "*_auto")))
    first = {}
    for folder in autos:
        m = re.search(r"_slot(\d+)_auto$", folder)
        if m:
            first.setdefault(m.group(1), folder)
    for old in autos[:-MAX_AUTO_BACKUPS]:
        if old not in first.values():
            shutil.rmtree(old, ignore_errors=True)


def backup(slot, reason="auto"):
    names = _slot_files(slot)
    sources = [os.path.join(SAVE_DIR, n) for n in names]
    # before a restore, keep whatever is there, even a lone preview
    needed = sources if reason.startswith("before_") else sources[1:]
    if not any(os.path.isfile(p) for p in needed):
        raise SaveError("This slot has no save to back up.")
    while True:  # Windows' clock can give two quick backups the same time
        stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        folder = os.path.join(BACKUP_DIR, f"{stamp}_slot{int(slot)}_{reason}")
        if not os.path.exists(folder):
            break
    partial = folder + ".partial"
    try:
        for _ in range(3):
            shutil.rmtree(partial, ignore_errors=True)
            os.makedirs(partial)
            before = _stamps(sources)
            for name, source in zip(names, sources):
                if os.path.isfile(source):
                    shutil.copy2(source, os.path.join(partial, name))
            if _stamps(sources) == before:
                break
        else:
            raise SaveError("The game keeps writing this save. Try again in a moment.")
        os.rename(partial, folder)
    finally:
        shutil.rmtree(partial, ignore_errors=True)
    _prune()
    return folder


def list_backups():
    out = []
    for folder in sorted(glob.glob(os.path.join(BACKUP_DIR, "*_slot*")), reverse=True):
        m = re.fullmatch(r"(\d{8}-\d{6})-\d+_slot(\d+)_(\w+)", os.path.basename(folder))
        if m:
            when = datetime.datetime.strptime(m.group(1), "%Y%m%d-%H%M%S")
            out.append({"id": os.path.basename(folder), "slot": int(m.group(2)), "kind": m.group(3),
                        "when": when.strftime("%Y-%m-%d %H:%M:%S")})
    return out


def restore(backup_id):
    entry = next((b for b in list_backups() if b["id"] == backup_id), None)
    if not entry:
        raise SaveError("That backup no longer exists.")
    folder = os.path.join(BACKUP_DIR, entry["id"])
    names = _slot_files(entry["slot"])
    writes = []
    for name in names:
        source = os.path.join(folder, name)
        if not os.path.isfile(source):
            continue
        with open(source, "rb") as f:
            data = f.read()
        try:
            gvas.SaveFile(data)
        except gvas.GvasError:
            raise SaveError("That backup is damaged, so nothing was changed.")
        writes.append((os.path.join(SAVE_DIR, name), data, os.path.getmtime(source)))
    if not os.path.isfile(os.path.join(folder, names[1])):
        raise SaveError("That backup has no save in it, so nothing was changed.")
    if any(os.path.isfile(os.path.join(SAVE_DIR, n)) for n in names):
        backup(entry["slot"], "before_restore")
    os.makedirs(SAVE_DIR, exist_ok=True)
    try:
        files.replace_all(writes)
    except files.RollbackError as e:
        raise SaveError(f"Restoring failed and {e}. Restore the latest backup again.")
    return entry["slot"]
