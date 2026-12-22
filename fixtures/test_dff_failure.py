import cocotb
from cocotb.clock import Clock
from cocotb.triggers import RisingEdge, Timer

@cocotb.test()
async def test_dff_failing_assert(dut):
    """Intentional assertion failure for testing error triage."""
    clock = Clock(dut.clk, 10, unit="ns")
    cocotb.start_soon(clock.start())

    dut.rst.value = 1
    dut.d.value = 0
    await RisingEdge(dut.clk)
    await Timer(1, unit="ns")

    # Intentional assertion failure: q should be 0, but we assert 1
    assert dut.q.value == 1, "INTENTIONAL_ASSERTION_FAILURE: Expected q=1, but reset forced q=0"
