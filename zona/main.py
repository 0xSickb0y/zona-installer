import os
import sys
import shutil
from pathlib import Path
from zona import mo2
from zona import run
from zona import keybinds
from zona.mo2 import stylesheet
from zona import setup
from zona import install
from zona import download
from zona.install import steam
from zona.setup import path_ops
from zona.core import config, utils, banner, progress
from zona.core.log import logger, setup_logging


WINE_COMMANDS = {"setup", "install", "mo2", "run"}  # commands that run Proton's Wine


def main():
    setup_logging()
    args = config.cli_arguments()
    if args.command in WINE_COMMANDS:
        restart_in_fhs()
    version = config.get_project_version()
    paths = path_ops.resolve_paths(
        config.read_toml_configs(),
        getattr(args, "install_dir", None),
        getattr(args, "archives_dir", None),
        getattr(args, "runners_dir", None),
        getattr(args, "proton_prefix", None),
        getattr(args, "runner", None),
    )
    if getattr(args, "runner", None) and getattr(args, "runners_dir", None):
        logger.warning("- [-s is ignored when -r is given: the -r runner is used]")
    # --clean-hud / --bhs-hud, else config.toml's default (clean)
    paths["hud"] = getattr(args, "hud", None) or config.read_toml_configs()["choices"]["hud"]["default"]
    # --modded-exes regular|mt, else config.toml's default (regular)
    paths["exes"] = getattr(args, "modded_exes", None) or config.read_toml_configs()["choices"]["exes"]["default"]
    # --mo2-profile potato|sss21|sss23.5 (None = config.toml's default, applied when the .ini is written)
    paths["mo2_profile"] = getattr(args, "mo2_profile", None)

    print(f"S.T.A.L.K.E.R.: Anomaly - ZONA modpack v{version} installer for Linux.")

    if not args.no_banner:
        banner.show_banner(version)

    if args.command == "download":
        logger.info("- [Downloading ZONA archives and verifying checksums]\n")
        download.download_only(paths)

    if args.command == "setup":
        logger.info("- [Initializing ZONA modpack environment setup]\n")
        if not args.proton_prefix and not adopt_legacy_prefix(paths):
            raise SystemExit(1)
        setup.run(paths)

    if args.command == "install":
        logger.info("- [Initializing ZONA modpack installation]\n")
        if not check_hud_profile(args, paths):
            raise SystemExit(1)
        if args.steam and args.proton_prefix:
            logger.error("- [-p can't be combined with --steam: Steam decides the prefix (compatdata/<appid>)]")
            raise SystemExit(1)
        if not args.steam and not args.proton_prefix and path_ops.steam_installed():
            logger.info("- [Steam detected]")
            args.steam = utils.yes_or_no("Set up the Steam integration? [y/N] >>> ", default=False)
        if args.steam and steam.steam_running():
            logger.error("- [Steam is running: close it first, it would overwrite the library changes]")
            raise SystemExit(1)
        if not use_steam_install_dir(args, paths):
            raise SystemExit(1)
        if args.steam and not use_steam_prefix(args, paths):
            logger.error("- [Could not set up the Steam prefix, aborting]")
            raise SystemExit(1)
        if not args.steam and not args.proton_prefix and not adopt_legacy_prefix(paths):
            raise SystemExit(1)
        modpack_source = setup.run(paths)
        install.run(paths, modpack_source)
        if args.mo2_stylesheet and not stylesheet.install_stylesheet(mo2_dir(paths)):
            logger.error("- [Could not install the MO2 stylesheet]")
            raise SystemExit(1)
        if args.steam and not steam.add_to_library(paths):
            logger.error("- [Failed to add Mod Organizer 2 to the Steam library]")
            raise SystemExit(1)

    if args.command == "mo2":
        logger.info("- [Running ZONA Mod Organizer 2]\n")
        if not check_hud_profile(args, paths):
            raise SystemExit(1)
        if args.steam:  # point the Steam entry back at MO2's window first (Steam must be closed)
            if steam.steam_running():
                logger.error("- [Steam is running: close it first, it would overwrite the library changes]")
                raise SystemExit(1)
            if not use_steam_install_dir(args, paths) or not use_steam_prefix(args, paths):
                logger.error("- [Could not set up the Steam prefix, aborting]")
                raise SystemExit(1)
            if not steam.add_to_library(paths):
                logger.error("- [Failed to update the Steam library entry]")
                raise SystemExit(1)
        elif not args.proton_prefix and not use_existing_steam_prefix(paths):
            raise SystemExit(1)
        if not args.proton_prefix and not adopt_legacy_prefix(paths):
            raise SystemExit(1)
        if args.hud and not install.apply_hud(paths):  # only when --clean-hud/--bhs-hud is given
            logger.error("- [Could not apply the selected HUD]")
            raise SystemExit(1)
        if args.mo2_stylesheet and not stylesheet.install_stylesheet(mo2_dir(paths)):
            logger.error("- [Could not install the MO2 stylesheet]")
            raise SystemExit(1)
        mo2.run(paths)  # also applies --mo2-profile, once the install is known to be there

    if args.command == "run":
        logger.info("- [Starting ZONA]\n")
        if not args.proton_prefix and not use_existing_steam_prefix(paths):
            raise SystemExit(1)
        if not args.proton_prefix and not adopt_legacy_prefix(paths):
            raise SystemExit(1)
        run.run(paths, executable=args.executable, profile=args.profile, vanilla=args.vanilla)

    if args.command == "steam":
        logger.info("- [Adding Mod Organizer 2 to the Steam library]\n")
        if steam.steam_running():  # checked first: the install may be moved before the shortcut is written
            logger.error("- [Steam is running: close it completely and run this again]")
            raise SystemExit(1)
        if not use_steam_install_dir(args, paths):
            raise SystemExit(1)
        if not use_steam_prefix(args, paths):
            logger.error("- [Could not set up the Steam prefix, aborting]")
            raise SystemExit(1)
        executable = run.DEFAULT_EXECUTABLE if args.executable is True else args.executable
        if not steam.add_to_library(paths, executable=executable, profile=args.profile):
            logger.error("- [Failed to add Mod Organizer 2 to the Steam library]")
            raise SystemExit(1)

    if args.command == "stylesheet":
        logger.info("- [Installing the S.T.A.L.K.E.R. Mod Organizer 2 stylesheet]\n")
        if not stylesheet.install_stylesheet(mo2_dir(paths)):
            logger.error("- [Could not install the MO2 stylesheet]")
            raise SystemExit(1)

    if args.command == "keybinds":
        if not keybinds.run():
            raise SystemExit(1)

    if args.command == "delete":
        # logger.info("- [Initializing ZONA modpack removal]\n")
        # delete.run(paths)
        logger.error("- ['zona delete' is not implemented yet]")
        raise SystemExit(1)


def mo2_dir(paths):
    """The MO2 folder of the install, from the mo2 artifact's dest in config.toml."""
    mo2 = next(a for a in config.read_toml_configs()["artifacts"] if a["id"] == "mo2")
    return Path(mo2["dest"].format(**paths))


def check_hud_profile(args, paths):
    """Some HUDs only work with some MO2 profiles (config.toml: the HUD artifact's `profiles`;
    the clean HUD is SSS23.5 only). Refuse an explicit --mo2-profile outside that list, before
    anything is done. `zona install` checks the HUD it will install (clean by default); `zona mo2`
    only an explicit --clean-hud/--bhs-hud, since without one it leaves the HUD alone."""
    profile = paths.get("mo2_profile")
    hud = paths["hud"] if args.command == "install" else getattr(args, "hud", None)
    if not profile or not hud:
        return True
    huds = [a for a in config.read_toml_configs()["artifacts"] if a.get("group") == "hud"]
    allowed = next(a for a in huds if a["variant"] == hud).get("profiles")
    if allowed is None or profile in allowed:
        return True
    fits = [f"--{a['variant']}-hud" for a in huds if a.get("profiles") is None or profile in a["profiles"]]
    logger.error(f"- [The {hud} HUD only works with the {' / '.join(p.upper() for p in allowed)} profile, "
                 f"not {profile.upper()}]")
    hint = f"pick --mo2-profile {allowed[0].upper()}"
    if fits:
        hint = f"use {' or '.join(fits)} with --mo2-profile {profile.upper()}, or " + hint
    logger.error(f"- [{hint[0].upper() + hint[1:]}]")
    return False


def use_existing_steam_prefix(paths):
    """If this install was added to Steam, run in the shortcut's prefix: it is the one zona set up.
    Returns False when Steam has the shortcut but its prefix is gone (deleted or moved by hand).
    Without a shortcut the default prefix is kept."""
    if path_ops.find_steam_root() is None:
        return True
    prefix = steam.shortcut_prefix(paths)
    if prefix is None:
        return True
    if (prefix / "drive_c").is_dir():
        paths["wine_prefix_dir"] = prefix
        logger.info(f"- [Using the Steam shortcut's prefix: {prefix}]")
        return True
    if steam.has_shortcut(mo2_dir(paths) / "ModOrganizer.exe"):
        logger.error(f"- [ZONA is in your Steam library, but its Wine prefix is missing: '{prefix.parent}']")
        logger.error(f"- [Rebuild it with: zona install -i '{paths['install_dir']}' --steam]")
        return False
    return True


def adopt_legacy_prefix(paths):
    """Older zona versions kept the prefix in <Steam root>/compatdata/999999 instead of inside the
    install. For an existing install that has no prefix of its own yet, move that one in rather than
    building a new one. Only touches the default prefix. Returns False if the move fails."""
    new = Path(paths["wine_prefix_dir"]).parent  # <install_dir>/prefix
    if Path(paths["wine_prefix_dir"]) != path_ops.default_prefix_dir(paths["install_dir"]):
        return True  # the Steam shortcut's prefix is in use
    if (new / "pfx" / "drive_c").is_dir() or not (mo2_dir(paths) / "ModOrganizer.exe").is_file():
        return True  # already has its own prefix, or a fresh install: nothing to adopt
    old = next((d for d in path_ops.legacy_prefix_dirs() if (d / "pfx" / "drive_c").is_dir()), None)
    if old is None:
        return True
    logger.info(f"- [Moving the prefix from '{old}' into the install: '{new}' (this can take a while)]")
    try:
        if new.exists():
            new.rmdir()  # an empty leftover; a non-empty one raises and is left alone
        new.parent.mkdir(parents=True, exist_ok=True)
        path_ops.move_directory(old, new)
    except OSError as error:
        logger.error(f"- [Could not move the prefix to '{new}': {error}]")
        return False
    return True


def steam_mode(args):
    """True when Steam integration is on: `zona install --steam` (or answered yes) or `zona steam`."""
    return args.command == "steam" or bool(getattr(args, "steam", False))


# Extra free space required on top of the install's size when moving it to another drive
MOVE_SPACE_MARGIN = 2 * 1024**3


def use_steam_install_dir(args, paths):
    """Pick the install folder in Steam mode. Steam-mode installs live in
    <library>/steamapps/common/<project name>, their prefix in that library's compatdata.
    `zona install --steam` installs into the main Steam library's common/, unless -i is given.
    `zona steam` adds an existing install: the -i folder, or else the first of every library's
    common/<project name> and config.toml's install_dir that has Mod Organizer 2. An install outside
    the Steam libraries (a normal install) is moved into one first.
    Returns False if Steam or the install can't be found, or the move fails."""
    if not steam_mode(args):
        return True
    given = getattr(args, "install_dir", None)
    name = config.read_toml_configs()["project"]["name"]
    if args.command == "steam":
        if given:
            candidates = [paths["install_dir"]]
        else:
            if path_ops.find_steam_root() is None:
                logger.error("- [Steam install not found]")
                return False
            candidates = [lib / "steamapps" / "common" / name for lib in path_ops.steam_libraries()]
            candidates.append(paths["install_dir"])
        found = next((c for c in candidates if (mo2_dir({**paths, "install_dir": c}) / "ModOrganizer.exe").is_file()), None)
        if found is None:
            where = " or ".join(f"'{c}'" for c in candidates)
            logger.error(f"- [No ZONA install found in {where}" + ("]" if given else ": pass -i DIR]"))
            return False
        paths["install_dir"] = found
        if not given:
            logger.info(f"- [Using the install in '{found}' (pass -i to choose another folder)]")
        if steam.find_library(found) is None:
            return move_into_steam_library(paths)
        return True
    if given:
        return True
    steam_dir = steam.default_install_dir()
    if steam_dir is None:
        return False
    paths["install_dir"] = steam_dir
    logger.info(f"- [Steam mode: installing to '{steam_dir}' (pass -i to choose another folder)]")
    return True


def move_into_steam_library(paths):
    """`zona steam` on an install outside the Steam libraries (a normal install): move it to
    <library>/steamapps/common/<project name>, where Steam-mode installs live. use_steam_prefix then
    moves its prefix (<install>/prefix) into that library's compatdata. A library on the same drive
    is offered first (an instant rename); another drive needs the space, which is checked first.
    The paths in MO2's .ini files are updated. Returns False if nothing could be moved."""
    source = Path(paths["install_dir"]).resolve()
    libraries = [lib for lib in path_ops.steam_libraries() if (lib / "steamapps").is_dir()]
    if not libraries:
        logger.error("- [No Steam library found]")
        return False
    same_drive = [lib for lib in libraries if path_ops.same_filesystem(source, lib)]
    logger.info(f"- ['{source}' is not inside a Steam library: it will be moved into one]")
    if len(libraries) == 1:
        library = libraries[0]
    else:
        labels = [
            f"{lib}  ({progress.human_bytes(shutil.disk_usage(lib).free)} free"
            + (", same drive: instant move)" if lib in same_drive else ")")
            for lib in libraries
        ]
        default = libraries.index(same_drive[0]) if same_drive else 0
        library = libraries[utils.choose("Steam libraries", labels, default)]

    dest = library / "steamapps" / "common" / config.read_toml_configs()["project"]["name"]
    if dest.exists():
        logger.error(f"- ['{dest}' already exists: remove it, or add that install with: zona steam -i '{dest}']")
        return False

    size = None
    if path_ops.same_filesystem(source, library):
        how = "same drive, instant"
    else:
        logger.info(f"- [Measuring '{source}']")
        size = path_ops.directory_size(source)
        free = shutil.disk_usage(library).free
        if free < size + MOVE_SPACE_MARGIN:
            logger.error(f"- [Not enough space in '{library}': the install needs {progress.human_bytes(size)} "
                         f"(+{progress.human_bytes(MOVE_SPACE_MARGIN)} margin), {progress.human_bytes(free)} free]")
            return False
        how = f"copies {progress.human_bytes(size)} to another drive, this can take a while"
    print()
    if not utils.yes_or_no(f"Move the install to '{dest}' ({how})? [Y/n] >>> ", default=True):
        logger.info("- [Cancelled, nothing was moved]")
        return False

    logger.info(f"- [Moving '{source}' to '{dest}']")
    try:
        dest.parent.mkdir(parents=True, exist_ok=True)
        path_ops.move_directory(source, dest, total=size)
    except OSError as error:
        logger.error(f"- [Could not move the install: {error}]")
        if source.exists() and dest.exists():
            logger.error(f"- [The original is untouched; delete the partial copy in '{dest}']")
        return False
    paths["install_dir"] = dest
    return install.retarget_mo2_paths(mo2_dir(paths), source, dest)


def use_steam_prefix(args, paths):
    """Steam mode: the shortcut's prefix lives in the install's Steam library,
    <library>/steamapps/compatdata/<appid>. Steam only looks for it in <Steam root>/steamapps/compatdata,
    so when the library is another one (e.g. another drive) that location becomes a symlink to it.
    A prefix zona set up before is moved there instead of being rebuilt: one in Steam's main compatdata,
    the install's own prefix/ (from a normal install), or the old compatdata/999999. Returns True on success."""
    if getattr(args, "proton_prefix", None):
        logger.error("- [-p can't be used with the Steam integration: Steam decides the prefix (compatdata/<appid>)]")
        return False

    library = steam.find_library(paths["install_dir"])
    if library is None:
        logger.error(f"- ['{paths['install_dir']}' is not inside a Steam library]")
        if (mo2_dir(paths) / "ModOrganizer.exe").is_file():
            logger.error(f"- [To move this install into one, run: zona steam -i '{paths['install_dir']}']")
        return False
    logger.info(f"- [Steam library: {library}]")

    steam_prefix = steam.shortcut_prefix(paths)  # <Steam root>/steamapps/compatdata/<appid>/pfx
    if steam_prefix is None:
        return False
    compat_dir = Path(library) / "steamapps" / "compatdata" / steam_prefix.parent.name
    other_library = Path(library).resolve() != path_ops.find_steam_root().resolve()
    if other_library and not steam.place_prefix(steam_prefix.parent, compat_dir):
        return False
    older = [path_ops.default_prefix_dir(paths["install_dir"]).parent]
    if (mo2_dir(paths) / "ModOrganizer.exe").is_file():  # never hand the old shared prefix to a fresh install
        older += path_ops.legacy_prefix_dirs()
    if not steam.adopt_prefix(compat_dir, older):
        return False

    paths["wine_prefix_dir"] = compat_dir / "pfx"
    if args.command == "steam" and not (paths["wine_prefix_dir"] / "drive_c").is_dir():
        logger.error(f"- [ZONA has no Wine prefix: '{compat_dir}' is missing]")
        logger.error(f"- [Rebuild it with: zona install -i '{paths['install_dir']}' --steam]")
        return False
    logger.info(f"- [Steam prefix: {paths['wine_prefix_dir']}]")
    return True


def restart_in_fhs():
    """On NixOS, re-run this same zona command inside steam-run (an FHS environment), which
    Proton's Wine needs. Does nothing elsewhere, or when already inside one."""
    if not path_ops.needs_fhs() or os.environ.get("ZONA_IN_FHS"):
        return
    steam_run = shutil.which("steam-run")
    if steam_run is None:
        logger.warning(
            "- [NixOS detected: Wine needs an FHS environment but 'steam-run' was not found. "
            "Enable programs.steam (or add steam-run) and run 'steam-run zona ...']"
        )
        return
    logger.info("- [NixOS detected: restarting inside steam-run (FHS environment)]")
    os.environ["ZONA_IN_FHS"] = "1"  # don't restart again inside steam-run
    os.execvp(steam_run, [steam_run, *sys.orig_argv])