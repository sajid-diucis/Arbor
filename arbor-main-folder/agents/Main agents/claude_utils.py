"""
Claude AI Utility via OpenRouter
Provides semantic matching and intelligence across all services
"""

import os
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")
OPENROUTER_API_URL = "https://openrouter.ai/api/v1/chat/completions"
MODEL = "anthropic/claude-haiku-4.5"

def call_claude(prompt, system_prompt="", max_tokens=512):
    """Fast Claude API call via OpenRouter"""
    headers = {
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
        "Content-Type": "application/json",
        "HTTP-Referer": "http://localhost:5000",
        "X-Title": "Arbor Agent System"
    }

    messages = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})
    messages.append({"role": "user", "content": prompt})

    try:
        response = requests.post(
            OPENROUTER_API_URL,
            headers=headers,
            json={"model": MODEL, "messages": messages, "max_tokens": max_tokens},
            timeout=15
        )
        result = response.json()
        if "choices" in result and len(result["choices"]) > 0:
            return {"success": True, "response": result["choices"][0]["message"]["content"]}
        return {"success": False, "error": "No response"}
    except Exception as e:
        return {"success": False, "error": str(e)}


def match_menu_item(user_item_name, menu_dict):
    """
    Semantically match user's item request to actual menu item using Claude.
    user_item_name: "biryani" or "chicken biryani" or "want some biryani"
    menu_dict: {"biryani": {"name": "Chicken Biryani", ...}, ...}
    Returns: matched menu key or None
    """
    menu_items = {k: v.get("name", k) for k, v in menu_dict.items()}

    prompt = f"""You are a menu item matcher. Given a user wants to order something and a list of menu items, find the best match.

User wants: {user_item_name}

Menu items:
{json.dumps(menu_items, indent=2)}

Return ONLY the menu key that matches. If no good match, return "NONE".
Example: If user says "biryani" and menu has "biryani", return "biryani".
"""

    result = call_claude(prompt, "You match user food requests to menu item keys. Be flexible and match variations.")
    if result["success"]:
        matched = result["response"].strip().strip('"')
        if matched in menu_dict:
            return matched
    return None


def match_multiple_items(user_items, menu_dict):
    """
    Match multiple items from user's order to menu items.
    user_items: [{"name": "biryani", "qty": 2}, {"name": "cola", "qty": 1}]
    menu_dict: full menu dictionary
    Returns: list of matched items with menu keys
    """
    prompt = f"""You are a menu item matcher. Match each item the user wants to the correct menu key.

User wants these items:
{json.dumps(user_items, indent=2)}

Menu items (key -> name):
{json.dumps({k: v.get("name", k) for k, v in menu_dict.items()}, indent=2)}

Return a JSON array of matched items. Each item should have the original info plus the matched menu key.
Format: [{{"name": "...", "qty": N, "matched_key": "menu_key"}}]

If no match for an item, omit it from the array or set matched_key to null.
Only return valid matches."""

    result = call_claude(prompt)
    if result["success"]:
        try:
            matched = json.loads(result["response"])
            return matched
        except:
            pass
    return []


def confirm_order_with_ai(customer_request, menu_dict, items_data):
    """
    When user submits an order, use Claude to properly map their items to menu items.
    """
    prompt = f"""Customer ordered:
{json.dumps(items_data, indent=2)}

Menu items:
{json.dumps({k: {"name": v.get("name", k), "price": v.get("price", 0)} for k, v in menu_dict.items()}, indent=2)}

Convert customer items to proper menu format. Return JSON:
{{"items": [{{"id": "menu_key", "qty": N}}], "valid": true/false}}

If customer item doesn't match any menu item well, exclude it."""

    result = call_claude(prompt)
    if result["success"]:
        try:
            return json.loads(result["response"])
        except:
            pass
    return {"items": [], "valid": False}


if __name__ == "__main__":
    # Test
    test_menu = {
        "biryani": {"name": "Chicken Biryani", "price": 250},
        "pizza": {"name": "Margherita Pizza", "price": 450},
        "burger": {"name": "Classic Burger", "price": 180}
    }

    print("Testing Claude matching...")
    match = match_menu_item("I want some biryani", test_menu)
    print(f"Matched 'biryani': {match}")

    match2 = match_menu_item("chicken biryani", test_menu)
    print(f"Matched 'chicken biryani': {match2}")