"""Graphics options that the cheat script keeps set while the game runs.

The game puts some of its graphics options back when it starts, so writing its config files
is not enough. The choices are saved in the toolkit's settings and copied to the mod folder.
The script sets them in the running game and sets them again if the game changes them.
No game file is edited.
"""
import os

from . import cheats, core, files
from .savegame import SaveError

FILE = "graphics.txt"      # kept values
GAME_FILE = "game.txt"     # the game's values, written by the mod

_QUALITY = [("0", "Low"), ("1", "Medium"), ("2", "High"), ("3", "Epic")]
_SWITCH = [("0", "Off"), ("1", "On")]
# The game's own two lists, in its own order (read from its menu in the running game).
_MODES = [("2", "Windowed"), ("1", "Windowed borderless")]
_RESOLUTIONS = [(f"{w}x{h}", f"{w} × {h}") for w, h in (
    (1280, 720), (1280, 768), (1280, 800), (1360, 768), (1366, 768), (1440, 900), (1600, 900),
    (1680, 1050), (1920, 1080), (1920, 1200), (2048, 1152), (2560, 1080), (2560, 1440), (2560, 1600),
    (2880, 1800), (3200, 1800), (3440, 1440), (3840, 1080), (3840, 1200), (3840, 1600), (3840, 2160))]


def _option(name, label, choices):
    return {"name": name, "label": label, "choices": choices}


# (group, options), in the order of the game's own menu. The names are console variables,
# except screen.mode and screen.size.
def _qualities(*pairs):
    return [_option(f"sg.{key}Quality", label, _QUALITY) for key, label in pairs]


GROUPS = [
    ("Video", [
        _option("screen.mode", "Window mode", _MODES),
        _option("screen.size", "Display resolution", _RESOLUTIONS),
        _option("r.VSync", "Vertical sync", _SWITCH),
        _option("t.MaxFPS", "Frame rate limit",
                [(v, v + " fps") for v in ("30", "60", "120", "144", "160", "165", "180", "200", "240", "360")]
                + [("0", "Unlimited")]),
    ]),
    ("Camera effects", [
        _option("DG.Setting.Camera.FieldOfView", "Field of view", [(str(v), f"{v}°") for v in range(75, 101)]),
        _option("DG.Setting.Camera.DepthOfField", "Depth of field", _SWITCH),
    ]),
    ("Graphics quality", _qualities(
        ("Texture", "Textures"), ("Shadow", "Shadows"), ("Shading", "Shading"), ("Effects", "Effects"),
        ("Foliage", "Foliage"), ("PostProcess", "Post-processing"), ("Reflection", "Reflections"),
        ("GlobalIllumination", "Global illumination")) + [
        _option("sg.ResolutionQuality", "Screen percentage", [(v, v + "%") for v in ("50", "75", "100")]),
    ]),
    ("Advanced graphics", [
        _option("DG.Setting.NVidia.DLSSMode", "NVIDIA DLSS",
                [("0", "Off"), ("2", "DLAA"), ("4", "Quality"), ("5", "Balanced"), ("6", "Performance"),
                 ("7", "Ultra performance")]),
        _option("DG.Setting.NVidia.ReflexModes", "NVIDIA Reflex", [("0", "Off"), ("1", "On"), ("2", "Boost")]),
    ]),
    ("Not in the game's menu", _qualities(("ViewDistance", "View distance"), ("AntiAliasing", "Anti-aliasing quality")) + [
        _option("DG.Setting.Camera.Bloom", "Bloom", _SWITCH),
        _option("DG.Setting.Camera.LensFlare", "Lens flare", _SWITCH),
    ]),
]
_ALLOWED = {o["name"]: {value for value, _ in o["choices"]} for _, options in GROUPS for o in options}


def _folder(game_dir):
    """The mod's folder, or None while the cheats are not installed."""
    if cheats.installed(game_dir):
        folder = cheats.mod_dir(cheats.win64_dir(game_dir))
        if os.path.isdir(folder):
            return folder
    return None


def _values(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return dict(line.split("=", 1) for line in f.read().splitlines() if "=" in line)
    except OSError:
        return None


def _known(values):
    """Only known options with offered values, in the order of the page."""
    return {name: values[name] for name, allowed in _ALLOWED.items() if values.get(name) in allowed}


def chosen(game_dir):
    """The values the player keeps. The mod's file wins: the game's menu changes it too."""
    folder = _folder(game_dir)
    values = _values(os.path.join(folder, FILE)) if folder else None
    if values is None:
        values = core.load_settings().get("graphics")
    return _known(values) if isinstance(values, dict) else {}


def current(game_dir):
    """What the game had when the mod last looked. Shown, never written back."""
    folder = _folder(game_dir)
    return (_values(os.path.join(folder, GAME_FILE)) or {}) if folder else {}


def repair_window(game_dir, method):
    """Run one window repair in the game, and stop keeping the window so it is not undone."""
    cheats.send(game_dir, "window", method)
    values = chosen(game_dir)
    values.pop("screen.mode", None)
    values.pop("screen.size", None)
    save(game_dir, values)


def turtle_volume():
    value = core.load_settings().get("turtleVolume", 100)
    return value if type(value) is int and 0 <= value <= 100 else 100


def write_sound(game_dir):
    folder = _folder(game_dir)
    if folder:
        files.write_atomic(os.path.join(folder, "sound.txt"), f"turtle={turtle_volume()}\n".encode())


def set_turtle_volume(game_dir, value):
    if type(value) is not int or not 0 <= value <= 100:
        raise SaveError("Volume goes from 0 to 100.")
    settings = core.load_settings()
    settings["turtleVolume"] = value
    core.save_settings(settings)
    write_sound(game_dir)


def write(game_dir, values=None):
    """Copy the kept values to the mod folder. Does nothing there until the cheats are installed."""
    folder = _folder(game_dir)
    if values is None:
        values = chosen(game_dir)
        if folder is None:
            return
    if folder:
        text = "".join(f"{name}={value}\n" for name, value in values.items())
        files.write_atomic(os.path.join(folder, FILE), text.encode())


def save(game_dir, values):
    """Replace the kept values. An empty dict leaves every option to the game."""
    if not isinstance(values, dict) or any(value not in _ALLOWED.get(name, ()) for name, value in values.items()):
        raise SaveError("Unknown graphics option.")
    values = _known(values)
    settings = core.load_settings()
    settings["graphics"] = values
    core.save_settings(settings)
    write(game_dir, values)
