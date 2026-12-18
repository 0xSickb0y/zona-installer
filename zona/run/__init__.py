# `zona run`: start the game straight away, without opening Mod Organizer 2's window.
#
# MO2 still runs: its virtual file system is what puts ZONA's mods into the game folder, so the
# game is launched the way MO2's own desktop shortcuts do it ("moshortcut://:<executable>"). MO2
# starts without a window, runs that executable with the mods applied and exits with the game.
# --vanilla is the only way around MO2, and it starts plain Anomaly with no mods at all.

import re
import time
from pathlib import Path
from zona.core import utils
from zona.setup import runner
from zona.core.log import logger
from zona.install import ARTIFACTS, mo2_installed, profiles_installed, modpack_installed


DEFAULT_EXECUTABLE = "Anomaly (DX11-AVX)"


def mo2_executables(mo2_dir):
    """MO2's configured executables as {title: binary path}, in MO2's order.

    Read from ModOrganizer.ini's [customExecutables] section ("3\\title=Anomaly (DX11-AVX)",
    "3\\binary=Z:/.../AnomalyDX11AVX.exe"). Returns {} if the INI can't be read.
    """
    try:
        text = (mo2_dir / "ModOrganizer.ini").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return {}
    entries, in_section = {}, False
    for line in text.splitlines():
        if line.startswith("["):
            in_section = line.strip() == "[customExecutables]"
            continue
        match = re.match(r"(\d+)\\(title|binary)=(.*)", line) if in_section else None
        if match:
            entries.setdefault(int(match[1]), {})[match[2]] = match[3].strip()
    return {e["title"]: e.get("binary", "") for _, e in sorted(entries.items()) if e.get("title")}


def mo2_profiles(mo2_dir):
    """Names of the MO2 profiles (the folders in mo2/profiles)."""
    profiles_dir = mo2_dir / "profiles"
    return sorted(p.name for p in profiles_dir.iterdir() if p.is_dir()) if profiles_dir.is_dir() else []


def wine_to_unix(path):
    """'Z:/run/media/x/game.exe' or 'Z:\\run\\media\\x\\game.exe' -> Path('/run/media/x/game.exe').
    Only the Z: drive (Wine's view of /) can be mapped without looking inside the prefix."""
    path = path.replace("\\", "/")
    if re.match(r"[Zz]:/", path):
        return Path(path[2:])
    return None


def pick_executable(executables, requested):
    """The executable title to launch, or None (with an error logged)."""
    titles = list(executables)
    if requested:
        if requested in executables:
            return requested
        logger.error(f"- [Mod Organizer 2 has no executable called '{requested}']")
        logger.error(f"- [Available: {', '.join(titles)}]")
        return None
    if DEFAULT_EXECUTABLE in executables:
        return DEFAULT_EXECUTABLE
    return titles[utils.choose("executables", titles, default=0)]


def run(paths, executable=None, profile=None, vanilla=False):
    start = time.perf_counter()
    completed = False
    try:
        _mo2 = next(a for a in ARTIFACTS if a["id"] == "mo2")
        MO2_DIR = Path(_mo2["dest"].format(**paths))
        MO2_PATH = MO2_DIR / "ModOrganizer.exe"
        WINE_PREFIX_DIR = paths["wine_prefix_dir"]

        if not (Path(WINE_PREFIX_DIR) / "drive_c").is_dir():
            logger.error(f"- [No Wine prefix at '{WINE_PREFIX_DIR}': run 'zona install' first (or pick one with -p)]")
            raise SystemExit(1)

        if not mo2_installed(MO2_DIR):
            logger.error(f"- [Mod Organizer 2 not installed in '{MO2_DIR}', aborting]")
            raise SystemExit(1)

        if not profiles_installed(MO2_DIR / "profiles") or not modpack_installed(MO2_DIR):
            logger.error(f"- [ZONA modpack not installed in '{MO2_DIR}': run 'zona install' first]")
            raise SystemExit(1)

        executables = mo2_executables(MO2_DIR)
        if not executables:
            logger.error(f"- [No executables configured in '{MO2_DIR / 'ModOrganizer.ini'}']")
            raise SystemExit(1)

        title = pick_executable(executables, executable)
        if title is None:
            raise SystemExit(1)

        if vanilla:
            exe = wine_to_unix(executables[title])
            if exe is None or not exe.is_file():
                logger.error(f"- [Could not find the file behind '{title}': {executables[title]}]")
                raise SystemExit(1)
            logger.warning("- [--vanilla: Mod Organizer 2 is bypassed, the game starts WITHOUT any ZONA mods]")
            if not runner.run_exe(exe, str(exe.parent), WINE_PREFIX_DIR, paths, detach=True):
                logger.error(f"- [Could not launch {exe.name}, aborting]")
                raise SystemExit(1)
            completed = True
            return

        mo2_args = []
        if profile:
            if profile not in mo2_profiles(MO2_DIR):
                logger.error(f"- [Mod Organizer 2 has no profile called '{profile}']")
                logger.error(f"- [Available: {', '.join(mo2_profiles(MO2_DIR))}]")
                raise SystemExit(1)
            mo2_args += ["-p", profile]  # MO2 2.5: "use the given profile (defaults to last used)"
        mo2_args.append(f"moshortcut://:{title}")

        logger.info(f"- [Starting '{title}'" + (f" with profile '{profile}'" if profile else "") + " through Mod Organizer 2]")
        if not runner.run_exe(MO2_PATH, str(MO2_DIR), WINE_PREFIX_DIR, paths, detach=True, args=mo2_args):
            logger.error(f"- [Could not launch '{title}', aborting]")
            raise SystemExit(1)

        completed = True
    finally:
        if completed:
            duration = time.perf_counter() - start
            logger.info(f"- [zona run completed in {duration:.2f}s]")
