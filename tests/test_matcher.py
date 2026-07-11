from ticket_watcher.config import MatchRule
from ticket_watcher.matcher import SaleStatus, judge_from_html, judge_status


def test_judge_status_available():
    rule = MatchRule()
    assert judge_status("ただいま受付中です", rule) == SaleStatus.AVAILABLE


def test_judge_status_unavailable_takes_priority():
    rule = MatchRule()
    text = "受付中でしたが完売しました"
    assert judge_status(text, rule) == SaleStatus.UNAVAILABLE


def test_judge_status_unknown_when_no_keyword_matches():
    rule = MatchRule()
    assert judge_status("ページが見つかりません", rule) == SaleStatus.UNKNOWN


def test_judge_status_empty_text_is_unknown():
    rule = MatchRule()
    assert judge_status("", rule) == SaleStatus.UNKNOWN


def test_judge_from_html_with_selector():
    html = """
    <html><body>
      <div class="other">受付中</div>
      <div class="sale-status">完売しました</div>
    </body></html>
    """
    rule = MatchRule(selector=".sale-status")
    status, sample = judge_from_html(html, rule)
    assert status == SaleStatus.UNAVAILABLE
    assert "完売" in sample


def test_judge_from_html_without_selector_uses_whole_page():
    html = "<html><body><div>本日より販売中です</div></body></html>"
    rule = MatchRule()
    status, _ = judge_from_html(html, rule)
    assert status == SaleStatus.AVAILABLE


def test_judge_from_html_missing_selector_is_unknown():
    html = "<html><body><div class='foo'>受付中</div></body></html>"
    rule = MatchRule(selector=".does-not-exist")
    status, sample = judge_from_html(html, rule)
    assert status == SaleStatus.UNKNOWN
    assert sample == ""


def test_custom_keywords():
    rule = MatchRule(available_if_contains=["OPEN"], unavailable_if_contains=["CLOSED"])
    assert judge_status("Status: OPEN now", rule) == SaleStatus.AVAILABLE
    assert judge_status("Status: CLOSED", rule) == SaleStatus.UNAVAILABLE
