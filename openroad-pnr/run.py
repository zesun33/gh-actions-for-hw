"""Validate inputs, stage one OpenROAD run and export only verified results."""
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile


def timing(log):
    lines = log.splitlines()
    if lines.count("PNR_TIMING") != 1 or lines.count("PNR_COMPLETE") != 1:
        raise ValueError("Missing or ambiguous timing/completion markers")
    report = lines[lines.index("PNR_TIMING") + 1:lines.index("PNR_COMPLETE")]
    if not any("slack (MET)" in line for line in report) or any("(VIOLATED)" in line for line in report):
        raise ValueError("Missing or violated setup path")
    wns = [line.strip() for line in report if re.match(r"^\s*wns\b", line, re.I)]
    if len(wns) != 1:
        raise ValueError("Missing or ambiguous WNS")
    match = re.fullmatch(r"wns(?: max)?\s+([+-]?\d+(?:\.\d+)?(?:e[+-]?\d+)?)", wns[0], re.I)
    if not match or not math.isfinite(float(match[1])):
        raise ValueError("Missing, ambiguous or invalid WNS")
    if float(match[1]) < 0:
        raise ValueError("Negative WNS")
    return match[1]


def run(env):
    root = Path(env["GITHUB_WORKSPACE"]).resolve()

    def path(name):
        value = env[name]
        resolved = (root / value).resolve()
        if not value or Path(value).is_absolute() or root not in resolved.parents or re.search(r"[\r\n]", value):
            raise ValueError(f"Expected a workspace-relative path for {name}")
        return resolved

    clock, sdc = env["PNR_CLOCK_PORT"], env["PNR_SDC_FILE"]
    if bool(clock) == bool(sdc):
        raise ValueError("Specify exactly one of clock-port or sdc-file")
    if clock:
        if not re.fullmatch(r"[A-Za-z_][A-Za-z_0-9$]*", clock):
            raise ValueError("Use a single clock port identifier or supply an SDC")
        period = float(env["PNR_CLOCK_PERIOD_NS"])
        if not math.isfinite(period) or period <= 0:
            raise ValueError("Expected a positive finite clock period")
    utilization = float(env["PNR_UTILIZATION"])
    if not 0 < utilization <= 1:
        raise ValueError("Expected utilization in (0,1]")

    files = ["PNR_NETLIST", "PNR_TECH_LEF", "PNR_MACRO_LEF", "PNR_LIBERTY_FILE"]
    destination = path("PNR_OUTPUT_DEF")
    for key in files + (["PNR_SDC_FILE"] if sdc else []):
        if not path(key).is_file() or path(key) == destination:
            raise ValueError(f"Invalid or overwritten input {key}")

    # Keep the workspace read-only. Even a previous successful DEF cannot
    # satisfy this run's artifact gate. Rename on the same filesystem.
    with tempfile.TemporaryDirectory(prefix=".pnr-", dir=root) as scratch:
        shutil.copyfile(Path(__file__).with_name("flow.tcl"), Path(scratch, "flow.tcl"))
        cmd = [env.get("CONTAINER_ENGINE", "docker"), "run", "--rm", "--network=none",
               "-v", f"{root}:/workspace:ro,Z", "-v", f"{scratch}:/pnr:Z", "-w", "/workspace"]
        for name in files + ["PNR_TOP_MODULE", "PNR_CLOCK_PORT", "PNR_SDC_FILE",
                             "PNR_CLOCK_PERIOD_NS", "PNR_SITE_NAME"]:
            cmd.extend(["-e", f"{name}={env[name]}"])
        cmd.extend(["-e", f"PNR_UTIL_PCT={utilization * 100}", env["PNR_IMAGE"],
                    "openroad", "-threads", "2", "-no_splash", "-exit", "/pnr/flow.tcl"])
        process = subprocess.run(cmd, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        print(process.stdout, end="")
        process.check_returncode()
        wns = timing(process.stdout)
        result = Path(scratch, "result.def")
        if result.is_symlink() or not result.is_file() or not result.stat().st_size:
            raise ValueError("Fresh nonempty DEF missing")
        destination.parent.mkdir(parents=True, exist_ok=True)
        result.replace(destination)
    with open(env["GITHUB_OUTPUT"], "a", encoding="utf-8") as outputs:
        print(f"wns={wns}", f"def-file={env['PNR_OUTPUT_DEF']}", sep="\n", file=outputs)


if __name__ == "__main__":
    try:
        run(os.environ)
    except (KeyError, ValueError, OSError, subprocess.CalledProcessError) as error:
        raise SystemExit(f"::error::OpenROAD P&R failed: {error}")
