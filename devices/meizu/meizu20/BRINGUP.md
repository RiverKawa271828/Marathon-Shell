# Meizu 20 (m2381) bring-up

The independent fork boots Marathon on the Meizu 20. Image `26121302`
passed an owner smoke test with Shell r603, Deckard r70, and Meizu overlay
r12. The measured boot reference is approximately 32 seconds on image
`26121102`. Use the [handoff](HANDOFF.md) to record the exact image, kernel,
Mu firmware and results for each new test.

## Port layout

- [Device manifest](device.toml) and [SM8550 defaults](../../../socs/sm8550.toml)
  generate the device profile. Board-specific programs and defaults live in
  [the Meizu overlay](../../../packaging/packages/device-meizu-meizu20-marathon/).
- The shared Marathon base, phone and Android layers supply the OS and
  Deckard. The [porting guide](../../../docs/PORTING.md) defines the layer
  contracts.
- The [install guide](../../../docs/install/MEIZU20.md) documents the
  matching Mu firmware, ESP, root and DTB, as well as local and CI firmware
  inputs and the recovery path.

## Acceptance checklist

Validate these on a complete candidate from the fork. A single-package test
is useful evidence for that component. Record it with the image on which it
ran.

| Area | Existing evidence | Next image check |
| --- | --- | --- |
| Boot and UI | Image `26121302` reached the Shell and passed owner smoke testing. | Cold boot, fresh setup, power-key display off and wake, touchscreen and lock screen. |
| Android | Deckard reached the Android desktop on earlier images. | Launch an app and verify window sizing, tap, drag, keyboard and networking. |
| Cellular | China Mobile data used `cmnet`; SMS send and receive passed on the development phone. | Verify automatic APN and SMS after a fresh reboot. |
| Camera | Four sensors delivered RAW frames. The main camera preview and 1080p recording and front-camera photo capture were exercised on a development image. | Verify GN5 lens position with the paired Mu and kernel, continuous and tap-to-focus, and photo capture on the main, ultrawide and front cameras. Check that preview returns after a failed capture. |
| LEDs | The SY7808 pair was checked via sysfs. The locally installed toolbox r52 launched, shook to play and played the selected effect on reboot. | Verify the Shell flashlight toggle, camera torch off when switching or exiting, and r53 fresh and hot installation. |
| Power | Power-key display wake was exercised. | Confirm actual s2idle, power-key and RTC wake, input/display recovery and Wi-Fi reassociation. |
| Other hardware | The kernel exposed audio, Bluetooth, sensors and GNSS paths. | Verify speaker, earpiece and microphones, Bluetooth, GNSS fix, compass and haptics. |
| NFC and fingerprint | Outside the accepted feature set. | Keep these out of release claims until there is an end-to-end acceptance record. |
