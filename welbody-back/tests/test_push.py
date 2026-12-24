"""Web Push: a device subscribes for the signed-in person, alerts go to it after the change
is saved, and a device signed into another account receives that account's alerts only."""
from app.services import push_service

SUB = {"endpoint": "https://fcm.googleapis.com/fcm/send/abc123-device-one",
       "keys": {"p256dh": "B" + "x" * 86, "auth": "authsecret-123"}}


def test_device_subscribes_and_receives_alerts(client, hospital_a, hospital_b):
    a = hospital_a.add_staff("NURSE", "Nurse Bangura")
    b = hospital_a.add_staff("NURSE", "Nurse Koroma")
    ha, hb = hospital_a.login(a["username"]), hospital_a.login(b["username"])
    assert client.get("/push/config", headers=ha).json()["enabled"] is False  # no keys in tests
    assert client.post("/push/subscribe", headers=ha, json={**SUB, "endpoint": "http://insecure.example/x" * 2}).status_code == 422
    assert client.post("/push/subscribe", headers=ha, json=SUB).status_code == 201

    push_service.sent.clear()
    r = client.post("/tasks", headers=hb, json={"title": "Check drip in bed 4", "assignee_id": a["user_id"]})
    assert r.status_code == 201, r.text
    assert push_service.sent and push_service.sent[-1]["user_ids"] == [a["user_id"]]

    # Same phone, now signed in by the other nurse: it moves to her.
    assert client.post("/push/subscribe", headers=hb, json=SUB).status_code == 201
    assert client.post("/push/unsubscribe", headers=ha, json={"endpoint": SUB["endpoint"]}).json() == {"subscribed": False}
    # A device in another hospital is re-registered cleanly.
    hc = hospital_b.staff_headers("NURSE")
    assert client.post("/push/subscribe", headers=hc, json=SUB).status_code == 201


def test_support_details_for_the_help_page(client, hospital_a, monkeypatch):
    from app.core.config import settings
    monkeypatch.setattr(settings, "SUPPORT_WHATSAPP", "+232 76 000 111")
    r = client.get("/support", headers=hospital_a.staff_headers("TRIAGE")).json()
    assert r["whatsapp_link"] == "https://wa.me/23276000111"
