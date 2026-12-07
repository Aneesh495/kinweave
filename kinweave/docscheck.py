"""Check documentation links and rendered diagram labels."""

import re
import subprocess
import xml.etree.ElementTree as ET

from kinweave.native import ROOT

LINK = re.compile(r"\[[^\]]+\]\(([^ )]+)\)")


SVG = "{http://www.w3.org/2000/svg}"


def graph_signature(svg):
    """Compare labels and node/edge endpoints without relying on layout coordinates."""
    labels = tuple(node.text for node in svg.iter(SVG + "text"))
    groups = []
    for group in svg.iter(SVG + "g"):
        kind = group.get("class")
        if kind in {"node", "edge"}:
            title = group.findtext(SVG + "title")
            group_labels = tuple(node.text or "" for node in group.iter(SVG + "text"))
            groups.append((kind, title or "", group_labels))
    return labels, sorted(groups)


def main():
    errors = []
    diagrams = sorted((ROOT / "docs/diagrams").glob("*.dot"))
    for path in diagrams:
        run = subprocess.run(["dot", "-Tsvg", str(path)], check=True, capture_output=True)
        rendered = path.with_suffix(".svg")
        current = ET.fromstring(run.stdout)
        if not rendered.exists():
            errors.append(f"Missing render for {path.name}")
            continue
        old = ET.parse(rendered).getroot()
        expected = graph_signature(current)
        if current.tag != old.tag or not expected[0] or expected != graph_signature(old):
            errors.append(f"Stale diagram {path.name}")
    if len(diagrams) < 12:
        errors.append("Fewer than twelve rendered diagrams")
    docs = [ROOT / "README.md", ROOT / "CONTRIBUTING.md", *sorted((ROOT / "docs").rglob("*.md"))]
    for path in docs:
        value = path.read_text()
        if "\u2014" in value:
            errors.append(f"Em dash in {path.relative_to(ROOT)}")
        for href in LINK.findall(value):
            if "://" in href or href.startswith("#"):
                continue
            href = href.split("#")[0]
            if href and not (path.parent / href).exists():
                errors.append(f"Broken link in {path.relative_to(ROOT)}: {href}")
    for directory, extension in (("src", "*.rs"), ("web/src", "*.ts"), ("kinweave", "*.py")):
        for path in (ROOT / directory).glob(extension):
            if "\u2014" in path.read_text():
                errors.append(f"Em dash in {path.relative_to(ROOT)}")
    studies = sorted((ROOT / "docs/studies").glob("*.md"))
    if len(studies) < 8:
        errors.append("Missing required topic studies")
    thesis = (ROOT / "docs/THESIS.md").read_text()
    review = (ROOT / "docs/RESEARCH_REVIEW.md").read_text()
    for path in studies:
        link = f"(studies/{path.name})"
        if link not in thesis or link not in review:
            errors.append(f"Study is missing from the thesis or the research review: {path.name}")
    if errors:
        raise SystemExit("\n".join(errors))
    print(f"Checked {len(docs)} prose files, {len(diagrams)} rendered diagrams and {len(studies)} mapped research studies.")


if __name__ == "__main__":
    main()
