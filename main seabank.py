from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
import base64
from bs4 import BeautifulSoup
import os
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from datetime import datetime, timedelta

SCOPES = [
    'https://www.googleapis.com/auth/gmail.readonly',
    'https://www.googleapis.com/auth/spreadsheets'
]

## CREDENTIALS

# flow = InstalledAppFlow.from_client_secrets_file(
#    'credentials.json', SCOPES)
# creds = flow.run_local_server(port=0)
creds = None

if os.path.exists('token.json'):
    creds = Credentials.from_authorized_user_file('token.json', SCOPES)

if not creds or not creds.valid:
    if creds and creds.expired and creds.refresh_token:
        creds.refresh(Request())
    else:
        flow = InstalledAppFlow.from_client_secrets_file(
            'credentials.json', SCOPES)
        creds = flow.run_local_server(port=0)

    with open('token.json', 'w') as token:
        token.write(creds.to_json())


service = build('gmail', 'v1', credentials=creds)

## TIME VARIABLES

today = datetime.today()

# First day of current month
first_day_current_month = today.replace(day=1)

# First day of previous month
if first_day_current_month.month == 1:
    first_day_previous_month = first_day_current_month.replace(
        year=first_day_current_month.year - 1,
        month=12
    )
else:
    first_day_previous_month = first_day_current_month.replace(
        month=first_day_current_month.month - 1
    )

# Format for Gmail query
start_date = first_day_previous_month.strftime("%Y/%m/%d")
end_date = today.strftime("%Y/%m/%d")

print("Pulling data from:", start_date, "to", end_date)

## PULL DATA

# 🔎 Change this if needed
query = f'from:alerts@seabank.co.id after:{start_date} before:{end_date}'

results = service.users().messages().list(
    userId='me',
    q=query,
    #maxResults=1
).execute()

messages = results.get('messages', [])

for msg in messages:
    msg_id = msg['id']
    # fetch + parse + append to sheet

    message = service.users().messages().get(
        userId='me',
        id=msg_id,
        format='full'
    ).execute()

    payload = message.get('payload', {})
    
    def get_html_part(parts):
        for part in parts:
            if part.get("mimeType") == "text/html":
                return part["body"].get("data")
            
            # If nested parts exist, search recursively
            if "parts" in part:
                result = get_html_part(part["parts"])
                if result:
                    return result
        return None
    
    
    html_data = None
    
    if "parts" in payload:
        html_data = get_html_part(payload["parts"])
    else:
        if payload.get("mimeType") == "text/html":
            html_data = payload["body"].get("data")
    
    if html_data:
        html_body = base64.urlsafe_b64decode(html_data).decode()
    
        #print("\n===== PARSED TABLE DATA =====\n")
    
        soup = BeautifulSoup(html_body, "html.parser")
    
        rows = soup.find_all("tr")
    
        for row in rows:
            cells = row.find_all("p")
            if len(cells) == 2:
                key = cells[0].get_text(strip=True)
                value = cells[1].get_text(strip=True)
                
                ## print(f"{key}: {value}")
                
                transaction = {}

                for row in rows:
                    cells = row.find_all("p")
                    if len(cells) == 2:
                        key = cells[0].get_text(strip=True)
                        value = cells[1].get_text(strip=True)
                
                        transaction[key] = value

    else:
        print("No HTML content found.")
        
#print("\n===== STRUCTURED TRANSACTION =====\n")
#print(transaction)

# Normalize amount
raw_amount = transaction.get("Jumlah", "Rp0")
amount = int(raw_amount.replace("Rp", "").replace(".", "").strip())

# Normalize fee
raw_fee = transaction.get("Biaya", "Rp0")
fee = int(raw_fee.replace("Rp", "").replace(".", "").strip())

clean_data = {
    "date": transaction.get("Waktu Transaksi"),
    "merchant": transaction.get("Nama Merchant"),
    "type": transaction.get("Jenis Transaksi"),
    "amount": amount,
    "fee": fee,
    "reference": transaction.get("No. Referensi"),
    "bank": "SeaBank"
}

print("\n===== CLEAN DATA =====\n")
print(clean_data)

sheets_service = build('sheets', 'v4', credentials=creds)

SPREADSHEET_ID = '1HdYSBfhsNxaZhIXMC57KawWoIqxfDwF1Dawm6I2B7hA'

row = [[
    clean_data["date"],
    clean_data["bank"],
    clean_data["merchant"],
    clean_data["type"],
    clean_data["amount"],
    clean_data["fee"],
    clean_data["reference"]
]]

body = {
    'values': row
}

sheets_service.spreadsheets().values().append(
    spreadsheetId=SPREADSHEET_ID,
    range='[SEABANK] raw_data_automation!A:G',
    valueInputOption='USER_ENTERED',
    body=body
).execute()

print("\n✅ Data appended to Google Sheets.")