import os
import re
import vdf
import shutil
import tarfile
from pathlib import Path
from zona.core import utils, progress
from zona.core.log import logger


# Folders that hold Steam's 'userdata', in lookup order: native first, then Flatpak.
# (A tuple, not a set: with both installs present the choice must be predictable.)
FLATPAK_STEAM_APP_DIR = "~/.var/app/com.valvesoftware.Steam"
STEAM_ROOTS = (
    "~/.steam/steam",
    "~/.local/share/Steam",
    f"{FLATPAK_STEAM_APP_DIR}/.local/share/Steam",  # Flatpak (current layout)
    f"{FLATPAK_STEAM_APP_DIR}/data/Steam",          # Flatpak (older layout)
)


STEAM_RUNNER_DIRS = (
    "~/.steam/root/compatibilitytools.d",
    "~/.local/share/Steam/compatibilitytools.d",
    f"{FLATPAK_STEAM_APP_DIR}/.local/share/Steam/compatibilitytools.d",  # Flatpak
    f"{FLATPAK_STEAM_APP_DIR}/data/Steam/compatibilitytools.d",          # Flatpak (older layout)
)

# System-wide compatibility tools, installed by the distro's package manager (e.g. CachyOS's
# proton-cachyos). Native Steam scans these too, so tools found here need no link. Only searched,
# never written to: downloads keep going to STEAM_RUNNER_DIRS / the runners folder.
SYSTEM_RUNNER_DIRS = (
    "/usr/share/steam/compatibilitytools.d",
    "/usr/local/share/steam/compatibilitytools.d",
)

PROTECTED_STEAM_ROOTS = {
    Path("~/.steam/root").expanduser().resolve(),
    Path("~/.steam/steam/compatdata").expanduser().resolve(),
    Path("~/.local/share/Steam/compatdata").expanduser().resolve(),
    Path(f"{FLATPAK_STEAM_APP_DIR}/data/Steam/compatdata").expanduser().resolve(),
    Path(f"{FLATPAK_STEAM_APP_DIR}/.local/share/Steam/compatdata").expanduser().resolve(),
    *{Path(root).expanduser().resolve() for root in (*STEAM_ROOTS, *STEAM_RUNNER_DIRS)},
}


def verify_and_create_directories(INSTALL_DIR, ARCHIVES_DIR, WINE_PREFIX_DIR, RUNNERS_DIR=None, artifacts=None, checksum_results=None, verify_ok=None,):
    """Returns (ok, results).

    Reuse previously verified checksum results when available.
    Otherwise, verify the archive cache before preserving it.
    """
    listed = [
        p for p in (INSTALL_DIR, ARCHIVES_DIR, WINE_PREFIX_DIR, RUNNERS_DIR)
        if p is not None
    ]

    keep_archives = False
    if ARCHIVES_DIR is not None and artifacts:
        if verify_ok is None or checksum_results is None:
            from zona.setup import hash_verification
            logger.info(f"- [Verifying archive cache at '{ARCHIVES_DIR}']\n")
            verify_ok, checksum_results = hash_verification.verify_archives(
                artifacts, ARCHIVES_DIR
            )
        else:
            logger.info("- [Reusing previous archive checksum verification]")
        keep_archives = verify_ok
        if keep_archives:
            logger.info("- [Archive cache verified; keeping existing files]")
        else:
            logger.warning("- [Archive cache contains missing or corrupted archives]\n")
    if keep_archives:
        listed = [p for p in listed if p != ARCHIVES_DIR]
    results = verify_directories(listed)
    if keep_archives:
        results[ARCHIVES_DIR] = "kept"
    remaining = [
        p for p in (INSTALL_DIR, ARCHIVES_DIR, WINE_PREFIX_DIR, RUNNERS_DIR)
        if p is not None and p not in results
    ]
    results.update(create_directories(remaining))
    return ("failed" not in results.values(), results)


def is_steam_managed_path(path):
    """True when the path sits under Steam's own compatdata or compatibilitytools.d trees.

    This includes both the default Steam install locations and custom Steam library paths such as
    /run/media/.../SteamLibrary/steamapps/compatdata/<appid>/pfx.
    """
    candidate = path.expanduser().resolve()
    if any(candidate == root or candidate.is_relative_to(root) for root in PROTECTED_STEAM_ROOTS):
        return True

    lower_parts = {part.lower() for part in candidate.parts}
    if "compatdata" in lower_parts or "compatibilitytools.d" in lower_parts:
        return "steamapps" in lower_parts or "steamlibrary" in lower_parts or "steam" in lower_parts
    return False


def verify_directories(zona_destinations):
    """Ask whether to clean each existing directory, while skipping nested child cleanup when the parent is already being handled.

    Steam-managed directories are protected: their compatibilitytools.d and compatdata trees are not safe to delete
    because they are owned by Steam and may contain runtime-managed data.
    """
    results = {}
    parents = list(zona_destinations)
    steam_detected = steam_installed()

    if steam_detected:
        logger.info("- [Steam found, its runners are searched too]")

    for path in parents:
        if not path.exists():
            continue

        if is_steam_managed_path(path):
            logger.info(f"- [Protected Steam-managed directory, keeping contents inside '{path}']")
            results[path] = "kept"
            continue

        nested_with_parent = any(
            path != other and path.is_relative_to(other)
            for other in parents
        )
        if nested_with_parent:
            # Keep the parent prompt, but skip the nested child when it lives under another managed target.
            continue

        print()
        question = f"Directory '{path}' already exists. Delete its contents for a fresh install? [y/N] >>> "
        if utils.yes_or_no(question, default=False):
            try:
                clean_directory(path)
                results[path] = "cleaned"
            except OSError as error:
                logger.error(f"- [Could not clean '{path}': {error}]")
                results[path] = "failed"
        else:
            logger.info(f"- [Keeping files inside '{path}']")
            print()
            results[path] = "kept"
    return results


def create_directories(zona_destinations):
    """Create the directories that don't exist yet."""
    results = {}
    for path in zona_destinations:
        if path.exists():
            continue
        try:
            path.mkdir(parents=True)
            logger.info(f"- [Created directory '{path}']")
            results[path] = "created"
        except OSError as error:
            logger.error(f"- [Could not create '{path}': {error}]")
            results[path] = "failed"
    return results


def expand_var_and_user(raw_path):
    if raw_path is None:
        return None
    if isinstance(raw_path, Path):
        raw_path = str(raw_path)
    raw_path = str(raw_path).strip()
    if raw_path == "":
        return None
    expanded_path = Path(os.path.expandvars(raw_path)).expanduser()
    return expanded_path
    

def is_partial_download(filename, ARCHIVES_DIR):
    """True if aria2c left a control file next to the archive, i.e. the torrent is incomplete."""
    return os.path.exists(os.path.join(ARCHIVES_DIR, f"{filename}.aria2"))


def verify_existing_file(filename, ARCHIVES_DIR=None, INSTALL_DIR=None):
    """Could be used for both download and install.

    Check filename against ARCHIVES_DIR for setup and INSTALL_DIR for install.
    """
    if ARCHIVES_DIR is not None:
        path = os.path.join(ARCHIVES_DIR, filename)
        return os.path.exists(path)
    if INSTALL_DIR is not None:
        path = os.path.join(INSTALL_DIR, filename)
        return os.path.exists(path)
    return False


def clean_directory(path):
    for item in path.iterdir():
        if item.is_dir() and not item.is_symlink():
            shutil.rmtree(item)
        else:
            item.unlink()
    logger.info(f"- [Cleaned {path}]")
    print()


def save_archive_to_dest(filename, ARCHIVES_DIR, response, on_chunk=None):
    """Stream a download to ARCHIVES_DIR/filename.

    Writes to 'filename.part' first and renames it once the download is
    complete, so an interrupted download never leaves a truncated file
    under the final name.
    """
    dest_path = os.path.join(ARCHIVES_DIR, filename)
    tmp_path = dest_path + ".part"
    with open(tmp_path, "wb") as f:
        for chunk in response.iter_content(chunk_size=1024 * 1024):
            f.write(chunk)
            if on_chunk is not None:
                on_chunk(len(chunk))
    os.replace(tmp_path, dest_path)


def steam_installed():
    """True if a native or Flatpak Steam install is found."""
    if shutil.which("steam"):
        return True
    return any(Path(d).expanduser().exists() for d in (*STEAM_ROOTS, FLATPAK_STEAM_APP_DIR))


def is_nixos():
    """True on NixOS (it creates /etc/NIXOS)."""
    return Path("/etc/NIXOS").exists()


def needs_fhs():
    """True on NixOS outside an FHS environment: Proton's Wine expects standard paths such as
    /lib/ld-linux.so.2, which only exist inside one (steam-run, or Steam itself)."""
    return is_nixos() and not Path("/lib/ld-linux.so.2").exists()


def find_steam_root():
    """The Steam install folder (the one that holds 'userdata'), or None."""
    for raw in STEAM_ROOTS:
        root = Path(raw).expanduser()
        if (root / "userdata").is_dir():
            return root.resolve()
    return None


def is_flatpak_steam(steam_root):
    """True if `steam_root` belongs to the Flatpak Steam (which runs sandboxed)."""
    return Path(steam_root).resolve().is_relative_to(Path(FLATPAK_STEAM_APP_DIR).expanduser().resolve())


def link_directory(link, target):
    """Make `link` a symlink to `target`. A real directory already at `link` is renamed to
    '<name>.bak' first. Returns True on success."""
    link, target = Path(link), Path(target)
    try:
        if link.is_symlink():
            if link.resolve() == target.resolve():
                return True
            link.unlink()
        elif link.exists():
            link.rename(link.with_name(link.name + ".bak"))
        link.parent.mkdir(parents=True, exist_ok=True)
        link.symlink_to(target, target_is_directory=True)
    except OSError as error:
        logger.error(f"- [Could not link '{link}' to '{target}': {error}]")
        return False
    logger.info(f"- [Linked '{link}' -> '{target}']")
    return True


def system_runner_dirs():
    """System-wide compatibility tool folders: the distro ones plus any listed in
    $STEAM_EXTRA_COMPAT_TOOLS_PATHS (colon-separated, the same variable Steam reads)."""
    extra = os.environ.get("STEAM_EXTRA_COMPAT_TOOLS_PATHS", "")
    return [Path(d).expanduser() for d in (*SYSTEM_RUNNER_DIRS, *extra.split(":")) if d]


def is_system_proton(proton):
    """True if this 'proton' script lives in a system-wide compatibility tool folder."""
    resolved = Path(proton).resolve()
    return any(resolved.is_relative_to(d.resolve()) for d in system_runner_dirs())


def runner_dirs(runners_dir):
    """Folders that may hold Proton: Steam's (only if Steam is installed), the system-wide
    ones (distro packages such as proton-cachyos), then ours."""
    STEAM_ROOTS = [Path(d).expanduser() for d in STEAM_RUNNER_DIRS] if steam_installed() else []
    return STEAM_ROOTS + system_runner_dirs() + [Path(runners_dir)]


def steam_libraries():
    """Every Steam library folder (the main install included), from libraryfolders.vdf."""
    root = find_steam_root()
    if root is None:
        return []
    libraries = [root]
    try:
        text = (root / "steamapps" / "libraryfolders.vdf").read_text(encoding="utf-8")
        folders = vdf.loads(text).get("libraryfolders", {})
    except (OSError, SyntaxError):
        return libraries
    for folder in folders.values():
        if isinstance(folder, dict) and "path" in folder:
            library = Path(folder["path"])
            if library.resolve() not in {lib.resolve() for lib in libraries}:
                libraries.append(library)
    return libraries


def find_steam_protons():
    """'proton' scripts of the Protons Steam installed itself, in every library
    (steamapps/common/Proton 11.0, Proton - Experimental, Proton Hotfix, ...)."""
    return sorted(
        proton
        for library in steam_libraries()
        for proton in (library / "steamapps" / "common").glob("Proton*/proton")
        if proton.is_file()
    )


def find_runners(runners_dir):
    """Every usable Proton, best first: GE-Proton (newest first), other custom tools,
    then the Protons Steam installed itself. Each entry is the path of its 'proton' script."""
    def version(proton):  # 'GE-Proton11-12-x86_64' -> (11, 12, 86, 64): newer sorts higher
        return tuple(int(n) for n in re.findall(r"\d+", proton.parent.name))

    seen, custom = set(), []
    for base in runner_dirs(runners_dir):
        for proton in base.glob("*/proton"):
            if proton.is_file() and not proton.parent.name.endswith(".bak") and proton.resolve() not in seen:
                seen.add(proton.resolve())
                custom.append(proton)
    ge = sorted((p for p in custom if p.parent.name.startswith("GE-Proton")), key=version, reverse=True)
    others = sorted(p for p in custom if not p.parent.name.startswith("GE-Proton"))
    steam = sorted(
        (p for p in find_steam_protons() if p.resolve() not in seen),
        key=lambda p: (p.parent.name != "Proton - Experimental", tuple(-n for n in version(p))),
    )
    return ge + others + steam


def find_ge_proton(runners_dir, name=None):
    """Path of a GE-Proton 'proton' script, or None. With `name` (e.g. 'GE-Proton10-9')
    only that version matches, otherwise the newest one wins."""
    candidates = [
        proton
        for base in runner_dirs(runners_dir)
        for proton in base.glob(f"{name or 'GE-Proton*'}/proton")
        if proton.is_file()
    ]
    return max(candidates, key=lambda p: p.stat().st_mtime, default=None)


def find_proton_wine(proton):
    """Path to the Wine binary inside a GE-Proton install, or None."""
    if proton is None:
        return None
    proton_dir = Path(proton).resolve().parent
    candidates = (
        proton_dir / "files" / "bin" / "wine",
        proton_dir / "files" / "bin" / "wine64",
        proton_dir / "wine",
    )
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


def find_winetricks():
    """Path to winetricks, or None if it is not installed."""
    return shutil.which("winetricks")


def find_7z():
    """Path of the first 7-zip binary found on the PATH, or None."""
    for name in ("7z", "7zz", "7za"):
        path = shutil.which(name)
        if path:
            return path
    return None


def find_aria2c():
    """Path to aria2c, or None if it is not installed."""
    return shutil.which("aria2c")


def steam_default_runners_dir():
    """A reasonable Steam-compatible runner location for GE-Proton lookup.

    This is used when the config does not define a custom runner directory, while still
    respecting any user-provided CLI override and the existing Steam detection logic.
    """
    for candidate in STEAM_RUNNER_DIRS:
        path = Path(candidate).expanduser()
        if path.exists():
            return path
    return Path("~/.steam/root/compatibilitytools.d").expanduser()


def default_prefix_dir(install_dir):
    """The prefix used without --steam and -p: inside the install, <install_dir>/prefix/pfx.
    Proton gets <install_dir>/prefix as STEAM_COMPAT_DATA_PATH and creates pfx/ in it, so the
    game, MO2 and the prefix stay on one drive and nothing is written into Steam's folders."""
    return Path(install_dir) / "prefix" / "pfx"


def legacy_prefix_dirs():
    """Where zona used to keep that prefix (a made-up appid in Steam's folder): <Steam root>/compatdata/999999."""
    return [Path(root).expanduser() / "compatdata" / "999999" for root in STEAM_ROOTS]


def directory_size(path):
    """Total size in bytes of the files under `path` (symlinks not followed)."""
    total = 0
    for folder, _, files in os.walk(path):
        for name in files:
            try:
                total += os.lstat(os.path.join(folder, name)).st_size
            except OSError:
                pass
    return total


def same_filesystem(a, b):
    """True if `a` and `b` (or b's nearest existing parent) are on the same filesystem,
    so moving between them is an instant rename instead of a copy."""
    b = Path(b)
    while not b.exists() and b != b.parent:
        b = b.parent
    try:
        return os.stat(a).st_dev == os.stat(b).st_dev
    except OSError:
        return False


def set_ini_value(ini, section, key, value):
    """Set key=value in [section] of an ini file, adding the key (or the section) if missing.
    The file is backed up first; line endings are preserved. Returns True on success."""
    ini = Path(ini)
    if not ini.is_file():
        logger.error(f"- ['{ini}' not found: run 'zona install' first]")
        return False
    if not backup_file(ini):
        return False
    try:
        with open(ini, encoding="utf-8", newline="") as f:
            text = f.read()
        eol = "\r\n" if "\r\n" in text else "\n"
        header = re.search(rf"^\[{re.escape(section)}\][^\r\n]*", text, re.M)  # ends before the line ending
        if header is None:  # no section yet: add one at the end
            text = text.rstrip("\r\n") + f"{eol}{eol}[{section}]{eol}{key}={value}{eol}"
        else:
            following = re.search(r"^\[", text[header.end():], re.M)
            end = header.end() + following.start() if following else len(text)
            body = text[header.end():end]
            pattern = rf"^{re.escape(key)}=[^\r\n]*"
            if re.search(pattern, body, re.M):
                body = re.sub(pattern, lambda _: f"{key}={value}", body, count=1, flags=re.M)
            else:
                body = f"{eol}{key}={value}" + body
            text = text[:header.end()] + body + text[end:]
        with open(ini, "w", encoding="utf-8", newline="") as f:
            f.write(text)
    except OSError as error:
        logger.error(f"- [Could not update '{ini}': {error}]")
        return False
    return True


MOVE_CHUNK = 8 * 1024**2  # bytes copied between progress updates


def move_directory(source, dest, total=None):
    """Move the folder `source` to `dest` (which must not exist yet).
    On the same filesystem this is an instant rename. Across filesystems every file is copied,
    showing the same progress line as the downloads, then `source` is removed; if the copy fails,
    `source` is left untouched. `total` (bytes) saves measuring it again. Raises OSError on failure."""
    source, dest = Path(source), Path(dest)
    if same_filesystem(source, dest):
        shutil.move(str(source), str(dest))
        return
    name = f"moving {source.name}"
    with progress.tracker() as p:
        p.start(name, total if total is not None else directory_size(source))

        def copy_file(src, dst, *, follow_symlinks=True):
            with open(src, "rb") as fin, open(dst, "wb") as fout:
                while chunk := fin.read(MOVE_CHUNK):
                    fout.write(chunk)
                    p.advance(name, len(chunk))
            shutil.copystat(src, dst)
            return dst

        shutil.move(str(source), str(dest), copy_function=copy_file)
        p.finish(name)


def resolve_paths(toml_config, install_dir=None, archives_dir=None, runners_dir=None, proton_prefix=None, runner=None):
    """Directories from config.toml, with CLI values taking priority.

    Without -p the prefix lives inside the install (see default_prefix_dir); Steam mode replaces it
    later with the shortcut's prefix. The runners dir defaults to Steam's compatibilitytools.d.
    """
    paths = {
        key: expand_var_and_user(value)
        for key, value in toml_config["defaults"].items()
    }

    if install_dir is not None:
        paths["install_dir"] = expand_var_and_user(install_dir)
        if paths["install_dir"] is not None:
            paths["install_dir"] = paths["install_dir"].resolve()

    if archives_dir is not None:
        paths["archives_dir"] = expand_var_and_user(archives_dir)
        if paths["archives_dir"] is not None:
            paths["archives_dir"] = paths["archives_dir"].resolve()

    if proton_prefix is not None:
        paths["wine_prefix_dir"] = expand_var_and_user(proton_prefix)
        if paths["wine_prefix_dir"] is not None:
            paths["wine_prefix_dir"] = paths["wine_prefix_dir"].resolve()
    elif "wine_prefix_dir" not in paths or paths["wine_prefix_dir"] is None:
        paths["wine_prefix_dir"] = default_prefix_dir(paths["install_dir"])
    else:
        paths["wine_prefix_dir"] = paths["wine_prefix_dir"].resolve()

    if runners_dir is not None:
        paths["runners_dir"] = expand_var_and_user(runners_dir)
        if paths["runners_dir"] is not None:
            paths["runners_dir"] = paths["runners_dir"].resolve()
    elif "runners_dir" not in paths or paths["runners_dir"] is None:
        paths["runners_dir"] = steam_default_runners_dir()
    else:
        paths["runners_dir"] = paths["runners_dir"].resolve()

    if not paths["runners_dir"].is_absolute():
        paths["runners_dir"] = paths["runners_dir"].resolve()

    # -r: one specific Proton folder to use instead of GE-Proton (None = automatic)
    runner_path = expand_var_and_user(runner)
    paths["runner"] = runner_path.resolve() if runner_path is not None else None

    return paths


def backup_original_bin(dest):
    """Copy the original Anomaly bin folder aside before installing modded exes.

    The live bin folder must remain in place so the extracted modded EXEs can be
    merged into it and overwrite the originals while preserving every other runtime
    file in the game install.
    """
    original_bin = dest / "bin"
    backup_dir = dest / "bin (Anomaly Original)"

    if not original_bin.exists():
        return
    if backup_dir.exists():
        logger.info(f"- [Backup already exists at '{backup_dir}', keeping it]")
        return

    logger.info(f"- [Backing up original bin folder to '{backup_dir}']")
    shutil.copytree(str(original_bin), str(backup_dir), dirs_exist_ok=False)


def backup_file(path):
    """Copy path to path + '.bak' (replacing an older backup). Returns True on success."""
    try:
        shutil.copy2(path, str(path) + ".bak")
    except OSError as error:
        logger.error(f"- [Could not back up '{path}': {error}]")
        return False
    return True


def extract_tarball(tarball_path, dest_dir):
    """Extract a .tar.gz into dest_dir. Returns True on success."""
    kwargs = {"filter": "data"} if hasattr(tarfile, "data_filter") else {}
    try:
        with tarfile.open(tarball_path) as tar:
            tar.extractall(dest_dir, **kwargs)
    except (tarfile.TarError, OSError) as error:
        logger.error(f"- [Could not extract '{tarball_path.name}': {error}]")
        return False
    logger.info(f"- [Extracted {tarball_path.name} to '{dest_dir}']")
    return True


def render_template(template_path, dest_path, values):
    """Fill {{KEY}} placeholders in a template and write it to dest_path.
    Returns True on success. Line endings are preserved."""
    try:
        with open(template_path, newline="") as f:
            text = f.read()
        for key, value in values.items():
            text = text.replace("{{" + key + "}}", value)
        with open(dest_path, "w", newline="") as f:
            f.write(text)
    except OSError as error:
        logger.error(f"- [ Could not write '{dest_path}': {error}]")
        return False
    
    logger.info(f"- [Wrote '{dest_path}']")
    return True


def remove_files(directory, filenames):
    """Delete the given files from directory. Missing files are ignored. Returns True on success."""
    for filename in filenames:
        try:
            (directory / filename).unlink(missing_ok=True)
        except OSError as error:
            logger.error(f"- [Could not delete '{filename}': {error}]")
            return False
    return True

