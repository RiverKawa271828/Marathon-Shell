//! Ambient light on devices whose sensor is exposed through iio-sensor-proxy.

use std::time::Duration;

use async_channel::Receiver;
use async_io::Timer;
use futures_lite::{future, StreamExt};

use super::SensorProxyProxy;
use crate::io;

const SAMPLE_INTERVAL: Duration = Duration::from_secs(1);

#[derive(Debug, PartialEq)]
pub(super) enum Reading {
    Available(bool),
    Lux(i32),
}

enum Event {
    Wanted(Option<bool>),
    Sample,
    AvailabilityChanged,
    ProxyReplaced,
}

pub(super) async fn follow(
    bus: &zbus::Connection,
    wanted: &Receiver<bool>,
    report: &impl Fn(Reading),
) {
    let mut want = false;
    let mut available = false;
    while !wanted.is_closed() {
        match follow_owner(bus, wanted, report, &mut want, &mut available).await {
            Ok(()) if wanted.is_closed() => break,
            Ok(()) => {}
            Err(err) => {
                crate::log::warn("display", format_args!("ambient light: {err}"));
                Timer::after(Duration::from_secs(1)).await;
            }
        }
        if available {
            available = false;
            report(Reading::Available(false));
        }
    }
}

async fn follow_owner(
    bus: &zbus::Connection,
    wanted: &Receiver<bool>,
    report: &impl Fn(Reading),
    want: &mut bool,
    available: &mut bool,
) -> zbus::Result<()> {
    let proxy = SensorProxyProxy::new(bus).await?;
    let mut owners = proxy.inner().receive_owner_changed().await?;
    let mut sensors = proxy.receive_has_ambient_light_changed().await;
    let mut units = proxy.receive_light_level_unit_changed().await;
    let mut claimed = false;
    loop {
        let ready = proxy.has_ambient_light().await.unwrap_or(false)
            && proxy
                .light_level_unit()
                .await
                .is_ok_and(|unit| unit == "lux");
        if ready != *available {
            *available = ready;
            report(Reading::Available(ready));
        }
        let next_claim = *want && ready;
        if next_claim != claimed {
            if next_claim {
                proxy.claim_light().await?;
            } else {
                proxy.release_light().await?;
            }
            claimed = next_claim;
        }
        // Feed a steady reading through the brightness curve too. The curve
        // waits for a change in light to persist before adjusting the panel.
        if claimed {
            if let Some(lux) = proxy.light_level().await.ok().and_then(lux_reading) {
                report(Reading::Lux(lux));
            }
        }
        let event = future::or(
            async {
                match io::recv_within(wanted, claimed.then_some(SAMPLE_INTERVAL)).await {
                    Some(result) => Event::Wanted(result.ok()),
                    None => Event::Sample,
                }
            },
            future::or(
                async {
                    future::or(
                        async {
                            sensors.next().await;
                        },
                        async {
                            units.next().await;
                        },
                    )
                    .await;
                    Event::AvailabilityChanged
                },
                async {
                    owners.next().await;
                    Event::ProxyReplaced
                },
            ),
        )
        .await;
        match event {
            Event::Wanted(Some(next)) => *want = next,
            Event::Wanted(None) => {
                if claimed {
                    proxy.release_light().await?;
                }
                return Ok(());
            }
            Event::ProxyReplaced => return Ok(()),
            Event::Sample | Event::AvailabilityChanged => {}
        }
    }
}

fn lux_reading(lux: f64) -> Option<i32> {
    if !(0.0..=f64::from(i32::MAX)).contains(&lux) {
        return None;
    }
    #[allow(clippy::cast_possible_truncation, reason = "rounded and checked above")]
    Some(lux.round() as i32)
}

#[cfg(test)]
mod tests {
    use super::lux_reading;

    #[test]
    fn only_valid_lux_values_reach_the_curve() {
        assert_eq!(lux_reading(0.0), Some(0));
        assert_eq!(lux_reading(145.6), Some(146));
        assert_eq!(lux_reading(-1.0), None);
        assert_eq!(lux_reading(f64::NAN), None);
        assert_eq!(lux_reading(f64::INFINITY), None);
    }
}
