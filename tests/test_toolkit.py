"""Tests on temporary folders only. Save tests need copies of real saves:

    GOE_TEST_SAVES=<folder with copied .sav files> python -m unittest discover tests
"""
import glob
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEMP = tempfile.mkdtemp(prefix="goe-test-")
os.environ.update(GOE_APP_DIR=os.path.join(TEMP, "app"), GOE_SAVE_DIR=os.path.join(TEMP, "saves"),
                  GOE_IGNORE_GAME="1")
sys.path[:0] = [ROOT, os.path.join(ROOT, "vendor", "pyooz")]

from goe import cheats, core, files, graphics, gvas, icons  # noqa: E402
from goe.names import Names  # noqa: E402
from goe.savegame import SaveError, Slot  # noqa: E402

assert core.APP_DIR.startswith(TEMP) and core.SAVE_DIR.startswith(TEMP)
SOURCE = os.environ.get("GOE_TEST_SAVES")


def tearDownModule():
    shutil.rmtree(TEMP, ignore_errors=True)


def read(path):
    with open(path, "rb") as f:
        return f.read()


def write(path, data=b"x"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)


class Clean(unittest.TestCase):
    def setUp(self):
        for folder in (core.APP_DIR, core.SAVE_DIR):
            shutil.rmtree(folder, ignore_errors=True)
            os.makedirs(folder)


class Files(Clean):
    def test_failed_replace_restores_the_first_file(self):
        a, b = (os.path.join(core.SAVE_DIR, n) for n in "ab")
        write(a, b"old a")
        write(b, b"old b")
        real = os.replace

        def fail_on_b(src, dst):
            if dst == b:
                raise OSError("disk full")
            real(src, dst)

        with mock.patch("os.replace", fail_on_b), self.assertRaises(OSError):
            files.replace_all([(a, b"new a", None), (b, b"new b", None)])
        self.assertEqual((read(a), read(b)), (b"old a", b"old b"))
        self.assertEqual(sorted(os.listdir(core.SAVE_DIR)), ["a", "b"])

    def test_json_of_another_type(self):
        for text in (b"[]", b'"x"', b"5", b"{"):
            write(core.SETTINGS_FILE, text)
            write(core.CATALOG_FILE, text)
            write(icons.INDEX, text)
            write(cheats.MANIFEST, text)
            self.assertEqual(core.load_settings(), {})
            self.assertEqual(core.build_catalog(), {})
            self.assertEqual(icons.load()["icons"], {})
            self.assertEqual(cheats._manifest(), {})
            write(os.path.join(TEMP, "game", "DG", "Content", "Localization", "DG", "en", "DG.archive"), text)
            Names(os.path.join(TEMP, "game"))


@unittest.skipUnless(SOURCE, "set GOE_TEST_SAVES")
class Saves(Clean):
    def setUp(self):
        super().setUp()
        for path in glob.glob(os.path.join(SOURCE, "*.sav")):
            shutil.copy2(path, core.SAVE_DIR)
        self.slot = core.list_slots()[0]["slot"]
        self.paths = [os.path.join(core.SAVE_DIR, n) for n in core._slot_files(self.slot)]

    def contents(self):
        return [read(p) for p in self.paths if os.path.isfile(p)]

    def test_unchanged_round_trip(self):
        before = self.contents()
        Slot(core.SAVE_DIR, self.slot).write()
        self.assertEqual(before, self.contents())

    def test_edit_backup_restore(self):
        before = self.contents()
        slot = Slot(core.SAVE_DIR, self.slot)
        slot.apply({"memory": slot.memory() + 1})
        folder = core.backup(self.slot)
        slot.write()
        self.assertEqual(Slot(core.SAVE_DIR, self.slot).memory(), slot.memory())
        core.restore(os.path.basename(folder))
        self.assertEqual(before, self.contents())

    def test_unknown_item(self):
        with self.assertRaises(SaveError):
            Slot(core.SAVE_DIR, self.slot).apply({"items": {"nope:row": 1}})

    def test_game_writes_before_the_replace(self):
        slot = Slot(core.SAVE_DIR, self.slot)
        slot.apply({"memory": slot.memory() + 1})
        with mock.patch.object(slot, "changed_on_disk", side_effect=[False, True]), self.assertRaises(SaveError):
            slot.write()
        self.assertFalse(glob.glob(os.path.join(core.SAVE_DIR, "*.goe-tmp")))

    def test_bad_backups(self):
        with self.assertRaises(SaveError):
            core.backup(97)
        folder = core.backup(self.slot)
        write(os.path.join(folder, core._slot_files(self.slot)[1]), b"broken")
        before = self.contents()
        with self.assertRaises(SaveError):
            core.restore(os.path.basename(folder))
        self.assertEqual(before, self.contents())

    def test_deleted_slot_can_be_restored(self):
        before = self.contents()
        folder = core.backup(self.slot)
        for path in self.paths:
            if os.path.isfile(path):
                os.remove(path)
        core.restore(os.path.basename(folder))
        self.assertEqual(before, self.contents())

    def test_restore_keeps_a_lone_preview(self):
        if not os.path.isfile(self.paths[0]):
            self.skipTest("no preview file")
        folder = core.backup(self.slot)
        os.remove(self.paths[1])
        preview = read(self.paths[0])
        core.restore(os.path.basename(folder))
        kept = next(b for b in core.list_backups() if b["kind"] == "before_restore")
        self.assertEqual(read(os.path.join(core.BACKUP_DIR, kept["id"], os.path.basename(self.paths[0]))), preview)

    def test_first_backup_survives_pruning(self):
        first = core.backup(self.slot)
        with mock.patch.object(core, "MAX_AUTO_BACKUPS", 2):
            for _ in range(4):
                core.backup(self.slot)
        self.assertTrue(os.path.isdir(first))
        self.assertEqual(len(core.list_backups()), 3)


    def test_shared_slot_installs_into_another_slot(self):
        from goe import share
        with mock.patch.dict(os.environ, {"GOE_EXPORT_DIR": TEMP}), mock.patch.object(core, "game_running", lambda: False):
            packed = share.export(self.slot)
            share.install(packed, 7)
        preview, world = (os.path.join(core.SAVE_DIR, n) for n in core._slot_files(7))
        with open(world, "rb") as new, open(self.paths[1], "rb") as old:
            self.assertEqual(new.read(), old.read())
        with open(preview, "rb") as f:
            props = gvas.SaveFile(f.read()).props
        self.assertEqual(props.get("WorldSlotName"), "/SaveGame_7_World")
        self.assertEqual(props.get("TitleSlotName"), "/SaveGame_7")

    def test_a_damaged_shared_file_changes_nothing(self):
        from goe import share
        bad = os.path.join(TEMP, "bad.zip")
        write(bad, b"not a zip")
        with mock.patch.object(core, "game_running", lambda: False), self.assertRaises(SaveError):
            share.install(bad, self.slot)
        self.assertEqual(core.list_backups(), [])

    def test_a_slot_shows_the_time_inside_the_save(self):
        before = core.list_slots()[0]["modified"]
        for name in os.listdir(core.SAVE_DIR):
            os.utime(os.path.join(core.SAVE_DIR, name), (0, 0))
        self.assertEqual(core.list_slots()[0]["modified"], before)

    def test_duplicate_and_delete_a_slot(self):
        from goe import share
        copy = share.duplicate(self.slot)
        self.assertNotEqual(copy, self.slot)
        preview = Slot(core.SAVE_DIR, copy).preview
        self.assertEqual(preview.props.prop("WorldSlotName").value, f"/SaveGame_{copy}_World")
        spare = os.path.join(core.SAVE_DIR, f"SaveGame_{copy}_World.bak1.sav")
        write(spare)
        share.delete(copy)
        self.assertFalse(os.path.exists(spare))
        self.assertNotIn(copy, [s["slot"] for s in core.list_slots()])
        entry = next(b for b in core.list_backups() if b["slot"] == copy)
        self.assertEqual(core.restore(entry["id"]), copy)

    def test_compare_lists_what_changed_since_a_backup(self):
        import app
        api = app.Api.__new__(app.Api)
        api._names = mock.Mock(name=None)
        api._names.name = lambda table, row: row
        folder = core.backup(self.slot, "manual")
        slot = Slot(core.SAVE_DIR, self.slot)
        memory = slot.memory()
        slot.apply({"memory": memory + 5})
        slot.write()
        lines = api.compare(os.path.basename(folder))["lines"]
        self.assertEqual(lines, [{"label": "Memory", "old": memory, "new": memory + 5}])


class Cheats(Clean):
    def setUp(self):
        super().setUp()
        self.game = tempfile.mkdtemp(dir=TEMP)
        write(os.path.join(self.game, "DG", "Content", "Paks", "pakchunk0-Windows.utoc"))
        self.win64 = os.path.join(self.game, "DG", "Binaries", "Win64")
        write(os.path.join(self.win64, "winmm.dll"), b"not ours")

    def at(self, rel):
        return os.path.join(self.win64, *rel.split("/"))

    def left_over(self):
        return sorted(os.path.relpath(os.path.join(d, n), self.win64).replace(os.sep, "/")
                      for d, _, names in os.walk(self.win64) for n in names)

    def test_install_and_uninstall(self):
        cheats.install(self.game)
        self.assertTrue(cheats.status(self.game)["healthy"])
        write(self.at("ue4ss/Mods/GoeCheats/status.txt"))
        write(self.at("ue4ss/UE4SS.log"))
        self.assertEqual(cheats.uninstall(self.game), [])
        self.assertEqual(self.left_over(), ["winmm.dll"])
        self.assertFalse(os.path.isdir(self.at("ue4ss")))

    def test_graphics_choices_and_the_mod_folder(self):
        graphics.save(self.game, {"DG.Setting.NVidia.DLSSMode": "6"})  # before the install
        cheats.install(self.game)
        graphics.write(self.game)
        path = self.at("ue4ss/Mods/GoeCheats/graphics.txt")
        self.assertEqual(read(path), b"DG.Setting.NVidia.DLSSMode=6\n")
        write(path, b"DG.Setting.NVidia.DLSSMode=4\n")  # changed in the game's menu
        self.assertEqual(graphics.chosen(self.game), {"DG.Setting.NVidia.DLSSMode": "4"})
        write(self.at("ue4ss/Mods/GoeCheats/game.txt"), b"t.MaxFPS=144\n")
        self.assertEqual(graphics.current(self.game), {"t.MaxFPS": "144"})
        for bad in ({"r.Anything": "1"}, {"t.MaxFPS": "1; quit"}):
            with self.assertRaises(SaveError):
                graphics.save(self.game, bad)
        graphics.set_turtle_volume(self.game, 30)
        self.assertEqual(read(self.at("ue4ss/Mods/GoeCheats/sound.txt")), b"turtle=30\n")
        with self.assertRaises(SaveError):
            graphics.set_turtle_volume(self.game, 101)
        graphics.save(self.game, {})  # reset: nothing is kept
        self.assertEqual(read(path), b"")
        self.assertEqual(graphics.chosen(self.game), {})
        self.assertEqual(cheats.uninstall(self.game), [])

    def test_old_manifest(self):
        cheats.install(self.game)
        core._save_json(cheats.MANIFEST, {"win64": self.win64})
        cheats.install(self.game)
        core._save_json(cheats.MANIFEST, {"win64": self.win64})
        self.assertEqual(cheats.uninstall(self.game), [])
        self.assertEqual(self.left_over(), ["winmm.dll"])

    def test_repair(self):
        cheats.install(self.game)
        for rel in ("dwmapi.dll", "ue4ss/UE4SS.dll"):
            os.remove(self.at(rel))
            status = cheats.status(self.game)
            self.assertEqual((status["installed"], status["healthy"]), (True, False))
            cheats.install(self.game)
            self.assertTrue(cheats.status(self.game)["healthy"])

    def test_update(self):
        cheats.install(self.game)
        write(self.at(cheats.SCRIPT_REL), b"-- old")
        self.assertTrue(cheats.update_available(self.game))
        cheats.install(self.game)
        self.assertFalse(cheats.update_available(self.game))

    def test_interrupted_update_can_be_repaired(self):
        cheats.install(self.game)
        payload = cheats._payload()
        newer = {**payload, "dwmapi.dll": b"new loader", "ue4ss/UE4SS.dll": b"new dll"}
        real = files.write_atomic

        def fail_on_dll(path, data, mtime=None):
            if path.endswith("UE4SS.dll"):
                raise PermissionError("locked")
            real(path, data, mtime)

        with mock.patch.object(cheats, "_payload", return_value=newer):
            with mock.patch.object(files, "write_atomic", fail_on_dll), self.assertRaises(PermissionError):
                cheats.install(self.game)
            cheats.install(self.game)
        self.assertEqual(read(self.at("ue4ss/UE4SS.dll")), b"new dll")

    def test_other_ue4ss_keeps_its_settings(self):
        cheats.install(self.game)
        write(self.at("ue4ss/imgui.ini"), b"theirs")
        write(self.at("ue4ss/Mods/Mine/main.lua"))
        cheats.uninstall(self.game)
        self.assertEqual(read(self.at("ue4ss/imgui.ini")), b"theirs")

    def test_foreign_files_are_left_alone(self):
        write(self.at("dwmapi.dll"), b"someone else's")
        with self.assertRaises(SaveError):
            cheats.install(self.game)
        with self.assertRaises(SaveError):
            cheats.uninstall(self.game)
        self.assertEqual(read(self.at("dwmapi.dll")), b"someone else's")

    def test_user_mod_survives(self):
        cheats.install(self.game)
        write(self.at("ue4ss/Mods/Mine/Scripts/main.lua"), b"mine")
        write(self.at("ue4ss/Mods/mods.txt"), b"Mine : 1\n")
        left = cheats.uninstall(self.game)
        self.assertIn("ue4ss/Mods/Mine/Scripts/main.lua", left)
        self.assertEqual(self.left_over(), ["ue4ss/Mods/Mine/Scripts/main.lua", "ue4ss/Mods/mods.txt", "winmm.dll"])

    def test_locked_file_keeps_the_manifest(self):
        cheats.install(self.game)
        with open(self.at("ue4ss/UE4SS.dll"), "rb"), self.assertRaises(SaveError):
            cheats.uninstall(self.game)
        self.assertTrue(cheats.installed(self.game))
        self.assertEqual(cheats.uninstall(self.game), [])
        self.assertEqual(self.left_over(), ["winmm.dll"])

    def test_second_game_folder(self):
        cheats.install(self.game)
        other = tempfile.mkdtemp(dir=TEMP)
        write(os.path.join(other, "DG", "Content", "Paks", "pakchunk0-Windows.utoc"))
        self.assertEqual(cheats.status(other)["elsewhere"], self.win64)
        with self.assertRaises(SaveError):
            cheats.install(other)


class Window(Clean):
    def test_gun_names_do_not_repeat_their_code(self):
        import app
        api = app.Api.__new__(app.Api)
        api._names = mock.Mock()
        catalog = {"a": ["DT_Weapons", "W1_rifle"]}
        for name, shown in (("W1 Rifle", "W1 Rifle"), ("Rifle", "Rifle (W1)"), ("W10 Rifle", "W10 Rifle (W1)")):
            api._names.name.return_value = name
            self.assertEqual(api._weapon_name("Gun.W1", catalog), shown)

    def test_close_asks_only_with_unsaved_edits(self):
        import app
        api = app.Api.__new__(app.Api)
        api._window = mock.Mock()
        for unsaved in (True, False):
            api.set_unsaved(unsaved)
            self.assertIs(api._window.confirm_close, unsaved)


class Theme(Clean):
    def test_mask_becomes_ember(self):
        from PIL import Image
        for pixel, alpha in (((200, 10, 0, 255), 200), ((0, 200, 0, 255), 110)):
            made = icons._ember(Image.new("RGBA", (1, 1), pixel))
            self.assertEqual(made.getpixel((0, 0)), icons.EMBER + (alpha,))

    def test_files_of_an_older_theme_are_dropped(self):
        for name in ("title.ttf", "logo.png"):
            write(os.path.join(icons.CACHE_DIR, "theme", name))
        core._save_json(icons.INDEX, {"stamp": "s", "icons": {}, "theme": ["logo.png", "title.ttf"]})
        self.assertEqual(icons.load()["theme"], ["logo.png"])

    def test_page_uses_only_art_that_is_extracted(self):
        import re
        with open(os.path.join(ROOT, "ui", "art.css"), encoding="utf-8") as f:
            css = f.read()
        for name in re.findall(r'game/theme/([\w.-]+)|data-art~="([\w.-]+)"', css):
            self.assertIn(name[0] or name[1], {**icons.THEME, **icons.FONTS})
        with open(os.path.join(ROOT, "ui", "app.js"), encoding="utf-8") as f:
            self.assertNotIn("confirm(", f.read())


class Updates(Clean):
    def test_only_a_newer_unskipped_version_is_offered(self):
        from goe import updates
        for latest, skipped, offered in (("99.0.0", None, True), ("99.0.0", "99.0.0", False), ("0.1.0", None, False)):
            release = {"version": latest, "url": "u", "notes": ""}
            with mock.patch.object(updates, "latest_release", lambda: release):
                self.assertEqual(updates.check(skipped)["available"], offered)
        with mock.patch.object(updates, "latest_release", lambda: None):
            self.assertFalse(updates.check()["available"])

    def test_a_gun_takes_its_own_material(self):
        have = {"MI_Item_Weapon_W7", "MI_Item_Weapon_W7m", "MI_Item_Weapon_W3_Kanati"}
        for row, material in (("W7_Winchester", "MI_Item_Weapon_W7"), ("W7m_Winchester", "MI_Item_Weapon_W7m"),
                              ("W3_Kanati", "MI_Item_Weapon_W3_Kanati"), ("Whiskey", None)):
            self.assertEqual(icons.weapon_material(row, have), material)


class Server(Clean):
    def test_styles_are_served_as_css_whatever_windows_says(self):
        import app
        import mimetypes
        import threading
        import urllib.request
        srv = app.make_server(0)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            with mock.patch.object(mimetypes, "guess_type", lambda *a, **k: ("text/plain", None)):
                for name, kind in (("style.css", "text/css"), ("app.js", "text/javascript"), ("index.html", "text/html")):
                    url = f"http://127.0.0.1:{srv.server_address[1]}/{name}"
                    with urllib.request.urlopen(url) as reply:
                        self.assertEqual(reply.headers.get_content_type(), kind)
        finally:
            srv.shutdown()
            srv.server_close()


class Guns(Clean):
    def test_one_base_row_per_gun(self):
        materials = {f"MI_Item_Weapon_{m}" for m in ("W1_Duster", "W1m_Duster", "W7P", "W10", "W11")}
        names = ["W1_Duster", "W1m_Duster", "W7P_Winchester", "W10_ShapeShifter_Colt",
                 "W10_ShapeShifter_Thunderer", "W11_Twins", "W11_Twins1_Main", "KnifeBowie"]
        self.assertEqual(icons.gun_rows(names, materials), ["W1_Duster", "W10_ShapeShifter_Colt", "W11_Twins"])


class FindGame(Clean):
    def install(self, *parts):
        root = os.path.join(core.APP_DIR, *parts)
        paks = os.path.join(root, "DG", "Content", "Paks")
        os.makedirs(paks)
        open(os.path.join(paks, "pakchunk0-Windows.utoc"), "wb").close()
        return root

    def test_folder_search_and_exe_path(self):
        root = self.install("Disk", "My Games", "Guns.of.Eschaton.v1.0")
        found = [c for c in core.search(os.path.join(core.APP_DIR, "Disk")) if core.is_game_dir(c)]
        self.assertEqual(found, [root])
        exe = os.path.join(root, "DG", "Binaries", "Win64", "GunsOfEschaton-Win64-Shipping.exe")
        self.assertEqual(core.game_root(exe), root)


class Items(Clean):
    def test_named_or_known_rows_are_offered(self):
        texts = {"Armor_BA_Hat": "Hat", "Syringe_X": "Whiskey", "Bottle_Whiskey": "Whiskey", "HardMemory_Big": "M"}

        class Text:
            def text(self, table, row):
                return texts.get(row)

        picked = icons.pick_rows({"DT_Items_Armor": ["Armor_BA_Hat", "PietyBuff", "HardMemory_Big", "Armor_Default_Hat"],
                                  "DT_Items_SupportConsumable": ["Syringe_X", "Bottle_Whiskey"]}, Text())
        self.assertEqual(picked, {"DT_Items_Armor": ["Armor_BA_Hat", "Armor_Default_Hat"],
                                  "DT_Items_SupportConsumable": ["Bottle_Whiskey"]})


class Art(Clean):
    def test_cached_art_survives_a_missing_or_broken_game(self):
        write(os.path.join(icons.CACHE_DIR, "icons", "a.png"))
        write(os.path.join(icons.CACHE_DIR, "theme", "logo.png"))
        core._save_json(icons.INDEX, {"stamp": "old", "icons": {"T:a": "a.png", "T:gone": "gone.png"},
                                      "theme": ["logo.png"]})
        game = tempfile.mkdtemp(dir=TEMP)
        write(os.path.join(game, "DG", "Content", "Paks", "pakchunk0-Windows.utoc"), b"not a container")
        for where in (None, game):
            art = icons.build(where, {})
            self.assertEqual((art["icons"], art["theme"]), ({"T:a": "a.png"}, ["logo.png"]))


if __name__ == "__main__":
    unittest.main()
