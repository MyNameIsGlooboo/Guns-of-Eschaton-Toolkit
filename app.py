"""Guns of Eschaton Toolkit - desktop app entry point.

`python app.py` opens the window. `python app.py --serve` serves the interface
to a normal browser instead (developer testing).
"""
import http.server
import json
import os
import re
import socketserver
import sys
import threading
import traceback
import winsound

from goe import cheats, core, graphics, icons, share, updates
from goe.names import Names
from goe.savegame import MAX_AMOUNT, MAX_MEMORY, MAX_WEAPON_LEVEL, STATS, SaveError, Slot
from goe.version import TITLE, VERSION

BASE = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
UI_DIR = os.path.join(BASE, "ui")

CATEGORIES = {
    "WeaponRange": "Guns", "Weapons_Preorder": "Guns", "WeaponMelee": "Melee", "Bullets": "Bullets",
    "Armor": "Clothing", "Talismans": "Talismans", "MedallionPhoto": "Medallion photos",
    "Medallion": "Medallion photos", "PassiveAbilities": "Abilities", "ActiveAbilities": "Abilities",
    "SupportConsumable": "Consumables", "AttackConsumable": "Throwables and traps", "Estus": "Flasks",
    "KeyItems": "Key items", "NavigationalItems": "Tools", "WeaponEnchants": "Enchantments",
    "WeaponAmmoModification": "Gun mods", "Prayers": "Prayers", "GriGri": "Gris-gris",
    "HardMemory": "Recollections", "Codex": "Codex", "Curse": "Story", "PermanentItems": "Story",
}
# Tables whose items you can have more than one of. The others are owned or not.
COUNTED = {"DT_Items_Bullets", "DT_Items_AttackConsumable", "DT_Items_SupportConsumable",
           "DT_Items_NavigationalItems", "DT_Items_KeyItems"}
# Adding or removing these can break quests or story progress.
RISKY = {"Key items", "Codex", "Story"}


def category(table):
    name = table.rsplit(".", 1)[-1]
    for key, label in sorted(CATEGORIES.items(), key=lambda kv: -len(kv[0])):
        if key in name:
            return label
    return "Other"


def _safe(fn):
    def wrap(*a):
        try:
            return fn(*a)
        except SaveError as e:
            return {"error": str(e)}
        except PermissionError:
            return {"error": "Windows blocked access to a file. Close the game and try again."}
        except Exception as e:
            traceback.print_exc()
            os.makedirs(core.APP_DIR, exist_ok=True)
            with open(os.path.join(core.APP_DIR, "errors.log"), "a", encoding="utf-8") as f:
                f.write(traceback.format_exc() + "\n")
            return {"error": f"Something went wrong: {type(e).__name__}: {e}"}
    wrap.__name__ = fn.__name__
    return wrap


class Api:
    def __init__(self):
        self._game = core.find_game()
        self._names = Names(self._game)
        self._art = icons.load()
        self._art_lock = threading.Lock()
        self._io = threading.Lock()  # one change to saves or the game folder at a time
        self._window = None
        self._shared = None  # the zip the player picked to install

    def _item(self, table, row):
        cat = category(table)
        single = table.rsplit(".", 1)[-1] not in COUNTED
        icon = self._art.get("icons", {}).get(f"{table.rsplit('.', 1)[-1]}:{row}")
        return {"table": table, "row": row, "name": self._names.name(table, row), "icon": icon,
                "description": self._names.description(table, row), "category": cat, "risky": cat in RISKY, "single": single}

    @_safe
    def status(self):
        running = core.game_running()
        if running and not self._game:  # the running game says where it is
            found = core.find_game()
            if found:
                self._use_game(found)
        return {"version": VERSION, "gameRunning": running, "slots": core.list_slots(),
                "saveDir": core.SAVE_DIR, "gameFound": bool(self._game),
                "theme": self._art.get("theme", [])}

    def _extract_art(self):
        with self._art_lock:
            try:
                catalog = core.remember(icons.game_items(self._game, self._names)) if self._game else core.build_catalog()
            except Exception:  # without the game's item list, the saves' own items still work
                catalog = core.build_catalog()
            self._art = icons.build(self._game, catalog)

    @_safe
    def art(self):
        """Extract icons and theme from the game if needed. Slow only the first time."""
        before = (self._art.get("stamp"), self._art.get("icons"), self._art.get("theme"))
        self._extract_art()
        fresh = before != (self._art.get("stamp"), self._art.get("icons"), self._art.get("theme"))
        return {"theme": self._art.get("theme", []), "warning": self._art.get("warning"), "fresh": fresh}

    def _use_game(self, path):
        self._game = path
        self._names = Names(path)

    @_safe
    def find_game(self):
        if not self._game:
            self._use_game(core.find_game())
        return {"ok": bool(self._game)}

    @_safe
    def choose_game(self):
        if not self._window:
            return {"error": "Choosing a folder works only in the app window."}
        import webview
        kind = webview.FileDialog.FOLDER if hasattr(webview, "FileDialog") else webview.FOLDER_DIALOG
        picked = self._window.create_file_dialog(kind)
        if not picked:
            return {"ok": False}
        folder = picked if isinstance(picked, str) else picked[0]
        candidates = [os.path.join(folder, core.GAME_FOLDER), folder]
        while os.path.dirname(candidates[-1]) != candidates[-1]:
            candidates.append(os.path.dirname(candidates[-1]))
        found = next((c for c in candidates if core.is_game_dir(c)), None)
        found = found or next((c for c in core.search(folder) if core.is_game_dir(c)), None)
        if not found:
            return {"error": "Guns of Eschaton was not found in that folder."}
        settings = core.load_settings()
        settings["gameDir"] = found
        core.save_settings(settings)
        self._use_game(found)
        return {"ok": True}

    @_safe
    def set_unsaved(self, unsaved):
        """The window asks before closing while edits are not saved."""
        if self._window:
            self._window.confirm_close = bool(unsaved)
        return {"ok": True}

    @_safe
    def load(self, index):
        catalog = core.build_catalog()
        slot = Slot(core.SAVE_DIR, index)
        items = [dict(self._item(i.table, i.row), id=i.id, amount=i.amount, equipped=bool(i.slots))
                 for i in slot.items]
        have = {i.id for i in slot.items}
        missing = [dict(self._item(t, r), id=key) for key, (t, r) in catalog.items() if key not in have]
        stats = slot.stats()
        return {
            "slot": slot.index,
            "memory": slot.memory(), "memoryMax": MAX_MEMORY,
            "stats": [{"key": k, "label": label, "value": stats[k], "min": lo, "max": hi}
                      for k, (label, lo, hi) in STATS.items() if k in stats],
            "weapons": [{"tag": tag, "name": self._weapon_name(tag, catalog), "value": v, "max": MAX_WEAPON_LEVEL,
                         "icon": self._weapon_icon(tag, catalog)}
                        for tag, v in slot.weapons().items()],
            "items": items, "addable": missing, "amountMax": MAX_AMOUNT,
        }

    @staticmethod
    def _weapon_rows(family, catalog):
        return [(t, r) for t, r in catalog.values()
                if "Weapon" in t and r.upper().startswith(family.upper() + "_")]

    def _weapon_icon(self, tag, catalog):
        rows = self._weapon_rows(tag.rsplit(".", 1)[-1], catalog)
        return next((icon for icon in (self._item(t, r)["icon"] for t, r in rows) if icon), None)

    def _weapon_name(self, tag, catalog):
        family = tag.rsplit(".", 1)[-1]  # W11, W2P, ...
        rows = self._weapon_rows(family, catalog)
        if not rows:
            return family
        name = self._names.name(*rows[0])
        if re.search(rf"\b{re.escape(family)}\b", name, re.I):  # "W7 Winchester" says it already
            return name
        return f"{name} ({family})"

    @_safe
    def review(self, index, changes):
        """What a save would do, without writing anything."""
        lines = Slot(core.SAVE_DIR, index).apply(changes)
        out = []
        for label, old, new in lines:
            risky = False
            item = ":" in label
            if item:
                table, row = label.split(":", 1)
                label = self._names.name(table, row)
                risky = category(table) in RISKY
            elif label.startswith("Weapon level "):
                label = "Weapon level: " + self._weapon_name(label.split(" ", 2)[2], core.build_catalog())
            out.append({"label": label, "old": old, "new": new, "risky": risky, "item": item})
        return {"lines": out}

    @_safe
    def save(self, index, changes):
        with self._io:
            if core.game_running():
                return {"error": "Quit the game first. It would overwrite your changes."}
            slot = Slot(core.SAVE_DIR, index)
            if not slot.apply(changes):
                return {"error": "Nothing changed."}
            core.backup(index)
            slot.write()
            return {"ok": True}

    @_safe
    def cheat_status(self):
        out = cheats.status(self._game)
        out["update"] = out["installed"] and out["healthy"] and cheats.update_available(self._game)
        out["switches"] = [{"key": k, "label": label, "hotkey": key, "note": note}
                           for k, (label, key, note) in cheats.SWITCHES.items()]
        return out

    @_safe
    def cheat_install(self):
        with self._io:
            cheats.install(self._game)
            graphics.write(self._game)
            graphics.write_sound(self._game)
            return {"ok": True}

    @_safe
    def cheat_uninstall(self):
        with self._io:
            return {"ok": True, "left": cheats.uninstall(self._game)}

    @_safe
    def graphics_status(self):
        out = self.cheat_status()
        out["groups"] = [{"title": title, "options": options} for title, options in graphics.GROUPS]
        out["values"] = graphics.chosen(self._game)
        out["game"] = graphics.current(self._game)
        out["turtle"] = graphics.turtle_volume()
        return out

    @_safe
    def turtle_volume(self, value):
        with self._io:
            graphics.set_turtle_volume(self._game, value)
            return {"ok": True}

    @_safe
    def graphics_save(self, values):
        with self._io:
            graphics.save(self._game, values)
            return {"ok": True}

    @_safe
    def window_repair(self, method):
        with self._io:
            graphics.repair_window(self._game, method)
            return {"ok": True}

    @_safe
    def cheat_send(self, command, arg=""):
        cheats.send(self._game, command, arg)
        return {"ok": True}

    @_safe
    def backups(self):
        return {"backups": core.list_backups()}

    @_safe
    def backup_now(self, index):
        with self._io:
            core.backup(index, "manual")
            return {"ok": True}

    @_safe
    def restore(self, backup_id):
        with self._io:
            if core.game_running():
                return {"error": "Quit the game first."}
            return {"ok": True, "slot": core.restore(backup_id)}

    @_safe
    def compare(self, backup_id):
        """What changed between a backup and the save as it is now."""
        entry = next((b for b in core.list_backups() if b["id"] == backup_id), None)
        if not entry:
            return {"error": "That backup no longer exists."}
        then = Slot(os.path.join(core.BACKUP_DIR, entry["id"]), entry["slot"])
        now = Slot(core.SAVE_DIR, entry["slot"])
        lines = []

        def add(label, old, new):
            if old != new:
                lines.append({"label": label, "old": old, "new": new})

        add("Memory", then.memory(), now.memory())
        before, after = then.stats(), now.stats()
        for key, (label, _, _) in STATS.items():
            add(label, before.get(key, 0), after.get(key, 0))
        before, after = then.weapons(), now.weapons()
        catalog = core.build_catalog()
        for tag in sorted({*before, *after}):
            add("Weapon level: " + self._weapon_name(tag, catalog), before.get(tag, 0), after.get(tag, 0))
        before = {i.id: i for i in then.items}
        after = {i.id: i for i in now.items}
        changed = []
        for key in {*before, *after}:
            item = after.get(key) or before[key]
            old, new = (side[key].amount if key in side else 0 for side in (before, after))
            if old != new:
                changed.append({"label": self._names.name(item.table, item.row), "old": old, "new": new})
        return {"lines": lines + sorted(changed, key=lambda line: line["label"])}

    @_safe
    def duplicate_slot(self, index):
        with self._io:
            return {"ok": True, "slot": share.duplicate(index)}

    @_safe
    def delete_slot(self, index):
        with self._io:
            share.delete(index)
            return {"ok": True}

    @_safe
    def export_slot(self, index):
        with self._io:
            return {"ok": True, "path": share.export(index)}

    @_safe
    def pick_shared(self):
        if not self._window:
            return {"error": "Choosing a file works only in the app window."}
        import webview
        kind = webview.FileDialog.OPEN if hasattr(webview, "FileDialog") else webview.OPEN_DIALOG
        picked = self._window.create_file_dialog(kind, file_types=("Shared save (*.zip)",))
        if not picked:
            return {"ok": False}
        path = picked if isinstance(picked, str) else picked[0]
        info = share.describe(path)
        self._shared = path
        return {"ok": True, **info}

    @_safe
    def install_shared(self, index):
        with self._io:
            if not self._shared:
                return {"error": "Choose a shared save first."}
            share.install(self._shared, index)
            self._shared = None
            return {"ok": True}

    @_safe
    def update_check(self):
        settings = core.load_settings()
        if not settings.get("updateCheck", True):
            return {"available": False, "enabled": False}
        return {**updates.check(settings.get("skipVersion")), "enabled": True}

    @_safe
    def update_prefs(self, enabled=None, skip=None):
        settings = core.load_settings()
        if enabled is not None:
            settings["updateCheck"] = bool(enabled)
        if skip is not None:
            settings["skipVersion"] = str(skip)
        core.save_settings(settings)
        return {"ok": True}

    @_safe
    def open_release_page(self):
        os.startfile(updates.RELEASES_PAGE + "/latest")  # a fixed address, never one from the reply
        return {"ok": True}

    @_safe
    def open_folder(self, which):
        path = core.BACKUP_DIR if which == "backups" else core.SAVE_DIR
        os.makedirs(path, exist_ok=True)
        os.startfile(path)
        return {"ok": True}


class _Handler(http.server.SimpleHTTPRequestHandler):
    # Never ask the Windows registry: some PCs map .css to text/plain and the window then loads no styles.
    extensions_map = {".html": "text/html", ".css": "text/css", ".js": "text/javascript",
                      ".png": "image/png", ".jpg": "image/jpeg", ".ttf": "font/ttf", ".json": "application/json"}

    def __init__(self, *a, **kw):
        super().__init__(*a, directory=UI_DIR, **kw)

    def translate_path(self, path):
        # /game/... is the art extracted from the player's own game
        if path.startswith("/game/"):
            self.directory = icons.CACHE_DIR
            path = path[len("/game"):]
        else:
            self.directory = UI_DIR
        return super().translate_path(path)

    def log_message(self, *args):
        pass

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def do_POST(self):
        # Developer mode only (--serve). Other web pages must not reach the API:
        # require a same-origin JSON request.
        api = self.server.dev_api
        name = self.path[len("/api/"):] if self.path.startswith("/api/") else ""
        host = self.headers.get("Host", "")
        if (not api or name.startswith("_") or not callable(getattr(api, name, None))
                or not host.startswith(("127.0.0.1:", "localhost:"))
                or self.headers.get("Content-Type") != "application/json"):
            self.send_error(404)
            return
        args = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"[]")
        body = json.dumps(getattr(api, name)(*args)).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def beep_on_switch(api, stop):
    """High beep: a cheat went on. Low beep: it went off. The game itself shows nothing."""
    last = None
    while not stop.wait(0.2):
        try:
            s = cheats.status(api._game)
            if not s["connected"]:
                last = None  # a restarted game has every switch off; that is not news
                continue
            if not s["hero"]:
                continue
            now = set(s["on"])
            if last is not None and now != last:
                winsound.Beep(1200 if now - last else 500, 120)
            last = now
        except Exception:  # a missed beep must never end the thread
            pass


def make_server(port, dev_api=None):
    srv = socketserver.ThreadingTCPServer(("127.0.0.1", port), _Handler)
    srv.daemon_threads = True
    srv.dev_api = dev_api
    return srv


def main():
    if "--serve" in sys.argv:
        make_server(int(os.environ.get("GOE_PORT", 8766)), Api()).serve_forever()
        return
    import webview
    srv = make_server(0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    api = Api()
    api._window = webview.create_window(TITLE, f"http://127.0.0.1:{srv.server_address[1]}/index.html", js_api=api,
                          width=1180, height=800, min_size=(860, 600), background_color="#0d0c0b",
                                         localization={"global.quitConfirmation":
                                                       "You have unsaved changes. Close the toolkit and drop them?"})
    threading.Thread(target=beep_on_switch, args=(api, threading.Event()), daemon=True).start()
    webview.start()


if __name__ == "__main__":
    main()
