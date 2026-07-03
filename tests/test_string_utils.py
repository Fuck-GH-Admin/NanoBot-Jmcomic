from plugins.chatbot.utils.string_utils import StringUtils


class TestCleanText:
    def test_removes_punctuation(self):
        assert StringUtils.clean_text("hello, world!") == "helloworld"

    def test_keeps_chinese(self):
        assert StringUtils.clean_text("你好，世界！") == "你好世界"

    def test_keeps_alphanumeric(self):
        assert StringUtils.clean_text("abc123") == "abc123"

    def test_keeps_underscore(self):
        assert StringUtils.clean_text("a_b_c") == "a_b_c"

    def test_empty_string(self):
        assert StringUtils.clean_text("") == ""

    def test_none_string(self):
        assert StringUtils.clean_text(None) == ""

    def test_mixed_content(self):
        assert StringUtils.clean_text("Hello你好123_测试!@#") == "Hello你好123_测试"


class TestLevenshteinDistance:
    def test_identical_strings(self):
        assert StringUtils.levenshtein_distance("hello", "hello") == 0

    def test_completely_different(self):
        assert StringUtils.levenshtein_distance("abc", "xyz") == 3

    def test_one_empty(self):
        assert StringUtils.levenshtein_distance("hello", "") == 5

    def test_both_empty(self):
        assert StringUtils.levenshtein_distance("", "") == 0

    def test_one_insertion(self):
        assert StringUtils.levenshtein_distance("cat", "cats") == 1

    def test_one_substitution(self):
        assert StringUtils.levenshtein_distance("cat", "cut") == 1

    def test_symmetric(self):
        assert StringUtils.levenshtein_distance("abc", "def") == StringUtils.levenshtein_distance("def", "abc")


class TestFuzzyMatch:
    def test_exact_match(self):
        assert StringUtils.fuzzy_match("hello world", "hello world") is True

    def test_keyword_contained(self):
        assert StringUtils.fuzzy_match("hello world", "world") is True

    def test_cleaned_match(self):
        assert StringUtils.fuzzy_match("hello, world!", "helloworld") is True

    def test_edit_distance_within_threshold(self):
        assert StringUtils.fuzzy_match("hello", "hallo") is True

    def test_edit_distance_exceeds_threshold(self):
        assert StringUtils.fuzzy_match("hello", "xyzzz") is False

    def test_empty_text(self):
        assert StringUtils.fuzzy_match("", "hello") is False

    def test_empty_keyword(self):
        assert StringUtils.fuzzy_match("hello", "") is False

    def test_custom_threshold(self):
        assert StringUtils.fuzzy_match("abcdef", "abcxyz", threshold=3) is True
        assert StringUtils.fuzzy_match("abcdef", "abcxyz", threshold=2) is False


class TestRelevanceScore:
    def test_identical_strings_score_100(self):
        assert StringUtils.relevance_score("hello", "hello") == 100

    def test_empty_returns_zero(self):
        assert StringUtils.relevance_score("", "hello") == 0
        assert StringUtils.relevance_score("hello", "") == 0

    def test_substring_scores_high(self):
        score = StringUtils.relevance_score("hello world", "hello")
        assert 85 <= score <= 99

    def test_substring_at_end_scores_lower_than_at_start(self):
        score_start = StringUtils.relevance_score("hello world", "hello")
        score_end = StringUtils.relevance_score("hello world", "world")
        assert score_start > score_end

    def test_cleaned_substring_match(self):
        # 清洗后相等
        score = StringUtils.relevance_score("hello, world!", "helloworld")
        assert score >= 70

    def test_edit_distance_decreases_score(self):
        score_close = StringUtils.relevance_score("hello", "hallo")
        score_far = StringUtils.relevance_score("hello", "xxxxx")
        assert score_close > score_far

    def test_completely_different_returns_low(self):
        score = StringUtils.relevance_score("abcdef", "xyz123")
        assert score < 30

    def test_score_range_0_to_100(self):
        for a, b in [("a", "b"), ("abc", "abc"), ("", ""), ("test", "tset")]:
            score = StringUtils.relevance_score(a, b)
            assert 0 <= score <= 100


class TestTopkByScore:
    def test_returns_sorted_filtered(self):
        items = [("hello world", 1), ("foo bar", 2), ("hello", 3)]
        result = StringUtils.topk_by_score(items, "hello", threshold=50)
        assert len(result) >= 2  # "hello world" 和 "hello" 应该匹配
        # 第一个应该是完全匹配的 "hello"（score=100）
        assert result[0][0] == "hello"
        assert result[0][2] == 100

    def test_empty_keyword_returns_empty(self):
        items = [("hello", 1)]
        result = StringUtils.topk_by_score(items, "", threshold=0)
        assert result == []

    def test_threshold_filters_low_scores(self):
        items = [("hello", 1), ("xyz", 2)]
        result = StringUtils.topk_by_score(items, "hello", threshold=90)
        assert len(result) == 1
        assert result[0][0] == "hello"


class TestSanitizeFilename:
    def test_removes_invalid_chars(self):
        assert StringUtils.sanitize_filename('bad:chars/here"') == "badcharshere"

    def test_keeps_chinese(self):
        assert StringUtils.sanitize_filename("测试_本子") == "测试_本子"

    def test_empty(self):
        assert StringUtils.sanitize_filename("") == ""
