"""
OpenRouter + Google ADK Configuration
"""
import os
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# OpenRouter API Key
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")

# OpenRouter Base URL
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"

# Set environment variables
os.environ["OPENROUTER_API_KEY"] = OPENROUTER_API_KEY

# Google ADK Model Configuration for OpenRouter
from google.adk.models import Gemini

def create_openrouter_model(model_name: str = "google/gemini-2.5-flash"):
    """Create a Gemini model instance configured for OpenRouter."""
    return Gemini(
        model=model_name,
        base_url=OPENROUTER_BASE_URL,
        api_key=OPENROUTER_API_KEY,
    )
