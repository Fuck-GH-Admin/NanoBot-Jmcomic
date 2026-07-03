"""测试 matchers/common.py 的纯解析函数。"""
from plugins.chatbot.matchers.common import (
    help_text,
    is_bitter_lovebirds,
    is_group_help_command,
    is_help_command,
    parse_jm_ids,
    parse_private_jm_ids,
    parse_search_keyword,
)


class TestParseJmIds:
    def test_single_id(self):
        assert parse_jm_ids("/jm 350234") == ["350234"]

    def test_multiple_ids(self):
        assert parse_jm_ids("/jm 350234 350235") == ["350234", "350235"]

    def test_case_insensitive(self):
        assert parse_jm_ids("/JM 350234") == ["350234"]

    def test_no_jm_prefix_returns_none(self):
        assert parse_jm_ids("jm 350234") is None  # 群聊要求 /jm

    def test_no_ids_returns_none(self):
        assert parse_jm_ids("/jm 帮助") is None

    def test_empty_returns_none(self):
        assert parse_jm_ids("") is None


class TestParsePrivateJmIds:
    def test_slash_jm_prefix(self):
        assert parse_private_jm_ids("/jm 350234") == ["350234"]

    def test_jm_prefix(self):
        assert parse_private_jm_ids("jm 350234") == ["350234"]

    def test_download_prefix(self):
        assert parse_private_jm_ids("下载本子 350234") == ["350234"]

    def test_jinman_prefix(self):
        assert parse_private_jm_ids("禁漫 350234") == ["350234"]

    def test_multiple_ids(self):
        assert parse_private_jm_ids("jm 350234 350235") == ["350234", "350235"]

    def test_no_match_returns_none(self):
        assert parse_private_jm_ids("hello world") is None


class TestParseSearchKeyword:
    def test_jmsearch_prefix(self):
        assert parse_search_keyword("/jmsearch 关键词") == "关键词"

    def test_jms_prefix(self):
        assert parse_search_keyword("/jms 关键词") == "关键词"

    def test_case_insensitive(self):
        assert parse_search_keyword("/JMS 关键词") == "关键词"

    def test_no_keyword_returns_none(self):
        assert parse_search_keyword("/jms") is None

    def test_no_prefix_returns_none(self):
        assert parse_search_keyword("关键词") is None


class TestIsHelpCommand:
    def test_jm_help(self):
        assert is_help_command("/jm 帮助") is True

    def test_jm_help_english(self):
        assert is_help_command("jm help") is True

    def test_question_mark(self):
        assert is_help_command("?") is True

    def test_chinese_help(self):
        assert is_help_command("帮助") is True

    def test_non_help_returns_false(self):
        assert is_help_command("/jm 350234") is False

    def test_empty_returns_false(self):
        assert is_help_command("") is False


class TestIsGroupHelpCommand:
    def test_slash_jm_help(self):
        assert is_group_help_command("/jm 帮助") is True

    def test_jm_help_no_slash(self):
        assert is_group_help_command("jm 帮助") is True

    def test_help_english(self):
        assert is_group_help_command("/jm help") is True

    def test_question_mark(self):
        assert is_group_help_command("/jm ?") is True

    def test_download_command_not_help(self):
        assert is_group_help_command("/jm 350234") is False


class TestIsBitterLovebirds:
    def test_exact_keyword(self):
        assert is_bitter_lovebirds("苦命鸳鸯") is True

    def test_keyword_in_sentence(self):
        assert is_bitter_lovebirds("我要看苦命鸳鸯") is True

    def test_no_keyword(self):
        assert is_bitter_lovebirds("hello world") is False


class TestHelpText:
    def test_contains_jm_usage(self):
        text = help_text()
        assert "/jm <ID>" in text

    def test_contains_search_usage(self):
        text = help_text()
        assert "/jmsearch" in text or "/jms" in text

    def test_contains_easter_egg(self):
        text = help_text()
        assert "苦命鸳鸯" in text

    def test_contains_password(self):
        text = help_text()
        assert "114514" in text  # 默认密码
