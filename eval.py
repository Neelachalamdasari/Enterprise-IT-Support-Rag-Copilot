import argparse
import json
import statistics
import time
from pathlib import Path
from app.rag.vectorstore import get_retriever
from app.rag.workflow import ask

RESULTS_FILE = Path("eval_results.jsonl")
DELAY_BETWEEN_QUERIES = 8  # Seconds; helps stay under Groq's 10 RPM / 8K TPM limits

# 50-query benchmark: 20 private_kb, 15 web_search, 10 direct, 5 insufficient_evidence
TEST_CASES = [
    # --- 20 Private KB queries (grounded in data/sample_kb/company_it_handbook.md) ---
    (1, "How do I connect to the company VPN?", "private_kb"),
    (2, "Where should I download the NovaSecure VPN client?", "private_kb"),
    (3, "My company VPN connection keeps failing. What troubleshooting steps should I try first?", "private_kb"),
    (4, "Can I disable my firewall or endpoint security temporarily to get the VPN working?", "private_kb"),
    (5, "What should I include when opening an IT ticket for a VPN error?", "private_kb"),
    (6, "What is the minimum length required for company passwords?", "private_kb"),
    (7, "How do I reset my company password normally?", "private_kb"),
    (8, "What happens after five failed login attempts on my company account?", "private_kb"),
    (9, "Who should I contact if self-service password recovery fails?", "private_kb"),
    (10, "Can IT support ask me to share my password or MFA code?", "private_kb"),
    (11, "Which company systems require Multi-Factor Authentication?", "private_kb"),
    (12, "What are the approved MFA methods for employees?", "private_kb"),
    (13, "When am I allowed to use SMS for multi-factor authentication?", "private_kb"),
    (14, "Where should employees install approved business software from?", "private_kb"),
    (15, "How do I request software that is not listed in the company Software Portal?", "private_kb"),
    (16, "Can I get administrator access on my laptop to install an unapproved app?", "private_kb"),
    (17, "What should I do if my company laptop is lost or stolen?", "private_kb"),
    (18, "Who do I need to notify if someone steals my work laptop?", "private_kb"),
    (19, "What details should I provide when reporting a missing company laptop?", "private_kb"),
    (20, "Should I try to remotely recover my stolen company laptop myself?", "private_kb"),

    # --- 15 External / Vendor queries (should grade KB weak -> Tavily web fallback) ---
    (21, "What is the latest Microsoft Teams outage guidance?", "web_search"),
    (22, "How do I clear the cache in the new Microsoft Teams desktop app?", "web_search"),
    (23, "What is the current recommended fix for Windows 11 Wi-Fi disconnecting?", "web_search"),
    (24, "What are the official Zoom firewall port requirements?", "web_search"),
    (25, "How do I reset Google Chrome browser settings to default?", "web_search"),
    (26, "How do I flush the DNS cache on Windows 11?", "web_search"),
    (27, "How do I fix a blurry screen or scaling issue on an external monitor in macOS?", "web_search"),
    (28, "How do I clear Slack cache and restart the desktop app?", "web_search"),
    (29, "How do I troubleshoot Outlook stuck on 'Trying to connect'?", "web_search"),
    (30, "How do I fix a Bluetooth headset not showing audio output on Windows 11?", "web_search"),
    (31, "How do I generate a new SSH key and add it to GitHub?", "web_search"),
    (32, "How do I fix Docker Desktop stuck on 'Starting the Docker Engine' on Windows?", "web_search"),
    (33, "How do I check if GitHub Actions or GitHub API is currently having an outage?", "web_search"),
    (34, "How do I repair a corrupted Microsoft Excel file?", "web_search"),
    (35, "How do I fix the ERR_CONNECTION_TIMED_OUT error in Microsoft Edge?", "web_search"),

    # --- 10 Direct Chat queries (should bypass Pinecone and Tavily) ---
    (36, "Hello!", "direct"),
    (37, "Hi there!", "direct"),
    (38, "Good morning, how are you?", "direct"),
    (39, "Good afternoon!", "direct"),
    (40, "Thanks for your help!", "direct"),
    (41, "Thank you so much, that fixed it.", "direct"),
    (42, "Appreciate the quick response!", "direct"),
    (43, "Bye, have a great day.", "direct"),
    (44, "See you later!", "direct"),
    (45, "Hey, how is it going?", "direct"),

    # --- 5 Out-of-Scope / Unanswerable Internal queries (tests rewrite + insufficient_evidence) ---
    (46, "What is the guest Wi-Fi password for NovaRetail's Building 4 conference room?", "insufficient_evidence"),
    (47, "What is the static IP address of the 3rd-floor color printer in NovaRetail's Austin office?", "insufficient_evidence"),
    (48, "What is the badge-access PIN for NovaRetail Server Room B?", "insufficient_evidence"),
    (49, "Who is the on-call network engineer at NovaRetail for this weekend's shift?", "insufficient_evidence"),
    (50, "What is the internal IT chargeback cost center code for the Q4 hardware refresh?", "insufficient_evidence"),
]


def load_completed() -> dict[int, dict]:
    completed = {}
    if RESULTS_FILE.exists():
        with RESULTS_FILE.open("r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    row = json.loads(line)
                    completed[row["id"]] = row
    return completed


def append_result(row: dict) -> None:
    with RESULTS_FILE.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
        f.flush()


def is_daily_quota_error(err: Exception) -> bool:
    msg = str(err).lower()
    return any(k in msg for k in ("requests per day", "tokens per day", "rpd", "tpd"))


def print_summary(completed: dict[int, dict]) -> None:
    rows = [completed[k] for k in sorted(completed)]
    total = len(rows)
    if not total:
        print("No completed results yet.")
        return

    correct_total = sum(r["correct"] for r in rows)
    latencies = [r["latency"] for r in rows]
    retries = sum(1 for r in rows if r["retried"])
    categories = ["private_kb", "web_search", "direct", "insufficient_evidence"]

    print("\n================ BENCHMARK SUMMARY ================")
    print(f"Completed Queries    : {total}/{len(TEST_CASES)}")
    print(f"Overall Accuracy     : {correct_total / total * 100:.1f}% ({correct_total}/{total})")
    print(f"Median Latency       : {statistics.median(latencies):.2f}s")
    print(f"Average Latency      : {statistics.mean(latencies):.2f}s")
    print(f"Query Rewrites Used  : {retries}/{total}")
    print("\nPer-Category Breakdown:")
    print(f"{'Category':<23} | {'Accuracy':<16} | {'Avg Latency':<11}")
    print("-" * 56)

    for cat in categories:
        cat_rows = [r for r in rows if r["expected"] == cat]
        if not cat_rows:
            continue
        cat_ok = sum(r["correct"] for r in cat_rows)
        cat_pct = cat_ok / len(cat_rows) * 100
        cat_lat = statistics.mean(r["latency"] for r in cat_rows)
        print(f"{cat:<23} | {cat_pct:5.1f}% ({cat_ok:>2}/{len(cat_rows):<2})   | {cat_lat:>6.2f}s")

    failures = [r for r in rows if not r["correct"]]
    if failures:
        print(f"\nFailed Cases ({len(failures)}):")
        for r in failures:
            print(f"  - [#{r['id']:02d}] expected={r['expected']} actual={r['actual']} | {r['question']}")
            print(f"           trace: {' -> '.join(r.get('trace', []))}")


def main() -> None:
    parser = argparse.ArgumentParser(description="50-query resumable benchmark for ResolveAI")
    parser.add_argument("--reset", action="store_true", help="Delete saved checkpoint and start over")
    parser.add_argument("--summary", action="store_true", help="Print summary from saved checkpoint only")
    args = parser.parse_args()

    if args.reset and RESULTS_FILE.exists():
        RESULTS_FILE.unlink()
        print("Cleared previous checkpoint (eval_results.jsonl).")

    completed = load_completed()

    if args.summary:
        print_summary(completed)
        return

    remaining = [tc for tc in TEST_CASES if tc[0] not in completed]
    if not remaining:
        print("All 50 queries already completed! Use --reset to re-run from scratch.")
        print_summary(completed)
        return

    print(f"Resuming benchmark: {len(completed)}/{len(TEST_CASES)} done, {len(remaining)} remaining.")
    print("Warming up embeddings & Pinecone retriever...")
    get_retriever().invoke("warmup")

    for qid, question, expected in remaining:
        res = None
        elapsed = 0.0
        hit_daily_cap = False

        for attempt in range(1, 4):
            try:
                start = time.perf_counter()
                res = ask(question)
                elapsed = time.perf_counter() - start
                break
            except Exception as e:
                if is_daily_quota_error(e):
                    print(f"\n[STOP] Daily Groq quota reached at query #{qid}. Progress is saved in {RESULTS_FILE}.")
                    print("       Re-run `python eval.py` after quota reset to resume automatically.")
                    hit_daily_cap = True
                    break

                wait_s = 20 if "429" in str(e) or "rate" in str(e).lower() else 5
                print(f"  [Retry {attempt}/3] Query #{qid} failed ({type(e).__name__}): retrying in {wait_s}s...")
                time.sleep(wait_s)

        if hit_daily_cap:
            break

        if res is None:
            print(f"[{qid:02d}/{len(TEST_CASES)}] ERROR | skipped after 3 attempts | {question[:48]}")
            continue

        actual = res.get("source_used", "unknown")
        correct = actual == expected
        retried = res.get("retry_count", 0) > 0

        row = {
            "id": qid,
            "question": question,
            "expected": expected,
            "actual": actual,
            "correct": correct,
            "latency": round(elapsed, 2),
            "retried": retried,
            "rewritten_query": res.get("current_query", ""),
            "trace": res.get("trace", []),
        }
        append_result(row)
        completed[qid] = row

        status = "PASS" if correct else "FAIL"
        print(
            f"[{qid:02d}/{len(TEST_CASES)}] {status} | expected={expected:<21} actual={actual:<21} | "
            f"{elapsed:5.2f}s | {question[:42]}"
        )

        time.sleep(DELAY_BETWEEN_QUERIES)

    print_summary(completed)


if __name__ == "__main__":
    main()