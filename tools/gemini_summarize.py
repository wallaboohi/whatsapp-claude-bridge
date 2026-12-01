# gemini_summarize.py
"""
Utility to summarize a given text using the Gemini Interactions API.

Usage:
    python -m tools.gemini_summarize "<text>"

The script reads the GEMINI_API_KEY environment variable for authentication.
"""

import os
import sys
from typing import List

# Ensure the google-genai package is available
try:
    import google.generativeai as genai
except ImportError:
    raise ImportError("google-generativeai SDK not installed. Run `pip install -U google-genai`.")

def summarize(text: str) -> str:
    """Generate a concise summary of the provided text using Gemini.

    Args:
        text: The input text to summarize.
    Returns:
        A summary string.
    """
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise EnvironmentError("GEMINI_API_KEY environment variable not set.")

    # Initialize the client
    genai.configure(api_key=api_key)
    # Use the latest model for text generation
    model = genai.GenerativeModel("gemini-1.5-flash")
    # Prompt for summarization
    prompt = f"Summarize the following text in 2-3 concise sentences:\n\n{text}"
    response = model.generate_content(prompt)
    # The response may contain multiple parts; join them
    summary = response.text.strip()
    return summary

def main(args: List[str] = None):
    if args is None:
        args = sys.argv[1:]
    if not args:
        print("Usage: python -m tools.gemini_summarize \"<text>\"")
        sys.exit(1)
    text = " ".join(args)
    try:
        summary = summarize(text)
        print("Summary:")
        print(summary)
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)

if __name__ == "__main__":
    main()
