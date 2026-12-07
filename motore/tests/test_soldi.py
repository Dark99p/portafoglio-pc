import pytest
from hypothesis import given
from hypothesis import strategies as st

from portafoglio.soldi import ImportoNonValido, leggi_importo, scrivi_importo


@pytest.mark.parametrize(
    ("testo", "centesimi"),
    [
        ("-1.234,56", -123456),
        ("−12,00", -1200),
        ("1234,5", 123450),
        ("+990,00 €", 99000),
        (" 3,00 ", 300),
        ("0", 0),
    ],
)
def test_leggi_importo(testo, centesimi):
    assert leggi_importo(testo) == centesimi


@pytest.mark.parametrize("testo", ["12,345", "abc", "", "1,2,3"])
def test_leggi_importo_rifiuta(testo):
    with pytest.raises(ImportoNonValido):
        leggi_importo(testo)


def test_scrivi_importo():
    assert scrivi_importo(-123456) == "-1.234,56 €"
    assert scrivi_importo(99000, segno=True) == "+990,00 €"
    assert scrivi_importo(-1200, segno=True) == "−12,00 €"
    assert scrivi_importo(5) == "0,05 €"


@given(st.integers(-10**11, 10**11))
def test_andata_e_ritorno(n):
    assert leggi_importo(scrivi_importo(n)) == n


def test_importo_con_troppe_cifre_rifiutato():
    # revisione 1/11: un numero enorme passava e poi SQLite si fermava (OverflowError, errore 500 nell'importazione)
    import pytest

    from portafoglio.soldi import ImportoNonValido, leggi_importo

    with pytest.raises(ImportoNonValido):
        leggi_importo("9" * 30 + ",00")
    assert leggi_importo("1.234.567.890,12") == 123456789012
