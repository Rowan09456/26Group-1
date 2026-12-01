
import serial
import serial.tools.list_ports
import matplotlib.pyplot as plt
import numpy as np
import csv
from datetime import datetime

# ========================================
# TEST CONFIGURATION
# ========================================

EXPECTED_FREQUENCY = 60.0
EXPECTED_PHASE = 120.0
EXPECTED_SAMPLES = 1000

FREQUENCY_TOLERANCE = 0.5
PHASE_TOLERANCE = 5.0

BAUD_RATE = 115200

PHASE_NAMES = ["A", "B", "C"]
COLORS = ["red", "blue", "green"]

# ========================================
# SELECT SERIAL PORT
# ========================================

ports = list(serial.tools.list_ports.comports())

print("\n========================================")
print(" GROUP 1 - THREE-PHASE WAVEFORM TEST")
print("========================================")

if not ports:
    print("No serial ports found.")
    raise SystemExit

print("\nAvailable COM ports:")

for i, port in enumerate(ports):
    print(f"{i + 1}. {port.device} - {port.description}")

selection = int(input("\nSelect your Pico COM port: ")) - 1

if not 0 <= selection < len(ports):
    print("Invalid port selection.")
    raise SystemExit

PORT = ports[selection].device

# ========================================
# DATA STORAGE
# ========================================

timestamps = [[], [], []]
adc_values = [[], [], []]
voltages = [[], [], []]

capturing = False

print(f"\nConnecting to {PORT}...")
print("Press START on the motor controller.")
print("Waiting for motor to reach 60 Hz...")
print("Waiting for three-phase waveform data...\n")

# ========================================
# RECEIVE SERIAL DATA
# ========================================

try:

    with serial.Serial(
        PORT,
        BAUD_RATE,
        timeout=1
    ) as ser:

        while True:

            line = ser.readline().decode(
                "utf-8",
                errors="ignore"
            ).strip()

            if line == "WAVEFORM_START":

                timestamps = [[], [], []]
                adc_values = [[], [], []]
                voltages = [[], [], []]

                capturing = True

                print("Receiving three-phase samples...")

                continue

            if line == "WAVEFORM_END" and capturing:

                print("Waveform capture complete!")

                break

            if capturing:

                try:

                    parts = line.split(",")

                    if len(parts) != 9:
                        continue

                    row = []

                    for phase in range(3):

                        index = phase * 3

                        timestamp = int(parts[index])
                        adc = int(parts[index + 1])
                        voltage = float(parts[index + 2])

                        if not 0 <= adc <= 4095:
                            raise ValueError

                        if not np.isfinite(voltage):
                            raise ValueError

                        if not 0 <= voltage <= 3.3:
                            raise ValueError

                        row.append(
                            (timestamp, adc, voltage)
                        )

                    for phase in range(3):

                        timestamp, adc, voltage = row[phase]

                        timestamps[phase].append(timestamp)
                        adc_values[phase].append(adc)
                        voltages[phase].append(voltage)

                except ValueError:
                    continue

except serial.SerialException as error:

    print(f"Serial connection error: {error}")

    raise SystemExit

except KeyboardInterrupt:

    print("\nCapture cancelled.")

    raise SystemExit

# ========================================
# VALIDATE CAPTURE
# ========================================

sample_count = len(voltages[0])

if sample_count != EXPECTED_SAMPLES:

    print(
        f"Incomplete capture: "
        f"{sample_count}/{EXPECTED_SAMPLES}"
    )

    print("Please repeat the test.")

    raise SystemExit

# ========================================
# COMMON TIME REFERENCE
# ========================================

reference_time = min(
    timestamps[0][0],
    timestamps[1][0],
    timestamps[2][0]
)

time_s = []
time_ms = []

for phase in range(3):

    t = (
        np.array(timestamps[phase], dtype=float)
        - reference_time
    ) / 1_000_000

    if np.any(np.diff(t) <= 0):

        print("Invalid sample timestamps.")

        raise SystemExit

    time_s.append(t)
    time_ms.append(t * 1000)

    voltages[phase] = np.array(
        voltages[phase],
        dtype=float
    )

# ========================================
# LEAST-SQUARES SINE WAVE FIT
# ========================================

def fit_sine(t, voltage, frequency):

    omega = 2 * np.pi * frequency

    matrix = np.column_stack((
        np.sin(omega * t),
        np.cos(omega * t),
        np.ones(len(t))
    ))

    coefficients = np.linalg.lstsq(
        matrix,
        voltage,
        rcond=None
    )[0]

    fitted = matrix @ coefficients

    error = np.mean(
        (voltage - fitted) ** 2
    )

    amplitude = np.hypot(
        coefficients[0],
        coefficients[1]
    )

    phase_angle = np.degrees(
        np.arctan2(
            coefficients[1],
            coefficients[0]
        )
    )

    dc_offset = coefficients[2]

    return (
        error,
        amplitude,
        phase_angle,
        dc_offset,
        fitted
    )

# ========================================
# FIND ACTUAL FREQUENCY
# ========================================

def estimate_frequency(t, voltage):

    best_frequency = 60.0
    best_error = float("inf")

    # Broad frequency search
    for frequency in np.arange(40, 80.01, 0.1):

        result = fit_sine(
            t,
            voltage,
            frequency
        )

        if result[0] < best_error:

            best_error = result[0]
            best_frequency = frequency

    # Fine frequency search
    center = best_frequency

    for frequency in np.arange(
        center - 0.1,
        center + 0.101,
        0.001
    ):

        result = fit_sine(
            t,
            voltage,
            frequency
        )

        if result[0] < best_error:

            best_error = result[0]
            best_frequency = frequency

    return best_frequency

# ========================================
# ANALYZE ALL THREE PHASES
# ========================================

frequencies = []
sample_rates = []

for phase in range(3):

    frequency = estimate_frequency(
        time_s[phase],
        voltages[phase]
    )

    frequencies.append(frequency)

    sample_rate = 1 / np.mean(
        np.diff(time_s[phase])
    )

    sample_rates.append(sample_rate)

# Use a common frequency for phase comparison
common_frequency = np.mean(frequencies)

phase_angles = []
amplitudes = []
dc_offsets = []
fitted_signals = []
fit_errors = []

for phase in range(3):

    result = fit_sine(
        time_s[phase],
        voltages[phase],
        common_frequency
    )

    fit_errors.append(result[0])
    amplitudes.append(result[1])
    phase_angles.append(result[2])
    dc_offsets.append(result[3])
    fitted_signals.append(result[4])

# ========================================
# PHASE DIFFERENCE CALCULATIONS
# ========================================

def wrap_angle(angle):

    return (angle + 180) % 360 - 180

phase_ab = wrap_angle(
    phase_angles[1] - phase_angles[0]
)

phase_bc = wrap_angle(
    phase_angles[2] - phase_angles[1]
)

phase_ca = wrap_angle(
    phase_angles[0] - phase_angles[2]
)

phase_offsets = [
    phase_ab,
    phase_bc,
    phase_ca
]

# ========================================
# DETERMINE PHASE SEQUENCE
# ========================================

signal_valid = all(
    amplitude > 0.05
    for amplitude in amplitudes
)

frequency_valid = all(
    abs(f - EXPECTED_FREQUENCY)
    <= FREQUENCY_TOLERANCE
    for f in frequencies
)

if not signal_valid or not frequency_valid:

    sequence = "UNDETERMINED"

elif all(
    abs(angle + 120) <= PHASE_TOLERANCE
    for angle in phase_offsets
):

    sequence = "ABC - FORWARD"

elif all(
    abs(angle - 120) <= PHASE_TOLERANCE
    for angle in phase_offsets
):

    sequence = "ACB - REVERSE"

else:

    sequence = "INVALID PHASE SEPARATION"

# ========================================
# PRINT TEST RESULTS
# ========================================

print("\n========================================")
print(" THREE-PHASE WAVEFORM TEST RESULTS")
print("========================================")

print(f"Samples per phase: {sample_count}")
print(f"Total samples: {sample_count * 3}")

for phase in range(3):

    voltage = voltages[phase]

    frequency_error = (
        abs(frequencies[phase] - EXPECTED_FREQUENCY)
        / EXPECTED_FREQUENCY
    ) * 100

    print(f"\n--------- PHASE {PHASE_NAMES[phase]} ---------")

    print(f"Frequency: {frequencies[phase]:.4f} Hz")
    print(f"Frequency error: {frequency_error:.4f}%")
    print(f"Sample rate: {sample_rates[phase]:.2f} Hz")

    print(f"Maximum voltage: {np.max(voltage):.3f} V")
    print(f"Minimum voltage: {np.min(voltage):.3f} V")
    print(f"Peak-to-peak: {np.ptp(voltage):.3f} V")
    print(f"DC offset: {dc_offsets[phase]:.3f} V")
    print(f"Fitted amplitude: {amplitudes[phase]:.3f} V")
    print(f"Fit RMS error: {np.sqrt(fit_errors[phase]):.4f} V")

print("\n--------- PHASE RELATIONSHIPS ---------")

for name, angle in zip(
    ["A to B", "B to C", "C to A"],
    phase_offsets
):

    separation = abs(angle)

    phase_error = abs(
        separation - EXPECTED_PHASE
    )

    time_offset = (
        separation / 360
    ) / common_frequency * 1000

    status = (
        "PASS"
        if phase_error <= PHASE_TOLERANCE
        and signal_valid
        and frequency_valid
        else "FAIL"
    )

    print(
        f"{name}: {angle:+.2f} degrees | "
        f"Separation: {separation:.2f} degrees"
    )

    print(
        f"Time separation: {time_offset:.3f} ms | "
        f"Error: {phase_error:.2f} degrees | {status}"
    )

print(f"\nPhase sequence: {sequence}")

print(
    "Frequency test:",
    "PASS" if frequency_valid else "FAIL"
)

print("========================================")

# ========================================
# SAVE CSV DATA
# ========================================

stamp = datetime.now().strftime(
    "%Y%m%d_%H%M%S"
)

csv_filename = f"three_phase_{stamp}.csv"
image_filename = f"three_phase_{stamp}.png"
report_filename = f"three_phase_{stamp}_report.txt"

with open(csv_filename, "w", newline="") as file:

    writer = csv.writer(file)

    writer.writerow([
        "Time_A_ms", "ADC_A", "Voltage_A",
        "Time_B_ms", "ADC_B", "Voltage_B",
        "Time_C_ms", "ADC_C", "Voltage_C"
    ])

    for i in range(sample_count):

        writer.writerow([
            time_ms[0][i],
            adc_values[0][i],
            voltages[0][i],

            time_ms[1][i],
            adc_values[1][i],
            voltages[1][i],

            time_ms[2][i],
            adc_values[2][i],
            voltages[2][i]
        ])

# ========================================
# SAVE TEST REPORT
# ========================================

with open(report_filename, "w") as file:

    file.write("GROUP 1 MOTOR CONTROLLER\n")
    file.write("THREE-PHASE VALIDATION\n\n")

    file.write(f"Samples per phase: {sample_count}\n")

    for phase in range(3):

        file.write(
            f"Phase {PHASE_NAMES[phase]}: "
            f"{frequencies[phase]:.4f} Hz\n"
        )

    file.write(f"\nA-B: {phase_ab:+.2f} degrees\n")
    file.write(f"B-C: {phase_bc:+.2f} degrees\n")
    file.write(f"C-A: {phase_ca:+.2f} degrees\n")

    file.write(f"\nPhase sequence: {sequence}\n")

# ========================================
# PLOT MEASURED THREE-PHASE WAVEFORMS
# ========================================

fig, axes = plt.subplots(
    2,
    1,
    figsize=(14, 9)
)

for phase in range(3):

    label = (
        f"Phase {PHASE_NAMES[phase]} "
        f"({frequencies[phase]:.3f} Hz)"
    )

    # Full waveform capture
    axes[0].plot(
        time_ms[phase],
        voltages[phase],
        color=COLORS[phase],
        linewidth=1.3,
        label=label
    )

    # Zoomed waveform
    axes[1].plot(
        time_ms[phase],
        voltages[phase],
        color=COLORS[phase],
        linewidth=1.8,
        label=label
    )

axes[0].set_title(
    "Full Three-Phase Waveform Capture"
)

axes[1].set_title(
    "Phase Offset Verification - Zoomed View"
)

axes[1].set_xlim(0, 50)

for ax in axes:

    ax.set_xlabel("Time (ms)")
    ax.set_ylabel("Voltage (V)")
    ax.set_ylim(0, 3.3)
    ax.grid(True, alpha=0.3)
    ax.legend(loc="upper right")

fig.suptitle(
    "Group 1 Motor Controller\n"
    f"Phase Sequence: {sequence}\n"
    f"A-B: {phase_ab:+.2f}° | "
    f"B-C: {phase_bc:+.2f}° | "
    f"C-A: {phase_ca:+.2f}°",
    fontsize=15,
    fontweight="bold"
)

plt.tight_layout()

plt.savefig(
    image_filename,
    dpi=300,
    bbox_inches="tight"
)

print(f"\nCSV saved: {csv_filename}")
print(f"Graph saved: {image_filename}")
print(f"Report saved: {report_filename}")

plt.show()
