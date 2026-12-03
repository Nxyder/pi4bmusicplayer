#!/usr/bin/env python3
import subprocess
import time
import logging
import threading
import wave
import struct
import math
import os
import evdev

# Configuratie
MAC_ADDRESS = "41:42:05:0F:75:06"
AUDIO_URL = "https://jsdelivr.net"
VOLUME = 0.15       # 15% systeemvolume voor muziek
BEEP_VOLUME = 0.05  # 5% volume voor de beep (0.05 van max PulseAudio volume)
CHECK_INTERVAL = 5  # Seconden tussen scans
BEEP_FILE = "/tmp/headset_beep.wav"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s"
)

def generate_beep_wav():
    """Maakt een korte, zachte 800Hz beep van 0.15 sec in /tmp/"""
    if os.path.exists(BEEP_FILE):
        return
    sample_rate = 44100
    duration = 0.15
    freq = 800.0
    n_samples = int(sample_rate * duration)
    
    with wave.open(BEEP_FILE, "w") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(sample_rate)
        for i in range(n_samples):
            # Fade-out zodat de beep niet 'klikt'
            envelope = 1.0 - (i / n_samples)
            value = int(32767.0 * 0.5 * envelope * math.sin(2.0 * math.pi * freq * i / sample_rate))
            wav_file.writeframes(struct.pack("<h", value))

def play_soft_beep():
    """Speelt de beep af op 5% volume via PulseAudio"""
    pa_vol = int(65536 * BEEP_VOLUME)
    subprocess.Popen(
        ["paplay", f"--volume={pa_vol}", BEEP_FILE],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL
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
    run_cmd(f"wpctl set-volume @DEFAULT_AUDIO_SINK@ {VOLUME}")
    run_cmd(f"pactl set-sink-volume @DEFAULT_SINK@ {int(VOLUME * 100)}%")

def find_headset_input():
    """Zoekt het AVRCP input-apparaat van de verbonden koptelefoon"""
    for path in evdev.list_devices():
        try:
            dev = evdev.InputDevice(path)
            caps = dev.capabilities()
            if evdev.ecodes.EV_KEY in caps:
                keys = caps[evdev.ecodes.EV_KEY]
                # Check of het apparaat media-toetsen (Play/Pause) ondersteunt
                if any(k in keys for k in [evdev.ecodes.KEY_PLAYCD, evdev.ecodes.KEY_PAUSECD, evdev.ecodes.KEY_PLAYPAUSE]):
                    return dev
        except Exception:
            continue
    return None

def button_listener():
    """Luistert op de achtergrond naar Play/Pause op de headset"""
    while True:
        if is_connected():
            dev = find_headset_input()
            if dev:
                logging.info(f"Luisteren naar knoppen op: {dev.name}")
                try:
                    for event in dev.read_loop():
                        if event.type == evdev.ecodes.EV_KEY and event.value == 1:
                            if event.code in [
                                evdev.ecodes.KEY_PLAYCD,
                                evdev.ecodes.KEY_PAUSECD,
                                evdev.ecodes.KEY_PLAYPAUSE
                            ]:
                                logging.info("Pause/Resume ingedrukt -> Zachte beep!")
                                play_soft_beep()
                except OSError:
                    logging.warning("Input-apparaat losgekoppeld.")
        time.sleep(2)

def play_audio():
    logging.info("Verbonden! Volume instellen en audio streamen...")
    time.sleep(2)
    set_safe_volume()
    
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
    generate_beep_wav()

    # Start de knoppen-luisteraar op de achtergrond
    listener_thread = threading.Thread(target=button_listener, daemon=True)
    listener_thread.start()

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
