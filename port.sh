#!/bin/sh
# Print the radio's serial port name once exactly one exists (polls 30 s): /dev/cu.usbmodem* on macOS,
# /dev/ttyACM* on Linux (untested). macOS lists cu. and tty. twins, so dmrconf autodetect refuses;
# this picks the cu. one. "port.sh settle": after every dmrconf session the port drops and
# re-enumerates, so first wait (up to 15 s) for it to go, then for it to come back.
ports() { ls -d /dev/cu.usbmodem* /dev/ttyACM* 2>/dev/null; }
if [ "${1:-}" = settle ]; then
  i=0; while [ -n "$(ports)" ] && [ $i -lt 15 ]; do sleep 1; i=$((i + 1)); done
fi
i=0
while [ $i -lt 30 ]; do
  n=$(ports | wc -l | tr -d ' ')
  [ "$n" -eq 1 ] && { basename "$(ports)"; exit 0; }
  [ "$n" -gt 1 ] && { echo "port.sh: more than one radio port: $(ports | tr '\n' ' ')" >&2; exit 1; }
  sleep 1; i=$((i + 1))
done
echo "port.sh: no /dev/cu.usbmodem* or /dev/ttyACM* after 30 s (radio on and plugged in?)" >&2
exit 1
