# Meizu 20 (m2381) Marathon port — handoff (2026-12-07)

State after the repo-side pipeline round. Everything below is committed on
branch `meizu20-port`, pushed to the fork
`RiverKawa271828/Marathon-Shell` (`origin` = patrickjquinn upstream,
read-only for us). Strategy summary: **Path B** — Marathon rootfs on
nura's boot chain; see [BRINGUP.md](BRINGUP.md) for the full plan this
implements and [NURA-NOTES.md](NURA-NOTES.md) for the nura facts behind it.

## What exists (commits, oldest → newest)

| Commit | Piece |
|---|---|
| `3c0a1ec58` | the port docs themselves (BRINGUP/BOOT-CHAINS/NURA-NOTES/…) |
| `df42734b2` | `packaging/packages/linux-meizu-meizu20` — kernel apk; nura fork tarball fetched from a GitHub release asset, config byte-identical to nura r181 |
| `a672b24c6` | `packaging/packages/firmware-meizu-meizu20` — nura fw r5 mirror (GPU/ADSP/modem/ath12k/BT/CS35L45/mcfg + CSPL spk/rcv params); blobs are committed (repo practice, cf. q25-connsys-firmware) |
| `ae8929824` | four device-scoped forks: `modemmanager-meizu20` (AFW GNSS patch — stock MM cannot drive this modem's GPS), `iio-sensor-proxy-meizu20` (SSC + rotation-vote), `hexagonrpcd-meizu20` (audiopd/SSC static PDs), `tqftpserv-meizu20` (serves the modem mcfg tree) |
| `2e532d982` | `device-meizu-meizu20` (deviceinfo + lethal-i2c blacklist), `device-meizu-meizu20-marathon` (session/profile/hardware services carried from nura r107), manifests `device.toml` + `socs/sm8550.toml` enabled |
| `e97ebbffb` | pipeline patch `0066` (`MARATHON_IMAGE_LAYOUT=root-only`), `scripts/build-meizu20-image.sh`, `scripts/flash/flash-meizu20.sh` |
| `b2d182cdb` | CI device groups + release-gate branch, power-guard meizu section, `docs/install/MEIZU20.md`, DEVICE_SUPPORT/README rows |

## Verified / not verified

- ✅ `tools/devices/devices.py check` — 10 devices valid (includes the
  generated `device-profile.conf` sha pin).
- ✅ `scripts/ci/check-power-regressions.py` — passes with the meizu
  section (baseline options + WoWLAN/memsleep units asserted by name).
- ✅ 0066 generated against a clean duranium tree with the full series applied.
- ❌ **The apk/image build has never run end-to-end on this machine.**
  Stage 2 stops at: `~/.cache/marathon-build/duranium exists but has no
  Marathon patches applied` (a stale tree from the old OnePlus-6 era).
  Fix: move/delete that directory, then `bash
  scripts/build-meizu20-image.sh --packages-only` (expect the 270 MB
  kernel tarball download + clang kernel build + mesa; tens of minutes),
  then the full bake (drop `--packages-only`). Host deps installed so
  far: `qemu-efi-aarch64` (stage 1 gate; this host is Ubuntu 24.04
  userland). The fedora CI container already has mtools/e2fsprogs.

## The boot contract (do not break)

- `boot_b` = nura's Mu-Silicium **and is never flashed by anything
  here**. Mu reads `\nura\boot.conf` from the ESP (`recovery_a`, 100 MiB
  FAT32), passes the cmdline as LoadOptions and the initramfs via
  EFI_LOAD_FILE2; the DTB is baked into Mu's firmware FV (same kernel
  tree ⇒ same DTB).
- ESP layout: `\EFI\BOOT\BOOTAA64.EFI` (the kernel apk's
  `boot/vmlinuz-efi` — MsBootPolicy only tries the standard path),
  `\nura\boot.conf` (main entry `root=UUID=<root>` + `initrd=\nura\
  \initramfs.img`, rescue entry with no initrd/cmdline → the kernel's
  built-in `root=/dev/sda22`), `\nura\initramfs.img` (the root's
  mkinitfs output). Assembly recipe = nura's
  `nura-meizu-m2381/tools/make-esp-recovery.sh` geometry (mformat `-h 16
  -s 63 -F`), mirrored in `build-meizu20-image.sh`.
- **Two-legs rule**: ESP kernel and rootfs `/usr/lib/modules` must be the
  same kernel apk build; the wrapper compares `kernel.release` from both
  and refuses on mismatch. Flash ESP ⇒ flash the matching root.
- Red lines: write only `recovery_a` + `userdata` (sda22). Never
  `boot_b`/`xbl`/`abl`/`tz`/`modem`/`dtbo_b`/`super`/`modemst*`/`persist`.
  `flash-meizu20.sh` whitelist-enforces this.
- Reverting to nura = re-flash its public r131 ESP + rootfs artifacts.
  No backup is kept by design (owner's choice).

## Device-side bring-up (the human's part)

The owner flashes and tests personally, no backup. Order per
[BRINGUP.md](BRINGUP.md): Phase 0 sanity (phone boots nura) → flash →
Phase 1-2 acceptance (lock screen at 1080×2400, touch, 30 min no
compositor restart, no msm/DSI errors) → Phase 3 GPU/MSAA measurement →
Phase 4 audio (PipeWire round — the SWR chain unit from nura is
deliberately not shipped; amps/sndcard/route units are) → Phase 5
network/modem/GNSS/sensors → Phase 6 suspend → Phase 7 camera → Phase 8
decide on Path C (systemd-boot/UKI, OTA).

Gotchas that will bite: ADSP firmware takes up to ~75 s (audio/sensors/
modem settle after it; greetd holds on the accel barrier); ath12k must
keep WoWLAN (never `rmmod` at runtime); sleep is s2idle only and skips
syscore, hence the watchdog exemptions (base-config's 15 s hw watchdog
is overridden by `60-meizu20-watchdog.conf`); zram runs lz4 fine (CRYPTO
_LZ4=y — nura's lzo-rle quirk does not apply); the two gsm profiles live
in `/usr/lib/NetworkManager/system-connections` so the release gate sees
no baked connections.

## Sourcing rules for future rounds

- Kernel bump: regenerate the tarball
  (`git archive` of `linux-mobile-ports@meizu20-t4b`), attach as a new
  release asset on that repo, update the APKBUILD URL + sha512, bump
  pkgrel. The repo is 6.4 GB — GitHub archive URLs do NOT work for it.
- New patched packages follow the `modemmanager-mtk-ccci` shape:
  device-scoped name, `provides`/`replaces` the stock names, only the
  overlay depends on them. `build-image.sh`'s generic fork builder picks
  up every aport in the overlay's `depends=` — **no per-device block is
  needed**; the base `device-meizu-meizu20` reaches the build via the
  pipeline's device-aport sync.
- CI: `scripts/ci/packages.py` is device-parameterised (default
  jolla-jp2601); `image.yml` branches the gate/artifacts per device in
  exactly two places. `check-release-image.sh` itself is generic.
- Reference trees: `/home/ri/work/pmos_linux/pmos/pmaports` (branch
  `meizu20`; device r107 / kernel r181 / firmware r5),
  `/home/ri/work/linux-mobile-ports` (branch `meizu20-t4b`),
  `/home/ri/work/nura-meizu-m2381` (`script/build-esp.sh` is the ESP
  contract's ground truth), `/home/ri/work/meizu20/` (vendor harvest).

## Why the repo is full of Jolla

Nothing to do with this phone. Marathon revives Sailfish lineage
components — `keel-silica` is "Marathon Silica: Sailfish Silica QML for
Qt 6" (and runs Sailfish apps' QML), `pacific` is the Sailfish-named
browser — and upstream's flagship release device is the **Jolla Phone
JP2601** (MT6858, The Other Half connector → `marathon-tohd`). The whole
release pipeline (`image.yml`, the ci-packages store, the gate, the
carrier userdata layout) was built around it; this port reuses that
pipeline, which is why `packages.py`/`image.yml` were jolla-only until
they were parameterised (default stays jolla).
