import datetime
import ipaddress
import socket
import sys
from cryptography import x509
from cryptography.x509.oid import NameOID
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa


def get_current_wifi_ip() -> str:
    """Automatically detects the laptop's active local Wi-Fi IPv4 address."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
    except Exception:
        return "192.168.254.202"


def generate_self_signed_cert(ip_str: str):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)

    subject = issuer = x509.Name([
        x509.NameAttribute(NameOID.COUNTRY_NAME, "PH"),
        x509.NameAttribute(NameOID.ORGANIZATION_NAME, "MSU-IIT BCA182 BabyMonitor"),
        x509.NameAttribute(NameOID.COMMON_NAME, "babymon.local"),
    ])

    # Include localhost, babymon.local, and current Wi-Fi IP
    san_list = [
        x509.DNSName("localhost"),
        x509.DNSName("babymon.local"),
        x509.IPAddress(ipaddress.IPv4Address("127.0.0.1")),
        x509.IPAddress(ipaddress.IPv4Address("10.0.2.2")),  # Android Emulator IP
    ]
    try:
        san_list.append(x509.IPAddress(ipaddress.IPv4Address(ip_str)))
    except ValueError:
        pass

    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(days=1))
        .not_valid_after(now + datetime.timedelta(days=365))
        .add_extension(x509.SubjectAlternativeName(san_list), critical=False)
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
        .sign(key, hashes.SHA256())
    )

    with open("key.pem", "wb") as f:
        f.write(
            key.private_bytes(
                encoding=serialization.Encoding.PEM,
                format=serialization.PrivateFormat.TraditionalOpenSSL,
                encryption_algorithm=serialization.NoEncryption(),
            )
        )

    with open("cert.pem", "wb") as f:
        f.write(cert.public_bytes(serialization.Encoding.PEM))

    print(f"SUCCESS: Generated 'cert.pem' and 'key.pem' for IP {ip_str} (CN=babymon.local)!")


if __name__ == "__main__":
    detected_ip = sys.argv[1] if len(sys.argv) > 1 else get_current_wifi_ip()
    generate_self_signed_cert(detected_ip)