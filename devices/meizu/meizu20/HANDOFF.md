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

## Local build rounds 9-12 (2026-12-08 overnight, sess 1a01…)

Rounds 9-12 = queue16/17/18/19+20 relaunches. Net result:
**mesa GREEN — 21 apks in `mkosi.packages/` (75 total, zero x86_64
poison), including mesa-rusticl and mesa-vulkan-nouveau**, i.e. the
whole meson+rust cross chain finally compiles aarch64. Trap 12 is
closed: the full configure pass succeeded. marathon-shell reached the
VERY LAST packaging install (whole cargo workspace + all cmake phases
green, bindgen passed for real) and died only on the touchctl path
(trap 17, fix committed). The other 5 packages died in minutes on a
poisoned buildroot (see infra traps below), not on their own aports.
All fixes are committed; **what remains is ONE clean v4 rerun of 6
packages on the fresh buildroot** (worktree had to be re-staged, see
below).

Commits this round: `0a7bf557e` (queue script exec bit) → `b9ea18f5c`
(mesa cross-file rust — SUPERSEDED, does not work, see trap 13) →
`2f1029812` (mesa rustc PATH wrapper) → `463421516` (queue v2
classify) → `6c5b00447` (linker rewrite + queue v3) → `e5353bafc`
(cargo [env] libclang) → `0a1eb9341` (rustc.sh order in chroot, drop
LD_LIBRARY_PATH) → `36e9fb89f` (proc-macro subtree whitelist) →
`6ab88cdad` (exact-token anchoring + queue v4) → `3a42a6575`
(touchctl arch-tolerant path). Commit count ≠ progress here; several
were dead ends kept for the record — do NOT re-derive from the diffs
alone, read the trap list.

New traps (each cost hours; 13-17 are rust/crossdirect, then infra):

13. **crossdirect presents the aarch64 buildroot to abuild as a NATIVE
    aarch64 build** — no CBUILD, no machine file, meson runs with a
    purely native worldview while compilers are shimmed out. Machine
    files/cross files are structurally unavailable here (commit
    b9ea18f5c is the dead end).
14. **meson invokes rustc directly (never cargo)** — crossdirect's
    rustc.sh contract ("no --target ⇒ compile for the NATIVE arch")
    then silently builds the whole rust subtree as x86_64; it explodes
    far away, at the C++ link (`Relocations in generic ELF (EM: 62)`).
    Fix: PATH wrapper around rustc in build() (mesa): everything gets
    `--target` EXCEPT the proc-macro subtree, which must stay native
    because the x86_64 rustc that executes macros has to load them:
    `--crate-type proc-macro` AND (by exact `" --crate-name X "`
    token!) syn/quote/proc_macro2/unicode_ident/paste/compiler_proc/
    nak_ir_proc. Unanchored patterns false-positive on `--extern X=`
    refs elsewhere in the same command line (bit nil/staticlib).
    Replays of dispatch rules MUST use real captured command lines
    from log.txt, not invented shapes.
15. **crossdirect rustc.sh ORDER patch (chroot-local, session state)**:
    the target branch put its `-Clinker=rust-qemu-linker` BEFORE
    `"$@"`, so meson's later `-C linker=cc` won and cc died under qemu
    relocating /native libs (mesa "Unknown compiler", liblzma spam).
    Reordered to `--sysroot=/usr "$@" -Clinker=...` in chroot_native.
    Re-apply after any chroot_native recreation: `sudo -n bash
    scripts/meizu20-chroot-patches.sh` (also covers 16).
16. **bindgen build scripts dlopen libclang from the wrong arch**: the
    script binary is x86_64 (native branch), libclang resolves from
    the buildroot (aarch64) → `unsupported relocation type 1026`.
    Two-part fix: (a) marathon-shell/pacific build() write a
    `.cargo/config.toml` `[env] LIBCLANG_PATH=/native/usr/lib/llvm23/lib`
    — cargo [env] is the ONLY safe scope; NEVER LD_LIBRARY_PATH there
    (it also reaches aarch64 binaries under qemu → liblzma reloc
    spam). (b) libclang RUNPATH in chroot_native patched from absolute
    `/usr/lib/llvm23/lib` (resolves aarch64 libLLVM in buildroot view)
    to `$ORIGIN:/native/usr/lib:/usr/lib` — re-apply via the same
    script. Probes must replicate the REAL execution shape: a
    bindgen-CLI probe passed while the cargo-build-script shape failed
    (false positive cost a full round).
17. **crossdirect cargo shim appends `--target=$CHOST` to bare cargo
    calls** and its flatten-to-target/release tail runs AFTER an
    `exec` — dead code. Artifacts land in
    `crates/target/$CHOST/release/`; package() must fall back to that
    path (marathon-shell touchctl did exactly this and died 1 install
    before the apk).

Infra traps (cost the overnight):

- **systemd `StandardOutput=file:` does NOT truncate on unit restart —
  it reopens WITHOUT truncation**, so new output overwrites the head of
  the old log in place: stale tails remain, line order scrambles, and
  every line-number or count baseline built on that file goes blind
  (three silent watchers). Queue v4 writes its markers to an
  append-only `~/.cache/marathon-build/queue-markers.log`; watch that.
- **zsh watcher bug**: `$(grep -ac pat f || echo 0)` yields TWO lines
  when there are no matches (grep prints 0, exits 1, echo fires) —
  zsh `[` rejects `"0\n0"` as an integer and the loop spins forever,
  deaf. Use `$(grep -ac pat f 2>/dev/null || true)` and validate the
  expression in the foreground before arming.
- **Stopping a queue unit mid-apk-install leaves root-owned orphan
  apk processes holding the buildroot db lock** (`Unable to lock
  database: Resource temporarily unavailable`, exit 99). `sudo pkill`
  the orphans before relaunch. Worse, the killed transaction can leave
  the buildroot half-upgraded (Qt6 6.11 lib + 6.12 scanner →
  `QtPrivate_6_12_0 symbol not found` at the qml import scan) and apk
  will NOT self-heal — the deterministic fix is to delete
  `chroot_buildroot_aarch64` entirely (umount its binds first —
  `mount | grep chroot_buildroot | sort -r` — else rm hits
  `Device or resource busy`) and let the next run bootstrap fresh.
- The watcher never fires if you forget it watches for markers the
  script only prints on state changes; check `queue-markers.log`
  directly when in doubt.

State after this round: worktree re-staged (30 aports under
device/downstream/, verified byte-identical for marathon-shell/mesa/
pacific incl. today's fixes), buildroot deleted (next checksum
bootstraps it fresh, ~10-15 min), chroot_native INTACT with both
patches (rustc.sh order + libclang RUNPATH) — verify with
`scripts/meizu20-chroot-patches.sh` if unsure, it is idempotent.
mkosi.packages: 75 apks, aarch64-clean. Remaining: marathon-shell
(touchctl fix unvalidated), pacific, deckard, marathon-shipwright-apps,
device-meizu-meizu20-marathon, postmarketos-ui-marathon — all fast
failures last round (1-2 min each) purely from the poisoned chroot.

Next session plan: superseded — see "Local build round 21" below.

## Local build round 21 (2026-12-08 morning)

Rounds-9-12's plan was executed and the environment audits bit back.
Net: **worktree/chroot repaired, queue4 hardened, queue22 running
(marathon-shell since 07:06)**. The 04:07 six-package checksum wipe was
NOT poison recurrence — checksum raced the 04:09 worktree re-staging
(`pmaports.cfg` absent mid-copy). But auditing around it surfaced five
real problems, all fixed:

1. **"chroot_native INTACT" (rounds 9-12) was stale** — the chroot was
   a husk (no /usr; mtime 04:06, before the handoff was written).
   Rebuilt via an init unit: `pmbootstrap chroot --add
   "clang,crossdirect,clang23-libclang" -- true` then
   `meizu20-chroot-patches.sh` — both patches re-applied on the fresh
   chroot (traps 15/16 re-validated from zero).
2. **Fresh-chroot gaps**: libclang.so lives in a SEPARATE package now
   (`clang23-libclang`, not `clang23`); host patchelf doesn't exist
   (rpm) and `sudo` secure_path hides `~/.local/bin` — installed to
   `/usr/local/bin` (x86_64 copy from the container; survives reboot
   unlike the previous /tmp copy).
3. **pmbootstrap 3.11 pmaports rules**: aport dir name MUST equal
   pkgname (the tqftpserv-meizu20 fork sat in `tqftpserv/` — repo
   renamed `1f142b699`), and dirs must be globally unique — the 04:09
   re-staging restored stock `temp/libcamera` + `temp/tqftpserv`
   alongside the overlays; pmbootstrap reports only the FIRST duplicate
   per run, so fix-and-rerun until the parse is clean (both deleted;
   `git checkout -- temp/<pkg>` restores if ever needed).
4. **Fork-as-stock staging is load-bearing and was LOST**: marathon-
   shell / postmarketos-ui-marathon depend on GENERIC `modemmanager` /
   `iio-sensor-proxy`; pmbootstrap resolves deps by exact pkgname and
   the stock temp/ aports carry the same pkgver, so the unpatched stock
   aport builds and the meizu forks never do (device-meizu-meizu20-
   marathon depends on the four fork NAMES, so both must exist).
   `queue4` now re-stages idempotently EVERY run
   (`stage_fork_as_stock`): fork content into the stock dir, pkgname
   =stock, pkgrel above stock's (modemmanager 3 > 2,
   iio-sensor-proxy 9 > 8), provides/replaces lines dropped.
5. **Tree-sourced renames keep biting**: keel-mcp is a THIRD
   `$pkgname-$pkgver.tar.gz` rename of the Marathon-Shell main archive
   (pacific's is `pacific-0.1.0.tar.gz` — 0.1.0, not 1.0.0). queue4 now
   seeds from EVERY overlay APKBUILD referencing the archive.

Also fixed: device-meizu-meizu20-marathon's APKBUILD listed
`device-profile.conf` which NEVER existed in git (checksum died:
"sha512sum: can't open"). Added with BRINGUP.md values —
`GPU_STACK=mesa-freedreno`, `GLES_LEVEL=3.2`, MSAA 0 until measured.
`device-zinwa-q25-marathon` and `device-hackberrypi-cm5-marathon` have
the same missing-file bug (not in this queue; fix before building them).

New traps (18-22):

18. pmbootstrap 3.11: dir name == pkgname enforced; duplicate dir
    names error one-per-run.
19. `pmbootstrap chroot --add` takes ONE comma-separated string —
    `--add a b` runs `b` as the in-chroot command (exit 127 mystery).
20. libclang split out of `clang23` into `clang23-libclang`; a fresh
    native chroot needs it explicitly before the trap-16 RUNPATH patch.
21. Host /tmp evaporates on reboot (seed tarball, patchelf copy);
    durable homes: `$HOME/.cache/marathon-build/` + `/usr/local/bin`.
22. DNS-outage windows kill fetches wholesale ("bad address" en
    masse); TUN proxy remains user-managed — github/f-droid (deckard's
    pinned sources + microg/f-droid apks) stay unreachable without it,
    dl-cdn/NJU/deb.debian.org recover on their own.

Commits: `1f142b699` (tqftpserv dir rename) → `a1c199caa` (seed all
three names) → `100c5a37a` (fork-as-stock staging + universal seed +
meizu device profile).

queue21 verdict (07:06 context): marathon-shell/pacific/deckard/
device-marathon died on the DNS window or the staging/seed gaps above;
shipwright on x86_64 qt6-qtbase fetch (same window); postmarketos-ui on
keel-mcp fetch (same window, keel-mcp being tree-sourced — now seeded).
queue22 relaunched 07:06 with fixes; contract unchanged (one attempt
per package, rerun whole list on flakes). deckard is expected to stay
red until the TUN proxy is back (github/f-droid fetches). Next: on
QUEUE DONE → verify mkosi.packages vs manifest → mkosi bake on x86_64
(never run; fallback arm64 CI image.yml workflow_dispatch
device=meizu-meizu20) → two-legs check + SHA256SUMS → BRINGUP.md
Phase 0 (owner flashes personally).

## Local build round 22 → pivot to arm64 CI (2026-12-08 midday)

queue22 ran with the round-21 fixes and still went 0/6 (deckard as
expected without TUN; marathon-shell on a gdbm DNS flake; pacific +
shipwright on a real x86_64 qt6-qtbase packaging bug — fixed
`8283e95cc`: qt's user_facing_tool_links.txt carries ABSOLUTE names in
native builds, join → "$pkgdir/usr//usr/bin"; device-marathon's
checksum now passes). Then the storm's full damage surfaced and the
local route was abandoned mid-repair:

**Storm damage, complete inventory (supersedes round 21's list):**
- local repo `.pmbootstrap/packages/edge/aarch64/` wiped to 11 apks —
  the round 2-12 builds (kernel 77 MB, qt6 stack, mesa 21, wpewebkit…)
  are gone from it. `mkosi.packages/` (75 apks) was the only copy.
- kernel source seed gone from `cache_distfiles`; round 2's kernel apk
  gone from the repo → device-marathon's dep chain re-downloaded the
  pinned GitHub Release asset (correct content, wasteful).
- **the round-2 pmbootstrap signing key (pmos@local-6aaed2ab) is
  permanently lost** (lived in config_abuild, regenerated 6b172ec8 at
  the 06:10 buildroot bootstrap). apk-tools 3 (3.0.11) rejects every
  harvest apk: "UNTRUSTED signature".
- Repair attempts, all dead ends (don't re-derive): re-signing
  (abuild-sign appends a second .SIGN member; apk3 fails a package if
  ANY signature member is untrustworthy), stripping the stale member
  with python tarfile (PAX re-serialization breaks apk3's strict
  container: "file format is invalid or inconsistent"), strip+resign
  orders — same. `--allow-untrusted` is NOT plumbed through
  pmbootstrap's index_repo. **The 75 harvest apks are unrepairable;
  worse, my strip pass damaged the mkosi.packages copies in place with
  no pristine backup (74 files, my mistake — never mutate deliverables
  without a backup).**

**The pivot (owner's call: "本地应该是很难跑通，转云端构建"):**
- Upstream Marathon-Shell was 47 commits ahead: deckard r62→r65
  RELEASED on main (release-key images, deckard-images r2), **Qt
  6.12.1** (Alpine edge moved), qt6-qtdeclarative AOT fix, keyboard/
  switcher/compositor/notification fixes, pacific WebKit UA. Merged
  into meizu20-port: ONE conflict (deckard APKBUILD pkgrel/commit —
  took upstream r65), our fixes all survived (touchctl fallback,
  usr//usr strip fix, device-profile.conf, queue scripts).
  Merge commit `809fd21ed`, pushed to the fork.
- pmbootstrap upstream (3.13.0, 17 commits) = Nura rebranding + type
  cleanups, NO apk3 signature/index fixes — deliberately NOT synced.
  pmaports stock is 501 commits behind — deliberately NOT synced
  (version drift would force rebuilding everything the harvest used to
  cover; sync at the next milestone, deliberately).
- **image.yml workflow_dispatch device=meizu-meizu20 dispatched on the
  fork (run 47953166435)** — ubuntu-24.04-arm hosted runners, full
  package fan-out (store cache hit first). This is the designed route;
  the local x86_64 cross-build state stays poisoned and is NOT to be
  revived for image production. Future local cross-builds need a fresh
  bootstrap + rebuild, or harvested CI artifacts.
- gh on the host is authenticated as RiverKawa271828; the container
  shares `$HOME=/home/ri` only up to `/home/ri/ubuntu` (container
  $HOME differs!) — use `GH_CONFIG_DIR=/home/ri/.config/gh` for gh
  from the container.

Next: on CI green → download the image artifact → two-legs check +
SHA256SUMS → BRINGUP.md Phase 0 (owner flashes personally). If CI red:
read the failing job log (`gh run view 47953166435 --log-failed`),
fix on meizu20-port, re-dispatch — that loop is now the mainline.

### Round 22 addendum — CI first-run diagnosis (fix next session)

Run 47953166435: three meizu-only jobs (linux-meizu-meizu20,
meizu-forks, meizu-small) failed in ~120 ms at the composite action's
"Look up the store" step (`__self.store`); all upstream groups
including qt6-qtdeclarative/wpewebkit are building fine. Root cause
found, fix not yet applied:

`packages.py key` requires `key <group> <device>` (device defaults to
jolla-jp2601), but `.github/actions/build-package/action.yml`'s store
step calls `packages.py key "$GROUP"` with NO device — jolla groups
resolve, meizu groups sys.exit("no CI groups for ..."). The meizu
groups have never run on CI (empty store assets confirm first run).
Workflow-level `env: DEVICE` (image.yml line 29) should propagate into
composite steps — the fix is one line in the action:
`packages.py key "$GROUP" "${DEVICE:-jolla-jp2601}"`; verify DEVICE is
visible inside the composite step when applying (the matrix step sets
it per-step, suggesting the author didn't trust workflow env).

Also note: the run was left to finish — every SUCCESSFUL group uploads
its store asset, warming the cache so next session's re-dispatch is
cheap. Next session agenda: apply the one-liner → re-dispatch
image.yml device=meizu-meizu20 → loop on any further failures
(`gh api repos/.../actions/jobs/<id>/logs` works mid-run for completed
jobs) → green ⇒ artifact = image, then BRINGUP.md Phase 0.

### Round 22 final — run 47953166435 completed (conclusion: failure, as diagnosed)

16/19 package jobs GREEN including marathon-shell, pacific, shipwright-
reef, deckard, qt6-qtbase 6.12.1, qt6-qtdeclarative, keel-silica,
libcamera, modemmanager, wpewebkit-era stack — the ci-packages store
grew 7 → 18 assets, so next session's re-dispatch (after the one-line
action fix) only rebuilds the three meizu groups plus the image job.

## First flash (2026-12-09, round 23) — image meizu20-duranium-20261209-f043aec

Run 48203286174 (f043aecd7) was fully green (19 jobs, release gate all
PASS). The owner flashed `esp.img` → recovery_a + `root.ext4` →
userdata (boot_b/Mu untouched). The first boot stopped in the pmOS
initramfs **debug shell** — reachable on USB NCM as telnet
`172.16.42.1:23` (dropbear not running there; :22 refused; the serial
bridge on that port is slow, ~1 KB/s — keep probes small). Fixes from
that boot, committed this round:

1. **fstab / mkinitfs 3.x empty-fstab guard (root cause of the debug
   shell).** The mkosi rootfs ships `/etc/fstab` as template comments
   only; mkinitfs 3.12.9 mounts root, reads fstab, and on "no
   non-comment content" assumes an old-style separate-/boot install:
   30 s polling for a `pmOS_boot`-labeled partition (the black-screen
   window), then `fail_halt_boot()` → debug shell, forever. This
   layout has no boot partition, so it fired on every boot. Fix:
   `build-meizu20-image.sh` writes the root line into `ROOT_RAW` via
   debugfs before finalization — **rm + write** (debugfs write refuses
   to replace an existing file, tested e2fsprogs 1.47) — and gates on
   a cat-back grep of the content; the post-move `e2fsck -fn` covers
   fs integrity. The same line is needed by any mkosi + mkinitfs 3.x
   single-partition image on a Mu/ESP no-boot-partition chain.
   Live-verified on device by nura (fstab written from the initramfs
   shell, boot advanced to systemd); that device-side write regresses
   on reflash, hence the build-side fix.
2. **Sensor stack never started.** The image had the
   iio-sensor-proxy daemon but NOT its unit (fork's `-systemd` split)
   or sensor udev tags (`-udev` split) — violating the fork's own r15
   deploy rule "main+systemd+udev always together". The unit carries
   no `[Install]` section and upstream ships no D-Bus activation file
   either (verified against `data/meson.build` 3.9): static
   enablement IS the activation path. Without the unit,
   sensors-ready's `systemctl restart iio-sensor-proxy` no-ops, the
   accel barrier eats its 300 s timeout before every greetd start.
   Fix: overlay `depends` on the two subpackages and links the unit
   into `multi-user.target.wants` directly (pkgrel 4).

**Still open — problem 2 of the first boot:** with the initramfs past,
multi-user never completes (devshell After=multi-user never listens on
:23; screen stalls around hexagonrpcd; greetd/graphics never appear;
ping fine). nura's static audit of the image cleared firmware,
unit shapes, users, udev rules, journald console forwarding and
default.target; the wedge is runtime. Evidence route: the image
journal is persistent (`/var/log/journal`); boot with `pmos.debug-shell`
appended to the ESP boot.conf cmdline, then from the initramfs shell
`mount /dev/sda22 /sysroot && journalctl -D /sysroot/var/log/journal
-b -1 --no-pager | tail -100`. Prime suspect (nura's): the cam-rpmh-hang
family — early udev coldplug of the camera chain wedges RPMH/icc and
freezes UFS, leaving an unkillable D-state oneshot (grow-rootfs,
dsp-mount) in the multi-user transaction. **Image dispatch is held**
until that root cause lands: a new image today would still wedge. Note
the `scripts/` edit busts the marathon-shell group's cache key (that
group rebuilds, ~40 min, on the next dispatch).

Commits this round: fstab fix, sensor-stack fix, this handoff section.

### Problem 2 resolution (2026-12-09, journal evidence via nura)

The screen stall ("stuck at hexagonrpcd") was `meizu-sensorspd`
crash-looping every 3 s on the missing `/dev/fastrpc-adsp` — a symptom,
not a cause. The journal gave two independent root causes, both on the
Marathon side:

1. **systemd ordering cycle → multi-user.target never completed.**
   `marathon-shell-oom.service` (WantedBy=multi-user, After+Wants=
   greetd) × `meizu-touch.service` (After=multi-user.target, Before=
   greetd.service, the nura-designed barrier shape) = cycle:
   multi-user → oom → greetd → touch → multi-user. The journal showed
   "Unable to break cycle starting with multi-user.target/start" 12+
   times and `Reached target Multi-User System` **zero** times — every
   job in the loop (greetd, touch, oom) was dropped, so graphics never
   started and devshell (After=multi-user) never listened on :23.
   Fix: the oom sidecar is a 5 s poller and needs no ordering — both
   edges removed from `marathon-shell-oom.service` (the unit's own
   comment said "not strict"; the cycle is the reason why).

2. **of-modalias platform modules never modprobed → ADSP never up.**
   Journal: zero remoteproc/pas/fastrpc kernel lines (ath12k, PCI, did
   load — 8 min in, on the wedged timeline). The image is healthy
   statically: `modules.alias` has the sm8550-adsp-pas entries,
   `modules.dep`/`fastrpc.ko` (drivers/misc) present, ADSP firmware
   complete, modprobe.d blacklists are the r69 shape (i2c_qcom_geni +
   qcom_hv_haptics only, pas NOT blacklisted). nura manually
   `modprobe`d qcom_q6v5_pas in the debug shell: ADSP up in 0.5 s,
   `/dev/fastrpc-adsp` created — kernel/DT/firmware/modules all fine.
   nura's own boots load PAS through udev coldplug before any service
   (r69 note); ours does not, and the difference is runtime userspace.
   Ruled out statically: blacklists, alias/dep indexes, module
   presence. Remaining suspects for the live round: udev-trigger/kmod
   behaviour in the mkosi image (compare `udevadm monitor` + `lsmod`
   against nura's line). The oom fix above is what makes the system
   bootable for that comparison (devshell opens at multi-user).

3. **curl was missing** — `meizu-gnss-xtra.service`'s ExecStart shells
   out to `curl` and failed every 30 s. Fix: `curl` added to the
   overlay depends (pkgrel 5).

Also noted (non-fatal, same early-firmware-request family nura knows):
`msm_dpu: a740_sqe.fw failed -2`.

### On-device round 2 (2026-12-09 afternoon) — desktop reached, both
### remaining defects root-caused and fixed live + in repo

With the cycle fix live-patched into the flashed rootfs (the esp-debug
ESP + initramfs telnet flow: flash an ESP whose boot.conf main-entry
cmdline carries `pmos.debug-shell`, telnet 172.16.42.1:23 in the
initramfs, `mount /dev/sda22 /sysroot`, patch, `umount`, then
`pmos_continue_boot` — a ~30-line python telnet driver against the
mkinitfs debug shell does all of it; beware two telnetd quirks: a
closed socket kills the shell and any un-executed pasted input, and
session slots accumulate until reboot),
the phone reached **multi-user → devshell → greetd → desktop** in one
session. The journal + live probes closed the ADSP question and found
one more boot blocker:

- **ADSP autoload root cause (defect ② closed):** mkinitfs 3.12.9
  ships `/usr/lib/modprobe.d/no-firmware.conf` into the ROOTFS, and its
  list now includes `blacklist qcom_q6v5_pas`. udev coldplug loads by
  alias and silently skips blacklisted modules, so ADSP/mpss/cdsp never
  started; PCI (ath12k) loads fine — exactly the observed asymmetry.
  Manual `modprobe qcom_q6v5_pas` (by name — blacklist does not apply)
  brought ADSP+modem+cdsp up in seconds with `/dev/fastrpc-adsp`
  appearing and sensorspd leaving its crash loop. Fix
  (`meizu20-remoteproc.conf`, modules-load.d): name-based load at
  sysinit, earlier than every device service — nura's r69 posture.
  nura's own bakes predate this mkinitfs list, hence the divergence.
- **greetd crash loop → "greeter exited without creating a session":**
  the shell died pre-first-frame with `Could not open display` — the
  string lives in `libqeglfs-x11-integration.so`: without a pinned
  integration, Qt's eglfs auto-detection picked the X11 one under
  greetd's environment (manual runs picked KMS and rendered fine —
  QML/QML splash confirmed the whole GPU/KMS chain healthy as root AND
  as user). Fix: `QT_QPA_EGLFS_INTEGRATION=eglfs_kms` in
  `meizu20-shell-session` — every other device session script in the
  repo already pins it; ours was the only one missing it.
- **Result:** desktop on screen (owner-confirmed). The suspected kernel
  panic/"reboot loop" during the session was actually the USB gadget
  switching away from NCM when the session started (marathon-usb-mode's
  MTP handover) — the devshell/NCM debug channel is unavailable while a
  session is up. No `Oops/panic` lines in the journal.
- **Live fixes now on the device rootfs** (regress on reflash; all
  landed in-repo as well): fstab (nura's earlier), oom ordering sed,
  meizu20-remoteproc.conf, session integration pin, xtra timer mask.
  The ESP is still the debug variant: **cold boots stop in the
  initramfs shell** until the original esp.img is flashed back or the
  next image replaces it; pmos_continue_boot releases such a boot.
  The initramfs busybox telnetd also accumulates sessions — a flaky
  :23 after many probes clears on reboot.

Next image dispatch (cd10d71ca or later) carries every fix; expected
first-boot residual is only the accel barrier's 300 s wait (proxy unit
rides with the image) and the DSI early-firmware-request noise.

### Session outcome + deferred items (owner direction, 2026-12-09 evening)

**Owner direction: development is Marathon-side from here; nura's side
is not being pushed further — pull reference material from nura's trees
instead (pmaports `meizu20` branch, linux-mobile-ports `meizu20-t4b`,
nura-meizu-m2381). The desktop boot path is the priority; peripheral
porting polish comes later.** Dispatched run 48306465516 (b4f36f04e)
carries every boot fix; on completion, flash its esp.img + root.ext4 and
the cold boot should reach the desktop cleanly (no debug shell — the
image's ESP carries no pmos.debug-shell, no live-patch dependency).

Live-proven on the flashed rootfs before the dispatch: accel + proximity
registers came up after tagging fastrpc devices `ssc-accel ssc-proximity`
(90-meizu20-fastrpc-sensor-types.rules, from nura main's
postmarketos-base-ui, absent from the duranium base-ui snapshot).

**Next session agenda (owner-set): #1 WiFi adaptation. DONE 2026-12-10**
— root cause confirmed live and fixed in-tree; see the WiFi entry below.
Still to verify once the image with the fix is flashed: scan/connect from
the shell UI and s2idle sleep survival (nura r55-r57: sleep survives
association only with `meizu-wowlan.service` enabled — carried and
enabled in the overlay preset already; the unit's device dependency was
renamed wlan0→wlp1s0 for Marathon's predictable naming). Then torch
mirror, then the rest of the deferred list.

Deferred (verified root causes, fixes NOT yet built — reference this
when picked up):
- **WiFi (FIXED 2026-12-10, live-verified)**: the image shipped
  NetworkManager without any supplicant — NM logged "Failed to D-Bus
  activate wpa_supplicant service" every 10 s and the radio stayed
  unusable in the UI (upstream marathon-image gap, jolla carries it
  too). Fix landed: marathon-base-config depends now carries
  `wpa_supplicant wpa_supplicant-systemd` (+ explicit
  `networkmanager-wifi wireless-regdb` so the NM Wi-Fi device plugin
  can't silently drop out of an install_if reflow). Live verification
  on the flashed b4f36f0 rootfs (sideloaded Alpine edge apks, manual
  tar extraction — the duranium image ships NO apk runtime):
  D-Bus activation spawned `/sbin/wpa_supplicant -u`, NM took wlp1s0
  managed (`supplicant interface state: internal-starting ->
  disconnected`, P2P device created), `iw scan` = 30 BSS, wowlan
  magic-packet armed. Residual UI-side verification: connect + DHCP +
  sleep survival.
- **Boot slowness root-caused AND fixed (2026-12-10)**: 10min43s boot
  (graphical @7min35s) = mkinitfs 3.12.9's no-firmware.conf lands in
  the ROOTFS /usr/lib/modprobe.d and deny-lists `qcom_q6v5_pas`. Both
  loaders honor it: udev coldplug skips blacklisted alias-loads
  silently AND systemd-modules-load (257+) refuses modules-load.d
  entries that are kmod-deny-listed ("Module 'qcom_q6v5_pas' is
  deny-listed (by kmod)" in the journal — the cd10d71ca modules-load.d
  fix was ineffective as shipped). Result: zero remoteprocs → ADSP
  dead → sensorspd crash-loop, meizu-sndcard-bind burned its full
  180×2s budget gating graphical.target, meizu-gnss-qrtr-wait timed out
  gating multi-user, modem never booted (manual `echo start` brought it
  up). Fix: the overlay post-install now writes an EMPTY
  /etc/modprobe.d/no-firmware.conf shadow — kmod merges modprobe.d dirs
  in /etc > /usr/lib order and deduplicates by basename (verified live
  with `modprobe -c`), so the package-owned file is nullified without
  deletion and survives mkinitfs reinstalls; nura posture restored (PAS
  probes at coldplug before every service). meizu20-remoteproc.conf
  stays as the deterministic early load (now actually effective).
  Live-verified with the shadow applied: modprobe brings
  adsp+cdsp to running, fastrpc nodes appear, sensorspd recovers,
  card MEIZU20 binds, modem boots. Full-boot timing post-fix still to
  be captured on the next clean boot.
- **ABL slot-state vigilance (opened 2026-12-10)**: after a
  `systemctl reboot` the device dropped into an unresponsive/black
  state; host `lsusb` showed `18d1:d001` (fastboot) — the classic ABL
  trial-counter-exhausted fallback, but the owner force-cycled before
  that was confirmed and could not verify the mode. qbootctl-meizu.service
  (`qbootctl -m`, marks successful in the boot_x GPT attrs) IS carried
  and enabled in the overlay, so if this recurs, first check on device:
  `systemctl status qbootctl-meizu`, run `qbootctl -m` by hand (exit
  code), and compare `qbootctl` slot-attr dumps — the marking may be
  failing silently on the Marathon rootfs. Recovery from fastboot: host
  `fastboot reboot`.
- **Torch**: the shell's `find_led` (crates/marathon-shell-native/src/
  flashlight.rs) matches names containing "flash" and picks the first
  sorted match — `white:flash`, which on this device is the pm8550
  PHYSICALLY DEAD channel (the lamps are fed by the SY7808 boost, see
  nura's meizu-torch-mirror.sh notes). Real LEDs = `white:flash_1/_2`,
  brightness 17 = 300 mA stock clamp; live-tested writing them directly:
  torch lights. Fix = port nura's torch-mirror poll service (sans the
  ringlight-boot interlock, which is nura-boot-animation-specific) into
  the overlay.
- **NCM/debug channel during a live session**: marathon-usb-mode hands
  the gadget to MTP once the session starts — the devshell/NCM channel
  exists only pre-session (or in the initramfs). WiFi (once supplicant
  lands) restores an in-session path; sshd is enabled from Marathon's
  developer settings (owner set password, login = `user@172.16.42.1`).

### Recovery takeover (2026-12-11)

Device inspection over USB Telnet confirmed the b4f36f0 root UUID,
mkinitfs 3.12.9 and an intentional `pmos.debug-shell` stop from the
debug ESP. The root fstab is already populated, and the live root still
has the sideloaded supplicant. The live `/etc/modprobe.d/no-firmware.conf`
is empty, so it is still running the broad unblacklist experiment.
Recovery test: keep the debug ESP and the existing root, back up the
empty file, and derive a shadow from the installed vendor file by
removing only the PAS blacklist entry. Continue into systemd and
measure target times, remoteproc states, shell startup, and Wi-Fi.

- The PAS-only trial was applied on the phone and read back. Continuing
  from the debug shell did not produce a visible desktop or a reachable
  runtime shell before the owner forced a restart. The persistent journal
  had no new boot entry, and pstore was empty. This does not identify the
  point at which initramfs or userspace stopped.
- For the desktop baseline, the PAS-only shadow was moved to
  `/etc/modprobe.d/no-firmware.conf.pas-only`; the empty trial backup
  remains beside it. The stock `/usr/lib/modprobe.d/no-firmware.conf` is
  effective again, including the PAS blacklist. The supplicant sideload
  was kept so this changes only module policy.
- Fedora enumerates `18d1:d001` as Meizu's postmarketOS CDC-NCM gadget,
  despite the USB ID database describing it as Fastboot. Host
  `fastboot devices` was empty. After releasing the debug shell, the
  host saw NCM transmit watchdog timeouts. A host-side USB reset then
  failed with enumeration error -71. Check `ip route get 172.16.42.1`
  before trusting probe results: when the gadget is gone, FlClash can
  accept TCP connects that never reached the phone.

A fresh debug-shell session narrowed the common failure to the real
rootfs. `e2fsck -n` on userdata returned 0. The stock b4f36f0 image
has `/sbin -> usr/bin` and `/usr/sbin -> bin`, but the phone's `/sbin`
was a directory with exactly four supplicant executables, matching
the December 10 manual APK sideload. `/usr/sbin/init` still reached
systemd 263~rc2, while `/sbin/init` was absent. The shipped mkinitfs
3.12.9 `init_2nd.sh` passes `/sbin/init` to `switch_root` regardless of
the kernel's `init=` argument. That explains why neither blacklist
variant produced a new persistent journal entry.

The phone's merged /usr path has been restored. The four binaries
were copied and byte-compared under `/usr/bin`, the old directory was
saved as `/sbin.before-usrmerge-repair`, and `/sbin -> usr/bin` was
recreated. A chroot invocation of `/sbin/init --version` returned
systemd 263~rc2. The next `pmos_continue_boot` brought up the NCM
IPv4 link and an SSH server, confirming that the device entered
userspace. The release gate now checks both init paths. For live
sideloads, extract to a staging directory, then copy individual
files from the staged `sbin/` to the target's `usr/bin/` while
preserving the top-level symlink. The image recipe already stages
the supplicant as a package dependency.

Once userspace was reachable, the ESP's `nura/boot.conf` was backed up
to `boot.conf.before-desktop-trial`. Its SHA-256 matched the local
debug ESP before editing. The normal b4f36f0 entry is now the default,
the original rescue entry remains, and the Mu boot menu also offers
`Marathon USB debug shell` (hold Volume Up on startup). The updated
file was verified after unmount and remount. Linux exposes
`recovery_a` as 4096-byte logical sectors but the FAT geometry uses
512-byte sectors; a temporary `losetup --sector-size 512` mapping made
it mountable without changing either format or partition.

The repaired debug-ESP boot reached multi-user and opened the Marathon
greetd session. The journal recorded DRM master, DSI enabled with
brightness 1184, and a successful PIN unlock. Boot ID
`89e31588-c8dd-47a8-a77e-3143547b10dd` reached switch_root at kernel
uptime 98.4s (including the manual debug-shell wait), multi-user at
191.0s and greetd at 383.1s. The accel barrier ran from 101.1s to
383.1s and released the session at timeout. The full-stock blacklist
deliberately remains the active baseline during normal-entry
verification. `qbootctl-meizu` exited 0 and the journal confirms it
marked slot B successful.

Normal-entry reboot passed on the same userdata (boot ID
`d536074d-002a-42f0-ab44-d9e2eea3935f`). `/proc/cmdline` selected
`marathon.entry=0` without `pmos.debug-shell`, multi-user was active
at kernel uptime 94.9s, the shell acquired DRM at 287.1s, and the
owner's PIN unlock was recorded at 294.2s. The device was left in
the Marathon session. The sensor wait accounts for about 282s of
this boot, and the sound-card bind was still running when the
desktop appeared. The next isolated adaptation test is PAS-only
with the repaired merged /usr in place, comparing accel and audio
readiness against this known-good desktop baseline. The current
supplicant is retained. On the normal boot, wlp1s0 reported an
association and both IPv4 and IPv6 addresses, with NetworkManager
and wpa_supplicant active. Suspend survival remains unverified.
Nura and the kernel source trees were used read-only.

### PAS-only boot comparison (2026-12-11)

Test the same boot entry, kernel, rootfs and user session. Enable only
the existing PAS-only rootfs shadow and keep all other firmware
blacklists effective. Measure ADSP start, actual SSC accelerometer
readiness, ALSA MEIZU20 card registration, greetd/DRM and graphical
target against the full-blacklist boot. The USB debug entry remains
available to remove the shadow if this boot regresses.

PAS-only reboot `a9912ff2-84fb-49fa-adb8-c93678a3c818` passed through
the normal ESP entry. ADSP was up at 3.43s, the IIO proxy re-announced
at 29.15s following an SSC accelerometer sample, and the accel barrier
passed at 30.83s. Greetd acquired DRM at 95.88s and the MEIZU20 card
attached at 97.09s on bind round 1. With the full blacklist, ADSP and
the sound card were absent and the sensor barrier timed out before
DRM acquisition at 287.12s. Nura r69 is the comparable early-PAS
posture, but Nura's published ~27s graphical time is from its own
image and services.

The PAS-only trace exposed a second wait. The flashed b4f36f0
`meizu-wowlan.service` still wanted Nura's `wlan0.device` and waited
until 93.06s for that nonexistent interface. The actual Marathon
interface was `wlp1s0`. For the second test, install the repo's
WoWLAN unit with the correct device name and keep the PAS policy,
kernel, initramfs, and other units fixed. The original WoWLAN unit
is retained on the phone as `meizu-wowlan.service.before-ifname`.

Final normal-entry reboot `aa1c3761-f2f7-42a3-b7b5-5f74c1205148`
passed. The running command line had no `pmos.debug-shell`. Times
below are kernel monotonic times from the same phone and image.

| Event | Full blacklist | PAS only | PAS + correct WoWLAN netdev |
| --- | ---: | ---: | ---: |
| ADSP up | absent | 3.43s | 3.72s |
| SSC accel barrier passed | timed out at 286.26s | 30.83s | 30.91s |
| MEIZU20 ALSA card attached | absent while desktop started | 97.09s | 28.94s |
| multi-user.target active | 94.94s | 93.92s | 25.71s |
| Marathon acquired DRM | 287.12s | 95.88s | 32.22s |
| graphical.target active | later than first frame | later than first frame | 61.01s |

The final test reported `HasAccelerometer=true`, a `MEIZU20` ALSA
card, active greetd with a Marathon process and enabled DSI/backlight.
The `wlp1s0` WoWLAN unit enabled the magic-packet trigger, and Wi-Fi
associated with both IPv4 and IPv6. The roughly 30s between desktop
and graphical.target was spent in `meizu-power-config.service`'s
uclamp setup, after greetd had started. Nura's pmaports and kernel
were read-only references. The Marathon overlay revision was bumped
to r8 to distinguish the PAS-only source from the earlier r7 broad
shadow. Both fixes were validated on the existing image with live
files, not a newly built APK.

## 与 Nura 的对齐盘点（2026-12-11）

Marathon 在机为 b4f36f0 镜像加真机修复，使用 7.3.0 内核和现有
Mu/ESP。Nura 参照其 2026-12-10 的 r184 / device r113 记录。
以下状态按功能实测填写，内核修订和发行包仍各自独立。

| 子系统 | Marathon 已有证据 | 距 Nura 验收还差什么 |
| --- | --- | --- |
| 启动链、存储、调试 | 复用 Mu、ESP、UUID 根分区、USB NCM，正常入口已重复进桌面。slot B 标记成功，Mu 菜单保留 USB 调试入口。 | 用新烤制镜像复现，验证出厂状态和恢复路径。 |
| 显示、触控、GPU | DSI-1、背光和 DRM 正常，Marathon 图形会话与 PIN 解锁实测，Goodix 定向绑定成功，renderD128 可用。 | 多档刷新、自动亮度、熄屏唤醒、长跑帧时间和 UBWC 实测。 |
| PAS、ADSP、SSC | PAS 从 sysinit 启动，ADSP/CDSP/MPSS 起来，FastRPC 和 SSC 加速度计实测，加速度计通过后再启动图形会话。 | 旋转、光感和距离传感的 UI 联动，陀螺仪和罗盘逐项验收。 |
| 声卡 | 沿用 Nura 的绑定和 UCM，MEIZU20 ALSA 卡重启后在首轮绑定出现。 | 通过 Marathon 的 PipeWire 分别验扬声器、听筒及两路麦克风。 |
| Wi-Fi、WoWLAN | ath12k 关联并有 IPv4/IPv6，WoWLAN magic-packet 已配置，正确使用 wlp1s0。 | s2idle 前后保关联和地址、RTC/按键唤醒与背光恢复。 |
| 蜂窝和 GNSS | modem remoteproc 已运行，QRTR LOC 等待通过，已带入 MM AFW 补丁和 mcfg。 | 5G 注册、强制走蜂窝的数据、SMS、双卡切换、GNSS 首定位。 |
| 功耗 | 带入 memsleep、watchdog 和运行时功耗配置，开机时序已取证。 | Nura r184 的早期功耗参数和静默功耗测量须逐项对照。 |
| 手电筒 | 已确认真实的 SY7808 两路 LED 可点亮，Marathon 快捷开关仍挑到空通道。 | 接入正确双路，验快捷开关、亮度上限和熄灭。 |
| 其余外设 | 蓝牙控制器、震动驱动已有枚举或加载证据，相机、USB OTG 等沿用底座素材。 | 蓝牙音频/HID、震动反馈、四摄取流和 USB OTG 等尚需在 Marathon 测。 |

### 固化回执

Marathon 设备包 `1.0.0-r8` 已在 Fedora 宿主的 arm64 Alpine
容器构建成功。验包确认架构、post-install、PAS 模块列表、
WoWLAN 服务以及 manifest 生成的 profile 均匹配源码。
本地构建产物是 `temp/verified-r8/device-meizu-meizu20-marathon-1.0.0-r8.apk`，
SHA-256 为
`9518be1e6bac836afa3950d4a7ce0a8cd583a0043a193773a56e0610ec261ac0`。
现机仍是已验证的 b4f36f0 加真机修复。完整镜像等主要适配项
完成后再集中走云端构建。

### 下会话入口

先用现有的 **约 32 秒进桌面** 基线推进适配。下一会话先验 Wi-Fi
s2idle 恢复，记录唤醒后的关联、地址、触控和背光。再单独接入
SY7808 快捷开关，以及验证 PipeWire 的实际出声和录音。逐项在
现机验证，把证据和回退方式留在 Marathon；Nura 和主线源码
供只读对照。

主要适配项完成后，攒一轮 Marathon 提交，走
`.github/workflows/image.yml` 的 `meizu-meizu20` 云端构建。发布门
核对设备包版本、`/sbin/init`、PAS 黑名单、`wlp1s0` WoWLAN，
以及配套 ESP 和 rootfs 的哈希。设备 profile 由 manifest 生成。
落实 userdata 的保留或回退方式后，再验证干净镜像的两次正常
启动及一次 Wi-Fi s2idle 恢复，并对比现机启动时序。

当前一轮的发布门用四组 ext4 样例覆盖正确配置、空黑名单、旧
wlan0 和缺 `/sbin/init`。

### 2026-12-14 上游同步和设置向导

用户已刷回 Marathon，报告开机 32 秒。镜像 `26121102` 的真机日志有五次
`screen off by lock-screen idle timer (10000ms)`。向导盖住锁屏时，后台仍有
空闲计时器在跑。Shell r603 在首次设置完成前暂停普通空闲和锁屏熄屏，充电唤醒
也不另开自动息屏计时器。按电源键仍可手动熄屏和唤醒。离屏计时器回归覆盖向导
期间保持亮屏、结束后恢复锁屏与普通空闲息屏、超时设为「从不」时保持亮屏。
真机复验在下一镜像用全新用户设置走完整向导，中途按电源键熄屏再唤醒，确认超时
行为只在结束后恢复。取证记录见本地
`temp/acceptance-f43ebfc/20261214-oobe-idle.log`。

本地 `meizu20-port` 合并提交 `001e19654` 纳入 Shell 上游
`fa97d029b..6183adf64` 的 16 个提交。Shell r603 构建加入 ZXing-cpp。
基础包 r80 合并上游 r79 的 APN 和实时线程调频修改，并保留魅族 Wi-Fi 依赖。
Deckard r68 → r70，独立检出和构建钉子均为 `030a7999`。Android 基础镜像仍
使用上游的 `23.2.20261208-r0`。设备包 r11 同步 Nura r116 的 CSPL 校准值
比较格式修复，继续走原保护路径。

- Android 界面大小通过密度适配，避免比例调整后的裁切。缓存进程上限恢复到
  AOSP 的 32，减少推送触发应用反复冷启动及换页。具备 NCI 的设备上，Android NFC
  跟随 Marathon 屏幕与锁定状态。
- Shell 修正应用收到的键盘遮挡高度。空闲时释放应用服务的 CPU 频率下限，实时
  线程也不再默认把 CPU 簇拉至最高频。蜂窝数据在重新注册后恢复重试。
- 相机可扫 Wi-Fi 二维码并打开加入对话框。设置新增电压、电流、功率和温度，
  快捷键可启动 Android 应用。Pilot 直接用系统时钟回答日期和时间，只在用户
  开始输入后预热模型。

Deckard Bridge 和 Container 共 124 项测试通过，含私有 D-Bus 集成测试。
蜂窝重试、电源回归、10 台设备清单和三个构建目标的两阶段矩阵检查通过。
候选提交 `d942ab0c0` 已推送，[云端构建 49134163295](https://github.com/RiverKawa271828/Marathon-Shell/actions/runs/49134163295) 已取消。

**下轮入口。** 设备仍运行 `26121102`，用户报告的开机基线为 32 秒。
按[移植流程](BRINGUP.md#current-workflow)，先从 Nura 设备包 r115/r116 移植
Mic1/Mic2 双单声道和已验证的听筒保护链工作点，核对 WoWLAN 的设备依赖。
CSPL 校准哨兵修复已在设备包 r11。此前对照确认了 UCM 差异，移植改动
留待下轮提交。设备改动和 Marathon 新版用同一次候选构建。

用户刷机，验收首次设置自动息屏、手动熄屏与唤醒、32 秒开机基线、Android
缩放/触控/键盘，以及应用层两路录音和听筒。记录镜像版本、结果和剩余问题，
已通过的项目从活跃待办撤下。Nura 全新镜像的 RTC/电源键唤醒与整机审计
在 Nura 装机窗口完成。
