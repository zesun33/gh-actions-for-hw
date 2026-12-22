"""Only report a pass for successful execution and fresh, passing JUnit cases."""
import os
from pathlib import Path
import subprocess
import tempfile
import xml.etree.ElementTree as ET


def summary(report):
    root = ET.parse(report).getroot()
    cases = list(root.iter("testcase"))
    skipped = sum(case.find("skipped") is not None for case in cases)
    if root.tag not in {"testsuites", "testsuite"} or len(cases) <= skipped:
        raise ValueError("Missing executed cocotb test cases")
    if root.find(".//failure") is not None or root.find(".//error") is not None:
        raise ValueError("Failed cocotb test case")
    for suite in root.iter():
        if suite.tag not in {"testsuites", "testsuite"}:
            continue
        if int(suite.get("failures", "0")) or int(suite.get("errors", "0")):
            raise ValueError("Failed cocotb test suite")
        suite_cases = list(suite.iter("testcase"))
        for field, actual in (("tests", len(suite_cases)),
                              ("skipped", sum(case.find("skipped") is not None for case in suite_cases))):
            if field in suite.attrib and int(suite.get(field)) != actual:
                raise ValueError(f"Inconsistent cocotb {field} count")
    return f"TESTS={len(cases)} PASS={len(cases) - skipped} FAIL=0 SKIP={skipped}"


def main(env):
    workspace = Path(env["GITHUB_WORKSPACE"]).resolve()
    directory = (workspace / env["DUT_DIR"]).resolve()
    workdir = Path("/workspace") / directory.relative_to(workspace)
    sources = []
    for name in env["DUT_SOURCES"].split():
        source = (directory / name).resolve()
        if not source.is_file():
            raise ValueError(f"Missing DUT source: {name}")
        sources.append(str(Path("/workspace") / source.relative_to(workspace)))
    if not directory.is_dir() or not sources or int(env["TEST_TIMEOUT"]) <= 0:
        raise ValueError("Expected a project directory, sources and a positive timeout")

    # A fresh result directory and container-private simulation build keep
    # reused workspaces independent. Never replace make's status with cleanup's.
    with tempfile.TemporaryDirectory(prefix=".cocotb-", dir=workspace) as scratch:
        subprocess.run([
            env.get("CONTAINER_ENGINE", "docker"), "run", "--rm", "--network=none",
            "-v", f"{workspace}:/workspace:Z", "-v", f"{scratch}:/out:Z", "-w", str(workdir),
            "-e", "PYTHONDONTWRITEBYTECODE=1", "-e", f"PYTHONPATH={workdir}",
            "-e", "TOPLEVEL_LANG=verilog", "-e", f"SIM={env['SIMULATOR']}",
            "-e", f"COCOTB_TOPLEVEL={env['DUT_TOP']}", "-e", f"COCOTB_TEST_MODULES={env['TEST_MODULE']}",
            "-e", f"VERILOG_SOURCES={' '.join(sources)}",
            env["TEST_IMAGE"], "timeout", f"{int(env['TEST_TIMEOUT'])}m", "bash", "-ec",
            'exec make -f "$(cocotb-config --makefiles)/Makefile.sim" '
            'SIM_BUILD=/tmp/sim_build COCOTB_RESULTS_FILE=/out/results.xml',
        ], check=True)
        report = Path(scratch, "results.xml")
        if report.is_symlink():
            raise ValueError("Unexpected JUnit symlink")
        tests = summary(report)
        report.replace(workspace / "results.xml")
    with open(env["GITHUB_OUTPUT"], "a", encoding="utf-8") as outputs:
        print(f"tests={tests}", file=outputs)


if __name__ == "__main__":
    try:
        main(os.environ)
    except (ET.ParseError, ValueError, OSError, subprocess.CalledProcessError) as error:
        raise SystemExit(f"::error::Cocotb regression failed: {error}")
