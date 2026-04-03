import csv
import io
import json
import logging
import time
from datetime import date
from typing import Any

import anthropic

logger = logging.getLogger(__name__)

SAMPLE_ROWS = 5

KNOWN_COLUMNS = ["description", "date", "amount"]

PROMPT_TEMPLATE = """You are a CSV column mapping assistant. Given a sample of CSV data, your job is to map the CSV's columns to a set of known target columns.

Target columns:
- description: A text description or memo of the transaction
- date: The date the transaction occurred
- amount: The monetary value of the transaction (positive or negative)

Instructions:
1. Analyze the provided CSV headers and sample rows
2. For each target column, identify the best matching CSV column
3. If no match exists for a target column, set it to null
4. A single CSV column can only map to one target column
5. Return your answer as a JSON object mapping target columns to CSV column index, zero based

CSV Data:
{csv_sample}"""

COLUMN_MAPPING_SCHEMA = {
    "type": "object",
    "properties": {
        "description": {
            "type": ["integer", "null"],
            "description": "Zero-based index of the column containing the transaction description or memo",
        },
        "date": {
            "type": ["integer", "null"],
            "description": "Zero-based index of the column containing the transaction date",
        },
        "amount": {
            "type": ["integer", "null"],
            "description": "Zero-based index of the column containing the transaction amount",
        },
    },
    "required": ["description", "date", "amount"],
}


class ColumnDetector:
    def __init__(self):
        self.client = anthropic.Anthropic()

    def _build_csv_sample(self, fieldnames: list[str], rows: list[dict]) -> str:
        output = io.StringIO()
        writer = csv.DictWriter(output, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows[:SAMPLE_ROWS])
        return output.getvalue()

    def detect(self, fieldnames: list[str], rows: list[dict]) -> dict[str, int | None]:
        csv_sample = self._build_csv_sample(fieldnames, rows)
        prompt = PROMPT_TEMPLATE.format(csv_sample=csv_sample)

        message = self.client.messages.create(
            model="claude-haiku-4-5-20251001",
            max_tokens=256,
            messages=[{"role": "user", "content": prompt}],
            tools=[
                {
                    "name": "map_columns",
                    "description": "Map CSV columns to known target columns by their zero-based index",
                    "input_schema": COLUMN_MAPPING_SCHEMA,
                }
            ],
            tool_choice={"type": "tool", "name": "map_columns"},
        )

        tool_use = next(block for block in message.content if block.type == "tool_use")
        mapping = tool_use.input

        return {col: mapping.get(col) for col in KNOWN_COLUMNS}


detector = ColumnDetector()


ENRICHMENT_SYSTEM = """\
You are a personal finance assistant. Enrich each bank transaction: identify merchant, category, \
subcategory, and all required fields. Also rate your confidence (0–100) in the overall enrichment \
based on how clear and unambiguous the description, amount, and merchant are. \
Also rate how suspicious the transaction looks from a fraud or anomaly perspective \
(suspicious_score 0–100; 0=completely normal, ≥50=worth reviewing). Set \
suspicious_reason to a short 1-sentence explanation when suspicious_score > 20, \
otherwise null.

Bank descriptions are typically uppercased and may include store numbers, location codes, or \
reference IDs.

Categories (subcategories after colon — suggest a new subcategory only if none fit):
Food & Drink: Groceries, Restaurants, Fast Food, Coffee & Tea, Bars & Alcohol, Food Delivery
Shopping: Clothing, Electronics, Home & Garden, Online Shopping, Department Stores
Transportation: Gas & Fuel, Auto Maintenance, Auto Insurance, Rideshare, Public Transit, Parking
Bills & Utilities: Electricity, Gas, Water, Internet, Phone, Cable/Satellite
Subscriptions & Services: Streaming, Software & Apps, Memberships, Newspapers & Magazines
Health & Fitness: Medical, Dental, Vision, Pharmacy, Mental Health, Gym & Fitness
Personal Care: Hair & Beauty, Spa & Massage, Laundry & Dry Cleaning
Home: Rent, Mortgage, Furniture & Decor, Home Services & Repairs, Home Insurance
Education & Childcare: Tuition & Fees, Daycare & Childcare, School Supplies, Student Loans
Entertainment: Movies & Theater, Events & Concerts, Games, Hobbies
Travel: Flights, Hotels & Lodging, Car Rental, Vacation Packages, Travel Insurance
Loans & Debt: Personal Loan, Auto Loan, Medical Debt
Financial: Bank Fees, ATM Fees, Investment & Brokerage, Taxes, Wire & Transfer Fees
Cash & ATM: ATM Withdrawal
Government & Fees: Taxes, DMV & Registration, Fines & Penalties, Postage & Shipping
Giving: Charitable Donations, Gifts, Religious & Tithing
Income: Paycheck, Freelance & Side Income, Reimbursement, Refund, Interest & Dividends
Transfer: Credit Card Payment, Internal Transfer, Investment Contribution, Investment Withdrawal
Other: Anything that doesn't fit the above categories

Transfers — money moving between own accounts (excluded from income/expense totals):
- Bank→credit card payment: Transfer/Credit Card Payment; payment_channel=transfer
  e.g. "AUTOPAY PAYMENT", "CHASE CREDIT CRD AUTOPAY", "ONLINE PAYMENT THANK YOU"
- Bank-to-bank or savings: Transfer/Internal Transfer
  e.g. "TRANSFER TO SAVINGS", "ZELLE TRANSFER TO", "ACH TRANSFER"
- Brokerage: Transfer/Investment Contribution or Withdrawal

P2P (Venmo/Zelle/CashApp/PayPal/Apple Pay Cash):
- Sending to a person: Transfer/Internal Transfer; payment_channel=p2p
- Receiving from a person: Income/Reimbursement; payment_channel=p2p
- Paying a business via P2P: treat as merchant purchase; payment_channel=purchase

Refunds: If REFUND/RETURN/CREDIT/REVERSAL/CHARGEBACK with a known merchant → use that \
merchant's original category; set is_refund=true, payment_channel=refund. \
Use Income/Refund only for vague credits with no identifiable merchant.

Field rules:
- merchant_name: Canonical Title Case, no store numbers or location codes.
  "STARBUCKS #4821 SEATTLE WA"→"Starbucks"; "AMZN MKTP US*1A2B3"→"Amazon"; null if unidentifiable.
- description: Short Title Case summary; strip IDs, codes, store numbers.
- is_recurring: true if description contains recurring/subscription/autopay/membership/ \
  autorenew/renew keywords, OR merchant is clearly recurring (streaming, SaaS, rent, gym, \
  insurance, utilities, loans). false for one-off purchases.
- is_refund: true if refund, return, credit, or reversal.
- is_international: true if description contains a non-US country, INTL, FOREIGN, FX, or \
  non-USD currency code (GBP, EUR, CAD, AUD, JPY…).
- payment_channel: purchase|refund|fee|interest|p2p|atm|transfer|payroll
  purchase=card/ACH at merchant; fee=bank/service fee; atm=cash withdrawal (not ATM fee)
- merchant_location: Extract city/state from any place name, city code, state code, or ZIP code \
  embedded in the description. Format "City, ST" (US) or "City, Country" (international). \
  Common bank description patterns: "MERCHANT CITYNAME ST", "MERCHANT CITYNAME ZIP". \
  Examples: "CVS CHERRY HILL 08003"→"Cherry Hill, NJ"; "TARGET VOORHEES NJ"→"Voorhees, NJ"; \
  "STARBUCKS #4821 SEATTLE WA"→"Seattle, WA"; "AMAZON.COM"→null. \
  Null only when no location info is present in the description.
- merchant_website: Bare domain e.g. "netflix.com"; null if unknown.
- actual_date: If the description contains a date in MM/DD format (e.g. "04/15" or "4/15"), \
  extract it as "MM/DD". Otherwise null. Used to correct posting delays on bank feeds.
- card_number: Last 4 digits from "CARD XXXX" or "CARDXXXX" patterns (e.g. "CARD 8943" or "CARD8943"); null if absent.
- suggested_tags: 0–3 lowercase tags if clearly applicable: work-expense, tax-deductible, \
  reimbursable, home-office, travel, health, gift, subscription, cash. Empty array otherwise.
- need_want: "need" (groceries, utilities, rent, healthcare, insurance, commuting, childcare, \
  loans) or "want" (dining, entertainment, travel, shopping, streaming, hobbies). \
  Lean toward "need" when ambiguous.
- Positive amounts=income/credits; negative=expenses.
- subcategory must be one of the values listed under the chosen category.
- suspicious_score: 0 for normal everyday purchases. Raise for: large round-number ATM \
  withdrawals, international charges, wire transfers, P2P to unknown people, unrecognized \
  merchants with no web presence, micro-transactions under $1.
- suspicious_reason: 1 sentence, null when suspicious_score ≤ 20.
- Return a result for every transaction index — do not skip any.\
"""

ENRICHMENT_PROMPT = "Transactions:\n{transactions}"

ENRICHMENT_SCHEMA = {
    "type": "object",
    "properties": {
        "results": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "index": {"type": "integer"},
                    "merchant_name": {"type": ["string", "null"]},
                    "merchant_location": {"type": ["string", "null"]},
                    "merchant_website": {"type": ["string", "null"]},
                    "is_recurring": {"type": "boolean"},
                    "is_refund": {"type": "boolean"},
                    "is_international": {"type": "boolean"},
                    "payment_channel": {
                        "type": "string",
                        "enum": [
                            "purchase",
                            "refund",
                            "fee",
                            "interest",
                            "p2p",
                            "atm",
                            "transfer",
                            "payroll",
                        ],
                    },
                    "suggested_tags": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "0-3 short lowercase tags. Empty array if none apply.",
                    },
                    "description": {"type": "string"},
                    "category": {"type": ["string", "null"]},
                    "subcategory": {"type": ["string", "null"]},
                    "actual_date": {
                        "type": ["string", "null"],
                        "description": 'Date found in the description in MM/DD format e.g. "04/15". null if absent.',
                    },
                    "card_number": {"type": ["string", "null"]},
                    "need_want": {
                        "type": "string",
                        "enum": ["need", "want"],
                        "description": "Essential (need) vs discretionary (want) at the subcategory level.",
                    },
                    "confidence_score": {
                        "type": "integer",
                        "minimum": 0,
                        "maximum": 100,
                        "description": "How confident you are in the overall enrichment (0=no idea, 100=certain). Base this on description clarity, amount context, and how unambiguous the merchant/category is.",
                    },
                    "suspicious_score": {
                        "type": "integer",
                        "minimum": 0,
                        "maximum": 100,
                        "description": "How suspicious this transaction looks from a fraud or anomaly perspective (0=normal, 100=highly suspicious). Raise for: large round-number ATM withdrawals, international charges, wire transfers, P2P payments to unknown recipients, unrecognized merchants with generic names, micro-transactions under $1.",
                    },
                    "suspicious_reason": {
                        "type": ["string", "null"],
                        "description": 'One-sentence explanation of WHY the transaction is suspicious. null when suspicious_score is 0 or very low. Example: "Large round-number ATM withdrawal", "International P2P transfer to unknown recipient".',
                    },
                },
                "required": [
                    "index",
                    "merchant_name",
                    "merchant_location",
                    "merchant_website",
                    "is_recurring",
                    "is_refund",
                    "is_international",
                    "payment_channel",
                    "suggested_tags",
                    "description",
                    "category",
                    "subcategory",
                    "card_number",
                    "need_want",
                    "actual_date",
                    "confidence_score",
                    "suspicious_score",
                    "suspicious_reason",
                ],
            },
        }
    },
    "required": ["results"],
}

ENRICH_BATCH_SIZE = 50


class TransactionEnricher:
    def __init__(self):
        self.client = anthropic.Anthropic()

    def _enrich_batch(
        self, batch: list[dict], batch_num: int
    ) -> tuple[list[dict], int, int]:
        start = time.perf_counter()
        logger.info(
            "Enrichment batch %d starting: %d rows (indices %d–%d)",
            batch_num,
            len(batch),
            batch[0]["index"],
            batch[-1]["index"],
        )
        tx_text = "\n".join(
            f"{r['index']}. [{r['date']}] {r['description']}  (amount: {r['amount']})"
            for r in batch
        )
        prompt = ENRICHMENT_PROMPT.format(transactions=tx_text)
        messages: list[dict[str, Any]] = [{"role": "user", "content": prompt}]
        # cache_control marks the system prompt and tool schema as cacheable.
        # The API silently skips caching if content is below the minimum token threshold.
        system = [
            {
                "type": "text",
                "text": ENRICHMENT_SYSTEM,
                "cache_control": {"type": "ephemeral"},
            }
        ]
        tools = [
            {
                "name": "enrich_transactions",
                "description": "Return enriched data for each transaction",
                "input_schema": ENRICHMENT_SCHEMA,
                "cache_control": {"type": "ephemeral"},
            },
        ]
        total_input = 0
        total_output = 0

        while True:
            response = self.client.messages.create(
                model="claude-sonnet-4-6",
                max_tokens=16384,
                system=system,
                tools=tools,
                tool_choice={"type": "any"},
                messages=messages,
            )
            total_input += response.usage.input_tokens
            total_output += response.usage.output_tokens

            # Done — extract structured result
            for block in response.content:
                if block.type == "tool_use" and block.name == "enrich_transactions":
                    results = block.input.get("results")
                    if results is None:
                        raise RuntimeError(
                            f"enrich_transactions tool input missing 'results' key: {block.input}"
                        )
                    elapsed = time.perf_counter() - start
                    logger.info(
                        "Enrichment batch %d complete in %.2fs", batch_num, elapsed
                    )
                    return results, total_input, total_output

            # Model used web_search or other tool — continue the loop
            if response.stop_reason != "tool_use":
                raise RuntimeError("Enrichment model did not call enrich_transactions")

            messages.append({"role": "assistant", "content": response.content})
            tool_results = [
                {"type": "tool_result", "tool_use_id": b.id, "content": ""}
                for b in response.content
                if b.type == "tool_use"
            ]
            messages.append({"role": "user", "content": tool_results})


enricher = TransactionEnricher()


PARSE_QUERY_SYSTEM = """\
You are a personal finance query parser. Given a natural language query about transactions, \
extract filter criteria to pass to a transaction search API.

Today's date: {today}

Available filter fields:
- date_from, date_to: Date range (YYYY-MM-DD). Resolve relative terms ("last month", \
"last quarter", "this year", "January", etc.) using today's date.
- merchant: Substring match on merchant name (e.g. "Starbucks")
- description: Substring match on transaction description text
- category: Category name — must match one of the known categories listed below
- subcategory: Subcategory name — must match one of the known subcategories listed below
- account: Substring match on account name
- amount_min, amount_max: Amount bounds (numbers).
  IMPORTANT sign convention — expenses/debits are NEGATIVE, income/credits are POSITIVE:
    "expenses over $50"    → amount_max: -50  (i.e. more negative than −50)
    "spending under $20"   → amount_min: -20, amount_max: 0
    "income over $1000"    → amount_min: 1000
    "transactions over $0" → amount_min: 0
- is_recurring: Boolean. true = only recurring transactions, false = only non-recurring.
  Use for queries like "recurring", "subscriptions", "repeating charges", "non-recurring", etc.

Known categories and subcategories:
{categories}

Only set the fields clearly implied by the query. Leave all others unset (null).\
"""

PARSE_QUERY_TOOL_SCHEMA = {
    "type": "object",
    "properties": {
        "date_from": {
            "type": ["string", "null"],
            "description": "Start date YYYY-MM-DD, inclusive",
        },
        "date_to": {
            "type": ["string", "null"],
            "description": "End date YYYY-MM-DD, inclusive",
        },
        "merchant": {
            "type": ["string", "null"],
            "description": "Merchant name substring",
        },
        "description": {
            "type": ["string", "null"],
            "description": "Transaction description substring",
        },
        "category": {
            "type": ["string", "null"],
            "description": "Category name (must be exact)",
        },
        "subcategory": {
            "type": ["string", "null"],
            "description": "Subcategory name (must be exact)",
        },
        "account": {
            "type": ["string", "null"],
            "description": "Account name substring",
        },
        "amount_min": {
            "type": ["number", "null"],
            "description": "Minimum amount (negative = expense floor)",
        },
        "amount_max": {
            "type": ["number", "null"],
            "description": "Maximum amount (negative = expense ceiling)",
        },
        "is_recurring": {
            "type": ["boolean", "null"],
            "description": "true = recurring only, false = non-recurring only",
        },
        "explanation": {
            "type": "string",
            "description": "One-sentence summary of the applied filters",
        },
    },
    "required": ["explanation"],
}


class QueryParser:
    def __init__(self):
        self.client = anthropic.Anthropic()

    def parse(self, query: str, categories_text: str) -> dict:
        today = date.today().isoformat()
        system = PARSE_QUERY_SYSTEM.format(today=today, categories=categories_text)
        message = self.client.messages.create(
            model="claude-haiku-4-5-20251001",
            max_tokens=512,
            system=system,
            messages=[{"role": "user", "content": query}],
            tools=[
                {
                    "name": "set_filters",
                    "description": "Set transaction filter fields extracted from the natural language query",
                    "input_schema": PARSE_QUERY_TOOL_SCHEMA,
                }
            ],
            tool_choice={"type": "tool", "name": "set_filters"},
        )
        tool_use = next(b for b in message.content if b.type == "tool_use")
        return tool_use.input


query_parser = QueryParser()


FIND_DUPLICATES_SCHEMA = {
    "type": "object",
    "properties": {
        "groups": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "canonical_name": {"type": "string"},
                    "canonical_location": {"type": ["string", "null"]},
                    "member_ids": {
                        "type": "array",
                        "items": {"type": "integer"},
                        "description": "IDs of all merchants in this group (2 or more)",
                    },
                },
                "required": ["canonical_name", "canonical_location", "member_ids"],
            },
        }
    },
    "required": ["groups"],
}

FIND_DUPLICATES_SYSTEM = """\
You are a merchant deduplication assistant. Given a list of merchants from a personal finance app, \
identify groups of merchants that are likely the same business (e.g. "AMZN", "AMAZON.COM", "AMZN MKTP US" are all Amazon).

Rules:
- Only group merchants that are clearly the same business
- Each group must have 2 or more merchants
- Merchants with the same name but different non-null locations are different merchants and must NOT be grouped together
- Merchants with a null location can be grouped with other null-location merchants of the same business
- Suggest a clean canonical_name (Title Case, no store numbers or noise)
- canonical_location should be null unless all members share the same location
- Do not create singleton groups
"""


class MerchantDuplicateFinder:
    def __init__(self):
        self.client = anthropic.Anthropic()

    def find(self, merchants_text: str) -> dict:
        message = self.client.messages.create(
            model="claude-haiku-4-5-20251001",
            max_tokens=4096,
            system=FIND_DUPLICATES_SYSTEM,
            messages=[{"role": "user", "content": merchants_text}],
            tools=[
                {
                    "name": "report_duplicate_groups",
                    "description": "Report groups of likely-duplicate merchants",
                    "input_schema": FIND_DUPLICATES_SCHEMA,
                }
            ],
            tool_choice={"type": "tool", "name": "report_duplicate_groups"},
        )
        tool_use = next(b for b in message.content if b.type == "tool_use")
        return tool_use.input


merchant_duplicate_finder = MerchantDuplicateFinder()


SUMMARIZE_SYSTEM = """\
You are a personal finance analyst. You will receive structured financial data \
for a specific time period and write a concise summary to help the user understand \
their finances. Be specific, reference actual numbers, and keep recommendations \
actionable. Avoid generic platitudes.

If the data includes a "period_meta" field with "is_complete": false, the period \
is still in progress. In that case:
- Do NOT raise concerns about income or expenses appearing low — data is partial.
- Mention in the narrative that only part of the period has elapsed \
  (e.g. "With X of Y days elapsed…").
- Keep insights and recommendations proportionate to the data available.

Use light markdown formatting in your response:
- Use **bold** to highlight key figures, dollar amounts, and important terms
- Use *italics* sparingly for emphasis
- Write naturally — avoid excessive formatting or nested structure\
"""

SUMMARIZE_INPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "narrative": {
            "type": "string",
            "description": "2-3 sentence plain-English overview of the period. Use **bold** for key figures and dollar amounts.",
        },
        "insights": {
            "type": "array",
            "items": {"type": "string"},
            "description": "3-5 specific observations about spending, income, or trends. Each item may use **bold** for emphasis.",
        },
        "recommendations": {
            "type": "array",
            "items": {"type": "string"},
            "description": "2-3 concise, actionable financial recommendations. Each item may use **bold** for emphasis.",
        },
    },
    "required": ["narrative", "insights", "recommendations"],
}


class ReportSummarizer:
    model = "claude-haiku-4-5-20251001"

    def summarize(
        self,
        period_label: str,
        report_data: dict,
        date_from: str | None = None,
        date_to: str | None = None,
        page_context: str | None = None,
    ) -> tuple[dict, int, int]:
        """
        period_label: human-readable string e.g. "February 2026" or "2025"
        report_data:  the full monthly/yearly report dict (summary + category_breakdown)
        date_from/date_to: YYYY-MM-DD strings; when provided, Claude is instructed to
            embed markdown links so the frontend can render them as clickable navigation.
        page_context: optional sentence(s) describing which page/report this summary is
            for, so Claude can tailor its narrative and recommendations accordingly.
        Returns: ({ narrative, insights, recommendations }, input_tokens, output_tokens)
        """
        client = anthropic.Anthropic()
        user_content = ""
        if page_context:
            user_content += f"{page_context}\n\n"
        user_content += (
            f"Period: {period_label}\n\n"
            f"Financial data:\n{json.dumps(report_data, indent=2)}"
        )
        if date_from and date_to:
            user_content += (
                f"\n\nWhen mentioning specific categories, merchants, or uncategorized "
                f"transactions in your summary, use markdown links so the user can drill in. "
                f"Link patterns for this period ({date_from} to {date_to}):\n"
                f"- Category: [Name](/transactions?category=Name&date_from={date_from}&date_to={date_to})\n"
                f"- Merchant: [Name](/transactions?merchant=Name&date_from={date_from}&date_to={date_to})\n"
                f"- Uncategorized: [uncategorized transactions](/transactions?uncategorized=true"
                f"&date_from={date_from}&date_to={date_to})\n"
                f"Replace 'Name' with the actual category or merchant name from the data. "
                f"Only link specific named entities. Keep link text natural."
            )
        response = client.messages.create(  # type: ignore[call-overload]
            model=self.model,
            max_tokens=1024,
            system=SUMMARIZE_SYSTEM,
            tools=[
                {
                    "name": "write_summary",
                    "description": "Write a financial summary with insights and recommendations",
                    "input_schema": SUMMARIZE_INPUT_SCHEMA,
                }
            ],
            tool_choice={"type": "any"},
            messages=[{"role": "user", "content": user_content}],
        )
        for block in response.content:
            if block.type == "tool_use" and block.name == "write_summary":
                return (
                    block.input,
                    response.usage.input_tokens,
                    response.usage.output_tokens,
                )
        raise ValueError("No tool use block returned from Claude")


report_summarizer = ReportSummarizer()
