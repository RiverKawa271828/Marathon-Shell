//! `Haptics`: the vibration motor. An evdev force-feedback rumble (the
//! Librem 5's pwm-vibrator, most mainline phones) has one effect uploaded at
//! start, retimed and played per buzz; older boards have a sysfs node. The
//! Meizu 20 can play stock touch presets through its optional RAM bank.

use std::collections::VecDeque;
use std::os::fd::AsRawFd;
use std::path::{Path, PathBuf};
use std::pin::Pin;
use std::time::Duration;

use async_channel::{Receiver, Sender};
use cxx_qt::{CxxQtType, Threading};
use cxx_qt_lib::{QList, QVariant};
use evdev::{BusType, FFEffect, FFEffectCode, FFEffectData, FFEffectKind, FFReplay};
use zbus::fdo;
use zbus::OwnedVariant as OwnedValue;

use crate::{device::is_meizu20, io, ipc, log, settings, variant};

#[cxx_qt::bridge]
pub mod qobject {
    unsafe extern "C++" {
        include!("cxx-qt-lib/qlist.h");
        type QList_QVariant = cxx_qt_lib::QList<cxx_qt_lib::QVariant>;
    }

    extern "RustQt" {
        #[qobject]
        #[qproperty(bool, available, READ, NOTIFY)]
        #[qproperty(bool, enabled, READ, WRITE, NOTIFY)]
        type Haptics = super::HapticsRust;

        #[qinvokable]
        fn vibrate(self: &Haptics, duration: i32);
        /// Milliseconds on, off, on, …
        #[qinvokable]
        #[cxx_name = "vibratePattern"]
        fn vibrate_pattern(self: &Haptics, pattern: &QList_QVariant);
        #[qinvokable]
        #[cxx_name = "cancelVibration"]
        fn cancel_vibration(self: &Haptics);
        #[qinvokable]
        fn light(self: &Haptics);
        #[qinvokable]
        #[cxx_name = "pinDigit"]
        fn pin_digit(self: &Haptics);
        #[qinvokable]
        #[cxx_name = "unlockFeedback"]
        fn unlock_feedback(self: &Haptics, fingerprint: bool);
        #[qinvokable]
        fn navigation(self: &Haptics);
        #[qinvokable]
        #[cxx_name = "pilotActivation"]
        fn pilot_activation(self: &Haptics);
        #[qinvokable]
        fn medium(self: &Haptics);
        #[qinvokable]
        fn heavy(self: &Haptics);
        /// True when the device handles the miss, including intentionally silent feedback.
        #[qinvokable]
        #[cxx_name = "fingerprintMismatch"]
        fn fingerprint_mismatch(self: &Haptics) -> bool;
        /// A gesture crossing its commit point, either way: ngfd's drag_start.
        #[qinvokable]
        fn tick(self: &Haptics);
    }

    impl cxx_qt::Threading for Haptics {}
    impl cxx_qt::Initialize for Haptics {}
}

use qobject::Haptics;

pub struct HapticsRust {
    available: bool,
    enabled: bool,
    motor: Option<Sender<Vec<Step>>>,
    presets_ready: bool,
    /// Percent of each magnitude played.
    strength: u16,
    /// The longest a touch's feedback plays, 0 for no limit.
    max_ms: u16,
}

impl Default for HapticsRust {
    fn default() -> Self {
        Self {
            available: false,
            enabled: true,
            motor: None,
            presets_ready: false,
            strength: 100,
            max_ms: 0,
        }
    }
}

const FULL: u16 = 0xFFFF;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Touch {
    Light,
    Medium,
    Heavy,
    Tick,
    Mismatch,
    PinDigit,
    LensSwitch,
    Navigation,
}

impl Touch {
    const ALL: [Self; 8] = [
        Self::Light,
        Self::Medium,
        Self::Heavy,
        Self::Tick,
        Self::Mismatch,
        Self::PinDigit,
        Self::LensSwitch,
        Self::Navigation,
    ];

    // Factory Meizu 20 RAM index and rounded-up duration at 24 kHz.
    fn preset(self) -> (i16, i32) {
        match self {
            Self::Light => (8, 6),
            Self::Medium => (13, 10),
            Self::Heavy => (3, 16),
            Self::Tick | Self::Navigation => (11, 10),
            // Flyme effect ID. The limit applies to each wave 3 pulse.
            Self::Mismatch => (31003, 16),
            Self::PinDigit => (10, 16),
            Self::LensSwitch => (12, 10),
        }
    }

    fn step(self, ready: bool, max_ms: u16) -> Option<Step> {
        let duration = ms(self.preset().1);
        if !ready || (max_ms != 0 && duration > max_ms) {
            return None;
        }
        Some(Step {
            magnitude: Some(self.magnitude()),
            ms: duration,
            // The mismatch sequence ends itself after both pulses and waits.
            wait: if self == Self::Mismatch {
                300
            } else {
                duration + 100
            },
            touch: Some(self),
        })
    }

    fn magnitude(self) -> u16 {
        match self {
            Self::Tick => 25_000,
            _ => FULL,
        }
    }
}

/// Plays for `ms` at `magnitude`, or stops with none, then waits `wait` ms.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
struct Step {
    magnitude: Option<u16>,
    ms: u16,
    wait: u16,
    touch: Option<Touch>,
}

impl cxx_qt::Initialize for Haptics {
    fn initialize(mut self: Pin<&mut Self>) {
        let device = &*crate::device::VALUES;
        let strength = device.haptics_strength();
        {
            let mut rust = self.as_mut().rust_mut();
            rust.strength = strength;
            rust.max_ms = device.haptics_max_ms();
        }
        HAPTICS.set(self.qt_thread()).ok();
        ipc::export(
            "Haptic",
            Haptic1 {
                qt: self.qt_thread(),
            },
        );
        if strength == 0 {
            return;
        }
        let (tx, rx) = async_channel::bounded(16);
        let qt = self.qt_thread();
        io::spawn(async move {
            let Some(motor) = blocking::unblock(move || Motor::find(strength)).await else {
                return log::warn("haptics", "no vibrator");
            };
            let presets_ready = matches!(&motor, Motor::Rumble(_, Some(_)));
            qt.queue(move |mut obj| {
                obj.as_mut().rust_mut().presets_ready = presets_ready;
                set!(obj, available, available_changed, true);
            })
            .ok();
            // The motor's ioctls block: on the I/O thread, a burst of pulses
            // stalled every D-Bus call the shell serves.
            let spawned = std::thread::Builder::new()
                .name("marathon-haptics".into())
                .spawn(move || async_io::block_on(run(motor, rx)));
            if let Err(e) = spawned {
                log::warn(
                    "haptics",
                    format_args!("cannot start the motor thread: {e}"),
                );
            }
        });
        self.as_mut().rust_mut().motor = Some(tx);
    }
}

static HAPTICS: std::sync::OnceLock<cxx_qt::CxxQtThread<Haptics>> = std::sync::OnceLock::new();

/// A pattern from another of the shell's Rust objects: on, off, on, … in ms.
pub(crate) fn vibrate(pattern: &[OwnedValue]) {
    let steps = pattern_steps(
        pattern
            .iter()
            .filter_map(|v| variant::number(v))
            .filter_map(|n| i32::try_from(n).ok()),
    );
    with(move |obj| obj.play(steps));
}

fn with(f: impl FnOnce(Pin<&mut Haptics>) + Send + 'static) {
    if let Some(qt) = HAPTICS.get() {
        qt.queue(f).ok();
    }
}

// Classify named touch events only. Timed notifications keep their own patterns.
fn ngf_preset(event: &str) -> Option<Touch> {
    match event {
        "pulldown_highlight" | "keypad_press" => Some(Touch::PinDigit),
        "keyboard_press" | "feedback_press_weak" | "feedback_release" => Some(Touch::Light),
        "feedback_press" => Some(Touch::Navigation),
        "pulldown_lock" | "feedback_lock" => Some(Touch::Medium),
        _ => None,
    }
}

// A recognized Meizu touch event is consumed even if no preset is ready.
// Do not replace a missed short click with continuous rumble.
pub(crate) fn play_touch(event: &str) -> bool {
    let Some(touch) = ngf_preset(event) else {
        return false;
    };
    if !is_meizu20() {
        return false;
    }
    if let Some(qt) = HAPTICS.get() {
        qt.queue(move |obj| obj.scene(touch)).ok();
    }
    true
}

impl Haptics {
    fn play(&self, steps: Vec<Step>) {
        if let (true, Some(motor)) = (self.enabled, &self.motor) {
            motor.try_send(scaled(steps, self.strength)).ok();
        }
    }

    fn feedback(&self, ms: i32, touch: Touch) {
        if is_meizu20() {
            self.scene(touch);
            return;
        }
        let duration = match self.max_ms {
            0 => ms,
            max => ms.min(max.into()),
        };
        self.play(rumble(duration, touch.magnitude()));
    }

    fn vibrate(&self, duration: i32) {
        self.play(rumble(duration, FULL));
    }

    fn vibrate_pattern(&self, pattern: &QList<QVariant>) {
        self.play(pattern_steps(
            pattern.iter().filter_map(QVariant::value::<i32>),
        ));
    }

    fn cancel_vibration(&self) {
        if let Some(motor) = &self.motor {
            motor.try_send(Vec::new()).ok();
        }
    }

    fn light(&self) {
        self.feedback(10, Touch::Light);
    }

    fn scene(&self, touch: Touch) {
        if let Some(step) = touch.step(self.presets_ready, self.max_ms) {
            self.play(vec![step]);
        }
    }

    fn navigation(&self) {
        if is_meizu20() {
            self.scene(Touch::Navigation);
        } else {
            self.tick();
        }
    }

    fn pilot_activation(&self) {
        if is_meizu20() {
            self.scene(Touch::Navigation);
        } else {
            self.medium();
        }
    }

    fn unlock_feedback(&self, fingerprint: bool) {
        if fingerprint && is_meizu20() {
            self.scene(Touch::Heavy);
        } else {
            self.medium();
        }
    }

    fn scene_or_light(&self, touch: Touch) {
        if is_meizu20() {
            self.scene(touch);
        } else {
            self.light();
        }
    }

    fn pin_digit(&self) {
        self.scene_or_light(Touch::PinDigit);
    }

    fn medium(&self) {
        self.feedback(25, Touch::Medium);
    }

    fn heavy(&self) {
        self.feedback(50, Touch::Heavy);
    }

    fn fingerprint_mismatch(&self) -> bool {
        if !is_meizu20() {
            return false;
        }
        // Consume the event even when silent, so QML cannot issue a second buzz.
        self.scene(Touch::Mismatch);
        true
    }

    fn tick(&self) {
        self.feedback(20, Touch::Tick);
    }
}

#[derive(Clone)]
struct Haptic1 {
    qt: cxx_qt::CxxQtThread<Haptics>,
}

#[zbus::interface(name = "org.marathonos.Shell.Haptic1")]
impl Haptic1 {
    async fn is_available(&self) -> fdo::Result<bool> {
        ipc::on_gui(&self.qt, |obj| obj.available).await
    }

    async fn light(&self) -> fdo::Result<()> {
        ipc::on_gui(&self.qt, |obj| obj.light()).await
    }

    async fn lens_switch(&self) -> fdo::Result<()> {
        ipc::on_gui(&self.qt, |obj| obj.scene_or_light(Touch::LensSwitch)).await
    }

    async fn medium(&self) -> fdo::Result<()> {
        ipc::on_gui(&self.qt, |obj| obj.medium()).await
    }

    async fn heavy(&self) -> fdo::Result<()> {
        ipc::on_gui(&self.qt, |obj| obj.heavy()).await
    }

    async fn vibrate(&self, duration: i32) -> fdo::Result<()> {
        ipc::on_gui(&self.qt, move |obj| obj.vibrate(duration)).await
    }

    #[allow(
        clippy::unused_self,
        clippy::needless_pass_by_value,
        reason = "a D-Bus method's arguments"
    )]
    fn vibrate_pattern(&self, pattern: Vec<OwnedValue>) {
        vibrate(&pattern);
    }

    /// Android's vibrations: (ms, strength 0 to 255) one after another, in
    /// place of what is playing, when vibration is on; none stop it.
    #[allow(clippy::unused_self, reason = "a D-Bus method")]
    fn play(&self, steps: Vec<(u16, u8)>) {
        settings::with(move |s| {
            if *s.vibration_enabled() {
                with(move |obj| obj.play(strength_steps(&steps)));
            }
        });
    }

    async fn stop(&self) -> fdo::Result<()> {
        ipc::on_gui(&self.qt, |obj| obj.cancel_vibration()).await
    }
}

fn ms(value: i32) -> u16 {
    u16::try_from(value.max(1)).unwrap_or(u16::MAX)
}

/// One buzz, with a stop after it for motors that don't time themselves.
fn rumble(duration: i32, magnitude: u16) -> Vec<Step> {
    vec![Step {
        magnitude: Some(magnitude),
        ms: ms(duration),
        wait: ms(duration).saturating_add(100),
        touch: None,
    }]
}

/// At `strength` percent; a buzz never rounds down to a stop.
fn scaled(mut steps: Vec<Step>, strength: u16) -> Vec<Step> {
    for step in &mut steps {
        step.magnitude = step.magnitude.map(|m| {
            u16::try_from((u32::from(m) * u32::from(strength) / 100).max(1)).unwrap_or(FULL)
        });
    }
    steps
}

fn pattern_steps(pattern: impl Iterator<Item = i32>) -> Vec<Step> {
    let mut steps: Vec<Step> = pattern
        .enumerate()
        .map(|(i, d)| {
            let on = i % 2 == 0;
            Step {
                magnitude: on.then_some(FULL),
                ms: if on { ms(d) } else { 0 },
                wait: ms(d),
                touch: None,
            }
        })
        .collect();
    if !steps.is_empty() {
        steps.push(Step {
            magnitude: None,
            ms: 0,
            wait: 50,
            touch: None,
        });
    }
    steps
}

struct RamEffects {
    device: evdev::Device,
    ids: [u16; Touch::ALL.len()],
    active: Option<u16>,
}

impl RamEffects {
    fn open(path: &Path, strength: u16) -> std::io::Result<Self> {
        let device = evdev::Device::open(path)?;
        // Require the complete bank. Closing this fd releases any partial uploads.
        let mut ids = [0; Touch::ALL.len()];
        for (id, touch) in ids.iter_mut().zip(Touch::ALL) {
            let mut wave = touch.preset().0;
            let magnitude = (u32::from(touch.magnitude()) * u32::from(strength) / 200).max(1);
            let periodic = libc::ff_periodic_effect {
                waveform: FFEffectCode::FF_CUSTOM.0,
                period: 0,
                magnitude: i16::try_from(magnitude).unwrap_or(i16::MAX),
                offset: 0,
                phase: 0,
                envelope: libc::ff_envelope {
                    attack_length: 0,
                    attack_level: 0,
                    fade_length: 0,
                    fade_level: 0,
                },
                custom_len: 1,
                custom_data: &mut wave,
            };
            // libc models the ff_effect union as integer storage. The periodic
            // member fits and is aligned in that storage on Linux.
            const {
                assert!(
                    size_of::<libc::ff_periodic_effect>()
                        <= size_of::<libc::ff_effect>() - std::mem::offset_of!(libc::ff_effect, u)
                );
                assert!(
                    std::mem::offset_of!(libc::ff_effect, u)
                        % std::mem::align_of::<libc::ff_periodic_effect>()
                        == 0
                );
            }
            let mut effect: libc::ff_effect = unsafe { std::mem::zeroed() };
            effect.type_ = FFEffectCode::FF_PERIODIC.0;
            effect.id = -1;
            // The driver copies the waveform index synchronously during upload.
            let result = unsafe {
                std::ptr::addr_of_mut!(effect.u)
                    .cast::<libc::ff_periodic_effect>()
                    .write(periodic);
                libc::ioctl(
                    device.as_raw_fd(),
                    libc::_IOW::<libc::ff_effect>(u32::from(b'E'), 0x80),
                    &mut effect,
                )
            };
            if result < 0 {
                return Err(std::io::Error::last_os_error());
            }
            *id = u16::try_from(effect.id).map_err(std::io::Error::other)?;
        }
        Ok(Self {
            device,
            ids,
            active: None,
        })
    }

    fn play(&mut self, touch: Touch) -> std::io::Result<()> {
        let id = self.ids[touch as usize];
        self.device
            .send_events(&[*evdev::FFEvent::new(FFEffectCode(id), 1)])?;
        self.active = Some(id);
        Ok(())
    }

    fn stop(&mut self) -> std::io::Result<()> {
        if let Some(id) = self.active.take() {
            self.device
                .send_events(&[*evdev::FFEvent::new(FFEffectCode(id), 0)])?;
        }
        Ok(())
    }
}

/// As `pattern_steps`, each at its own strength; none stop the motor.
fn strength_steps(steps: &[(u16, u8)]) -> Vec<Step> {
    let mut steps: Vec<Step> = steps
        .iter()
        .map(|&(ms, strength)| Step {
            magnitude: (strength > 0).then(|| u16::from(strength) * 257),
            ms: if strength > 0 { ms } else { 0 },
            wait: ms,
            touch: None,
        })
        .collect();
    if let Some(last) = steps.last_mut() {
        last.wait = last.wait.saturating_add(100);
    }
    steps
}

enum Motor {
    Rumble(FFEffect, Option<RamEffects>),
    /// Writes the duration to start, 0 to stop.
    Sysfs(PathBuf),
}

impl Motor {
    fn find(strength: u16) -> Option<Self> {
        let rumble = evdev::enumerate().find_map(|(path, mut device)| {
            if !on_board(device.input_id().bus_type())
                || !device
                    .supported_ff()
                    .is_some_and(|ff| ff.contains(FFEffectCode::FF_RUMBLE))
            {
                return None;
            }
            let rumble = device.upload_ff_effect(effect(25, FULL)).ok()?;
            let ram = if is_meizu20()
                && device.name() == Some("aw8697-haptics")
                && device
                    .supported_ff()
                    .is_some_and(|ff| ff.contains(FFEffectCode::FF_CUSTOM))
            {
                RamEffects::open(&path, strength)
                    .inspect_err(|err| log::warn("haptics", err))
                    .ok()
            } else {
                None
            };
            Some(Self::Rumble(rumble, ram))
        });
        if rumble.is_some() {
            return rumble;
        }
        [
            "/sys/class/leds/vibrator/brightness",
            "/sys/class/leds/vibrator/activate",
            "/sys/class/timed_output/vibrator/enable",
            "/sys/devices/virtual/timed_output/vibrator/enable",
        ]
        .into_iter()
        .map(PathBuf::from)
        .find(|p| p.exists())
        .map(Self::Sysfs)
    }

    fn play(&mut self, ms: u16, magnitude: u16, touch: Option<Touch>) {
        // A RAM request must never reach FF_RUMBLE or a timed sysfs vibrator.
        let played = match (self, touch) {
            (Self::Rumble(e, Some(ram)), Some(touch)) => e.stop().and_then(|()| ram.play(touch)),
            (_, Some(_)) => return,
            (Self::Rumble(e, ram), None) => {
                if let Some(ram) = ram {
                    if let Err(err) = ram.stop() {
                        log::warn("haptics", err);
                    }
                }
                e.update(effect(ms, magnitude)).and_then(|()| e.play(1))
            }
            (Self::Sysfs(path), None) => std::fs::write(path, ms.to_string()),
        };
        if let Err(e) = played {
            log::warn("haptics", e);
        }
    }

    fn stop(&mut self) {
        let stopped = match self {
            Self::Rumble(e, ram) => {
                let result = e.stop();
                let ram_result = ram.as_mut().map_or(Ok(()), RamEffects::stop);
                result.and(ram_result)
            }
            Self::Sysfs(path) => std::fs::write(path, "0"),
        };
        if let Err(e) = stopped {
            log::warn("haptics", e);
        }
    }
}

/// Game controllers and uinput devices rumble too; only the phone's own motor
/// is a vibrator.
fn on_board(bus: BusType) -> bool {
    ![
        BusType::BUS_USB,
        BusType::BUS_BLUETOOTH,
        BusType::BUS_VIRTUAL,
    ]
    .contains(&bus)
}

fn effect(ms: u16, magnitude: u16) -> FFEffectData {
    FFEffectData {
        direction: 0,
        trigger: evdev::FFTrigger::default(),
        replay: FFReplay {
            length: ms,
            delay: 0,
        },
        kind: FFEffectKind::Rumble {
            strong_magnitude: magnitude,
            weak_magnitude: magnitude,
        },
    }
}

/// Plays each request's steps until a newer one replaces them, then stops.
async fn run(mut motor: Motor, requests: Receiver<Vec<Step>>) {
    let mut steps: VecDeque<Step> = VecDeque::new();
    let mut wait = None;
    loop {
        match io::recv_within(&requests, wait).await {
            Some(Err(_)) => return,
            Some(Ok(mut new)) => {
                // A burst plays only its newest request.
                while let Ok(newer) = requests.try_recv() {
                    new = newer;
                }
                if new.is_empty() {
                    motor.stop();
                }
                steps = new.into();
            }
            None => {}
        }
        match steps.pop_front() {
            Some(step) => {
                match step.magnitude {
                    Some(m) => motor.play(step.ms, m, step.touch),
                    None => motor.stop(),
                }
                wait = Some(Duration::from_millis(step.wait.into()));
            }
            None => {
                if wait.take().is_some() {
                    motor.stop();
                }
            }
        }
    }
}

#[cfg(test)]
#[allow(clippy::unwrap_used, reason = "tests")]
mod tests {
    use super::{on_board, pattern_steps, rumble, run, scaled, strength_steps, Motor, Step, FULL};
    use evdev::BusType;
    use std::time::{Duration, Instant};

    #[test]
    fn navigation_keeps_the_tick_wave_but_has_its_own_gain() {
        use super::Touch;
        assert_eq!(Touch::Navigation.preset(), (11, 10));
        assert_eq!(Touch::Navigation.preset(), Touch::Tick.preset());
        assert_eq!(Touch::Navigation.magnitude(), FULL);
        assert_eq!(Touch::Tick.magnitude(), 25_000);
        for (index, touch) in Touch::ALL.into_iter().enumerate() {
            assert_eq!(touch as usize, index);
        }
    }

    #[test]
    fn ngf_clicks_use_presets_but_alerts_keep_their_patterns() {
        use super::{ngf_preset, Touch};
        assert_eq!(
            ngf_preset("pulldown_highlight").map(Touch::preset),
            Some((10, 16))
        );
        assert_eq!(
            ngf_preset("pulldown_lock").map(Touch::preset),
            Some((13, 10))
        );
        assert_eq!(ngf_preset("keypad_press"), Some(Touch::PinDigit));
        assert_eq!(ngf_preset("feedback_press"), Some(Touch::Navigation));
        assert_eq!(ngf_preset("feedback_lock"), Some(Touch::Medium));
        for event in ["keyboard_press", "feedback_press_weak", "feedback_release"] {
            assert_eq!(ngf_preset(event), Some(Touch::Light));
        }
        for event in ["sms", "alarm", "ringtone", "general_warning", "unknown"] {
            assert_eq!(ngf_preset(event), None);
        }
        assert_eq!(Touch::Heavy.preset(), (3, 16));
        assert_eq!(Touch::Mismatch.preset(), (31003, 16));
    }

    #[test]
    fn missing_or_limited_presets_stay_silent() {
        use super::Touch;
        let dir = tempfile::tempdir().unwrap();
        let path = dir.path().join("vibrator");
        let mut motor = Motor::Sysfs(path.clone());
        for touch in Touch::ALL {
            assert_eq!(touch.step(false, 0), None);
            assert_eq!(touch.step(true, 1), None);
            let step = touch.step(true, 0).unwrap();
            assert_eq!(step.touch, Some(touch));
            motor.play(step.ms, FULL, step.touch);
            assert!(!path.exists());
        }
        assert_eq!(Touch::Mismatch.step(true, 16).unwrap().wait, 300);
        motor.play(500, FULL, None);
        assert_eq!(std::fs::read_to_string(path).unwrap(), "500");
    }

    #[test]
    fn a_pattern_alternates_on_and_off_then_rests() {
        let on = |ms| Step {
            magnitude: Some(FULL),
            ms,
            wait: ms,
            touch: None,
        };
        let off = |wait| Step {
            magnitude: None,
            ms: 0,
            wait,
            touch: None,
        };
        assert_eq!(
            pattern_steps([500, 500, 200].into_iter()),
            [on(500), off(500), on(200), off(50)]
        );
        assert_eq!(pattern_steps(std::iter::empty()), []);
        assert_eq!(
            rumble(25, 100),
            [Step {
                magnitude: Some(100),
                ms: 25,
                wait: 125,
                touch: None,
            }]
        );
    }

    #[test]
    fn steps_play_at_their_own_strength() {
        let step = |magnitude, ms, wait| Step {
            magnitude,
            ms,
            wait,
            touch: None,
        };
        assert_eq!(
            strength_steps(&[(20, 255), (100, 0), (20, 1)]),
            [
                step(Some(FULL), 20, 20),
                step(None, 0, 100),
                step(Some(257), 20, 120)
            ]
        );
        assert_eq!(strength_steps(&[(u16::MAX, 2)])[0].wait, u16::MAX);
        assert_eq!(strength_steps(&[]), []);
    }

    #[test]
    fn only_the_phones_own_motor_is_a_vibrator() {
        assert!(on_board(BusType(0)));
        assert!(on_board(BusType::BUS_I2C));
        assert!(!on_board(BusType::BUS_USB));
        assert!(!on_board(BusType::BUS_BLUETOOTH));
        assert!(!on_board(BusType::BUS_VIRTUAL));
    }

    #[test]
    fn strength_scales_each_buzz() {
        let steps = [rumble(10, FULL), pattern_steps([500, 500].into_iter())].concat();
        let magnitudes = |steps: Vec<Step>| steps.iter().map(|s| s.magnitude).collect::<Vec<_>>();
        assert_eq!(
            magnitudes(scaled(steps.clone(), 100)),
            [Some(FULL), Some(FULL), None, None]
        );
        assert_eq!(
            magnitudes(scaled(steps, 20)),
            [Some(13_107), Some(13_107), None, None]
        );
        assert_eq!(magnitudes(scaled(rumble(10, 3), 20)), [Some(1)]);
    }

    /// The GUI thread only queues a buzz: a motor stuck in its write (a FIFO
    /// nobody reads) must not hold up a burst of key presses.
    #[test]
    fn a_stuck_motor_never_holds_up_a_tap() {
        let dir = tempfile::tempdir().unwrap();
        let fifo = dir.path().join("vibrator");
        assert!(std::process::Command::new("mkfifo")
            .arg(&fifo)
            .status()
            .unwrap()
            .success());
        let (tx, rx) = async_channel::bounded(16);
        std::thread::spawn(move || async_io::block_on(run(Motor::Sysfs(fifo), rx)));
        let started = Instant::now();
        for _ in 0..1000 {
            tx.try_send(scaled(rumble(10, FULL), 20)).ok();
        }
        let took = started.elapsed();
        assert!(took < Duration::from_millis(50), "{took:?}");
    }
}
