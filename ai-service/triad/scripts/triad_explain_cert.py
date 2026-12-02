"""Self-signed TLS certificate for the /explain service (scripts/triad_explain_server.py).

    .venv\\Scripts\\python.exe -m pip install cryptography
    .venv\\Scripts\\python.exe scripts\\triad_explain_cert.py --ip 162.35.107.117

Writes vps/explain_key.pem (PRIVATE: stays on the VPS, never in git or email) and vps/explain_cert.pem (public: send
it to the backend, which verifies the server with it, e.g. requests.post(url, verify="explain_cert.pem")).
Prints the certificate's SHA-256 fingerprint so the backend can check it arrived unchanged. Valid 2 years.
"""
from __future__ import annotations

import argparse
import datetime as dt
import ipaddress
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID

    ap = argparse.ArgumentParser()
    ap.add_argument("--ip", required=True, help="the VPS public IP the backend connects to")
    ap.add_argument("--days", type=int, default=730)
    a = ap.parse_args()
    key_p, cert_p = ROOT / "vps" / "explain_key.pem", ROOT / "vps" / "explain_cert.pem"
    if key_p.exists():
        raise SystemExit(f"{key_p} exists: delete it first if you really want a new certificate "
                         "(the backend then needs the new explain_cert.pem)")
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, f"triad-explain {a.ip}")])
    now = dt.datetime.now(dt.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(now - dt.timedelta(minutes=5))
            .not_valid_after(now + dt.timedelta(days=a.days))
            .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address(a.ip))]), critical=False)
            .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
            .sign(key, hashes.SHA256()))
    key_p.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                        serialization.NoEncryption()))
    cert_p.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    fp = cert.fingerprint(hashes.SHA256()).hex(":").upper()
    print(f"wrote {cert_p} (send to the backend) and {key_p} (keep on the VPS)\nSHA-256 fingerprint: {fp}")


if __name__ == "__main__":
    main()
