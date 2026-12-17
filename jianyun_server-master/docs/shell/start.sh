#!/usr/bin/env bash
set -euo pipefail
umask 077

script_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
base_dir="$script_dir"
if [[ "$script_dir" == */docs/shell && -f "$script_dir/../../pom.xml" ]]; then
    base_dir=$(cd -- "$script_dir/../.." && pwd -P)
fi
cd -- "$base_dir"
jar_name=mall-backend-1.0.0.jar
run_dir="$base_dir/runtime"
pid_file="$run_dir/mall-backend.pid"
log_file="$run_dir/mall-backend.log"
marker="-Dmall.service.root=$base_dir"

fail() {
    printf '%s\n' "$*" >&2
    exit 1
}

# Linux 进程启动时间与 PID 一起记录，防止误操作被系统重新分配的 PID。
process_start_time() {
    local stat
    local -a fields
    IFS= read -r stat 2>/dev/null < "/proc/$1/stat" || return 1
    read -r -a fields <<< "${stat##*) }"
    [[ ${fields[0]:-} != Z && ${fields[19]:-} =~ ^[0-9]+$ ]] || return 1
    printf '%s\n' "${fields[19]}"
}

same_process() {
    [[ "$1" =~ ^[1-9][0-9]*$ && -n "$2" && "$(process_start_time "$1")" == "$2" ]]
}

managed_process() {
    local argument
    same_process "$1" "$2" || return 1
    while IFS= read -r -d '' argument; do
        if [[ "$argument" == "$marker" ]]; then
            same_process "$1" "$2"
            return
        fi
    done 2>/dev/null < "/proc/$1/cmdline"
    return 1
}

recorded_process() {
    pid='' started=''
    [[ -r "$pid_file" ]] && read -r pid started < "$pid_file" && managed_process "$pid" "$started"
}

seconds_value() {
    [[ "$2" =~ ^[1-9][0-9]{0,5}$ ]] || fail "$1 须为正整数秒。"
}

prepare_start() {
    local env_file="${MALL_ENV_FILE:-$base_dir/.env.local}"
    if [[ -n "${MALL_ENV_FILE:-}" || -e "$env_file" ]]; then
        [[ -f "$env_file" && -r "$env_file" ]] || fail "无法读取环境文件 $env_file"
        set -a
        source "$env_file"
        set +a
    fi
    jar="${MALL_JAR:-$base_dir/$jar_name}"
    if [[ -z "${MALL_JAR:-}" && ! -f "$jar" ]]; then
        jar="$base_dir/target/$jar_name"
    fi
    [[ -f "$jar" && -r "$jar" ]] || fail "找不到可读的 JAR $jar"
    java_cmd=java
    if [[ -n "${JAVA_HOME:-}" ]]; then java_cmd="$JAVA_HOME/bin/java"; fi
    command -v "$java_cmd" >/dev/null || fail "找不到 Java，请安装 Java 17 或配置 JAVA_HOME。"
    command -v curl >/dev/null || fail "需要 curl 检查服务是否就绪。"
    port="${MALL_PORT:-${SERVER_PORT:-8802}}"
    [[ "$port" =~ ^[1-9][0-9]{0,4}$ ]] && (( port <= 65535 )) || fail "HTTP 端口须为 1 到 65535。"
    jvm_args=("-Xms${MALL_JVM_XMS:-128m}" "-Xmx${MALL_JVM_XMX:-512m}")
    app_args=("--server.port=$port")
    local config_file="${MALL_CONFIG_FILE:-$base_dir/config/application-secret.yml}"
    if [[ -n "${MALL_CONFIG_FILE:-}" || -e "$config_file" ]]; then
        [[ -f "$config_file" && -r "$config_file" ]] || fail "无法读取 Spring 配置文件 $config_file"
        [[ "$config_file" == /* ]] || config_file="$base_dir/$config_file"
        app_args+=("--spring.config.additional-location=file:$config_file")
    fi
    health_url="${MALL_HEALTH_URL:-http://127.0.0.1:$port/mall-api/health}"
    start_timeout="${MALL_START_TIMEOUT:-60}"
    seconds_value MALL_START_TIMEOUT "$start_timeout"
}

start_server() {
    if recorded_process; then
        printf '商城后端已在运行，PID %s。\n' "$pid"
        return
    fi
    if curl --noproxy '*' -sS -o /dev/null --max-time 2 "$health_url" 2>/dev/null; then
        fail "健康检查地址已有 HTTP 服务，请检查端口 $port。"
    fi
    nohup "$java_cmd" "${jvm_args[@]}" "$marker" -jar "$jar" "${app_args[@]}" >> "$log_file" 2>&1 < /dev/null 9>&- &
    pid=$!
    started=$(process_start_time "$pid") || fail "进程未能启动，请查看 $log_file"
    printf '%s %s\n' "$pid" "$started" > "$pid_file"
    local deadline=$(( SECONDS + start_timeout ))
    while (( SECONDS < deadline )); do
        same_process "$pid" "$started" || fail "进程启动失败，请查看 $log_file"
        if managed_process "$pid" "$started" &&
                curl --noproxy '*' -fsS -o /dev/null --max-time 2 "$health_url" 2>/dev/null &&
                managed_process "$pid" "$started"; then
            printf '商城后端已启动，PID %s，端口 %s。日志在 %s\n' "$pid" "$port" "$log_file"
            return
        fi
        sleep 1
    done
    stop_server
    fail "健康检查超时，请查看 $log_file"
}

stop_server() {
    if ! recorded_process; then
        rm -f -- "$pid_file"
        printf '商城后端未运行。\n'
        return
    fi
    kill -TERM -- "$pid" 2>/dev/null || {
        if same_process "$pid" "$started"; then fail "无法停止进程 ${pid}。"; fi
    }
    local timeout="${MALL_STOP_TIMEOUT:-30}"
    local deadline=$(( SECONDS + timeout ))
    while same_process "$pid" "$started"; do
        (( SECONDS < deadline )) || fail "等待进程 $pid 停止超时，已保留 PID 文件。"
        sleep 1
    done
    rm -f -- "$pid_file"
    printf '商城后端已停止。\n'
}

usage() {
    printf '用法 %s {start|stop|restart}\n' "$0" >&2
    exit 2
}

[[ "$#" -le 1 ]] || usage
action="${1:-start}"
case "$action" in
    start|stop|restart) ;;
    *) usage ;;
esac
[[ -d /proc/$$ ]] || fail "此脚本需要 Linux 的 /proc 文件系统。"
command -v flock >/dev/null || fail "需要 util-linux 提供的 flock。"
mkdir -p -- "$run_dir"
exec 9>"$run_dir/mall-backend.lock"
flock -x 9

case "$action" in
    stop)
        seconds_value MALL_STOP_TIMEOUT "${MALL_STOP_TIMEOUT:-30}"
        stop_server
        ;;
    restart)
        prepare_start
        seconds_value MALL_STOP_TIMEOUT "${MALL_STOP_TIMEOUT:-30}"
        stop_server
        start_server
        ;;
    start)
        prepare_start
        seconds_value MALL_STOP_TIMEOUT "${MALL_STOP_TIMEOUT:-30}"
        start_server
        ;;
esac
