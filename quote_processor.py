# quote_processor.py
from product_parser import load_catalogue, parse_quote_line, find_matches

CATALOGUE_PATH = "product.product (21).xlsx"

def process_lines(lines):
    items = load_catalogue(CATALOGUE_PATH)
    results = []
    for line in lines:
        grade, shape, thickness = parse_quote_line(line)
        matches = find_matches(items, grade, thickness, shape)
        results.append((line, grade, thickness, shape, matches))
    return results

if __name__ == "__main__":
    import sys
    # read lines from a file or stdin
    input_lines = [l.strip() for l in sys.stdin if l.strip()]
    outputs = process_lines(input_lines)
    for original, g, t, s, matches in outputs:
        print(f"\\nRequest: {original}")
        print(f"Parsed as grade={g}, shape={s}, thickness={t}")
        if matches:
            print("Matches:")
            for m in matches:
                print(f"  {m.internal_ref} – {m.description}")
        else:
            print("No matching products found.")
