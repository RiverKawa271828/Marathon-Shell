# Boot chains: standard UEFI, Android boot.img, and this phone

> **Historical reference.** For current firmware requirements and flashing,
> follow the [Meizu 20 install guide](../../../docs/install/MEIZU20.md#how-the-phone-boots).
> The main entry requires Mu with the VolumeHandle fix and loads the DTB
> from the ESP. Rescue uses Mu's internal DTB without an initramfs.

This note answers one question: what "the standard boot chain" means, what
the Meizu 22 port actually did, and which of those routes the Meizu 20
(m2381) can take without breaking the chain that already works.

Short version:

- **Marathon's standard is UEFI → systemd-boot/UKI → kernel + initramfs →
  root.** The Meizu 20 already has the UEFI half (Mu-Silicium). Replacing
  the ESP payload is enough to get the rest; Mu does not need to change.
- **The Meizu 22 Linux port did not use UEFI.** It uses the Android
  `boot.img` route: ABL loads a kernel `Image` with the DTB, initramfs and
  command line all built into the image. Its UEFI repository is for the
  separate UniXNU/XNU line, not for Linux.
- The Android `boot.img` route is interesting but unproven on m2381: nura's
  direct-ABL attempts failed in seven combinations. It is a bounded
  experiment, not a prerequisite for Marathon.

> ## 2026-12-05 update — the nura Mu chain now covers the standard half
>
> The Meizu 20 firmware (nura's m2381Pkg, based on Mu-Silicium) was extended
> so a Linux distribution can be booted without systemd-boot and without a
> UKI:
>
> - ESP `\nura\boot.conf` is the entry table; Mu passes the **command line**
>   (LoadOptions) and **initrd** (`EFI_LOAD_FILE2`, vendor-media handle;
>   size query must return `EFI_BUFFER_TOO_SMALL`) to the EFI-stub kernel.
> - `root=UUID=...` is used instead of a baked partition number.
> - Each entry is a normal `Boot####`; **hold Volume Up** at boot for the
>   standard "Please select boot device" menu (Volume keys + Power). With no
>   key the first entry boots automatically; a failed entry falls through
>   `BootOrder`.
> - UEFI variables are RAM-backed on this device: options are rebuilt from
>   `boot.conf` on every boot, and `BootNext`/`OsIndications` set from Linux
>   do not survive a reset.
>
> **Consequence for Marathon (user decision, 2026-12-05): flash Marathon as
> a whole-device image for now; no dual-boot with nura.** If a shared menu
> is wanted later, add a `boot.conf` entry (Marathon kernel + initramfs on
> the ESP, `root=UUID/PARTUUID` of its rootfs). systemd-boot/UKI remain a
> fallback only if the firmware path ever proves insufficient.

## The three chains

### 1. Standard UEFI (Marathon, Librem 5, Q25, and what this phone can do)

```
SoC firmware (XBL/ABL, signed)
  -> boot_b: Mu-Silicium UEFI            (already on this phone)
       -> ESP (recovery_a, FAT32, 100 MiB)
            \EFI\BOOT\BOOTAA64.EFI = systemd-boot
                 -> loader entry / UKI
                      -> Linux kernel + initramfs + command line
                           -> root filesystem
```

Who supplies what:

| Piece | Supplied by |
|---|---|
| Device tree | Mu's FdtBlob (the kernel gets it through the UEFI configuration table) |
| Command line | systemd-boot loader entry, or the UKI's embedded `.cmdline` |
| Initramfs | separate `initrd` line, or the UKI's embedded `.initrd` |
| Root | loader/UKI command line (`root=/dev/sda22`, PARTUUID, carrier, …) |
| Boot menu / fallback entries | systemd-boot (`loader/entries/*.conf`, `EFI/Linux/*.efi`) |

This is the chain Marathon's image pipeline expects. On a U-Boot device the
first stage is U-Boot instead of Mu; the ESP → systemd-boot/UKI half is the
same.

### 2. Android boot image (Meizu 22 Linux line)

```
XBL/ABL (stock, signed)
  -> boot_a/boot_b: stock-format boot.img
       kernel field = Linux Image
         + built-in DTB (CONFIG_ARM64_..._BUILTIN_DTB)
         + embedded initramfs (CONFIG_INITRAMFS_FORCE)
         + built-in command line (CONFIG_CMDLINE_FORCE)
       -> kernel -> initramfs -> root (GPT partition named "linux")
```

There is no UEFI and no systemd-boot. The bootloader loads one PE/Image and
jumps to it; everything the kernel needs is already inside the Image. The
image keeps the stock AVB header/footer as a container, but the vendor
signature does not authenticate the new kernel, so the phone must be
unlocked with verification disabled.

This is the standard Android boot flow, not the standard UEFI flow.

### 3. What the Meizu 20 runs today

```
XBL -> ABL -> boot_b: Mu-Silicium UEFI
                 -> recovery_a ESP: \EFI\BOOT\BOOTAA64.EFI = vmlinuz-efi
                      (kernel EFI stub, no boot manager, no initramfs)
                 -> root=/dev/sda22 (baked into the kernel command line)
```

It is **UEFI**, but only the firmware-and-PE-loading half. It has no boot
manager, no external command line, no initramfs and no boot entries. That is
why the current image looks non-standard even though the hard part (a
working UEFI on a signed Android boot chain) is already done.

## What the Meizu 22 port actually does

The organisation is
[MEIZU-22-SM8735-Development](https://github.com/MEIZU-22-SM8735-Development).
It has two independent lines:

| Repository | What it is | Boot |
|---|---|---|
| [`linux`](https://github.com/MEIZU-22-SM8735-Development/linux) | mainline kernel for the Arch Linux port | Android boot.img |
| [`tools`](https://github.com/MEIZU-22-SM8735-Development/tools) | build, pack, flash, console | `pack-boot.py` |
| [`rootfs`](https://github.com/MEIZU-22-SM8735-Development/rootfs) | Arch Linux ARM user space | `build-images.sh` |
| [`initramfs`](https://github.com/MEIZU-22-SM8735-Development/initramfs) | PID 1, rescue shell, GPT tooling | embedded in Image |
| [`UniXNU-UEFI-MEIZU-22`](https://github.com/MEIZU-22-SM8735-Development/UniXNU-UEFI-MEIZU-22) | m2582Pkg UEFI overlay on uefi-sheng | for the UniXNU/XNU line |

Evidence from the Linux line:

- `rootfs/build-images.sh` builds two boot images, `ARCH-RESCUE.img` and
  `ARCH-NORMAL.img`, and says to flash them with
  `fastboot flash boot_a <img> && fastboot flash boot_b <img>`.
- `tools/pack-boot.py` requires `CONFIG_INITRAMFS_FORCE=y`,
  `CONFIG_CMDLINE_FORCE=y` and `CONFIG_IKCONFIG=y`; it packs the kernel
  `Image` into a stock v4 `boot.img` and keeps the stock AVB footer. It
  states that the OEM signature does not authenticate the new kernel and
  that verification must be disabled.
- `linux/arch/arm64/configs/meizu_m2582_defconfig` has
  `CONFIG_INITRAMFS_FORCE=y`,
  `CONFIG_ARM64_MEIZU_M2582_BUILTIN_DTB=y`,
  `CONFIG_CMDLINE="..."` and `CONFIG_CMDLINE_FORCE=y`.
- The initramfs `/init` finds the root by GPT partition name `linux`
  (falling back to `/dev/sda24`) and switch-roots into it.

So the Meizu 22 "standard" is the **Android boot image** standard. It is a
clean, simple chain for an Arch/OpenRC port, but it is not the
systemd-boot/UKI chain Marathon uses, and it is not evidence that m2381's
ABL accepts the same recipe.

## Can the Meizu 20 change to the standard UEFI chain?

**Yes, and it is the low-risk route.** Mu already loads a PE image from the
ESP and its DXE set includes the pieces systemd-boot needs:

- `BdsDxe`, `BootManagerMenuApp`
- `Fat`, `PartitionDxe`, `DiskIoDxe`
- `GraphicsConsoleDxe`, `ConSplitterDxe`, `SimpleTextInOutSerialDxe`,
  `UsbKbDxe`
- `DxeCore` (LoadImage/StartImage)

What changes is only the ESP payload:

```
recovery_a/
  EFI/BOOT/BOOTAA64.EFI      systemd-boot (or a UKI)
  loader/loader.conf
  loader/entries/meizu20.conf
  EFI/Linux/                 optional UKIs
  vmlinuz-efi                the current 14 MB kernel PE
  initramfs.img              optional
```

A loader entry is enough:

```ini
# loader/entries/meizu20.conf
title   Marathon on Meizu 20
linux   /vmlinuz-efi
initrd  /initramfs.img
options root=/dev/sda22 rootwait rw loglevel=3 no_console_suspend \
        fw_devlink=off clk_ignore_unused pd_ignore_unused \
        icc-rpmh.qos_disable icc_rpmh_qos_disable oops=panic
```

Facts that make this practical:

- The current `vmlinuz-efi` is about 14 MB (zboot PE,
  `CONFIG_EFI_ZBOOT=y`, `CONFIG_EFI_STUB=y`). The ESP is 100 MiB, so
  systemd-boot + kernel + a normal initramfs fit.
- The kernel's EFI stub uses the bootloader command line when the loader
  passes one; the built-in `CONFIG_CMDLINE` is only a fallback for an empty
  load options string. A loader entry must therefore carry the full nura
  command line, including `root=`.
- The device tree still comes from Mu. systemd-boot does not replace it; the
  kernel receives the same FdtBlob as today.
- If systemd-boot fails, reflash the old ESP image. `boot_b` (Mu) is not
  touched, so this is a one-leg rollback.

The first test should be a **UKI or systemd-boot with the current kernel and
no initramfs** to prove Mu → systemd-boot/UKI → kernel. Add the initramfs
and Marathon's rootfs after that. A UKI is the smaller step because Mu can
load it directly as `BOOTAA64.EFI`; systemd-boot adds the menu and multiple
entries.

### UKI variant

`ukify` (systemd) can build one PE containing the kernel, command line and
optional initramfs:

```sh
ukify build \
  --linux=vmlinuz-efi \
  --initrd=initramfs.img \
  --cmdline="root=/dev/sda22 rootwait rw ..." \
  --output=BOOTAA64.EFI
```

Put it on the ESP as `\EFI\BOOT\BOOTAA64.EFI`; Mu loads it, systemd-stub
runs the embedded kernel. No loader entries and no menu. This is the
smallest "standard UEFI" change and a good first experiment.

For Marathon's carrier/OTA later, systemd-boot plus loader entries is the
more useful shape: it can list several kernels/roots and fall back.

## Can the Meizu 20 take the Meizu 22 route?

**In principle, yes; in practice it is an unproven experiment on m2381.**

nura tried direct ABL boot of a mainline kernel in 2026-09 and it died about
0 s after `Start Kernel`, with no console. Seven combinations of DTB,
command line, load address and delivery form (v2/v4) were eliminated; the
cause was never observed. That is why the Mu chain exists. See nura's
[BOOT-CHAIN-RE.md](https://github.com/RiverKawa271828/nura-meizu-m2381/blob/master/docs/BOOT-CHAIN-RE.md)
§2.

The Meizu 22 recipe adds three things nura's seven combinations did not
have together:

1. a **built-in DTB** in the Image (the ABL does not have to pass one),
2. an **embedded initramfs** (`CONFIG_INITRAMFS_FORCE=y`),
3. a **forced built-in command line** (`CONFIG_CMDLINE_FORCE=y`).

That is a different axis from "put a DTB in the boot header". It could be
what makes ABL's handoff survivable on m2381, or m2381's ABL may still
reject it for its own reasons (BoardDtMatch, AVB, slot state). Nobody has
tested it.

If we want to test it, the safe shape is:

1. Build a **rescue** Image with the built-in DTB, an embedded rescue
   initramfs (USB NCM/serial console) and a forced command line.
2. Pack it as a stock v4 `boot.img` with an OEM `boot.img` as the AVB
   donor, as `pack-boot.py` does.
3. Try `fastboot boot` first if the ABL supports it; otherwise flash
   `boot_a` and keep `boot_b` (Mu) intact, so the UEFI chain remains a
   fallback.
4. Only if the rescue image reaches its console, try a root filesystem.

Do not overwrite `boot_b` (Mu) for this experiment. A failed kernel in
`boot_b` removes the only working UEFI recovery path and leaves fastboot/EDL
as the way back.

## UniXNU boot manager: the menu that already exists

The UniXNU tree has a real UEFI boot manager, not just a kernel loader. It
is the menu the UniXNU/iOS line uses, and it already supports Linux
entries.

What it is:

- `UniXNU.efi`, a ~151 KiB UEFI application (`UEFI_APPLICATION`, "runs on
  any standard UEFI implementation"). The m2381 UEFI repo builds it and
  ships it in `m2381Pkg` next to `UniXNUDxe` and `DarwinBoot`.
- It reads `\EFI\UniXNU\unixnu.toml` from the volume it was started from,
  then scans the other volumes. A config is optional; without one it shows
  its built-in Restart/Power off/Tools menu.
- Menu features: timeout, default entry, confirmation prompts with choices,
  portrait layout for a 1080×2400 panel, graphics or text console, and
  action entries (`reset`, `shutdown`, `exit`, `tools`).
- Entry types: `linux`, `efi`, `action`, `xnu`.

The `linux` type is the one that matters here. In
`UniXNULib/Boot.c` it:

1. prepares the device tree (`dtb = "firmware"` uses Mu's FdtBlob, a path
   uses a file on the payload volume),
2. publishes `initrd` through `EFI_LOAD_FILE2` (the standard Linux EFI
   initrd media),
3. `LoadImage`s the kernel path (an EFI-stub kernel, not a raw Image),
4. sets the entry's `args` as the image `LoadOptions`,
5. `StartImage`s it.

That is exactly the nura kernel contract: an EFI-stub kernel, a command
line, an optional initrd, and Mu's device tree. The m2381 UniXNU tree even
has a working precedent: `payload.py` adds a `type = "linux"` forensic
reader entry with `dtb = "Payloads/forensic.dtb"` and the nura early-boot
argument set.

A config for this phone could look like:

```toml
version = 1

[boot]
timeout = 5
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
args = "root=/dev/sda22 rootwait rw loglevel=3 no_console_suspend fw_devlink=off clk_ignore_unused pd_ignore_unused icc-rpmh.qos_disable=1 icc_rpmh_qos_disable=1 oops=panic init=/usr/lib/systemd/systemd"

[[entry]]
id = "marathon"
title = "Marathon"
type = "linux"
path = "Payloads/vmlinuz-efi"
dtb = "firmware"
args = "root=/dev/sda22 rootwait rw loglevel=3 no_console_suspend fw_devlink=off clk_ignore_unused pd_ignore_unused icc-rpmh.qos_disable=1 icc_rpmh_qos_disable=1 oops=panic"

[[entry]]
id = "rescue"
title = "Rescue shell"
type = "linux"
path = "Payloads/vmlinuz-efi"
dtb = "firmware"
initrd = "Payloads/rescue-initrd.img"
args = "console=tty1 loglevel=7 no_console_suspend rdinit=/bin/sh"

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

Two ways to use it:

1. **ESP-only (try this first).** Copy `UniXNU.efi` to the ESP as
   `\EFI\BOOT\BOOTAA64.EFI`, put `EFI/UniXNU/unixnu.toml` and
   `Payloads/vmlinuz-efi` (plus optional initrd) on the same FAT volume.
   Mu loads the app, the app scans the ESP, the menu appears. No `boot_b`
   change, no `UniXNUDxe`, no `DarwinBoot`, no systemd-boot. This is the
   lowest-risk way to prove the menu and the `linux` entry.
2. **Firmware-integrated.** Build the `uefi-m2381` tree (nura's m2381Pkg
   plus `UniXNU.inf`, `UniXNUDxe.inf`, `DarwinBoot`) and flash `boot_b`.
   The menu is then part of the firmware and `UniXNUDxe` registers it as a
   boot option. More native, but it is a Mu change and must be
   regression-tested against nura's display/DT/suspend stack.

Caveats:

- **Standalone from the ESP is not the documented default** (the documented
  path is firmware volume + `UniXNUDxe`), but `UniXNU.inf` is explicitly a
  UEFI application and the source has an `Application` host mode. It should
  run; test it before relying on it.
- **The `linux` entry needs an EFI-stub kernel** such as `vmlinuz-efi`. A
  raw `Image` without `CONFIG_EFI_STUB` is not this path.
- **Input.** The menu needs UEFI console input for manual selection. nura's
  Mu has the Silicium keypad drivers, but volume/power keys in the menu are
  not verified. Without input, `timeout`/`fallback_timeout` and `default`
  still boot the default entry.
- **One config.** The manager scans volumes for `unixnu.toml`; keep a single
  authoritative copy or you may get the wrong menu.
- **It is maintained for UniXNU/iOS.** The Linux path is used by the
  forensic reader, but a full nura/Plasma desktop is a new use; treat the
  first boot as a test.

If this works, it is a better fit than systemd-boot for this phone: a
native portrait menu, volume-key actions, Linux entries with per-entry
cmdline/initrd/DTB, and no extra boot-manager package. If it does not, fall
back to a direct UKI (single OS) or systemd-boot + UKIs (multi-entry).

## Recommendation for nura and Marathon

**The menu already exists: try the UniXNU boot manager first.** It is a
~151 KiB UEFI application with a phone menu, Linux entries, per-entry
cmdline/initrd/DTB and reset/shutdown actions. If it runs standalone from
the ESP, it replaces both systemd-boot and the UKI layer: one menu, nura
and Marathon entries, no Mu flash, no extra boot-manager package.

**If UniXNU does not run from the ESP:** the minimum is Mu → UKI; the
multi-entry fallback is Mu → systemd-boot → UKI(s). Keep the root on
`sda22` at first; move it to a carrier only when OTA/encryption needs it.

| Need | UniXNU menu (if ESP-only works) | Direct UKI | systemd-boot + UKI |
|---|---|---|---|
| single OS, single kernel | works, but a menu is optional | enough | unnecessary |
| nura + Marathon, or a rescue entry | **best fit**: `type = "linux"` entries | rewrite `BOOTAA64.EFI` | menu and entries |
| reset / power off / tools | built-in action entries | no | no (boot manager only) |
| rollback / boot counting | entry selection, no auto count | manual reflash | automatic/entry |
| OTA | custom | custom | boot counting and entries |
| Mu compatibility risk | one app, built for m2381 | lowest: one PE | one more UEFI app |
| ESP use | app + config + kernels | one UKI | systemd-boot + entries |

```
XBL -> ABL -> boot_b: Mu-Silicium (untouched)
                 -> recovery_a ESP
                      \EFI\BOOT\BOOTAA64.EFI = systemd-boot
                      \EFI\Linux\nura.efi      UKI: kernel + initramfs + nura cmdline
                      \EFI\Linux\marathon.efi  UKI: kernel + initramfs + Marathon cmdline
                      \EFI\Linux\rescue.efi    UKI: rescue cmdline (root=... or rescue shell)
                 -> root=/dev/sda22 (or carrier later)
```

### Bootstrap in five steps

1. **Try the UniXNU boot manager from the ESP.** Put `UniXNU.efi` at
   `\EFI\BOOT\BOOTAA64.EFI`, `EFI/UniXNU/unixnu.toml` and
   `Payloads/vmlinuz-efi` on the same FAT volume. Add one `type = "linux"`
   nura entry (with `dtb = "firmware"` and the full nura cmdline) and the
   built-in Restart/Power off actions. No `boot_b`, no `UniXNUDxe`, no
   systemd-boot. If the menu appears and nura boots, this is the chain:
   add Marathon/rescue entries and stop.
2. **If UniXNU does not run from the ESP, use a direct UKI.** Build one
   UKI from the current 14 MB `vmlinuz-efi` and the full nura command line,
   with or without an initramfs, and put it at `\EFI\BOOT\BOOTAA64.EFI`.
   This proves Mu → UKI → kernel without a boot manager. Rollback =
   reflash the current ESP image; `boot_b` is untouched.
3. **If you need multiple entries and UniXNU is out, add systemd-boot.**
   Put systemd-boot at `\EFI\BOOT\BOOTAA64.EFI`, the UKIs in
   `\EFI\Linux\`, and one loader entry per role (nura, rescue, Marathon).
   Verify the menu, the default entry and a fallback entry.
4. **Add the initramfs.** Start with a minimal one that finds the root
   (the kernel can still mount `sda22` directly), then add the hooks
   Marathon needs (root discovery, carrier, encryption, OTA). With an
   initramfs, drop `init=/usr/lib/systemd/systemd` from that entry:
   the initramfs `/init` takes over and switch-roots to systemd. Keep the
   explicit `init=` only in the no-initramfs entry.
5. **Carrier/A-B only when needed.** Move the root to a carrier file and
   use systemd-boot's boot counting/rollback for OTA (or UniXNU entries if
   it stayed). Keep the raw `sda22` root as the bring-up fallback until the
   carrier path is proven.

### Why this shape

- **The UniXNU menu is already built and m2381-specific.** It is a UEFI
  app with a phone menu and `linux`/`efi`/`action` entries; using it avoids
  both systemd-boot and the UKI layer. The fallback is direct UKI (single
  OS) or systemd-boot + UKIs (multi-entry with boot counting).
- **One kernel, many command lines.** The Meizu 22 port needs two boot
  images (`ARCH-RESCUE` and `ARCH-NORMAL`) because `CONFIG_CMDLINE_FORCE=y`
  bakes the command line into the Image. With UniXNU Linux entries or UKIs,
  the same kernel gets a normal, a rescue and a Marathon variant, each with
  its own cmdline — no duplicate kernel builds.
- **nura and Marathon can coexist.** UniXNU or systemd-boot lists both as
  separate entries. They can share the kernel or use different ones; each
  rootfs keeps its own `/usr/lib/modules`.
- **Rollback is a boot entry.** A bad entry is one menu selection away from
  the previous one; systemd-boot's boot counting can make that automatic.
  With direct UKI or UniXNU, the equivalent is selecting or reflashing.
- **Mu stays the device tree owner.** Do not put a `.dtb` in a UKI; the
  kernel must keep using Mu's FdtBlob. For UniXNU, `dtb = "firmware"` does
  exactly that.
- **The ESP is big enough to start.** 100 MiB holds the 14 MB kernel and a
  normal initramfs, with or without a boot manager. Measure before adding
  A/B images.

### What changes in nura's engineering

- `build-esp.sh` becomes a boot-image builder: a direct UKI for the
  single-boot case, or systemd-boot + one UKI per role when multiple
  entries are needed. `BOOTAA64.EFI = vmlinuz-efi` goes away either way.
- `verify.sh` gains a check that each UKI's kernel build (`uname -v` /
  `#N`) matches the `/usr/lib/modules` in its rootfs, and that the UKI's
  command line still carries the nura platform flags
  (`no_console_suspend`, `clk_ignore_unused`, `pd_ignore_unused`,
  `fw_devlink=off`, the ICC QoS switches, `oops=panic`).
- `upgrade.sh` updates the UKI (ESP leg) and the kernel apk (modules leg)
  as one round; `boot_b` is never touched.
- Command-line changes no longer need a kernel rebuild; they rebuild the
  UKI. This retires the "bake the root into CONFIG_CMDLINE" constraint
  (nura TD-09) without changing Mu. Keep the command line per entry: the
  no-initramfs UKI keeps `init=/usr/lib/systemd/systemd`, the initramfs
  UKI omits it and lets `/init` switch-root.
- Keep the current ESP image as the rollback artifact until the new chain
  has survived several reboots and a suspend/resume cycle.

### Why not the alternatives

- **Keep the bare EFI-stub kernel.** It works, but it has no external
  command line, no initramfs, no menu and no rollback entry. Every
  cmdline/rescue change is a kernel rebuild, and Marathon cannot use its
  standard image shape. The only thing it saves is the UKI build step.
- **Android boot.img (Meizu 22 route).** It removes Mu and matches the
  Android boot flow, but on m2381 it is unproven (seven failed direct-ABL
  combinations), it needs a built-in-DTB kernel patch, and it throws away
  the UEFI fallback. Keep it as a separate experiment, not the main line.
- **systemd-boot with separate kernel/initrd files.** Valid, and useful as
  a temporary development entry, but UKIs are self-contained, harder to
  drift, and give the same menu/rollback with less file shuffling.


## Next session: first UEFI experiment

Execution card: [NEXT-SESSION-UEFI.md](NEXT-SESSION-UEFI.md). Goal: prove
**Mu → UniXNU menu → Linux entry → nura kernel** with no `boot_b` change
and no rootfs change. If the menu does not come up, fall back to a direct
UKI.

Inputs:

- the current ESP image (`esp-recovery-v122.img.gz` or whatever is current)
  as the rollback artifact;
- `UniXNU.efi` (~151 KiB) from the `uefi-m2381` build, or from the
  `out/m2381/uefi` build tree;
- the current kernel apk / `vmlinuz-efi` (about 14 MB);
- the full nura command line from
  `config-meizu-meizu20.aarch64` (`CONFIG_CMDLINE`), including
  `root=/dev/sda22` and `init=/usr/lib/systemd/systemd` for this
  no-initramfs test;
- `ukify` only for the fallback UKI.

Steps:

1. Write a FAT32 ESP image with:
   - `\EFI\BOOT\BOOTAA64.EFI` = `UniXNU.efi`;
   - `\EFI\UniXNU\unixnu.toml` with one `type = "linux"` nura entry
     (`path = "Payloads/vmlinuz-efi"`, `dtb = "firmware"`, full nura
     `args`) and the Restart/Power off action entries;
   - `\Payloads\vmlinuz-efi` = the current kernel.
2. Flash only `recovery_a` with the new ESP; leave `boot_b` (Mu) and
   `userdata` alone.
3. Boot and verify: the UniXNU menu appears; selecting nura boots;
   `uname -v` still shows the expected `#N`; `/proc/cmdline` contains the
   full nura command line; display, touch, Wi-Fi and a suspend/resume cycle
   are unchanged.
4. If the menu does not appear or the Linux entry fails, fall back: build
   one UKI with
   `ukify build --linux=vmlinuz-efi --cmdline="<full nura cmdline>" --output=BOOTAA64.EFI`,
   put it at `\EFI\BOOT\BOOTAA64.EFI`, and repeat the boot test.
5. If either fails, reflash the old ESP image. `boot_b` was never touched.

Acceptance: the phone reaches the same desktop/rootfs through the menu (or
the fallback UKI). Then add the Marathon entry, the rescue entry and a
minimal initramfs (drop `init=` there), and only later the carrier/OTA
layout.

## References

- Marathon image/boot model:
  [`docs/IMAGE_BUILD_ARCHITECTURE.md`](../../../docs/IMAGE_BUILD_ARCHITECTURE.md)
- nura boot chain reverse engineering:
  <https://github.com/RiverKawa271828/nura-meizu-m2381/blob/master/docs/BOOT-CHAIN-RE.md>
- nura design and current image layout:
  <https://github.com/RiverKawa271828/nura-meizu-m2381/blob/master/docs/DESIGN.md>
- Meizu 22 Linux line:
  <https://github.com/MEIZU-22-SM8735-Development/linux>
  <https://github.com/MEIZU-22-SM8735-Development/tools>
  <https://github.com/MEIZU-22-SM8735-Development/rootfs>
  <https://github.com/MEIZU-22-SM8735-Development/initramfs>
- Meizu 22 UEFI line (UniXNU, not Linux):
  <https://github.com/MEIZU-22-SM8735-Development/UniXNU-UEFI-MEIZU-22>
- UniXNU boot manager source (`package/UniXNUPkg`, `UniXNULib`):
  <https://github.com/UniXNU/UniXNU>
- UniXNU boot configuration reference:
  <https://unixnu.com/reference/boot-configuration>
