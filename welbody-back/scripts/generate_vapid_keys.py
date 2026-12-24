"""Make the key pair for Web Push. Run once: python -m scripts.generate_vapid_keys

Put the two lines it prints in the backend's .env (keep VAPID_PRIVATE_KEY secret), and set
VAPID_SUBJECT to a contact such as mailto:support@your-hospital.sl. Changing the keys later
means every device has to turn phone alerts on again.
"""
from cryptography.hazmat.primitives import serialization
from py_vapid import Vapid02, b64urlencode


def main() -> None:
    v = Vapid02()
    v.generate_keys()
    private = v.private_key.private_numbers().private_value.to_bytes(32, "big")
    public = v.public_key.public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    print(f"VAPID_PUBLIC_KEY={b64urlencode(public)}")
    print(f"VAPID_PRIVATE_KEY={b64urlencode(private)}")


if __name__ == "__main__":
    main()
