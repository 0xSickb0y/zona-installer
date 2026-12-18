<div align="center">

# zona-installer

Linux installer for the **ZONA** modpack for S.T.A.L.K.E.R.: Anomaly

### <img src="zona/assets/readme/zona-icon.png" height="22" alt=""> **[Website](https://stalker-zona.com/)** · <img src="zona/assets/readme/discord-icon.svg" height="22" alt=""> **[Discord](https://discord.gg/zona)**
![alt text](zona/assets/readme-banner.png)

![ZONA version](https://img.shields.io/badge/zona-v1.38-f5dd42?style=flat-square) ![Anomaly version](https://img.shields.io/badge/anomaly-v1.5.3-ffc72b?style=flat-square) ![Installer version](https://img.shields.io/badge/installer-v0.1.1-d98e04?style=flat-square) ![Python](https://img.shields.io/badge/python-3.11%2B-3776AB?style=flat-square&logo=python&logoColor=%23FFFFFF) [![Status](https://img.shields.io/badge/status-work%20in%20progress-orange?style=flat-square)](https://github.com/0xSickb0y/zona-installer/tree/dev) ![Platform](https://img.shields.io/badge/platform-linux-FCC624?style=flat-square&logo=linux&logoColor=%23000000) [![License](https://img.shields.io/badge/license-CC0%201.0-ffc72b?style=flat-square)](LICENSE)

> This is an ongoing reimplementation of the existing
> [johnmnorman/zona-installer](https://github.com/johnmnorman/zona-installer)
> (a Bash script). It is a work in progress.

</div>

## Requirements

- Python 3.11+
- The following tools are needed at runtime. If one is missing, the installer
  offers to install it with your package manager (apt, pacman, dnf or zypper):
  - `7z` (7zip / p7zip) to extract the archives
  - `aria2c` to download Anomaly from its magnet link
  - `winetricks` to install the prefix components (run with Proton's own Wine)
- **Steam** (currently a hard requirement). GE-Proton runs through Steam's
  runtime and compatdata layout, so Steam must be installed even if you don't
  use the Steam integration. Support for [umu-launcher](https://github.com/Open-Wine-Components/umu-launcher)
  is planned and will remove this requirement.
- GE-Proton. The latest release is downloaded automatically if none is found.

## Usage

### 1. Get the installer

```sh
git clone https://github.com/0xSickb0y/zona-installer
cd zona-installer
```

### 2. Create a virtual environment (optional)

```sh
python3 -m venv .venv
```

Then activate it with the line for your shell:

| Shell        | Command                          |
|--------------|----------------------------------|
| bash / zsh   | `source .venv/bin/activate`      |
| fish         | `source .venv/bin/activate.fish` |
| csh / tcsh   | `source .venv/bin/activate.csh`  |

Run the activation again in every new terminal before using `zona`.

### 3. Install and run

```sh
pip install .
zona --help
```

To work on the installer itself, use `pip install -e .` instead, so `zona` runs your edited files directly.

> [!TIP]
> ⚠️ **Already have the archives?** You don't have to torrent or re-download anything. Drop the files into the
> archives folder (`~/Games/.zona_archives` by default, or the folder you pass with `-a`) and run `zona install`
> as usual. zona checks what is already there, verifies each file's MD5 and only downloads what is missing or
> corrupted. The file names must match exactly:
>
> | Archive | File name(s) |
> |---|---|
> | Anomaly 1.5.3 | `Anomaly-1.5.3-Full.7z` (torrent) **or** `Anomaly-1.5.3-Full.2.7z` (ModDB) |
> | Modded exes | `STALKER-Anomaly-modded-exes_2026.9.12.zip` (default) **or** `STALKER-Anomaly-modded-exes-MT-TEST_2026.9.12.zip` (`--modded-exes mt`) |
> | Mod Organizer 2 | `Mod.Organizer-2.5.2.7z` |
> | ZONA profiles | `zona_profiles.7z` |
> | ZONA modpack | `Zona v1.38.7z` **or** all of `zona_multipart.7z.001` … `.007` |
> | HUD | `bhs_hud.7z` and/or `clean_hud.7z` |
>
> A file with the right name but a wrong MD5 is treated as corrupted, and zona offers to replace it.
> GE-Proton is not needed in this folder: any Proton already installed is used (see `-r`), including
> Steam's own Protons and system-wide ones installed by your distro, such as CachyOS's `proton-cachyos`
> (`/usr/share/steam/compatibilitytools.d`, `/usr/local/share/steam/compatibilitytools.d` and
> `$STEAM_EXTRA_COMPAT_TOOLS_PATHS`).

### Commands

| Command         | Status      | Description                                                                 |
|-----------------|-------------|-----------------------------------------------------------------------------|
| `zona download` | working     | Download the archives and verify their checksums, without touching the prefix |
| `zona setup`    | working     | Download/verify the archives, create the directories, set up GE-Proton and the prefix |
| `zona install`  | working     | Run `setup`, then extract Anomaly, the modded exes, HUD, MO2, profiles and the modpack, and write the MO2 INIs |
| `zona mo2`      | working     | Launch Mod Organizer 2 through Proton                                    |
| `zona run`      | working     | Start the game directly, without MO2's window (MO2 still applies the mods in the background) |
| `zona steam`    | working     | Add MO2 to the Steam library as a non-Steam game (forced to the chosen Proton); with `-e` the entry starts the game directly, like `zona run` |
| `zona stylesheet` | working   | Install and activate the S.T.A.L.K.E.R. theme in an existing MO2           |
| `zona keybinds` | working     | Open the ZONA keybind pictures in the default image viewer                  |
| `zona delete`   | planned     | Remove the installed files and directories                                  |
| `zona --version` | working    | Show the installer version and the ZONA modpack version it installs         |

### Options

| Flag                       | Commands                              | Description                                         |
|----------------------------|---------------------------------------|-----------------------------------------------------|
| `-b`, `--no-banner`        | all (before or after the command)     | Hide the startup banner                             |
| `-i`, `--install-dir DIR`  | setup, install, delete, mo2, run, steam, stylesheet | Where ZONA is installed (default `~/Games/S.T.A.L.K.E.R. ZONA`)|
| `-a`, `--archives-dir DIR` | download, setup, install, delete      | Where archives are stored (default `~/Games/.zona_archives`) |
| `-s`, `--steam-runners DIR`| setup, install, delete, mo2, run, steam | Where GE-Proton is looked up / stored (default: Steam's `compatibilitytools.d`) |
| `-r`, `--runner DIR`       | setup, install, delete, mo2, run, steam | Use this Proton instead of GE-Proton, e.g. `~/.steam/steam/steamapps/common/Proton - Experimental` |
| `-p`, `--proton-prefix DIR`| setup, install, delete, mo2, run      | Proton prefix to use (default: `<install dir>/prefix/pfx`; not with `--steam`) |
| `--steam`                  | install, mo2                          | install: also add MO2 to the Steam library. mo2: make the Steam entry open MO2 again (undoes `zona steam -e`) |
| `--mo2-stylesheet`         | install, mo2                                    | Also install and activate the S.T.A.L.K.E.R. MO2 theme |
| `--mo2-profile {POTATO,SSS21,SSS23.5}` | install, mo2 | MO2 profile to open on (default `SSS23.5`): `ZONA V1.38 (Potato)`, `ZONA V1.38 SSS21 (Basic Graphics)` or `ZONA V1.38 SSS23.5 (High Graphics)` |
| `--clean-hud`              | install, mo2                                    | Install the clean HUD (default)                     |
| `--bhs-hud`                | install, mo2                                    | Install the BHS HUD; disables the Medik health monitor mods in the SSS23.5 profile |
| `-e`, `--modded-exes {regular,mt}` | install                      | Which modded exes to install (default `regular`); see below |
| `-e`, `--exe TITLE`        | run, steam                            | MO2 executable to start, as named in MO2 (default `Anomaly (DX11-AVX)`). steam: the library entry starts it directly; `-e` alone uses the default; `zona steam` without `-e` reverts |
| `--profile NAME`           | run, steam                            | MO2 profile to start with, by its full name (default: the last one used in MO2) |
| `--vanilla`                | run                                   | Bypass MO2 and start plain Anomaly **without** any ZONA mods (for testing) |

### HUD

ZONA comes with two HUDs. Pick one at install time; the **clean HUD is the default**.

```sh
zona install              # clean HUD
zona install --bhs-hud    # BHS HUD
```

> [!NOTE]
> - The clean HUD only works with the `ZONA V1.38 SSS23.5 (High Graphics)` profile (the default). zona refuses
>   `--clean-hud` together with `--mo2-profile POTATO` or `SSS21`; pick `--bhs-hud` for those profiles.
> - `--bhs-hud` also **disables** two mods in the SSS23.5 profile:
>   `New v1.38 Medik Health Monitor by sulikz Jeremussy Adapted by Drako` (priority 344) and
>   `New v1.38 Medik Health Monitor Presetting` (priority 357). Other profiles are not touched.
> - You can switch later: re-run `zona install` with the other flag. Choosing the clean HUD turns those two
>   mods back on. `modlist.txt` is backed up as `modlist.txt.bak` before each change.
> - Both HUDs replace Anomaly's `appdata/user.ltx` and `gamedata/configs/axr_options.ltx`. The originals are
>   kept once as `user.ltx.bak` and `axr_options.ltx.bak`.

### Modded exes

ZONA runs on the modded exes, in one of two builds. **`regular` is the default.**

```sh
zona install                       # regular modded exes
zona install --modded-exes mt      # MT (multithreaded test) build
```

> [!NOTE]
> - Only the chosen build is downloaded and installed.
> - The MT build is a test build of the modded exes; use `regular` if you run into problems.
> - You can switch later: re-run `zona install` with the other value. zona remembers which build is installed
>   and only re-extracts when the choice changes. Anomaly's original `bin` folder is backed up once as
>   `bin (Anomaly Original)` before the first modded exes are installed.

### Running the game

`zona mo2` opens Mod Organizer 2, where you press Run. `zona run` skips that window and starts the game
straight away:

```sh
zona run                                                  # Anomaly (DX11-AVX), MO2's last-used profile
zona run -e "AnomalyDX12"                                 # another executable, by its name in MO2
zona run --profile "ZONA V1.38 SSS21 (Basic Graphics)"    # another profile, by its full name
```

> **Note**
> - MO2 still runs, without its window: it is what puts ZONA's mods into the game folder (through its
>   virtual file system), so the game can't be started without it. `zona run` launches it the same way as
>   MO2's own desktop shortcuts (`ModOrganizer.exe "moshortcut://:<executable>"`); MO2 exits with the game.
> - `-e` and `--profile` are checked against MO2's executables and profiles before anything starts; a wrong
>   name lists the valid ones.
> - `zona run --vanilla` really bypasses MO2 and starts plain Anomaly **without any ZONA mods**. It's only
>   meant for testing (e.g. to tell whether a problem comes from the mods).
> - Like `zona mo2`, it uses the Steam shortcut's prefix when ZONA is in your Steam library.

### Steam integration

`zona install --steam` (or `zona steam` after any install) adds Mod Organizer 2 to
Steam as a non-Steam game and forces the chosen Proton as its compatibility tool. A few things to know:

- Steam must be **closed**, otherwise it overwrites the library changes when it exits.
- If Steam is detected, `zona install` asks whether to set up the integration.
- A Steam install lives where Steam games do, in a Steam library:
  - the game (Anomaly and MO2) in `<library>/steamapps/common/S.T.A.L.K.E.R. ZONA`
    (the main library unless you pass `-i`; with `-i`, the folder must be inside a Steam library);
  - its prefix in `<library>/steamapps/compatdata/<appid>`. Steam itself only looks in the main
    library's `compatdata`, so when the library is on another drive zona puts a symlink there
    pointing to the real prefix.
- `-p` can't be combined with `--steam`, since Steam decides the prefix.
- Without the Steam integration the prefix stays inside the install, at `<install dir>/prefix/pfx`.
- **`zona steam` on such a normal install moves it into a Steam library**: the game to `common/` and its
  prefix to `compatdata/`. zona asks which library when there are several (one on the same drive moves
  instantly), checks the free space before copying to another drive, asks before moving, and updates the
  paths in MO2's `.ini` files. Nothing is rebuilt or extracted again.
- `zona steam` without `-i` looks for the install in every Steam library's `common/S.T.A.L.K.E.R. ZONA`,
  then in the default install folder.
- A prefix from an older zona version (in the main `compatdata` or `compatdata/999999`) is moved, not rebuilt.
- Removing ZONA from the Steam library keeps both the game files and its prefix (Steam doesn't delete a
  non-Steam game's `compatdata`). Run `zona steam` to add it back: the same prefix is used again. If the
  prefix itself was deleted, `zona install --steam` (with the same `-i`) rebuilds it; nothing is extracted again.
- **Skip MO2's window from Steam too**: `zona steam -e` makes the library entry start the game directly, like
  `zona run` (`-e "<executable>"` and `--profile "<name>"` work the same way). It adds
  `"moshortcut://:<executable>"` after `%command%` in the shortcut's launch options; the shortcut still
  points at `ModOrganizer.exe`, so it keeps its prefix, playtime and artwork. `zona steam` or
  `zona install --steam` without `-e`, or `zona mo2 --steam`, make the entry open MO2 again.
- Re-running `zona steam` keeps the launch options you set in Steam (variables, `gamemoderun`, …): only
  zona's MO2 arguments after `%command%` are changed.

### Example

```sh
zona install            # full install with the defaults
zona mo2                # launch Mod Organizer 2 afterwards
zona run                # or start the game directly, without MO2's window
```

During `install`, Anomaly is launched once (if needed) to generate the runtime
files MO2 expects. Close it when it reaches the main menu to continue.

## Configuration

Everything about *what* gets installed lives in [zona/config.toml](zona/config.toml):

- default install and archive directories
- Wine components and DLL overrides applied to the prefix
- the HUD (`clean`, `bhs`) and exes (`regular`, `mt`) variants
- every artifact: URL (HTTP, GitHub release or magnet link), filename, md5 and destination
- the modpack sources: a single archive or a multipart set (`one_of = "modpack"`),
  either of which is enough

The ZONA modpack version (e.g. `1.38`) is in [zona/version](zona/version). The installer's own version is
`version` in [pyproject.toml](pyproject.toml). `zona --version` shows both.

## Development

```sh
git clone https://github.com/0xSickb0y/zona-installer
cd zona-installer
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
zona --help
```

## Layout

```
pyproject.toml
zona/
├── main.py                   # entry point, dispatches the commands
├── config.toml               # what gets installed (URLs, md5s, destinations, HUD/exes choices)
├── version                   # the ZONA modpack version (e.g. 1.38)
├── core/
│   ├── config.py             # reads config.toml and version, defines the CLI with argparse
│   ├── banner.py             # random startup banner and tip from assets/
│   ├── log.py                # colored logging
│   ├── progress.py           # single-line download progress, shared by concurrent downloads
│   └── utils.py              # prompts (yes_or_no, choose menu)
├── download/
│   ├── __init__.py           # `zona download`
│   └── download.py           # HTTP, GitHub release and torrent (aria2c) downloads
├── setup/
│   ├── __init__.py           # `zona setup`: download, verify, directories, prefix
│   ├── path_ops.py           # path resolution, directory ops, Steam/Proton/tool discovery
│   ├── hash_verification.py  # md5 and GE-Proton sha512 checks
│   ├── modpack.py            # picks/recovers the single or multipart modpack source
│   ├── proton.py             # picks an installed Proton or downloads GE-Proton
│   └── runner.py             # dependency installs, prefix creation, running exes
├── install/
│   ├── __init__.py           # `zona install`: extraction, HUD, modded exes, MO2 config
│   ├── extract.py            # 7z extraction
│   └── steam.py              # Steam shortcut, artwork, compat tool and prefix
├── mo2/
│   ├── __init__.py           # `zona mo2`: launch Mod Organizer 2
│   ├── modlist.py            # enable/disable mods in a profile's modlist.txt
│   └── stylesheet.py         # `zona stylesheet` / --mo2-stylesheet: MO2 theme
├── run/
│   └── __init__.py           # `zona run`: start the game through MO2 without its window
├── keybinds/
│   └── __init__.py           # `zona keybinds`: open the keybind pictures
├── templates/
│   ├── ModOrganizer.ini      # MO2 config template
│   └── nxmhandler.ini        # nxm link handler template
└── assets/
    ├── ascii/                # startup banners (one .txt per banner)
    ├── tips.txt              # tips shown under the banner
    ├── keybinds/             # keybind pictures
    ├── mo2/stylesheet/       # S.T.A.L.K.E.R. MO2 theme
    ├── steam/                # Steam library artwork and icon
    ├── readme/               # README icons (ZONA favicon, Discord logo)
    └── readme-banner.png     # README header image
```

## Roadmap

- [x] Config file and CLI
- [x] Download archives and Anomaly (HTTP, GitHub releases, magnet)
- [x] md5 / sha512 verification
- [x] Extract archives
- [x] GE-Proton and prefix setup (winetricks)
- [x] Mod Organizer 2 configuration and launch
- [x] Steam integration
- [ ] umu-launcher support (drop the Steam requirement)
- [ ] `zona delete`
- [ ] `--verbose` output
- [ ] Launch script and `.desktop` entry
- [ ] GUI
