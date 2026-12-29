"""Dump all FastAPI routes with methods/paths (read-only inspection)."""
import pathlib
import re

for f in sorted(pathlib.Path("app/routers").glob("*.py")):
    src = f.read_text(encoding="utf-8")
    for m in re.finditer(r'@router\.(get|post|put|patch|delete)\("([^"]+)"', src):
        # find permission codes in the following ~40 lines (decorator deps + signature)
        seg = src[m.start(): m.start() + 3000]
        end = seg.find("\n@router.")
        if end != -1:
            seg = seg[:end]
        perms = sorted(set(re.findall(r'require_permission\("([^"]+)"\)', seg)))
        anyperms = sorted(set(re.findall(r'require_any_permission\(\[([^\]]+)\]\)', seg)))
        auth = "get_current_user" in seg or "require_" in seg
        print(f"{m.group(1).upper():6} {m.group(2):55} perms={perms} any={anyperms} authdep={auth}")
