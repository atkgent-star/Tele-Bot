import json
import os

transcript_path = r"C:\Users\newss\.gemini\antigravity-ide\brain\5c0a370a-c8e7-41e1-90d4-e5aecb6d8898\.system_generated\logs\transcript_full.jsonl"
with open(transcript_path, "r", encoding="utf-8") as f:
    lines = f.readlines()

for i, line in enumerate(lines):
    if "\"project_name\": \"Dinh So\"" in line and "sprint45-hotfix-mlops-complete" in line:
        try:
            data = json.loads(line)
            # Find the actual content in the tool response
            if data.get("type") == "TOOL_RESPONSE" or "tool_calls" in data:
                # The content might be in "content" or inside tool responses
                print(f"Match found at line {i}")
                
            if "content" in data and isinstance(data["content"], str):
                # We need to extract the raw text and process the line numbers
                with open("extracted_view_file.txt", "a", encoding="utf-8") as out:
                    out.write(data["content"])
        except Exception as e:
            pass

