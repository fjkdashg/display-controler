import serial, time, sys

OUT = r'f:\WorkBuddy_Project\display-auto-rotate\tools\_ota_capture.log'
ser = serial.Serial('COM4', 115200, timeout=0.5)
ser.dtr = True
end = time.time() + 120
with open(OUT, 'w', encoding='utf-8', errors='replace') as f:
    f.write('=== capture start %s ===\n' % time.strftime('%H:%M:%S'))
    f.flush()
    while time.time() < end:
        chunk = ser.read(4096)
        if chunk:
            f.write(chunk.decode('utf-8', errors='replace'))
            f.flush()
ser.close()
