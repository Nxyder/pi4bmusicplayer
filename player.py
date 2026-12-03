#!/usr/bin/env python3
import subprocess
import time
import logging
import threading
import struct
import math
import evdev

# Configuratie
MAC_ADDRESS = "41:42:05:0F:75:06"
AUDIO_URL = "https://cdn.jsdelivr.net/gh/nxyder/schoolshi/Jann - Gladiator (Official Video).mp3"
VOLUME = 0.15       # 15% volume (veilig voor je oren)
BEEP_VOLUME = 0.10  # 10% volume voor de beep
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

def play_system_beep():
    """Genereert en streamt een zachte 800Hz stereo beep zonder bestand en zonder profielwissel"""
    sample_rate = 44100
    duration = 0.15
    freq = 800.0
    n_samples = int(sample_rate * duration)

    samples = bytearray()
    for i in range(n_samples):
        envelope = 1.0 - (i / n_samples)
        val = int(32767.0 * BEEP_VOLUME * envelope * math.sin(2.0 * math.pi * freq * i / sample_rate))
        # Stereo 44.1kHz zodat PulseAudio exact in hetzelfde A2DP-profiel blijft
        samples.extend(struct.pack("<hh", val, val))

    try:
        p = subprocess.Popen(
            [
                "paplay",
                "--raw",
                "--channels=2",
                "--rate=44100",
                "--format=s16le",
                "--property=media.role=music"
            ],
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL
        )
        p.communicate(input=samples)
    except Exception as e:
        logging.error(f"Kon beep niet afspelen: {e}")

def find_headset_input():
    """Zoekt het AVRCP input-apparaat van de verbonden koptelefoon"""
    for path in evdev.list_devices():
        try:
            dev = evdev.InputDevice(path)
            caps = dev.capabilities()
            if evdev.ecodes.EV_KEY in caps:
                keys = caps[evdev.ecodes.EV_KEY]
                if any(k in keys for k in [
                    evdev.ecodes.KEY_PLAYCD,
                    evdev.ecodes.KEY_PAUSECD,
                    evdev.ecodes.KEY_PLAYPAUSE
                ]):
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
                                logging.info("Pause/Resume ingedrukt -> Zachte beep (10%)!")
                                play_system_beep()
                except OSError:
                    logging.warning("Input-apparaat losgekoppeld.")
        time.sleep(2)

def play_audio():
    logging.info("Verbonden! Volume instellen en audio streamen...")
    time.sleep(2)  # Korte pauze zodat Bluetooth audio-profiel (A2DP) actief is
    set_safe_volume()
    
    # Streamt direct de MP3 met aangepaste buffer en verlaagde versterking tegen clipping
    cmd = [
        "mpg123",
        "-q",
        "-o", "pulse",
        "-b", "2048",       # Grotere buffer tegen haperingen
        "-r", "44100",
        "--stereo",
        "-f", "8000",       # Verlaagd van 12000 naar 8000 om vervorming/bas-oversturing te verminderen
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
