//! `Flashlight`: torch LEDs under `/sys/class/leds`, written on the I/O
//! thread: a flash driver can sit behind I2C. Camera apps light it over D-Bus
//! (`Flashlight1`) for a photo's flash and a video's light.

use std::path::{Path, PathBuf};
use std::pin::Pin;
use std::sync::atomic::{AtomicBool, Ordering};

use cxx_qt::{CxxQtType, Threading};
use zbus::message::Header;
use zbus::{fdo, interface};

use crate::{device, io, ipc, log};

#[cxx_qt::bridge]
pub mod qobject {
    extern "RustQt" {
        #[qobject]
        #[qproperty(bool, available, READ, CONSTANT)]
        #[qproperty(bool, enabled, READ, NOTIFY)]
        type Flashlight = super::FlashlightRust;

        /// Whether the torch is on now.
        #[qinvokable]
        fn toggle(self: Pin<&mut Flashlight>) -> bool;
    }

    impl cxx_qt::Threading for Flashlight {}
    impl cxx_qt::Initialize for Flashlight {}
}

use qobject::Flashlight;

static AVAILABLE: AtomicBool = AtomicBool::new(false);

/// Whether there is a torch, from any thread.
pub(crate) fn available() -> bool {
    AVAILABLE.load(Ordering::Relaxed)
}

#[derive(Default)]
pub struct FlashlightRust {
    available: bool,
    enabled: bool,
    leds: Vec<TorchLed>,
    writing: bool,
}

impl cxx_qt::Initialize for Flashlight {
    fn initialize(mut self: Pin<&mut Self>) {
        let names = device::VALUES.torch_leds();
        let leds = find_leds(
            Path::new("/sys/class/leds"),
            names.as_deref(),
            device::VALUES.torch_level(),
        );
        let mut rust = self.as_mut().rust_mut();
        rust.available = !leds.is_empty();
        AVAILABLE.store(rust.available, Ordering::Relaxed);
        rust.leds = leds;
        // Android's torch follows the shell's (Deckard's camera HAL).
        self.as_mut()
            .on_enabled_changed(|obj| ipc::signal("Flashlight", "TorchChanged", (obj.enabled,)))
            .release();
        ipc::export(
            "Flashlight",
            Flashlight1 {
                qt: self.qt_thread(),
            },
        );
    }
}

impl Flashlight {
    fn toggle(self: Pin<&mut Self>) -> bool {
        let on = !self.enabled;
        self.light(on)
    }

    /// Whether the torch is on now.
    fn light(mut self: Pin<&mut Self>, on: bool) -> bool {
        if !self.available {
            return false;
        }
        if on != self.enabled {
            set!(self, enabled, enabled_changed, on);
            if !self.writing {
                self.apply_light();
            }
        }
        on
    }

    fn apply_light(mut self: Pin<&mut Self>) {
        let on = self.enabled;
        let leds = self.leds.clone();
        self.as_mut().rust_mut().writing = true;
        let qt = self.qt_thread();
        io::spawn(async move {
            let actual = blocking::unblock(move || {
                if let Err(error) = write_leds(&leds, on) {
                    log::warn("flashlight", error);
                    return leds.iter().any(|led| {
                        io::read::<i32>(&led.brightness).is_some_and(|level| level > 0)
                    });
                }
                on
            })
            .await;
            qt.queue(move |mut obj| {
                obj.as_mut().rust_mut().writing = false;
                if obj.enabled != on {
                    // Apply the newest request after the previous write finishes.
                    obj.apply_light();
                } else if actual != on {
                    set!(obj, enabled, enabled_changed, actual);
                }
            })
            .ok();
        });
    }
}

#[derive(Clone)]
struct Flashlight1 {
    qt: cxx_qt::CxxQtThread<Flashlight>,
}

/// The torch for camera apps: a photo's flash and a video's light.
#[interface(name = "org.marathonos.Shell.Flashlight1")]
impl Flashlight1 {
    async fn is_available(&self, #[zbus(header)] h: Header<'_>) -> fdo::Result<bool> {
        ipc::admit(&h, "Flashlight", &["camera"]).await?;
        Ok(available())
    }

    /// Whether the torch is on now; `TorchChanged` follows it.
    async fn is_on(&self, #[zbus(header)] h: Header<'_>) -> fdo::Result<bool> {
        ipc::admit(&h, "Flashlight", &["camera"]).await?;
        ipc::on_gui(&self.qt, |obj| obj.enabled).await
    }

    /// Whether the torch is on after the call.
    async fn set_torch(&self, #[zbus(header)] h: Header<'_>, on: bool) -> fdo::Result<bool> {
        ipc::admit(&h, "Flashlight", &["camera"]).await?;
        ipc::on_gui(&self.qt, move |obj| obj.light(on)).await
    }
}

#[derive(Clone, Debug, PartialEq, Eq)]
struct TorchLed {
    brightness: PathBuf,
    level: i32,
}

impl TorchLed {
    fn find(dir: &Path, limit: i32) -> Option<Self> {
        let brightness = dir.join("brightness");
        if !brightness.exists() {
            return None;
        }
        let level = io::read::<i32>(dir.join("max_brightness"))
            .filter(|m| *m > 0)
            .map_or(limit, |max| max.min(limit));
        Some(Self { brightness, level })
    }

    fn write(&self, on: bool) -> std::io::Result<()> {
        let level = if on { self.level } else { 0 };
        std::fs::write(&self.brightness, level.to_string())
    }
}

fn write_leds(leds: &[TorchLed], on: bool) -> std::io::Result<()> {
    if on {
        let result = leds.iter().try_for_each(|led| led.write(true));
        if result.is_ok() {
            return result;
        }
        if let Err(error) = write_leds(leds, false) {
            log::warn("flashlight", error);
        }
        return result;
    }

    // Try both channels even if one disappeared or rejected the write.
    leds.iter()
        .fold(Ok(()), |result, led| result.and(led.write(false)))
}

fn find_leds(root: &Path, names: Option<&str>, limit: i32) -> Vec<TorchLed> {
    if let Some(names) = names {
        return names
            .split(',')
            .map(|name| {
                (Path::new(name).file_name()? == name)
                    .then(|| TorchLed::find(&root.join(name), limit))
                    .flatten()
            })
            .collect::<Option<Vec<_>>>()
            .unwrap_or_default();
    }
    find_led(root, limit).into_iter().collect()
}

fn find_led(root: &Path, limit: i32) -> Option<TorchLed> {
    let mut names: Vec<String> = std::fs::read_dir(root)
        .ok()?
        .flatten()
        .map(|e| e.file_name().to_string_lossy().into_owned())
        .collect();
    names.sort();
    let name = names.into_iter().find(|n| {
        let n = n.to_lowercase();
        n.contains("torch") || n.contains("flash") || (n.contains("camera") && n.contains("led"))
    })?;
    TorchLed::find(&root.join(name), limit)
}

#[cfg(test)]
#[allow(clippy::unwrap_used, reason = "tests")]
mod tests {
    use super::{find_leds, write_leds};

    fn led_fixture(entries: &[(&str, i32)]) -> tempfile::TempDir {
        let root = tempfile::tempdir().unwrap();
        for (name, max) in entries {
            let dir = root.path().join(name);
            std::fs::create_dir(&dir).unwrap();
            std::fs::write(dir.join("brightness"), "0").unwrap();
            std::fs::write(dir.join("max_brightness"), max.to_string()).unwrap();
        }
        root
    }

    #[test]
    fn the_torch_is_the_flash_led_not_the_first() {
        let root = led_fixture(&[("green:status", 1), ("white:flash", 15)]);
        let leds = find_leds(root.path(), None, 255);
        assert_eq!(
            leds,
            [super::TorchLed {
                brightness: root.path().join("white:flash/brightness"),
                level: 15,
            }]
        );
        std::fs::remove_dir_all(root.path().join("white:flash")).unwrap();
        assert!(find_leds(root.path(), None, 255).is_empty());
    }

    #[test]
    fn configured_torch_drives_both_channels() {
        let root = led_fixture(&[
            ("white:flash", 255),
            ("white:flash_1", 60),
            ("white:flash_2", 12),
        ]);
        let names = Some("white:flash_1,white:flash_2");
        let leds = find_leds(root.path(), names, 17);
        let levels = || {
            ["white:flash", "white:flash_1", "white:flash_2"]
                .map(|name| super::io::read(root.path().join(name).join("brightness")))
        };
        write_leds(&leds, true).unwrap();
        assert_eq!(levels(), [Some(0), Some(17), Some(12)]);
        write_leds(&leds, false).unwrap();
        assert_eq!(levels(), [Some(0), Some(0), Some(0)]);

        std::fs::remove_file(&leds[1].brightness).unwrap();
        std::fs::create_dir(&leds[1].brightness).unwrap();
        assert!(write_leds(&leds, true).is_err());
        assert_eq!(levels(), [Some(0), Some(0), None]);
        assert_eq!(find_leds(root.path(), None, 255).len(), 1);
        assert!(find_leds(root.path(), Some("../white:flash"), 17).is_empty());

        std::fs::remove_dir_all(root.path().join("white:flash_2")).unwrap();
        assert!(find_leds(root.path(), names, 17).is_empty());
    }
}
