"""Pi load and power readings for a bounded test (no persistent service)."""
import argparse
import subprocess
import time
from pathlib import Path


def reading():
    fields = [int(x) for x in Path('/proc/stat').read_text().splitlines()[0].split()[1:9]]
    return sum(fields),sum(fields[3:5])


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('seconds',type=int)
    args = p.parse_args()
    prior = reading()
    for _ in range(args.seconds):
        time.sleep(1)
        now = reading()
        utils = 100*(1-(now[1]-prior[1])/max(1,now[0]-prior[0]))
        prior = now
        temp = float(Path('/sys/class/thermal/thermal_zone0/temp').read_text())/1000
        freq = int(Path('/sys/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq').read_text())//1000
        flags = subprocess.check_output(['vcgencmd','get_throttled'],text=True).strip()
        print(time.strftime('%H:%M:%S'),f'{utils:.1f} % CPU',f'{temp:.1f} °C',freq,'MHz',flags,flush=True)
