# IEX DATA

## Clearing Data

All data available only in batches of 31 days at max. 

### Sample curl:

```sh
curl --url 'https://www.iexindia.com/market-data/real-time-market/market-snapshot?interval=DAILY&dp=SELECT_RANGE&showGraph=true&toDate=31-10-2026&fromDate=01-10-2026&_rsc=8kp54' \
  -H 'accept: */*' \
  -H 'accept-language: en-GB,en;q=0.9' \
  -b '__uzma=ff74d598-4c8d-4339-a547-844fa9ffb2cd; __uzmb=1795597928; __uzme=5199; NEXT_LOCALE=en; __ssds=0; __ssuzjsr0=a9be0cd8e; __uzmaj0=43416d83-605a-4bdd-9b7f-64a6c304964a; __uzmbj0=1795597930; __uzmlj0=hVFZ4esk6ZRCmNdxWc9pHrXvtF6NzribD/d7c1Ml1hc=; __uzmcj0=469802254744; __uzmdj0=1795600151; __uzmfj0=7f900043416d83-605a-4bdd-9b7f-64a6c304964a1-17955979306212221206-005ef25937eeef6e79722; uzmxj=7fc00064b6deaa-34f2-4b4a-a229-f3f4e7de69e11-17955979306212221206-00f1ae17312ab34c57822; __uzmc=8970720254548; __uzmd=1795600253' \
  -H 'next-router-state-tree: %5B%22%22%2C%7B%22children%22%3A%5B%5B%22locale%22%2C%22en%22%2C%22d%22%5D%2C%7B%22children%22%3A%5B%22market-data%22%2C%7B%22children%22%3A%5B%5B%22product%22%2C%22real-time-market%22%2C%22d%22%5D%2C%7B%22children%22%3A%5B%22market-snapshot%22%2C%7B%22children%22%3A%5B%22__PAGE__%3F%7B%5C%22interval%5C%22%3A%5C%22ONE_FOURTH_HOUR%5C%22%2C%5C%22dp%5C%22%3A%5C%22LAST_31_DAYS%5C%22%2C%5C%22showGraph%5C%22%3A%5C%22true%5C%22%2C%5C%22toDate%5C%22%3A%5C%221%5C%22%2C%5C%22fromDate%5C%22%3A%5C%221%5C%22%7D%22%2C%7B%7D%5D%7D%5D%7D%5D%7D%5D%7D%2Cnull%2Cnull%2Ctrue%5D%7D%5D' \
  -H 'next-url: /en/market-data/real-time-market/market-snapshot' \
  -H 'priority: u=1, i' \
  -H 'referer: https://www.iexindia.com/market-data/real-time-market/market-snapshot?interval=ONE_FOURTH_HOUR&dp=LAST_31_DAYS&showGraph=true&toDate=1&fromDate=1' \
  -H 'rsc: 1' \
  -H 'sec-ch-ua: "Chromium";v="158", "Not.A/Brand";v="24", "Brave";v="158"' \
  -H 'sec-ch-ua-mobile: ?0' \
  -H 'sec-ch-ua-platform: "macOS"' \
  -H 'sec-fetch-dest: empty' \
  -H 'sec-fetch-mode: cors' \
  -H 'sec-fetch-site: same-origin' \
  -H 'sec-gpc: 1' \
  -H 'user-agent: Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36'
```

### sample output
[sample](docs/iex/curl_sample.txt)
