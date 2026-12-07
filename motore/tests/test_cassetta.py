import pytest

from portafoglio.cassetta import CassettaNonValida, apri, chiudi, genera_coppia


def test_si_apre_solo_con_la_chiave_privata_giusta():
    privata, pubblica = genera_coppia()
    busta = chiudi(b'{"movimenti": []}', pubblica)
    assert busta.startswith(b"PFC1") and b"movimenti" not in busta
    assert apri(busta, privata) == b'{"movimenti": []}'
    altra, _ = genera_coppia()
    with pytest.raises(CassettaNonValida):
        apri(busta, altra)


def test_ogni_busta_e_diversa_e_non_si_puo_alterare():
    privata, pubblica = genera_coppia()
    a, b = chiudi(b"x", pubblica), chiudi(b"x", pubblica)
    assert a != b  # chiave effimera e nonce nuovi ogni volta
    alterata = a[:-1] + bytes([a[-1] ^ 1])
    with pytest.raises(CassettaNonValida):
        apri(alterata, privata)
    with pytest.raises(CassettaNonValida):
        apri(b"XXXX" + a[4:], privata)
    with pytest.raises(CassettaNonValida):
        apri(b"PFC1", privata)
