#!/usr/bin/env python3
"""Check a local Meizu 20 kernel bundle before any CX comparison boot.

Usage: python3 scripts/power/check-meizu20-cx.py BUNDLE
Requires fdtget. The bundle contains boot/ and experiments/ directories.
"""
import argparse
from pathlib import Path
import subprocess


def cells(dtb, node, prop="phandle"):
    raw = subprocess.check_output(["fdtget", "-t", "u", dtb, node, prop], text=True)
    return [int(value) for value in raw.split()]


def check(dtb, uart_ao, pcie_ao):
    def expect(node, prop, wanted):
        seen = cells(dtb, node, prop)
        if seen != wanted:
            raise ValueError(f"{dtb} {node} {prop} expected {wanted}, got {seen}")

    rsc = "/soc@0/rsc@17a00000"
    reg = rsc + "/regulators-qfs4008-trial"
    fp = "/qfs4008-trial"
    tlmm, = cells(dtb, "/soc@0/pinctrl@f100000")
    cx, = cells(dtb, rsc + "/power-controller")
    gcc, = cells(dtb, "/soc@0/clock-controller@100000")
    expect(reg, "vdd-l1-l4-l10-supply", cells(dtb, rsc + "/regulators-0/bob2"))
    expect(fp, "fp-supply", cells(dtb, reg + "/ldo4"))
    for bound in ("min", "max"):
        expect(reg + "/ldo4", f"regulator-{bound}-microvolt", [1800000])
    expect(fp, "finger-detect-gpios", [tlmm, 40, 0])
    expect(fp, "ipc-gpios", [tlmm, 41, 0])
    uart = "/soc@0/geniqup@8c0000/serial@898000"
    pci = "/soc@0/pcie@1c00000"
    expect(uart, "power-domains", [cx, int(uart_ao)])
    expect(pci, "power-domains", [gcc, 0] + ([cx, 1] if pcie_ao else []))
    if pcie_ao:
        names = subprocess.check_output(["fdtget", dtb, pci, "power-domain-names"], text=True)
        if names.split() != ["pcie", "cx-ao"]:
            raise ValueError(f"{dtb} unexpected PCIe domain order")
    irq = cells(dtb, uart, "interrupts-extended")
    if irq[1:] != [0, 461, 4, 0, tlmm, 79, 2]:
        raise ValueError(f"{dtb} unexpected UART interrupts {irq}")
    for node in (uart, pci):
        if cells(dtb, node, "interconnects")[2::3] != [7, 7, 3, 3]:
            raise ValueError(f"{dtb} unexpected ICC tags on {node}")
    print(f"OK {dtb.name}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    root = parser.parse_args().bundle
    check(root / "boot/sm8550-meizu-20.dtb", False, False)
    for case in ("uart", "pcie", "both"):
        check(root / f"experiments/sm8550-meizu-20-cx-{case}.dtb",
              case != "pcie", case != "uart")


if __name__ == "__main__":
    main()
