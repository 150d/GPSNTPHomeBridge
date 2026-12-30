#!/bin/bash

# GPS Monitoring Service
# Collects GPS data and generates JSON files

WORK_DIR="/opt/ntphomebridge"
NTP_CONFIG_DIR="/etc/ntphomebridge"

ENV_FILE="$NTP_CONFIG_DIR/bridge.env"
if [ -f "$ENV_FILE" ]; then
  # shellcheck source=/dev/null
  . "$ENV_FILE"
else
  WEB_ROOT="/var/www/html"
fi

GPS_ERROR='{"error":"GPS not responding","satellites":[]}'

# Publish a file to the web root atomically: write to a temp file on the same
# filesystem, then rename. A plain cp truncates the target first, so a client
# polling the endpoint can read a half-written or empty file.
publish() {
    local src="$1" dest="$2" tmp="${2}.tmp"
    if cp "$src" "$tmp" 2>/dev/null; then
        mv -f "$tmp" "$dest" 2>/dev/null || rm -f "$tmp"
    fi
}

while true; do
    # Talk to gpsd directly instead of via gpspipe (which needs gpsd-clients
    # and its GTK/matplotlib dependencies). Same output as "gpspipe -w".
    # gpsd sends several SKY reports per cycle, and some carry only DOPs and
    # counts with no satellites array. With NMEA receivers the list also grows
    # within a cycle, one constellation at a time, so the first report is
    # incomplete. Read for the whole timeout and keep the longest list (the
    # newest one if equal). -R with fromjson? skips the line cut by the timeout.
    if timeout 10 bash -c '
                exec 3<>/dev/tcp/127.0.0.1/2947
                printf "%s\n" "?WATCH={\"enable\":true,\"json\":true}" >&3
                cat <&3
            ' 2>/dev/null \
            | jq -cnR 'reduce (inputs | fromjson? | select(.class == "SKY" and (.satellites | length) > 0)) as $sky
                (null; if ($sky.satellites | length) >= (.satellites | length) then $sky else . end)
                | select(. != null)' \
                > "${WORK_DIR}/gps.json.tmp" 2>/dev/null \
            && [ -s "${WORK_DIR}/gps.json.tmp" ]; then
        mv -f "${WORK_DIR}/gps.json.tmp" "${WORK_DIR}/gps.json"
    else
        rm -f "${WORK_DIR}/gps.json.tmp"
        echo "$GPS_ERROR" > "${WORK_DIR}/gps.json"
    fi

    # Process GPS data with Python script
    if ! python3 "${WORK_DIR}/gps_sensor.py" > "${WORK_DIR}/gps_processed.json" 2>/dev/null || [ ! -s "${WORK_DIR}/gps_processed.json" ]; then
        cp "${WORK_DIR}/gps.json" "${WORK_DIR}/gps_processed.json" 2>/dev/null || echo "$GPS_ERROR" > "${WORK_DIR}/gps_processed.json"
    fi

    # Publish to web root
    publish "${WORK_DIR}/gps_processed.json" "${WEB_ROOT}/gps.json"

    # Collecting takes 10 seconds, so this gives a new result every 15 seconds
    sleep 5
done
