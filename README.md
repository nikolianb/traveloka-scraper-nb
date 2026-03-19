# Traveloka Hotel Scraper

## What it does

This script scrapes room rates from a Traveloka hotel detail page. Given a hotel URL, it pulls all available room types and their pricing info, then outputs everything as a structured JSON.


## Why this approach

The hotel page itself doesn't contain any room or pricing data in the HTML — it's all loaded dynamically through an internal API call after the page renders.

The API endpoint is:
```
POST https://www.traveloka.com/api/v2/hotel/search/rooms
```

So the idea is simple: skip the HTML, call the API directly, and parse the response.

### The bot protection problem

Traveloka uses two layers of bot protection:
1. **AWS WAF** — requires solving a JavaScript challenge that sets an `aws-waf-token` cookie
2. **DataDome** — fingerprints the browser and blocks requests that don't look human

Both of these need actual JavaScript execution to pass. A plain `requests.post()` call gets blocked with a 202 (WAF challenge) or 403  every time.

### How I worked around it

The script uses Selenium to open the hotel page once in a headless Chrome browser. This solves both challenges automatically since a real browser engine runs the JavaScript. Once the page loads and the cookies are set, the script grabs all the cookies and passes them to the `requests` library.

From there, `requests` makes the actual API call with those cookies + the required custom headers (`x-domain`, `tv-currency`, `tv-language`, etc).

If for some reason the `requests` call still gets blocked (which can happen if DataDome invalidates the session), the script falls back to making the API call from inside the browser using `fetch()`. This always works since the browser has all the valid tokens.

So the flow is:
1. Selenium loads the page and solves the WAF/DataDome challenges
2. Cookies get extracted and handed to `requests`
3. `requests` calls the search rooms API with proper headers
4. If that fails, fall back to in-browser `fetch()`
5. Parse the JSON response and extract all rates


## How to run

```
pip install requests selenium
python traveloka_scraper.py
```

You need Chrome installed.
Output gets saved to `traveloka_rates.json`.

## Output format

```json
{
  "rates": [
    {
      "room_name": "Superior Ocean View",
      "rate_name": "Superior King Room With Ocean View",
      "shown_currency": "USD",
      "shown_price": {
        "rate name": "Superior King Room With Ocean View"
      },
      "net_price": 64.92,
      "cancellation policy": "Non Refundable",
      "breakfast": "Not Included",
      "number_of_guests": "2",
      "taxes_amount": 11.5,
      "total_price": 76.42,
      "original_price": 86.56,
      "shown_price_per_stay": 64.92,
      "net_price_per_stay": 64.92,
      "total_price_per_stay": 76.42
    }
  ]
}
```

