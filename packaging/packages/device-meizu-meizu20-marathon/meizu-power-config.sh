#!/bin/sh
# meizu-power-config.sh — r109 功耗软配置落地（device 包，零内核风险）。
# 用户拍板（nura AGENTS 下会话入口 2026-12-08）：UCLAMP cgroup2 策略 +
# THP madvise + cpuidle teo + zram lz4。全部为运行时 sysfs/cgroupfs 写，
# 可逆；不碰 cmdline / 内核。
#
# uclamp 语义（kernel cgroup v2）：
#   cpu.uclamp.min = 频率请求地板（层级 MAX 聚合）——session.slice（kwin +
#     pipewire/wireplumber）适度地板换轻载 UI 响应；代价 = 灭屏稳态 kwin
#     周期唤醒抬频，若待机功耗回退 >50mW 则下调/移除（A/B 验收挂 log）。
#   cpu.uclamp.max = 频率请求天花板（层级 MIN 聚合）——background.slice 压半速。
# cpuset 钉小核走 systemd 原生：user 管理器 background.slice drop-in
# （AllowedCPUs=0-2 = policy0/A510；systemd 自动沿树挂 cpuset controller）。
# SM8550 拓扑：policy0=cpu0-2(A510) / policy3=cpu3-6(A7xx) / policy7=cpu7(X3)。
#
# THP always→madvise：匿名大页只给明确请求者（Qt/Plasma 不请求），降内存
# 开销与换入放大。
# cpuidle teo：定时器密集型空闲预测优于 menu（文献与本机 A/B r109 验收；
# 反证则改回 menu——本行是唯一实验裁决点）。
# r111: zram lz4 分支摘除——swapoff /dev/zram0 对在册 swap 报 EINVAL（r110
# 上机实弹两连），收益边际（swap 稳态 0B）不值得专轮诊断；判负挂候补。
LOG=/var/log/meizu-power-config.log
log() { echo "$(date '+%m-%d %H:%M:%S') $*" >> "$LOG"; }

# Let the Meizu DWC3 driver gate the idle PHY and its clocks after
# unplug. Keep the driver's delay and cable/role handling. The rescue
# entry has no marathon.entry and retains the original USB policy.
case " $(cat /proc/cmdline) " in
	*" marathon.entry=0 "*|*" marathon.entry=2 "*)
		usb_control=/sys/bus/platform/devices/a600000.usb/power/control
		if [ -w "$usb_control" ]; then
			echo auto > "$usb_control" && log "DWC3 runtime PM -> auto"
		fi
		# Release UFS votes sooner after short bursts. Keep SLEEP/HIBERN8,
		# link wakeup and the board's s2idle policy intact.
		for lun in /sys/block/sd*/device/power; do
			case "$(readlink -f "$lun")" in
				*/1d84000.ufshc/host*/target*/*/power) ;;
				*) continue ;;
			esac
			[ "$(cat "$lun/control")" = auto ] || continue
			[ "$(cat "$lun/autosuspend_delay_ms")" = 2000 ] || continue
			echo 750 > "$lun/autosuspend_delay_ms" && log "$lun -> 750 ms"
		done
		# Shorten the IPA clock tail after cellular traffic. Do not touch
		# radio modes, IMS, packet filters, GNSS ownership or wake IRQs.
		ipa=/sys/bus/platform/devices/3f40000.ipa/power
		if [ -w "$ipa/autosuspend_delay_ms" ] && [ "$(cat "$ipa/control")" = auto ] &&
		   [ "$(cat "$ipa/wakeup")" = enabled ] && [ "$(cat "$ipa/autosuspend_delay_ms")" = 500 ]; then
			echo 200 > "$ipa/autosuspend_delay_ms" && log "IPA runtime idle -> 200 ms"
		fi
		;;
esac

# --- THP ---
if [ -w /sys/kernel/mm/transparent_hugepage/enabled ]; then
	echo madvise > /sys/kernel/mm/transparent_hugepage/enabled && log "THP -> madvise"
fi

# --- cpuidle governor ---
# r113 裁决（A/B v3，拔线态 15min 长窗 ×2 臂，charge_counter 差分）：
# menu 575.8mW vs teo 589.9mW——teo 反升 ~14mW（量化粒度边缘无显著优势）
# → 维持 menu 默认，本分支只写保险（governor 已是 menu 时 no-op）。
if [ -w /sys/devices/system/cpu/cpuidle/current_governor ]; then
	echo menu > /sys/devices/system/cpu/cpuidle/current_governor 2>/dev/null \
		&& log "cpuidle governor -> menu (A/B v3 verdict)"
fi

# --- uclamp policy（session/background slice 建立时机不同步，逐项到账才收）---
# r110 勘误：applied 短路逻辑导致 background.slice 晚建时漏写——改为两项目标
# 各自到账、未到账项重试（6 轮 ×5s）。
smin_done=0; bmax_done=0
n=1
while [ "$n" -le 6 ]; do
	for d in /sys/fs/cgroup/user.slice/user-*.slice/user@*.service; do
		[ -d "$d" ] || continue
		if [ "$smin_done" = "0" ] && [ -d "$d/session.slice" ] && [ -w "$d/session.slice/cpu.uclamp.min" ]; then
			echo 15 > "$d/session.slice/cpu.uclamp.min" 2>/dev/null && smin_done=1
		fi
		if [ "$bmax_done" = "0" ] && [ -d "$d/background.slice" ] && [ -w "$d/background.slice/cpu.uclamp.max" ]; then
			echo 50 > "$d/background.slice/cpu.uclamp.max" 2>/dev/null && bmax_done=1
		fi
	done
	[ "$smin_done" = "1" ] && [ "$bmax_done" = "1" ] && { log "uclamp applied (session.min=15 background.max=50) round $n"; break; }
	sleep 5
	n=$((n + 1))
done
[ "$smin_done" != "1" ] && log "uclamp: session.slice 未出现（放弃）"
[ "$bmax_done" != "1" ] && log "uclamp: background.slice 未出现（放弃）"

exit 0
