#!/bin/sh
# Bounded setup at boot or after a UIM slot indication. Never switch a
# working primary, cycle the radio, power off a card or activate data.
export LC_ALL=C

provision() {
    # Use the actual USIM AID from this snapshot. Never log identifiers.
    aid=$(printf '%s\n' "$status" | awk -v target="$1" '
        /^Slot / { slot=$2; gsub(/[^0-9]/, "", slot); usim=0 }
        /Application type:/ { usim=($0 ~ /usim/) }
        slot==target && usim && /Application ID:/ {
            getline; gsub(/[:[:space:]]/, ""); print; exit
        }')
    case "$aid" in ""|*[!a-fA-F0-9]*) return 1 ;; esac
    [ "${#aid}" -ge 10 ] && [ "${#aid}" -le 32 ] && [ $((${#aid} % 2)) -eq 0 ] || return 1
    timeout 10 qmicli -d qrtr://0 --uim-change-provisioning-session="session-type=$2-gw-provisioning,activate=yes,slot=$1,aid=$aid" >/dev/null 2>&1
}

empty=0
last=
attempted=no
for i in $(seq 1 15); do
    if ! status=$(timeout 3 qmicli -d qrtr://0 --uim-get-card-status 2>/dev/null); then
        empty=0
    else
        printf '%s\n' "$status" | grep -q "^[[:space:]]*Secondary GW: *session doesn't exist$" || exit 0
        primary=$(printf '%s\n' "$status" | sed -n "s/^[[:space:]]*Primary GW: *slot '\([12]\)',.*/\1/p")
        slots=$(printf '%s\n' "$status" | awk '
            /^Slot / { n=$2; gsub(/[^0-9]/, "", n) }
            /Card state: .present./ { printf "%s", n }')
        case "$slots" in
            1|2) target=$slots ;;
            12) target=1 ;;
            *) [ "$1" = hotplug ] && exit 0; target= ;;
        esac
        if [ -n "$primary" ]; then
            [ "$slots" = 12 ] || exit 0
            provision "$((3 - primary))" secondary || echo "Secondary UIM unavailable" >&2
            exit 0
        fi
        printf '%s\n' "$status" | grep -q "^[[:space:]]*Primary GW: *session doesn't exist$" || exit 0
        [ "$slots" = "$last" ] || empty=0
        last=$slots
        empty=$((empty + 1))
        # Give native setup 10 seconds. Use the only present slot, or the
        # firmware's default slot 1 if both are present and neither is active.
        if [ -n "$target" ] && [ "$empty" -ge 6 ] && [ "$attempted" = no ]; then
            attempted=yes
            if provision "$target" primary; then
                echo "Initialized missing primary UIM on slot $target"
            else
                echo "Primary UIM unavailable" >&2
                exit 1
            fi
        fi
    fi
    sleep 2
done
