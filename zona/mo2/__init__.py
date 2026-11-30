import time
from pathlib import Path
from zona.setup import runner
from zona.core.log import logger
from zona.install import ARTIFACTS, mo2_installed, profiles_installed, modpack_installed, select_mo2_profile


def run(paths):
    start = time.perf_counter()
    completed = False
    try:
        _mo2 = next(a for a in ARTIFACTS if a["id"] == "mo2")
        MO2_DIR = Path(_mo2["dest"].format(**paths))
        MO2_PATH = MO2_DIR / "ModOrganizer.exe"
        WINE_PREFIX_DIR = paths["wine_prefix_dir"]

        # The install first: without it, a missing prefix is only a symptom
        if not mo2_installed(MO2_DIR):
            if not Path(paths["install_dir"]).exists():
                logger.error(f"- [No ZONA install found in '{paths['install_dir']}']")
            else:
                logger.error(f"- [Mod Organizer 2 is not installed in '{MO2_DIR}']")
            logger.error("- [Run 'zona install' first, or point to your install with -i DIR]")
            raise SystemExit(1)

        profiles_dir = MO2_DIR / "profiles"
        if not profiles_installed(profiles_dir):
            logger.error(f"- [ZONA profiles not installed in '{profiles_dir}': run 'zona install' to finish the install]")
            raise SystemExit(1)

        if not modpack_installed(MO2_DIR):
            logger.error(f"- [ZONA modpack not installed in '{MO2_DIR}': run 'zona install' to finish the install]")
            raise SystemExit(1)

        if not (Path(WINE_PREFIX_DIR) / "drive_c").is_dir():
            logger.error(f"- [No Wine prefix at '{WINE_PREFIX_DIR}': run 'zona install' first (or pick one with -p)]")
            raise SystemExit(1)

        if paths.get("mo2_profile") and not select_mo2_profile(MO2_DIR, paths["mo2_profile"]):
            logger.error("- [Could not select the MO2 profile, aborting]")
            raise SystemExit(1)

        if not runner.run_exe(MO2_PATH, str(MO2_DIR), WINE_PREFIX_DIR, paths, detach=True):
            logger.error("- [Could not launch ModOrganizer2, aborting]")
            raise SystemExit(1)

        completed = True
    finally:
        if completed:
            duration = time.perf_counter() - start
            logger.info(f"- [zona mo2 completed in {duration:.2f}s]")