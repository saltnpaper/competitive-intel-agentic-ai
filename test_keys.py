import os
from dotenv import load_dotenv

load_dotenv()

# --- Tavily Test ---
try:
    from tavily import TavilyClient
    client = TavilyClient(api_key=os.getenv("TAVILY_API_KEY"))
    results = client.search(query="Snowflake company", max_results=1)
    title = results["results"][0]["title"]
    print(f"Tavily result: {title}")
    print("Tavily: PASS")
except Exception as e:
    print(f"Tavily error: {e}")
    print("Tavily: FAIL")

# --- Gemini Test ---
try:
    from langchain_google_genai import ChatGoogleGenerativeAI
    llm = ChatGoogleGenerativeAI(
        model="gemini-2.5-flash",
        google_api_key=os.getenv("GOOGLE_API_KEY"),
    )
    response = llm.invoke("say hello")
    print(f"Gemini response: {response.content}")
    print("Gemini: PASS")
except Exception as e:
    print(f"Gemini error: {e}")
    print("Gemini: FAIL")
