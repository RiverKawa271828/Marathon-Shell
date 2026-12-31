#!/bin/sh
# Exercise the installed launcher's selection without starting an inference server.
set -eu
cd "$(dirname "$0")/../../packaging/packages/marathon-llm"
tmp=$(mktemp -d)
trap 'rm -r "$tmp"' EXIT
export HOME="$tmp" XDG_DATA_HOME="$tmp" XDG_CACHE_HOME="$tmp/cache"
mkdir "$tmp/marathon-llm" "$tmp/cpus" "$tmp/bin"
for i in 0 1 2 3 4 5 6 7; do
	mkdir "$tmp/cpus/cpu$i"
	case "$i" in
		0|1|2) echo 222 ;;
		7) echo 1024 ;;
		*) echo 657 ;;
	esac >"$tmp/cpus/cpu$i/cpu_capacity"
done
printf 'MemTotal: 14938116 kB\n' >"$tmp/meminfo"
printf 'Features : asimddp i8mm\n' >"$tmp/cpuinfo"
printf 'meizu,meizu-20\0qcom,sm8550\0' >"$tmp/compatible"
printf '#!/bin/sh\necho 8\n' >"$tmp/bin/nproc"
export PATH="$tmp/bin:$PATH"
for name in llama-server llama-server-pilot llama-server-pilot-meizu20; do
	printf '#!/bin/sh\necho "${0##*/} $*"\n' >"$tmp/bin/$name"
done
chmod +x "$tmp/bin/"*
touch "$tmp/marathon-llm/LFM2.5-1.2B-Instruct-QAD-Q4_0.gguf" \
	"$tmp/marathon-llm/Qwen_Qwen3-1.7B-Q4_0.gguf"
sed -e "s|/usr/libexec/marathon-llm|$tmp/bin|g" \
	-e "s|/proc/device-tree/compatible|$tmp/compatible|g" \
	-e "s|/proc/|$tmp/|g" \
	-e "s|/sys/devices/system/cpu/|$tmp/cpus/|g" run >"$tmp/run"
check() {
	output=$(sh "$tmp/run" chat)
	case "$output" in
		"$1 "*"--threads $2 --threads-batch $2 "*) ;;
		*) echo "Expected $1 on $2 threads, got $output" >&2; exit 1 ;;
	esac
}
check llama-server-pilot-meizu20 4
touch "$tmp/marathon-llm/stock-runtime"
check llama-server-pilot 2
rm "$tmp/marathon-llm/stock-runtime"
touch "$tmp/marathon-llm/legacy"
check llama-server 2
rm "$tmp/marathon-llm/legacy"
printf 'other,device\0qcom,sm8550\0' >"$tmp/compatible"
check llama-server-pilot 2
printf 'meizu,meizu-20\0qcom,sm8550\0' >"$tmp/compatible"
echo 'Features : asimddp' >"$tmp/cpuinfo"
check llama-server-pilot 4
echo 'Features : asimddp i8mm' >"$tmp/cpuinfo"
rm "$tmp/bin/llama-server-pilot-meizu20"
check llama-server-pilot 4
echo 'Meizu 20 Pilot selection and fallback passed'
