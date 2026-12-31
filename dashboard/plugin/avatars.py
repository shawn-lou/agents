"""Resolve Codex subagent identicons from local desktop resources, without running app code."""

import base64
import hashlib
import json
import os
from pathlib import Path
import struct

# Ordered dark-palette content IDs from desktop 26.1218.102019. File names vary
# between builds. The plugin distributes no client artwork.
DARK_PALETTE = (
    "001bf4d89600e06958b18da4e8e568d9bfc32a4653b1db08eced2b3ba908f5bf",
    "0ae0a9941104251aa0a148ad27836aa93780744a15172d5c4e3eb28b01b13ed5",
    "d699d8b74d60d1b331c442831b75d057c85de81ab8a20a763e17756e415f2572",
    "8f6a685fc61bf10e8dca4bb82c43894555e59c322032bba03ce2718cdb060d44",
    "ca3438b3dfee61284dbfa1461e3145982713e6fc3261c924eafb6fb70c32f2e8",
    "f8c57db9d21c14299b8e0a823ac3f2816d87358af09cf81f07ff30cba92891fc",
    "fc3107d797c7aa3fc71852740141b6855cba426f6e2ea1797f04ee2dd84a30d0",
    "4646c689d8b2f8b8cdf6a49f2aca3946780dcb22f276340334cc2440c6c1f160",
    "d03b4c5aa4b9329bae752c5e55a9f8cfe99879452df3a3374b60af65fec7ba74",
    "b705b3399177af6fb53e7be7d18c8575ce1380951dd2d42fdcb4770533be68fd",
    "7ec8a9880cf663d134e24cf240b666c5414902c1f914e5e5e1ad7e69365b409a",
    "5e3df3b5459b7726f887ee9cf4ce5431f55fe6a279915cb0e3663f675f5260e8",
    "23506566602e5707e5141984840f2d6e212d15b696b8722fa209133dc802a761",
    "e532454bf77a62794899c0a769825d56627fec48be82f821a78d54c4c34116ff",
    "555e788eea0538af156313ce35e1306404078d66209e426c8a5dd6d9cb6d3b7e",
    "286710c4242cc4aa3f9b2a321d2aae232c5b3126a748922a592e87cd19afd665",
    "bc8824a3c65445c750f6b8f1c443c304678a48903fe46b622d01ed17520458e2",
    "35e5b2dfa945c2dda3e8a1d0de2de52b756383115f460c49a103462c88db98a8",
    "f1a5f3beb793f1f3c1edac8ff9a6ec7f66d338a75f34ae6561ec91ba9bedccae",
    "183e7c2efa981041cb37afe806c84a27922668ac54217b109e906642a4da1e34",
    "b9f76e82e215ea4f8f241903be8322700159d4bbb8070dd82c19546da9b38a2d",
    "9ea803114b80b88c4a9d09db1e03f15ea3895a56433634e62271a8118de7ec2e",
    "c19b50958815f3783c0ebab623610f549fb66e19779cc2a2c336de339ad60c66",
    "8129e46925a099911386e06206e837de513ba77f30ad7bcf60df447f94eaab26",
    "a49ae215adc7fb97166a4667be886d54104e97fbcd6f3abbc346f073932a5583",
    "9213f991d3f397726b6a7cf132a44d2479009e062da0aab963578c4405adddf9",
    "b9047934d44c3915a370471e3b1dc88d7f0b049f63e812d9c20dce3dd7d14d70",
    "a2c8f0a856d44c1cb174d2f4c19b1f2709da16b7743fa874e49240775410500b",
)


def avatar_slot(thread):
    """The desktop seed is a canonical ASCII thread UUID, independent of nickname."""
    value = 0
    for char in thread:
        value = (value * 31 + ord(char)) % 2147483647
    return value % len(DARK_PALETTE)


def _load(archive, wanted):
    # ASAR stores a length-prefixed JSON index followed by packed file data.
    with archive.open("rb") as stream:
        tag, size, _, length = struct.unpack("<IIII", stream.read(16))
        if tag != 4 or not 0 < length <= size - 8 <= 32 * 1024 * 1024:
            return {}
        index = json.loads(stream.read(length))
        assets = index["files"]["webview"]["files"]["assets"]["files"]
        slots = {digest: i for i, digest in enumerate(DARK_PALETTE) if i in wanted}
        result = {}
        for name, entry in assets.items():
            if not name.endswith(".svg") or "offset" not in entry:
                continue
            digest = entry.get("integrity", {}).get("hash")
            if digest not in slots or not 0 < entry["size"] <= 65536:
                continue
            stream.seek(8 + size + int(entry["offset"]))
            svg = stream.read(entry["size"])
            if hashlib.sha256(svg).hexdigest() == digest:
                result[slots[digest]] = base64.b64encode(svg).decode("ascii")
        return result


def avatar_images(data):
    # The app resource is loaded once before any teams are known. Private
    # snapshots only include the slots actually used by their subagents.
    wanted = set(range(len(DARK_PALETTE))) if data is None else {
        a["avatarSlot"] for s in data["sessions"] for a in s["agents"] if "avatarSlot" in a
    }
    if not wanted:
        return {}
    configured = os.environ.get("CODEX_ELECTRON_RESOURCES_PATH")
    folders = [Path(configured)] if configured else [
        root / app / "Contents/Resources"
        for root in (Path("/Applications"), Path.home() / "Applications")
        for app in ("ChatGPT.app", "Codex.app")
    ]
    for folder in folders:
        try:
            icons = _load(folder / "webview.asar", wanted)
            if icons:
                return icons
        except (OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError, struct.error):
            continue
    return {}
