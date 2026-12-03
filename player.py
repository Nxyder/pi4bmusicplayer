#!/usr/bin/env python3
import subprocess
import time
import logging

# Configuratie
MAC_ADDRESS = "41:42:05:0F:75:06"
AUDIO_URL = "https://cdn.jsdelivr.net/gh/nxyder/schoolshi/Tame%20Impala%20-%20Loser.mp3"
VOLUME = 0.15  # 15% volume (veilig voor je oren)
CHECK_INTERVAL = 5  # Seconden tussen scans

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s"
)

def run_cmd(cmd):
    return subprocess.run(cmd, shell=True, capture_output=True, text=True)

def is_connected():
    res = run_cmd(f"bluetoothctl info {MAC_ADDRESS}")
    return "Connected: yes" in res.stdout

def connect_device():
    logging.info(f"Proberen te verbinden met {MAC_ADDRESS}...")
    run_cmd("bluetoothctl power on")
    run_cmd(f"bluetoothctl trust {MAC_ADDRESS}")
    res = run_cmd(f"bluetoothctl connect {MAC_ADDRESS}")
    return "Connection successful" in res.stdout or is_connected()

def set_safe_volume():
    # Werkt op zowel PipeWire (Bookworm) als PulseAudio (Bullseye)
    run_cmd(f"wpctl set-volume @DEFAULT_AUDIO_SINK@ {VOLUME}")
    run_cmd(f"pactl set-sink-volume @DEFAULT_SINK@ {int(VOLUME * 100)}%")

def play_audio():
    logging.info("Verbonden! Volume instellen en audio streamen...")
    time.sleep(2)  # Korte pauze zodat Bluetooth audio-profiel (A2DP) actief is
    set_safe_volume()
    
    # Streamt direct de MP3 met de werkende PulseAudio- en buffer-instellingen
    cmd = [
        "mpg123",
        "-q",
        "-o", "pulse",
        "-b", "1024",
        "-r", "44100",
        "--stereo",
        "-f", "12000",
        AUDIO_URL
    ]
    player = subprocess.Popen(cmd)
    
    while player.poll() is None:
        if not is_connected():
            logging.warning("Koptelefoon losgekoppeld. Afspelen gestopt.")
            player.terminate()
            return
        time.sleep(1)
    
    logging.info("Nummer afgelopen.")

def main():
    logging.info("Autonome Bluetooth Audio Player gestart.")
    already_played_this_session = False

    while True:
        if is_connected():
            if not already_played_this_session:
                play_audio()
                already_played_this_session = True
        else:
            already_played_this_session = False
            if connect_device():
                play_audio()
                already_played_this_session = True
        
        time.sleep(CHECK_INTERVAL)

if __name__ == "__main__":
    main()
