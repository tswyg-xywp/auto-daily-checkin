#!/bin/bash
# Drive a UTM VM guest window reliably from macOS.
# Coordinates are ALWAYS in the driver screenshot pixel space
# (the PNG written by `shot`), never in the Computer Use preview space.
#
# usage:
#   vmctl.sh list
#   vmctl.sh raise   <window-title-substring>
#   vmctl.sh shot    <window-title-substring> <out.png>
#   vmctl.sh click   <window-title-substring> <x> <y>
#   vmctl.sh zoom    <window-title-substring> <x1> <y1> <x2> <y2> <out.jpg>
#   vmctl.sh key     <window-title-substring> <KeyName>
#   vmctl.sh cursor
#   vmctl.sh vms                     # utmctl list: which guests are running
#   vmctl.sh open                    # launch the UTM app itself
#   vmctl.sh up      <vm> [vm...]    # boot guests, wait for each window
#   vmctl.sh start   <vm-name>       # start a stopped guest, wait for its window
#   vmctl.sh shutdown <vm-name> [--request|--force|--kill]  # graceful ACPI shutdown by default
#   vmctl.sh status  <vm-name>
#   vmctl.sh closewin <vm-name>      # close a stopped guest's window (keeps it in the VM list)
#   vmctl.sh quit                    # quit the UTM app (refuses while any guest is started)
set -euo pipefail

DRIVER=cua-driver
TMP=/tmp/vmctl.$$
trap 'rm -f "$TMP".*' EXIT

ensure_daemon() {
  if ! $DRIVER status 2>/dev/null | grep -q "daemon is running"; then
    nohup $DRIVER serve --socket "$HOME/Library/Caches/cua-driver/cua-driver.sock" >/tmp/cuad.log 2>&1 &
    disown
    sleep 2
  fi
}

win_json() {
  $DRIVER call list_windows 2>/dev/null > "$TMP.win"
}

# resolve "pid window_id" for the UTM window whose title matches $1
resolve() {
  win_json
  local out
  out=$(python3 - "$1" "$TMP.win" <<'EOF'
import json,sys
needle=sys.argv[1]
d=json.load(open(sys.argv[2]))
hits=[w for w in d.get('windows',[]) if w.get('app_name')=='UTM' and needle in (w.get('title') or '')]
if not hits:
    print("NO_WINDOW"); sys.exit(0)
w=hits[0]
print(w['pid'], w['window_id'])
EOF
)
  if [ "$out" = "NO_WINDOW" ] || [ -z "$out" ]; then
    echo "ERROR: no UTM window matching '$1'." >&2
    echo "Run: vmctl.sh list   (and /Applications/UTM.app/Contents/MacOS/utmctl list for VM status)" >&2
    exit 1
  fi
  echo "$out"
}

front_utm() { open -a UTM; sleep 0.3; }

cmd=${1:-}; shift || true
ensure_daemon

case "$cmd" in
  list)
    win_json
    python3 - "$TMP.win" <<'EOF'
import json,sys
d=json.load(open(sys.argv[1]))
for w in d.get('windows',[]):
    if w.get('app_name')=='UTM' and w.get('title'):
        b=w['bounds']
        print(f"{w['window_id']}\t{w['title']}\t{int(b['width'])}x{int(b['height'])} @({int(b['x'])},{int(b['y'])})\tonscreen={w['is_on_screen']}")
EOF
    ;;
  raise)
    TITLE=${1:?title substring}
    # AXRaise is what actually lifts a VM window above the other VM window
    osascript -e "tell application \"System Events\" to tell process \"UTM\" to perform action \"AXRaise\" of window \"$TITLE\"" >/dev/null 2>&1 || true
    front_utm
    read -r PID WID <<<"$(resolve "$TITLE")"
    echo "raised pid=$PID window_id=$WID"
    ;;
  shot)
    TITLE=${1:?title substring}; OUT=${2:?out.png}
    read -r PID WID <<<"$(resolve "$TITLE")"
    $DRIVER call get_window_state "{\"pid\":$PID,\"window_id\":$WID,\"include_screenshot\":true,\"max_depth\":1}" > "$TMP.ws" 2>&1
    python3 - "$OUT" "$TMP.ws" <<'EOF'
import json,sys,base64
d=json.load(open(sys.argv[2]))
b=d.get('screenshot_png_b64') or d.get('screenshot',{}).get('data')
if not b:
    print('NO_SCREENSHOT', list(d.keys())); sys.exit(4)
open(sys.argv[1],'wb').write(base64.b64decode(b))
print(f"{sys.argv[1]} {d.get('screenshot_width')}x{d.get('screenshot_height')} bounds={d.get('window_bounds')}")
EOF
    ;;
  click)
    TITLE=${1:?title substring}; X=${2:?x}; Y=${3:?y}; MODE=${4:-background}
    read -r PID WID <<<"$(resolve "$TITLE")"
    front_utm
    $DRIVER call click "{\"pid\":$PID,\"window_id\":$WID,\"x\":$X,\"y\":$Y,\"delivery_mode\":\"$MODE\"}"
    ;;
  zoom)
    TITLE=${1:?}; X1=${2:?}; Y1=${3:?}; X2=${4:?}; Y2=${5:?}; OUT=${6:?}
    read -r PID WID <<<"$(resolve "$TITLE")"
    $DRIVER call zoom "{\"pid\":$PID,\"window_id\":$WID,\"x1\":$X1,\"y1\":$Y1,\"x2\":$X2,\"y2\":$Y2}" > "$TMP.z" 2>&1
    python3 - "$OUT" "$TMP.z" <<'EOF'
import json,sys,base64
d=json.load(open(sys.argv[2]))
open(sys.argv[1],'wb').write(base64.b64decode(d['screenshot_png_b64']))
print(sys.argv[1], d.get('width'), d.get('height'))
EOF
    ;;
  key)
    TITLE=${1:?}; KEY=${2:?}
    read -r PID WID <<<"$(resolve "$TITLE")"
    front_utm   # keys die silently unless UTM is the macOS frontmost app
    $DRIVER call press_key "{\"pid\":$PID,\"window_id\":$WID,\"key\":\"$KEY\",\"delivery_mode\":\"foreground\"}"
    ;;
  cursor)
    $DRIVER call get_cursor_position
    ;;
  vms)
    /Applications/UTM.app/Contents/MacOS/utmctl list
    ;;
  open)
    open -a UTM
    for i in $(seq 1 15); do
      sleep 1
      if pgrep -x UTM >/dev/null; then
        echo "UTM app running (pid $(pgrep -x UTM | head -1))"
        exit 0
      fi
    done
    echo "ERROR: UTM app did not start" >&2
    exit 1
    ;;
  up)
    # boot one or more guests, then wait for every window to appear
    [ $# -ge 1 ] || { echo "usage: vmctl.sh up <vm-name> [vm-name...]" >&2; exit 1; }
    LAST_WIN=""
    for VM in "$@"; do
      ST=$(/Applications/UTM.app/Contents/MacOS/utmctl status "$VM" 2>&1)
      if [ "$ST" = "started" ]; then
        echo "$VM: already running"
      else
        echo "$VM: starting"
        /Applications/UTM.app/Contents/MacOS/utmctl start "$VM" || exit 1
      fi
      LAST_WIN="$LAST_WIN
$VM"
    done
    for VM in "$@"; do
      ok=0
      for i in $(seq 1 90); do
        sleep 2
        if win_json && grep -q "$VM" "$TMP.win"; then
          echo "$VM: window appeared after $((i*2))s"
          ok=1
          break
        fi
      done
      [ "$ok" = 1 ] || { echo "ERROR: $VM window not appeared in 180s" >&2; exit 1; }
    done
    echo "NOTE: window appeared != desktop ready. Wait for the guest desktop, then 'vmctl.sh shot' to confirm."
    ;;
  start)
    VM=${1:?vm name}
    /Applications/UTM.app/Contents/MacOS/utmctl start "$VM"
    for i in $(seq 1 60); do
      sleep 2
      if win_json && grep -q "$VM" "$TMP.win"; then
        echo "window appeared after $((i*2))s"
        exit 0
      fi
    done
    echo "ERROR: $VM window not appeared in 120s (guest may still be booting/logging in)" >&2
    exit 1
    ;;
  shutdown)
    # graceful ACPI power-down by default; --force only when the guest hangs
    VM=${1:?vm name}; MODE=${2:---request}
    /Applications/UTM.app/Contents/MacOS/utmctl stop "$VM" "$MODE"
    for i in $(seq 1 30); do
      sleep 2
      ST=$(/Applications/UTM.app/Contents/MacOS/utmctl status "$VM" 2>&1)
      if [ "$ST" != "started" ]; then
        echo "$VM status after $((i*2))s: $ST"
        exit 0
      fi
    done
    echo "ERROR: $VM still running after 60s. Re-run with --force only if the guest is hung." >&2
    exit 1
    ;;
  status)
    VM=${1:?vm name}
    /Applications/UTM.app/Contents/MacOS/utmctl status "$VM"
    ;;
  closewin)
    VM=${1:?vm name}
    ST=$(/Applications/UTM.app/Contents/MacOS/utmctl status "$VM" 2>&1)
    if [ "$ST" = "started" ]; then
      echo "ERROR: $VM is still running; run 'vmctl.sh shutdown \"$VM\"' first" >&2
      exit 1
    fi
    osascript -e "tell application \"System Events\" to tell process \"UTM\" to click (first button of window \"$VM\" whose subrole is \"AXCloseButton\")" >/dev/null
    for i in $(seq 1 10); do
      sleep 0.5
      if ! win_json || ! grep -q "$VM" "$TMP.win"; then
        echo "$VM: window closed"
        exit 0
      fi
    done
    echo "ERROR: $VM window still open after 5s" >&2
    exit 1
    ;;
  quit)
    # utmctl auto-launches the app, so bail out before touching it
    if ! pgrep -x UTM >/dev/null; then
      echo "UTM not running"
      exit 0
    fi
    RUNNING=$(/Applications/UTM.app/Contents/MacOS/utmctl list | awk 'NR>1 && $2=="started"{$1="";$2="";print}' | paste -sd, -)
    if [ -n "$RUNNING" ]; then
      echo "ERROR: still running: $RUNNING — shut them down before quitting UTM" >&2
      exit 1
    fi
    osascript -e 'tell application "UTM" to quit'
    for i in $(seq 1 20); do
      sleep 0.5
      if ! pgrep -x UTM >/dev/null; then
        echo "UTM app quit"
        exit 0
      fi
    done
    echo "ERROR: UTM still running after 10s (maybe a dialog is open)" >&2
    exit 1
    ;;
  *)
    sed -n '2,12p' "$0"
    exit 1
    ;;
esac
