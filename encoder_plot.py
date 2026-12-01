import time
from datetime import datetime
from pathlib import Path
import numpy as np
import matplotlib.pyplot as plt
import serial
from serial.tools import list_ports

PPR = 20
EXPECTED_HZ = 570.0
SAMPLES = 2000


def capture():
    ports = list(list_ports.comports())
    for i, p in enumerate(ports, 1):
        print(f'{i}: {p.device} - {p.description}')
    port = input('Enter COM port (e.g. COM3): ').strip()
    if port.isdigit() and 1 <= int(port) <= len(ports):
        port = ports[int(port)-1].device
    rows = []
    active = False
    print('Waiting for encoder capture. Start motor and allow it to reach RUNNING.')
    with serial.Serial(port, 115200, timeout=1) as ser:
        deadline = time.monotonic() + 180
        while time.monotonic() < deadline:
            line = ser.readline().decode('utf-8', errors='replace').strip()
            if line == 'ENCODER_START':
                rows = []
                active = True
            elif active and line == 'ENCODER_END':
                if len(rows) == SAMPLES:
                    return np.array(rows, dtype=float)
                print(f'Incomplete capture ({len(rows)} rows); retrying.')
                active = False
            elif active:
                try:
                    t, a, b = map(int, line.split(','))
                    if t >= 0 and a in (0, 1) and b in (0, 1):
                        rows.append((t, a, b))
                except ValueError:
                    pass
    raise RuntimeError('No complete capture within 180 seconds.')


def analyze(data, expected_direction):
    t = (data[:,0] - data[0,0]) / 1e6
    a, b = data[:,1], data[:,2]
    dt = np.diff(t)
    if np.any(dt <= 0):
        raise RuntimeError('Invalid sample timestamps.')
    def rising(x):
        return t[1:][np.diff(x) == 1]
    ra, rb = rising(a), rising(b)
    if min(len(ra), len(rb)) < 3:
        raise RuntimeError('Insufficient pulses. Check loopback wiring and motor state.')
    fa = (len(ra)-1)/(ra[-1]-ra[0])
    fb = (len(rb)-1)/(rb[-1]-rb[0])
    f = (fa+fb)/2
    period = 1/f
    offsets = np.array([((rb[np.argmin(abs(rb-x))]-x)/period+0.5)%1-0.5 for x in ra if rb[0] <= x <= rb[-1]])
    phase = np.angle(np.mean(np.exp(2j*np.pi*offsets)), deg=True)
    direction = 'CW' if phase > 0 else 'CCW'
    da, db = 100*np.sum(a[:-1]*dt)/sum(dt), 100*np.sum(b[:-1]*dt)/sum(dt)
    rpm = f*60/PPR
    # Detect invalid two-bit changes between consecutive samples.
    invalid = int(np.sum((np.diff(a)!=0)&(np.diff(b)!=0)))
    passed = (abs(fa-EXPECTED_HZ)<=EXPECTED_HZ*.02 and abs(fb-EXPECTED_HZ)<=EXPECTED_HZ*.02 and abs(abs(phase)-90)<=15 and abs(da-50)<=5 and abs(db-50)<=5 and direction==expected_direction and invalid==0)
    report = '\n'.join([
        'GROUP 1 - ROTARY ENCODER TEST',
        f'Samples per channel: {len(t)}',
        f'Mean sample rate: {1/np.mean(dt):.2f} Hz',
        f'Maximum sample interval: {max(dt)*1e6:.2f} us',
        f'Channel A: {fa:.3f} Hz', f'Channel B: {fb:.3f} Hz',
        f'B rising-edge delay relative to A: {phase:+.2f} degrees',
        f'Direction: {direction} (expected {expected_direction})',
        f'Duty cycle A: {da:.2f}%', f'Duty cycle B: {db:.2f}%',
        f'Measured simulated RPM: {rpm:.2f}',
        f'RPM error: {100*(rpm-1710)/1710:+.2f}%',
        f'Two-bit sample transitions: {invalid}',
        'Preliminary limits: frequency +/-2%, phase +/-15 degrees, duty cycle 45-55%, expected direction, no two-bit transitions.',
        f'Result: {"PASS" if passed else "FAIL"}',
        'Direction convention: A leads B = CW. PPR assumed 20.',
    ])
    stamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    base = Path(__file__).resolve().parent / f'encoder_{stamp}'
    np.savetxt(str(base)+'.csv', np.column_stack((t*1000,a,b)), delimiter=',', header='Time_ms,Encoder_A,Encoder_B', comments='', fmt=['%.6f','%d','%d'])
    Path(str(base)+'_report.txt').write_text(report, encoding='utf-8')
    fig, ax = plt.subplots(2,1,figsize=(11,7), constrained_layout=True)
    for axis in ax:
        axis.step(t*1000,a*3.3,where='post',label='Encoder A')
        axis.step(t*1000,b*3.3+4,where='post',label='Encoder B (offset)')
        axis.set_yticks([0,3.3,4,7.3],['A LOW','A HIGH','B LOW','B HIGH'])
        axis.set_xlabel('Time (ms)')
        axis.grid(alpha=.25)
        axis.legend(loc='upper right')
    ax[0].set_title(f'Full capture - {direction} - {rpm:.1f} RPM')
    ax[1].set_title(f'Zoom - phase delay {phase:+.2f} degrees')
    ax[1].set_xlim(0,8)
    fig.savefig(str(base)+'.png',dpi=180)
    print(report)
    print(f'Files saved: {base} (.csv, .png, _report.txt)')
    plt.show()

if __name__ == '__main__':
    try:
        direction = input('Expected direction (CW/CCW): ').strip().upper()
        if direction not in ('CW','CCW'):
            raise ValueError('Enter CW or CCW.')
        analyze(capture(), direction)
    except (RuntimeError, ValueError, serial.SerialException) as exc:
        print(f'Test error: {exc}')
