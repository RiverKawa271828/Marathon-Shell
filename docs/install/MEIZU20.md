# Installing Marathon on the Meizu 20 (m2381)

Bring-up guide for the port developer, not (yet) an end-user installer.
The phone this was written for runs the [nura](https://github.com/RiverKawa271828/nura-meizu-m2381)
postmarketOS image; flashing Marathon **replaces that rootfs**. Nothing in
this flow backs the phone up — take your own copy of `sda22`'s content
first if you want one. nura's r131 artifact set is public, so going back
means re-flashing its ESP + rootfs.

## How the phone boots

```
XBL → ABL → boot_b: Mu-Silicium with the VolumeHandle fix
        → recovery_a: 100 MiB FAT32 ESP
            \EFI\BOOT\BOOTAA64.EFI  EFI-stub kernel (zboot PE)
            \nura\boot.conf         entries: main (root=UUID + initrd),
                                    rescue (no initrd, kernel's own cmdline)
            \nura\sm8550-meizu-20.dtb  main entry only
            \nura\initramfs.img     pmOS mkinitfs initramfs
        → userdata (sda22, ext4): the Marathon root
```

The main entry requires the VolumeHandle fix in the supplied Mu firmware.
Older Mu r196 can fall through to rescue when given `dtb=`. Verify the
installed firmware before updating the ESP. Rescue shares the EFI kernel and
uses Mu's pinned internal DTB with no initramfs. Subsequent Linux DT changes
ship on the ESP alongside the kernel.

Only `recovery_a` and `userdata` are ever written. **Never flash
`boot_b`, `xbl`, `abl`, `tz`, `modem`, `dtbo_b`, `super`, `modemst*` or
`persist`** — `boot_b` holds Mu and its rescue device tree; everything else is nura's red-line list, and it applies here.

## What you need

- A Linux PC with `fastboot` (android-tools), `img2simg`, `zstd`,
  `mtools` (mformat/mmd/mcopy), `e2fsprogs` (debugfs/e2fsck) and podman,
  plus ~12 GiB free under `~/.cache/marathon-build`.
- The Meizu 20 with an unlocked bootloader (the nura phone already is),
  charged past half.
- The firmware blobs: `packaging/packages/firmware-meizu-meizu20/` ships
  them (same set as nura's r5).

## 1. Build the image

```sh
./scripts/build-meizu20-image.sh
```

That runs the normal pipeline (power-regression guard → apks → root-only
mkosi bake) and then assembles the flashable pair in
`~/.cache/marathon-build/meizu20/`:

- `meizu20-duranium-<date>-<rev>.esp.img` — the ESP, from the kernel
  apk's `vmlinuz-efi` + the root's `/boot/initramfs` + `boot.conf`
  (the kernel's `CONFIG_CMDLINE`, re-rooted to the root image's UUID,
  plus a rescue entry).
- `meizu20-duranium-<date>-<rev>.root.ext4` (+ `.zst`) — the root.

The wrapper refuses output if the ESP kernel and the root's
`/usr/lib/modules` are not the same kernel apk build (the two-legs rule).

### Optional offline layer build

Select `meizu-meizu20` and enable `layers` in the Image workflow, or run
`MARATHON_LAYERS=1 ./scripts/build-meizu20-image.sh`. The normal ext4, ESP
and Mu artifacts remain available. The additional `layers/` directory
contains a system EROFS, a Meizu device EROFS and SHA256SUMS. **Do not
flash the EROFS files.** Mu boots the ext4 root. Layer selection at boot,
rollback and OTA delivery still require a Meizu-specific implementation.

To test a newer device layer with an existing system image, use a fresh
output directory and the newly built root. A directory works without root
privileges. Mounting an ext4 file requires root.

```sh
scripts/layers/split-meizu20-image.sh "$NEW_ROOT" "$NEW_VERSION" "$OUT" "$SYSTEM_EROFS"
```

Use an eight-digit YYMMDDNN version. This writes only the device layer and
its checksum, after checking the supplied system's packages, accounts,
platform level and the two verity trees. The system image stays unchanged.
The full wrapper also accepts `MEIZU20_SYSTEM_IMAGE` with `MARATHON_LAYERS=1`.

The device manifest assigns the kernel, firmware, base device and overlay
to the device layer. Helpers linked to system libraries, including the GNSS
XTRA subpackage, stay on the system side. The current system is derived
from the Meizu build and still contains downstream userland changes.
Compatibility with a stock Q25 or MP01 system has not been established.

## 2. Flash

Reboot the phone to the bootloader from the running system
(`adb reboot bootloader`, or `fastboot reboot bootloader` from nura's USB
networking shell), then:

```sh
./scripts/flash/flash-meizu20.sh --yes        # or without --yes to confirm
```

The script sparse-converts the root, writes `recovery_a` + `userdata`
and nothing else, and reboots. `--root-only` re-flashes userdata only
(for kernel-identical updates); `--dry-run` prints the commands.

## 3. First boot

- Mu loads `boot.conf`'s main entry automatically; **Volume-Up during
  reset opens Mu's UEFI boot menu** (rescue entry = the kernel's built-in
  `root=/dev/sda22` command line, no initramfs).
- First boot grows the ext4 root to fill the ~464 GiB partition
  (`meizu-grow-rootfs.service`) and `qbootctl` marks the ABL slot
  successful so the retry counter does not fall to fastboot.
- The sensor barrier holds greetd until the accelerometer is available.
  On the repaired development image, ADSP was up around 4 s, the
  sensor barrier passed around 31 s, and Marathon acquired DRM around
  32 s. See the [handoff](../../devices/meizu/meizu20/HANDOFF.md) for
  the tested image and the full startup comparison.
- Serial console: `ttyMSM0` 115200 8N1; USB networking through the NCM
  gadget (172.16.42.1) as under nura.

## What works, what does not

See the [current comparison with Nura](../../devices/meizu/meizu20/HANDOFF.md#与-nura-的对齐盘点2026-12-11)
for device evidence and remaining checks, and
the [current bring-up workflow](../../devices/meizu/meizu20/BRINGUP.md#current-workflow)
for the build and device checks.

## Diagnostics

- Black screen after manually unpacking APKs: from the USB debug
  shell, verify that the mounted root resolves `/sbin/init` to systemd.
  A tar extraction over the root can replace the merged `/sbin`
  symlink. Stage package files separately and place their `sbin/`
  executables under `/usr/bin/` on the merged root.
- For boot diagnostics, hold Volume-Up for the Mu menu. The development
  phone also has a USB debug entry documented in the handoff.
- Reboots fall into fastboot after a few tries: `qbootctl` did not mark
  the slot; verify `qbootctl-meizu.service` and its journal after
  booting Marathon.
- Wi-Fi dead after sleep: the WoWLAN unit must be up; never `rmmod`
  ath12k at runtime.
- Suspend hangs/panic: `no_console_suspend` and the watchdog exemptions
  are load-bearing; see nura's
  [SUSPEND-S2IDLE.md](https://github.com/RiverKawa271828/nura-meizu-m2381/blob/master/docs/SUSPEND-S2IDLE.md).

## Going back to nura

Re-flash nura's artifacts to the same two partitions: its ESP image
(`esp-recovery-v*.img.gz`) to `recovery_a` and its rootfs to `userdata`
(`fastboot flash userdata ...`), exactly as nura's own flashing docs
describe. `boot_b` never changed.
