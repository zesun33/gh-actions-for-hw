import contextlib
import io
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from run import run, timing

GOOD = "PNR_TIMING\n  1.6 slack (MET)\nwns 0.000000\nPNR_COMPLETE\n"


class Flow(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.outputs = self.root / "output"
        self.def_file = self.root / "routed.def"
        self.def_file.write_text("stale")
        self.params = dict(
            GITHUB_WORKSPACE=temp.name, GITHUB_OUTPUT=str(self.outputs),
            CONTAINER_ENGINE=os.getenv("CONTAINER_ENGINE", "docker"),
            PNR_NETLIST="gate.v", PNR_TOP_MODULE="counter", PNR_CLOCK_PORT="clk",
            PNR_CLOCK_PERIOD_NS="2", PNR_SDC_FILE="", PNR_UTILIZATION="0.4",
            PNR_IMAGE="ghcr.io/zesun33/asic@sha256:3b828d9366fd4c89208577328ac625bbf97a70e73483b450d03c9c3601736576", PNR_OUTPUT_DEF="routed.def",
            PNR_SITE_NAME="FreePDK45_38x28_10R_NP_162NW_34O",
            PNR_TECH_LEF="NangateOpenCellLibrary.tech.lef",
            PNR_MACRO_LEF="NangateOpenCellLibrary.macro.lef",
            PNR_LIBERTY_FILE="NangateOpenCellLibrary_typical.lib")
        for key in ("PNR_NETLIST", "PNR_TECH_LEF", "PNR_MACRO_LEF", "PNR_LIBERTY_FILE"):
            (self.root / self.params[key]).touch()

    def test_timing(self):
        self.assertEqual(timing(GOOD), "0.000000")
        for replacement in ("", "wns NaN", "wns 1e999", "wns -0.01", "wns 0.0ns", "wns 0\nwns -1"):
            with self.subTest(replacement=replacement), self.assertRaises(ValueError):
                timing(GOOD.replace("wns 0.000000", replacement))
        for token in ("slack (MET)", "PNR_TIMING", "PNR_COMPLETE"):
            with self.subTest(token=token), self.assertRaises(ValueError):
                timing(GOOD.replace(token, ""))
        with self.assertRaises(ValueError):
            timing(GOOD.replace("slack (MET)", "slack (MET)\nslack (VIOLATED)"))

    @patch("run.subprocess.run")
    def test_invalid_inputs(self, execute):
        for invalid in (dict(PNR_CLOCK_PORT=""), dict(PNR_CLOCK_PORT="*"),
                        dict(PNR_SDC_FILE="other.sdc"), dict(PNR_CLOCK_PERIOD_NS="nan"),
                        dict(PNR_UTILIZATION="0"), dict(PNR_OUTPUT_DEF="../routed.def"),
                        dict(PNR_OUTPUT_DEF="gate.v"), dict(PNR_OUTPUT_DEF="bad\nname")):
            with self.subTest(**invalid), self.assertRaises(ValueError):
                run({**self.params, **invalid})
        execute.assert_not_called()

    @patch("run.subprocess.run")
    def test_stale_or_failed_outputs(self, execute):
        for status, log, data in ((0, GOOD, None), (0, GOOD, ""), (1, GOOD, "new"), (0, "", "new")):
            def fake(cmd, **kwargs):
                if data is not None:
                    next(self.root.glob(".pnr-*")).joinpath("result.def").write_text(data)
                return subprocess.CompletedProcess(cmd, status, stdout=log)
            execute.side_effect = fake
            with self.assertRaises((ValueError, subprocess.CalledProcessError)), contextlib.redirect_stdout(io.StringIO()):
                run(self.params)
            self.assertFalse(self.outputs.exists())
            self.assertFalse(list(self.root.glob(".pnr-*")))
            self.assertEqual(self.def_file.read_text(), "stale")

    @unittest.skipUnless(os.getenv("NANGATE45_DIR"), "Set NANGATE45_DIR for live Yosys and OpenROAD runs")
    def test_live(self):
        for key in ("PNR_TECH_LEF", "PNR_MACRO_LEF", "PNR_LIBERTY_FILE"):
            shutil.copy(Path(os.environ["NANGATE45_DIR"]) / self.params[key], self.root)
        shutil.copy(Path(__file__).resolve().parents[1] / "fixtures/counter.v", self.root)
        lib = self.params["PNR_LIBERTY_FILE"]
        subprocess.run([self.params["CONTAINER_ENGINE"], "run", "--rm", "--network=none",
                        "-v", f"{self.root}:/workspace:Z", "-w", "/workspace", self.params["PNR_IMAGE"],
                        "yosys", "-q", "-p", f"read_verilog counter.v; synth -top counter; "
                        f"dfflibmap -liberty {lib}; abc -liberty {lib}; clean; write_verilog -noattr gate.v"],
                       check=True)
        (self.root / "valid.sdc").write_text("create_clock -period 2 [get_ports clk]\n")
        (self.root / "empty.sdc").write_text("# no clock\n")
        for overrides in ({}, dict(PNR_CLOCK_PORT="", PNR_SDC_FILE="valid.sdc")):
            with self.subTest(**overrides):
                run({**self.params, **overrides})
                self.assertIn("END DESIGN", self.def_file.read_text())
                self.assertEqual(self.outputs.read_text(), "wns=0.000000\ndef-file=routed.def\n")
                self.outputs.unlink()
        original = self.def_file.read_bytes()
        for overrides, error in ((dict(PNR_CLOCK_PORT="badclock"), "clock-port must"),
                                 (dict(PNR_CLOCK_PORT="enable"), "No constrained setup paths"),
                                 (dict(PNR_CLOCK_PORT="", PNR_SDC_FILE="empty.sdc"), "No clock defined"),
                                 (dict(PNR_CLOCK_PERIOD_NS="0.01"), "slack (VIOLATED)")):
            with self.subTest(**overrides):
                log = io.StringIO()
                with contextlib.redirect_stdout(log), self.assertRaises((ValueError, subprocess.CalledProcessError)):
                    run({**self.params, **overrides})
                self.assertIn(error, log.getvalue())
                self.assertEqual(self.def_file.read_bytes(), original)
                self.assertFalse(self.outputs.exists())


if __name__ == "__main__":
    unittest.main()
