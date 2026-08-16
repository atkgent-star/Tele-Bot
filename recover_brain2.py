import json

transcript_path = r"C:\Users\newss\.gemini\antigravity-ide\brain\5c0a370a-c8e7-41e1-90d4-e5aecb6d8898\.system_generated\logs\transcript_full.jsonl"
with open(transcript_path, "r", encoding="utf-8") as f:
    for line in f:
        if "Showing lines 1 to 800" in line or "Showing lines 800 to 1390" in line:
            try:
                data = json.loads(line)
                print(f"Found something in type: {data.get('type')}")
                if "tool_responses" in data:
                    for resp in data["tool_responses"]:
                        print(resp.keys())
                if "content" in data:
                    with open("extracted.txt", "a", encoding="utf-8") as out:
                        out.write(data["content"])
            except Exception as e:
                print("Error:", e)

