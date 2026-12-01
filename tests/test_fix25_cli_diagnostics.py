#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""FIX25 regression: Arduino CLI failure classification and diagnostic formatting."""

import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))
from cli.arduino_cli import (
    classify_cli_failure,
    cli_failure_label,
    format_cli_diagnostic,
    format_cli_failure_summary,
)


def main() -> None:
    net = '''Downloading index: package_index.tar.bz2 Download failed: performing HEAD request:\nHead "https://downloads.arduino.cc/packages/package_index.tar.bz2": dial tcp 104.18.11.21:443: connectex: connection timed out'''
    assert classify_cli_failure(net) == "network_timeout"
    assert "timeout" in cli_failure_label("network_timeout")
    assert "kod wyjścia: 1" in format_cli_failure_summary(net, 1)

    idx = r'''Loading index file: loading json index file C:\\Users\\x\\AppData\\Local\\Arduino15\\package_index.json: Nie można odnaleźć określonego pliku.'''
    assert classify_cli_failure(idx) == "missing_index"

    core = "Error during build: Platform 'esp32:esp32' not found: platform not installed"
    assert classify_cli_failure(core) == "missing_core"

    discovery = "Error loading hardware platform: discovery builtin:serial-discovery not found"
    assert classify_cli_failure(discovery) == "missing_discovery_tool"

    compile_err = r'''C:\\test\\sketch.ino:12:5: error: 'foo' was not declared in this scope'''
    assert classify_cli_failure(compile_err) == "compile_error"

    diag = format_cli_diagnostic(
        command="arduino-cli core update-index",
        returncode=1,
        stdout="out",
        stderr=net,
    )
    assert "COMMAND: arduino-cli core update-index" in diag
    assert "RETURN CODE: 1" in diag
    assert "STDOUT:\nout" in diag
    assert "STDERR:\n" in diag
    assert "problem sieciowy" in diag

    print("FIX25 CLI diagnostics: PASS")


if __name__ == "__main__":
    main()
