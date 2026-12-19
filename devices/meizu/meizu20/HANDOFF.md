# Meizu 20 test record

The organized fork starts at Marathon Shell `899c49ff6`. The
`codex/marathon-common-fixes` branch holds shared fixes. The
`codex/meizu20-fork` branch adds the Meizu device and image. The original
`meizu20-port` branch holds the detailed bring-up history.

## Last verified on hardware

| Build or component | Observation |
| --- | --- |
| Image `26121102` | Booted to Marathon in approximately 32 seconds on the owner's phone. |
| Image `26121302` | The owner reported a successful smoke test. It included Shell r603, Deckard r70 and overlay r12. |
| Camera hotfix on `26121303` | RAW frames from all four sensors. Main preview and 1080p recording, and a front-camera still, were exercised. |
| Local toolkit `0.2.0-r52` | Verified ARM64 APK installed and launched from its desktop entry. After starting the shake service, the owner verified shake-to-play. The owner also confirmed the dice effect after a normal reboot, and the service journal recorded a clean exit. |
| Toolkit icon | The temporary installed asset was measured against native launcher icons. It has an 86 × 86 canvas and the same occupied bounds as Settings, Camera and Clock. |

## Next candidate

The reorganized source has Shell r605, Meizu overlay r16, libcamera r16,
toolbox r53 and kernel r185. The board profile selects both working torch
LEDs and sets their limit to 17. The install guide documents the signed
developer-image path for remote diagnostics.

Kernel r185's DTB must agree with the FdtBlob in
`Mu-m2381-gn5-r185.img`. The SHA-256 in
[`mu-fdtblob.sha256`](mu-fdtblob.sha256) is the build-time pin. The image
wrapper also compares the kernel APK's version and package identity against
the root's installed APK database.

[Run 50547632852](https://github.com/RiverKawa271828/Marathon-Shell/actions/runs/50547632852)
was dispatched for the original branch at `bcd979243`. A new build from the
organized branch is required for its package revisions and release gate.
Use the [acceptance checklist](BRINGUP.md#acceptance-checklist) for the next
hardware run.
