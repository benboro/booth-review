"""The 506 Sports weekly CFB page labels.

One season is exactly 18 pages: weeks 0 through 16 plus the bowls/CFP page
(wk=B). The pages are hand-saved and imported (`booth-review import 506`);
nothing here fetches them.
"""

from __future__ import annotations

WEEK_LABELS: list[str] = [str(n) for n in range(17)] + ["B"]
