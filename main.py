import os
import re
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from typing import List, Optional
from product_parser import load_catalogue, parse_quote_line, find_matches
from dotenv import load_dotenv

import openai
from openai import OpenAI  # new official client

# Load environment variables from .env file
load_dotenv()

# Load OpenAI API key from env
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
if not OPENAI_API_KEY:
    raise RuntimeError("Set OPENAI_API_KEY environment variable.")
client = OpenAI(api_key=OPENAI_API_KEY)

# Load catalogue once
CATALOGUE_PATH = "product.product (21).xlsx"  # adjust as needed
catalogue_items = load_catalogue(CATALOGUE_PATH)

app = FastAPI(title="SmartQuote AI Endpoint")


class QuoteRequest(BaseModel):
    email_text: str  # raw email or multiple quote lines
    user_id: Optional[str] = None  # optional metadata


class MatchDetail(BaseModel):
    internal_ref: str
    description: str
    cost: Optional[float]


class ParsedLine(BaseModel):
    original: str
    grade: str
    shape: Optional[str]
    thickness: Optional[float]
    matches: List[MatchDetail]


class QuoteResponse(BaseModel):
    parsed: List[ParsedLine]
    assistant_reply: str
    # include OpenAI raw payload if helpful
    openai_raw: dict


def _prepare_matches_for_prompt(parsed_lines: List[ParsedLine]) -> str:
    parts = []
    for pl in parsed_lines:
        if pl.matches:
            mm = ", ".join(f"{m.internal_ref} ({m.description})" for m in pl.matches)
            parts.append(f"- \"{pl.original}\" → matched: {mm}")
        else:
            parts.append(f"- \"{pl.original}\" → no matching product (no data).")
    return "\n".join(parts)


@app.post("/quote", response_model=QuoteResponse)
def quote_endpoint(req: QuoteRequest):
    # Split input into lines heuristically (you can refine)
    raw_lines = [line.strip() for line in re.split(r"[\\n\\r]+", req.email_text) if line.strip()]
    parsed_lines = []

    for line in raw_lines:
        grade, shape, thickness = parse_quote_line(line)
        matches_raw = find_matches(catalogue_items, grade, thickness, shape)
        match_details = []
        for m in matches_raw:
            # cost may not exist or be zero
            cost_val = getattr(m, "cost", None)
            match_details.append(MatchDetail(
                internal_ref=m.internal_ref,
                description=m.description,
                cost=cost_val if cost_val is not None else None,
            ))
        parsed_lines.append(ParsedLine(
            original=line,
            grade=grade,
            shape=shape,
            thickness=thickness,
            matches=match_details
        ))

    # Build prompt for OpenAI to generate a human-readable summary
    matches_summary = _prepare_matches_for_prompt(parsed_lines)
    prompt = f"""
You are SmartQuote AI. The user sent the following quote lines. For each line, here are the parsed matches:

{matches_summary}

Respond with a concise quote summary: state which items matched (by internal_ref), note any lines with no data, and suggest next clarifying questions if ambiguity exists (e.g., multiple grade matches or missing shape). Provide it in plain English.
"""

    try:
        response = client.chat.completions.create(
            model="gpt-4",
            messages=[
                {"role": "system", "content": "You are a quoting assistant that uses structured product matches to reply."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.2,
            max_tokens=500,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"OpenAI error: {e}")

    assistant_reply = response.choices[0].message.content.strip() if response.choices else ""

    return QuoteResponse(
        parsed=parsed_lines,
        assistant_reply=assistant_reply,
        openai_raw=response.to_dict() if hasattr(response, "to_dict") else response.__dict__,
    )


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
