"""Compare the board to the STM32F446 UFBGA144 pinout and the keyboard's supply circuit."""
import csv
from hashlib import sha256
from pathlib import Path

PINOUT = Path(__file__).with_name("stm32f446-ufbga144.csv")
PINOUT_SOURCE = ("https://github.com/STMicroelectronics/STM32_open_pin_data/blob/"
                 "45c04599e2e0a788c5ed9b6218dc5a28a36041f7/mcu/STM32F446Z%28C-E%29Jx.xml")

FIXED_NETS = {
    "VSS": "GND", "VSSA": "GND", "VREF-": "GND", "BYPASS_REG": "GND",
    "VDD": "3V3", "VDDUSB": "3V3", "PDR_ON": "3V3", "VBAT": "3V3",
    "VDDA": "3V3_A", "VREF+": "3V3_A", "VCAP_1": "VCAP1", "VCAP_2": "VCAP2",
    "NRST": "NRST", "BOOT0": "BOOT0", "PH0-OSC_IN": "HSE_IN", "PH1-OSC_OUT": "HSE_OUT",
    "PA9": "USB_VBUS_SENSE", "PA11": "USB_DN", "PA12": "USB_DP",
    "PA13": "SWDIO", "PA14": "SWCLK", "PC10": "BL_EN", "PC2": "CAPS_LED",
}


def no_connect_name(ref, number, function):
    return f"unconnected-({ref}-{function}-Pad{number})"


def check_controller_balls(actual, switch_map):
    with PINOUT.open(newline="") as stream:
        pinout = {row["row"] + str(i): row[str(i)] for row in csv.DictReader(stream) for i in range(1, 13)}
    if pinout.keys() != actual.keys() or len(pinout) != 144:
        raise ValueError("U1 footprint must have the complete UFBGA144 ball grid")
    expected = {ball: FIXED_NETS.get(pin, "") for ball, pin in pinout.items()}
    for switch in switch_map:
        ball = switch["ball"]
        if pinout[ball].partition("-")[0] != switch["gpio"] or expected[ball]:
            raise ValueError(f"{switch['switch']} uses the wrong U1 ball for {switch['gpio']}: {ball}")
        expected[ball] = switch["net"]
    for ball, net in expected.items():
        net = net or no_connect_name("U1", ball, pinout[ball])
        if actual[ball] != net:
            raise ValueError(f"U1 {ball} ({pinout[ball]}) requires {net or 'no connection'}, found {actual[ball]}")
    return {"ball_count": len(actual), "unused_balls": sum(not net for net in expected.values()),
            "pinout_source": PINOUT_SOURCE, "pinout_sha256": sha256(PINOUT.read_bytes()).hexdigest()}


def check_controller_support(parts):
    # These are nonpolar two-terminal parts. Either footprint rotation is electrically valid.
    passives = {
        "FB1": ("BLM15AG601SN1D", "3V3", "3V3_A"), "R4": ("10k", "BOOT0", "GND"),
        "R5": ("4.7k", "VBUS", "USB_VBUS_SENSE"), "R6": ("10k", "USB_VBUS_SENSE", "GND"),
        "C1": ("2.2uF", "VBUS", "GND"), "C2": ("4.7uF", "3V3", "GND"),
        "C4": ("2.2uF", "VCAP1", "GND"), "C5": ("2.2uF", "VCAP2", "GND"),
        "C6": ("100nF", "3V3", "GND"), "C7": ("1uF", "3V3", "GND"),
        "C8": ("100nF", "3V3_A", "GND"), "C9": ("1uF", "3V3_A", "GND"),
        "C10": ("4.7uF", "3V3", "GND"), "C26": ("100nF", "NRST", "GND"),
        "C27": ("15pF", "HSE_IN", "GND"), "C28": ("15pF", "HSE_OUT", "GND"),
    }
    passives.update({f"C{i}": ("100nF", "3V3", "GND") for i in range(11, 23)})
    for ref, (value, first, second) in passives.items():
        part = parts[ref]
        actual_value = part.GetValue().replace(" ", "").replace("µ", "u")
        if actual_value != value or sorted(p.GetNetname() for p in part.Pads()) != sorted([first, second]):
            raise ValueError(f"{ref} must be {value} between {first} and {second}")
    for ref, (mpn, pins) in {
        "U3": ("TLV75533PDBVR", ["VBUS", "GND", "VBUS", no_connect_name("U3", "4", "NC"), "3V3"]),
        "Y1": ("ABM8-272-T3", ["HSE_IN", "GND", "HSE_OUT", "GND"]),
    }.items():
        part = parts[ref]
        if part.GetValue() != mpn or {p.GetNumber(): p.GetNetname() for p in part.Pads()} != {
                str(i): net for i, net in enumerate(pins, 1)}:
            raise ValueError(f"{ref} {mpn} pin assignment differs")
    return len(passives) + 2
