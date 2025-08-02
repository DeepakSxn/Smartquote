import re
from dataclasses import dataclass
from typing import List, Optional, Tuple

import pandas as pd

# ------------------------
# Data container
# ------------------------
@dataclass
class CatalogueItem:
    internal_ref: str
    description: str
    grade: str  # normalized/parsed grade
    shape: Optional[str]
    thickness_numeric: Optional[float]
    cost: Optional[float]


# ------------------------
# Grade normalization / compatibility
# ------------------------
def canonical_grade(g: str) -> str:
    if not g:
        return ""
    g_upper = g.upper()
    # Keep exact H variants separate (316H != 316)
    if re.fullmatch(r"\d{3,4}H", g_upper):
        return g_upper
    # Handle slash forms like 316/316L -> base '316'
    if "/" in g_upper:
        parts = g_upper.split("/")
        # if any part ends with H, treat that specially
        for p in parts:
            if p.endswith("H"):
                return p
        base = parts[0]
        if base.endswith("L"):
            base = base[:-1]
        return base
    # Drop trailing L (304L -> 304), but keep H
    if g_upper.endswith("L") and len(g_upper) > 1:
        return g_upper[:-1]
    return g_upper


def grade_compatible(requested: str, candidate: str) -> bool:
    if not requested or not candidate:
        return False
    return canonical_grade(requested) == canonical_grade(candidate)


# ------------------------
# Helpers for grade inference from description
# ------------------------
def infer_grade_from_description(desc: str) -> str:
    desc_up = desc.upper()
    # prioritized patterns
    patterns = [
        "316/316L",
        "304/304L",
        "317/317L",
        "316H",
        "316L",
        "316",
        "304H",
        "304L",
        "304",
        "317L",
        "317",
        "2507",
        "2205",
    ]
    for pattern in patterns:
        if pattern in desc_up:
            if "/" in pattern:
                return pattern.split("/")[0]
            return pattern
    # fallback: first occurrence like 3-4 digit with optional H/L
    m = re.search(r"\b(\d{3,4}(?:H|L)?)\b", desc_up)
    if m:
        return m.group(1)
    return ""


# ------------------------
# Catalogue loader
# ------------------------
def load_catalogue(path: str) -> List[CatalogueItem]:
    df = pd.read_excel(path)
    items: List[CatalogueItem] = []
    for _, row in df.iterrows():
        desc: str = (row.get("Product Desc", "") or "").strip()
        ir: str = (row.get("Internal Reference", "") or "").strip()
        cost_raw = row.get("Cost", None)
        cost = None if pd.isna(cost_raw) else cost_raw

        # Infer grade from description (preferred) then fallback to any digit pattern
        grade = infer_grade_from_description(desc)

        # Normalize shape from description
        shape = None
        if re.search(r"\bPLATE\b", desc, re.IGNORECASE):
            shape = "PLATE"
        elif re.search(r"\bSHEET\b", desc, re.IGNORECASE):
            shape = "SHEET"
        elif re.search(r"\bROUND BAR\b", desc, re.IGNORECASE):
            shape = "BAR"
        elif re.search(r"\bBAR\b", desc, re.IGNORECASE):
            shape = "BAR"
        elif re.search(r"\bPIPE\b", desc, re.IGNORECASE):
            shape = "PIPE"

        # Thickness extraction from description with fallback
                # Thickness extraction from description with fallback
        thickness_numeric: Optional[float] = None
        work = desc.replace("¾", "3/4").replace("½", "1/2").replace("¼", "1/4")
        # First, attempt to capture thickness tied to keywords (e.g., "1/4\" THK", "2.00'' THICK")
        priority_match = re.search(
            r"(\d+/\d+|\d+\.\d+|\d+)(?=[\"”']*\s*(?:THICK\b|THK\b|TK\b))",
            work,
            re.IGNORECASE,
        )
        if priority_match:
            val = priority_match.group(1)
            if "/" in val:
                num, denom = val.split("/")
                try:
                    thickness_numeric = float(num) / float(denom)
                except ZeroDivisionError:
                    thickness_numeric = None
            else:
                try:
                    thickness_numeric = float(val)
                except:
                    thickness_numeric = None
        else:
            # fallback: fraction first
            frac_match = re.search(r"(\d+/\d+)", work)
            if frac_match:
                num, denom = frac_match.group(1).split("/")
                try:
                    thickness_numeric = float(num) / float(denom)
                except ZeroDivisionError:
                    thickness_numeric = None
            if thickness_numeric is None:
                dec_match = re.search(r"(\d+\.\d+)", work)
                if dec_match:
                    try:
                        thickness_numeric = float(dec_match.group(1))
                    except:
                        thickness_numeric = None
            # NEW: capture bare integer thickness like '2"' if nothing else matched
            if thickness_numeric is None:
                int_match = re.search(r"(\d+)(?=(?:\"|”))", work)
                if int_match:
                    try:
                        thickness_numeric = float(int_match.group(1))
                    except:
                        thickness_numeric = None


        items.append(
            CatalogueItem(
                internal_ref=ir,
                description=desc,
                grade=grade,
                shape=shape,
                thickness_numeric=thickness_numeric,
                cost=cost,
            )
        )
    return items


# ------------------------
# Quote line parser
# ------------------------
def parse_quote_line(line: str) -> Tuple[str, Optional[str], Optional[float]]:
    normalized = line.replace("–", "-")
    # Extract grade candidate (e.g., 316, 316H, 316/316L)
    grade = ""
    candidates = re.findall(r"(\d{3,4}(?:/[0-9]{3,4}L?)?[A-Z]*?)", normalized.upper())
    for cand in candidates:
        if cand.startswith("240"):  # skip SA240
            continue
        if cand.endswith("SS") and len(cand) > 2:
            cand = cand[:-2]
        grade = cand
        break

    # Infer shape
    shape = None
    if re.search(r"\bPLATE\b", normalized, re.IGNORECASE):
        shape = "PLATE"
    elif re.search(r"\bSHEET\b", normalized, re.IGNORECASE):
        shape = "SHEET"
    elif re.search(r"\bBAR\b", normalized, re.IGNORECASE):
        shape = "BAR"
    elif re.search(r"\bPIPE\b", normalized, re.IGNORECASE):
        shape = "PIPE"

    # Fallback heuristics for shape
    if shape is None:
        if re.search(r"\bA?SA?240\b", normalized, re.IGNORECASE):
            shape = "PLATE"
        elif re.search(
            r"\d+\.?\d*(?:\"|”|”)?\s*[xX×]\s*\d+\.?\d*(?:\"|”|”)?", normalized
        ) and not re.search(r"ROUND|BAR|PIPE|TUBE", normalized, re.IGNORECASE):
            shape = "PLATE"

    # Thickness extraction, with priority for thickness keyword proximity
    thickness: Optional[float] = None
    work = normalized.replace("¾", "3/4").replace("½", "1/2").replace("¼", "1/4")
    # Priority: number before THICK/THK/TK
    prio = re.search(
        r"(\d+/\d+|\d+\.\d+|\d+)(?=[\"”']*\s*(?:THICK\b|THK\b|TK\b))", work, re.IGNORECASE
    )
    if prio:
        val = prio.group(1)
        if "/" in val:
            num, denom = val.split("/")
            try:
                thickness = float(num) / float(denom)
            except ZeroDivisionError:
                thickness = None
        else:
            try:
                thickness = float(val)
            except:
                thickness = None
    else:
        frac_match = re.search(r"(\d+/\d+)", work)
        if frac_match:
            num, denom = frac_match.group(1).split("/")
            try:
                thickness = float(num) / float(denom)
            except ZeroDivisionError:
                thickness = None
        if thickness is None:
            dec_match = re.search(r"(\d+\.\d+)", work)
            if dec_match:
                try:
                    thickness = float(dec_match.group(1))
                except:
                    thickness = None

    return grade, shape, thickness


# ------------------------
# Matching logic
# ------------------------
def find_matches(
    items: List[CatalogueItem],
    grade: str,
    thickness: Optional[float],
    shape: Optional[str] = None,
    tol: float = 0.005,
) -> List[CatalogueItem]:
    strict = []
    fallback = []

    for item in items:
        # Grade compatibility
        if grade:
            if not grade_compatible(grade, item.grade):
                continue

        # Thickness matching
        if thickness is not None:
            if item.thickness_numeric is None:
                continue
            if abs(item.thickness_numeric - thickness) > tol:
                continue

        # Shape logic: if quote specified shape, first collect those with explicit same shape
        if shape:
            if item.shape and item.shape.upper() == shape.upper():
                strict.append(item)
            elif not item.shape:
                fallback.append(item)
            else:
                continue  # mismatch shape
        else:
            strict.append(item)

    candidates = strict if strict else (fallback if shape else strict)

    # Ranking: prefer standard plate (contains 'PLATE' and not 'MILL EDGE'/'PRODEC'),
    # then other plates, then mill-edge/prodec, then others.
    def score(it: CatalogueItem):
        d = it.description.upper()
        if "PLATE" in d and not any(x in d for x in ["MILL EDGE", "PRODEC"]):
            return 0
        if "PLATE" in d:
            return 1
        if any(x in d for x in ["MILL EDGE", "PRODEC"]):
            return 2
        return 3

    sorted_candidates = sorted(candidates, key=score)
    return sorted_candidates


# ------------------------
# Demo helper
# ------------------------
def demo_from_email(path: str, email_lines: List[str]) -> None:
    items = load_catalogue(path)
    for line in email_lines:
        grade, shape, thickness = parse_quote_line(line)
        matches = find_matches(items, grade, thickness, shape)
        print(f"\nEmail line: {line}")
        print(f"Parsed grade={grade}, shape={shape}, thickness={thickness}")
        if matches:
            print(f"Found {len(matches)} match(es):")
            for m in matches:
                print(f"  {m.internal_ref} | {m.description}")
        else:
            print("No matching products found.")
