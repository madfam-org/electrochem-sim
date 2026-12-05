import json
import math
import subprocess
import sys
from pathlib import Path
from textwrap import dedent

import pytest


def test_bundled_demo_produces_bounded_frames_without_network_or_files(tmp_path):
    demo = Path(__file__).resolve().with_name("run_demo.py")
    network_guard = dedent(
        """
        import runpy
        import socket
        import sys

        def blocked(*args, **kwargs):
            raise AssertionError("the offline demo attempted network I/O")

        socket.create_connection = blocked
        socket.getaddrinfo = blocked
        socket.socket.bind = blocked
        socket.socket.connect = blocked
        socket.socket.connect_ex = blocked
        socket.socket.sendto = blocked
        sys.argv = sys.argv[1:]
        runpy.run_path(sys.argv[0], run_name="__main__")
        """
    )
    completed = subprocess.run(
        [sys.executable, "-B", "-I", "-c", network_guard, str(demo), "--offline"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=90,
    )
    assert completed.returncode == 0, completed.stderr
    assert len(completed.stdout) < 750_000
    assert list(tmp_path.iterdir()) == []

    output = json.loads(completed.stdout)
    assert output["scenario"] == "ni_plating_mvp.yaml"
    frames = output["frames"]
    assert 119 <= len(frames) <= 121
    times = [frame["time"] for frame in frames]
    assert all(math.isfinite(time) for time in times)
    assert all(previous < current for previous, current in zip(times, times[1:]))
    assert times[0] == pytest.approx(0.5, abs=0.0011)
    assert times[-1] == pytest.approx(60.0, abs=0.0011)
    assert frames[-1]["timestep"] <= 60_001
    currents = [frame["current_density"] for frame in frames]
    assert all(math.isfinite(value) for value in currents)
    assert any(value != 0.0 for value in currents)

    for frame in frames:
        assert (
            len(frame["x"])
            == len(frame["potential"])
            == len(frame["concentration"])
            == 101
        )
        for field in ("x", "potential", "concentration"):
            assert all(math.isfinite(value) for value in frame[field])
        assert frame["x"][0] == pytest.approx(0.0)
        assert frame["x"][-1] == pytest.approx(0.001)
        assert frame["potential"][0] == pytest.approx(-0.8)
        assert frame["potential"][-1] == pytest.approx(0.0)
        assert frame["concentration"][-1] == pytest.approx(100.0)
