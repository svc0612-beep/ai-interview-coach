"""PC와 폰에서 https로 접속하기 위한 '자체 서명 인증서' 만들기 (STEP 20).

왜 필요한가요?
  브라우저는 보안 때문에 https 페이지(또는 PC의 localhost)에서만 마이크를 열어 줘요.
  폰은 http://192.168.x.x:8502 로 들어오니까 마이크가 막혀요. 그래서 https로 바꿉니다.

실행 (interview_coach 폴더에서):  python -m scripts.make_cert
결과: certs/cert.pem (인증서, 공개해도 됨) + certs/key.pem (비밀 키, 공유 금지)

'자체 서명'이라 브라우저가 처음 한 번 "안전하지 않음" 경고를 띄워요. 내 PC가 만든 인증서라서 그래요.
와이파이를 바꿔서 PC의 IP가 달라지면 이 스크립트를 다시 실행하고 서버 두 개를 다시 켜세요.
"""
import datetime
import ipaddress
import socket
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

CERT_DIR = Path(__file__).resolve().parent.parent / "certs"


def lan_ip() -> str | None:
    """PC의 와이파이 IP (interview_streamlit_app.py의 lan_ip와 같은 방법)."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("8.8.8.8", 80))       # UDP라 실제로 보내지 않아요
        return sock.getsockname()[0]
    except OSError:
        return None
    finally:
        sock.close()


def main():
    ip = lan_ip()
    key = ec.generate_private_key(ec.SECP256R1())          # 비밀 키 (타원곡선, 짧고 빠름)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "interview-coach local")])

    # SAN(Subject Alternative Name): 이 인증서가 '어떤 주소용'인지. 여기 없는 주소로 열면 브라우저가 거부해요.
    hosts = [x509.DNSName("localhost"), x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]
    if ip and not ip.startswith("127."):
        hosts.append(x509.IPAddress(ipaddress.ip_address(ip)))

    now = datetime.datetime.now(datetime.timezone.utc)
    ski = x509.SubjectKeyIdentifier.from_public_key(key.public_key())
    cert = (
        x509.CertificateBuilder()
        .subject_name(name).issuer_name(name)               # 발급자 = 나 자신 → '자체 서명'
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(minutes=5))
        .not_valid_after(now + datetime.timedelta(days=397))  # 약 1년 + 한 달
        .add_extension(x509.SubjectAlternativeName(hosts), critical=False)
        # 아래 확장들은 파이썬(requests)이 이 인증서를 '믿을 수 있는 발급자'로 받아들이게 하는 표시예요.
        # Streamlit 서버가 FastAPI를 https로 부를 때 이 파일 하나로 확인해요.
        .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
        .add_extension(x509.KeyUsage(digital_signature=True, key_cert_sign=True, crl_sign=False,
                                     content_commitment=False, key_encipherment=False, data_encipherment=False,
                                     key_agreement=False, encipher_only=False, decipher_only=False), critical=True)
        .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
        .add_extension(ski, critical=False)
        .add_extension(x509.AuthorityKeyIdentifier.from_issuer_subject_key_identifier(ski), critical=False)
        .sign(key, hashes.SHA256())
    )

    CERT_DIR.mkdir(exist_ok=True)
    (CERT_DIR / "key.pem").write_bytes(key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    (CERT_DIR / "cert.pem").write_bytes(cert.public_bytes(serialization.Encoding.PEM))

    print(f"인증서를 만들었어요: {CERT_DIR}")
    print("쓸 수 있는 주소: https://localhost:8502" + (f" , https://{ip}:8502 (폰)" if ip else ""))
    if not ip:
        print("⚠️ 와이파이 IP를 못 찾아서 폰용 주소는 넣지 못했어요. 와이파이에 연결한 뒤 다시 실행하세요.")


if __name__ == "__main__":
    main()
