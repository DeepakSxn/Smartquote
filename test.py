import sys
from product_parser import load_catalogue, parse_quote_line, find_matches

# Path to your Excel catalogue (adjust if needed)
CATALOGUE_PATH = "product.product (21).xlsx"

# Define test cases: each has the input line and expected internal_refs (can be multiple)
TEST_CASES = [
    {
        "name": "Quote 2 - 3/8 AISI 304 plate",
        "line": '3/8" AISI 304 [96" x 48"]',
        "expected_refs": ["3040375"],  # plate 3/8"
    },
    {
        "name": "Quote 11 - 1/4\" 316/316L plate",
        "line": '1/4” Thk. x 48” x 96”, SA240-316/L Dual Certified',
        "expected_refs": ["3160250"],
    },
    {
        "name": "Quote 4 - 316SS 1.75\" plate",
        "line": '316SS – 1.75" X 2.5" X 72" Long',
        "expected_refs": ["3161750"],
    },
    {
        "name": "Quote 5 - 316L 2.00\" thick plate",
        "line": "316 SS--2.00'' THICK PLATE, SAW CUT---4-1/8'' x 5-1/8''",
        "expected_refs": ["3162000"],
    },
    {
        "name": "Quote 6 - 317L 1/4\" plate",
        "line": 'PLATE - BASKET RING - 10-7/8"" OD x 8-5/8"" ID x 1/4"" THK., SEE DWG A240 317/317L',
        "expected_refs": ["3170250"],
    },
    {
        "name": "Quote 15 - 3/4\" thick 316L plate",
        "line": '3/4" TK X 4" BOD X 2 7/16" ID SA-240-316/316L',
        "expected_refs": ["3160750"],
    },
]

def run():
    items = load_catalogue(CATALOGUE_PATH)
    total = len(TEST_CASES)
    passed = 0

    for tc in TEST_CASES:
        name = tc["name"]
        line = tc["line"]
        expected = tc["expected_refs"]

        grade, shape, thickness = parse_quote_line(line)
        matches = find_matches(items, grade, thickness, shape)

        matched_refs = [m.internal_ref.upper() for m in matches]
        hit = False
        for exp in expected:
            # case-insensitive substring match (because internal refs sometimes vary)
            if any(exp.upper() in mr for mr in matched_refs):
                hit = True
                break

        print(f"\n=== {name} ===")
        print(f"Input line: {line}")
        print(f"Parsed -> grade: {grade}, shape: {shape}, thickness: {thickness}")
        if matches:
            print("Matches returned:")
            for m in matches:
                print(f"  - {m.internal_ref} | {m.description} | cost={m.cost}")
        else:
            print("  No matches returned.")

        if hit:
            print(f"✅ PASS (expected {expected} found in matches)")
            passed += 1
        else:
            print(f"❌ FAIL (expected {expected}, got {matched_refs})")
            # fallback diagnostic: try ignoring grade to see if thickness+shape would yield expected
            fallback = find_matches(items, "", thickness, shape)
            fallback_refs = [f.internal_ref.upper() for f in fallback]
            if any(exp.upper() in fr for fr in fallback_refs):
                print(f"  ⚠️  Found expected '{expected}' when ignoring grade (suggests grade parsing/compatibility issue).")
            else:
                print(f"  No fallback match for expected '{expected}'.")

    print(f"\nSummary: {passed}/{total} tests passed.")

if __name__ == "__main__":
    run()
