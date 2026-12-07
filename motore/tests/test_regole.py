from portafoglio.regole import CATEGORIE, REGOLE_PREDEFINITE, Regola, categoria_per


def test_riconosce_esselunga():
    assert categoria_per("PAGAMENTO POS ESSELUNGA; MILANO", REGOLE_PREDEFINITE) == "Spesa alimentare"


def test_da_controllare():
    assert categoria_per("POS 4821 TABACCHI 23", REGOLE_PREDEFINITE) is None


def test_vince_la_prima_regola():
    regole = [Regola("amazon", "Acquisti online"), Regola("amazon", "Abbonamenti")]
    assert categoria_per("AMAZON PRIME", regole) == "Acquisti online"


def test_maiuscole_e_spazi():
    assert categoria_per("pagamento   amazon.it", REGOLE_PREDEFINITE) == "Acquisti online"
    assert categoria_per("x", [Regola("Bar  Centrale", "Ristoranti e bar")]) is None
    assert categoria_per("BAR CENTRALE", [Regola("Bar  Centrale", "Ristoranti e bar")]) == "Ristoranti e bar"


def test_categorie_delle_regole_esistono():
    assert len(CATEGORIE) == 9
    assert {r.categoria for r in REGOLE_PREDEFINITE} <= set(CATEGORIE)
