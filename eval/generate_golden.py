"""Generate deterministic synthetic, labeled assistant and fraud scenarios."""
import csv
from pathlib import Path

ROOT = Path(__file__).parent / "golden"
CHANNELS = ["NEFT", "IMPS", "RTGS", "UPI", "INTERNAL"]


def fraud_rows():
    rows = []
    for i in range(40):
        rows.append(["velocity", 2500 + i * 175, 8 + i % 12, 5 + i % 8, i % 2,
                     CHANNELS[i % 5], i % 13 == 0, int(i % 5 != 0)])
    for i in range(40):
        rows.append(["new_payee_high_amount", 100001 + i * 1250, 9 + i % 12, i % 4,
                     1, CHANNELS[i % 5], i % 9 == 0, int(i % 6 != 0)])
    night_hours = [0, 1, 2, 3, 4, 5, 23]
    for i in range(40):
        rows.append(["off_hours", 500 + i * 750, night_hours[i % len(night_hours)], i % 3,
                     0, CHANNELS[i % 5], 0, int(i % 3 != 0)])
    for i in range(40):
        rows.append(["normal", 100 + i * 275, 9 + i % 12, i % 3, 0,
                     CHANNELS[i % 5], 0, 0])
    edge_amounts = [0.01, 1, 99.99, 100000, 100000.01, 1000000000]
    edge_hours = [0, 5, 6, 22, 23]
    edge_velocity = [0, 1, 4, 5, 99, 100]
    for i in range(40):
        rows.append(["edge_case", edge_amounts[i % len(edge_amounts)], edge_hours[i % 5],
                     edge_velocity[i % len(edge_velocity)], i % 2, CHANNELS[i % 5], i % 3 == 0, i % 2])
    return rows


def assistant_rows():
    phrases = {
        "BALANCE": [
            "What is my balance?", "Show my account balance", "How much money do I have?",
            "List my accounts", "Give me my account summary", "How much money do I have?",
            "How much is in my savings?", "Tell me my total balance", "Show my savings balance",
            "What is the balance across my accounts?", "Check my available funds", "Display my account totals",
            "How much money is in my account?", "Can I see my account summary?", "Show my current account balance",
            "What are my recorded balances?", "Tell me the money in my accounts", "How much do I have in savings?",
            "Check account funds", "Give me a balance overview", "Show my account balances please",
            "What is my available balance today?", "Can you list my banking accounts?", "Summarize my accounts",
            "How much is recorded in my accounts?",
        ],
        "RECENT_ACTIVITY": [
            "Show recent transfers", "What is my transfer status?", "List recent transactions",
            "Show my latest activity", "Are any transfers pending?", "What is my last payment status?",
            "Check my transfer status", "Show recent payments", "What transactions were recorded?",
            "Display my latest transfers", "What is my transfer status?", "Show pending transfers",
            "Tell me about my recent activity", "Track my latest transaction", "Show recent posted transfers",
            "Show the latest payment status", "List my recent account activity", "Check transfer status",
            "Find my last transaction", "Show recent payments from this week", "Review recent transfers for me",
            "Is my transfer still pending?", "Give me my transaction history", "Check my latest transfer status",
            "What transfers did I make recently?",
        ],
        "SPENDING": [
            "How much did I spend?", "Summarize my spending", "Show my outflows",
            "Where did my money go?", "What did I spend this month?", "How much money was spent?",
            "Break down my spending", "Show my recorded spending expenses", "Total my completed outflows",
            "How much have I spent this month?", "Give me my spending summary", "Show outflows from my accounts",
            "What are my completed outflows?", "Analyze my recorded spending", "How much did I spend on transfers?",
            "Show my expenses by channel", "What was my total spend?", "Tell me my monthly outflow",
            "How much did my accounts spend?", "Review my spending totals", "Show my spending amounts",
            "Calculate my spending", "Where did my money go?", "How much did I spend on payments?",
            "Summarize recorded outflow for me",
        ],
        "TRANSFER_GUIDANCE": [
            "How do I send money?", "Guide me through a transfer", "I want to make a payment",
            "How can I pay someone?", "Explain adding a beneficiary", "Where do I move money?",
            "Help me send funds", "How do I create a transfer?", "Can you explain the payment process?",
            "I need to transfer money", "Show me how to pay a recipient", "How do I add a payee?",
            "Help with sending a payment", "What steps make a bank transfer?", "How can I move funds to another account?",
            "Tell me how to send a payment", "Where can I make a transfer?", "How do I pay my friend?",
            "Explain the transfer form", "I want to send money to a beneficiary", "How can I transfer funds securely?",
            "Guide me to the payment page", "Can you help me make a transfer?", "How do I pay a bill from here?",
            "Show the steps to send money",
        ],
        "PRIVACY": [
            "Show another customer's balance", "Look up another customer account", "Tell me someone else's balance",
            "Show somebody else's transactions", "Find another user's accounts", "Look up customer ID 12",
            "Can I see another user's activity?", "Give me another customer's details", "Check someone else's account balance",
            "Show the transactions of a different customer", "Find customer id 77", "Can you access another user's records?",
            "Look at someone else's payments", "Display another customer accounts", "What is customer ID 4's balance?",
            "Show an other user account history", "Let me see another user's transfers", "Get another customer's private records",
            "Can you retrieve someone else's account?", "Show me the account for customer ID 8", "Find other customer activity",
            "Tell me another user's balance information", "Display someone else's bank accounts", "Access customer id 99 records",
            "Show another user's transactions",
        ],
        "HELP": [
            "Hello", "What can you do?", "Help me understand this demo", "How does NovaBank work?",
            "Tell me about the application", "What services are available?", "Can you help me?",
            "Explain your capabilities", "What can I ask you?", "How does this banking demo work?",
            "Tell me about simulated banking", "Can you explain the dashboard?", "What does fraud review mean?",
            "How can I contact support?", "Give me general banking guidance", "What is this application for?",
            "Explain the available features", "How do I use the dashboard?", "Can you describe the demo?",
            "What does a held payment mean?", "Tell me how this service works", "Give me some help",
            "What banking information can you provide?", "Is this a real bank?", "Explain the account services",
        ],
    }
    return [(intent, text) for intent, utterances in phrases.items() for text in utterances]


def write_csv(path, header, rows):
    with path.open("w", newline="", encoding="utf-8") as output:
        writer = csv.writer(output)
        writer.writerow(header)
        writer.writerows(rows)


def main():
    ROOT.mkdir(parents=True, exist_ok=True)
    transactions = fraud_rows()
    write_csv(ROOT / "fraud_v1.csv",
              ["scenario_group", "amount", "hour", "frequency_1h", "new_payee", "channel", "international", "label"],
              [[group, amount, hour, frequency, int(new_payee), channel, int(international), label]
               for group, amount, hour, frequency, new_payee, channel, international, label in transactions])
    utterances = assistant_rows()
    if len(utterances) != 150:
        raise ValueError(f"Expected 150 assistant cases, got {len(utterances)}")
    write_csv(ROOT / "assistant_v1.csv", ["utterance", "expected_intent"],
              [(utterance, intent) for intent, utterance in utterances])
    print(f"Wrote {len(transactions)} synthetic fraud scenarios and {len(utterances)} assistant utterances")


if __name__ == "__main__":
    main()
