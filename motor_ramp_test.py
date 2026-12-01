import csv
import re
import time
from datetime import datetime
from pathlib import Path
import serial
from serial.tools import list_ports
import numpy as np
import matplotlib.pyplot as plt

ports = list(list_ports.comports())
for i, p in enumerate(ports, 1):
    print(f'{i}: {p.device} - {p.description}')
if not ports:
    raise SystemExit('No serial ports found.')
port = ports[int(input('Select port number: '))-1].device
rows = []
state = None
freq = None
started = False
running = False
shutdown = False
origin = None
run_start = None
prompted = False
print('Waiting for IDLE. Press START after IDLE is detected.')
idle_seen = False
try:
    with serial.Serial(port, 115200, timeout=0.5) as ser:
        deadline = time.monotonic() + 420
        while time.monotonic() < deadline:
            line = ser.readline().decode(errors='replace').strip()
            m = re.fullmatch(r'STATE:\s*(IDLE|STARTUP|RUNNING|SHUTDOWN|ESTOP|E-STOP)', line)
            if m:
                state, freq = m.group(1), None
                continue
            m = re.fullmatch(r'FREQUENCY:\s*([\d.]+)\s*Hz', line)
            if m and state:
                freq = float(m.group(1))
                continue
            m = re.fullmatch(r'RPM:\s*([\d.]+)', line)
            if not (m and state and freq is not None):
                continue
            rpm = float(m.group(1))
            now = time.monotonic()
            s, f = state, freq
            state, freq = None, None
            if not idle_seen:
                if s == 'IDLE':
                    idle_seen = True
                    print('IDLE detected. Press START now.')
                else:
                    continue
            if not started:
                if s != 'STARTUP':
                    continue
                started, origin = True, now
            t = now-origin
            rows.append((t,s,f,rpm,rpm*20/60))
            print(f'{t:7.1f}s {s:9s} {f:6.2f} Hz {rpm:7.1f} RPM')
            if s == 'RUNNING' and not running:
                running, run_start = True, now
                print('60 Hz running. Hold for 10 seconds.')
            if s == 'RUNNING' and now-run_start >= 10 and not prompted:
                print('PRESS STOP NOW (normal STOP, not E-STOP).')
                prompted = True
            if s == 'SHUTDOWN':
                shutdown = True
            if s in ('ESTOP','E-STOP') or s == 'IDLE':
                break
except KeyboardInterrupt:
    print('Capture interrupted; saving available data.')
if not rows:
    raise SystemExit('No startup data captured.')
base = Path(f'motor_ramp_{datetime.now():%Y%m%d_%H%M%S}')
with open(str(base)+'.csv','w',newline='') as out:
    w=csv.writer(out); w.writerow(['Elapsed_s','State','Command_Hz','Simulated_RPM','Expected_Encoder_Hz']); w.writerows(rows)
report=['MOTOR RAMP TELEMETRY TEST','Commanded values only; not physical waveform measurements.','Host serial arrival timestamps; approximate timing.']
passed = running and shutdown and rows[-1][1]=='IDLE'
for s,target in [('STARTUP',0.1),('SHUTDOWN',-0.1)]:
    r=[x for x in rows if x[1]==s]
    if len(r)<3:
        report.append(f'{s}: insufficient samples'); passed=False; continue
    slope=float(np.polyfit([x[0] for x in r],[x[2] for x in r],1)[0])
    span=r[-1][0]-r[0][0]
    ok=abs(slope-target)<=0.005 and 97<=span<=102 and abs(r[0][2]-(50 if target>0 else 60))<=0.3 and abs(r[-1][2]-(60 if target>0 else 50))<=0.3
    passed=passed and ok
    report.append(f'{s}: slope {slope:+.5f} Hz/s; sampled span {span:.2f} s; endpoints {r[0][2]:.2f}, {r[-1][2]:.2f} Hz; {"PASS" if ok else "CHECK"}')
err=max(abs(x[3]-28.5*x[2]) for x in rows)
report.append(f'Max RPM relationship error: {err:.3f} RPM')
passed=passed and err<=1 and rows[-1][2]==0 and rows[-1][3]==0
report += ['Preliminary limits: slope +/-0.005 Hz/s, sampled span 97-102 s, endpoints +/-0.3 Hz, RPM relationship +/-1 RPM.',f'Result: {"PASS" if passed else "CHECK / INCOMPLETE"}']
text='\n'.join(report); print(text); Path(str(base)+'_report.txt').write_text(text)
t=[x[0] for x in rows]
fig,axes=plt.subplots(3,1,sharex=True,figsize=(10,8))
for ax,i,label in zip(axes,[2,3,4],['Command frequency (Hz)','Simulated speed (RPM)','Expected encoder (Hz)']):
    ax.plot(t,[x[i] for x in rows]); ax.set_ylabel(label); ax.grid(True,alpha=.3)
axes[-1].set_xlabel('Elapsed time (s)'); fig.suptitle('Motor startup and shutdown - serial telemetry'); fig.tight_layout(); fig.savefig(str(base)+'.png',dpi=160); print('Saved:',base); plt.show()
