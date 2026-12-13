
from pathlib import Path
import re

# Folder containing all Django HTML templates
template_folder = Path("health/templates")

for file_path in template_folder.glob("*.html"):
    content = file_path.read_text(encoding="utf-8")

    # Replace old ifequal tags
    content = re.sub(
        r"{%\s*ifequal\s+(\S+)\s+(\S+)\s*%}",
        r"{% if \1 == \2 %}",
        content
    )

    # Replace old ifnotequal tags
    content = re.sub(
        r"{%\s*ifnotequal\s+(\S+)\s+(\S+)\s*%}",
        r"{% if \1 != \2 %}",
        content
    )

    # Replace their closing tags
    content = re.sub(r"{%\s*endifequal\s*%}", "{% endif %}", content)
    content = re.sub(r"{%\s*endifnotequal\s*%}", "{% endif %}", content)

    file_path.write_text(content, encoding="utf-8")
    print(f"Updated: {file_path.name}")

print("\nTemplate compatibility update completed!")
