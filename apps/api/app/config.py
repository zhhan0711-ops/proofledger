import os

DATABASE_URL = os.getenv(
    "DATABASE_URL", "sqlite:///./proofledger.db"
)
SANDBOX_REVIEWER = "sandbox.reviewer@proofledger.local"
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-6.1-sol")

