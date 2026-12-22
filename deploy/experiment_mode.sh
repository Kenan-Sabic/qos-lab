#!/usr/bin/env bash
# Host "experiment mode": settings that are on for valid runs and off for normal use.
#
#   deploy/experiment_mode.sh on       save current state, apply experiment settings (uses sudo)
#   deploy/experiment_mode.sh off      restore the saved state (uses sudo)
#   deploy/experiment_mode.sh status   print current state; exit 0 only if experiment mode is fully active
#   deploy/experiment_mode.sh json     print current state as one JSON object (for run metadata)
#
# Runs on the Debian host. Nothing here is persistent: a reboot also returns to normal mode.
#
# Settings (environment overrides):
#   EXP_BOOST=keep|0|1   CPU boost during experiments (default: keep current value, which is recorded)
set -euo pipefail

STATE_FILE="${XDG_RUNTIME_DIR:-/tmp}/qos-lab-experiment-mode.state"
CPUFREQ=/sys/devices/system/cpu/cpufreq
EXP_BOOST="${EXP_BOOST:-keep}"

# Periodic background jobs that wake up on their own; stopped (not disabled) during experiments.
TIMERS=(apt-daily.timer apt-daily-upgrade.timer man-db.timer anacron.timer
        dpkg-db-backup.timer logrotate.timer e2scrub_all.timer fstrim.timer)

governors() { sort -u /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor | paste -sd, -; }
epp()       { cat /sys/devices/system/cpu/cpu0/cpufreq/energy_performance_preference 2>/dev/null || echo n/a; }
boost()     { cat "${CPUFREQ}/boost" 2>/dev/null || echo n/a; }
active_timers() {
  local t out=()
  for t in "${TIMERS[@]}"; do systemctl is-active --quiet "$t" && out+=("$t"); done
  echo "${out[*]:-}"
}
inhibitor_alive() { [[ -n "${INHIBIT_PID:-}" ]] && kill -0 "${INHIBIT_PID}" 2>/dev/null; }
# shellcheck source=/dev/null
load_state() { [[ -f "${STATE_FILE}" ]] && source "${STATE_FILE}"; }

set_governor() {
  echo "$1" | sudo tee /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor >/dev/null
}

cmd_on() {
  if [[ -f "${STATE_FILE}" ]]; then
    echo "already on (state file ${STATE_FILE}); run '$0 off' first" >&2
    exit 1
  fi
  local gov; gov="$(governors)"
  if [[ "${gov}" == *,* ]]; then
    echo "CPUs have mixed governors (${gov}); set one governor first" >&2
    exit 1
  fi
  local cur_epp cur_boost cur_timers
  cur_epp="$(epp)"; cur_boost="$(boost)"; cur_timers="$(active_timers)"

  sudo -v   # ask for the password once, up front

  # Sleep/idle inhibitor lives as long as this background process.
  systemd-inhibit --what=sleep:idle --who=qos-lab --why="experiment mode" --mode=block \
    sleep infinity >/dev/null 2>&1 &
  local inhibit_pid=$!

  {
    echo "OLD_GOVERNOR=${gov}"
    echo "OLD_EPP=${cur_epp}"
    echo "OLD_BOOST=${cur_boost}"
    echo "OLD_TIMERS=\"${cur_timers}\""
    echo "INHIBIT_PID=${inhibit_pid}"
    echo "ON_SINCE=$(date --iso-8601=seconds)"
  } > "${STATE_FILE}"

  set_governor performance
  case "${EXP_BOOST}" in
    0|1) echo "${EXP_BOOST}" | sudo tee "${CPUFREQ}/boost" >/dev/null ;;
    keep) ;;
    *) echo "EXP_BOOST must be keep, 0 or 1" >&2 ;;
  esac
  # shellcheck disable=SC2086
  [[ -n "${cur_timers}" ]] && sudo systemctl stop ${cur_timers}

  echo "experiment mode ON"
  cmd_status || true
}

cmd_off() {
  if ! load_state; then
    echo "not on (no state file ${STATE_FILE})" >&2
    exit 1
  fi
  sudo -v
  set_governor "${OLD_GOVERNOR}"
  if [[ "${OLD_EPP}" != n/a && "${OLD_GOVERNOR}" != performance ]]; then
    echo "${OLD_EPP}" | sudo tee /sys/devices/system/cpu/cpu*/cpufreq/energy_performance_preference >/dev/null || true
  fi
  [[ "${OLD_BOOST}" != n/a ]] && echo "${OLD_BOOST}" | sudo tee "${CPUFREQ}/boost" >/dev/null
  # shellcheck disable=SC2086
  [[ -n "${OLD_TIMERS}" ]] && sudo systemctl start ${OLD_TIMERS}
  inhibitor_alive && kill "${INHIBIT_PID}"
  rm -f "${STATE_FILE}"
  echo "experiment mode OFF (restored governor=${OLD_GOVERNOR} boost=${OLD_BOOST})"
}

cmd_status() {
  load_state || true
  local gov timers ok=0
  gov="$(governors)"; timers="$(active_timers)"
  echo "state_file:     $([[ -f "${STATE_FILE}" ]] && echo "present (on since ${ON_SINCE:-?})" || echo absent)"
  echo "governor:       ${gov}"
  echo "epp:            $(epp)"
  echo "boost:          $(boost)"
  echo "active timers:  ${timers:-none}"
  echo "sleep inhibit:  $(inhibitor_alive && echo "active (pid ${INHIBIT_PID})" || echo none)"
  echo "qemu VMs:       $(pgrep -a qemu-system | grep -o '\-name [^ ]*' | cut -d' ' -f2 | paste -sd' ' - || true)"
  [[ "${gov}" == performance ]] || ok=1
  [[ -z "${timers}" ]] || ok=1
  inhibitor_alive || ok=1
  return "${ok}"
}

cmd_json() {
  load_state || true
  local mode=normal
  cmd_status >/dev/null 2>&1 && mode=experiment
  printf '{"mode": "%s", "governor": "%s", "epp": "%s", "boost": "%s", "active_timers": "%s", "on_since": "%s"}\n' \
    "${mode}" "$(governors)" "$(epp)" "$(boost)" "$(active_timers)" "${ON_SINCE:-}"
}

case "${1:-status}" in
  on) cmd_on ;;
  off) cmd_off ;;
  status) cmd_status ;;
  json) cmd_json ;;
  *) echo "usage: $0 on|off|status|json" >&2; exit 2 ;;
esac
