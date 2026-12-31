"""Render reproducible synthetic Arabic invoices and write their known-answer manifests."""

import argparse
import json
from pathlib import Path
from random import Random

from jinja2 import Environment, FileSystemLoader, select_autoescape
from PIL import Image, ImageEnhance, ImageFilter
from playwright.sync_api import sync_playwright

from evals.cases import invoice_cases, questions


def write_jsonl(path: Path, records: list[dict]) -> None:
    path.write_text(
        "".join(json.dumps(record, ensure_ascii=False) + "\n" for record in records),
        encoding="utf-8",
    )


def render_all(output: Path, channel: str | None) -> None:
    environment = Environment(
        loader=FileSystemLoader(Path(__file__).with_name("templates")),
        autoescape=select_autoescape(("html", "j2")),
    )
    template = environment.get_template("invoice.html.j2")
    output.mkdir(parents=True, exist_ok=True)
    cases = invoice_cases()
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel=channel)
        page = browser.new_page(viewport={"width": 850, "height": 800}, device_scale_factor=1)
        for case in cases:
            page.set_content(template.render(invoice=case["expected"]), wait_until="load")
            destination = output / case["file"]
            if case["quality"] == "pdf":
                page.pdf(path=destination, format="A4", print_background=True)
            else:
                page.locator("main").screenshot(path=destination)
                if case["quality"] == "noisy":
                    simulate_photo(destination)
        browser.close()
    write_jsonl(output / "golden_invoices.jsonl", cases)
    write_jsonl(output / "golden_questions.jsonl", questions())


def simulate_photo(path: Path) -> None:
    with Image.open(path) as original:
        image = original.convert("RGB").rotate(
            2.2, Image.Resampling.BICUBIC, expand=True, fillcolor="#dad5cb"
        )
        image = ImageEnhance.Brightness(image).enhance(0.82)
        noise = Image.frombytes(
            "L", image.size, Random(path.name).randbytes(image.width * image.height)
        ).convert("RGB")
        image = Image.blend(image, noise, 0.09).filter(ImageFilter.GaussianBlur(0.45))
        image.save(path)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path(".local/evals"))
    parser.add_argument("--browser-channel", choices=("chrome", "msedge"))
    args = parser.parse_args()
    render_all(args.output, args.browser_channel)
    print(f"Generated 24 invoice files and 35 questions in {args.output}")


if __name__ == "__main__":
    main()
