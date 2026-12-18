import re
import vdf
import zlib
import shutil
import subprocess
from pathlib import Path
from zona.core.log import logger
from zona.install import ARTIFACTS
from zona.core import config, utils
from zona.setup import path_ops, runner



SHORTCUT_NAME = "S.T.A.L.K.E.R.: ZONA"  # title shown in the Steam library
SHORTCUT_SORT_AS = "S.T.A.K.E.R.: ZONA"  # Steam's "Custom Sort Name"
STEAM_ASSETS = Path(__file__).parent.parent / "assets" / "steam"
SHORTCUT_ICON = "zona_splash_icon.png"
# Library artwork, copied into userdata/<user>/config/grid/ as <appid><suffix>.<png|jpg>
GRID_ARTWORK = {
    "p": "cover_600x900.jpg",              # cover (portrait capsule)
    "": "wide-cover_920x430.jpg",         # wide cover
    "_hero": "background_3840x1240.jpg",   # background
    "_logo": "logo_720x720.png",           # logo over the background
}
FLATPAK_APP_ID = "com.valvesoftware.Steam"


def steam_running():
    """True if a Steam client is running (it would overwrite our edits when it exits)."""
    try:
        return subprocess.run(["pgrep", "-x", "steam"], capture_output=True).returncode == 0
    except OSError:
        return False


def shortcut_appid(exe, name):
    """The 32-bit id Steam gives a non-Steam shortcut: crc32 of the quoted exe path + title, high bit set."""
    return zlib.crc32(f'"{exe}"{name}'.encode()) | 0x80000000


def mo2_launch_args(executable=None, profile=None):
    """MO2 arguments that make the shortcut start an executable directly (like `zona run`):
    ['-p "<profile>"', '"moshortcut://:<executable>"']. Empty list = open MO2's window."""
    if not executable:
        return []
    args = [f'-p "{profile}"'] if profile else []
    return args + [f'"moshortcut://:{executable}"']


def with_mo2_args(launch_options, mo2_args):
    """Put zona's MO2 arguments right after %command%, replacing any earlier ones (a previous
    `zona steam -e`). Everything else in the launch options (the user's own variables,
    gamemoderun, ...) is kept. Options without %command% get one, since the args need it."""
    if "%command%" not in launch_options:
        launch_options = f"{launch_options} %command%".strip()
    before, _, after = launch_options.partition("%command%")
    after = re.sub(r'\s*"moshortcut://[^"]*"', "", after)
    after = re.sub(r'\s*-p\s+"[^"]*"', "", after)
    added = "".join(f" {arg}" for arg in mo2_args)
    return f"{before}%command%{added}{after}"


def add_shortcut(shortcuts_file, name, exe, start_dir, launch_options, icon="", sort_as="", mo2_args=()):
    """Add the shortcut to a user's shortcuts.vdf, or refresh it if one with this name exists.

    `launch_options` is only used for a new shortcut, or one whose launch options don't hold
    %command%; otherwise the existing ones are kept (they may hold the user's own settings) and
    only zona's MO2 arguments (`mo2_args`) after %command% are updated.
    """
    appid = shortcut_appid(exe, name)
    raw = shortcuts_file.read_bytes() if shortcuts_file.exists() else b""
    data = vdf.binary_loads(raw) if raw else {}
    shortcuts = data.setdefault("shortcuts", {})

    slot = next((k for k, v in shortcuts.items() if v.get("AppName", v.get("appname")) == name), None)
    if slot is None:
        slot = str(max((int(k) for k in shortcuts if k.isdigit()), default=-1) + 1)
        shortcuts[slot] = {
            "icon": "", "ShortcutPath": "", "LaunchOptions": "", "IsHidden": 0,
            "AllowDesktopConfig": 1, "AllowOverlay": 1, "OpenVR": 0, "Devkit": 0,
            "DevkitGameID": "", "DevkitOverrideAppID": 0, "LastPlayTime": 0,
            "FlatpakAppID": "", "tags": {},
        }
    # only these fields are ours; anything else the user customized (tags, ...) is kept
    entry = shortcuts[slot]
    current = next((v for k, v in entry.items() if k.lower() == "launchoptions"), "")
    base = current if "%command%" in current else launch_options
    fields = {
        "appid": appid - 2**32,  # stored as signed 32-bit int
        "AppName": name,
        "Exe": f'"{exe}"',
        "StartDir": f'"{start_dir}"',
        "LaunchOptions": with_mo2_args(base, mo2_args) if (mo2_args or "%command%" in base) else base,
        "icon": icon,
        "sortas": sort_as,
    }
    for key, value in fields.items():
        # Steam writes 'AppName'/'Exe', older files may say 'appname'/'exe': update whichever exists
        existing = next((k for k in entry if k.lower() == key.lower()), key)
        entry[existing] = value

    shortcuts_file.parent.mkdir(parents=True, exist_ok=True)
    shortcuts_file.write_bytes(vdf.binary_dumps(data))
    return appid


def install_artwork(user, appid):
    """Copy the library artwork and the icon into the user's grid folder.
    Returns the icon's path (for the shortcut's 'icon' field), or None on failure."""
    grid = user / "config" / "grid"
    try:
        grid.mkdir(parents=True, exist_ok=True)
        for suffix, asset in GRID_ARTWORK.items():
            name = f"{appid}{suffix}"
            # an older .jpg/.webp for the same slot could win over ours: remove it
            for old in grid.glob(f"{name}.*"):
                if old.suffix.lower() in (".jpg", ".jpeg", ".webp", ".png") and old.stem == name:
                    old.unlink()
            # keep the real image type; Steam's grid reads .png and .jpg (not .jpeg)
            extension = ".jpg" if Path(asset).suffix.lower() in (".jpg", ".jpeg") else ".png"
            shutil.copy2(STEAM_ASSETS / asset, grid / f"{name}{extension}")
        icon = grid / f"{appid}_icon.png"
        shutil.copy2(STEAM_ASSETS / SHORTCUT_ICON, icon)
    except OSError as error:
        logger.error(f"- [Could not copy the Steam artwork into '{grid}': {error}]")
        return None
    return icon


def set_compat_tool(config_vdf, appid, tool):
    """Force `tool` as the compatibility tool of the shortcut in Steam's config.vdf.
    Returns False if the file has no CompatToolMapping section."""
    text = config_vdf.read_text(encoding="utf-8")
    section = re.search(r'"CompatToolMapping"\s*\{', text)
    if section is None:
        return False

    start, depth = section.end(), 1
    for end in range(start, len(text)):  # find the closing brace of the section
        depth += {"{": 1, "}": -1}.get(text[end], 0)
        if depth == 0:
            break
    block = text[start:end]

    entry = re.search(rf'"{appid}"\s*\{{[^}}]*\}}', block)
    if entry:  # already mapped: just make sure it points at our tool
        fixed = re.sub(r'("name"\s*)"[^"]*"', rf'\1"{tool}"', entry.group(0))
        block = block.replace(entry.group(0), fixed)
    else:
        block += (
            f'\t"{appid}"\n\t\t\t\t\t{{\n'
            f'\t\t\t\t\t\t"name"\t\t"{tool}"\n'
            f'\t\t\t\t\t\t"config"\t\t""\n'
            f'\t\t\t\t\t\t"priority"\t\t"250"\n'
            f'\t\t\t\t\t}}\n\t\t\t\t'
        )
    config_vdf.write_text(text[:start] + block + text[end:], encoding="utf-8")
    return True


def add_to_library(paths, executable=None, profile=None):
    """Add Mod Organizer 2 to Steam's library as a non-Steam game, forced to GE-Proton and
    pointed at the prefix zona installed. Returns True on success.

    With `executable` (an MO2 executable title, e.g. 'Anomaly (DX11-AVX)') the shortcut starts
    that executable directly, like `zona run`: MO2 runs without its window. Without it the
    shortcut opens MO2, which also undoes an earlier `executable`. `profile` picks the MO2
    profile for `executable`.
    """
    if steam_running():
        logger.error("- [Steam is running: close it completely and run this again]")
        return False

    root = path_ops.find_steam_root()
    if root is None:
        logger.error("- [Steam install not found]")
        return False

    proton = runner.get_proton(paths)
    if proton is None:
        return False
    tool = compat_tool_name(proton.parent)
    steam_proton = proton in path_ops.find_steam_protons()  # installed by Steam itself

    prefix_path = Path(paths["wine_prefix_dir"]).resolve()
    # Accept either the pfx directory itself or its parent.
    if (prefix_path / "drive_c").is_dir():
        pfx = prefix_path
    elif (prefix_path / "pfx" / "drive_c").is_dir():
        pfx = prefix_path / "pfx"
    else:
        logger.error(f"- [Could not locate Proton pfx/drive_c inside '{prefix_path}']")
        return False

    mo2 = next(a for a in ARTIFACTS if a["id"] == "mo2")
    anomaly = next(a for a in ARTIFACTS if a["id"] == "anomaly")
    mo2_dir = Path(mo2["dest"].format(**paths))
    anomaly_dir = Path(anomaly["dest"].format(**paths))

    if not path_ops.verify_existing_file("ModOrganizer.exe", INSTALL_DIR=mo2_dir):
        logger.error(f"- [ModOrganizer.exe not found inside '{mo2_dir}']")
        return False
    exe = mo2_dir / "ModOrganizer.exe"

    if executable or profile:
        from zona.run import mo2_executables, mo2_profiles  # here: zona.run imports zona.install
        if not executable:
            logger.error("- [--profile needs -e: it picks the profile the game starts with]")
            return False
        executables = mo2_executables(mo2_dir)
        if executable not in executables:
            logger.error(f"- [Mod Organizer 2 has no executable called '{executable}']")
            logger.error(f"- [Available: {', '.join(executables) or 'none'}]")
            return False
        if profile and profile not in mo2_profiles(mo2_dir):
            logger.error(f"- [Mod Organizer 2 has no profile called '{profile}']")
            logger.error(f"- [Available: {', '.join(mo2_profiles(mo2_dir))}]")
            return False
    mo2_args = mo2_launch_args(executable, profile)

    users = sorted(p for p in (root / "userdata").iterdir() if p.name.isdigit() and p.name != "0")
    if not users:
        logger.error(f"- [No Steam user found in '{root / 'userdata'}': log in to Steam once first]")
        return False

    # Flatpak Steam is sandboxed: it must be allowed to see the install folder and GE-Proton
    # (zona links GE-Proton into compatibilitytools.d; the link target must be visible too).
    if path_ops.is_flatpak_steam(root):
        logger.info("- [Flatpak Steam detected]")
        folders = [Path(paths["install_dir"]), Path(paths["wine_prefix_dir"]).resolve().parent]
        folders += [] if steam_proton else [proton.parent.resolve()]
        if not ensure_flatpak_access(folders):
            return False

    # Steam only offers tools that live in its compatibilitytools.d
    # (Steam's own Protons in steamapps/common are always offered, they need no link. Neither do
    # system-wide tools like proton-cachyos for native Steam, which scans those folders itself;
    # Flatpak Steam can't see them, so they get linked there.)
    tools_dir = root / "compatibilitytools.d"
    native_system_proton = path_ops.is_system_proton(proton) and not path_ops.is_flatpak_steam(root)
    if not steam_proton and not native_system_proton and not proton.resolve().is_relative_to(tools_dir.resolve()):
        if not path_ops.link_directory(tools_dir / proton.parent.name, proton.parent):
            return False

    # the shortcut itself, for every Steam account
    appid = shortcut_appid(exe, SHORTCUT_NAME)
    launch_options = f'WINEDLLOVERRIDES="{runner.DLL_OVERRIDES}" %command%' if runner.DLL_OVERRIDES else ""
    for user in users:
        icon = install_artwork(user, appid)
        if icon is None:
            return False
        logger.info(f"- [Steam artwork installed for Steam user {user.name}]")

        shortcuts_file = user / "config" / "shortcuts.vdf"
        if shortcuts_file.exists():
            path_ops.backup_file(shortcuts_file)
        try:
            add_shortcut(shortcuts_file, SHORTCUT_NAME, exe, mo2_dir, launch_options, str(icon), SHORTCUT_SORT_AS, mo2_args)
        except (OSError, SyntaxError, ValueError) as error:
            logger.error(f"- [Could not update '{shortcuts_file}': {error}]")
            return False
        logger.info(f"- [Shortcut '{SHORTCUT_NAME}' written for Steam user {user.name}]")

    if executable:
        logger.info(f"- [The shortcut starts '{executable}' directly"
                    + (f" with profile '{profile}'" if profile else "")
                    + " (undo with 'zona steam' or 'zona mo2 --steam')]")
    else:
        logger.info("- [The shortcut opens Mod Organizer 2]")

    # force GE-Proton for it
    config_vdf = root / "config" / "config.vdf"
    path_ops.backup_file(config_vdf)
    try:
        if set_compat_tool(config_vdf, appid, tool):
            logger.info(f"- [Compatibility tool set to {tool}]")
        else:
            logger.warning(f"- [No CompatToolMapping in config.vdf: pick {tool} in the shortcut's Properties > Compatibility]")
    except OSError as error:
        logger.error(f"- [Could not update '{config_vdf}': {error}]")
        return False

    # Verify the Anomaly folder.
    if not anomaly_dir.is_dir():
        logger.error(f"- [Anomaly folder missing: {anomaly_dir}]")
        return False

    logger.info("- [ZONA prefix successfully connected to Steam]")
    logger.info(f"- [Done. Start Steam: '{SHORTCUT_NAME}' is in your library]")
    return True


def flatpak_filesystems():
    """The filesystem permissions of Flatpak Steam: its own plus the user's overrides."""
    tokens = []
    for command in (
        ["flatpak", "info", "--show-permissions", FLATPAK_APP_ID],
        ["flatpak", "override", "--user", "--show", FLATPAK_APP_ID],
    ):
        try:
            output = subprocess.run(command, capture_output=True, text=True, timeout=30).stdout
        except (OSError, subprocess.TimeoutExpired):
            continue
        for line in output.splitlines():
            if line.startswith("filesystems="):
                tokens += [t for t in line.split("=", 1)[1].split(";") if t]
    return tokens


def flatpak_can_write(path, tokens):
    """True if Flatpak Steam can read and write `path` (its own data dir, 'home', 'host' or a parent folder)."""
    path = Path(path).resolve()
    if path.is_relative_to(Path(path_ops.FLATPAK_STEAM_APP_DIR).expanduser().resolve()):
        return True
    for token in tokens:
        name, _, mode = token.partition(":")
        if name.startswith("!") or mode == "ro":
            continue
        if name == "host":
            return True
        if name == "home" and path.is_relative_to(Path.home().resolve()):
            return True
        if name.startswith(("/", "~")) and path.is_relative_to(Path(name).expanduser().resolve()):
            return True
    return False


def ensure_flatpak_access(folders):
    """Make sure Flatpak Steam can use `folders`; offer to grant access if not. Returns True if it can."""
    tokens = flatpak_filesystems()
    missing = [folder for folder in folders if not flatpak_can_write(folder, tokens)]
    if not missing:
        return True

    logger.warning("- [Flatpak Steam cannot access these folders (it runs sandboxed):]")
    for folder in missing:
        print(f"{'':9} - {folder}")
    commands = [["flatpak", "override", "--user", f"--filesystem={folder}", FLATPAK_APP_ID] for folder in missing]
    if not utils.yes_or_no("Grant Flatpak Steam access to them? [Y/n] >>> ", default=True):
        logger.error("- [Without access Steam cannot start ZONA. To grant it later, run:]")
        for command in commands:
            print(f"{'':9}   {' '.join(command)}")
        return False

    for command in commands:
        try:
            subprocess.run(command, check=True, capture_output=True, text=True)
        except (OSError, subprocess.CalledProcessError) as error:
            logger.error(f"- [Could not run '{' '.join(command)}': {error}]")
            return False
        logger.info(f"- [Granted Flatpak Steam access to '{command[3].split('=', 1)[1]}']")
    return True


def find_library(path):
    """The Steam library folder that contains `path`, or None.
    Valid means: listed in Steam's libraryfolders.vdf and has a 'steamapps' folder."""
    if path_ops.find_steam_root() is None:
        logger.error("- [Steam install not found]")
        return None
    path = Path(path).resolve()
    for library in path_ops.steam_libraries():
        if path.is_relative_to(library.resolve()) and (library / "steamapps").is_dir():
            return library
    return None


def compat_tool_name(tool_dir):
    """The name Steam uses for a compatibility tool in config.vdf's CompatToolMapping.

    Custom tools (GE-Proton) declare it in compatibilitytool.vdf. Steam's own Protons don't
    ship one; their names follow the folder: 'Proton - Experimental' -> proton_experimental,
    'Proton Hotfix' -> proton_hotfix, 'Proton 11.0' -> proton_11.
    """
    tool_dir = Path(tool_dir)
    manifest = tool_dir / "compatibilitytool.vdf"
    if manifest.is_file():
        try:
            tools = vdf.loads(manifest.read_text(encoding="utf-8"))["compatibilitytools"]["compat_tools"]
            return next(iter(tools))
        except (OSError, SyntaxError, KeyError, StopIteration):
            pass

    name = tool_dir.name
    if name == "Proton - Experimental":
        return "proton_experimental"
    if name == "Proton Hotfix":
        return "proton_hotfix"
    version = re.fullmatch(r"Proton (\d+)\.\d+.*", name)
    if version:
        return f"proton_{version.group(1)}"
    return name


def default_install_dir():
    """Where ZONA goes when Steam integration is on and no -i was given:
    <Steam root>/steamapps/common/<project name>. None if Steam is not found."""
    root = path_ops.find_steam_root()
    if root is None:
        logger.error("- [Steam install not found]")
        return None
    return root / "steamapps" / "common" / config.read_toml_configs()["project"]["name"]


def place_prefix(steam_dir, real_dir):
    """Keep the shortcut's prefix in `real_dir` (<library>/steamapps/compatdata/<appid>, the install's
    Steam library) and make Steam's fixed location `steam_dir` (<Steam root>/steamapps/compatdata/<appid>)
    a symlink to it. A prefix already there is moved over instead of being rebuilt: Steam's folder itself,
    or wherever its symlink pointed before. Returns True on success."""
    steam_dir, real_dir = Path(steam_dir), Path(real_dir)
    try:
        if steam_dir.is_symlink() and steam_dir.resolve() == real_dir.resolve():
            return True
        current = steam_dir.resolve() if steam_dir.is_symlink() else steam_dir
        has_current = (current / "pfx" / "drive_c").is_dir()
        has_real = (real_dir / "pfx" / "drive_c").is_dir()
        if has_current and has_real:
            logger.warning(f"- [A prefix exists in both '{current}' and '{real_dir}', using the second]")
        elif has_current:
            logger.info(f"- [Moving the existing prefix from '{current}' to '{real_dir}' (this can take a while)]")
            if real_dir.exists():
                real_dir.rmdir()  # an empty leftover; a non-empty one raises and is left alone
            real_dir.parent.mkdir(parents=True, exist_ok=True)
            path_ops.move_directory(current, real_dir)
        # Nothing is created for a fresh install: the link may point at the missing folder until
        # `zona setup` creates it.
    except OSError as error:
        logger.error(f"- [Could not prepare the prefix in '{real_dir}': {error}]")
        return False
    return path_ops.link_directory(steam_dir, real_dir)


def adopt_prefix(target, candidates):
    """Move the first existing prefix among `candidates` (folders holding pfx/drive_c) to `target`,
    unless `target` already has one. A symlink at `target` (left by an earlier zona version) is
    replaced by the folder it pointed to. Returns False if a move fails."""
    target = Path(target)
    try:
        if target.is_symlink():
            linked = target.resolve()
            target.unlink()
            candidates = [linked, *candidates]
        if (target / "pfx" / "drive_c").is_dir():
            return True
        source = next((Path(c) for c in candidates if (Path(c) / "pfx" / "drive_c").is_dir()), None)
        if source is None:
            return True
        logger.info(f"- [Moving the existing prefix from '{source}' to '{target}' (this can take a while)]")
        if target.exists():
            target.rmdir()  # an empty leftover; a non-empty one raises and is left alone
        target.parent.mkdir(parents=True, exist_ok=True)
        path_ops.move_directory(source, target)
    except OSError as error:
        logger.error(f"- [Could not move the prefix to '{target}': {error}]")
        return False
    return True


def has_shortcut(exe):
    """True if any Steam user has a non-Steam shortcut pointing at `exe`."""
    root = path_ops.find_steam_root()
    if root is None:
        return False
    target = str(Path(exe))
    for shortcuts_file in (root / "userdata").glob("*/config/shortcuts.vdf"):
        try:
            shortcuts = vdf.binary_loads(shortcuts_file.read_bytes()).get("shortcuts", {})
        except (OSError, SyntaxError, ValueError):
            continue
        for entry in shortcuts.values():
            exe_field = next((v for k, v in entry.items() if k.lower() == "exe"), "")
            if str(exe_field).strip('"') == target:
                return True
    return False


def shortcut_prefix(paths):
    """The prefix Steam will use for the ZONA shortcut, or None:
    <Steam root>/steamapps/compatdata/<appid>/pfx"""
    root = path_ops.find_steam_root()
    if root is None:
        logger.error("- [Steam install not found]")
        return None
    mo2 = next(a for a in ARTIFACTS if a["id"] == "mo2")
    exe = Path(mo2["dest"].format(**paths)) / "ModOrganizer.exe"
    appid = shortcut_appid(exe, SHORTCUT_NAME)
    return root / "steamapps" / "compatdata" / str(appid) / "pfx"