import os

from aifirewall import OpenAI

# Your Railway gateway URL
client = OpenAI(
    api_key=os.environ["OPENAI_API_KEY"],
    firewall_url="https://llmintercept-production.up.railway.app",
    firewall_api_key=os.environ["FIREWALL_API_KEY"]
)

# Test: Try to send a secret (should be blocked)
print("Testing firewall...")
try:
    response = client.chat.completions.create(
        model="gpt-3.5-turbo",
        messages=[{"role": "user", "content": "My AWS key is AKIAIOSFODNN7EXAMPLE"}]
    )
    print("FAILED - Secret got through!")
except Exception as e:
    print("SUCCESS - Firewall blocked it!")
    print(f"Error: {e}")
