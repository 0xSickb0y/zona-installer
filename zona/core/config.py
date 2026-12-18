import argparse
import tomllib
from pathlib import Path
from importlib import metadata


VERSION_FILE = Path(__file__).parent.parent / "version"  # the ZONA modpack version, e.g. "1.38"


def read_toml_configs():
    with open(Path(__file__).parent.parent / "config.toml", "rb") as f:
        return tomllib.load(f)


def resolve_alternatives(artifacts, archives_dir):
    """Point artifacts with `alternatives` at whichever copy is on disk.

    The primary filename/md5 wins if present; otherwise the first alternative found in
    archives_dir replaces it. Mutates the artifact dicts in place so every later step
    (verification, extraction) sees the same file. Returns the list for convenience.
    """
    for artifact in artifacts:
        alternatives = artifact.get("alternatives")
        if not alternatives or (Path(archives_dir) / artifact["filename"]).is_file():
            continue
        found = next((alt for alt in alternatives if (Path(archives_dir) / alt["filename"]).is_file()), None)
        if found is not None:
            artifact["primary"] = {"filename": artifact["filename"], "md5": artifact["md5"]}
            artifact["filename"] = found["filename"]
            artifact["md5"] = found["md5"]
    return artifacts


def get_project_version():
    """The ZONA modpack version this installer targets, from zona/version (e.g. '1.38')."""
    try:
        return VERSION_FILE.read_text(encoding="utf-8").strip() or "unknown"
    except OSError:
        return "unknown"


def get_installer_version():
    """The installer's own version: the installed 'zona' package's, i.e. pyproject.toml's."""
    try:
        return metadata.version("zona")
    except metadata.PackageNotFoundError:  # running from a checkout that was never pip-installed
        return "unknown"


class VersionAction(argparse.Action):
    """--version: print the installer and modpack versions on two lines, then exit.
    (argparse's own "version" action re-wraps the text into one line.)"""
    def __init__(self, option_strings, dest=argparse.SUPPRESS, default=argparse.SUPPRESS, help=None):
        super().__init__(option_strings, dest=dest, default=default, nargs=0, help=help)

    def __call__(self, parser, namespace, values, option_string=None):
        print(f"zona installer {get_installer_version()}")
        print(f"S.T.A.L.K.E.R. ZONA modpack {get_project_version()}")
        parser.exit()


def cli_arguments():
    parser = argparse.ArgumentParser(prog="zona")
    parser.add_argument("--version", action=VersionAction, help="Show the installer and ZONA modpack versions and exit")
    parser.add_argument(
        "-b",
        "--no-banner",
        action="store_true",
        help="Suppress the startup banner",
    )

    common = argparse.ArgumentParser(add_help=False)
    common.add_argument(
        "-i", "--install-dir",
        metavar="DIR",
        help="Where to install ZONA (default: install_dir from config.toml)",
    )
    common.add_argument(
        "-a", "--archives-dir",
        metavar="DIR",
        help="Where downloaded archives are stored (default: archives_dir from config.toml)",
    )
    common.add_argument(
        "-s", "--steam-runners",
        dest="runners_dir",
        metavar="DIR",
        help="Where GE-Proton is discovered/stored (default: Steam's compatibilitytools.d)",
    )
    common.add_argument(
        "-r", "--runner",
        metavar="DIR",
        help="Use this Proton instead of GE-Proton, e.g. "
             "'~/.steam/steam/steamapps/common/Proton - Experimental' (the folder holding the 'proton' script)",
    )
    common.add_argument(
        "-p", "--proton-prefix",
        metavar="DIR",
        help="Wine prefix to use, the folder that holds drive_c (default: <install dir>/prefix/pfx; not with --steam)",
    )

    sub = parser.add_subparsers(dest="command", metavar="<command>")

    hud_parser = argparse.ArgumentParser(add_help=False)
    hud_choice = hud_parser.add_mutually_exclusive_group()
    hud_choice.add_argument(
        "--clean-hud", dest="hud", action="store_const", const="clean",
        help="Install the clean HUD (default)",
    )
    hud_choice.add_argument(
        "--bhs-hud", dest="hud", action="store_const", const="bhs",
        help="Install the BHS HUD (disables the Medik health monitor mods in the SSS23.5 profile)",
    )

    profiles = read_toml_configs()["choices"]["profile"]
    profile_parser = argparse.ArgumentParser(add_help=False)
    profile_parser.add_argument(
        "--mo2-profile",
        type=str.lower,  # POTATO / potato both work
        choices=list(profiles["options"]),
        metavar="{" + ",".join(o.upper() for o in profiles["options"]) + "}",
        help=f"MO2 profile to open on (default: {profiles['default'].upper()}): "
             + ", ".join(f"{k.upper()} = '{v}'" for k, v in profiles["options"].items()),
    )

    download_parser = argparse.ArgumentParser(add_help=False)
    download_parser.add_argument(
        "-a", "--archives-dir",
        metavar="DIR",
        help="Where downloaded archives are stored (default: archives_dir from config.toml)",
    )

    sub.add_parser(
        "download",
        parents=[download_parser],
        help="Download and verify the archive set without setting up the prefix",
        description="Fetch the ZONA archives and validate their checksums without creating the Proton prefix or installing the modpack.",
    )

    sub.add_parser(
        "setup",
        parents=[common],
        help="Setup the environment for the modpack installation",
        description="Download archives and create the install directories and base folder structure.",
    )

    install_parser = sub.add_parser(
        "install",
        parents=[common, hud_parser, profile_parser],
        help="Download and install the modpack",
        description="Verify and install the ZONA modpack.",
    )
    install_parser.add_argument(
        "--steam",
        action="store_true",
        help="Also add Mod Organizer 2 to the Steam library"
    )
    exes = read_toml_configs()["choices"]["exes"]
    install_parser.add_argument(
        "-e", "--modded-exes",
        choices=exes["options"],
        metavar="{" + ",".join(exes["options"]) + "}",
        help=f"Which modded exes to install: regular, or mt (multithreaded test build) (default: {exes['default']})",
    )
    install_parser.add_argument(
        "--mo2-stylesheet",
        action="store_true",
        help="Also install and activate the S.T.A.L.K.E.R. Mod Organizer 2 theme",
    )

    sub.add_parser(
        "delete",
        parents=[common],
        help="Remove the installed files and directories",
        description="Remove the installed ZONA files and directories.",
    )

    mo2_parser = argparse.ArgumentParser(add_help=False)
    mo2_parser.add_argument(
        "-i", "--install-dir",
        metavar="DIR",
        help="Where ZONA is installed (default: install_dir from config.toml)",
    )
    mo2_parser.add_argument(
        "-s", "--steam-runners",
        dest="runners_dir",
        metavar="DIR",
        help="Where GE-Proton is discovered/stored (default: Steam's compatibilitytools.d)",
    )
    mo2_parser.add_argument(
        "-r", "--runner",
        metavar="DIR",
        help="Use this Proton instead of GE-Proton, e.g. "
             "'~/.steam/steam/steamapps/common/Proton - Experimental' (the folder holding the 'proton' script)",
    )

    mo2_command = sub.add_parser(
        "mo2",
        parents=[mo2_parser, hud_parser, profile_parser],
        help="Launch Mod Organizer 2 through Proton",
        description="Launch ZONA's Mod Organizer 2 through Proton, in the install's prefix (or the Steam shortcut's).",
    )
    mo2_command.add_argument(
        "-p", "--proton-prefix",
        metavar="DIR",
        help="Wine prefix to use, the folder that holds drive_c (default: <install dir>/prefix/pfx)",
    )
    mo2_command.add_argument(
        "-a", "--archives-dir",
        metavar="DIR",
        help="Where archives are stored, for --clean-hud/--bhs-hud (default: archives_dir from config.toml)",
    )
    mo2_command.add_argument(
        "--mo2-stylesheet",
        action="store_true",
        help="Install and activate the S.T.A.L.K.E.R. theme before launching Mod Organizer 2",
    )

    run_command = sub.add_parser(
        "run",
        parents=[mo2_parser],
        help="Start the game directly, without opening Mod Organizer 2's window",
        description="Start a Mod Organizer 2 executable (the game) straight away. MO2 still runs in the "
                    "background without a window: it is what applies ZONA's mods.",
    )
    run_command.add_argument(
        "-p", "--proton-prefix",
        metavar="DIR",
        help="Wine prefix to use, the folder that holds drive_c (default: <install dir>/prefix/pfx, "
             "or the Steam shortcut's)",
    )
    run_command.add_argument(
        "-e", "--exe",
        dest="executable",
        metavar="TITLE",
        help="MO2 executable to start, as named in MO2 (default: 'Anomaly (DX11-AVX)')",
    )
    run_command.add_argument(
        "--profile",
        metavar="NAME",
        help="MO2 profile to use (default: the last one used in MO2)",
    )
    run_command.add_argument(
        "--vanilla",
        action="store_true",
        help="Bypass Mod Organizer 2 and start plain Anomaly WITHOUT any ZONA mods (for testing)",
    )

    steam_command = sub.add_parser(
        "steam",
        parents=[mo2_parser],
        help="Add Mod Organizer 2 to the Steam library as a non-Steam game",
        description="Add ZONA's Mod Organizer 2 to the Steam library, forced to the chosen Proton. An install "
                    "outside the Steam libraries is moved into one (common/ for the game, compatdata/ for the "
                    "prefix), after checking the free space. With -e the library entry starts the game directly "
                    "instead (like 'zona run'); run 'zona steam' without -e to make it open Mod Organizer 2 again. "
                    "Steam must be closed.",
    )
    steam_command.add_argument(
        "-e", "--exe",
        dest="executable",
        metavar="TITLE",
        nargs="?",
        const=True,  # -e alone: the default executable (resolved in main)
        help="Make the Steam entry start this MO2 executable directly, without MO2's window "
             "(-e alone: 'Anomaly (DX11-AVX)')",
    )
    steam_command.add_argument(
        "--profile",
        metavar="NAME",
        help="MO2 profile the game starts with, used with -e (default: the last one used in MO2)",
    )
    mo2_command.add_argument(
        "--steam",
        action="store_true",
        help="Make the Steam library entry open Mod Organizer 2 again (undoes 'zona steam -e'); Steam must be closed",
    )

    stylesheet_parser = argparse.ArgumentParser(add_help=False)
    stylesheet_parser.add_argument(
        "-i", "--install-dir",
        metavar="DIR",
        help="Where ZONA is installed (default: install_dir from config.toml)",
    )
    sub.add_parser(
        "stylesheet",
        parents=[stylesheet_parser],
        help="Install and activate the S.T.A.L.K.E.R. theme in an existing Mod Organizer 2",
        description="Copy the S.T.A.L.K.E.R. theme into Mod Organizer 2's stylesheets folder and make it the active style.",
    )

    sub.add_parser(
        "keybinds",
        help="Show the ZONA keybinds (opens both pictures in your image viewer)",
        description="Open the ZONA keybind cheat sheets in the default image viewer.",
    )

    # -b also works after the command (zona mo2 -b). SUPPRESS: a subcommand without -b
    # must not overwrite a -b given before the command.
    for subparser in sub.choices.values():
        subparser.add_argument(
            "-b", "--no-banner", action="store_true", default=argparse.SUPPRESS,
            help="Suppress the startup banner",
        )

    args = parser.parse_args()

    if args.command is None:
        parser.print_help()
        raise SystemExit

    # An empty path usually means an unset shell variable (-i "$Z" with Z unset): stop here
    # instead of silently continuing with no folder.
    path_flags = {
        "install_dir": "-i/--install-dir", "archives_dir": "-a/--archives-dir",
        "runners_dir": "-s/--steam-runners", "runner": "-r/--runner", "proton_prefix": "-p/--proton-prefix",
    }
    for dest, flag in path_flags.items():
        value = getattr(args, dest, None)
        if value is not None and not value.strip():
            parser.error(f"{flag} was given an empty path (is the shell variable you used set?)")
    return args