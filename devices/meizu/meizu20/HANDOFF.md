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
  The "stale OnePlus-6 duranium tree" named below was a misdiagnosis:
  the blocker was the wrapper's own free-space check pre-creating the
  `duranium/` skeleton, which bootstrap's guard then rejected (fixed in
  09caad986). The deeper blocker this machine cannot fix locally: it is
  **x86_64** and the podman apk builders are native-arch — the first
  compiled package fails with "not available for the target
  architecture". Working local recipes are in the "Local build" section
  below; the kernel apk and the 26-package remainder were moved to a
  pmbootstrap cross queue instead. `--packages-only` works on any arm64
  host or CI as-is.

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

## Local build on this host (2026-12-07 round 2)

The build host is x86_64 (Fedora kernel) with the ZCode session inside an
Ubuntu-24.04 podman container. Facts that cost hours and must not be
re-derived:

- **Channel**: everything build-ish runs on the HOST through a systemd
  `--user` service unit (`systemd-run --user -p Environment=... -p
  StandardOutput=file:/tmp/x.log`). The agent's shell is the container:
  sudo is fake root there, rootless podman cannot create userns mappings
  at all, and poking podman from inside can kill the session (ZCode
  itself lives in the `ubuntu_lastest` distrobox container). Pin
  `MARATHON_BUILD_DIR=/home/ri/ubuntu/.cache/marathon-build` on the unit
  — both container and host agree on `$HOME`.
- **Kernel apk** (77 MB, `linux-meizu-meizu20-7.3.0_rc6-r0`): built via
  nura's pmbootstrap cross machinery in ~35 min of compile. Recipe:
  git-worktree the nura pmaports (`--detach` — the main checkout owns
  the `meizu20` branch), replace
  `device/downstream/linux-meizu-meizu20/` with this repo's APKBUILD +
  config, seed the locally generated source tarball
  (`git archive --prefix=linux-meizu-meizu20-fork-v$pkgver/` from
  `linux-mobile-ports@75dfc65739a7` — no 270 MB download) into
  `.pmbootstrap/cache_distfiles`, then `pmbootstrap-meizu.sh -p <worktree>
  checksum <pkg> && ... build <pkg> --force` (serial rule: one pmbootstrap
  at a time, host only). pmbootstrap's cross = native clang crossdirect +
  aarch64 buildroot under binfmt; do NOT try to replicate it in podman.
- **26-package queue** (wpewebkit qt6-qtbase mesa libcamera … overlay):
  same worktree trick with all aports staged under `device/downstream/`
  (overwrite stock locations, e.g. `temp/libcamera`), plus a seeded
  `Marathon-Shell-main.tar.gz` (`git archive --prefix=Marathon-Shell-main/`)
  so the tree-sourced aports build OUR commit, not upstream main — the
  container pipeline's fetch would have pulled upstream main and silently
  built the wrong tree. Queue script shape:
  checksum + `build --force` per package, copy every newer-than-T0 apk
  (subpackage apks like `libmm-glib` ride along) into
  `duranium/mkosi.packages/`.
- **The arch trap**: pmbootstrap's arch deduction prefers the NATIVE arch
  for standalone builds of multi-arch aports (`arch="all"`,
  wpewebkit/qt6/mesa all qualify) and produces useless x86_64 apks. The
  queue cfg sets `build_default_device_arch = true`. The podman builders
  have the same trap (native containers); on non-arm64 hosts the wrapper
  exports `MARATHON_PODMAN_ARCH_ARGS` (platform + qemu-static bind) for
  emulation — fine for noarch/small packages, useless for the heavy ones
  (kernel class: use the pmbootstrap path).
- **Mirrors**: apk.static runs under `sudo env -i`; env-var proxies never
  reach it. Current state: user runs TUN global proxy, official dl-cdn
  works. Fallback without TUN: NJU mirror
  (`alpine_custom = https://mirror.nju.edu.cn/alpine/` in the queue cfg;
  ~360 KB/s direct, TUNA/aliyun 403).
- **Reuse**: nura's `.pmbootstrap/packages/edge/aarch64/` gave exactly
  one package (firmware-meizu-meizu20-1-r5, version-identical). Their
  modemmanager/hexagonrpcd/iio-sensor-proxy/tqftpserv builds are the
  stock ones; the Marathon `-meizu20` forks carry the deltas and must
  build. Their cache_distfiles gave hexagonrpcd/iio-sensor-proxy/
  modemmanager source tarballs (version-matched), not libcamera (ours is
  a git snapshot, theirs a release).
- **New repo fixes this round** (all committed on this branch): the
  space-check self-block, gate modes, ESP tool pre-check,
  `MARATHON_PODMAN_ARCH_ARGS`, kernel boot/config (wrapper reads the
  aport config file; APKBUILD now installs it), wpewebkit
  xdg-dbus-proxy makedepends.
- **Open items**: (1) the 26-package queue was still running at handoff
  (`systemctl --user status pmb-marathon-queue`, log
  /tmp/pmb-queue8.log) — verify `mkosi.packages/` has the full set with
  aarch64 apks only (x86_64 ones are poison). (2) The **mkosi bake**
  (stage 4) has never run on x86_64 — mkosi must produce an aarch64
  rootfs, which needs binfmt/qemu-user for the package manager inside
  its build container, and the device config may pin architecture; not
  yet verified. If the bake fights back, the arm64 CI (image.yml,
  workflow_dispatch, device=meizu-meizu20) is the designed fast path.
  (3) Full bake + two-legs check + SHA256SUMS, then BRINGUP.md Phase 0.

## Local build rounds 3-8 (2026-12-07 afternoon, sess 56a7…)

Seven supplemental queues after the first full one. Net result:
**19/26 packages in `mkosi.packages/` (54 apks, aarch64-clean, zero
x86_64 poison)**; the x86_64 support builds of keel-silica and
marathon-shell also landed (repo-only, never copied). Remaining 7,
root-caused with fixes committed, none verified by a green build yet:
**mesa marathon-shell pacific deckard marathon-shipwright-apps
device-meizu-meizu20-marathon postmarketos-ui-marathon**. Queue7 was
stopped 30 s into mesa attempt 1 at the owner's request; rerun with
`scripts/meizu20-pmb-queue.sh` (committed; also staged at
/tmp/pmb-queue15.sh until reboot — same as queue14 plus `--lax`:
buildroot and the native chroot with its 719-pkg mega-install payload
stay warm; caches are hot; mesa ordered first as the longest cold
compile).

Commits this round: `15ee02e52` (hash-comment in quoted list, mesa
rust) → `494a8ffb5` (lib64 pins, cargo target-dir normalize,
bash-completion-dev… wait, bash-completion-dev is round 5; this one:
lib64 + normalize + names) → `e0552d99f` (parser-safe APKBUILD
structure, version-pin relaxation) → `43bdfe75f` (x86_64 mega-install
resolvability: keel-silica arch=all, marathon-shell aarch64 x86_64) →
`19e47778b` (drop dead clang entries — see trap 3) → `f1903b5e8`
(CC=gcc exports, reef CARGO_TARGET_DIR, mesa spirv) → `5aa2b1189`
(mesa clang-dev, marathon-shell dead clang-dev removal).

The pmbootstrap-trap catalog (each cost hours; do not re-derive):
1. **Comments in quoted dep lists** — a `#` line inside
   `makedepends="…"` becomes a literal dependency (`dependency not
   found: #`). Bites abuild. bit us FOUR times, incl. twice by the
   agent.
2. **Indented comments directly above `makedepends="`** — pmbootstrap's
   APKBUILD parser then reads the list as EMPTY (abuild runs with only
   build-base; `cmake: not found`). Keep `makedepends=` column-0 and
   notes in the file header. Verify with `pmbootstrap apkbuild_parse`.
3. **clang/clang-dev in makedepends selects the clang toolchain
   branch** — `init_compiler`'s if/elif then never installs
   gcc-aarch64/g++-aarch64, and the gcc/cc crossdirect shims (ccache
   layer resolves the triplet-named compiler) die. Nothing in our tree
   actually invokes clang. `gcc`/`clang` in makedepends must be dead
   weight unless the package truly links clang libs — mesa 26's clc
   genuinely does (clang-cpp/clangBasic).
4. **Local pmbootstrap patch (UNCOMMITTED, in
   /home/ri/work/pmos_linux/pmos/pmbootstrap)** — pmb/build/init.py
   clang branch now also installs gcc-<arch>/g++-<arch> so clang-lib
   packages keep working gcc shims. Disclose upstream / decide whether
   to keep when pmbootstrap updates. git diff in that checkout shows it.
5. **Versioned deps on tree-local aports crash the build-order walker**
   (`keel-silica>=0.1.0-r21` reaches get_apkbuild unstripped →
   RuntimeError). All relaxed to bare names; version coupling is
   enforced by one tree snapshot → one mkosi.packages set.
6. **cargo/rust in makedepends → init_compiler installs ALL build deps
   into the NATIVE chroot too** (Rust build-script macros). Aarch64-only
   forks must exist as x86_64 apks or every cargo-using dependent's env
   prep dies (apk exit 2). Hence keel-silica arch=all,
   marathon-shell aarch64 x86_64, both pre-built for x86_64.
7. **sccache installs into the buildchroot only on FIRST init** — the
   native chroot is never fresh, so x86_64 (native) cargo builds get a
   dangling RUSTC wrapper. Run those with `--no-ccache`.
8. **Cross cmake/cc-rs pick `cc`, whose shim dies in ccache triplet
   resolution**; the gcc shim execs the real compiler directly and
   works. `export CC=gcc CXX=g++` in build() for cmake/cargo packages
   (marathon-shell, pacific, deckard, shipwright-reef, shoal-pilotd).
9. **Cargo walks up to the workspace root** — pin `CARGO_TARGET_DIR` in
   build() or the binaries land outside package()'s path
   (keel-mcp normalizes; pacific/deckard/reef pin explicitly).
10. **abuild -d (pmbootstrap) doesn't install depends= into the
    buildroot** — soname tracing of deliberately-deleted libs (our
    modemmanager libmm-glib) needs the provider in makedepends.
11. **Alpine's iio-sensor-proxy trigger fails intermittently** inside
    the x86_64 mega-install (`1 error` after 719 pkgs) — flaky, retries
    pass. 3 attempts per package.
12. **mesa 26.2.8 configure chain, in order**: rustc (unconditional!)
    → bindgen → libclc → LLVMSPIRVLib (spirv-llvm-translator-dev) →
    clangBasic/clang-cpp (clang-dev) → …? Each fixed one revealed the
    next; a full configure pass has NOT succeeded yet — expect one more
    round.

Speed vs nura (owner's question): compile throughput is comparable
(qt6-qtbase 34 min, wpewebkit 44 min crossdirect — same recipe), the
wall-clock blowup was failure retries × strict-zap buildroot rebuilds ×
cold ccache × the 4.5-min/719-pkg native mega-install tax paid before
every marathon-shell attempt. Next session levers: `--lax` (skip the
per-package buildroot zap; deps accumulate warm), caches are now hot
for everything already built, and only 7 packages remain.

Next session plan: rerun the 7-package queue (3 attempts each; watch
mesa for one more configure ring), verify mkosi.packages completeness
vs the manifest, then the untested mkosi bake on x86_64 (fallback:
arm64 CI image.yml workflow_dispatch device=meizu-meizu20), two-legs
check + SHA256SUMS, then BRINGUP.md Phase 0 (owner flashes personally).
