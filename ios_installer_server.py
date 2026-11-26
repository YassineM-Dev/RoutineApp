import http.server
import socketserver
import socket
import os
import qrcode

PORT = 8090
WEB_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ios_pwa")


def get_local_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
    except Exception:
        ip = "127.0.0.1"
    finally:
        s.close()
    return ip


class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=WEB_DIR, **kwargs)


if __name__ == "__main__":
    ip = get_local_ip()
    url = f"http://{ip}:{PORT}/"
    print("=" * 60)
    print("  DAILY ROUTINE MANAGER - iOS (iPhone / iPad) INSTALLER")
    print("=" * 60)
    print(f"\n1. Connect your iPhone to the SAME Wi-Fi as this PC.")
    print(f"2. Scan this QR Code or open in Safari:\n\n   {url}\n")

    qr = qrcode.QRCode(border=1)
    qr.add_data(url)
    qr.make(fit=True)
    qr.print_ascii(invert=True)

    print("\n3. In Safari tap: Share -> Add to Home Screen (Sur l'ecran d'accueil).")
    print("4. Open Daily Routine Manager from your Home Screen (works offline afterwards!).")
    print("\nPress Ctrl+C to stop this server.\n")

    with socketserver.TCPServer(("", PORT), Handler) as httpd:
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nServer stopped.")
