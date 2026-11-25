file list:
```sh
curl --url 'https://webapi.grid-india.in/api/v1/file' \
  -H 'Accept: application/json, text/plain, */*' \
  -H 'Accept-Language: en-GB,en;q=0.9' \
  -H 'Connection: keep-alive' \
  -H 'Content-Type: application/json' \
  -H 'Origin: https://grid-india.in' \
  -H 'Referer: https://grid-india.in/' \
  -H 'Sec-Fetch-Dest: empty' \
  -H 'Sec-Fetch-Mode: cors' \
  -H 'Sec-Fetch-Site: same-site' \
  -H 'Sec-GPC: 1' \
  -H 'User-Agent: Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36' \
  -H 'sec-ch-ua: "Chromium";v="158", "Not.A/Brand";v="24", "Brave";v="158"' \
  -H 'sec-ch-ua-mobile: ?0' \
  -H 'sec-ch-ua-platform: "macOS"' \
  --data-raw '{"_source":"GRDW","_type":"DAILY_PSP_REPORT","_fileDate":"2026-27","_month":"00"}'
```

sample curl: 
https://webcdn.grid-india.in/files/grdw/2026/11/24.11.26_NLDC_PSP_597.xls
