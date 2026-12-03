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
AUDIO_URL = "https://cdn.jsdelivr.net/gh/nxyder/schoolshi/Tame%20Impala%20-%20Loser.mp3"
VOLUME = 0.15       # 15% systeemvolume voor muziek
BEEP_VOLUME = 0.10  # 10% volume voor de beep
CHECK_INTERVAL = 5  # Seconden tussen scans

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s"
)

def run_cmd(cmd):
    return subprocess.run(cmd, shell=True, capture_output=True, text=True)

def force_high_quality_a2dp():
    """Dwingt de Bluetooth-koptelefoon naar het hoge kwaliteit A2DP-profiel (geen slechte belkwaliteit)"""
    card_mac = MAC_ADDRESS.replace(":", "_")
    card_name = f"bluez_card.{card_mac}"
    
    # Probeert zowel standaard A2DP als AAC/SBC voor PulseAudio en PipeWire
    for profile in ["a2dp-sink", "a2dp-sink-aac", "a2dp-sink-sbc", "a2dp_sink"]:
        res = run_cmd(f"pactl set-card-profile {card_name} {profile}")
        if res.returncode == 0:
            logging.info(f"Audio-profiel geforceerd naar hoge kwaliteit: {profile}")
            break

    # Zorg dat de A2DP-sink ook echt het standaard uitvoerapparaat is
    run_cmd(f"pactl set-default-sink bluez_output.{card_mac}.1")
    run_cmd(f"pactl set-default-sink bluez_sink.{card_mac}.a2dp_sink")

def play_system_beep():
    """Genereert en streamt een zachte 800Hz beep direct naar PulseAudio (44.1kHz stereo zodat A2DP actief blijft)"""
    sample_rate = 44100
    duration = 0.15
    freq = 800.0
    n_samples = int(sample_rate * duration)

    samples = bytearray()
    for i in range(n_samples):
        envelope = 1.0 - (i / n_samples)
        val = int(32767.0 * BEEP_VOLUME * envelope * math.sin(2.0 * math.pi * freq * i / sample_rate))
        # Stereo (links + rechts) zodat PulseAudio niet omschakelt naar mono bel-profiel
        packed = struct.pack("<hh", val, val)
        samples.extend(packed)

    try:
        p = subprocess.Popen(
            ["paplay", "--raw", "--channels=2", "--rate=44100", "--format=s16le"],
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL
        )
        p.communicate(input=samples)
    except Exception as e:
        logging.error(f"Kon beep niet afspelen: {e}")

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
                                logging.info("Pause/Resume ingedrukt -> Systeembeep (10%)!")
                                play_system_beep()
                except OSError:
                    logging.warning("Input-apparaat losgekoppeld.")
        time.sleep(2)

def play_audio():
    logging.info("Verbonden! Hoge kwaliteit (A2DP) en volume instellen...")
    time.sleep(2)
    force_high_quality_a2dp()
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
