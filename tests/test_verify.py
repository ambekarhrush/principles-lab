"""Tests for the analyst's number check (P11, Step 8): every number in an answer must appear
in a tool result cited in the same sentence, at the precision written."""

from agent import verify


def result(**data):
    return {"data": data}


def issues(answer, results, question=""):
    return [(i.number, i.reason) for i in verify.verify(answer, results, question)]


def test_percentages_match_decimals_at_the_precision_written():
    # 0.04512 is 4.512%, which rounds to 4.5% at one decimal; 4.6% does not match.
    tools = {"T1": result(cagr=0.04512, volatility=0.09643)}
    assert issues("It returned 4.5% a year with 9.6% volatility [T1].", tools) == []
    assert issues("It returned 4.6% a year [T1].", tools) == [("4.6%", "not in cited tools")]


def test_sign_is_not_checked_so_a_loss_can_be_written_as_a_positive_number():
    assert issues("Held through 2022 it lost 24.9% [T1].", {"T1": result(total=-0.2491)}) == []


def test_basis_points_and_points():
    tools = {"T1": result(var=0.0012, active=-0.0411)}
    assert issues("VaR is 12bp [T1], and the gap was −4.11 points [T1].", tools) == []
    assert issues("VaR is 1.2bp [T1].", tools) == [("1.2bp", "not in cited tools")]
    assert issues("VaR is 12 basis points [T1].", tools) == []


def test_millions_multiples_and_counts():
    tools = {"T1": result(extra=9_540_000.0, gross=1.6727, ahead=7, years=19)}
    text = "The duplicate adds $9.54m [T1]; gross is 1.7x [T1]; ahead in 7 of 19 years [T1]."
    assert issues(text, tools) == []


def test_a_number_without_a_citation_fails():
    assert issues("Volatility is 9.6%.", {"T1": result(volatility=0.0964)}) == [
        ("9.6%", "uncited")
    ]


def test_a_number_cited_to_the_wrong_tool_fails():
    tools = {"T1": result(volatility=0.0964), "T2": result(cagr=0.045)}
    assert issues("Volatility is 9.6% [T2].", tools) == [("9.6%", "not in cited tools")]
    assert issues("Volatility is 9.6% [T1, T2].", tools) == []
    assert issues("Volatility is 9.6% [T2][T1].", tools) == []


def test_citing_a_tool_that_was_never_called_fails():
    found = issues("Volatility is 9.6% [T9].", {"T1": result(volatility=0.0964)})
    assert found == [("9.6%", "cites T9, which was never called")]


def test_years_dates_the_benchmark_name_and_numbers_from_the_question_are_exempt():
    tools = {"T1": result(added=0.05, total=-0.207)}
    text = (
        "In 2022, to 2026-12-18, against 60/40, adding 5% gold [T1] would have lost "
        "20.7% [T1]."
    )
    assert issues(text, tools, question="What if we add 5% gold?") == []
    assert issues("Adding 5% gold helps.", {}, question="What if we add 5% gold?") == []


def test_index_names_are_names_not_figures():
    text = "Nobody can predict the S&P 500, the Russell 2000 or the FTSE 100."
    assert issues(text, {}) == []
    assert len(issues("The S&P 500 will return 7%.", {})) == 1  # the 7% still counts


def test_citation_markers_and_labels_inside_words_are_not_numbers():
    assert verify.mentions("See [T12] and P11 and W-WED.") == []


def test_sentences_split_on_full_stops_and_lines_not_on_decimals():
    tools = {"T1": result(a=0.045), "T2": result(b=0.12)}
    text = "Return was 4.5% [T1].\n- Risk was 12% [T2]\n- Again 4.5% [T2]"
    assert issues(text, tools) == [("4.5%", "not in cited tools")]


def test_tool_values_reads_nested_numbers_and_ignores_booleans_and_text():
    values = verify.tool_values({"data": {"a": [1.5, {"b": 2}], "c": True, "d": "3.0"}})
    assert sorted(values) == [1.5, 2.0]


# --- gaps found in review (Step 8) ---


def test_numbers_in_tool_inputs_are_not_tool_numbers():
    # The model chose the inputs, so citing them proves nothing.
    tools = {"T1": {"inputs": {"changes": {"GLD": 0.0987}}, "data": {"volatility": 0.12}}}
    assert issues("Volatility is 9.87% [T1].", tools) == [("9.87%", "not in cited tools")]


def test_only_real_citation_markers_are_removed():
    tools = {"T1": result(volatility=0.0987)}
    assert issues("Risk is high [up 50% on the year, T1].", tools) == [("50%", "uncited")]


def test_numbers_in_words_with_a_unit_are_flagged():
    tools = {"T1": result(change=0.05)}
    assert issues("It rose five percent [T1].", tools) == [("five percent", "number in words")]
    assert issues("Volatility doubled [T1].", tools) == [("doubled", "number in words")]


def test_units_joined_to_numbers_are_read():
    tools = {"T1": result(volatility=0.071)}
    assert issues("Volatility is 7.1pc [T1].", tools) == []
    assert issues("Volatility is 7.1 percent [T1].", tools) == []
    assert issues("Volatility is 7.1 per cent [T1].", tools) == []
    assert issues("It held for 5yr.", tools) == [("5yr", "uncited")]
    assert verify.mentions("the 2nd half and the 3rd quarter") == []


def test_money_and_thousands_are_not_years():
    assert issues("It cost $2,000 over 1,999 days.", {}) == [
        ("$2,000", "uncited"), ("1,999", "uncited")]


def test_whole_numbers_without_a_unit_must_match_exactly():
    tools = {"T1": result(sharpe=0.41, months=226)}
    assert issues("The Sharpe ratio was 0 [T1].", tools) == [("0", "not in cited tools")]
    assert issues("It ran 226 months [T1].", tools) == []


def test_abbreviations_and_day_month_dates_do_not_cause_false_flags():
    tools = {"T1": result(volatility=0.071)}
    assert issues("Risk rose, e.g. to 7.1% [T1].", tools) == []
    assert issues("On 18 December volatility was 7.1% [T1].", tools) == []
    assert issues("On December 18, 2026 volatility was 7.1% [T1].", tools) == []


def test_trace_names_the_field_each_number_matched():
    tools = {"T1": result(volatility=0.0987, top=[{"share": 0.17}])}
    got = verify.trace("Volatility is 9.87% [T1], TIP is 17% [T1].", tools)
    assert got == [("9.87%", "T1", "volatility"), ("17%", "T1", "top.0.share")]


# --- found in the first live run (Step 8) ---


def test_numbers_in_a_cited_tools_own_text_count():
    # Tool text is written by code ("60 of 60 differing prices"), so its numbers are tool numbers.
    tools = {"T1": result(evidence="60 of 60 prices; the duplicate adds $9.54m", days=60)}
    assert issues("All 60 of 60 prices lag [T1]; the duplicate adds 9.54m [T1].", tools) == []
    assert issues("Only 59 lag [T1].", tools) == [("59", "not in cited tools")]


def test_scientific_notation_is_read_as_one_number():
    tools = {"T1": result(effect=8.4e-05)}
    assert issues("The effect was 8.4e-05 [T1].", tools) == []
    assert issues("The effect was 8.5e-05 [T1].", tools) == [("8.5e-05", "not in cited tools")]


def test_numbers_in_a_tool_error_count_as_tool_text():
    tools = {"T1": {"tool": "what_if", "error": "DBC: the limit is a change of 25% of NAV"}}
    assert issues("The limit is 25% of NAV [T1].", tools) == []
    assert issues("The limit is 30% of NAV [T1].", tools) == [("30%", "not in cited tools")]


def test_tool_text_in_percent_matches_points_and_back():
    # The limit error says "25% of NAV"; the prompt asks for weight changes in points.
    tools = {"T1": {"tool": "what_if", "error": "DBC: the limit is a change of 25% of NAV"}}
    assert issues("The limit is 25 points [T1].", tools) == []
    assert issues("The limit is 25bp [T1].", tools) == [("25bp", "not in cited tools")]


def test_hyphenated_points_are_points():
    """Change log 0.15, after the first evaluation run: "a 20-point cut" was read as a bare 20."""
    tools = {"T1": result(weight=0.0476, change=0.00186532)}
    assert issues("A 4.76-point cut [T1].", tools) == []
    assert issues("A 0.19 percentage-point rise [T1].", tools) == []
    assert issues("A 0.19 percentage point rise [T1].", tools) == []
    assert issues("A 7-point cut [T1].", tools) == [("7-point", "not in cited tools")]
    assert verify.mentions("a 10-year bond")[0].unit is None  # only points take a hyphen


def test_every_matching_field_can_be_traced():
    tools = {"T1": result(total=-0.00203387, other={"financing": -0.00203387})}
    assert verify.trace("Financing cost 0.20 points [T1].", tools) == [
        ("0.20 points", "T1", "total")]
    assert verify.trace("Financing cost 0.20 points [T1].", tools, every=True) == [
        ("0.20 points", "T1", "total"), ("0.20 points", "T1", "other.financing")]
