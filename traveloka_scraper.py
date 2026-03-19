import requests
import json
import time
from selenium import webdriver
from selenium.webdriver.chrome.options import Options


HOTEL_ID = "9000001153383"
HOTEL_NAME = "Radisson Resort & Spa Hua Hin"
CHECK_IN = {"day": "31", "month": "3", "year": "2026"}
CHECK_OUT = {"day": "1", "month": "4", "year": "2026"}
NUM_ROOMS = 1
NUM_ADULTS = 2
NUM_CHILDREN = 0
CURRENCY = "USD"

BASE_URL = "https://www.traveloka.com"
API_ENDPOINT = f"{BASE_URL}/api/v2/hotel/search/rooms"


def generate_deep_link(hotel_id, hotel_name, check_in, check_out,
                       num_rooms, num_adults, num_children):
    ci = f"{check_in['day'].zfill(2)}-{check_in['month'].zfill(2)}-{check_in['year']}"
    co = f"{check_out['day'].zfill(2)}-{check_out['month'].zfill(2)}-{check_out['year']}"
    name_encoded = hotel_name.replace(" ", "%20").replace("&", "%26")
    return (
        f"https://www.traveloka.com/en-th/hotel/detail"
        f"?spec={ci}.{co}.{num_rooms}.{num_adults}.HOTEL.{hotel_id}"
        f".{name_encoded}.{num_children}"
    )


PAGE_URL = generate_deep_link(
    HOTEL_ID, HOTEL_NAME, CHECK_IN, CHECK_OUT,
    NUM_ROOMS, NUM_ADULTS, NUM_CHILDREN
)


def create_driver():
    options = Options()
    options.add_argument("--headless=new")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--disable-blink-features=AutomationControlled")
    options.add_experimental_option("excludeSwitches", ["enable-automation"])
    ua = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
          "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")
    options.add_argument(f"--user-agent={ua}")

    driver = webdriver.Chrome(options=options)
    driver.execute_cdp_cmd("Network.setUserAgentOverride", {"userAgent": ua})
    driver.execute_script(
        "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"
    )
    return driver


def build_api_payload():
    return {
        "fields": [],
        "data": {
            "hotelId": HOTEL_ID,
            "currency": CURRENCY,
            "checkInDate": CHECK_IN,
            "checkOutDate": CHECK_OUT,
            "numOfNights": 1,
            "numAdults": NUM_ADULTS,
            "numRooms": NUM_ROOMS,
            "numChildren": NUM_CHILDREN,
            "childAges": [],
            "rateTypes": ["PAY_NOW", "PAY_AT_PROPERTY"],
            "isExtraBedIncluded": True,
            "supportedRoomHighlightTypes": ["ROOM"],
            "enableMultiOccupancy": False,
            "contexts": {
                "sourceIdentifier": "HOTEL_DETAIL",
                "shouldDisplayAllRooms": False,
            },
        },
        "clientInterface": "desktop",
    }


def fetch_room_data():
    driver = create_driver()

    print("Loading hotel page...")
    driver.get(PAGE_URL)
    time.sleep(20)

    cookies = {c["name"]: c["value"] for c in driver.get_cookies()}
    print(f"Obtained {len(cookies)} cookies")

    api_data = fetch_via_requests(cookies)

    if api_data and api_data.get("data", {}).get("status") == "SUCCESS":
        entries = api_data.get("data", {}).get("recommendedEntries", [])
        if entries:
            first_inv = entries[0].get("hotelRoomInventoryList", [{}])
            if first_inv and first_inv[0].get("inventoryName"):
                driver.quit()
                return api_data

        print("Requests response incomplete, using in-browser fetch...")

    api_data = fetch_via_browser(driver)
    driver.quit()
    return api_data


def fetch_via_requests(cookies):
    session = requests.Session()
    for name, value in cookies.items():
        session.cookies.set(name, value, domain=".traveloka.com")

    headers = {
        "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                        "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"),
        "Content-Type": "application/json",
        "Accept": "application/json, text/plain, */*",
        "Origin": BASE_URL,
        "Referer": PAGE_URL,
        "x-domain": "accomRoom",
        "x-route-prefix": "en-th",
        "x-client-interface": "desktop",
        "tv-currency": CURRENCY,
        "tv-language": "en_TH",
        "tv-country": "TH",
        "Sec-Fetch-Dest": "empty",
        "Sec-Fetch-Mode": "cors",
        "Sec-Fetch-Site": "same-origin",
    }

    print("Sending POST request to search rooms API...")
    try:
        response = session.post(
            API_ENDPOINT, json=build_api_payload(), headers=headers, timeout=30
        )
        if response.status_code == 200 and response.text:
            return response.json()
        print(f"API returned status {response.status_code}")
    except Exception as e:
        print(f"Requests call failed: {e}")
    return None


def fetch_via_browser(driver):
    print("Fetching room data via in-browser fetch...")
    payload_json = json.dumps(build_api_payload())

    result = driver.execute_async_script(f"""
        var callback = arguments[arguments.length - 1];
        fetch('/api/v2/hotel/search/rooms', {{
            method: 'POST',
            headers: {{
                'Content-Type': 'application/json',
                'x-domain': 'accomRoom',
                'x-route-prefix': 'en-th',
                'tv-currency': '{CURRENCY}',
                'tv-language': 'en_TH',
                'tv-country': 'TH',
                'x-client-interface': 'desktop',
            }},
            body: '{payload_json}'
        }})
        .then(function(r) {{ return r.text(); }})
        .then(function(t) {{ callback(t); }})
        .catch(function(e) {{ callback('ERROR: ' + e.message); }});
    """)

    if result and not result.startswith("ERROR"):
        return json.loads(result)
    raise RuntimeError(f"Browser fetch failed: {result}")


def format_price(amount_str, decimal_points):
    if not amount_str:
        return 0.0
    return round(int(amount_str) / (10 ** int(decimal_points)), int(decimal_points))


def extract_rates(api_data):
    rates = []
    room_entries = api_data.get("data", {}).get("recommendedEntries", [])

    for room in room_entries:
        room_name = room.get("name", "")
        base_occupancy = room.get("baseOccupancy", 0)

        for inventory in room.get("hotelRoomInventoryList", []):
            rate_display = inventory.get("rateDisplay") or {}
            original_rate = inventory.get("originalRateDisplay") or {}
            final_price_data = inventory.get("finalPrice") or {}
            has_discount = bool(inventory.get("strikethroughDisplayFlag"))

            dp = int(rate_display.get("numOfDecimalPoint", "2"))
            base_fare = rate_display.get("baseFare") or {}
            currency = base_fare.get("currency", CURRENCY)

            net_price = format_price(base_fare.get("amount"), dp)
            taxes_amount = format_price(
                (rate_display.get("taxes") or {}).get("amount"), dp
            )
            total_price = format_price(
                (rate_display.get("totalFare") or {}).get("amount"), dp
            )

            original_price = ""
            if has_discount and original_rate:
                orig_base = original_rate.get("baseFare") or {}
                original_price = format_price(orig_base.get("amount"), dp)

            cancel_display = inventory.get("cancellationPolicyDisplay") or {}
            cancel_policy = inventory.get("roomCancellationPolicy") or {}
            cancellation = (
                cancel_display.get("label")
                or cancel_policy.get("cancellationPolicyLabel")
                or ("Non Refundable" if not inventory.get("isRefundable") else "Refundable")
            )

            breakfast = "Included" if inventory.get("isBreakfastIncluded") else "Not Included"
            number_of_guests = str(inventory.get("maxOccupancy") or base_occupancy)

            rate_name = (
                inventory.get("inventoryName")
                or inventory.get("roomInventoryGroupOption")
                or room_name
            )

            per_night = final_price_data.get("perRoomPerNightDisplay") or {}
            total_stay = final_price_data.get("totalPriceRateDisplay") or {}

            net_price_per_stay = format_price(
                (per_night.get("baseFare") or {}).get("amount"), dp
            ) or net_price

            shown_price_per_stay = format_price(
                (per_night.get("exclusiveFinalPrice") or {}).get("amount"), dp
            ) or net_price

            total_price_per_stay = format_price(
                (total_stay.get("totalFare") or {}).get("amount"), dp
            ) or total_price

            rate_entry = {
                "room_name": room_name,
                "rate_name": rate_name,
                "shown_currency": currency,
                "shown_price": {"rate name": rate_name},
                "net_price": net_price,
                "cancellation policy": cancellation,
                "breakfast": breakfast,
                "number_of_guests": number_of_guests,
                "taxes_amount": taxes_amount,
                "total_price": total_price,
                "original_price": original_price if has_discount else "",
                "shown_price_per_stay": shown_price_per_stay,
                "net_price_per_stay": net_price_per_stay,
                "total_price_per_stay": total_price_per_stay,
            }
            rates.append(rate_entry)

    return rates


def main():
    deep_link = generate_deep_link(
        HOTEL_ID, HOTEL_NAME, CHECK_IN, CHECK_OUT,
        NUM_ROOMS, NUM_ADULTS, NUM_CHILDREN,
    )
    print(f"\nDeep Link:\n{deep_link}\n")

    api_data = fetch_room_data()

    status = api_data.get("data", {}).get("status")
    if status != "SUCCESS":
        print(f"API returned status: {status}")
        return

    rates = extract_rates(api_data)
    output = {"rates": rates}

    print(f"\nExtracted {len(rates)} rates:\n")
    print(json.dumps(output, indent=2, ensure_ascii=False))

    with open("traveloka_rates.json", "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2, ensure_ascii=False)
    print("\nResults saved to traveloka_rates.json")


if __name__ == "__main__":
    main()
