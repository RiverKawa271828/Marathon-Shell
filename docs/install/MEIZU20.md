# Install the Marathon fork on Meizu 20 (m2381)

This is a bring-up image for the independent fork. Image `26121302`
passed an owner smoke test. See the [device checklist](../../devices/meizu/meizu20/BRINGUP.md)
for the current acceptance status.

## Prepare the build

You need a Linux host with Podman, Git, Python 3, mtools, e2fsprogs, zstd and
util-linux, with at least 12 GiB free for the image build. Flashing also
requires fastboot and `img2simg`.

The package recipe pins `firmware-meizu-meizu20.tar.gz` with SHA-512. Put an
authorized copy in `packaging/packages/firmware-meizu-meizu20/`. The archive
is provided separately from the Git checkout. The fork's CI obtains the
same file from its `ci-packages` draft Release, which requires access to
that repository. A new fork administrator must provision that asset before
its device job can build.

```sh
(cd packaging/packages/firmware-meizu-meizu20 &&
  awk '$2 == "firmware-meizu-meizu20.tar.gz"' APKBUILD | sha512sum -c)
python3 tools/devices/devices.py check
python3 scripts/ci/check-power-regressions.py
./scripts/build-meizu20-image.sh
```

The GitHub Actions equivalent is the `Image` workflow with device
`meizu-meizu20`. Local output goes to
`${MARATHON_BUILD_DIR:-$HOME/.cache/marathon-build}/meizu20/` unless
`MEIZU20_IMAGE_OUT` is set. A build yields files with the same prefix:

| File | Purpose |
| --- | --- |
| `.esp.img` | FAT32 boot partition with the EFI kernel, initramfs and boot entries |
| `.root.ext4.zst` | Compressed root filesystem for download |
| `.root.ext4` | Uncompressed root filesystem for flashing |
| `.dtb` | Device tree for comparison with Mu's embedded FdtBlob |
| `.SHA256SUMS` | Checksums for the four files |

Decompress the downloaded root with `zstd -d`. Run
`sha256sum -c <prefix>.SHA256SUMS` in the directory holding all four files.
The image build compares the ESP kernel APK identity with the root's
installed kernel and checks the DTB against the [Mu FdtBlob pin](../../devices/meizu/meizu20/mu-fdtblob.sha256).
For kernel r185, the matching Mu image is `Mu-m2381-gn5-r185.img`. Check
the installed Mu firmware against the build record before flashing. Obtain
a matching Mu image through the device firmware project if necessary.

## Flash the matching pair

This replaces the current root filesystem and its data in `userdata`. Save
the data you need and keep a known-good ESP and root image for recovery.
Use an unlocked Meizu 20 and verify that fastboot identifies the expected
phone before proceeding.

```sh
./scripts/flash/flash-meizu20.sh --esp <prefix>.esp.img --root <prefix>.root.ext4 --dry-run
./scripts/flash/flash-meizu20.sh --esp <prefix>.esp.img --root <prefix>.root.ext4
```

The script writes the ESP to `recovery_a` and the root to `userdata`
(`sda22`). `boot_b` holds Mu firmware and is managed separately from
this image. Keep the two files from the same build. Use `--root-only` for
an update whose ESP kernel and initramfs are already matched.

## First boot and recovery

Mu reads `\\nura\\boot.conf` from the ESP and starts the EFI kernel and
initramfs. On first boot, the root grows into `userdata` and `qbootctl`
marks the slot successful. Hold Volume-Up during reset to reach the Mu
menu and its rescue entry.

For remote diagnostics, use the `Image` workflow's `dev_ssh_key` input
with an SSH public key and use the resulting developer image. For an
ordinary image, use the serial console where available and record results
in the [handoff](../../devices/meizu/meizu20/HANDOFF.md).

To return to Nura, flash its matching ESP and root using the
[Nura installation and recovery guide](https://github.com/RiverKawa271828/nura-meizu-m2381/blob/master/docs/FLASHING.md).
