"""Storm push notifications through ntfy.sh. Off unless CITY_TOPIC is set in secrets.

ntfy.sh topics are public: anyone who knows the name can read it and post to it. Use a long random name, keep it out
of the code, and never send personal data. No page in the app sends alerts; run one by hand:

    python -m src.alerts "Rain tonight" "Check the Urgent drains before 6 pm."
"""
import requests

from src import data


def city_topic():
    """The topic from Streamlit secrets or the environment, or "" when alerts are off."""
    return data.setting("CITY_TOPIC", "").strip()


def alerts_on():
    return bool(city_topic())


def send_city_alert(title, body, tags="warning", click_url=None):
    """Send one push notification. False if alerts are off or ntfy did not accept it."""
    if not alerts_on():
        return False
    headers = {"Title": title, "Tags": tags}
    if click_url:
        headers["Click"] = click_url
    try:
        return requests.post(f"https://ntfy.sh/{city_topic()}", data=body.encode("utf-8"), headers=headers, timeout=10).ok
    except requests.RequestException:
        return False


if __name__ == "__main__":
    import sys
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    if not alerts_on():
        sys.exit("Alerts are off: CITY_TOPIC is not set.")
    sys.exit(0 if send_city_alert(sys.argv[1], sys.argv[2]) else "ntfy.sh did not accept the alert.")
