import os
from openai import OpenAI

base = os.environ.get("OPENAI_API_BASE") or os.environ.get("OPENAI_BASE_URL")
key = os.environ["OPENAI_API_KEY"]
client = OpenAI(api_key=key, base_url=base)
response = client.chat.completions.create(
    model="gpt-5-mini",
    messages=[{"role": "user", "content": "Reply with exactly one word: connected"}],
    max_completion_tokens=64,
)
print(response.model_dump_json(indent=2))
