import urllib.request
import json

req = urllib.request.Request("http://localhost:8000/auth/login", method="POST", data=b'{"email":"testuser@example.com","password":"testpass123"}', headers={'Content-Type': 'application/json'})
with urllib.request.urlopen(req) as response:
    data = json.loads(response.read())
    token = data['access_token']

req2 = urllib.request.Request("http://localhost:8000/chat/conversations", method="POST", data=b'{}', headers={'Content-Type': 'application/json', 'Authorization': f'Bearer {token}'})
with urllib.request.urlopen(req2) as response:
    conv = json.loads(response.read())
    conv_id = conv['id']

req3 = urllib.request.Request(f"http://localhost:8000/chat/conversations/{conv_id}/messages", method="POST", data=b'{"message":"hi"}', headers={'Content-Type': 'application/json', 'Authorization': f'Bearer {token}'})
with urllib.request.urlopen(req3) as response:
    print("STREAM START:")
    while True:
        line = response.readline()
        if not line:
            break
        print(line.decode('utf-8'), end='')
    print("STREAM END")
