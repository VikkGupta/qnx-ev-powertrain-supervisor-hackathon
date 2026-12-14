"""Send toy advisory shares, not actuator commands. Ctrl+C to stop."""
import argparse
import socket
import time

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('target')
    p.add_argument('--port', type=int, default=49095)
    p.add_argument('--share', type=int, default=75)
    p.add_argument('--invalid', action='store_true', help='send out-of-range A1 150')
    a = p.parse_args()
    if not 1024 <= a.port <= 65535 or not 0 <= a.share <= 100:
        p.error('invalid port or share')
    payload = b'A1 150' if a.invalid else f'A1 {a.share}'.encode('ascii')
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        print(f'Advisor: {payload!r} -> {a.target}:{a.port}', flush=True)
        try:
            while True:
                sock.sendto(payload, (a.target, a.port))
                time.sleep(0.02)
        except KeyboardInterrupt:
            print('Advisor stopped')

if __name__ == '__main__':
    main()
