import os
from pathlib import Path
from dotenv import load_dotenv
from google import genai

load_dotenv(Path(__file__).with_name(".env"))

api_key = (
    os.getenv("GEMINI_API_KEY")
    or os.getenv("GOOGLE_API_KEY")
)

if not api_key:
    raise RuntimeError("Gemini API key is missing")

client = genai.Client(api_key=api_key)

models = [
    m.name
    for m in client.models.list()
    if "generateContent" in (m.supported_actions or [])
]

print("Available models:", models)

if not models:
    raise RuntimeError("No compatible models available")

# model = model = "models/gemini-2.5-flash"

response = client.models.generate_content(
    model="gemini-2.5-flash",
    contents="Say hello to Twiggy Genie."
)
print(response.text)