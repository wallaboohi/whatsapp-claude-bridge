import json
import urllib.request

def get_weather(location):
    try:
        url = f"https://wttr.in/{location}?format=3j"
        with urllib.request.urlopen(url) as response:
            data = json.loads(response.read().decode('utf-8'))
            return data
    except Exception as e:
        return {"error": str(e)}

# For direct bridge_call usage
if __name__ == "__main__":
    import sys
    import json
    location = sys.argv[1] if len(sys.argv) > 1 else "Haifa"
    weather = get_weather(location)
    print(json.dumps(weather, ensure_ascii=False))