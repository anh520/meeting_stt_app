
import pytest

from evaluation.wer_eval import (
    normalize_text,
    calculate_errors,
    calculate_wer
)


def test_normalize_text():

    text = "XIN CHÀO, Mọi Người!"

    result = normalize_text(text)

    assert result == "xin chào mọi người"


def test_wer_perfect():

    reference = "xin chào mọi người"

    hypothesis = "xin chào mọi người"

    wer, errors = calculate_wer(
        reference,
        hypothesis
    )

    assert wer == 0

    assert errors["S"] == 0
    assert errors["D"] == 0
    assert errors["I"] == 0


def test_wer_substitution():

    reference = "xin chào mọi người"

    hypothesis = "xin chào các bạn"

    wer, errors = calculate_wer(
        reference,
        hypothesis
    )

    assert wer == pytest.approx(50.0, abs=0.01)

    assert errors["S"] == 2


def test_wer_deletion():

    reference = "xin chào mọi người"

    hypothesis = "xin chào"

    wer, errors = calculate_wer(
        reference,
        hypothesis
    )

    assert wer == pytest.approx(50.0, abs=0.01)

    assert errors["D"] == 2


def test_wer_insertion():

    reference = "xin chào"

    hypothesis = "xin chào mọi người"

    wer, errors = calculate_wer(
        reference,
        hypothesis
    )

    assert wer == 100

    assert errors["I"] == 2


def test_empty_reference():

    with pytest.raises(ValueError):

        calculate_wer(
            "",
            "xin chào"
        )
