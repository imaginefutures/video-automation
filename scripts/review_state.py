"""검토 상태 판정 - 검토 서버(server.py Session)와 홈 카드(home_server.py project_status)가 같이 쓴다.

홈 서버는 Session을 만들지 않고(ffprobe 등 무거운 초기화, 처리 중이라 미디어가 아직 없는 영상) edit/ 파일만
읽어 "몇 건 남았나"를 센다. 그래서 두 쪽이 같은 규칙을 따로 들고 있다가 한쪽만 고쳐지는 일이 생겼다 -
규칙은 여기 하나만 둔다. 무엇을 세는지(전체 REVIEW냐 판단 층만이냐)는 호출부가 정한다.
"""
from __future__ import annotations
import json
from datetime import datetime
from pathlib import Path


def display_route(item: dict) -> str:
    """09-29 max-delete 라우팅의 route/flag(route: CUT/KEEP, flag: None/"restore")를 검토 화면의
    AUTO_SAFE/REVIEW/KEEP 세 갈래로 바꾼다 - 브라우저와 저장된 decisions.json은 예전 어휘 그대로
    두고 파이프라인만 route+flag로 생각한다(docs/기획/01-처리-과정.md). 복원 후보가 곧 REVIEW다."""
    if item.get("route") == "KEEP":
        return "KEEP"
    return "REVIEW" if item.get("flag") == "restore" else "AUTO_SAFE"


def block_status(bd: dict | None) -> str:
    """화자 블록 하나의 결정(decisions.json blocks[id]) -> pending/skipped/done_cut/done_keep."""
    if not bd:
        return "pending"
    if bd.get("skipped"):
        return "skipped"
    if not bd.get("decided"):
        return "pending"
    return "done_cut" if bd.get("approved") else "done_keep"


def decided_by_counts(ng_decisions: dict) -> dict[str, int]:
    """decisions.json ng 결정을 누가 정했는지(auto/user/pattern_suggestion/gold)별로 센다."""
    out: dict[str, int] = {}
    for v in ng_decisions.values():
        by = v.get("by", "auto")
        out[by] = out.get(by, 0) + 1
    return out


def _parse_time(s) -> datetime | None:
    try:
        return datetime.fromisoformat(s)
    except (TypeError, ValueError):
        return None


def review_started_at(log_path: Path) -> datetime | None:
    """actions.log의 첫 'decision' 이벤트 시각. 결정이 하나도 없으면(정답지 대조로 바로 확정한 경우 등)
    또는 그 시각을 못 읽으면 None."""
    if not log_path.exists():
        return None
    for line in log_path.read_text().splitlines():
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(rec, dict) and rec.get("event") == "decision":
            return _parse_time(rec.get("at"))
    return None


def review_seconds(decisions: dict, log_path: Path) -> int | None:
    """첫 결정부터 확정까지 걸린 초. by='gold'(정답지 대조 확정, 09-29 결정)가 하나라도 섞여 있으면
    actions.log의 첫 decision이 이번 검토의 진짜 시작이 아닐 수 있어(예전 시험 클릭 등) 잘못된 시간을
    보여 주느니 None으로 둔다."""
    confirmed = _parse_time(decisions.get("confirmed_at"))
    if confirmed is None or decided_by_counts(decisions.get("ng", {})).get("gold"):
        return None
    started = review_started_at(log_path)
    return round((confirmed - started).total_seconds()) if started else None
