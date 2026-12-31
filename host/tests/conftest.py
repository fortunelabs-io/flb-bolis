"""The fixture that keeps every test case away from the boards of the machine.

The wheel of a candidate carries a firmware image, and the cases name ports that can
exist, such as /dev/ttyUSB0. Without this fixture, a case that misses its stub would
write that image to a connected board.
"""

import pytest
import serial

# No system gives a port this name. One case reads the error of the system for it.
ABSENT_PORT = "/dev/ttyUSB-absent"


class ClosedSerial(serial.Serial):
    """A serial port that fails the test case instead of opening."""

    def open(self) -> None:
        """Fails the case, with an exception that no handler of an error catches."""
        if self.port == ABSENT_PORT:
            super().open()
        pytest.fail(f"The case tried to open the serial port {self.port}.")


@pytest.fixture(autouse=True)
def no_serial_port(monkeypatch: pytest.MonkeyPatch) -> None:
    """Replaces the one class through which esptool and the transport open a port."""
    monkeypatch.setattr(serial, "Serial", ClosedSerial)
