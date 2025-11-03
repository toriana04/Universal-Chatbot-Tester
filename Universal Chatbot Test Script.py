# ------------------------------------------------------------
# UNIVERSAL CHATBOT TESTER
# Author: Tori-Ana McNeil
# ------------------------------------------------------------
# Modes:
#   DOM Mode - visible HTML replies
#   API Mode - captures API replies from network
# ------------------------------------------------------------

from playwright.sync_api import sync_playwright
from textblob import TextBlob
import time, pandas as pd, requests, json, os, webbrowser
from datetime import datetime

# === CONFIG ===
config = {
    "url": "https://julius.ai/ai-chatbot",  # change for other bots
    "selectors": {
        "input": [
            "textarea",
            "div[role='textbox']",
            "div[contenteditable='true']",
            "input[type='text']",
            "input",
            "[aria-label*='message']",
            "[placeholder*='message']",
            "[placeholder*='Send']",
            "[data-placeholder]",
            "div[data-lexical-editor]",
            "div[class*='Editor']"
        ],
        "reply": [
            "div[class*='assistant']",
            "div[class*='chat-message']",
            "div[data-message-type='assistant']",
            "div[class*='response']",
            "div[class*='markdown']",
            "div[class*='prose']",
            "p[class*='message']",
            "div[role='presentation'] div"
        ]
    },
    "tests": [
        {"input": "Hello, how are you?", "expected_keywords": ["hello", "hi", "good", "day"]},
        {"input": "Tell me a joke.", "expected_keywords": ["joke", "funny", "laugh"]},
        {"input": "What can you do?", "expected_keywords": ["analyze", "data", "help"]}
    ]
}

# --- Tone helper ---
def get_tone(text):
    s = TextBlob(text).sentiment.polarity
    return "Positive" if s > 0.2 else "Neutral" if s >= -0.2 else "Negative"

# --- DOM reply extractor ---
def get_latest_dom_reply(page, reply_selectors):
    for sel in reply_selectors:
        try:
            if page.locator(sel).count() > 0:
                texts = [t.strip() for t in page.locator(sel).all_inner_texts() if t.strip()]
                visible = [t for t in texts if not any(x in t for x in ["©", "Terms", "Privacy", "Free AI Chatting"])]
                if visible:
                    return visible[-1]
        except:
            continue
    return None

# --- Input detector (new feature) ---
def find_input_candidates(page):
    """Scan the DOM for all possible message input elements."""
    print("\n🔍 Scanning for potential input elements...")
    possible_selectors = [
        "textarea",
        "input",
        "div[role='textbox']",
        "div[contenteditable='true']",
        "[aria-label*='message']",
        "[placeholder]",
        "div[data-lexical-editor]",
        "div[class*='Editor']"
    ]
    found = []
    for sel in possible_selectors:
        try:
            count = page.locator(sel).count()
            if count > 0:
                print(f"✅ Found {count} element(s) for selector: {sel}")
                found.append(sel)
        except Exception as e:
            pass
    if not found:
        print("⚠️ No obvious text input found in DOM.")
    return found

# --- MAIN ---
def run_tester(cfg):
    url = cfg["url"]
    input_selectors = cfg["selectors"]["input"]
    reply_selectors = cfg["selectors"]["reply"]
    tests = cfg["tests"]

    results = []
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False)
        page = browser.new_page()
        print(f"🌐 Opening chatbot at: {url}")
        page.goto(url, timeout=90000)
        time.sleep(8)

        # 🪞 Switch to iframe if one exists
        try:
            for frame in page.frames:
                if "chat" in frame.url or "widget" in frame.url:
                    page = frame
                    print(f"🪞 Switched into iframe: {frame.url}")
                    break
        except Exception as e:
            print("⚠️ No iframe switch needed.")

        # 🔎 Debug: print possible input boxes
        find_input_candidates(page)

        # 🌐 Capture network responses
        messages = []
        def handle_response(response):
            if any(k in response.url for k in ["/api", "/chat", "/conversation", "/message"]):
                try:
                    txt = response.text()
                    if any(k in txt.lower() for k in ["assistant", "response", "message", "content"]):
                        messages.append(txt[:500])
                except:
                    pass
        page.on("response", handle_response)

        for test in tests:
            message = test["input"]
            expected = [w.lower() for w in test["expected_keywords"]]
            print(f"\n💬 Sending: {message}")
            start = time.time()

            textbox = None
            for s in input_selectors:
                try:
                    page.wait_for_selector(s, timeout=10000, state="visible")
                    if page.locator(s).count() > 0:
                        textbox = page.locator(s)
                        textbox.click()
                        textbox.fill("")
                        textbox.type(message)
                        textbox.press("Enter")
                        print(f"✅ Used input selector: {s}")
                        break
                except:
                    continue

            if not textbox:
                print("⚠️ No usable input box found this round.")
                continue

            # Wait and get reply
            time.sleep(10)
            reply = get_latest_dom_reply(page, reply_selectors)
            mode_used = "DOM"

            if not reply and messages:
                reply = messages[-1]
                mode_used = "API"

            if not reply:
                mode_used = "None"
                reply = "[No chatbot reply detected]"

            end = time.time()
            response_time = round(end - start, 2)
            acc = round(sum(1 for w in expected if w in reply.lower()) / len(expected) * 100, 2)
            tone = get_tone(reply)
            passed = acc > 40

            print(f"🤖 [{mode_used}] {reply[:140]}...")
            print(f"→ Time: {response_time}s | Accuracy: {acc}% | Tone: {tone}")

            results.append({
                "Chatbot URL": url,
                "Mode Used": mode_used,
                "User Message": message,
                "Bot Reply": reply,
                "Response Time (s)": response_time,
                "Accuracy (%)": acc,
                "Tone": tone,
                "Passed": passed
            })

        browser.close()

    # --- Save CSV ---
    df = pd.DataFrame(results)
    df.to_csv("chatbot_test_results.csv", index=False)

    # --- Generate HTML ---
    avg_time = df["Response Time (s)"].mean()
    avg_acc = df["Accuracy (%)"].mean()
    passed = df["Passed"].sum()
    failed = len(df) - passed

    html = f"""
    <html><head><style>
    body{{font-family:Arial;margin:40px}}
    table{{border-collapse:collapse;width:100%}}
    th,td{{border:1px solid #ddd;padding:8px}}
    th{{background:#333;color:white}}
    tr:nth-child(even){{background:#f9f9f9}}
    </style></head><body>
    <h1>Chatbot Test Report</h1>
    <p><b>Chatbot URL:</b> {url}</p>
    <p><b>Run Time:</b> {timestamp}</p>
    <p>Passed: {passed} | Failed: {failed} | Avg Response: {avg_time:.2f}s | Avg Accuracy: {avg_acc:.1f}%</p>
    <table><tr><th>Mode</th><th>User Message</th><th>Bot Reply</th><th>Response Time (s)</th><th>Accuracy (%)</th><th>Tone</th><th>Passed</th></tr>
    """
    for _,r in df.iterrows():
        html += f"<tr><td>{r['Mode Used']}</td><td>{r['User Message']}</td><td>{r['Bot Reply'][:250]}</td><td>{r['Response Time (s)']}</td><td>{r['Accuracy (%)']}</td><td>{r['Tone']}</td><td style='color: {'green' if r['Passed'] else 'red'}'>{r['Passed']}</td></tr>"
    html += "</table></body></html>"

    with open("chatbot_test_report.html", "w", encoding="utf-8") as f:
        f.write(html)

    report_path = os.path.abspath("chatbot_test_report.html")
    print("\n✅ Results saved:")
    print(f"📁 {report_path}")
    print("🌐 Opening chatbot_test_report.html...")
    webbrowser.open(f"file://{report_path}")

# Run
run_tester(config)
