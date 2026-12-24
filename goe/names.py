"""Item names and descriptions from the player's own install.

The game ships its English text as a plain JSON file (DG.archive), so no pak
unpacking is needed. Items without a matching entry get a readable version of
their internal row name.
"""
import json
import re

ARCHIVE = r"DG\Content\Localization\DG\en-US\DG.archive"


def _norm(s):
    return re.sub(r"[^a-z0-9]", "", s.lower())


def pretty(row):
    s = row.split(".")[-1].replace("_", " ")
    s = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", s).strip()
    return s[:1].upper() + s[1:] if s else row


# Rows whose text key is spelled differently from the row name.
ALIASES = {
    "regular": "regularammo", "huntersvision": "vision", "skilledcraftsman": "craftsmen",
    "caliberadaptation": "caliber", "patientshot": "patient", "lifetopowder": "lifetopowder",
    "ritualslice": "slice", "godsprotection": "protection", "circusequipment": "circus",
    "continuousbullettime": "contbullettime", "fastreflexes": "reflexes",
    "estushealth": "healthflask", "knifebowie": "knife", "chamberenchant": "enchant",
    "maxstamina": "maxstaminatalisman", "grind": "grindstone",
}


def candidates(row):
    """Spellings to try, best first. The game's row names and text keys differ in small ways."""
    base = _norm(row)
    out = [base, ALIASES.get(base), base.replace("body", "suit")]
    pre = re.match(r"w(\d+)p(?=[a-z])", base)
    if pre:  # pre-order guns: W1P_Duster is Weapon_W1Preorder
        out.insert(0, f"w{pre.group(1)}preorder")
    if row.startswith("MOH_"):
        out.append("photo" + base[3:])
    if base.startswith("hardmemorygs"):
        out.append("gshardmemory" + base[len("hardmemorygs"):])
    elif base.startswith("hardmemory"):
        out.append("generichm" + base[len("hardmemory"):])
    stripped = re.sub(r"^(bottle|pills|syringe)", "", base)
    out += [stripped, stripped.replace("pills", ""), stripped.replace("syringe", "") + "syringe"]
    if base.startswith("grenade"):
        out.append(base[len("grenade"):] + "grenade")
    out.append(base.replace("throwable", "throwing"))
    out.append(base.replace("throwabletomahawk", "tomahawk"))
    return [c for c in dict.fromkeys(out) if c]


class Names:
    def __init__(self, game_dir=None):
        self.names, self.descriptions = {}, {}
        if not game_dir:
            return
        try:
            with open(f"{game_dir}\\{ARCHIVE}", "rb") as f:
                raw = f.read()
            data = json.loads(raw.decode("utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig"))
        except (OSError, ValueError):
            return
        def listed(node, key):
            value = node.get(key)
            return [x for x in value if isinstance(x, dict)] if isinstance(value, list) else []

        stack = [data] if isinstance(data, dict) else []
        while stack:
            node = stack.pop()
            stack += listed(node, "Subnamespaces")
            if node.get("Namespace") not in ("ST_Item", "ST_Weapon", "ST_Ability"):
                continue
            for child in listed(node, "Children"):
                translation = child.get("Translation")
                key = str(child.get("Key", ""))
                text = translation.get("Text", "") if isinstance(translation, dict) else ""
                for suffix, target in (("_DisplayName", self.names), ("_GameplayDescription", self.descriptions)):
                    if key.endswith(suffix) and text:
                        parts = key[:-len(suffix)].split("_")[1:]  # drop Item_ / Weapon_ / Ability_
                        # "Talisman_WeightLoss" answers to weightloss and talismanweightloss
                        for i in range(len(parts)):
                            target.setdefault((node["Namespace"], _norm("".join(parts[i:]))), text)

    def _find(self, source, table, row):
        order = ["ST_Item", "ST_Weapon", "ST_Ability"]
        if "Weapon" in table and "Enchant" not in table and "Ammo" not in table:
            order = ["ST_Weapon", "ST_Item", "ST_Ability"]
        elif "Abilit" in table:
            order = ["ST_Ability", "ST_Item", "ST_Weapon"]
        for key in candidates(row):
            for ns in order:
                if (ns, key) in source:
                    return source[(ns, key)]
        return None

    def text(self, table, row):
        """The game's own name for a row, or None."""
        return self._find(self.names, table, row)

    def name(self, table, row):
        return self._find(self.names, table, row) or pretty(row)

    def description(self, table, row):
        return self._find(self.descriptions, table, row) or ""
