import re

with open("static/styles.css", "r", encoding="utf-8") as f:
    css = f.read()

with open("static/index.html", "r", encoding="utf-8") as f:
    html = f.read()

target = '<link rel="stylesheet" href="/static/styles.css" />'
if target in html and "<style id=\"haibooking-core-styles\">" not in html:
    replacement = f'<link rel="stylesheet" href="/static/styles.css" />\n  <style id="haibooking-core-styles">\n{css}\n  </style>'
    html = html.replace(target, replacement)
    with open("static/index.html", "w", encoding="utf-8") as f:
        f.write(html)
    print("SUCCESS: Inlined CSS into index.html")
else:
    print("Already inlined or target not found.")
