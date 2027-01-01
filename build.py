"""Rebuild KashiFlow.html with Python 3 and Pandoc."""
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parent

def read(path):
    return (ROOT / path).read_text(encoding="utf8")

def render(doc):
    html = subprocess.check_output(["pandoc", "-f", "gfm", "-t", "html5",
                                    "--wrap=none", str(ROOT / "docs" / (doc + ".md"))], encoding="utf8")
    return html.replace("<table>", '<div class="scroll"><table>').replace("</table>", "</table></div>")

if __name__ == "__main__":
    html = read("src/template.html").replace("{{MAP}}",read("assets/pilot.svg"))
    html = html.replace("{{PROFILE}}",read("assets/profile.svg"))
    html = html.replace("{{SCRIPT}}",read("src/scenario.js"))
    for doc in ("winner","plan"):
        html = html.replace("{{"+doc+"}}",render(doc))
    (ROOT/"KashiFlow.html").write_text(html,encoding="utf8")
