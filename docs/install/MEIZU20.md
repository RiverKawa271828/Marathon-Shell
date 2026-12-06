# Installing Marathon on the Meizu 20 (m2381)

Bring-up guide for the port developer, not (yet) an end-user installer.
The phone this was written for runs the [nura](https://github.com/RiverKawa271828/nura-meizu-m2381)
postmarketOS image; flashing Marathon **replaces that rootfs**. Nothing in
this flow backs the phone up — take your own copy of `sda22`'s content
first if you want one. nura's r131 artifact set is public, so going back
means re-flashing its ESP + rootfs.

## How the phone boots

```
XBL → ABL → boot_b: Mu-Silicium (nura's fork, untouched)
        → recovery_a: 100 MiB FAT32 ESP
            \EFI\BOOT\BOOTAA64.EFI  EFI-stub kernel (zboot PE)
            \nura\boot.conf         entries: main (root=UUID + initrd),
                                    rescue (no initrd, kernel's own cmdline)
            \nura\initramfs.img     pmOS mkinitfs initramfs
        → userdata (sda22, ext4): the Marathon root
```

Only `recovery_a` and `userdata` are ever written. **Never flash
`boot_b`, `xbl`, `abl`, `tz`, `modem`, `dtbo_b`, `super`, `modemst*` or
`persist`** — `boot_b` holds the Mu firmware with the device tree baked
in; everything else is nura's red-line list, and it applies here.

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
- The ADSP firmware takes up to ~75 s to appear; audio, sensors and the
  modem all settle after it. The sensor barrier holds greetd until the
  accelerometer is up.
- Serial console: `ttyMSM0` 115200 8N1; USB networking through the NCM
  gadget (172.16.42.1) as under nura.

## What works, what does not

See [`devices/meizu/meizu20/BRINGUP.md`](../../devices/meizu/meizu20/BRINGUP.md)
for the phase checklist and the hardware table. Short version: display,
touch, GPU, Wi-Fi/BT, cellular data/SMS, GNSS and sensors are expected to
work (all proven on the same kernel under nura); audio needs its
PipeWire round (Phase 4); camera, NFC and fingerprint are later/absent.

## Diagnostics

- Black screen, no boot: rescue entry via Volume-Up; if even that fails,
  the ESP or kernel apk changed legs — rebuild both.
- Reboots fall into fastboot after a few tries: `qbootctl` did not mark
  the slot; boot Marathon once successfully (USB network + `qbootctl
  boot_succ_set` manually if needed) and it arms.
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
