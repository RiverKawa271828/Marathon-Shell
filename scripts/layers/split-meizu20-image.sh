#!/usr/bin/env bash
# Offline only. ROOT may be a mounted tree or the finished ext4 (needs root).
# split-meizu20-image.sh ROOT VERSION OUT [EXISTING_SYSTEM.erofs]
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
root=${1:?root} version=${2:?version} out=${3:?output} system=${4:-}
[[ $version =~ ^[0-9]{8}$ ]] || { echo "expected YYMMDDNN version" >&2; exit 1; }
tool=(python3 "$here/marathon-layer")
mode=(--system)
if [[ -n $system ]]; then
    mode=(--system-image "$system")
fi
"${tool[@]}" split --root "$root" --version "$version" --out "$out" \
    --manifest "$here/../../devices/meizu/meizu20/device.toml" "${mode[@]}"

device_id=meizu-meizu20-device_marathon_edge
system_id=marathon-system_marathon_edge
device="$out/$device_id/${device_id}_$version.erofs"
images=("$device_id/${device_id}_$version.erofs")
if [[ -z $system ]]; then
    system="$out/$system_id/${system_id}_$version.erofs"
    images+=("$system_id/${system_id}_$version.erofs")
fi
"${tool[@]}" check --system "$system" "$device"
for image in "$system" "$device"; do
    info=$("${tool[@]}" info "$image")
    veritysetup verify --hash-offset="$(sed -n 's/^HASH_OFFSET=//p' <<<"$info")" \
        "$image" "$image" "$(sed -n 's/^ROOT_HASH=//p' <<<"$info")"
done

# Guard against a split that passes the ABI checks but strands hardware
# payloads on the system side (particularly /lib -> /usr/lib firmware).
# Some versions of dump.erofs return success even for a missing inode.
has_payload() {
    local bytes
    bytes=$(dump.erofs --cat --path="$2" "$1" 2>/dev/null | wc -c) || return 1
    (( bytes > 0 ))
}

for path in /boot/vmlinuz-efi /boot/initramfs /boot/dtbs/qcom/sm8550-meizu-20.dtb \
    /usr/lib/firmware/qcom/sm8550/meizu/voice-{earpiece,speaker}.mzv \
    /usr/lib/firmware/qcom/sm8550/meizu/voice-tx.cal \
    /usr/lib/firmware/qfs4008/fingerprint.elf /usr/lib/meizu20/meizu-call-audio \
    /etc/marathon/device-profile.conf /etc/modprobe.d/no-firmware.conf; do
    has_payload "$device" "$path" || { echo "missing device payload: $path" >&2; exit 1; }
    if has_payload "$system" "$path"; then
        echo "device file also present in system image: $path" >&2
        exit 1
    fi
done
gnss=/usr/libexec/meizu20/meizu-gnss-xtra
if ! has_payload "$system" "$gnss" || has_payload "$device" "$gnss"; then
    echo "GNSS helper must be in the system image only" >&2
    exit 1
fi
(cd "$out" && sha256sum "${images[@]}" > SHA256SUMS)
echo "Verified offline Meizu 20 layers in $out. Continue to boot the ext4 image."
