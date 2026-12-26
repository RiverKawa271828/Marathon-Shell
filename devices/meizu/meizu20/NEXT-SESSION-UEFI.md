# Next session: UniXNU boot manager on the ESP

> **Historical reference.** For current firmware requirements and flashing,
> follow the [Meizu 20 install guide](../../../docs/install/MEIZU20.md#how-the-phone-boots).
> The main entry requires Mu with the VolumeHandle fix and loads the DTB
> from the ESP. Rescue uses Mu's internal DTB without an initramfs.

> ## ⚠ 2026-12-05 update — the experiment below is superseded, do not run it
>
> The nura run (2026-12-05) implemented the standard boot chain **inside the
> nura Mu firmware**, so none of the UniXNU / UKI / systemd-boot experiments
> in this file are needed any more:
>
> - Mu (m2381Pkg) now parses `\nura\boot.conf` on the ESP and hands the
>   kernel a **command line** (LoadOptions, UTF-16) and an **initrd**
>   (`EFI_LOAD_FILE2`, vendor-media device path + `EFI_BUFFER_TOO_SMALL`
>   size query).
> - The effective command line uses **`root=UUID=...`** (TD-09 resolved).
> - The firmware's **standard BootManagerMenuApp** is registered as a normal
>   `Boot####` option: hold **Volume Up** at boot to enter "Please select
>   boot device" (Volume keys navigate, Power confirms). With no key the
>   first entry boots automatically.
> - Each `boot.conf` entry gets its own `Boot####` option; `NuraBoot.efi`
>   receives the entry id as OptionalData and starts kernel+cmdline+initrd.
>   If an entry fails, BDS walks `BootOrder` (fallback chain, verified).
> - The UEFI variable store on this device is **RAM-backed** (NV writes do
>   not survive a reset), so the options are re-created from `boot.conf` on
>   every boot; `BootNext`/`OsIndications` set from Linux do not persist.
>
> **Decision (user, 2026-12-05): Marathon is flashed as a whole-device image
> for now — no dual-boot with nura.** When Marathon is to be booted by this
> firmware, do it by giving it its own `boot.conf` entry (kernel + initramfs
> on the ESP, `root=UUID/PARTUUID` of its rootfs) instead of swapping in
> systemd-boot/UniXNU. See `BOOT-CHAINS.md` update section.
>
> The rest of this file is kept as the 2026-12-04 plan for reference only.

**Status: ready to execute. No on-device test has run yet.** This is the
first experiment for the standard UEFI boot chain. The goal is a phone
menu that boots nura (and later Marathon) without changing `boot_b`, without
systemd-boot and without a UKI.

## Why this is expected to work

- The UniXNU tree already boots a **nura-descended EFI-stub kernel** as a
  `type = "linux"` entry: `ios-m2381-unixnu/scripts/unixnu/payload.py`
  generates the m2381 forensic reader entry with
  `dtb = "Payloads/forensic.dtb"` and the nura early-boot argument set.
- `UniXNULib/Boot.c` implements that entry as: prepare DT → publish initrd
  on `EFI_LOAD_FILE2` → `LoadImage` the kernel → set `args` as
  `LoadOptions` → `StartImage`. That is the nura EFI-stub contract.
- The m2381 UEFI package itself descends from the nura chain; `UniXNU.efi`
  is built for this board (`uefi-m2381/Build/.../AARCH64/UniXNU.efi`,
  ~151 KiB).
- It is a `UEFI_APPLICATION` with an `Application` host mode, so it can be
  started from the ESP as `\EFI\BOOT\BOOTAA64.EFI`; `UniXNUDxe` is only
  needed for the firmware-registered path, and `DarwinBoot` only for `xnu`
  entries. Linux/EFI entries need neither.

## Inputs

- Current ESP image as the rollback artifact (for example
  `esp-recovery-v122.img.gz` or the current one).
- Current kernel apk / `vmlinuz-efi` (~14 MB) and its `/usr/lib/modules`
  on the rootfs (must stay the same kernel).
- `UniXNU.efi` (~151 KiB) from the `uefi-m2381` build or the
  `out/m2381/uefi` build tree.
- The full nura command line from `config-meizu-meizu20.aarch64`
  (`CONFIG_CMDLINE`), including `root=/dev/sda22` and, for this
  no-initramfs test, `init=/usr/lib/systemd/systemd`.

## ESP layout

```
\EFI\BOOT\BOOTAA64.EFI          UniXNU.efi
\EFI\UniXNU\unixnu.toml         menu config
\Payloads\vmlinuz-efi           current nura kernel
\Payloads\rescue-initrd.img     optional, for the rescue entry later
```

The 100 MiB ESP is enough: the app is ~151 KiB and the kernel ~14 MB.

## `unixnu.toml` for the first test

```toml
version = 1

[boot]
timeout = 5
fallback_timeout = 10
default = "nura"

[ui]
title = "Meizu 20"
layout = "auto"

[[entry]]
id = "nura"
title = "nura / Plasma"
type = "linux"
path = "Payloads/vmlinuz-efi"
dtb = "firmware"
args = "earlycon=efifb console=ttyMSM0,115200n8 qcom_geni_serial.con_enabled=1 console=tty1 root=/dev/sda22 rootwait rw loglevel=3 fw_devlink=off clk_ignore_unused pd_ignore_unused icc-rpmh.qos_disable=1 icc_rpmh_qos_disable=1 sysrq_always_enabled oops=panic pmos.debug-shell no_console_suspend init=/usr/lib/systemd/systemd"

[[entry]]
id = "reset"
title = "Restart"
type = "action"
action = "reset"

[[entry]]
id = "shutdown"
title = "Power off"
type = "action"
action = "shutdown"
```

Notes:

- `dtb = "firmware"` uses Mu's FdtBlob. Do not add a `.dtb` section unless a
  test explicitly needs a file tree.
- `args` is the full nura command line; the EFI stub uses it when present.
  With an initramfs entry, drop `init=/usr/lib/systemd/systemd`.
- `path` is relative to the ESP root; the kernel and initrd must be on the
  same volume as the config.
- Keep one `unixnu.toml` on the ESP; the manager scans volumes.

## Kernel side

**For the first test: no kernel change is required.** The current
`vmlinuz-efi` already has the EFI-stub path UniXNU uses. The built config
(Nov 2026 tree) has:

| Option | State | Action |
|---|---|---|
| `CONFIG_EFI` / `CONFIG_EFI_STUB` | `y` / `y` | keep; `LoadImage` needs it |
| `CONFIG_EFI_ZBOOT` | `y` | keep; this is the 14 MB `vmlinuz-efi` PE |
| `CONFIG_EFI_PARAMS_FROM_FDT` | `y` | keep |
| `CONFIG_EFI_ARMSTUB_DTB_LOADER` | `y` | keep (only needed for a `dtb=` file; Mu supplies the tree) |
| `CONFIG_CMDLINE_FORCE` | **not set** | keep off; otherwise UniXNU `args` is ignored |
| `CONFIG_CMDLINE_FROM_BOOTLOADER` | `y` in the built kernel | keep `y`, or leave the built-in fallback; non-empty `LoadOptions` wins either way |
| `CONFIG_BLK_DEV_INITRD` | `y` | keep; needed for `initrd = ...` via `EFI_LOAD_FILE2` |
| `CONFIG_RD_GZIP` / `CONFIG_RD_ZSTD` | `y` / `y` | keep |
| `CONFIG_INITRAMFS_SOURCE` | `""` | keep empty for external initrd |
| `CONFIG_INITRAMFS_FORCE` | **not set** | keep off; otherwise an embedded initramfs overrides the external one |
| `CONFIG_DEVTMPFS` / `CONFIG_EXT4_FS` | `y` / `y` | keep; the no-initramfs root is ext4 on `sda22` |

The EFI stub's initrd path is unconditional: it finds
`LINUX_EFI_INITRD_MEDIA_GUID` and calls `LoadFile2`; no extra config symbol
is needed. The device tree comes from `EFI_DTB_TABLE` (Mu's FdtBlob), and
the command line comes from `LoadOptions` (the UniXNU entry's `args`).

### Later, for the clean standard shape

These are optional, after the menu works:

- Move the canonical command line out of `CONFIG_CMDLINE` and into the
  UniXNU entry/UKI. Keep a minimal fallback (or empty it) so
  `root=/dev/sda22` is not silently applied to an entry that forgot its
  args.
- Keep `CONFIG_CMDLINE_FORCE` off and prefer
  `CONFIG_CMDLINE_FROM_BOOTLOADER=y`; update the APKBUILD comment and
  retire nura TD-09's "bake root into the kernel" coupling.
- Add an initramfs for Marathon's root discovery/encryption/OTA. The
  kernel side is already ready (`BLK_DEV_INITRD`, `RD_GZIP`,
  `INITRAMFS_FORCE` off); the entry supplies `initrd = ...` and drops
  `init=/usr/lib/systemd/systemd`.
- Do **not** add a `.dtb` section to a UKI or a UniXNU entry while
  `dtb = "firmware"` is in use. Mu owns the tree; a second tree is a
  regression source.
- If a UKI fallback is built, `ukify --linux=vmlinuz-efi` is enough; no
  kernel rebuild. Keep `EFI_STUB`/`EFI_ZBOOT` on.

The only kernel-side change that would be a real patch is if UniXNU fails
to pass `EFI_DTB_TABLE` or the `LoadFile2` initrd to this kernel; that is
not expected, because the forensic reader already exercises the same
`type = "linux"` path with a nura-descended kernel.

## Steps

1. Build a FAT32 ESP image with the layout above.
2. Verify the image before flashing: `mdir`/`mtype` the config, check the
   kernel and app sizes, and record their SHA-256.
3. Flash **only** `recovery_a`. Leave `boot_b` (Mu) and `userdata` alone.
4. Boot and watch the menu. Expected serial/log markers:
   `M2381>> UniXNUApp ENTRY`, config loaded, nura entry listed.
5. Select nura (or let the timeout default). Verify:
   - the menu draws at 1080×2400 in portrait;
   - the kernel boots with the expected `uname -v` `#N`;
   - `/proc/cmdline` contains the full nura command line;
   - display, touch, Wi-Fi and a suspend/resume cycle are unchanged.
6. Test `Restart` and `Power off` actions.
7. If nura boots, add a Marathon entry (same kernel or its own kernel) and
   a rescue entry; do not add systemd-boot or a UKI.

## Acceptance

- UniXNU menu appears from the ESP with no `boot_b` change.
- The `type = "linux"` nura entry boots the same rootfs as the current bare
  EFI stub.
- `uname -v` matches the kernel on the ESP; modules match the rootfs.
- Menu actions reset/power off work.
- Rollback is reflashing the old ESP; `boot_b` was never modified.

## Rollback

Reflash the previous `recovery_a` ESP image. No other partition was touched.

## If it fails

1. **Direct UKI fallback:** build a UKI from `vmlinuz-efi` and the full nura
   cmdline, put it at `\EFI\BOOT\BOOTAA64.EFI`, reflash `recovery_a`.
2. **systemd-boot only if multiple entries are needed and UniXNU is out**:
   systemd-boot + one UKI per role.
3. Do not overwrite `boot_b` to "make it work" in this session.

## Do not

- Do not flash `boot_b`; Mu stays the recovery path.
- Do not repartition `userdata`.
- Do not add a `.dtb` to a UKI or a UniXNU entry while `dtb = "firmware"` is
  in use.
- Do not use a raw `Image` without `CONFIG_EFI_STUB` for a `linux` entry.
- Do not add systemd-boot before the UniXNU menu is proven or rejected.
- Do not keep multiple `unixnu.toml` copies across volumes.

## Open questions for the session

- Does the menu accept volume/power key input under nura's Mu? If not, the
  timeout/default still boots; manual selection needs a follow-up.
- Does a standalone `UniXNU.efi` from the ESP find the config on its own
  volume and run in `Application` host mode? The source supports it; this is
  the first hardware test.
- Does the nura kernel accept the `LoadOptions` and `dtb = "firmware"`
  combination exactly as the forensic reader did? The reader used a file
  DTB; this test uses Mu's FdtBlob.
- Does the menu draw through nura Mu's GOP/GraphicsConsole without the
  firmware-integrated UniXNU package? Test on hardware.

## After this session

If the menu works, the UEFI story for nura and Marathon is settled:

```
Mu -> UniXNU.efi -> { nura entry, Marathon entry, rescue entry, actions }
```

No systemd-boot, no UKI required. If the ESP-only app does not run, the
fallbacks are direct UKI (single OS) or systemd-boot + UKIs (multi-entry);
the firmware-integrated `uefi-m2381` build remains the native option if the
menu itself is proven and you later want it in `boot_b`.
