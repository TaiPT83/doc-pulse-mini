import json
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai import types

STORE_FILE = Path(".state/store.json")

SYSTEM_PROMPT = """You are OptiBot, the customer-support bot for OptiSigns.com.
Tone: helpful, factual, concise.
Only answer using the uploaded docs.
Max 5 bullet points; else link to the doc.
Cite up to 3 "Article URL:" lines per reply."""


def ask(question: str) -> None:
    load_dotenv()
    api_key = os.getenv("GEMINI_API_KEY")
    model_name = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
    if not api_key:
        raise ValueError("Missing GEMINI_API_KEY.")
    if not STORE_FILE.exists():
        raise FileNotFoundError("Missing .state/store.json. Run src/uploader.py first.")

    store_name = json.loads(STORE_FILE.read_text(encoding="utf-8"))["store_name"]
    client = genai.Client(api_key=api_key)

    response = client.models.generate_content(
        model=model_name,
        contents=question,
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT,
            tools=[
                types.Tool(
                    file_search=types.FileSearch(
                        file_search_store_names=[store_name]
                    )
                )
            ],
        ),
    )

    print(f"Q: {question}\n")
    print(response.text)


if __name__ == "__main__":
    prompt = " ".join(sys.argv[1:]) if len(sys.argv) > 1 else "How do I add a YouTube video?"
    ask(prompt)
